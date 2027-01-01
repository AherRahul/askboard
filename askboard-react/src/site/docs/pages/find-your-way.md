---
title: 'A tour of the workspace'
navTitle: 'A tour of the workspace'
description: 'A tour of Home, the sidebar, the quick launcher and the top bar, so you know where each part of Askboard lives and the fastest way to reach it.'
group: 'Start here'
order: 3
updated: '2026-12-26'
---

The sidebar gets you to any page in Askboard in a click or two. Anything that has a name, you can reach from the keyboard: press Ctrl+K and type a few letters.

## The home page

Signing in takes you to **Home**. It gives you an overview of the workspace: what it contains, how its queries are running and who belongs to it.

| Card           | What it shows                                                                                                                                      |
| -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| Counts         | The number of **Boards**, **Charts**, **Datasets** and **Members** in the workspace.                                                               |
| Query activity | SQL editor queries per day for the past 30 days, as two lines, **Succeeded** and **Failed**. Click either label to hide its line or bring it back. |
| Query health   | The percentage of successful queries across the past 30 days (shown in red when it drops under 95%), plus the **Time per query**.                  |
| Members        | The newest people in the workspace, with their roles. **Manage** takes you to **Team & roles**.                                                    |
| Access & roles | Totals of admins, members and custom roles, plus **Invite** for adding someone by email. See [Members and roles](/docs/members-and-roles).         |

You only see the **Members** and **Access & roles** cards if your role is allowed to view the workspace's members.

## The sidebar

Pages in the sidebar are grouped by the kind of work they're for. You only see the ones your role can open, so your list may be shorter than this one.

- **Ask & see** holds Home, Ask AI, Boards, Team chat and Charts. Team chat is where your workspace talks in channels and direct messages; a dot on it marks unread messages. Guides: [Ask AI](/docs/insight-ai), [Boards](/docs/dashboards) and [Charts](/docs/charts).
- **Data** holds Sources, Datasets, SQL editor and Python editor. Guides: [Sources](/docs/connect-a-database), [Datasets](/docs/datasets), [SQL editor](/docs/sql-lab) and [Python editor](/docs/python-lab).
- **Automate** holds Automations, Query library, Data glossary, Run history and Alerts & digests. Guides: [Automations](/docs/workflows), [Query library and Run history](/docs/saved-queries-and-history), [Data glossary](/docs/data-context) and [Alerts & digests](/docs/alerts-and-reports).
- **Team & security** holds Team & roles, Access rules and Settings. Guides: [Members and roles](/docs/members-and-roles), [Access rules](/docs/row-and-column-security) and [Settings](/docs/workspace-settings).

From **Access rules** you can also get to the **Audit trail**, **AI log** and **Encryption keys** tabs.

At first the sidebar is a thin column of icons. Hover over one to read its name, or click the arrows below the logo to slide the full sidebar out over the page. The pin button docks it open next to the page, and your browser keeps that setting. On a phone, the same list opens from the menu button in the top left corner.

During the free trial or the grace period, an **Upgrade Plan** button appears at the foot of the sidebar and takes you to the pricing page. On a paid plan, admins get the button when the workspace has used up one of the plan's limits. See [Plans and limits](/docs/concepts#plans-and-limits).

## Search and quick launch

To open the quick launcher, click the search box at the top of any page or press Ctrl+K (⌘+K on a Mac) wherever you are. Type part of a name and matches appear, sorted into groups:

- **Actions**: shortcuts to create a chart or a board, or to open the SQL editor or the Python editor. You only see the ones your role permits.
- **Boards**, **Charts** and **Datasets**: before you type, the five of each that changed most recently; after, the ones whose names match.
- **Channels** and **People**: your team chat channels and conversations, so you can jump straight into one.
- **Pages**: every page in the sidebar.

Use the arrow keys to move up and down and Enter to open the selected item. Ctrl+Enter opens it in a new browser tab instead, and Esc closes the launcher.

## Notifications, help and your account

Three controls sit at the far right of the top bar.

### The bell

This is where team chat tells you what needs you: mentions of your name, direct and group messages, new comments on boards you own or have commented on, and @all when you've asked to hear about it. A badge counts your unread direct and group messages plus unread mentions, showing 9+ beyond nine. Select a notification to open the conversation at that message, or a comment to open its board with the comments panel showing. **Mark all as read** appears while anything is unread. If team chat is off for the workspace, or your role can't read team chat, the list stays empty.

### The question mark

It opens **Help & Resources**. **Keyboard Shortcuts** lists the shortcuts shown below, and **Contact Support** opens a new email to the support team.

### Your name

This displays your own name and the workspace name. Click it and choose **User Settings** to update your name, mobile number or password, turn on two-step sign-in, or review the devices you're signed in on (more in [Profile and two-step sign-in](/docs/account-security)). **Sign out** is in the same menu.

## Keyboard shortcuts

| Shortcut    | Works in                  | Action                               |
| ----------- | ------------------------- | ------------------------------------ |
| Ctrl+K      | Anywhere                  | Bring up the quick launcher          |
| Ctrl+Enter  | Python editor, SQL editor | Execute what's in the editor         |
| Ctrl+S      | Python editor, SQL editor | Save what's in the editor            |
| Shift+Alt+F | Python editor, SQL editor | Lay the code out neatly              |
| Ctrl+S      | Data glossary             | Store the description you're editing |
| Esc         | Dialogs and the launcher  | Close and discard any changes        |

Mac users press ⌘ where this table says Ctrl.

## Pages you can't open

Following a link to a page outside your role doesn't leave you on a blank screen. Askboard shows **You can't open**, names the page and explains that your role doesn't cover it. When an admin has turned that part of the product off for the whole workspace, the page tells you that instead. To get access, talk to an admin; [Members and roles](/docs/members-and-roles) and [Workspace features](/docs/settings-features) explain the settings involved.

> [!TIP]
> Just getting started? The [Quickstart](/docs/quickstart) covers the key pages in the same order you'll use them.

```cards
[Quickstart](/docs/quickstart): Go from a file to a shared board in roughly fifteen minutes.
[How it fits together](/docs/concepts): See how the parts of Askboard connect.
```
