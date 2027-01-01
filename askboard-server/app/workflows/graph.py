"""The workflow graph (plan 10 section 5.4): cleaning the nodes and edges a client sends, and the shapes the rest of
the package reads (topological order, incoming links, counts, the names the list shows).

Node: `{"id", "type", "layer", "name", "description", "position": {"x", "y"}, "config", "error_handling",
"retries"}`. Edge: `{"id", "source", "target", "order"}`; `order` tells a Join which input is left (0) and right (1).

Saving never validates the graph (drafts may be incomplete, 6.3) but it does refuse what can't be a graph at all:
something that isn't a list, a node without an id or with an unknown type, an edge to a node that isn't there.
Those are 400 `validation_error` with `details.fields` like every other form.
"""

from __future__ import annotations

import re
import secrets
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from app.core.envelope import ApiError, validation_error
from app.workflows import catalog

MAX_NODES = 50  # 4.12
MAX_NAME = 80
MAX_DESCRIPTION = 300
MAX_RETRIES = 5
ID_RE = re.compile(r"^[A-Za-z0-9_.:\-]{1,32}$")

NOT_A_LIST = "Send a list."
BAD_ID = "Use 1 to 32 letters, digits, dashes or underscores."
DUPLICATE_ID = "Two steps have the id {id}."
UNKNOWN_TYPE = "Pick one of the step types."
TOO_MANY = f"An automation can have at most {MAX_NODES} steps."
NAME_TOO_LONG = f"Use at most {MAX_NAME} characters."
DESCRIPTION_TOO_LONG = f"Use at most {MAX_DESCRIPTION} characters."
NO_SUCH_STEP = "There's no step with the id {id}."


def new_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(3)}"


def _number(value: Any, default: float = 0.0) -> float:
    try:
        found = float(value)
    except (TypeError, ValueError):
        return default
    return found if found == found and abs(found) < 1e9 else default  # NaN and absurd values


def clean_config(step: catalog.StepType, raw: Any) -> dict[str, Any]:
    """The step's settings with defaults for anything missing. Unknown keys are dropped; `secret_ref` is kept for
    the service to resolve, and secret fields are kept for it to move into `workflow_secrets`."""
    given = raw if isinstance(raw, dict) else {}
    config: dict[str, Any] = {}
    for field in step.fields:
        if field.key in given:
            config[field.key] = catalog.current_value(step.type, field.key, given[field.key])
        elif field.kind != "secret":
            config[field.key] = _copy(field.default)
    if "secret_ref" in given:
        config["secret_ref"] = given["secret_ref"]
    return config


def current_nodes(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Stored steps as the catalogue offers them today (`catalog.OLD_VALUES`), for replies. The stored graph
    keeps its values until the next save, which cleans them the same way."""
    out: list[dict[str, Any]] = []
    for node in nodes:
        config = node.get("config")
        if isinstance(config, dict):
            current = {key: catalog.current_value(node.get("type"), key, value) for key, value in config.items()}
            if current != config:
                node = {**node, "config": current}
        out.append(node)
    return out


def _copy(value: Any) -> Any:
    if isinstance(value, list):
        return [_copy(v) for v in value]
    if isinstance(value, dict):
        return {k: _copy(v) for k, v in value.items()}
    return value


def clean_nodes(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise validation_error({"nodes": NOT_A_LIST})
    if len(raw) > MAX_NODES:
        raise validation_error({"nodes": TOO_MANY})
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for index, item in enumerate(raw):
        where = f"nodes.{index}"
        if not isinstance(item, dict):
            raise validation_error({where: "Each step must be an object."})
        node_id = item.get("id")
        if not isinstance(node_id, str) or not ID_RE.match(node_id):
            raise validation_error({f"{where}.id": BAD_ID})
        if node_id in seen:
            raise validation_error({f"{where}.id": DUPLICATE_ID.format(id=node_id)})
        seen.add(node_id)
        step = catalog.get(item.get("type"))
        if step is None:
            raise validation_error({f"{where}.type": UNKNOWN_TYPE})
        name = " ".join(str(item.get("name") or "").split()) or step.name
        if len(name) > MAX_NAME:
            raise validation_error({f"{where}.name": NAME_TOO_LONG})
        description = item.get("description")
        description = step.description if description is None else str(description).strip()
        if len(description) > MAX_DESCRIPTION:
            raise validation_error({f"{where}.description": DESCRIPTION_TOO_LONG})
        raw_position = item.get("position")
        position: dict[str, Any] = raw_position if isinstance(raw_position, dict) else {}
        handling = item.get("error_handling")
        if step.layer == "input" or handling not in catalog.ERROR_HANDLING_VALUES:
            handling = "fail"
        retries = item.get("retries")
        if retries is not None:
            try:
                retries = max(0, min(MAX_RETRIES, int(retries)))
            except (TypeError, ValueError):
                retries = None
        out.append(
            {
                "id": node_id,
                "type": step.type,
                "layer": step.layer,
                "name": name,
                "description": description,
                "position": {"x": _number(position.get("x")), "y": _number(position.get("y"))},
                "config": clean_config(step, item.get("config")),
                "error_handling": handling,
                "retries": retries,
            }
        )
    return out


def clean_edges(raw: Any, nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise validation_error({"edges": NOT_A_LIST})
    ids = {n["id"] for n in nodes}
    used_ids: set[str] = set()
    per_target: dict[str, int] = defaultdict(int)
    out: list[dict[str, Any]] = []
    for index, item in enumerate(raw):
        where = f"edges.{index}"
        if not isinstance(item, dict):
            raise validation_error({where: "Each link must be an object."})
        source, target = item.get("source"), item.get("target")
        for key, value in (("source", source), ("target", target)):
            if not isinstance(value, str) or value not in ids:
                raise validation_error({f"{where}.{key}": NO_SUCH_STEP.format(id=value)})
        edge_id = item.get("id")
        if not isinstance(edge_id, str) or not edge_id or len(edge_id) > 64 or edge_id in used_ids:
            edge_id = new_id("e")
        used_ids.add(edge_id)
        order = item.get("order")
        if not isinstance(order, int) or isinstance(order, bool):
            order = per_target[str(target)]
        per_target[str(target)] += 1
        out.append({"id": edge_id, "source": source, "target": target, "order": order})
    return out


# --- Reading a graph ---------------------------------------------------------------------------------------------


@dataclass
class Graph:
    nodes: list[dict[str, Any]]
    edges: list[dict[str, Any]]

    def __post_init__(self) -> None:
        self.by_id = {n["id"]: n for n in self.nodes}
        self.index = {n["id"]: i for i, n in enumerate(self.nodes)}

    def node(self, node_id: str) -> dict[str, Any] | None:
        return self.by_id.get(node_id)

    def name(self, node_id: str) -> str:
        node = self.by_id.get(node_id)
        return str(node["name"]) if node else node_id

    def of_layer(self, layer: str) -> list[dict[str, Any]]:
        return [n for n in self.nodes if n.get("layer") == layer]

    def incoming(self, node_id: str) -> list[dict[str, Any]]:
        """Links into a step, left (order 0) first."""
        found = [(e, i) for i, e in enumerate(self.edges) if e["target"] == node_id]
        found.sort(key=lambda pair: (pair[0].get("order", 0), pair[1]))
        return [e for e, _ in found]

    def upstream(self, node_id: str) -> list[str]:
        return [e["source"] for e in self.incoming(node_id)]

    def downstream(self, node_id: str) -> list[str]:
        return [e["target"] for e in self.edges if e["source"] == node_id]

    def order(self) -> list[str] | None:
        """Topological order (steps first in the list go first among equals), or None when there is a loop."""
        indegree = {n["id"]: 0 for n in self.nodes}
        for edge in self.edges:
            if edge["target"] in indegree and edge["source"] in indegree:
                indegree[edge["target"]] += 1
        ready = sorted((nid for nid, d in indegree.items() if d == 0), key=self.index.__getitem__)
        out: list[str] = []
        while ready:
            current = ready.pop(0)
            out.append(current)
            for target in self.downstream(current):
                if target not in indegree:
                    continue
                indegree[target] -= 1
                if indegree[target] == 0:
                    ready.append(target)
                    ready.sort(key=self.index.__getitem__)
        return out if len(out) == len(self.nodes) else None

    def loop(self) -> tuple[str, str] | None:
        """Two neighbouring steps on a loop, for "The automation has a loop between {a} and {b}"."""
        for edge in self.edges:
            if edge["source"] == edge["target"]:
                return edge["source"], edge["target"]
        state: dict[str, int] = {}

        def visit(node_id: str) -> tuple[str, str] | None:
            state[node_id] = 1
            for target in self.downstream(node_id):
                if state.get(target) == 1:
                    return node_id, target
                if target not in state:
                    found = visit(target)
                    if found:
                        return found
            state[node_id] = 2
            return None

        for node in self.nodes:
            if node["id"] not in state:
                found = visit(node["id"])
                if found:
                    return found
        return None

    def reachable_from(self, starts: list[str], forward: bool = True) -> set[str]:
        seen: set[str] = set()
        todo = list(starts)
        while todo:
            current = todo.pop()
            if current in seen:
                continue
            seen.add(current)
            todo.extend(self.downstream(current) if forward else self.upstream(current))
        return seen

    def names_by_layer(self) -> dict[str, list[str]]:
        found: dict[str, list[str]] = {layer: [] for layer in catalog.LAYERS}
        for node in self.nodes:
            found.setdefault(str(node.get("layer")), []).append(str(node.get("name")))
        return found


def counts(nodes: list[dict[str, Any]]) -> dict[str, int]:
    found = {layer: 0 for layer in catalog.LAYERS}
    for node in nodes:
        layer = str(node.get("layer"))
        if layer in found:
            found[layer] += 1
    return found


def not_a_graph(message: str) -> ApiError:
    return validation_error({"nodes": message})
