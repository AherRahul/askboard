"""The packages the Python Lab sandbox image has (plan 11 sections 4.4, 4.6 and 4.7).

The runtime image is built from `pylab-runtime/`, whose `requirements.txt` pins every package as `name==version`
(`#` comments allowed). The API can't look inside the image (it has no Docker access), so it reads that file: the
same list the image was built from. Two things use it:

- live checks (`POST /python-lab/validate`): an import is "missing" when it is neither in the standard library nor
  installed in the image (our build checks the image's list, so pandas is never missing, 4.6);
- runtime environments (4.7): this build doesn't build an image per environment (the Docker proxy refuses image
  builds and runs have no network to install from), so an environment may pin only packages the image already has,
  at the image's versions.

The file is read again when it changes (agents and developers edit it while the API runs); a missing file gives an
empty list. Tests replace `base_packages` with monkeypatch.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# askboard-server/pylab-runtime/requirements.txt (the app is mounted at /code in compose, so the same path there).
REQUIREMENTS = Path(__file__).resolve().parents[2] / "pylab-runtime" / "requirements.txt"

# Import names whose distribution (pip) name differs. Only the ones a data script plausibly imports.
DIST_OF_IMPORT: dict[str, str] = {
    "sklearn": "scikit-learn",
    "skimage": "scikit-image",
    "PIL": "pillow",
    "yaml": "pyyaml",
    "dateutil": "python-dateutil",
    "bs4": "beautifulsoup4",
    "cv2": "opencv-python",
    "attr": "attrs",
    "mpl_toolkits": "matplotlib",
    "pylab": "matplotlib",
    "fontTools": "fonttools",
    "dotenv": "python-dotenv",
    "jwt": "pyjwt",
}

# Packages that come with a pinned one even when requirements.txt lists only the top-level pins: importing them works
# in the sandbox, so live checks don't call them missing. They can't be pinned (their version isn't in the list).
BUNDLED_WITH: dict[str, tuple[str, ...]] = {
    "pandas": ("python-dateutil", "tzdata"),
    "matplotlib": ("contourpy", "cycler", "fonttools", "kiwisolver", "packaging", "pillow", "pyparsing"),
    "seaborn": ("matplotlib",),
    "scikit-learn": ("joblib", "threadpoolctl", "scipy"),
    "statsmodels": ("patsy", "packaging", "scipy"),
    "plotly": ("narwhals", "packaging", "tenacity"),
}

# Names the sandbox gives every script without an install: the `lab` module (section 4.8).
SANDBOX_MODULES = frozenset({"lab"})

_LINE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*==\s*([A-Za-z0-9.+!_-]+)\s*$")
_cache: tuple[float, dict[str, str]] | None = None


def canonical(name: str) -> str:
    """A distribution name compared the way pip compares them (PEP 503): `Scikit_Learn` is `scikit-learn`."""
    return re.sub(r"[-_.]+", "-", name.strip()).lower()


def parse(text: str) -> dict[str, str]:
    """`name==version` lines (comments, blank lines, environment markers and extras allowed) as {canonical: version}.
    Lines in another form (`>=`, URLs, options) are skipped: the image pins exact versions."""
    found: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].split(";", 1)[0].strip()
        match = _LINE.match(line)
        if match:
            found[canonical(match.group(1))] = match.group(2)
    return found


def base_packages() -> dict[str, str]:
    """The image's packages, {canonical name: version}; empty while the file doesn't exist."""
    global _cache
    try:
        mtime = REQUIREMENTS.stat().st_mtime
    except OSError:
        return {}
    if _cache is None or _cache[0] != mtime:
        try:
            _cache = (mtime, parse(REQUIREMENTS.read_text(encoding="utf-8")))
        except OSError:
            return {}
    return dict(_cache[1])


def available() -> set[str]:
    """Distribution names a script can import: the pinned ones and what comes with them."""
    pinned = set(base_packages())
    out = set(pinned)
    for parent, extras in BUNDLED_WITH.items():
        if parent in pinned:
            out.update(extras)
    return out


def dist_of(import_name: str) -> str:
    """The distribution that provides a top-level import name (`sklearn` -> `scikit-learn`)."""
    return canonical(DIST_OF_IMPORT.get(import_name, import_name))


def is_stdlib(import_name: str) -> bool:
    return import_name in sys.stdlib_module_names or import_name in sys.builtin_module_names


def is_missing(import_name: str, installed: set[str] | None = None) -> bool:
    """Neither standard library, nor the sandbox's own `lab`, nor installed in the image."""
    if is_stdlib(import_name) or import_name in SANDBOX_MODULES:
        return False
    return dist_of(import_name) not in (installed if installed is not None else available())
