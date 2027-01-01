"""Format with Black (plan 11 sections 3.18 and 6.5): `POST /python-lab/format`.

Black with its default settings (line length 88, double quotes). The reply is `{code}`; already
formatted code comes back unchanged. Code that isn't valid Python can't be formatted: 400 `invalid_code` with the
toast text "Format needs valid Python: {message} (line {n})." and `details` {line, col} for the editor.
"""

from __future__ import annotations

import black

from app.core.envelope import ApiError
from app.pylab import checks

NEEDS_VALID = "Format needs valid Python: {message} (line {line})."
FAILED = "Black couldn't format this script: {message}"


def invalid(message: str, line: int, col: int) -> ApiError:
    return ApiError(400, "invalid_code", NEEDS_VALID.format(message=message, line=line), {"line": line, "col": col})


def format_code(code: str) -> str:
    """The code formatted by Black. Raises 400 `code_too_large` or `invalid_code`."""
    if checks.too_large(code) is not None:
        raise ApiError(400, "code_too_large", checks.TOO_LARGE)
    # Python's own parser first: its message and line are clearer than Black's "Cannot parse ...".
    _, syntax = checks.parse(code)
    if syntax is not None:
        raise invalid(syntax["message"], syntax["line"], syntax["col"])
    try:
        return black.format_str(code, mode=black.Mode())
    except black.InvalidInput as err:  # code Python accepts but Black's grammar doesn't
        raise ApiError(400, "invalid_code", FAILED.format(message=str(err).split("\n")[0])) from err
