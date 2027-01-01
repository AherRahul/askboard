"""The Python Lab harness: runs one script inside its sandbox container (plan 11 section 4.4, step 6).

    python -I -X faulthandler /opt/lab/harness.py /job/in/spec.json

It reads the spec the runner wrote, loads every staged table (`/job/in/{alias}.parquet`) as a pandas DataFrame, and
runs the script with `exec` under the file name `<python_lab>`, in a namespace holding `pd`, `np`, `tables`, each
alias and `lab`. Before the script starts it:

- sends printed text and errors, line by line, to `/job/out/log.jsonl` as `{ts, stream, text}`, up to the byte cap
  (a `{"truncated": true}` record marks the cut);
- caps the size of any file it writes (RLIMIT_FSIZE) and arms a timer that raises TimeoutError in the script when the
  time limit passes (the runner's watchdog kills the container 5 s later if the script catches it);
- installs a seccomp filter (libseccomp through pyseccomp) that refuses execve/execveat and AF_INET, AF_INET6 and
  AF_PACKET sockets: a second guard behind the container's own (no network, read-only root, pids limit).

Afterwards it writes the outputs (`lab.output`, or the `df` left behind) under `/job/out/artifacts/`, then
`/job/out/error.json` on a failure, `/job/out/manifest.json`, and the line "[system] Completed with {n} artifact(s)".
The runner outside checks all of it again: nothing written here is trusted, since the script can reach this module.

Tracebacks keep the script's frames (`<python_lab>`) and library frames; frames of this file and of lab.py are left
out (plan 11 section 4.4, "Tracebacks").

This file runs inside the sandbox image (and, for the API's tests, as a plain subprocess), never in the app.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import math
import os
import resource
import shutil
import signal
import sys
import time
import traceback
from decimal import Decimal
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
# `python -I` leaves the script's own folder off sys.path; the `lab` module lives next to this file.
sys.path.insert(0, HERE)

import lab  # noqa: E402

CODE_FILE = "<python_lab>"
SANDBOX_UID = 10001
MAIN_PID = os.getpid()
# A line longer than this without a newline is sent as it is (the cap would cut it anyway).
MAX_PENDING = 64 * 1024
# The traceback is always logged, past the byte cap, but only its last lines.
MAX_TRACEBACK_LINES = 80
FILE_SIZE_ALLOWANCE = 10 * 1024 * 1024
# Matplotlib's font list, built when the image was (see the Dockerfile); copied into /tmp for each run.
MPL_BUILT = os.path.join(HERE, "mpl")

MIME = {
    "dataframe": "application/vnd.apache.parquet",
    "image": "image/png",
    "plotly": "application/vnd.plotly.v1+json",
    "text": "text/plain",
    "json": "application/json",
}
EXTENSIONS = {"dataframe": "parquet", "image": "png", "plotly": "json", "text": "txt", "json": "json"}


class State:
    """What the timer and the end of the run need to know."""

    in_script = False
    timed_out = False


def _now() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


# --- The log ------------------------------------------------------------------------------------------------------


class LogSink:
    """`/job/out/log.jsonl`: one JSON object per line of output. Lines past `cap` bytes are dropped."""

    def __init__(self, path: str, cap: int) -> None:
        self.file = open(path, "a", encoding="utf-8", buffering=1)  # noqa: SIM115 - open for the whole run
        self.cap = cap
        self.used = 0
        self.truncated = False

    def line(self, stream: str, text: str, *, always: bool = False) -> None:
        if os.getpid() != MAIN_PID:
            return  # a process the script forked: its output isn't the run's
        if not always:
            if self.truncated:
                return
            size = len(text.encode("utf-8", "replace")) + 1
            if self.used + size > self.cap:
                room = self.cap - self.used - 1
                if room > 0:
                    self._write(stream, text.encode("utf-8", "replace")[:room].decode("utf-8", "ignore"))
                self.used = self.cap
                self.truncated = True
                self._raw({"truncated": True})
                return
            self.used += size
        self._write(stream, text)

    def _write(self, stream: str, text: str) -> None:
        self._raw({"ts": _now(), "stream": stream, "text": text})

    def _raw(self, record: dict[str, Any]) -> None:
        try:
            self.file.write(json.dumps(record, ensure_ascii=False) + "\n")
        except (OSError, ValueError):
            pass  # a full disk or a file-size cap: the runner reports the run's own outcome

    def system(self, text: str) -> None:
        self.line("stdout", f"[system] {text}", always=True)


class LineStream(io.TextIOBase):
    """sys.stdout / sys.stderr for the script: complete lines go to the log as they are written."""

    def __init__(self, sink: LogSink, name: str) -> None:
        super().__init__()
        self._sink = sink
        self._name = name
        self._pending = ""

    @property
    def encoding(self) -> str:  # type: ignore[override]
        return "utf-8"

    @property
    def errors(self) -> str:  # type: ignore[override]
        return "replace"

    def writable(self) -> bool:
        return True

    def isatty(self) -> bool:
        return False

    def write(self, text: str) -> int:
        if not isinstance(text, str):
            raise TypeError(f"write() argument must be str, not {type(text).__name__}")
        self._pending += text
        if "\n" in self._pending:
            *lines, self._pending = self._pending.split("\n")
            for line in lines:
                self._sink.line(self._name, line)
        if len(self._pending) > MAX_PENDING:
            self._sink.line(self._name, self._pending)
            self._pending = ""
        return len(text)

    def flush(self) -> None:
        return None

    def finish(self) -> None:
        """The last line, when it had no newline."""
        if self._pending:
            self._sink.line(self._name, self._pending)
            self._pending = ""


# --- Guards -------------------------------------------------------------------------------------------------------


def guards_on() -> bool:
    """Always on as the sandbox user. Only the API's test stand-in (a plain subprocess, not uid 10001) may turn
    them off, because a seccomp filter can't be installed or undone in a process that isn't throw-away."""
    return os.getuid() == SANDBOX_UID or os.environ.get("LAB_GUARDS") != "off"


def limit_files(max_output_bytes: int) -> None:
    """No file may grow past the output budget (plus the watchdog's allowance); no core dumps. A write past the cap
    fails with OSError (EFBIG) instead of killing the process."""
    size = max_output_bytes + FILE_SIZE_ALLOWANCE
    resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)


def install_seccomp() -> None:
    """Refuse running other programs and opening inet or packet sockets (plan 11 section 4.4, step 6). Unix sockets
    stay (some libraries talk to themselves through them). Raises when the filter can't be installed: a run never
    starts without it."""
    import errno
    import socket

    import pyseccomp as seccomp

    refuse = seccomp.ERRNO(errno.EACCES)
    rules = seccomp.SyscallFilter(defaction=seccomp.ALLOW)
    rules.add_rule(refuse, "execve")
    rules.add_rule(refuse, "execveat")
    for family in (socket.AF_INET, socket.AF_INET6, socket.AF_PACKET):
        rules.add_rule(refuse, "socket", seccomp.Arg(0, seccomp.EQ, family))
    rules.load()


def prepare_matplotlib() -> None:
    """A writable Matplotlib folder in /tmp holding the font list built with the image."""
    target = os.path.join(os.environ.get("HOME") or "/tmp", "matplotlib")
    os.environ["MPLCONFIGDIR"] = target
    try:
        os.makedirs(target, exist_ok=True)
        if os.path.isdir(MPL_BUILT):
            for name in os.listdir(MPL_BUILT):
                if name.endswith(".json"):
                    shutil.copy(os.path.join(MPL_BUILT, name), os.path.join(target, name))
    except OSError:
        pass  # Matplotlib then builds its own list


# --- Outputs (plan 11 section 4.8) ----------------------------------------------------------------------------------


def unique_names(names: list[str]) -> list[str]:
    """Duplicate column names get `_1`, `_2` suffixes (as SQL Lab's results)."""
    seen: dict[str, int] = {}
    taken = set(names)
    out: list[str] = []
    for name in names:
        if name not in seen:
            seen[name] = 0
            out.append(name)
            continue
        while True:
            seen[name] += 1
            candidate = f"{name}_{seen[name]}"
            if candidate not in taken:
                break
        taken.add(candidate)
        out.append(candidate)
    return out


def _column_name(column: Any) -> str:
    if isinstance(column, tuple):
        return "_".join(str(part) for part in column if str(part) != "") or "column"
    return str(column)


def table_of(value: Any) -> Any:
    """A pandas DataFrame for a pandas or Polars table (or Series), else None."""
    import pandas as pd

    if isinstance(value, pd.DataFrame):
        return value
    if isinstance(value, pd.Series):
        return value.to_frame(name=value.name if value.name is not None else "value")
    module = type(value).__module__.split(".")[0]
    if module == "polars":
        kind = type(value).__name__
        if kind == "LazyFrame":
            value = value.collect()
            kind = "DataFrame"
        if kind == "Series":
            value = value.to_frame()
            kind = "DataFrame"
        if kind == "DataFrame":
            return value.to_pandas()
    return None


def is_frame(value: Any) -> bool:
    """A pandas or Polars DataFrame (the `df` a script leaves behind becomes the output "df")."""
    import pandas as pd

    if isinstance(value, pd.DataFrame):
        return True
    return type(value).__module__.split(".")[0] == "polars" and type(value).__name__ == "DataFrame"


def frame_for_parquet(df: Any) -> Any:
    """The conversions of plan 11 section 4.8: a named or multi-level index becomes columns (an unnamed one, such as
    a filter's leftover row numbers, is dropped), names become unique strings, Period becomes a timestamp, category
    and mixed object columns become text, timedeltas become seconds."""
    import pandas as pd

    index = df.index
    plain = isinstance(index, pd.RangeIndex) and index.start == 0 and index.step == 1
    if not plain:
        named = any(name is not None for name in index.names)
        df = df.reset_index(drop=not named)
    else:
        df = df.copy(deep=False)
    df.columns = unique_names([_column_name(c) for c in df.columns])
    for name in df.columns:
        column = df[name]
        dtype = column.dtype
        if isinstance(dtype, pd.PeriodDtype):
            df[name] = column.dt.to_timestamp()
        elif isinstance(dtype, pd.CategoricalDtype):
            df[name] = column.astype(object).where(column.notna(), None).map(lambda v: v if v is None else str(v))
        elif pd.api.types.is_timedelta64_dtype(dtype):
            df[name] = column.dt.total_seconds()
        elif isinstance(dtype, pd.IntervalDtype) or pd.api.types.is_complex_dtype(dtype):
            df[name] = _as_text(column)
        elif dtype == object:
            kind = pd.api.types.infer_dtype(column, skipna=True)
            if kind in ("mixed", "mixed-integer", "complex", "period", "interval", "timedelta", "unknown-array"):
                df[name] = _as_text(column)
    return df


def _as_text(column: Any) -> Any:
    return column.astype(object).map(lambda v: None if _missing(v) else str(v))


def _missing(value: Any) -> bool:
    if value is None:
        return True
    try:
        return bool(value != value)  # NaN, NaT
    except Exception:
        return False


def write_parquet(df: Any, path: str) -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    try:
        table = pa.Table.from_pandas(df, preserve_index=False)
    except (pa.ArrowInvalid, pa.ArrowTypeError, pa.ArrowNotImplementedError, TypeError, ValueError):
        # Anything pyarrow can't type (dicts of mixed shapes, objects): as text.
        for name in df.columns:
            if df[name].dtype == object:
                df[name] = _as_text(df[name])
        table = pa.Table.from_pandas(df, preserve_index=False)
    pq.write_table(table, path, compression="snappy")


def figure_of(value: Any) -> Any:
    """The Matplotlib Figure behind a Figure, Axes, an array of Axes or a seaborn grid, else None."""
    if "matplotlib.figure" not in sys.modules:
        return None
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure, SubFigure

    if type(value).__module__.split(".")[0] == "numpy" and getattr(value, "dtype", None) == object and value.size:
        value = value.flat[0]
    if isinstance(value, Axes):
        value = value.figure
    if not isinstance(value, Figure) and isinstance(getattr(value, "figure", None), (Figure, SubFigure)):
        value = value.figure  # seaborn's FacetGrid, PairGrid, JointGrid
    while isinstance(value, SubFigure):
        value = value.figure
    return value if isinstance(value, Figure) else None


def is_plotly(value: Any) -> bool:
    base = getattr(sys.modules.get("plotly.basedatatypes"), "BaseFigure", None)
    return base is not None and isinstance(value, base)


def plain(value: Any, depth: int = 0, seen: set[int] | None = None) -> Any:
    """`value` as JSON: NaN and infinities become null, NumPy and pandas scalars their Python values, dates ISO
    text, tables a list of row objects; anything else its repr() (plan 11 section 4.8)."""
    seen = seen if seen is not None else set()
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if depth > 50 or id(value) in seen:
        return repr(value)
    if isinstance(value, Decimal):
        return float(value) if value.is_finite() else None
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return value.isoformat()
    module = type(value).__module__.split(".")[0]
    if module in ("numpy", "pandas"):
        if hasattr(value, "tolist") and not hasattr(value, "columns"):
            return plain(value.tolist(), depth + 1, seen)
        if hasattr(value, "to_dict") and hasattr(value, "columns"):
            return plain(value.to_dict(orient="records"), depth + 1, seen)
        if hasattr(value, "isoformat"):
            try:
                return None if value != value else value.isoformat()
            except Exception:
                return repr(value)
        if hasattr(value, "item"):
            return plain(value.item(), depth + 1, seen)
    if isinstance(value, dict):
        seen.add(id(value))
        return {str(k): plain(v, depth + 1, seen) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        seen.add(id(value))
        return [plain(v, depth + 1, seen) for v in value]
    return repr(value)


class Outputs:
    """`lab.output(name, value)`: each output is written at once to /job/out/artifacts/{position}.{ext}."""

    def __init__(self, out_dir: str, sink: LogSink, max_artifacts: int, max_bytes: int, max_rows: int) -> None:
        self.folder = os.path.join(out_dir, "artifacts")
        os.makedirs(self.folder, exist_ok=True)
        self.sink = sink
        self.max_artifacts = max_artifacts
        self.max_bytes = max_bytes
        self.max_rows = max_rows
        self.items: dict[str, dict[str, Any]] = {}
        self.called = False

    def add(self, name: str, value: Any) -> None:
        self.called = True
        entry = self.items.get(name)
        if entry is None and len(self.items) >= self.max_artifacts:
            raise lab.OutputLimitError(f"A run can make at most {self.max_artifacts} outputs.")
        position = entry["position"] if entry else len(self.items)
        kind, write = self._writer(name, value)
        path = os.path.join(self.folder, f"{position}.{EXTENSIONS[kind]}")
        if entry is not None and entry["file"] != os.path.relpath(path, os.path.dirname(self.folder)):
            try:
                os.remove(os.path.join(os.path.dirname(self.folder), entry["file"]))
            except OSError:
                pass
        write(path)
        self.items[name] = {
            "position": position,
            "name": name,
            "kind": kind,
            "file": f"artifacts/{position}.{EXTENSIONS[kind]}",
            "mime_type": MIME[kind],
        }
        if self.size() > self.max_bytes:
            raise lab.OutputLimitError(f"Outputs went over {self.max_bytes // (1024 * 1024)} MB.")

    def size(self) -> int:
        total = 0
        for entry in os.scandir(self.folder):
            if entry.is_file(follow_symlinks=False):
                total += entry.stat(follow_symlinks=False).st_size
        return total

    def _writer(self, name: str, value: Any) -> tuple[str, Any]:
        """The kind of the value and a function writing it to a path."""
        table = table_of(value)
        if table is not None:
            frame = frame_for_parquet(table)
            if len(frame) > self.max_rows:
                frame = frame.head(self.max_rows)
                self.sink.system(f"{name} was cut to {self.max_rows:,} rows")
            return "dataframe", lambda path: write_parquet(frame, path)
        figure = figure_of(value)
        if figure is not None:
            return "image", lambda path: figure.savefig(path, format="png", dpi=144, bbox_inches="tight")
        if is_plotly(value):
            text = value.to_json()
            return "plotly", lambda path: _write_text(path, text)
        if isinstance(value, str):
            return "text", lambda path: _write_text(path, value)
        body = json.dumps(plain(value), ensure_ascii=False, allow_nan=False)
        return "json", lambda path: _write_text(path, body)

    def manifest(self) -> list[dict[str, Any]]:
        return sorted(self.items.values(), key=lambda e: int(e["position"]))


def _write_text(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


# --- Errors ---------------------------------------------------------------------------------------------------------


def _ours(filename: str) -> bool:
    return os.path.abspath(filename).startswith(HERE + os.sep)


def _text_of(exc: BaseException) -> str:
    try:
        return exc.msg if isinstance(exc, SyntaxError) and exc.msg else str(exc)
    except Exception:
        return f"<{type(exc).__name__} that can't be shown>"


def script_line(exc: BaseException) -> int | None:
    """The last frame of the script in the traceback (the line the error is reported at)."""
    line = None
    if isinstance(exc, SyntaxError) and exc.filename == CODE_FILE:
        line = exc.lineno
    for frame in traceback.extract_tb(exc.__traceback__):
        if frame.filename == CODE_FILE:
            line = frame.lineno
    return line


def traceback_lines(exc: BaseException, seen: set[int] | None = None) -> list[str]:
    """Python's traceback text without this file's or lab.py's frames, chained exceptions included."""
    seen = seen if seen is not None else set()
    seen.add(id(exc))
    lines: list[str] = []
    cause, context = exc.__cause__, exc.__context__
    if cause is not None and id(cause) not in seen:
        lines += traceback_lines(cause, seen)
        lines += ["", "The above exception was the direct cause of the following exception:", ""]
    elif context is not None and not exc.__suppress_context__ and id(context) not in seen:
        lines += traceback_lines(context, seen)
        lines += ["", "During handling of the above exception, another exception occurred:", ""]
    frames = [f for f in traceback.extract_tb(exc.__traceback__) if not _ours(f.filename)]
    if frames:
        lines.append("Traceback (most recent call last):")
        lines += "".join(traceback.format_list(frames)).rstrip("\n").split("\n")
    try:
        lines += "".join(traceback.format_exception_only(type(exc), exc)).rstrip("\n").split("\n")
    except Exception:
        lines.append(f"{type(exc).__name__}: {_text_of(exc)}")
    return lines


# --- The run ----------------------------------------------------------------------------------------------------------


def load_spec(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        spec = json.load(handle)
    spec.setdefault("in_dir", os.path.dirname(os.path.abspath(path)))
    spec.setdefault("out_dir", "/job/out")
    return dict(spec)


def write_json(path: str, value: Any) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False)


def usage() -> dict[str, float]:
    me = resource.getrusage(resource.RUSAGE_SELF)
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {
        "max_memory_mb": round(max(me.ru_maxrss, children.ru_maxrss) / 1024, 1),
        "cpu_seconds": round(me.ru_utime + me.ru_stime + children.ru_utime + children.ru_stime, 3),
    }


def run(spec: dict[str, Any]) -> int:
    out_dir = spec["out_dir"]
    timeout = int(spec.get("timeout_seconds") or 10)
    max_output_bytes = int(spec.get("max_output_bytes") or 200 * 1024 * 1024)
    sink = LogSink(os.path.join(out_dir, "log.jsonl"), int(spec.get("max_log_bytes") or 20_000))
    stdout, stderr = LineStream(sink, "stdout"), LineStream(sink, "stderr")
    sys.stdout, sys.stderr = stdout, stderr
    outputs = Outputs(out_dir, sink, int(spec.get("max_artifacts") or 50), max_output_bytes,
                      int(spec.get("max_table_rows") or 100_000))  # fmt: skip

    guarded = guards_on()
    if guarded:
        limit_files(max_output_bytes)
    prepare_matplotlib()

    import numpy as np
    import pandas as pd

    tables: dict[str, Any] = {}
    for alias in spec.get("aliases") or []:
        if not str(alias).isidentifier():
            raise ValueError(f"bad alias {alias!r}")
        tables[alias] = pd.read_parquet(os.path.join(spec["in_dir"], f"{alias}.parquet"))
    lab.params = dict(spec.get("params") or {})
    lab._writer = outputs.add
    namespace: dict[str, Any] = {"__name__": "__main__", "__builtins__": __builtins__, "pd": pd, "np": np,
                                 "lab": lab, "tables": tables, **tables}  # fmt: skip

    if guarded:
        install_seccomp()

    message = f"The run took longer than {timeout} s and was stopped."

    def alarm(_signum: int, _frame: Any) -> None:
        if State.in_script:
            State.timed_out = True
            raise TimeoutError(message)

    signal.signal(signal.SIGALRM, alarm)
    failure: BaseException | None = None
    started = time.perf_counter()
    try:
        compiled = compile(spec.get("code") or "", CODE_FILE, "exec")
        State.in_script = True
        signal.setitimer(signal.ITIMER_REAL, timeout)
        exec(compiled, namespace)  # noqa: S102 - running the member's script is this file's job
    except SystemExit as stop:
        if stop.code not in (None, 0):
            failure = stop
    except BaseException as exc:  # noqa: BLE001 - every error is the script's outcome
        failure = exc
    finally:
        State.in_script = False
        signal.setitimer(signal.ITIMER_REAL, 0)
    duration_ms = int((time.perf_counter() - started) * 1000)
    if os.getpid() != MAIN_PID:
        os._exit(0)  # a process the script forked reached the end: only the run's own process reports
    stdout.finish()
    stderr.finish()

    if failure is None and not outputs.called:
        frame = namespace.get("df")
        if is_frame(frame):
            try:
                outputs.add("df", frame)
            except Exception as exc:  # noqa: BLE001
                failure = exc

    if failure is not None:
        timed_out = State.timed_out and isinstance(failure, TimeoutError)
        for line in traceback_lines(failure)[-MAX_TRACEBACK_LINES:]:
            sink.line("stderr", line, always=True)
        write_json(os.path.join(out_dir, "error.json"), {
            "type": type(failure).__name__,
            "message": message if timed_out else _text_of(failure),
            "line": script_line(failure),
            "timed_out": timed_out,
        })  # fmt: skip
    items = [] if failure is not None else outputs.manifest()
    write_json(os.path.join(out_dir, "manifest.json"), {
        "status": "failed" if failure is not None else "succeeded",
        "outputs": items,
        "duration_ms": duration_ms,
        "truncated": sink.truncated,
        "usage": usage(),
    })  # fmt: skip
    if failure is None:
        sink.system(f"Completed with {len(items)} artifact(s)")
    return 0 if failure is None else 1


def main() -> None:
    try:
        spec = load_spec(sys.argv[1] if len(sys.argv) > 1 else "/job/in/spec.json")
        code = run(spec)
    except BaseException:  # noqa: BLE001 - a fault of the harness itself, not of the script
        sys.__stderr__.write(traceback.format_exc())
        try:
            out_dir = spec["out_dir"]  # type: ignore[possibly-undefined]
            write_json(os.path.join(out_dir, "error.json"),
                       {"type": "SandboxError", "message": "The sandbox couldn't start.", "line": None})  # fmt: skip
        except Exception:  # noqa: BLE001
            pass
        code = 3
    try:
        sys.__stdout__.flush()
        sys.__stderr__.flush()
    finally:
        # Not a normal exit: threads the script left running would hold it open.
        os._exit(code)


if __name__ == "__main__":
    main()
