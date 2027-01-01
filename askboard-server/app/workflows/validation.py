"""Workflow validation (plan 10 section 4.15), one service for `POST /workflows/{id}/validate`,
`POST /workflows/validate`, Publish, Run and the MCP tools.

Reply: `{"valid": bool, "issues": [{"node_id", "field", "code", "message"}], "warnings": [...]}`. Issues block
publishing and running; warnings don't. The first issue is the one a toast shows, so the graph rules come first
(the missing input or output issue leads), then each step's settings in canvas order.
"""

from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlglot import exp

from app.config import get_settings
from app.core.envelope import ApiError
from app.models import Workflow, WorkflowFile
from app.schedules import service as schedules
from app.sqllab import checker
from app.workflows import catalog, rights, sqlbuild
from app.workflows.graph import Graph

# No full stop, like the graph rules below.
NO_INPUT_OR_OUTPUT = "An automation needs at least one input step and one output step"
LEADS_NOWHERE = "Connect every input to an output: {node} leads nowhere"
STEP_LEADS_NOWHERE = "Connect every step to an output: {node} leads nowhere"
NOT_REACHED = "Connect {node} to an input: nothing reaches it"
INTO_INPUT = "Nothing can link into an input: {a} links to {b}"
OUT_OF_OUTPUT = "An output can't link onward: {a} links to {b}"
LOOP = "The automation has a loop between {a} and {b}"
DUPLICATE_LINK = "{a} is linked to {b} twice"
JOIN_LINKS = "{node} needs exactly two incoming links"
ONE_LINK = "{node} needs exactly one incoming link"
OUTPUT_LINK = "{node} needs an incoming link"
REQUIRED = "{node}: {field} is required"
INVALID = "{node}: {problem}"

EMAIL_RE = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+$")
PHONE_RE = re.compile(r"^\+[1-9]\d{6,14}$")
CHANNEL_RE = re.compile(r"^(#[\w.\-]{1,80}|[CGDU][A-Z0-9]{6,})$")
TABLE_PART_RE = re.compile(r"^[^\"'`;\\\x00-\x1f]{1,63}$")
MAX_EMAILS = 50
MAX_PHONES = 20
MAX_CHANNELS = 20


@dataclass
class Found:
    node_id: str | None
    field: str | None
    code: str
    message: str

    def out(self) -> dict[str, Any]:
        return {"node_id": self.node_id, "field": self.field, "code": self.code, "message": self.message}


def split_list(value: Any) -> list[str]:
    items = [str(v) for v in value] if isinstance(value, list) else re.split(r"[,;\n]", str(value or ""))
    return [i.strip() for i in items if i and i.strip()]


def parse_json_field(value: Any) -> Any:
    """A JSON field as stored: text the person typed, or already an object. Empty text is None."""
    if value is None or isinstance(value, (dict, list)):
        return value
    text = str(value).strip()
    if not text:
        return None
    return json.loads(text)


def split_table(text: str) -> tuple[str | None, str]:
    """ "analytics.sales_ready" -> ("analytics", "sales_ready"); "orders" -> (None, "orders")."""
    parts = [p.strip() for p in str(text or "").split(".")]
    if len(parts) == 1:
        return None, parts[0]
    return ".".join(parts[:-1]), parts[-1]


def empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, dict)):
        return not value
    return False


class Validator:
    def __init__(
        self,
        db: Session | None,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        *,
        who: rights.Who | None = None,
        workflow: Workflow | None = None,
        check_refs: bool = True,
    ) -> None:
        self.db = db
        self.graph = Graph(nodes, edges)
        self.who = who or rights.Who(auth=None)
        self.workflow = workflow
        self.check_refs = check_refs and db is not None
        self.issues: list[Found] = []
        self.warnings: list[Found] = []

    # --- Graph rules (1 to 4) ------------------------------------------------------------------------------------

    def _issue(self, node_id: str | None, field: str | None, code: str, message: str) -> None:
        self.issues.append(Found(node_id, field, code, message))

    def graph_rules(self) -> None:
        g = self.graph
        inputs, outputs = g.of_layer("input"), g.of_layer("output")
        if not inputs or not outputs:
            self._issue(None, None, "NO_INPUT_OR_OUTPUT", NO_INPUT_OR_OUTPUT)

        seen_pairs: set[tuple[str, str]] = set()
        for edge in g.edges:
            source, target = g.node(edge["source"]), g.node(edge["target"])
            if source is None or target is None:
                continue
            a, b = source["name"], target["name"]
            if edge["source"] == edge["target"]:
                self._issue(edge["source"], None, "LOOP", LOOP.format(a=a, b=b))
                continue
            if target["layer"] == "input":
                self._issue(target["id"], None, "BAD_LINK", INTO_INPUT.format(a=a, b=b))
            elif source["layer"] == "output":
                self._issue(source["id"], None, "BAD_LINK", OUT_OF_OUTPUT.format(a=a, b=b))
            pair = (edge["source"], edge["target"])
            if pair in seen_pairs:
                self._issue(target["id"], None, "DUPLICATE_LINK", DUPLICATE_LINK.format(a=a, b=b))
            seen_pairs.add(pair)

        loop = g.loop()
        if loop and loop[0] != loop[1]:
            self._issue(loop[1], None, "LOOP", LOOP.format(a=g.name(loop[0]), b=g.name(loop[1])))

        for node in g.nodes:
            count = len(g.incoming(node["id"]))
            if node["type"] == "join" and count != 2:
                self._issue(node["id"], None, "LINK_COUNT", JOIN_LINKS.format(node=node["name"]))
            elif node["layer"] == "processing" and node["type"] != "join" and count != 1:
                self._issue(node["id"], None, "LINK_COUNT", ONE_LINK.format(node=node["name"]))
            elif node["layer"] == "output" and count < 1:
                self._issue(node["id"], None, "LINK_COUNT", OUTPUT_LINK.format(node=node["name"]))

        if inputs and outputs:
            output_ids = {n["id"] for n in outputs}
            input_ids = [n["id"] for n in inputs]
            for node in inputs:
                if not g.reachable_from([node["id"]]) & output_ids:
                    self._issue(node["id"], None, "LEADS_NOWHERE", LEADS_NOWHERE.format(node=node["name"]))
            reached = g.reachable_from(input_ids)
            for node in outputs:
                if node["id"] not in reached and len(g.incoming(node["id"])) >= 1:
                    self._issue(node["id"], None, "NOT_REACHED", NOT_REACHED.format(node=node["name"]))
            for node in g.of_layer("processing"):
                if not g.reachable_from([node["id"]]) & output_ids and len(g.incoming(node["id"])) >= 1:
                    self._issue(node["id"], None, "LEADS_NOWHERE", STEP_LEADS_NOWHERE.format(node=node["name"]))

    # --- Step settings (5) and what they point at (6) -----------------------------------------------------------

    def steps(self) -> None:
        for node in self.graph.nodes:
            step = catalog.get(node["type"])
            if step is None:
                continue
            config = node.get("config") or {}
            for field in step.fields:
                if not field.shown(config) or not field.required:
                    continue
                if field.kind == "secret":
                    if empty(config.get(field.key)) and not (config.get("secret_ref") or {}).get("configured"):
                        self._required(node, field)
                    continue
                if empty(config.get(field.key)):
                    if node["type"] == "database" and field.key == "sql":
                        continue
                    self._required(node, field)
            checker_ = getattr(self, f"_check_{node['type']}", None)
            if checker_ is not None:
                checker_(node, config)

    def _required(self, node: dict[str, Any], field: catalog.Field) -> None:
        self._issue(node["id"], field.key, "FIELD_REQUIRED", REQUIRED.format(node=node["name"], field=field.label))

    def _invalid(self, node: dict[str, Any], field: str | None, problem: str, code: str = "FIELD_INVALID") -> None:
        self._issue(node["id"], field, code, INVALID.format(node=node["name"], problem=problem))

    def _refused(self, node: dict[str, Any], field: str, error: rights.Refused) -> None:
        gone = error.message in (rights.CONNECTION_GONE, rights.DATASET_GONE)
        self._invalid(node, field, error.message, "NOT_FOUND" if gone else "NOT_ALLOWED")

    def _numbers(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        step = catalog.get(node["type"])
        assert step is not None
        for field in step.fields:
            if field.kind != "number" or not field.shown(config) or empty(config.get(field.key)):
                continue
            try:
                value = int(config[field.key])
            except (TypeError, ValueError):
                self._invalid(node, field.key, f"{field.label} must be a whole number.")
                continue
            low = field.minimum if field.minimum is not None else None
            high = field.maximum if field.maximum is not None else None
            if (low is not None and value < low) or (high is not None and value > high):
                span = f"{low} to {high}" if high is not None else f"at least {low}"
                self._invalid(node, field.key, f"{field.label} must be {span}.")

    def _selects(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        step = catalog.get(node["type"])
        assert step is not None
        for field in step.fields:
            if field.kind != "select" or not field.options or empty(config.get(field.key)):
                continue
            if catalog.current_value(step.type, field.key, config[field.key]) not in [o.value for o in field.options]:
                self._invalid(node, field.key, f"Pick one of the {field.label} options.")

    def _common(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._numbers(node, config)
        self._selects(node, config)

    # Inputs

    def _check_api(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)
        url = str(config.get("url") or "").strip()
        if url:
            parts = urlsplit(url)
            allowed = ("https", "http") if get_settings().allow_private_networks else ("https",)
            if parts.scheme not in allowed or not parts.hostname:
                self._invalid(node, "url", "Use an https:// address." if "http" not in allowed else
                              "Use an http:// or https:// address.")  # fmt: skip
        for key, want_object in (("headers", True), ("query", True), ("body", False)):
            try:
                value = parse_json_field(config.get(key))
            except (ValueError, TypeError):
                field = catalog.API.field(key)
                self._invalid(node, key, f"{field.label if field else key} isn't valid JSON.")
                continue
            if want_object and value is not None and not isinstance(value, dict):
                field = catalog.API.field(key)
                self._invalid(node, key, f"{field.label if field else key} must be a JSON object.")
            if key == "headers" and isinstance(value, dict) and not all(isinstance(v, str) for v in value.values()):
                self._invalid(node, key, "Header values must be text.")

    def _check_upload(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)
        if empty(config.get("file_id")) or not self.check_refs or self.db is None:
            return
        try:
            file_id = int(config["file_id"])
        except (TypeError, ValueError):
            self._invalid(node, "file_id", "Upload the file again.", "NOT_FOUND")
            return
        query = select(WorkflowFile.id).where(WorkflowFile.id == file_id)
        if self.workflow is not None:
            query = query.where(WorkflowFile.workflow_id == self.workflow.id)
        if self.db.scalar(query) is None:
            self._invalid(node, "file_id", "The uploaded file is gone. Upload it again.", "NOT_FOUND")

    def _check_database(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)
        sql = str(config.get("sql") or "").strip()
        if not sql and empty(config.get("table")):
            self._invalid(node, "table", "Pick a table or write a SQL query.", "FIELD_REQUIRED")
        if empty(config.get("connection_id")) or not self.check_refs or self.db is None:
            return
        try:
            _row, cfg = rights.readable_connection(self.db, self.who, config["connection_id"])
        except rights.Refused as error:
            self._refused(node, "connection_id", error)
            return
        if sql:
            problem = sql_problem(sql, cfg)
            if problem:
                self._invalid(node, "sql", problem)

    def _check_dataset(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)
        if empty(config.get("dataset_id")) or not self.check_refs or self.db is None:
            return
        try:
            rights.readable_dataset(self.db, self.who, config["dataset_id"])
        except rights.Refused as error:
            self._refused(node, "dataset_id", error)

    # Processing

    def _check_visual_transform(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)
        if empty(config.get("expression")):
            return
        try:
            sqlbuild.check_expression(str(config.get("operation") or "filter"), str(config.get("expression")))
        except sqlbuild.StepProblem as problem:
            self._invalid(node, problem.field or "expression", problem.message)

    def _check_python(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)
        script = str(config.get("script") or "")
        if script.strip():
            try:
                tree = ast.parse(script)  # parsed only, never run
            except SyntaxError as error:
                self._invalid(node, "script", f"The script has a syntax error on line {error.lineno or 1}.")
                return
            if not any(isinstance(n, ast.FunctionDef) and n.name == "transform" for n in tree.body):
                self._invalid(node, "script", "The script must define transform(input_df).")
                return

    def _check_filter(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)
        ops = {value for value, _ in catalog.FILTER_OPS}
        for item in config.get("conditions") or []:
            if not isinstance(item, dict) or empty(item.get("field")):
                self._invalid(node, "conditions", "Pick a column for each condition.", "FIELD_REQUIRED")
                return
            op = item.get("op")
            if op not in ops:
                self._invalid(node, "conditions", "Pick an operator for each condition.")
                return
            if op not in catalog.NO_VALUE_OPS and empty(item.get("value")):
                self._invalid(node, "conditions", f"Give a value for {item['field']}.", "FIELD_REQUIRED")
                return
            if op == "in_last_days" and not str(item.get("value")).strip().isdigit():
                self._invalid(node, "conditions", "The number of days must be a whole number.")
                return

    def _check_join(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)

    def _check_aggregate(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)
        functions = {value for value, _ in catalog.AGG_FUNCTIONS}
        names: set[str] = set()
        for metric in config.get("metrics") or []:
            if not isinstance(metric, dict) or metric.get("fn") not in functions:
                self._invalid(node, "metrics", "Pick a function for each metric.")
                return
            if metric.get("fn") != "count" and empty(metric.get("column")):
                self._invalid(node, "metrics", "Pick a column for each metric.", "FIELD_REQUIRED")
                return
            name = str(metric.get("as") or "").strip().lower()
            if name and name in names:
                self._invalid(node, "metrics", f"Two metrics are called {metric.get('as')}.")
                return
            names.add(name)

    def _check_deduplicate(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)

    def _check_field_mapper(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)
        fields = config.get("fields") or []
        if fields and all(isinstance(f, dict) and f.get("keep") is False for f in fields):
            self._invalid(node, "fields", "Keep at least one column.")

    def _check_clean_na(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)

    def _check_sort(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)
        keys = [k for k in config.get("keys") or [] if isinstance(k, dict)]
        if keys and any(empty(k.get("column")) for k in keys):
            self._invalid(node, "keys", "Pick a column for each sort key.", "FIELD_REQUIRED")

    # Outputs

    def _check_email(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)
        found = split_list(config.get("recipients"))
        bad = [r for r in found if not EMAIL_RE.match(r)]
        if bad:
            self._invalid(node, "recipients", f"{bad[0]} isn't an email address.")
        elif len(found) > MAX_EMAILS:
            self._invalid(node, "recipients", f"Send to at most {MAX_EMAILS} addresses.")
        else:
            self._check_domains(node, found)

    def _check_domains(self, node: dict[str, Any], addresses: list[str]) -> None:
        """Phase 07 allowed domains, as for alerts and reports (plan 4.10): data leaves only for those domains."""
        from app.alerts.checks import DOMAIN_NOT_ALLOWED, allowed_domains, domain_of

        if self.db is None:
            return
        org_id = self.workflow.organization_id if self.workflow is not None else self.db.info.get("organization_id")
        if org_id is None:
            return
        allowed = allowed_domains(self.db, org_id)
        outside = [a for a in addresses if allowed and domain_of(a) not in allowed]
        if outside:
            self._invalid(node, "recipients", DOMAIN_NOT_ALLOWED.format(address=outside[0]), "DOMAIN_NOT_ALLOWED")

    def _check_slack(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)
        found = split_list(config.get("channel"))
        bad = [c for c in found if not CHANNEL_RE.match(c)]
        if bad:
            self._invalid(node, "channel", f"{bad[0]} isn't a channel (#name or C0123) or a user (U0123).")
        elif len(found) > MAX_CHANNELS:
            self._invalid(node, "channel", f"Post to at most {MAX_CHANNELS} channels.")

    def _check_whatsapp(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)
        found = split_list(config.get("phones"))
        bad = [p for p in found if not PHONE_RE.match(re.sub(r"[\s\-()]", "", p))]
        if bad:
            self._invalid(node, "phones", f"{bad[0]} isn't a phone number in international format (+14155550123).")
        elif len(found) > MAX_PHONES:
            self._invalid(node, "phones", f"Send to at most {MAX_PHONES} numbers.")

    def _check_store_database(self, node: dict[str, Any], config: dict[str, Any]) -> None:
        self._common(node, config)
        table = str(config.get("table") or "").strip()
        if table:
            schema, name = split_table(table)
            parts = [p for p in (schema, name) if p is not None]
            if not all(TABLE_PART_RE.match(p) for p in parts) or (schema is not None and "." in schema):
                self._invalid(node, "table", "Write the table as table or schema.table, without quotes.")
        if not self.check_refs or self.db is None:
            return
        try:
            if config.get("target") == "dataset":
                rights.dataset_target(self.db, self.who, config.get("dataset_id"))
            elif not empty(config.get("connection_id")):
                rights.writable_connection(self.db, self.who, config["connection_id"])
        except rights.Refused as error:
            field = "dataset_id" if config.get("target") == "dataset" else "connection_id"
            self._refused(node, field, error)

    # --- The schedule --------------------------------------------------------------------------------------------

    def schedule(self) -> None:
        if self.workflow is None or not self.workflow.schedule_cron:
            return
        found = schedules.issue(self.workflow.schedule_cron, self.workflow.timezone)
        if found:
            self._issue(None, "schedule_cron", found[0], found[1])

    def run(self) -> dict[str, Any]:
        self.graph_rules()
        self.steps()
        self.schedule()
        return {
            "valid": not self.issues,
            "issues": [i.out() for i in self.issues],
            "warnings": [w.out() for w in self.warnings],
        }


def sql_problem(sql: str, cfg: Any) -> str | None:
    """A Database step's SQL: one SELECT that only reads (phase 02 checker), or the reason it isn't."""
    try:
        checked = checker.check(sql, cfg)
    except ApiError as error:
        return error.message
    if not checked.reads_only or not isinstance(checked.statement, exp.Query):
        return "Use one SELECT statement."
    return None


def validate(
    db: Session | None,
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    *,
    who: rights.Who | None = None,
    workflow: Workflow | None = None,
    check_refs: bool = True,
) -> dict[str, Any]:
    return Validator(db, nodes, edges, who=who, workflow=workflow, check_refs=check_refs).run()
