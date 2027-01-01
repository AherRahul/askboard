"""Live checks of a script (plan 11 sections 3.9, 4.6 and 6.4): `POST /python-lab/validate`.

The editor calls it on load and 800 ms after typing stops, and draws `errors` as red squiggles and `warnings` as
orange ones, so every item carries a line and a column (both 1-based, as Monaco counts). The reply is
`{valid, errors, warnings, imports, missing_packages, outputs_detected}`:

- `errors`: the syntax error `ast.parse` finds, and code over 20,000 bytes (marked on the line that crosses it);
- `imports`: top-level module names, in the order they first appear (`import os.path` gives `os`; relative imports
  are left out; `__import__("x")` and `importlib.import_module("x")` with a literal name count too);
- `missing_packages`: imports that are neither standard library nor installed in the sandbox image (app.pylab.packages).
  The check reads the image's own package list, so an installed package such as pandas is never listed (4.15);
- `outputs_detected`: the literal names passed to `lab.output(...)`;
- `warnings`: modules for the network or other programs (they can't work in the sandbox), imports that aren't
  installed, and a script with neither `lab.output` nor a `df` (it would show nothing).

Every environment runs the base image in this build (4.7, see app/pylab/environments.py), so `environment_id`
doesn't change what is installed.
"""

from __future__ import annotations

import ast
from typing import Any

from app.pylab import constants as c
from app.pylab import packages

# Modules for the network or for starting programs: none of them can work in the sandbox (4.4, 4.6).
NETWORK_MODULES = frozenset(
    {"socket", "ssl", "urllib", "urllib3", "requests", "httpx", "aiohttp", "http", "ftplib", "smtplib", "subprocess"}
)
NO_NETWORK = "{module}: network and other programs aren't available in the Python editor."
NOT_INSTALLED = "{module} isn't installed in the Python editor."
SHOWS_NOTHING = 'This script doesn\'t show anything. Use lab.output("name", df).'
TOO_LARGE = f"The script is longer than {c.MAX_CODE_BYTES:,} bytes."
TOO_DEEP = "The script is nested too deeply to read."

Issue = dict[str, Any]


def issue(line: int | None, col: int | None, message: str) -> Issue:
    return {"line": max(1, int(line or 1)), "col": max(1, int(col or 1)), "message": message}


def code_bytes(code: str) -> int:
    return len(code.encode("utf-8"))


def too_large(code: str) -> Issue | None:
    """The size error, on the line where the script crosses the limit; None when it fits."""
    if code_bytes(code) <= c.MAX_CODE_BYTES:
        return None
    total = 0
    for number, line in enumerate(code.splitlines(keepends=True), start=1):
        total += len(line.encode("utf-8"))
        if total > c.MAX_CODE_BYTES:
            return issue(number, 1, TOO_LARGE)
    return issue(1, 1, TOO_LARGE)


def parse(code: str) -> tuple[ast.Module | None, Issue | None]:
    """The syntax tree, or the error `ast.parse` raised as an issue (the message as Python words it)."""
    try:
        return ast.parse(code, filename="<python_lab>"), None
    except SyntaxError as err:  # IndentationError and TabError are SyntaxErrors too
        return None, issue(err.lineno, err.offset, err.msg)
    except ValueError as err:  # "source code string cannot contain null bytes"
        return None, issue(1, 1, str(err))
    except (RecursionError, MemoryError):
        return None, issue(1, 1, TOO_DEEP)


def _literal(node: ast.AST | None) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _dynamic_import(node: ast.Call) -> str | None:
    """`__import__("socket")` or `importlib.import_module("socket")`: the literal module name."""
    func = node.func
    named = (isinstance(func, ast.Name) and func.id == "__import__") or (
        isinstance(func, ast.Attribute) and func.attr == "import_module"
    )
    return _literal(node.args[0]) if named and node.args else None


def imports_of(tree: ast.Module) -> list[tuple[str, int, int]]:
    """(top-level module, line, col) of every import, in source order, each module once."""
    found: list[tuple[str, int, int]] = []
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        elif isinstance(node, ast.Call) and (dynamic := _dynamic_import(node)):
            names = [dynamic]
        for name in names:
            top = name.split(".")[0].strip()
            if top:
                found.append((top, getattr(node, "lineno", 1), getattr(node, "col_offset", 0) + 1))
    found.sort(key=lambda item: (item[1], item[2]))
    seen: set[str] = set()
    unique = []
    for item in found:
        if item[0] not in seen:
            seen.add(item[0])
            unique.append(item)
    return unique


def _is_lab_output(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "output"
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "lab"
    )


def outputs_of(tree: ast.Module) -> tuple[list[str], bool]:
    """The literal names given to `lab.output(...)` in source order, and whether it is called at all."""
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and _is_lab_output(n)]
    calls.sort(key=lambda n: (n.lineno, n.col_offset))
    names: list[str] = []
    for call in calls:
        first = call.args[0] if call.args else next((k.value for k in call.keywords if k.arg == "name"), None)
        name = _literal(first)
        if name is not None and name not in names:
            names.append(name)
    return names, bool(calls)


def assigns_df(tree: ast.Module) -> bool:
    """Whether a `df` is bound anywhere (assignment, loop, with, walrus...): the output shown without lab.output."""
    return any(isinstance(n, ast.Name) and n.id == "df" and isinstance(n.ctx, ast.Store) for n in ast.walk(tree))


def validate(code: str) -> dict[str, Any]:
    """The 6.4 reply for this code."""
    errors: list[Issue] = []
    warnings: list[Issue] = []
    size = too_large(code)
    if size is not None:
        errors.append(size)
    tree, syntax = parse(code)
    if syntax is not None:
        errors.append(syntax)
    imports: list[str] = []
    missing: list[str] = []
    outputs: list[str] = []
    if tree is not None:
        installed = packages.available()
        for module, line, col in imports_of(tree):
            imports.append(module)
            absent = packages.is_missing(module, installed)
            if absent:
                missing.append(module)
            # One warning per import: the network one says more than "not installed" (requests may be neither).
            if module in NETWORK_MODULES:
                warnings.append(issue(line, col, NO_NETWORK.format(module=module)))
            elif absent:
                warnings.append(issue(line, col, NOT_INSTALLED.format(module=module)))
        outputs, calls_output = outputs_of(tree)
        if not calls_output and not assigns_df(tree):
            warnings.append(issue(1, 1, SHOWS_NOTHING))
    errors.sort(key=lambda i: (i["line"], i["col"]))
    warnings.sort(key=lambda i: (i["line"], i["col"]))
    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "imports": imports,
        "missing_packages": missing,
        "outputs_detected": outputs,
    }
