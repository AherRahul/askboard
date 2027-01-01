"""Platform limits and shared texts of Python Lab (plan 11 sections 4.3, 4.8 and 4.12). The workspace guardrails
(phase 07: python_timeout_seconds, python_memory_mb, python_max_result_rows) and the environment's own limits are
combined with these in app.pylab.limits."""

from __future__ import annotations

MAX_CODE_BYTES = 20_000
MAX_INPUTS = 20
DEFAULT_ROW_LIMIT = 10_000
MAX_INPUT_ROWS = 100_000
MAX_ARTIFACTS_PER_JOB = 50
MAX_LOG_BYTES = 20_000
ARTIFACT_RETENTION_DAYS = 30
JOB_RETENTION_DAYS = 90
# Runs going at once in a workspace (the plan's "5 runs at once"; phase 12's plans may change it).
MAX_CONCURRENT_JOBS = 5
# Queued or running jobs one member may have (4.3).
MAX_QUEUED_PER_MEMBER = 10
# Data reads of a table output: the first page and the most one call returns (6.11).
DATA_PAGE = 500
DATA_PAGE_MAX = 1_000
# The watchdog's allowance on top of the time limit for the container to start (4.4 step 7).
START_ALLOWANCE_SECONDS = 5
# How long one inline preview of SQL may take (6.13).
PREVIEW_TIMEOUT_SECONDS = 30

# Names a staged DataFrame can't take (3.3), besides Python keywords and builtin names: the sandbox's own names.
RESERVED_ALIASES = frozenset({"lab", "tables", "pd", "np"})

# The starter script of a new tab (3.9).
STARTER_SCRIPT = (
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
