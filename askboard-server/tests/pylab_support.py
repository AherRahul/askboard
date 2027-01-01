"""Helpers for the Python Lab run tests (plan 11 section 7, Tests).

- `LocalBackend` stands in for Docker where there is none (the `api` container): it runs the real harness
  (pylab-runtime/lab/harness.py) as a plain subprocess, without its guards (no seccomp filter, no file-size cap: those
  can only go into a throw-away process, and the harness refuses to drop them as the sandbox user). Everything
  around the container (inputs, the watchdog, collecting, the API) is the real code.
- `ScriptedBackend` plays a container that exits with a given code, writes given files, or never ends, for the
  outcomes a subprocess can't show (the memory ceiling, a sandbox that won't start).
- `run_and_wait`, `wait` and friends drive the API like the page does.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import IO, Any

import pytest

from app.config import get_settings
from app.pylab import sandbox
from tests.conftest import Api, data

HARNESS = Path(__file__).resolve().parents[1] / "pylab-runtime" / "lab" / "harness.py"
STARTER = (
    "import pandas as pd\n"
    "\n"
    '# Each SQL source is a DataFrame named after its alias, also reachable as tables["<alias>"]\n'
    "# For example:\n"
    '# df = user  # same as df = tables["user"]\n'
    "# Send a DataFrame to the results, to chart it or save it as a dataset:\n"
    "df = pd.DataFrame({\n"
    '    "greeting": ["Hello from the Python editor", "Runs in a sandbox"],\n'
    '    "version": ["Python 3.12", "pandas + Parquet"]\n'
    "})\n"
    "\n"
    'lab.output("summary", df)\n'
)
STAGED = (
    "import pandas as pd\n"
    "\n"
    'df = sales.groupby(["region", "category"], as_index=False)["revenue"].sum()\n'
    'df = df.sort_values("revenue", ascending=False)\n'
    'lab.output("revenue_by_region", df)\n'
    "print(df.head())\n"
)
ERROR = 'import pandas as pd\nraise ValueError("study: show me an error")\n'
DONE = ("succeeded", "failed", "cancelled")


class LocalBackend:
    """The harness as a subprocess of the test process (see the module docstring)."""

    local_paths = True

    def __init__(self) -> None:
        self.procs: dict[str, tuple[subprocess.Popen[bytes], IO[bytes], Path]] = {}
        self.lock = threading.Lock()

    def start(self, spec: sandbox.ContainerSpec) -> str:
        home = spec.out_dir.parent / "home"
        home.mkdir(exist_ok=True)
        raw = spec.out_dir.parent / "raw.log"
        handle = raw.open("wb")
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(home), "LAB_GUARDS": "off", "MPLBACKEND": "Agg",
               "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}  # fmt: skip
        proc = subprocess.Popen(  # noqa: S603 - the repo's own harness with the test's own spec
            [sys.executable, "-I", str(HARNESS), str(spec.in_dir / "spec.json")],
            env=env,
            cwd=home,
            stdout=handle,
            stderr=subprocess.STDOUT,
        )
        container_id = f"local-{spec.job_id}"
        with self.lock:
            self.procs[container_id] = (proc, handle, raw)
        return container_id

    def _proc(self, container_id: str) -> subprocess.Popen[bytes] | None:
        with self.lock:
            found = self.procs.get(container_id)
        return found[0] if found else None

    def poll(self, container_id: str) -> sandbox.Exited | None:
        proc = self._proc(container_id)
        if proc is None:
            return sandbox.Exited(exit_code=-1)
        code = proc.poll()
        if code is None:
            return None
        return sandbox.Exited(exit_code=code if code >= 0 else 128 - code)

    def kill(self, container_id: str) -> None:
        proc = self._proc(container_id)
        if proc is not None and proc.poll() is None:
            proc.kill()

    def logs(self, container_id: str) -> str:
        with self.lock:
            found = self.procs.get(container_id)
        return found[2].read_text(encoding="utf-8", errors="replace") if found and found[2].exists() else ""

    def remove(self, container_id: str) -> None:
        with self.lock:
            found = self.procs.pop(container_id, None)
        if found is None:
            return
        proc, handle, _ = found
        if proc.poll() is None:
            proc.kill()
        proc.wait(timeout=10)
        handle.close()

    def remove_job(self, job_id: str) -> int:
        self.remove(f"local-{job_id}")
        return 0

    def sweep(self) -> int:
        return 0


class ScriptedBackend:
    """A container that writes `files` into out/ and then exits with `exit_code` (or never ends with `hang`)."""

    local_paths = True

    def __init__(
        self,
        *,
        exit_code: int = 0,
        oom_killed: bool = False,
        files: dict[str, Any] | None = None,
        hang: bool = False,
        unavailable: bool = False,
        sparse_bytes: int = 0,
    ) -> None:
        self.exit_code = exit_code
        self.oom_killed = oom_killed
        self.files = files or {}
        self.hang = hang
        self.unavailable = unavailable
        self.sparse_bytes = sparse_bytes
        self.killed: set[str] = set()
        self.removed: set[str] = set()

    def start(self, spec: sandbox.ContainerSpec) -> str:
        if self.unavailable:
            raise sandbox.SandboxUnavailable("no image")
        for name, value in self.files.items():
            path = spec.out_dir / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(value, bytes):
                path.write_bytes(value)
            elif isinstance(value, str):
                path.write_text(value, encoding="utf-8")
            else:
                path.write_text(json.dumps(value), encoding="utf-8")
        if self.sparse_bytes:
            with (spec.out_dir / "big.bin").open("wb") as handle:
                handle.truncate(self.sparse_bytes)
        return f"scripted-{spec.job_id}"

    def poll(self, container_id: str) -> sandbox.Exited | None:
        if container_id in self.killed:
            return sandbox.Exited(exit_code=137)
        if self.hang:
            return None
        return sandbox.Exited(exit_code=self.exit_code, oom_killed=self.oom_killed)

    def kill(self, container_id: str) -> None:
        self.killed.add(container_id)

    def logs(self, container_id: str) -> str:
        return "scripted"

    def remove(self, container_id: str) -> None:
        self.removed.add(container_id)

    def remove_job(self, job_id: str) -> int:
        return 0

    def sweep(self) -> int:
        return 0


# --- Fixtures ----------------------------------------------------------------------------------------------------


def wait_for_runner_threads(timeout: float = 60.0) -> None:
    """Runs started inline must end before the test's tables are emptied."""
    deadline = time.monotonic() + timeout
    for thread in [t for t in threading.enumerate() if t.name.startswith("pylab-")]:
        thread.join(max(0.1, deadline - time.monotonic()))


# The fixtures' functions are named apart from the fixtures, so a test module can import them (which is how it gets
# them) without its tests' `inline` and `local` parameters shadowing the import.
@pytest.fixture(name="inline")
def inline_fixture(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    """Runs start in a thread of the test process; job folders go to a throw-away folder unless the test runs where
    the work volume is (the pyrunner container, DOCKER_HOST set)."""
    settings = get_settings()
    monkeypatch.setattr(settings, "pylab_runner", "inline")
    if not os.environ.get("DOCKER_HOST"):
        monkeypatch.setattr(settings, "pylab_work", str(tmp_path / "work"))
    yield
    wait_for_runner_threads()


@pytest.fixture(name="local")
def local_fixture(inline: None) -> Iterator[LocalBackend]:
    backend = LocalBackend()
    sandbox.set_backend(backend)
    yield backend
    wait_for_runner_threads()
    sandbox.set_backend(None)


def use(backend: Any) -> None:
    sandbox.set_backend(backend)


# --- Driving the API ---------------------------------------------------------------------------------------------


def submit(api: Api, code: str, inputs: list[dict[str, Any]] | None = None, **extra: Any) -> Any:
    body: dict[str, Any] = {"code": code, **extra}
    if inputs is not None:
        body["inputs"] = inputs
    return api.post("/python-lab/run", json=body)


def job(api: Api, job_id: str) -> dict[str, Any]:
    return dict(data(api.get(f"/python-lab/jobs/{job_id}")))


def wait(api: Api, job_id: str, timeout: float = 60.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        found = job(api, job_id)
        if found["status"] in DONE:
            return found
        assert time.monotonic() < deadline, found
        time.sleep(0.1)


def wait_for(api: Api, job_id: str, status: str, timeout: float = 30.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        found = job(api, job_id)
        if found["status"] == status:
            return found
        assert found["status"] not in DONE or status in DONE, found
        assert time.monotonic() < deadline, found
        time.sleep(0.1)


def run_and_wait(
    api: Api, code: str, inputs: list[dict[str, Any]] | None = None, timeout: float = 60.0, **extra: Any
) -> dict[str, Any]:
    response = submit(api, code, inputs, **extra)
    assert response.status_code == 202, response.text
    return wait(api, data(response)["job_id"], timeout)


def log_texts(api: Api, job_id: str) -> list[str]:
    return [item["text"] for item in data(api.get(f"/python-lab/jobs/{job_id}/logs?limit=5000"))["items"]]


def outputs(api: Api, job_id: str) -> list[dict[str, Any]]:
    return list(data(api.get(f"/python-lab/jobs/{job_id}/artifacts")))


def sql_input(connection_id: int, sql: str, alias: str = "sales", **extra: Any) -> dict[str, Any]:
    return {"alias": alias, "type": "sql", "connection_id": connection_id, "sql": sql, "schema": None,
            "row_limit": 10_000, **extra}  # fmt: skip
