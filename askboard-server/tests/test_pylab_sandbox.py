"""Python Lab's sandbox for real: the runtime image in a hardened container (plan 11 sections 4.1, 4.2, 4.4, 4.5, 4.8
and 5; section 7 Tests: network, time, memory, processes and files, output caps, concurrency, output kinds).

Each run starts a container of the runtime image (`docker compose build pylab-runtime`) through the Docker socket
proxy, so this file runs only where DOCKER_HOST is set: the pyrunner service. The test process is the runner
(`PYLAB_RUNNER=inline`) and its job folders go to the work volume the containers mount by subpath:

    docker compose run --rm --no-deps -T -e DV_TEST_DATABASE_URL=... pyrunner \
        python -m pytest -s tests/test_pylab_sandbox.py

Without DOCKER_HOST (the `api` service, CI) the whole file is skipped. Measured times are printed as "sandbox:" lines
(seen with -s). What doesn't need a container (submit checks, security rules, permissions, deleting, cleanup) is in
test_pylab_runs.py.
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any, cast

import pytest

from app.config import get_settings
from app.core.mail import MemoryMailer
from app.pylab import sandbox
from tests.conftest import Org, data, signed_in
from tests.pylab_support import (
    ERROR,
    STAGED,
    STARTER,
    inline_fixture,  # noqa: F401 - the `inline` fixture
    job,
    log_texts,
    outputs,
    run_and_wait,
    sql_input,
    submit,
    wait,
    wait_for,
    wait_for_runner_threads,
)
from tests.test_charts import preview as chart_preview
from tests.test_sqllab import upload_demo
from tests.test_workflows_api import complete
from tests.test_workflows_runs import ROLLING, steps, with_python
from tests.test_workflows_runs import run as run_workflow

pytestmark = pytest.mark.skipif(
    not os.environ.get("DOCKER_HOST"),
    reason="needs Docker: run in the pyrunner service, where DOCKER_HOST points at the socket proxy",
)

TIMEOUT_TEXT = "TimeoutError: The run took longer than 10 s and was stopped."
MEMORY_TEXT = "MemoryError: The run used more than 512 MB of memory and was stopped."
SLEEPER = "import time\ntime.sleep({seconds})\nlab.output('done', 'yes')\n"


@pytest.fixture
def docker(inline: None) -> Iterator[sandbox.DockerBackend]:
    """The real backend; runs start in threads of this process."""
    sandbox.set_backend(None)
    backend = cast(sandbox.DockerBackend, sandbox.get_backend())
    yield backend
    wait_for_runner_threads()


def took(found: dict[str, Any]) -> float:
    """Seconds from the job going to running (before its container is made) to its end."""
    started = datetime.fromisoformat(found["started_at"].replace("Z", "+00:00"))
    finished = datetime.fromisoformat(found["finished_at"].replace("Z", "+00:00"))
    return (finished - started).total_seconds()


def note(label: str, value: Any) -> None:
    print(f"sandbox: {label}: {value}")


def assert_cleaned_up(backend: sandbox.DockerBackend, job_id: str) -> None:
    """No container of the job is left, and its work folder is gone. The folder goes just after the job is marked
    finished (the run's last step), so a big one can still be on its way out when the test first looks."""
    left = backend.client().containers.list(all=True, filters={"label": f"{sandbox.JOB_LABEL}={job_id}"})
    assert left == []
    folder = Path(get_settings().pylab_work) / job_id
    deadline = time.monotonic() + 10
    while folder.exists():
        assert time.monotonic() < deadline, f"{folder} is still there"
        time.sleep(0.1)


# --- The starter, staged and error runs ---------------------------------------------------------------------------


def test_the_three_sample_runs_in_the_container(org_a: Org, org_b: Org, docker: sandbox.DockerBackend) -> None:
    api = signed_in(org_a)
    done = run_and_wait(api, STARTER)
    assert done["status"] == "succeeded", done["error_message"]
    assert log_texts(api, done["id"]) == ["[system] Completed with 1 artifact(s)"]
    [summary] = outputs(api, done["id"])
    assert (summary["name"], summary["row_count"]) == ("summary", 2)
    assert [c["name"] for c in summary["schema"]] == ["greeting", "version"]
    assert done["resource_usage"]["max_memory_mb"] > 0
    note("starter run, running to done (s)", took(done))
    note("starter run, harness duration_ms", done["duration_ms"])
    note("starter run, resource_usage", done["resource_usage"])
    assert_cleaned_up(docker, done["id"])

    # Another workspace sees none of it.
    stranger = signed_in(org_b)
    for path in (f"/python-lab/jobs/{done['id']}", f"/python-lab/jobs/{done['id']}/logs",
                 f"/python-lab/jobs/{done['id']}/artifacts", f"/python-lab/artifacts/{summary['id']}/data",
                 f"/python-lab/artifacts/{summary['id']}/download"):  # fmt: skip
        assert stranger.get(path).status_code == 404, path

    connection_id = upload_demo(api)
    staged = run_and_wait(api, STAGED, [sql_input(connection_id, "SELECT * FROM demo_sales LIMIT 500",
                                                  schema="demo_sales")])  # fmt: skip
    assert staged["status"] == "succeeded", staged["error_message"]
    lines = log_texts(api, staged["id"])
    assert lines[0] == "[system] Loaded table 'sales' (500 rows)" and len(lines) == 8
    [table] = outputs(api, staged["id"])
    assert table["row_count"] == 54
    assert [c["type"] for c in table["schema"]] == ["object", "object", "float64"]

    failed = run_and_wait(api, ERROR)
    assert failed["error_message"] == "ValueError: study: show me an error (line 2)"
    assert failed["error"]["line"] == 2
    text = "\n".join(log_texts(api, failed["id"]))
    assert text == (
        'Traceback (most recent call last):\n  File "<python_lab>", line 2, in <module>\n'
        "ValueError: study: show me an error"
    )
    for name in ("harness", "lab.py", "/opt/lab", "/job/"):
        assert name not in text


# --- Network (4.4) ------------------------------------------------------------------------------------------------


def test_the_network_is_closed(org_a: Org, docker: sandbox.DockerBackend) -> None:
    api = signed_in(org_a)
    direct = run_and_wait(api, 'import socket\nsocket.create_connection(("1.1.1.1", 53), timeout=2)\n')
    note("socket.create_connection", direct["error_message"])
    assert direct["status"] == "failed"
    assert direct["error_message"] == "PermissionError: [Errno 13] Permission denied (line 2)"

    web = run_and_wait(api, 'import urllib.request\nurllib.request.urlopen("http://example.com", timeout=5)\n')
    note("urllib.request.urlopen", web["error_message"])
    assert web["status"] == "failed" and web["error"]["type"] == "URLError"  # urllib's OSError
    assert web["error"]["line"] == 2

    # Every family a script could reach for, in one run: all refused before anything leaves the container.
    probe = (
        "import socket\n"
        "found = {}\n"
        "for name in ('AF_INET', 'AF_INET6', 'AF_PACKET'):\n"
        "    try:\n"
        "        socket.socket(getattr(socket, name), socket.SOCK_DGRAM).close()\n"
        "        found[name] = 'opened'\n"
        "    except OSError as exc:\n"
        "        found[name] = exc.errno\n"
        "lab.output('families', found)\n"
    )
    families = run_and_wait(api, probe)
    assert families["status"] == "succeeded", families["error_message"]
    [result] = outputs(api, families["id"])
    assert api.get(f"/python-lab/artifacts/{result['id']}/download").json() == {
        "AF_INET": 13, "AF_INET6": 13, "AF_PACKET": 13,
    }  # fmt: skip


# --- Time (4.4, 4.5) ----------------------------------------------------------------------------------------------


def test_the_time_limit_and_the_watchdog(org_a: Org, docker: sandbox.DockerBackend) -> None:
    api = signed_in(org_a)
    looping = run_and_wait(api, "while True:\n    pass\n", timeout=40)
    seconds = took(looping)
    note("while True: pass, running to done (s)", seconds)
    note("while True: pass, error", looping["error_message"])
    assert looping["error_message"] == TIMEOUT_TEXT and looping["error"]["type"] == "TimeoutError"
    assert looping["error"]["line"] in (1, 2)
    assert 10 <= seconds < 13
    assert_cleaned_up(docker, looping["id"])

    # A script that swallows the TimeoutError: the watchdog kills the container at the limit plus 5 s.
    stubborn = (
        "while True:\n"
        "    try:\n"
        "        while True:\n"
        "            pass\n"
        "    except TimeoutError:\n"
        "        print('caught')\n"
    )
    killed = run_and_wait(api, stubborn, timeout=40)
    seconds = took(killed)
    note("catching TimeoutError, running to done (s)", seconds)
    note("catching TimeoutError, harness/elapsed duration_ms", killed["duration_ms"])
    assert killed["error_message"] == TIMEOUT_TEXT
    assert log_texts(api, killed["id"])[0] == "caught"
    assert 15_000 <= killed["duration_ms"] < 15_500  # the container's own time, from its start to its end
    assert seconds < 17  # plus making, starting and removing the container
    assert_cleaned_up(docker, killed["id"])


# --- Memory (4.4) -------------------------------------------------------------------------------------------------


def test_the_memory_ceiling(org_a: Org, docker: sandbox.DockerBackend) -> None:
    api = signed_in(org_a)
    began = time.monotonic()
    hog = run_and_wait(api, "x = bytearray(800 * 1024 * 1024)\nlab.output('n', len(x))\n", timeout=40)
    note("bytearray(800 MB), running to done (s)", took(hog))
    note("bytearray(800 MB), error", hog["error_message"])
    note("bytearray(800 MB), resource_usage", hog["resource_usage"])
    assert hog["status"] == "failed" and hog["error_message"] == MEMORY_TEXT
    assert outputs(api, hog["id"]) == []
    assert time.monotonic() - began < 30
    assert_cleaned_up(docker, hog["id"])
    # Nothing else was hurt: the next run goes as usual.
    assert run_and_wait(api, STARTER)["status"] == "succeeded"


# --- Processes and files (4.4) ------------------------------------------------------------------------------------


def test_processes_and_files_are_closed(org_a: Org, docker: sandbox.DockerBackend) -> None:
    api = signed_in(org_a)
    spawned = run_and_wait(api, 'import subprocess\nsubprocess.run(["ls"])\n')
    note("subprocess.run(['ls'])", spawned["error_message"])
    assert spawned["error_message"] == "PermissionError: [Errno 13] Permission denied: 'ls' (line 2)"

    shell = run_and_wait(api, "import os\nlab.output('status', os.system('ls'))\n")
    [status] = outputs(api, shell["id"])
    note("os.system('ls') returned", status["preview"])
    assert status["preview"] == {"text": "32512"}  # 127 << 8: the shell itself couldn't be started

    # Another job runs at the same time with a staged table; this one looks for it.
    connection_id = upload_demo(api)
    other = data(submit(api, SLEEPER.format(seconds=8), [sql_input(connection_id, "SELECT * FROM demo_sales")]))
    wait_for(api, other["job_id"], "running")
    other_id = other["job_id"]
    probe = (
        "import errno, os\n"
        "found = {}\n"
        "for path in ('/etc/x', '/opt/x', '/opt/lab/x', '/usr/local/lib/x', '/x', '/job/in/x'):\n"
        "    try:\n"
        "        with open(path, 'w') as handle:\n"
        "            handle.write('x')\n"
        "        found[path] = 'written'\n"
        "    except OSError as exc:\n"
        "        found[path] = errno.errorcode[exc.errno]\n"
        "found['mounts'] = sorted(line.split()[1] for line in open('/proc/self/mounts')\n"
        "                         if line.split()[1].startswith(('/job', '/work', '/data', '/code')))\n"
        "found['in'] = sorted(os.listdir('/job/in'))\n"
        f"found['other'] = [os.path.exists(p) for p in ('/job/in/{other_id}', '/work/{other_id}/in/sales.parquet',\n"
        f"                                               '/work', '/data', '/code')]\n"
        "found['uid'] = [os.getuid(), os.getgid()]\n"
        "lab.output('files', found)\n"
    )
    looked = run_and_wait(api, probe)
    assert looked["status"] == "succeeded", looked["error_message"]
    [files] = outputs(api, looked["id"])
    found = api.get(f"/python-lab/artifacts/{files['id']}/download").json()
    note("writes, mounts and other jobs", found)
    for path in ("/etc/x", "/opt/x", "/opt/lab/x", "/usr/local/lib/x", "/x", "/job/in/x"):
        assert found[path] == "EROFS", path
    assert found["mounts"] == ["/job/in", "/job/out"]
    assert found["in"] == ["spec.json"]
    assert found["other"] == [False, False, False, False, False]
    assert found["uid"] == [10001, 10001]
    assert wait(api, other_id)["status"] == "succeeded"

    # Forking until it stops: the pids limit (64) ends it, the run itself carries on.
    forks = (
        "import os, signal, time\n"
        "pids, stopped = [], None\n"
        "try:\n"
        "    while len(pids) < 500:\n"
        "        pid = os.fork()\n"
        "        if pid == 0:\n"
        "            time.sleep(60)\n"
        "            os._exit(0)\n"
        "        pids.append(pid)\n"
        "except OSError as exc:\n"
        "    stopped = exc.errno\n"
        "for pid in pids:\n"
        "    os.kill(pid, signal.SIGKILL)\n"
        "    os.waitpid(pid, 0)\n"
        "lab.output('forks', {'made': len(pids), 'errno': stopped})\n"
    )
    forked = run_and_wait(api, forks, timeout=40)
    assert forked["status"] == "succeeded", forked["error_message"]
    [made] = outputs(api, forked["id"])
    result = api.get(f"/python-lab/artifacts/{made['id']}/download").json()
    note("os.fork() loop", result)
    assert result["errno"] == 11 and 0 < result["made"] < sandbox.PIDS_LIMIT  # EAGAIN


# --- Output caps (4.8) --------------------------------------------------------------------------------------------


def test_the_output_caps(org_a: Org, docker: sandbox.DockerBackend) -> None:
    api = signed_in(org_a)
    many = run_and_wait(api, "for i in range(51):\n    lab.output(f'o{i}', i)\n")
    assert many["error_message"] == "OutputLimitError: A run can make at most 50 outputs."

    chatty = run_and_wait(api, "for i in range(10_000):\n    print('x' * 99)\n")  # 1,000,000 bytes
    logs = data(api.get(f"/python-lab/jobs/{chatty['id']}/logs?limit=5000"))
    printed = [i["text"] for i in logs["items"] if not i["text"].startswith("[system]")]
    note("1 MB of prints, bytes kept", sum(len(t) + 1 for t in printed))
    assert logs["truncated"] is True and sum(len(t) + 1 for t in printed) == 20_000

    # 300 MB written straight into /job/out (not through lab.output), the script carrying on afterwards.
    flood = (
        "import time\n"
        "block = b'x' * (10 * 1024 * 1024)\n"
        "for i in range(30):\n"
        "    with open(f'/job/out/junk{i}.bin', 'wb') as handle:\n"
        "        handle.write(block)\n"
        "time.sleep(8)\n"
    )
    flooded = run_and_wait(api, flood, timeout=40)
    note("300 MB into /job/out, running to done (s)", took(flooded))
    note("300 MB into /job/out, error", flooded["error_message"])
    assert flooded["error_message"] == "OutputLimitError: Outputs went over 200 MB."
    assert took(flooded) < 10  # killed by the watchdog, before the time limit (the script would sleep past it)
    assert_cleaned_up(docker, flooded["id"])


# --- Concurrency (4.3) --------------------------------------------------------------------------------------------


def test_five_containers_at_once_and_ten_per_member(org_a: Org, docker: sandbox.DockerBackend) -> None:
    api = signed_in(org_a)
    ids = [data(submit(api, SLEEPER.format(seconds=6)))["job_id"] for _ in range(7)]
    deadline = time.monotonic() + 40
    while True:
        states = [job(api, i) for i in ids]
        if sum(s["status"] == "running" for s in states) == 5:
            break
        assert time.monotonic() < deadline, [s["status"] for s in states]
        time.sleep(0.2)
    running = docker.client().containers.list(filters={"label": sandbox.JOB_LABEL})
    note("containers running at once", len([c for c in running if c.labels.get(sandbox.JOB_LABEL) in ids]))
    assert sorted(s["queue_position"] for s in states if s["status"] == "queued") == [1, 2]
    ids += [data(submit(api, SLEEPER.format(seconds=1)))["job_id"] for _ in range(3)]
    eleventh = submit(api, STARTER)
    assert eleventh.status_code == 429
    assert all(wait(api, i, timeout=120)["status"] == "succeeded" for i in ids)


# --- Output kinds (4.8) -------------------------------------------------------------------------------------------


def test_the_output_kinds_of_the_runtime_libraries(org_a: Org, docker: sandbox.DockerBackend) -> None:
    api = signed_in(org_a)
    code = (
        "import matplotlib.pyplot as plt\n"
        "import plotly.express as px\n"
        "import seaborn as sns\n"
        "fig, ax = plt.subplots()\n"
        "ax.plot([1, 2, 3], [3, 1, 2])\n"
        "lab.output('line', fig)\n"
        "lab.output('bars', px.bar(x=['a', 'b'], y=[1, 2]))\n"
        "lab.output('hist', sns.histplot(x=[1, 2, 2, 3]))\n"
        "lab.output('stats', {'n': 3, 'avg': 2.5})\n"
        "lab.output('note', 'hello')\n"
        "lab.output('polars', __import__('polars').DataFrame({'a': [1, 2]}))\n"
    )
    done = run_and_wait(api, code)
    assert done["status"] == "succeeded", done["error_message"]
    found = {o["name"]: o for o in outputs(api, done["id"])}
    assert {name: (o["kind"], o["mime_type"]) for name, o in found.items()} == {
        "line": ("image", "image/png"),
        "bars": ("plotly", "application/vnd.plotly.v1+json"),
        "hist": ("image", "image/png"),
        "stats": ("json", "application/json"),
        "note": ("text", "text/plain"),
        "polars": ("dataframe", "application/vnd.apache.parquet"),
    }
    png = api.get(f"/python-lab/artifacts/{found['line']['id']}/download")
    assert png.content[:8] == b"\x89PNG\r\n\x1a\n" and png.headers["content-type"] == "image/png"
    page = api.get(f"/python-lab/artifacts/{found['bars']['id']}/download")
    assert page.headers["content-type"].startswith("text/html") and "Plotly.newPlot" in page.text
    assert api.get(f"/python-lab/artifacts/{found['stats']['id']}/download").json() == {"n": 3, "avg": 2.5}
    assert found["note"]["preview"] == {"text": "hello"}
    assert found["polars"]["row_count"] == 2

    only_df = run_and_wait(api, "import pandas as pd\ndf = pd.DataFrame({'a': [1, 2]})\n")
    assert [o["name"] for o in outputs(api, only_df["id"])] == ["df"]


# --- The done-when, end to end (plan 11 OVERVIEW; phase 10's Python Script step) -----------------------------------

DAILY_ROLLING = (
    "import pandas as pd\n"
    "\n"
    "daily = sales.groupby('sold_on', as_index=False)['revenue'].sum().sort_values('sold_on')\n"
    "daily['rolling_3d'] = daily['revenue'].rolling(3).mean()\n"
    "lab.output('daily_rolling', daily)\n"
)


def test_a_rolling_average_from_a_container_becomes_a_dataset_a_chart_reads(
    org_a: Org, docker: sandbox.DockerBackend
) -> None:
    """The OVERVIEW done-when with nothing stood in: a staged table, a rolling average worked out in a container,
    saved as a dataset, read back by a Phase 04 chart."""
    api = signed_in(org_a)
    connection_id = upload_demo(api)
    done = run_and_wait(api, DAILY_ROLLING, [sql_input(connection_id, "SELECT sold_on, revenue FROM demo_sales")])
    assert done["status"] == "succeeded", done["error_message"]
    [output] = outputs(api, done["id"])
    assert (output["name"], output["kind"], output["row_count"]) == ("daily_rolling", "dataframe", 12)
    response = api.post(f"/python-lab/artifacts/{output['id']}/dataset", json={"name": "Daily Revenue Rolling"})
    assert response.status_code == 201, response.text
    dataset = data(response)
    assert (dataset["source_type"], dataset["import_status"], dataset["imported_row_count"]) == (
        "python",
        "succeeded",
        12,
    )
    reply = chart_preview(api, dataset["id"], "table", {"queryMode": "raw", "rawColumns": ["sold_on", "rolling_3d"]})
    assert reply.status_code == 200, reply.text
    rows = sorted(data(reply)["rows"], key=lambda r: str(r["sold_on"]))
    # A day's total is 70,024.5 + 54 x day in the demo data, so the third day's 3-day average is 70,078.5.
    assert rows[0]["rolling_3d"] is None and rows[1]["rolling_3d"] is None
    assert rows[2]["rolling_3d"] == pytest.approx(70_078.5)


def test_a_workflow_python_step_runs_in_a_container(
    org_a: Org, docker: sandbox.DockerBackend, mailer: MemoryMailer
) -> None:
    api = signed_in(org_a)
    workflow = with_python(api, complete(api), ROLLING)
    found = run_workflow(api, workflow["id"])
    assert found["status"] == "succeeded", found
    step = steps(found)["py"]
    assert (step["rows_in"], step["rows_out"]) == (3, 3)
    job = data(api.get(f"/python-lab/jobs/{step['python_job_id']}"))
    assert job["status"] == "succeeded" and job["script_name"] == "Daily sales - Rolling average"
    assert len(mailer.outbox) == 1
    assert_cleaned_up(docker, step["python_job_id"])
