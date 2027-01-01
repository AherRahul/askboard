"""AI connectors (MCP), plan 09: the MCP server at /mcp on each workspace's host, personal API keys, OAuth sign-in
for Claude, ChatGPT and Gemini, and the workspace policy that limits all of them.

- `toolsets`, `policy`, `grants`: the 11 toolsets, the policy row and the three layers (4.2);
- `secrets`, `confirm`: keys and tokens stored as HMACs; "Confirm it's you" codes (4.9);
- `gate`: the connection check inside every MCP tool call;
- `transport`, `server`: the /mcp endpoint (bearer check, limits) and the MCP protocol handlers;
- `keys`, `connections`: personal keys and the connections list; `oauth`: sign-in, tokens and OAuth clients.
"""
