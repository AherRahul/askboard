/**
 * The shapes of the AI connectors API (plan 09, sections 6.1 to 6.6) as the settings page and the Connect an AI app
 * page read them: the server's own models, from the generated OpenAPI types (`npm run api:types`), under the names
 * the pages use.
 */
import type { Schemas } from '../../shared/api/client';

/** An access level ("read", "write", "admin") or toolset ("core", "charts", ...) the member may or may not pick;
 * when not `allowed` the card is faded and shows `reason` in place of its description (plan 4.2). */
export type IMcpChoice = Schemas['McpChoiceOut'] | Schemas['McpConnectLevel'] | Schemas['McpConnectToolset'];

/** One toolset of the catalogue (4.2), in registry order; `default`: in the workspace's `default_toolsets`. */
export type IMcpToolset = Schemas['McpToolsetOut'];

/** What the signed-in member may choose in the key dialog, with "Use workspace defaults" (ours, 6.1). */
export type IMcpMemberChoices = Schemas['McpMemberOut'];

/** GET /mcp/overview (6.1). `module_off`: Workspace features switched the AI Connectors (MCP) module off. */
export type IMcpOverview = Schemas['McpOverviewOut'];

/** "email" (a code is emailed) or "totp" (two-step sign-in is on: the authenticator app's code). */
export type CodeMethod = IMcpMemberChoices['code_method'];

/** GET /mcp/settings (6.2): the workspace policy. Scopes are "aidv:read", "aidv:write", "aidv:admin". */
export type IMcpPolicy = Schemas['McpSettingsOut'];
export type RawSqlMode = IMcpPolicy['raw_sql_mode'];
export type WritePolicy = IMcpPolicy['write_policy'];

/** One row of GET /mcp/connections (6.3): a personal key or a signed-in app; `user`, `last_ip` and `calls_30d`
 * come with `scope=all` (Who uses AI connectors). */
export type IMcpConnection = Schemas['McpConnectionOut'];

/** Paging, plus "1 member, 1 active connection" with `scope=all`. */
export type IMcpConnectionsMeta = Schemas['McpConnectionsMeta'];

/** POST /mcp/keys (6.4): the key and the ready command are shown once (3.9). */
export type IMcpKeyReply = Schemas['McpKeyOut'];

/** GET /mcp/oauth-clients (6.5): admin-made clients only. */
export type IMcpOAuthClient = Schemas['McpOAuthClientOut'];

/** How an admin-made client sends its secret to the token endpoint. */
export type SecretMethod = 'client_secret_basic' | 'client_secret_post';

/** GET /mcp/connect/{request_id} (6.6): what the consent page shows; `refusal` is set when the member can't
 * connect this app (3.18's refusal states). */
export type IMcpConnectRequest = Schemas['McpConnectOut'];
