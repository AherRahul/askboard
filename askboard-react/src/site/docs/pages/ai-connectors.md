---
title: 'AI connectors (MCP): how they work'
navTitle: 'Overview'
description: 'With AI connectors, Claude, ChatGPT, Gemini and command-line tools can work inside your workspace: answering from your data, building charts and boards, scheduling digests. They always act as you and can never do more than you can.'
group: 'AI connectors (MCP)'
order: 1
updated: '2026-12-26'
---

An AI connector lets the AI app you already use reach into Askboard during a chat. The app acts in your name, so it can only see what you can see, and anything risky waits until you approve it.

## What AI connectors are

Each Askboard workspace can run an MCP server of its own. MCP stands for Model Context Protocol, an open standard through which an AI app can call tools that another service provides. Once you've connected your AI client to the workspace's MCP server, the client can look up your datasets, run queries on them and make new things in your workspace whenever a conversation calls for it.

You'll find the server's address, and setup steps for each client, in **Settings** > **AI connectors (MCP)** under **Setup**.

## What you can ask

- "Last quarter, which region brought in the most revenue, and how good was its margin?"
- "Using the Orders dataset, propose charts that explain where our profit comes from."
- "Make me a board of orders per week split by channel, filterable by date."
- "Send me the Sales overview board by email each Monday at 9."
- "Write a description for each column in Orders." (needs the **Semantic layer** and **Data glossary** toolsets)

If the AI wants to show you a chart or a board, Askboard hands it a brief summary along with a link that opens the item in Askboard. Charts and boards you can interact with inside the chat itself are not available yet.

## How it works

| Step                     | Detail                                                                                                                                                                                                     |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1. Connect               | Put your workspace's MCP server URL into your AI client. Then either sign in to Askboard in the browser (Claude, ChatGPT, Gemini) or use a personal API key (for Claude Code, the Gemini CLI and scripts). |
| 2. Pick its limits       | Set the connection's access level and toolsets. You can pick anything up to what your workspace and your role permit.                                                                                      |
| 3. Ask                   | Acting as you, the client calls Askboard tools: whoami, list_datasets, query_dataset, build_dashboard and so on.                                                                                           |
| 4. Every call is checked | Each call is checked against your data scopes, your permissions and your row and column rules, just as it would if you did the same thing in the app.                                                      |
| 5. Risky steps pause     | Sharing, deleting, sending anything to other people or adding a board doesn't go ahead. It produces an approval link instead.                                                                              |

## Three layers of limits

Three separate layers set the limits, and a connection can do something only when all three permit it:

- **The workspace policy**: admins decide whether AI connectors are on in the first place, which toolsets and access levels a connection can ever hold, and how raw SQL, approvals and daily limits work. Details in [Turn on and set the policy](/docs/mcp-setup).
- **Your role**: you need **Connect AI Clients** before you can connect anything. Each toolset other than Core needs its own **AI toolset** permission, and the higher access levels need **AI may change things** (Write) or **AI may use admin tools** (Admin). Details in [Members, roles and permissions](/docs/members-and-roles).
- **The connection**: the access level and toolsets you picked for a particular key or app. You can cut these back whenever you like. Details in [Personal API keys and connections](/docs/mcp-keys).

Beneath all three layers, each call is still bound by your own permissions and data rules. If you can't see a row, an AI client can't either.

## Access levels

- **Read**: lets the client read the data, charts and boards visible to you. All connections have it.
- **Write**: lets the client create and edit things on your behalf. Risky changes still need your approval first.
- **Admin**: opens the admin tools for the workspace, which cover members, roles and access rules, plus searching the Audit trail. Admin tools must be switched on for the workspace, and you must hold the same rights yourself.

The tools themselves are grouped into toolsets. Besides **Core**, there are **Charts**, **Boards**, **Data glossary**, **Delete & restore**, **Raw SQL & Python**, **Schedules**, **Semantic layer**, **Warehouse**, **Automations** and **Workspace admin**. The [tools and prompts reference](/docs/mcp-tools) lists every tool.

## What an AI client can't do

- Go beyond your own access. Every call is held to your permissions, your scopes and your row and column rules.
- Run SQL of its own on your database. The exception is when an admin has turned raw SQL on and your connection includes the **Raw SQL & Python** toolset. Otherwise it states what it wants to find out, such as revenue per month, and Askboard writes the query.
- Make a dataset by sending its own SQL. Instead, it lists the tables, joins, filters and totals it needs; Askboard checks these against your database and produces the SQL.
- Create a new dataset on a database where row or column rules already cover you. Do that yourself in Askboard, then put the rules on the new dataset.
- Add a board without your say-so. It prepares the board and sends you an approval link. If you decline, or never reply, no board is added.
- Share, delete or send anything to other people unless you approve it.
- See database ids. Your datasets, charts, boards and people reach it as codes, and those codes only work through the connector and inside your workspace. Ids stored in your own rows, such as order numbers, count as data; use a column rule to hide them.
- Get into another workspace. Each connection belongs to exactly one.
- Carry on once you revoke its key or disconnect it, or once an admin switches AI connectors off.

A record is kept of everything AI clients do: see [Approvals, undo and the AI log](/docs/ai-approvals).

## Ask AI or an AI client?

The two suit different jobs:

|                                  | Ask AI                                     | AI connectors (MCP)                                                |
| -------------------------------- | ------------------------------------------ | ------------------------------------------------------------------ |
| Where you type your question     | In Askboard itself                         | Claude, ChatGPT, Gemini, a command-line tool or an agent you built |
| Whose permissions and data rules | Yours                                      | Yours                                                              |
| Which AI account is used         | Your organization's key, added by an admin | The account of the AI client                                       |
| Good for                         | Fast answers right beside your boards      | Building things, automation, work that spans several tools         |

## Both use the same tools

Under the hood, Ask AI and AI clients call one shared set of Askboard tools and obey one approval rule. Their calls all land in the AI log, giving you a single place to review them.

## Get started

1. An admin switches AI connectors on, following [Turn on and set the policy](/docs/mcp-setup).
2. You add your client, following [Connect a client](/docs/mcp-connect-clients).
3. Try one of the ready-made prompts. Most clients put the server's prompts, such as "Answer a data question", in a prompt or slash-command menu.

> [!TIP]
> Describe your data before you start. AI clients use the very same table and column descriptions that Ask AI reads: see [Teach Ask AI your data](/docs/data-context).

```cards
[Connect a client](/docs/mcp-connect-clients): Claude, ChatGPT, Gemini, Claude Code and others.
[Turn on and set the policy](/docs/mcp-setup): Admins switch AI connectors on and choose the limits.
```
