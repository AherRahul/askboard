---
title: 'Approvals, undo and the AI log'
navTitle: 'Approvals, undo and the AI log'
description: "AI can prepare work for you, but it can't affect other people or delete anything on its own. Those steps wait on an approval page for your decision, changes made by AI can be reversed, and every call is logged."
group: 'AI connectors (MCP)'
order: 6
updated: '2026-12-26'
---

Everything on this page applies equally to Ask AI and to AI clients connected over MCP. Because both work through one set of tools, they need approval in the same cases and are logged in the same place.

## What needs approval

| Action                                                                                                                      | Needs your approval                               |
| --------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- |
| Adding a new board, or a duplicate of one                                                                                   | Always                                            |
| Publishing a draft board, or sharing a board with members                                                                   | Always                                            |
| Sending a digest or alert to anyone other than you (addresses outside your domain are also flagged on the page)             | Always                                            |
| Editing a chart or board that is sent to other people by a digest                                                           | Always                                            |
| Running an automation that writes data or sends messages to other people                                                    | Always                                            |
| Deleting a chart, board, alert, digest or automation, or restoring an older board version                                   | Always                                            |
| Admin changes: inviting or removing members, or changing roles, role scopes, AI access or access rules                      | Always                                            |
| Creating or changing charts, datasets, alerts, digests and automations, editing a board, describing or refreshing a dataset | Only when your workspace asks before every change |

The last row depends on **How AI edits are handled** in the workspace policy. With **Make private drafts without asking** (the default), those changes go through immediately; with **Ask before every change**, each one waits. See [Turn on and set the policy](/docs/mcp-setup).

Only AI clients can share, delete, restore versions or make admin changes. Ask AI has no tools for those.

## Approve or reject a request

At the moment an AI asks for something that needs your approval, nothing has been done yet. The AI says so and hands you a link to an Askboard approval page. In Ask AI, the answer contains a **Waiting for your approval** card with a countdown and a **Review and approve** button.

```steps
## Check what's being asked
The page describes what will happen and shows the request's status. **Requested by** shows Ask AI, or the AI client plus the key or connection it used. **Why it needs approval** explains the reason. Two you might see are "Sends data to people other than you" and "Adds a board to the workspace". The details follow, such as the schedule and the recipients, along with **Exact request**, which reveals the precise arguments the AI sent.

## Make your choice
**Approve** carries the request out under your permissions; **Reject** leaves everything untouched. For a new board, or a copy of one, the buttons say **Yes, add it** (to approve) and **No, don't add it** (to reject) instead. Afterwards the page shows the outcome, and **Back to the app** returns you to where you were.
```

> [!NOTE]
> Requests expire 30 minutes after the AI makes them, and the page shows a countdown. Only the member the AI was acting for can open the page. The AI is able to check whether you approved and what the result was, so the conversation can continue from there.

Approving only ever covers what was on the page. Should the target change after the AI made its request (the board to be published, the chart or board to be sent, an automation's steps), the request is cancelled without running, with the message "It changed after the AI asked, so nothing ran." To find out what the AI would do now, ask it again. An approved request uses the rights you hold at the moment of approval. If it can't be carried out, the page tells you and nothing changes.

## Undo what an AI changed

Open **Settings** > **AI connectors (MCP)** and pick **Activity and changes** in the section list. The **AI changes** card shows everything AI clients and Ask AI have created, changed or deleted, most recent first. Toggle between **Mine** and **Everyone's**; seeing **Everyone's** requires **Manage AI Connectors**.

Every change gets its own undo button, labelled with what it will do. Something the AI created gets **Delete it**; something it changed gets **Put it back**; something it deleted gets **Restore it**; a board it published gets **Unpublish it**. The undo happens immediately, under your current permissions, and the row is then marked **Undone**. If the item has been changed again in the meantime, the undo is refused. Alerts, digests and automations that were deleted can't be brought back.

Ask AI also lets you undo from the answer itself: the card describing the change carries the same button.

## AI log

Everything AI clients and Ask AI do in the workspace is logged in the **AI log**: successful calls, refused calls, approvals, undos and any changes to the AI connectors themselves. On the **Access rules** page, it's the **AI log** tab; in the AI connectors settings, use **Open AI log** under **Activity and changes**. Viewing it requires **Manage AI Connectors** or **Read Audit trail**.

Entries appear newest first, 25 to a page:

- **Time** and **Who**: the moment it happened, and the member on whose behalf the AI acted.
- **Activity**: the tool that was called (for instance "Called query_dataset") or the event (for instance "Created a personal key").
- **Through**: either Ask AI, or the AI client plus the key or connection it used.
- **Outcome**: one of **Succeeded**, **Waiting for approval**, **Refused** or **Failed**, together with the reason.
- **Details**: **Arguments** shows exactly what the AI requested, with a copy button.

### Filters

You can filter by kind (**All activity**, **Tool calls**, **Approvals**, **Undos**, **Connections**, **Settings changes**), by result, by which AI was involved (**Ask AI** or **AI clients (MCP)**), by member, by tool and by a date range.

## Investigate something

1. Open the AI log and filter on the member and the dates you're interested in.
2. Look at the **Arguments** of the calls made around then.
3. Undo any change that shouldn't have happened, from **AI changes**.
4. To prevent a repeat, revoke the connection (see [Personal API keys and connections](/docs/mcp-keys)), switch off a tool or a toolset, or set the workspace policy so that every change asks first.

Events with no AI involved, such as sign-ins and permission changes, are kept in the [Audit trail](/docs/audit-log).

```cards
[Turn on and set the policy](/docs/mcp-setup): Choose what needs approval.
[Audit trail](/docs/audit-log): Every other event in the workspace.
```
