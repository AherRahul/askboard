---
title: 'Switch on AI connectors for your workspace'
navTitle: 'Turn on and set the policy'
description: 'AI connectors stay off until an admin with Manage AI Connectors switches them on. That admin also sets one policy for the whole workspace, which caps what any AI connection can do.'
group: 'AI connectors (MCP)'
order: 2
updated: '2026-12-26'
---

Admins set one policy for the whole workspace, and no AI connection can go beyond it. A member may ask for more on a key or a connected app, and their role may permit more, but the policy always wins.

## Turn AI connectors on

```steps
## Open the MCP settings
Open **Settings** > **AI connectors (MCP)**. If connectors are still off, a banner at the top reads **AI connectors are switched off**.

## Switch them on
Pick **Workspace policy** from the section list at the top and switch on **Allow AI connectors**.

## Check the policy and save
Go through the settings described below. When they look right, choose **Save** in the header of the **Workspace MCP policy** card (**Discard** throws away anything you haven't saved). The banner now reads **AI connectors are switched on**.
```

## The workspace policy

- **Allow AI connectors**: the master switch for this workspace's MCP server. Switch it off and no client can connect, and all existing keys and connections stop working. Nothing gets deleted.
- **Let CLI and desktop apps sign in**: some OAuth clients, such as Claude Code and the Gemini CLI, sign in on the computer they run on. With this on, they can sign in through the browser; with it off, a personal API key is their only way in. On by default.
- **Allow admin tools**: offers the admin tools, which manage members, roles and access rules and search the Audit trail. Only members who hold the matching rights can use them. Off by default.
- **Let AI clients run their own SQL**: either **Off** (the default) or **Policy-gated**. With Policy-gated, raw SQL is allowed, but not on a connection where a row-level security rule applies to the member. No setting gives AI clients raw SQL without limits.
- **How AI edits are handled**: with **Make private drafts without asking** (the default), an AI makes charts, datasets and similar items at once, acting as the member. With **Ask before every change**, every change has to be approved first. Whichever you pick, adding a board still waits for approval every time, and so do the risky ones: sharing, deleting and sending to others.

> [!NOTE]
> This approval setting covers Ask AI too. Ask AI and AI clients work through one set of tools under one set of rules.

## Toolsets and access levels

Three settings decide which tools a connection can reach and how far it can go:

- **Toolsets AI clients can use**: sets the upper limit for every key and connected app, no matter what its owner requests or what their role permits. Core can't be turned off. When you turn a toolset off, every connection loses it at the same moment; nothing is deleted, and turning it on again brings it back. To begin with, every toolset is allowed.
- **Access levels AI clients can have**: choose from **Read** (always on), **Write** and **Admin**. You can change Admin, and the **Workspace admin** toolset, only while **Allow admin tools** is on.
- **Toolsets a new connection starts with**: the set a new key or app gets when it's created. Unless you change it, that's **Core**, **Charts**, **Boards** and **Schedules**. Members can add others, within the limits of the workspace and of their role. A toolset you haven't allowed in the setting above can't be made a default.

The [tools and prompts reference](/docs/mcp-tools) lists the tools inside each toolset.

## Limits and lifetimes

| Setting                                  | Purpose                                                                                                                                                                                                                           | Allowed values and default                           |
| ---------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------- |
| **Extra allowed client hosts**           | Sign-in redirect hosts to accept on top of Claude, ChatGPT and Gemini, separated by commas. Put your own agent's host here.                                                                                                       | Up to 20, host names only.                           |
| **Email domains for AI-made digests**    | Where digests and alerts created by an AI client may be emailed. Your own domain is allowed without being listed. Addresses on any domain not listed are refused, and anything sent outside your domain still waits for approval. | Up to 20, domain names only.                         |
| **Turned-off tools**                     | Tools that AI clients can't call in this workspace, as a comma-separated list of names, for example run_sql, share_dashboard.                                                                                                     | Names must match exactly; an unknown one is refused. |
| **Daily tool call limit per connection** | The most calls one key or app can make in a day. Once a connection hits it, further calls are refused until midnight.                                                                                                             | 0 to 1,000,000. The default is 0, meaning no cap.    |
| **Personal key lifetime (days, max)**    | The maximum lifetime of a new personal API key.                                                                                                                                                                                   | 1 to 365 days, default 90.                           |
| **Sign-in token lifetime (minutes)**     | How long the access token of a signed-in client stays valid before it is renewed.                                                                                                                                                 | 5 to 1,440 minutes, default 60.                      |
| **Stay signed in for (days)**            | How many days a connected app remains signed in before the member must sign in again.                                                                                                                                             | 1 to 90 days, default 30.                            |

Apart from these settings, every connection has a fixed limit: no more than 120 requests a minute, and no more than 4 running at once.

## Who may connect

The policy caps the workspace as a whole. Within that cap, each role grants its members' AI connections the following:

| Permission                              | Grants                                                                                                                                                                                             |
| --------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Connect AI Clients**                  | The right to connect a client or create a personal API key in the first place. It comes with the Core toolset and the Read access level.                                                           |
| **AI toolset: Charts** (and the others) | A separate permission for every toolset other than Core: Charts, Boards, Data glossary, Delete & restore, Raw SQL & Python, Schedules, Semantic layer, Warehouse, Automations and Workspace admin. |
| **AI may change things**                | Use of Write, the access level that makes changes.                                                                                                                                                 |
| **AI may use admin tools**              | Use of the Admin access level, provided admin tools are turned on for the workspace.                                                                                                               |
| **Manage AI Connectors**                | Editing this policy, and viewing or revoking any member's connections.                                                                                                                             |

Admins have every one of these. For other roles, grant them in [Members, roles and permissions](/docs/members-and-roles).

## OAuth clients (Gemini Enterprise)

Most clients need no setup here: Claude, ChatGPT and the command-line tools register on their own the first time they connect. Some products, Gemini Enterprise among them, expect you to create a client ID and secret for them beforehand.

```steps
## Create the client
Pick **Who uses AI connectors** from the section list at the top, then choose **New client** on the **OAuth clients** card. Give it a **Name** and list the product's addresses under **Redirect URIs (one per line)**. Each must be an https address; for testing, http://localhost or http://127.0.0.1 also work. Under **Where the client puts its secret**, pick **In the Authorization header (Basic)** or **In the request body**. Finish with **Create client**.

## Copy the ID and secret
Both values appear in the **Your client ID and secret** dialog. Paste them into the other product (in Google Workspace, that's a custom MCP connection), then choose **Done**. You won't see the secret again. **Rotate secret** issues a fresh one, and the old one stops working immediately.
```

An OAuth client works with this workspace and no other. If you delete it, every connection that came in through it stops.

## Every connection in the workspace

The **Who uses AI connectors** section lists the personal keys and connected AI apps of all members, under a summary line with the number of members and active connections. Each row gives the **Member**, the **Connected app**, the time it was **Connected**, the time it was **Last used** together with the address of that last call, its **Calls, 30 days** and its **Access**. Choose **Revoke** to cut a connection off immediately. To also see connections that have ended, and why (expired, disconnected, revoked and so on), tick **Show ended connections**. **See what they did** takes you to the AI log, filtered to AI clients.

Members are always asked for a one-time code when they connect an app or create a key. A member's Askboard account can be linked to a single account per AI app at any one time.

In the same section list, **Activity and changes** records everything AI clients and Ask AI have created, changed or deleted, and lets you undo it. Details are in [Approvals, undo and the AI log](/docs/ai-approvals).

## Turn it off in an emergency

To cut off all AI access at once, switch **Allow AI connectors** off and save. All keys and connections in the workspace stop on the spot. For something narrower, disable one toolset, put a tool on the **Turned-off tools** list, or revoke one connection. Or disable the whole **AI Connectors (MCP)** module in **Settings** > **Workspace features**.

## See what happened

In **Activity and changes**, choose **Open AI log** for a list of all calls made by AI clients and Ask AI, refused calls included.

```cards
[Connect a client](/docs/mcp-connect-clients): The next step for your members.
[Tools and prompts reference](/docs/mcp-tools): The tools inside each toolset.
```
