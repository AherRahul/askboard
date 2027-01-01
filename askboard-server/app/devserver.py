"""Starts the API for development: uvicorn's auto-reload, made to survive a failing file watcher.

compose.yaml runs `python -m app.devserver` with the same arguments `uvicorn` takes.

Why it exists: in Docker Desktop the reloader polls the Windows bind mount, because file events don't
cross it. When the Docker VM runs short of memory (a full test run, say), a poll can fail with "Cannot
allocate memory". uvicorn treats that as the end of the reloader: its loop stops without stopping the
server process, so the API goes on answering with the code it last loaded, never reloads again, and
nothing says so.

Here a failed watcher is replaced instead. After a short wait a new watcher starts, and the server is
reloaded once, because edits made while no watcher was running would otherwise go unnoticed. If the
watcher keeps failing, the server is stopped and the process exits with an error, so Docker's restart
policy brings the API back with fresh code rather than leaving stale code running.
"""

from __future__ import annotations

import importlib
import logging
import sys
from collections.abc import Generator
from pathlib import Path
from types import ModuleType

from uvicorn.supervisors.watchfilesreload import WatchFilesReload
from watchfiles import watch
from watchfiles._rust_notify import WatchfilesRustInternalError
from watchfiles.main import FileChange

logger = logging.getLogger("uvicorn.error")

# The module uvicorn.main, which holds the command line and starts the reloader. Not `import uvicorn.main`:
# the package re-exports the command-line function under the same name, so `uvicorn.main` is that function.
uvicorn_cli: ModuleType = importlib.import_module("uvicorn.main")

# A watcher that fails this many times in a row, with no good poll in between, is given up on.
MAX_FAILURES = 8
# Seconds to wait before starting a new watcher. The wait doubles with each failure, up to the cap,
# so giving up takes about three minutes.
FIRST_WAIT = 2.0
LONGEST_WAIT = 30.0


def new_watcher(reloader: WatchFilesReload) -> Generator[set[FileChange], None, None]:
    """A watcher set up the way uvicorn sets up its own, in WatchFilesReload.__init__."""
    return watch(
        *reloader.reload_dirs,
        watch_filter=None,
        stop_event=reloader.should_exit,
        yield_on_timeout=True,
        ignore_permission_denied=True,
    )


class RecoveringReload(WatchFilesReload):
    """uvicorn's WatchFiles reloader, except that a failed watcher is replaced, not fatal."""

    def should_restart(self) -> list[Path] | None:
        failures = 0
        while True:
            try:
                changes = super().should_restart()
            except (WatchfilesRustInternalError, OSError) as error:
                failures += 1
                if failures >= MAX_FAILURES:
                    logger.error(
                        "The file watcher failed %d times in a row (%s). Stopping the API so that it "
                        "restarts with fresh code.",
                        failures,
                        error,
                    )
                    self.shutdown()
                    sys.exit(1)
                wait = min(FIRST_WAIT * 2 ** (failures - 1), LONGEST_WAIT)
                logger.warning("The file watcher failed (%s). Starting a new one in %.0f s.", error, wait)
                # Stopping the API (Ctrl+C, docker stop) ends the wait, and the reloader with it.
                if self.should_exit.wait(wait):
                    raise StopIteration from None
                self.watcher = new_watcher(self)
                continue
            if failures:
                logger.warning("The file watcher is back. Reloading to pick up edits made while it was down.")
                return changes or list(self.reload_dirs)
            return changes


def run() -> None:
    """Runs uvicorn's own command line, with RecoveringReload as its reloader."""
    # A global of uvicorn.main that its run() looks up when it starts the reloader, so replacing it is enough.
    vars(uvicorn_cli)["ChangeReload"] = RecoveringReload
    uvicorn_cli.main()


# The guard matters: uvicorn starts the server in a spawned process, which imports this module again.
if __name__ == "__main__":
    run()
