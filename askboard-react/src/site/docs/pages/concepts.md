---
title: 'How Askboard is organized'
navTitle: 'How it fits together'
description: 'The handful of building blocks behind everything in Askboard, how each one feeds the next, who is allowed to do what, and how plans and the free trial work.'
group: 'Start here'
order: 2
updated: '2026-12-26'
---

Everything in Askboard is made from a small set of pieces, and each piece is built on the one before it. Learn these few, and both the app and the rest of these docs get much easier to follow.

## The building blocks

Data flows one way only, down the table below from the first row to the last. Every block is made from the block above it.

| Order | Block       | What it is                                                                                                |
| ----- | ----------- | --------------------------------------------------------------------------------------------------------- |
| 1     | Connection  | Something the workspace is able to read: a database, a warehouse or an uploaded file.                     |
| 2     | Exploration | The place you work out your question: Ask AI, the SQL editor or the Python editor.                        |
| 3     | Dataset     | A Python editor result, a table or a SQL query, with descriptions on its columns and its metrics defined. |
| 4     | Chart       | A visual answer to one question, always drawn from a single dataset.                                      |
| 5     | Board       | One page that brings together charts, filters and text.                                                   |

Some other pieces sit alongside that chain. **Alerts & digests** look at a chart, a dataset or a board on a schedule and let people know the result. **Automations** carry data from sources to outputs and reshape it along the way. Through AI connectors (MCP), AI clients like Claude and ChatGPT can use everything listed here; see [AI connectors](/docs/ai-connectors).

## Workspaces

Each organization gets its own workspace in Askboard. The connections, datasets, charts, boards, members and settings inside it are private to that workspace, and no two workspaces share anything. A workspace also gets its own web address, built from the name it was given at creation.

A person may be a member of several workspaces, with a different role in each one. If your account belongs to more than one and you sign in at the main address, Askboard asks you to **Choose a workspace**. Once inside, you only ever see the workspace you picked.

## From data to board

### Connection

Everything Askboard needs in order to read a database, a warehouse or an uploaded file. Passwords, keys and tokens are encrypted when stored, and once saved they're never displayed again. See [Connect a database](/docs/connect-a-database).

### Exploration

Look at the data before charting it. SQL goes in the SQL editor and pandas in the Python editor, while Ask AI takes questions in plain English. The query you finish with becomes your dataset.

### Dataset

A named table, SQL query or Python editor result. Charts can query it live from the database (a direct query), or read a saved snapshot that refreshes on a schedule (an import). Any column descriptions and metrics you add to it are shared by all the charts on it and by Ask AI too. See [Create a dataset](/docs/datasets).

### Chart

A view of one dataset, made up of a visualization type, the columns in each slot, filters and formatting. See [Build a chart](/docs/charts).

### Board

A grid of charts, plus filters that affect several charts together, tabs, saved views and a record of past versions. See [Boards](/docs/dashboards).

> [!NOTE]
> Askboard warns you before you delete something that other things rely on. The **Used by** tab of a dataset lists everything built on it, so you know what would break before you change or remove it.

## Who can do what

Two roles come with every workspace. **admin** has full rights across the workspace. **member** grants nothing by itself: a member's rights come entirely from the custom roles an admin gives them.

Admins assemble custom roles out of single permissions, for example the right to read boards but not to manage datasets. A custom role can also be confined to chosen sources, datasets, charts or boards. See [Members and roles](/docs/members-and-roles).

Access rules work on top of roles. They decide, person by person, which of a dataset's rows and columns each person can see. The rules travel with the data into charts, boards, alerts and Ask AI answers, and anyone a rule covers can't query that connection directly from the SQL editor or the Python editor. See [Access rules](/docs/row-and-column-security).

## Plans and limits

All new workspaces begin with a 14-day free trial, with no cap on what you can add. During the trial, and in the grace period that follows it, an **Upgrade Plan** button at the foot of the sidebar takes you to the pricing page.

When the trial runs out with no plan chosen, you get 7 more days of grace and the workspace keeps running. Throughout those days, admins see a banner across the top of every page giving the date the workspace will lock.

Once grace is over, the workspace stays locked until a plan is active. Anyone opening it gets a locked screen in place of the app. Admins are offered ways to view the plans and to contact sales, and everyone else is asked to speak to an admin. A locked workspace loses nothing, and it unlocks the moment a plan is in place.

Paid plans may put a ceiling on the number of boards, charts, datasets, sources, custom roles and members. Hitting a ceiling just blocks adding more; nothing you've already built is removed. To see your plan, its dates and your usage against each limit, look at the plan card at the top of **Settings** > **General & regional**.

## Glossary

| Term              | Meaning                                                                                                                                |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| Workspace         | The private space of one organization, with its own address, data, members and settings.                                               |
| Connection        | Any database, warehouse or uploaded file that the workspace reads. You'll find them on the **Sources** page.                           |
| Dataset           | A table, SQL query or Python editor result saved under a name. Charts, boards, alerts and Ask AI all work from datasets.               |
| Physical dataset  | A dataset that reads a table or view unchanged.                                                                                        |
| Virtual dataset   | A dataset that reads what a SQL query returns.                                                                                         |
| Direct query      | A dataset that queries the database each time a chart asks for data. Answers may be reused briefly, within its data freshness setting. |
| Import query      | A dataset kept as a snapshot (Parquet files, queried with DuckDB) and refreshed manually or on a schedule.                             |
| Metric            | A calculation with a name, defined on a dataset (total revenue, for example), that any chart on the dataset can use.                   |
| Calculated column | An extra column, defined once, whose values come from the dataset's other columns.                                                     |
| Chart             | One visualization of one dataset.                                                                                                      |
| Board             | Charts and other blocks arranged on a grid, with filters, tabs and saved views.                                                        |
| Saved query       | A SQL editor query stored under a name and listed in the **Query library**.                                                            |
| Role              | A bundle of permissions. All workspaces have the built-in admin and member roles, and admins can create custom ones.                   |
| Resource scope    | A restriction that confines a custom role to certain sources, datasets, charts or boards.                                              |
| Access rule       | A row filter or a hidden column applied to certain roles or members (**Access rules** in the sidebar).                                 |
| Data glossary     | Descriptions of a database's tables and columns, which Ask AI reads before it writes SQL.                                              |
| Verified answer   | A question matched with SQL that is known to answer it correctly. Ask AI follows it.                                                   |
| MCP               | Model Context Protocol: how AI clients like Claude and ChatGPT link up with a workspace.                                               |
| Grace period      | The 7 days between a trial ending with no plan and the workspace locking.                                                              |

```cards
[Quickstart](/docs/quickstart): Use every piece in turn, from a file to a shared board.
[Members and roles](/docs/members-and-roles): Control who can see and change each thing.
```
