"""The sandbox container of one Python Lab run, and its watchdog (plan 11 section 4.4, steps 5, 7 and 9).

Every run gets a throw-away container from the runtime image (pylab-runtime/, `algoinsight-pylab:base`) with the
settings of the 4.4 table: no network, memory = memory + swap, a CPU quota, 64 processes, a read-only root with a
64 MB `noexec,nosuid` /tmp, the job's own `in/` (read-only) and `out/` folders of the work volume as /job/in and
/job/out (volume sub-paths: it can't see any other job's), user 10001:10001, every capability dropped,
no-new-privileges and Docker's default seccomp profile, the runtime from `PYLAB_RUNTIME` (gVisor's `runsc` in
production), and the label `algoinsight.pylab.job=<job id>`.

The watchdog polls it every half second (a quarter at first, so short runs come back quickly) and kills it when:
- the job's Stop was pressed (a Redis flag the cancel route sets);
- it has run longer than the time limit plus START_ALLOWANCE_SECONDS (the harness's own timer raises TimeoutError
  in the script at the limit; a script that catches it ends here);
- its `out/` folder is past the output budget plus 10 MB.
The container is removed whatever happens. `sweep()` removes leftovers: exited ones and ones past their deadline
label (a worker that died mid-run); it runs when the `python` worker starts and every 10 minutes.

Docker calls sit behind `Backend`, so tests without Docker can stand in a fake (`set_backend`). The real one talks
to the engine through compose's docker-proxy (containers only: no exec, images, volumes or networks).
"""

from __future__ import annotations

import contextlib
import logging
import os
import stat
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from app.config import get_settings
from app.pylab.constants import START_ALLOWANCE_SECONDS

log = logging.getLogger(__name__)

JOB_LABEL = "algoinsight.pylab.job"
DEADLINE_LABEL = "algoinsight.pylab.deadline"
COMMAND = ["python", "-I", "-X", "faulthandler", "/opt/lab/harness.py", "/job/in/spec.json"]
SANDBOX_USER = "10001:10001"
SANDBOX_UID = 10001
PIDS_LIMIT = 64
TMPFS = "rw,noexec,nosuid,size=64m"
# The watchdog kills a run whose out/ folder grows this far past the output budget.
OUTPUT_ALLOWANCE = 10 * 1024 * 1024
# A folder with more entries than this counts as over the budget (walking it would take too long).
MAX_OUTPUT_ENTRIES = 10_000
POLL_SECONDS = 0.5
FAST_POLL_SECONDS = 0.25
FAST_POLL_FOR = 3.0
# How long a killed container gets to report that it stopped.
KILL_WAIT_SECONDS = 10.0
# Leftovers: exited containers older than this, and running ones this far past their deadline label.
SWEEP_EXITED_AFTER = 600
SWEEP_GRACE = 60
RAW_LOG_TAIL = 50


class SandboxUnavailable(Exception):
    """The container couldn't be made or started (no image, Docker unreachable, the proxy refused)."""


@dataclass(frozen=True)
class ContainerSpec:
    job_id: str
    image: str
    memory_mb: int
    cpu: float
    timeout_seconds: int
    # Where the job's folders are for this process (pyrunner sees the work volume at settings.pylab_work).
    in_dir: Path
    out_dir: Path

    @property
    def deadline(self) -> int:
        """When the sweep may treat the container as left over (epoch seconds)."""
        return int(time.time()) + self.timeout_seconds + START_ALLOWANCE_SECONDS


@dataclass(frozen=True)
class Exited:
    exit_code: int
    oom_killed: bool = False


@dataclass
class Outcome:
    """How the container ended."""

    exit_code: int | None
    oom_killed: bool
    # Why the watchdog killed it: "cancelled", "timeout" or "output"; None when it ended by itself.
    stopped: str | None
    elapsed_ms: int
    container_id: str = ""
    # The container's own stdout/stderr tail (the harness writes nothing there unless Python itself failed), for
    # the log when a run ends without results.
    raw_logs: str = ""


class Backend(Protocol):
    """What the watchdog needs from Docker (or a test's stand-in)."""

    # True when the harness reads the job folders at their paths in this process (a local stand-in); False when it
    # sees them at /job/in and /job/out inside a container.
    local_paths: bool

    def start(self, spec: ContainerSpec) -> str: ...

    def poll(self, container_id: str) -> Exited | None: ...

    def kill(self, container_id: str) -> None: ...

    def logs(self, container_id: str) -> str: ...

    def remove(self, container_id: str) -> None: ...

    def remove_job(self, job_id: str) -> int: ...

    def sweep(self) -> int: ...


# --- Docker -----------------------------------------------------------------------------------------------------


class DockerBackend:
    """The Docker engine through DOCKER_HOST (compose: tcp://docker-proxy:2375)."""

    local_paths = False

    def __init__(self) -> None:
        self._client: Any = None

    def client(self) -> Any:
        if self._client is None:
            import docker

            try:
                self._client = docker.from_env(timeout=30)
            except Exception as exc:  # DockerException: no DOCKER_HOST, nothing listening
                raise SandboxUnavailable(f"Docker isn't reachable: {exc}") from exc
        return self._client

    @staticmethod
    def _mount(subpath: str, target: str, read_only: bool) -> Any:
        """A mount of one sub-folder of the work volume. docker-py has no argument for the sub-path (Docker 26+),
        and Mount is a dict, so it is added to the volume options by hand."""
        from docker.types import Mount

        mount = Mount(target=target, source=get_settings().pylab_work_volume, type="volume", read_only=read_only)
        mount["VolumeOptions"] = {"NoCopy": True, "Subpath": subpath}
        return mount

    def start(self, spec: ContainerSpec) -> str:
        import docker
        from docker.types import LogConfig, Ulimit

        settings = get_settings()
        client = self.client()
        name = f"pylab-{spec.job_id}"
        try:
            self._remove_named(client, name)  # a retried task finds its first try's container
            container = client.containers.create(
                image=spec.image,
                command=COMMAND,
                name=name,
                hostname="sandbox",
                labels={JOB_LABEL: spec.job_id, DEADLINE_LABEL: str(spec.deadline)},
                network_mode="none",
                mem_limit=f"{spec.memory_mb}m",
                memswap_limit=f"{spec.memory_mb}m",
                nano_cpus=int(spec.cpu * 1_000_000_000),
                pids_limit=PIDS_LIMIT,
                read_only=True,
                tmpfs={"/tmp": TMPFS},  # noqa: S108 - the container's own /tmp
                mounts=[
                    self._mount(f"{spec.job_id}/in", "/job/in", read_only=True),
                    self._mount(f"{spec.job_id}/out", "/job/out", read_only=False),
                ],
                user=SANDBOX_USER,
                cap_drop=["ALL"],
                security_opt=["no-new-privileges"],
                runtime=settings.pylab_runtime,
                working_dir="/tmp",  # noqa: S108
                ulimits=[Ulimit(name="nofile", soft=1024, hard=1024)],
                # What a script prints straight to fd 1 or 2 lands here; keep it from filling the host's disk.
                log_config=LogConfig(type=LogConfig.types.JSON, config={"max-size": "1m", "max-file": "1"}),
            )
        except docker.errors.ImageNotFound as exc:
            raise SandboxUnavailable(f"The image {spec.image} isn't built: {exc}") from exc
        except Exception as exc:  # APIError, requests errors
            raise SandboxUnavailable(f"The container couldn't be made: {exc}") from exc
        try:
            container.start()
        except Exception as exc:
            self.remove(container.id)
            raise SandboxUnavailable(f"The container couldn't start: {exc}") from exc
        return str(container.id)

    def _remove_named(self, client: Any, name: str) -> None:
        import docker

        with contextlib.suppress(docker.errors.NotFound):
            client.containers.get(name).remove(force=True)

    def poll(self, container_id: str) -> Exited | None:
        import docker

        try:
            container = self.client().containers.get(container_id)
        except docker.errors.NotFound:
            return Exited(exit_code=-1)
        state = container.attrs.get("State") or {}
        if state.get("Status") in ("exited", "dead"):
            return Exited(exit_code=int(state.get("ExitCode") or 0), oom_killed=bool(state.get("OOMKilled")))
        return None

    def kill(self, container_id: str) -> None:
        try:
            self.client().containers.get(container_id).kill()
        except Exception:  # already gone, or already stopped (409)
            log.debug("kill of %s skipped", container_id, exc_info=True)

    def logs(self, container_id: str) -> str:
        try:
            raw = self.client().containers.get(container_id).logs(tail=RAW_LOG_TAIL)
        except Exception:
            return ""
        return raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)

    def remove(self, container_id: str) -> None:
        try:
            self.client().containers.get(container_id).remove(force=True)
        except Exception:
            log.debug("remove of %s skipped", container_id, exc_info=True)

    def remove_job(self, job_id: str) -> int:
        """Remove every container of one job (Celery's on_failure)."""
        removed = 0
        for container in self.client().containers.list(all=True, filters={"label": f"{JOB_LABEL}={job_id}"}):
            self.remove(container.id)
            removed += 1
        return removed

    def sweep(self) -> int:
        """Remove leftover sandbox containers: exited ones older than 10 minutes (their run ended without removing
        them) and running ones a minute past their deadline label (their watchdog died with its worker). Runs of
        other workers that are still within their time are left alone."""
        now = time.time()
        removed = 0
        for container in self.client().containers.list(all=True, filters={"label": JOB_LABEL}):
            attrs = container.attrs or {}
            labels = container.labels or {}
            created = _epoch(attrs.get("Created"))
            try:
                deadline = int(labels.get(DEADLINE_LABEL) or 0)
            except ValueError:
                deadline = 0
            if container.status != "running":
                stale = created is None or now - created > SWEEP_EXITED_AFTER
            else:
                stale = now > deadline + SWEEP_GRACE
            if stale:
                self.remove(container.id)
                removed += 1
        return removed


def _epoch(value: Any) -> float | None:
    """Docker reports Created as epoch seconds in lists and as ISO text in inspections."""
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value:
        from datetime import UTC, datetime

        base, _, fraction = value.rstrip("Z").partition(".")  # nanoseconds: Python reads at most six digits
        try:
            moment = datetime.fromisoformat(base + (f".{fraction[:6]}" if fraction else ""))
        except ValueError:
            return None
        return (moment if moment.tzinfo else moment.replace(tzinfo=UTC)).timestamp()
    return None


_backend: Backend | None = None


def get_backend() -> Backend:
    global _backend
    if _backend is None:
        _backend = DockerBackend()
    return _backend


def set_backend(backend: Backend | None) -> None:
    """Tests stand in their own; None puts Docker back."""
    global _backend
    _backend = backend


# --- The watchdog ---------------------------------------------------------------------------------------------------


def folder_size(path: Path, ceiling: int) -> int:
    """Bytes of the regular files under `path` (links not followed). Past `ceiling`, or with more entries than a
    walk should take, it stops and answers ceiling + 1."""
    total = 0
    seen = 0
    pending = [str(path)]
    while pending:
        try:
            entries = list(os.scandir(pending.pop()))
        except OSError:
            continue
        for entry in entries:
            seen += 1
            if seen > MAX_OUTPUT_ENTRIES:
                return ceiling + 1
            try:
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if stat.S_ISDIR(info.st_mode):
                pending.append(entry.path)
            elif stat.S_ISREG(info.st_mode):
                total += info.st_size
                if total > ceiling:
                    return ceiling + 1
    return total


def run(
    backend: Backend,
    spec: ContainerSpec,
    *,
    max_output_bytes: int,
    cancelled: Callable[[], bool],
    on_tick: Callable[[], None] | None = None,
    on_start: Callable[[str], None] | None = None,
) -> Outcome:
    """Start the container, watch it until it ends or is killed, and remove it. Raises SandboxUnavailable when it
    can't start."""
    container_id = backend.start(spec)
    started = time.monotonic()
    limit = spec.timeout_seconds + START_ALLOWANCE_SECONDS
    ceiling = max_output_bytes + OUTPUT_ALLOWANCE
    stopped: str | None = None
    try:
        if on_start is not None:
            on_start(container_id)
        while True:
            exited = backend.poll(container_id)
            if exited is not None:
                break
            elapsed = time.monotonic() - started
            if cancelled():
                stopped = "cancelled"
            elif elapsed > limit:
                stopped = "timeout"
            elif folder_size(spec.out_dir, ceiling) > ceiling:
                stopped = "output"
            if stopped:
                backend.kill(container_id)
                exited = _wait_for_exit(backend, container_id)
                break
            if on_tick is not None:
                on_tick()
            # Wake up right at the limit rather than up to a poll later, so a run is killed at limit + 5 s.
            interval = FAST_POLL_SECONDS if elapsed < FAST_POLL_FOR else POLL_SECONDS
            time.sleep(max(0.01, min(interval, limit - (time.monotonic() - started) + 0.01)))
        elapsed_ms = int((time.monotonic() - started) * 1000)
        outcome = Outcome(
            exit_code=exited.exit_code if exited else None,
            oom_killed=bool(exited and exited.oom_killed),
            stopped=stopped,
            elapsed_ms=elapsed_ms,
            container_id=container_id,
        )
        if stopped is None and outcome.exit_code not in (0, 1):
            outcome.raw_logs = backend.logs(container_id)
        return outcome
    finally:
        backend.remove(container_id)


def _wait_for_exit(backend: Backend, container_id: str) -> Exited | None:
    deadline = time.monotonic() + KILL_WAIT_SECONDS
    while time.monotonic() < deadline:
        exited = backend.poll(container_id)
        if exited is not None:
            return exited
        time.sleep(FAST_POLL_SECONDS)
    return None
