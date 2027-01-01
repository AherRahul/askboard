"""Insight AI (plan 08): the assistant that answers questions about the workspace's data with Claude.

Layout:
- `ai_models`: the only place model ids and per-answer limits are written.
- `settings`: the workspace settings keys of this phase.
- `provider_keys`: the stored provider API keys, sealed with the workspace data key.
- `codes`: signed codes (`ds_...`) that tools take and return instead of database ids.
- `tools/`: the tool registry shared with the MCP server of phase 09.
"""
