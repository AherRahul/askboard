"""The step catalogue (plan 10 sections 3.21 to 3.27 and 5.4): the 17 step types a workflow can contain, with
their layer, palette name and description, icon, and the fields of their settings.

This is the only place the field lists live. `GET /workflows/catalog` sends it to the builder (which draws each
step's Properties form from it) and the MCP tool `get_workflow_catalog` reads it too.

A field is one key of the node's `config`, except `error_handling`, which every processing and output step has at
the node level ("Fail automation", "Skip this step and continue", "Continue with empty output").

`show_when` says when a field is shown: `{"auth_type": ["bearer"]}` shows it only while Authentication Type is
"Bearer token". A field that is `required` is only required while it is shown.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

PYTHON_STARTER = (
    "import pandas as pd\n"
    "\n"
    "def transform(input_df: pd.DataFrame) -> pd.DataFrame:\n"
    "    df = input_df.copy()\n"
    "    # Add your pandas logic here.\n"
    "    return df\n"
)

LAYERS = ("input", "processing", "output")
LAYER_LABELS = {"input": "INPUT", "processing": "PROCESSING", "output": "OUTPUT"}
LAYER_BANDS = {"input": "INPUT LAYER", "processing": "PROCESSING LAYER", "output": "OUTPUT LAYER"}
LAYER_SETTINGS = {"input": "Input node settings", "processing": "Processing node settings",
                  "output": "Output node settings"}  # fmt: skip
LAYER_SECTIONS = {"input": "Input Configuration", "processing": "Processing Configuration",
                  "output": "Output Configuration"}  # fmt: skip

ERROR_HANDLING = (("fail", "Fail automation"), ("skip", "Skip this step and continue"),
                  ("empty", "Continue with empty output"))  # fmt: skip
ERROR_HANDLING_VALUES = tuple(v for v, _ in ERROR_HANDLING)

# Variables every output's templates may use (3.27).
TEMPLATE_VARIABLES = ("workflow_name", "status", "row_count", "duration", "run_url", "started_at", "error")

# Steps that send messages, and the one that writes data: the `risk` items (4.14) and what a dry run skips.
SENDING_TYPES = ("email", "slack", "whatsapp")
WRITING_TYPES = ("store_database",)
TRIGGERS = (("success", "On success"), ("failure", "On failure"), ("always", "Always"))


@dataclass(frozen=True)
class Option:
    value: Any
    label: str

    def out(self) -> dict[str, Any]:
        return {"value": self.value, "label": self.label}


def options(*pairs: tuple[Any, str]) -> tuple[Option, ...]:
    return tuple(Option(v, label) for v, label in pairs)


@dataclass(frozen=True)
class Field:
    """One setting of a step.

    `kind` tells the builder which control to draw: text, textarea, number, select, switch, json (a monospace
    JSON textarea), sql, code, secret (write-only), connection, dataset, file, column, columns (several columns),
    column_list (a comma-separated list typed by hand), conditions (Filter), metrics (Aggregate), field_map
    (Field Mapper), sort_keys (Sort Rows).
    """

    key: str
    label: str
    kind: str
    required: bool = False
    placeholder: str | None = None
    default: Any = None
    options: tuple[Option, ...] = ()
    help: str | None = None
    show_when: dict[str, tuple[Any, ...]] | None = None
    minimum: int | None = None
    maximum: int | None = None
    inline: bool = False  # also drawn on the node card (Database, Filter, Join)
    hints: dict[str, str] | None = None  # help that changes with another field's value (Visual Transform)
    hint_from: str | None = None
    placeholders: dict[str, str] | None = None
    language: str | None = None  # code fields: "python", "sql"

    def shown(self, config: dict[str, Any]) -> bool:
        if not self.show_when:
            return True
        return all(config.get(key) in values for key, values in self.show_when.items())

    def out(self) -> dict[str, Any]:
        found: dict[str, Any] = {
            "key": self.key,
            "label": self.label,
            "kind": self.kind,
            "required": self.required,
            "placeholder": self.placeholder,
            "default": self.default,
            "options": [o.out() for o in self.options],
        }
        extras = {
            "help": self.help,
            "show_when": {k: list(v) for k, v in self.show_when.items()} if self.show_when else None,
            "min": self.minimum,
            "max": self.maximum,
            "inline": self.inline or None,
            "hints": self.hints,
            "hint_from": self.hint_from,
            "placeholders": self.placeholders,
            "language": self.language,
        }
        found.update({k: v for k, v in extras.items() if v is not None})
        return found


@dataclass(frozen=True)
class StepType:
    type: str
    layer: str
    name: str
    description: str  # the palette text, exact (3.21)
    icon: str
    fields: tuple[Field, ...] = ()
    note: str | None = None  # Properties text instead of fields (Filter and Join are set up on their card)
    card_hint: str | None = None  # grey italic hint on the card until columns arrive
    panel_note: str | None = None  # a note shown under the fields

    @property
    def has_error_handling(self) -> bool:
        return self.layer != "input"

    def field(self, key: str) -> Field | None:
        return next((f for f in self.fields if f.key == key), None)

    def defaults(self) -> dict[str, Any]:
        return {f.key: f.default for f in self.fields if f.kind != "secret"}

    def out(self) -> dict[str, Any]:
        found: dict[str, Any] = {
            "type": self.type,
            "layer": self.layer,
            "name": self.name,
            "description": self.description,
            "icon": self.icon,
            "fields": [f.out() for f in self.fields],
            "has_error_handling": self.has_error_handling,
            "defaults": self.defaults(),
        }
        for key, value in (("note", self.note), ("card_hint", self.card_hint), ("panel_note", self.panel_note)):
            if value is not None:
                found[key] = value
        return found


def _trigger(default: str = "success") -> Field:
    return Field("trigger", "Trigger", "select", default=default, options=options(*TRIGGERS))


# --- The 17 steps, in palette order (3.21) -----------------------------------------------------------------------

API = StepType(
    "api", "input", "API", "REST, webhook, GraphQL, bearer auth", "globe-lock",
    fields=(
        Field("url", "Endpoint URL", "text", required=True, placeholder="https://api.company.com/orders"),
        Field("method", "HTTP Method", "select", default="GET", options=options(("GET", "GET"), ("POST", "POST"))),
        Field("auth_type", "Authentication Type", "select", default="none",
              options=options(("none", "None"), ("bearer", "Bearer token"), ("api_key", "API key header"),
                              ("basic", "Basic auth"))),
        Field("bearer_token", "Bearer Token", "secret", required=True, show_when={"auth_type": ("bearer",)}),
        Field("api_key_header", "Header name", "text", required=True, placeholder="X-API-Key",
              show_when={"auth_type": ("api_key",)}),
        Field("api_key", "API key", "secret", required=True, show_when={"auth_type": ("api_key",)}),
        Field("basic_user", "User", "text", required=True, show_when={"auth_type": ("basic",)}),
        Field("basic_password", "Password", "secret", required=True, show_when={"auth_type": ("basic",)}),
        Field("headers", "Request Headers (JSON format)", "json", placeholder='{ "Accept": "application/json" }'),
        Field("query", "Query Parameters (JSON format)", "json", placeholder='{ "limit": 50 }'),
        Field("body", "Request Body (JSON format)", "json", placeholder='{ "query": "{ orders { id } }" }',
              show_when={"method": ("POST",)}, help="For GraphQL, send the query as {\"query\": \"...\"}."),
        Field("timeout_seconds", "Request Timeout (Seconds)", "number", default=30, minimum=1, maximum=120),
        Field("records_path", "Records Path", "text", placeholder="data.items",
              help="Where the list of records sits in the reply. Leave it empty when the reply is the list."),
        Field("pagination", "Pagination", "select", default="none",
              options=options(("none", "None"), ("next_link", "Next link in reply"), ("page", "Page number"),
                              ("cursor", "Cursor"))),
        Field("next_link_path", "Next Link Path", "text", required=True, placeholder="links.next",
              show_when={"pagination": ("next_link",)}),
        Field("page_param", "Page Parameter", "text", default="page", show_when={"pagination": ("page",)}),
        Field("cursor_param", "Cursor Parameter", "text", default="cursor", show_when={"pagination": ("cursor",)}),
        Field("cursor_path", "Next Cursor Path", "text", required=True, placeholder="meta.next_cursor",
              show_when={"pagination": ("cursor",)}),
        Field("max_pages", "Max Pages", "number", default=10, minimum=1, maximum=50,
              show_when={"pagination": ("next_link", "page", "cursor")}),
    ),
)  # fmt: skip

UPLOAD = StepType(
    "upload", "input", "Upload", "CSV, Excel, Parquet, JSON files", "file-up",
    fields=(
        Field("file_id", "File", "file", required=True,
              placeholder="Drop a CSV, Excel, Parquet or JSON file, or browse", help="Up to 100 MB."),
        Field("sheet", "Sheet", "text", placeholder="First sheet", help="Excel files only."),
        Field("header_row", "Header row", "switch", default=True),
        Field("delimiter", "Delimiter", "select", default="auto",
              options=options(("auto", "Detect"), (",", ","), (";", ";"), ("\t", "Tab"), ("|", "|")),
              help="CSV files only."),
    ),
)  # fmt: skip

DATABASE = StepType(
    "database", "input", "Database", "Query a connected database", "database",
    fields=(
        Field("connection_id", "Select source", "connection", required=True, placeholder="Select a source",
              inline=True),
        Field("schema", "Database Schema", "text", placeholder="public", inline=True),
        Field("table", "Table", "text", placeholder="table", inline=True),
        Field("sql", "SQL Query", "sql", placeholder="SELECT * FROM orders WHERE status = 'completed'",
              language="sql", help="One SELECT. When empty, the schema and table are read whole."),
        Field("known_columns", "Known Columns", "column_list", placeholder="order_id, customer_id, amount"),
        Field("read_mode", "Read Mode", "select", default="incremental",
              options=options(("full", "Full"), ("incremental", "Incremental"))),
        Field("watermark_column", "Watermark Column", "text", required=True, placeholder="updated_at",
              show_when={"read_mode": ("incremental",)},
              help="Each run reads only rows above the largest value the last successful run read."),
    ),
)  # fmt: skip

DATASET = StepType(
    "dataset", "input", "Dataset", "Use an existing governed dataset", "table",
    fields=(
        Field("dataset_id", "Dataset", "dataset", required=True, placeholder="Select a dataset"),
        Field("columns", "Columns", "columns", default=[], placeholder="All columns"),
        Field("row_limit", "Row Limit", "number", placeholder="All rows", minimum=1),
    ),
)  # fmt: skip

VT_HINTS = {
    "filter": "Format for Filter: status = Done",
    "select": "Format for Select columns: region, revenue",
    "group_by": "Format for Group by: region",
    "aggregate": "Format for Aggregate: sum(revenue) as total",
    "sort": "Format for Sort: revenue desc",
    "limit": "Format for Limit: 100",
}
VT_PLACEHOLDERS = {"filter": "status = Done", "select": "region, revenue", "group_by": "region",
                   "aggregate": "sum(revenue) as total", "sort": "revenue desc", "limit": "100"}  # fmt: skip

VISUAL_TRANSFORM = StepType(
    "visual_transform", "processing", "Visual Transform", "Select, group, filter, aggregate", "wand-sparkles",
    fields=(
        Field("operation", "Operation", "select", default="filter",
              options=options(("filter", "Filter"), ("select", "Select columns"), ("group_by", "Group by"),
                              ("aggregate", "Aggregate"), ("sort", "Sort"), ("limit", "Limit"))),
        Field("expression", "Expression", "text", required=True, placeholder="status = Done",
              help=VT_HINTS["filter"], hints=VT_HINTS, hint_from="operation", placeholders=VT_PLACEHOLDERS),
    ),
)  # fmt: skip

PYTHON = StepType(
    "python", "processing", "Python Script", "Pandas-style custom function", "code",
    fields=(
        Field("runtime", "Runtime", "select", default="python-3.12", options=options(("python-3.12", "Python 3.12"))),
        Field("script", "Script", "code", required=True, default=PYTHON_STARTER, language="python"),
        Field("timeout_seconds", "Timeout (Seconds)", "number", default=60, minimum=1, maximum=3600),
    ),
)  # fmt: skip

FILTER_OPS = (("=", "="), ("!=", "!="), (">", ">"), (">=", ">="), ("<", "<"), ("<=", "<="),
              ("contains", "contains"), ("starts_with", "starts with"), ("is_empty", "is empty"),
              ("is_not_empty", "is not empty"), ("in_last_days", "in last N days"))  # fmt: skip
NO_VALUE_OPS = ("is_empty", "is_not_empty")

FILTER = StepType(
    "filter", "processing", "Filter", "Conditions, date windows, null rules", "filter",
    fields=(
        Field("match", "Match", "select", default="all",
              options=options(("all", "All conditions"), ("any", "Any condition")), inline=True),
        Field("conditions", "Conditions", "conditions", required=True,
              default=[{"field": None, "op": "=", "value": ""}], options=options(*FILTER_OPS), inline=True),
    ),
    note="Set the field, operator and value on this node's card in the canvas.",
    card_hint="Link an input that has columns, then pick what to filter on.",
)  # fmt: skip

JOIN_TYPES = (("inner", "Inner join"), ("left", "Left join"), ("right", "Right join"), ("full", "Full join"),
              ("union", "Union"), ("lookup", "Lookup"))  # fmt: skip

JOIN = StepType(
    "join", "processing", "Join", "Join, union, lookup, deduplicate", "git-merge",
    fields=(
        Field("join_type", "Join type", "select", default="inner", options=options(*JOIN_TYPES), inline=True),
        Field("left_key", "Left key", "column", required=True, placeholder="Left key", inline=True,
              show_when={"join_type": ("inner", "left", "right", "full", "lookup")}),
        Field("right_key", "Right key", "column", required=True, placeholder="Right key", inline=True,
              show_when={"join_type": ("inner", "left", "right", "full", "lookup")}),
    ),
    note="Set the join type and keys on this node's card in the canvas.",
    card_hint="Link two inputs that have columns to choose the join keys.",
)  # fmt: skip

AGG_FUNCTIONS = (("sum", "sum"), ("avg", "avg"), ("min", "min"), ("max", "max"), ("count", "count"),
                 ("count_distinct", "count distinct"))  # fmt: skip

AGGREGATE = StepType(
    "aggregate", "processing", "Aggregate", "Group rows and total them (sum, avg, count)", "calculator",
    fields=(
        Field("group_by", "Group By", "columns", default=[], placeholder="No grouping"),
        Field("metrics", "Metrics", "metrics", required=True, default=[{"fn": "count", "column": None, "as": "count"}],
              options=options(*AGG_FUNCTIONS)),
    ),
)  # fmt: skip

DEDUPLICATE = StepType(
    "deduplicate", "processing", "Deduplicate", "Remove duplicate records by key columns", "copy",
    fields=(
        Field("keys", "Key Columns", "columns", default=[], placeholder="All columns"),
        Field("keep", "Keep", "select", default="first", options=options(("first", "First"), ("last", "Last"))),
        Field("order_by", "Order By", "column", placeholder="Row order",
              help="Which row counts as first. Without it, the order the rows arrived in."),
    ),
)  # fmt: skip

FIELD_MAPPER = StepType(
    "field_mapper", "processing", "Field Mapper", "Pick, reorder and rename columns", "columns",
    fields=(Field("fields", "Fields", "field_map", default=[],
                  help="Keep, reorder and rename the columns that arrive."),),
)  # fmt: skip

CLEAN_ACTIONS = (("drop", "Drop rows with missing values"), ("fill_value", "Fill with value"),
                 ("fill_mean", "Fill with column mean"), ("fill_median", "Fill with column median"),
                 ("fill_previous", "Fill with previous value"))  # fmt: skip

CLEAN_NA = StepType(
    "clean_na", "processing", "Clean NA", "Fill in or drop missing (null) values", "sparkles",
    fields=(
        Field("columns", "Columns", "columns", default=[], placeholder="All columns"),
        Field("action", "Action", "select", default="drop", options=options(*CLEAN_ACTIONS)),
        Field("fill_value", "Fill Value", "text", required=True, placeholder="0",
              show_when={"action": ("fill_value",)}),
    ),
)  # fmt: skip

SORT = StepType(
    "sort", "processing", "Sort Rows", "Sort records ascending or descending", "arrow-up-down",
    fields=(
        Field("keys", "Sort Keys", "sort_keys", required=True, default=[{"column": None, "direction": "asc"}],
              options=options(("asc", "Ascending"), ("desc", "Descending"))),
        Field("nulls", "Missing values", "select", default="last",
              options=options(("last", "Last"), ("first", "First"))),
    ),
)  # fmt: skip

EMAIL = StepType(
    "email", "output", "Email", "Send report, attachment, or alert", "mail",
    fields=(
        Field("recipients", "Recipients", "text", required=True, placeholder="ops@company.com",
              help="Comma-separated, up to 50."),
        _trigger(),
        Field("subject", "Subject", "text", default="{{workflow_name}}: {{status}}"),
        Field("template", "Message Template", "textarea", placeholder="Automation completed: {{row_count}} rows"),
        Field("attachment", "Attachment", "select", default="none",
              options=options(("none", "None"), ("csv", "CSV of the result"), ("xlsx", "Excel of the result"))),
    ),
)  # fmt: skip

SLACK = StepType(
    "slack", "output", "Slack", "Post to channel with run context", "slack",
    fields=(
        Field("channel", "Channel", "text", placeholder="#data-ops",
              help="Needs the Slack bot token. With only a webhook, posts go to the channel the webhook was made for."),
        _trigger(),
        Field("template", "Message Template", "textarea",
              default="{{workflow_name}} {{status}}: {{row_count}} rows in {{duration}}"),
        Field("include_link", "Include run link", "switch", default=True),
    ),
)  # fmt: skip

WHATSAPP = StepType(
    "whatsapp", "output", "WhatsApp", "Send approved message template", "message-circle",
    fields=(
        Field("phones", "Phone Numbers", "text", required=True, placeholder="+14155550123, +919876543210",
              help="Numbers in international format, comma-separated, up to 20."),
        _trigger(),
        Field("template", "Message", "textarea", default="{{workflow_name}}: {{status}}, {{row_count}} rows"),
    ),
    panel_note="Uses the template set in Settings > Integrations. Without one, only people who messaged your number "
    "in the last 24 hours receive it.",
)  # fmt: skip

STORE_DATABASE = StepType(
    "store_database", "output", "Store to Database", "Append, replace or upsert into a table", "cloud-upload",
    fields=(
        Field("target", "Target", "select", default="connection",
              options=options(("connection", "Source"), ("dataset", "Workspace dataset (Parquet)"))),
        Field("connection_id", "Target source", "connection", required=True,
              placeholder="Select a source", show_when={"target": ("connection",)},
              help="You need owner access to the source; whoever created it has that by default."),
        Field("schema", "Schema", "text", placeholder="public", show_when={"target": ("connection",)}),
        Field("dataset_id", "Dataset", "dataset", placeholder="A new dataset named after Target Table",
              show_when={"target": ("dataset",)}),
        Field("table", "Target Table", "text", required=True, placeholder="analytics.sales_ready"),
        Field("write_mode", "Write Mode", "select", default="append",
              options=options(("append", "Append"), ("replace", "Replace"), ("upsert", "Upsert"),
                              ("create", "Create if missing"))),
        Field("primary_key", "Primary Key", "text", required=True, placeholder="id",
              show_when={"write_mode": ("upsert",)}),
    ),
)  # fmt: skip

STEPS: tuple[StepType, ...] = (
    API, UPLOAD, DATABASE, DATASET,
    VISUAL_TRANSFORM, PYTHON, FILTER, JOIN, AGGREGATE, DEDUPLICATE, FIELD_MAPPER, CLEAN_NA, SORT,
    EMAIL, SLACK, WHATSAPP, STORE_DATABASE,
)  # fmt: skip
BY_TYPE: dict[str, StepType] = {s.type: s for s in STEPS}


def get(step_type: str | None) -> StepType | None:
    return BY_TYPE.get(step_type or "")


# Values an earlier catalogue offered, read as today's so that steps saved with them still validate and run.
# The Python Script step once offered "python-3.11"; it runs in the Python Lab sandbox, which is Python 3.12.
OLD_VALUES: dict[tuple[str, str], dict[str, str]] = {("python", "runtime"): {"python-3.11": "python-3.12"}}


def current_value(step_type: str | None, key: str, value: Any) -> Any:
    """A stored setting as the catalogue offers it today (a saved "python-3.11" reads as "python-3.12")."""
    if isinstance(value, str):
        return OLD_VALUES.get((step_type or "", key), {}).get(value, value)
    return value


def layer_of(step_type: str | None) -> str | None:
    found = get(step_type)
    return found.layer if found is not None else None


def secret_fields(step_type: str | None) -> tuple[str, ...]:
    found = get(step_type)
    return tuple(f.key for f in found.fields if f.kind == "secret") if found is not None else ()


# What the API step's Authentication Type keeps secret: the one secret each type uses.
AUTH_SECRET = {"bearer": "bearer_token", "api_key": "api_key", "basic": "basic_password"}


def as_json() -> list[dict[str, Any]]:
    """`GET /workflows/catalog`: the palette as data, in palette order."""
    return [s.out() for s in STEPS]


def meta() -> dict[str, Any]:
    """The parts every node shares: layer labels, the common fields, Error Handling and template variables."""
    return {
        "layers": [
            {"key": key, "label": LAYER_LABELS[key], "band": LAYER_BANDS[key], "settings_title": LAYER_SETTINGS[key],
             "section_title": LAYER_SECTIONS[key]}
            for key in LAYERS
        ],
        "node_fields": [
            Field("name", "Node Name", "text", required=True, help="Up to 80 characters.").out(),
            Field("description", "Description", "textarea", help="Up to 300 characters.").out(),
        ],
        "error_handling": Field("error_handling", "Error Handling", "select", default="fail",
                                options=options(*ERROR_HANDLING)).out(),
        "template_variables": [f"{{{{{name}}}}}" for name in TEMPLATE_VARIABLES],
    }  # fmt: skip
