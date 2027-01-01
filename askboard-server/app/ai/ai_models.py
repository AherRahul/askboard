"""The only place Claude model ids are written (plan 08 section 4.2), with the per-answer limits.

The plan names this file `app/config/ai_models.py`; `app.config` is already a module (the DV_* settings), so it
lives here instead. Nothing else in the code base names a model id: read these constants.
"""

from __future__ import annotations

# The model an empty Model field means. A workspace may type any Claude id (for example "claude-opus-5-5" for
# complicated, multi-step questions).
DEFAULT_CLAUDE_MODEL = "claude-sonnet-5-5"

# output_config.effort, set explicitly on every call (thinking can't be switched off on current models; a lower
# effort is how to spend less).
EFFORT = "medium"

MAX_TOKENS = 16000  # per model call
MAX_MODEL_CALLS = 12  # Explore mode step limit
MAX_TOOL_CALLS = 20  # per question
ANSWER_TIME_LIMIT_S = 180

# The server-side refusal fallback (the API retries a declined request on a fallback model it picks).
FALLBACK_BETA = "server-side-fallback-2026-07-01"
FALLBACKS = "default"

# A scripted stand-in for the provider, for tests and the dev-only end-to-end runs. It is offered only when
# DV_AI_FAKE_MODEL is on; it never reaches a provider and costs nothing.
FAKE_MODEL = "fake-scripted"
