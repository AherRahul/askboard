"""The development launcher: a failed file watcher is replaced, never left to stall auto-reload."""

from __future__ import annotations

import logging
from collections.abc import Generator, Iterator
from pathlib import Path

import pytest
import uvicorn
from uvicorn.config import Config
from watchfiles import Change
from watchfiles._rust_notify import WatchfilesRustInternalError
from watchfiles.main import FileChange

from app import devserver
from app.devserver import RecoveringReload


def out_of_memory() -> WatchfilesRustInternalError:
    """The error the watcher raised in Docker Desktop when the VM ran short of memory."""
    return WatchfilesRustInternalError("error in underlying watcher: Cannot allocate memory (os error 12)")


def watcher(*results: set[FileChange] | Exception) -> Generator[set[FileChange], None, None]:
    """A stand-in watcher: hands out each poll result in turn, raising the ones that are errors."""
    for result in results:
        if isinstance(result, Exception):
            raise result
        yield result


@pytest.fixture
def reloader(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> RecoveringReload:
    # log_config=None keeps uvicorn from rewriting the test run's logging setup.
    config = Config("app.main:app", reload=True, reload_dirs=[str(tmp_path)], reload_delay=0, log_config=None)
    monkeypatch.setattr(devserver, "FIRST_WAIT", 0.001)
    return RecoveringReload(config, target=lambda sockets: None, sockets=[])


@pytest.fixture
def warnings_logged() -> Iterator[list[str]]:
    """What the reloader logs, caught on its own logger (uvicorn's loggers may not reach the root one)."""
    messages: list[str] = []

    class Catch(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            messages.append(record.getMessage())

    handler = Catch(level=logging.WARNING)
    logger = logging.getLogger("uvicorn.error")
    logger.addHandler(handler)
    yield messages
    logger.removeHandler(handler)


def test_a_watcher_that_works_changes_nothing(reloader: RecoveringReload, tmp_path: Path) -> None:
    edited = str(tmp_path / "charts.py")
    reloader.watcher = watcher(set(), {(Change.modified, edited)})
    assert reloader.should_restart() is None
    assert reloader.should_restart() == [Path(edited)]


def test_a_failed_watcher_is_replaced_and_the_api_reloads(
    reloader: RecoveringReload, monkeypatch: pytest.MonkeyPatch, warnings_logged: list[str]
) -> None:
    reloader.watcher = watcher(out_of_memory())
    started: list[RecoveringReload] = []

    def replacement(on: RecoveringReload) -> Generator[set[FileChange], None, None]:
        started.append(on)
        return watcher(set())  # the new watcher sees nothing: no changes happen to land on its first poll

    monkeypatch.setattr(devserver, "new_watcher", replacement)

    # Edits made while no watcher ran can't be seen, so the server reloads anyway.
    assert reloader.should_restart() == list(reloader.reload_dirs)
    assert started == [reloader]
    assert any("Cannot allocate memory" in m for m in warnings_logged)
    assert any("file watcher is back" in m for m in warnings_logged)


def test_changes_the_new_watcher_sees_are_the_ones_reported(
    reloader: RecoveringReload, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    edited = str(tmp_path / "service.py")
    reloader.watcher = watcher(out_of_memory())
    monkeypatch.setattr(devserver, "new_watcher", lambda on: watcher({(Change.modified, edited)}))
    assert reloader.should_restart() == [Path(edited)]


def test_a_watcher_that_keeps_failing_stops_the_api(
    reloader: RecoveringReload, monkeypatch: pytest.MonkeyPatch
) -> None:
    reloader.watcher = watcher(out_of_memory())
    started: list[int] = []

    def replacement(on: RecoveringReload) -> Generator[set[FileChange], None, None]:
        started.append(1)
        return watcher(out_of_memory())

    stopped: list[bool] = []
    monkeypatch.setattr(devserver, "new_watcher", replacement)
    monkeypatch.setattr(reloader, "shutdown", lambda: stopped.append(True))

    # Exiting with an error is what lets Docker's restart policy bring the API back with fresh code.
    with pytest.raises(SystemExit) as exited:
        reloader.should_restart()
    assert exited.value.code == 1
    assert stopped == [True]
    assert len(started) == devserver.MAX_FAILURES - 1


def test_stopping_the_api_while_waiting_ends_the_reloader(
    reloader: RecoveringReload, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails_as_the_api_stops() -> Generator[set[FileChange], None, None]:
        reloader.should_exit.set()
        raise out_of_memory()
        yield set()  # never reached: it only makes this function a generator

    reloader.watcher = fails_as_the_api_stops()
    started: list[int] = []
    monkeypatch.setattr(devserver, "new_watcher", lambda on: started.append(1) or watcher(set()))

    # StopIteration is how uvicorn's reloader loop learns to shut the server down.
    with pytest.raises(StopIteration):
        reloader.should_restart()
    assert started == []


def test_run_puts_the_recovering_reloader_in_place(monkeypatch: pytest.MonkeyPatch) -> None:
    cli = devserver.uvicorn_cli
    monkeypatch.setattr(cli, "ChangeReload", cli.ChangeReload)  # restored after the test
    ran: list[bool] = []
    monkeypatch.setattr(cli, "main", lambda: ran.append(True))
    devserver.run()
    # The name uvicorn.run reads when it starts the reloader, whatever imported it.
    assert uvicorn.run.__globals__["ChangeReload"] is RecoveringReload
    assert ran == [True]
