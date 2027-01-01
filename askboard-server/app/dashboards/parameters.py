"""What-if parameters (plan 05 4.12, built in plan 13 part E).

What-if parameters let a viewer try out scenarios, such as another discount rate, by moving a slider,
picking from a dropdown or typing a value. A dashboard keeps its parameters in `settings.parameters`:

    {"key": "discount", "label": "Discount", "control": "slider" | "dropdown" | "input",
     "type": "number" | "text", "default": 0.1, "min": 0, "max": 0.5, "step": 0.05, "options": [...]}

A chart's own calculated field (Phase 04 f(x)) uses one as `{{param.discount}}`. When a dashboard runs its
tiles, the viewer's values (the data call's `parameters`) are checked against the definitions (a value that
doesn't fit falls back to the default), and each token is written into the formula as a literal before the
formula is translated: a number as `(0.15)`, text as `'text'` with quotes doubled. The formula language then
parses it like anything typed by hand, so a value can never become SQL of its own. Tokens nobody gives a value
(the chart editor, a parameter that was deleted) become NULL, so a chart still runs outside its dashboard.
"""

from __future__ import annotations

import math
import re
from typing import Any

from app.core.envelope import validation_error

TOKEN = re.compile(r"\{\{\s*param\.([A-Za-z_][A-Za-z0-9_]{0,39})\s*\}\}")
KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,39}$")
CONTROLS = ("slider", "dropdown", "input")
TYPES = ("number", "text")
MAX_PARAMETERS = 20
MAX_OPTIONS = 50
LABEL_MAX = 60
TEXT_MAX = 200


# --- Definitions (checked on save) --------------------------------------------------------------------------------


def _number(value: Any) -> float | int | None:
    """A finite number, or None. Whole numbers stay ints so `{{param.n}}` writes `(5)`, not `(5.0)`."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return (int(value) if value.is_integer() else value) if math.isfinite(value) else None
    if isinstance(value, str):
        try:
            parsed = float(value.strip())
        except ValueError:
            return None
        return _number(parsed)
    return None


def _text(value: Any) -> str | None:
    if value is None or isinstance(value, (dict, list)):
        return None
    # Square brackets name columns in the formula language; a value never does.
    return str(value).replace("[", "").replace("]", "")[:TEXT_MAX]


def clean_definitions(raw: Any) -> list[dict[str, Any]]:
    """`settings.parameters` as saved: every rule of 4.12 checked, with the field's own message."""
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise validation_error({"settings.parameters": "Parameters are a list."})
    if len(raw) > MAX_PARAMETERS:
        raise validation_error({"settings.parameters": f"A board can have up to {MAX_PARAMETERS} parameters."})
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, item in enumerate(raw):
        where = f"settings.parameters.{i}"
        if not isinstance(item, dict):
            raise validation_error({where: "Each parameter is an object."})
        key = str(item.get("key") or "").strip()
        if not KEY.match(key):
            raise validation_error(
                {f"{where}.key": "Use letters, digits and _ for the key, starting with a letter (up to 40)."}
            )
        if key.lower() in seen:
            raise validation_error({f"{where}.key": f'Another parameter is already called "{key}".'})
        seen.add(key.lower())
        label = str(item.get("label") or "").strip()
        if not label or len(label) > LABEL_MAX:
            raise validation_error({f"{where}.label": f"Give the parameter a label (up to {LABEL_MAX} characters)."})
        control = item.get("control")
        if control not in CONTROLS:
            raise validation_error({f"{where}.control": "Pick a slider, a dropdown or an input."})
        kind = item.get("type")
        if kind not in TYPES:
            raise validation_error({f"{where}.type": "Pick number or text."})
        clean: dict[str, Any] = {"key": key, "label": label, "control": control, "type": kind}

        if control == "slider":
            if kind != "number":
                raise validation_error({f"{where}.type": "A slider needs a number parameter."})
            low, high, step = _number(item.get("min")), _number(item.get("max")), _number(item.get("step"))
            if low is None or high is None or low >= high:
                raise validation_error({f"{where}.max": "The maximum must be more than the minimum."})
            if step is None or step <= 0 or step > high - low:
                raise validation_error({f"{where}.step": "The step must be more than 0 and fit between min and max."})
            clean.update({"min": low, "max": high, "step": step})
        elif control == "dropdown":
            raw_options = item.get("options")
            if not isinstance(raw_options, list) or not raw_options or len(raw_options) > MAX_OPTIONS:
                raise validation_error({f"{where}.options": f"Give the dropdown 1 to {MAX_OPTIONS} options."})
            convert = _number if kind == "number" else _text
            options = [convert(o) for o in raw_options]
            if any(o is None or o == "" for o in options):
                message = "Every option must be a number." if kind == "number" else "Options can't be empty."
                raise validation_error({f"{where}.options": message})
            clean["options"] = list(dict.fromkeys(options))
        elif kind == "number":
            for side in ("min", "max"):
                if item.get(side) not in (None, ""):
                    bound = _number(item.get(side))
                    if bound is None:
                        raise validation_error({f"{where}.{side}": "Use a number."})
                    clean[side] = bound
            if "min" in clean and "max" in clean and clean["min"] > clean["max"]:
                raise validation_error({f"{where}.max": "The maximum must be at least the minimum."})

        default = _fit(clean, item.get("default"))
        if default is None:
            raise validation_error({f"{where}.default": "Give a default that fits the parameter."})
        clean["default"] = default
        out.append(clean)
    return out


def definitions(settings: Any) -> list[dict[str, Any]]:
    """The parameters of a stored document, skipping any that no longer pass (never raises)."""
    raw = settings.get("parameters") if isinstance(settings, dict) else None
    out = []
    for item in raw if isinstance(raw, list) else []:
        try:
            out.extend(clean_definitions([item]))
        except Exception:  # noqa: S112 - an old, broken definition is left out, not fatal
            continue
    return out


# --- Values (each data call) --------------------------------------------------------------------------------------


def _fit(definition: dict[str, Any], value: Any) -> Any:
    """The value as this parameter takes it, or None when it doesn't fit."""
    if definition["type"] == "number":
        number = _number(value)
        if number is None:
            return None
        if definition["control"] == "dropdown":
            return number if number in definition["options"] else None
        low, high = definition.get("min"), definition.get("max")
        if low is not None and number < low:
            return low
        if high is not None and number > high:
            return high
        return number
    text = _text(value)
    if text is None:
        return None
    if definition["control"] == "dropdown" and text not in definition["options"]:
        return None
    return text


def resolve(defs: list[dict[str, Any]], sent: Any) -> dict[str, Any]:
    """Every parameter's value for this call: what the viewer sent when it fits, else the default."""
    given = sent if isinstance(sent, dict) else {}
    out: dict[str, Any] = {}
    for definition in defs:
        value = _fit(definition, given.get(definition["key"])) if definition["key"] in given else None
        out[definition["key"]] = definition["default"] if value is None else value
    return out


def literal(value: Any) -> str:
    """A value written in the formula language: a number in brackets, text in single quotes, else NULL."""
    if value is None:
        return "NULL"
    number = _number(value) if not isinstance(value, str) else None
    if number is not None:
        return f"({number!r})"
    text = _text(value)
    return "NULL" if text is None else "'" + text.replace("'", "''") + "'"


def substitute(formula: str, values: dict[str, Any]) -> str:
    """`{{param.key}}` -> the value's literal; keys without a value -> NULL."""
    return TOKEN.sub(lambda m: literal(values.get(m.group(1))), formula)


def apply(config: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    """A chart config with its calculated fields' tokens filled in (the stored config is left as it is)."""
    fields = config.get("calculatedFields")
    if not isinstance(fields, list) or not any(
        isinstance(f, dict) and TOKEN.search(str(f.get("formula") or "")) for f in fields
    ):
        return config
    filled = [
        {**f, "formula": substitute(str(f.get("formula") or ""), values)} if isinstance(f, dict) else f for f in fields
    ]
    return {**config, "calculatedFields": filled}


def used_keys(config: dict[str, Any]) -> set[str]:
    """The parameter keys a chart config's calculated fields mention."""
    keys: set[str] = set()
    for f in config.get("calculatedFields") or []:
        if isinstance(f, dict):
            keys.update(TOKEN.findall(str(f.get("formula") or "")))
    return keys
