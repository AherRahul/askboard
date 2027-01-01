---
title: 'Query library and Run history'
navTitle: 'Query library and Run history'
description: 'Store the queries you want to reuse, and look up any query run in the SQL editor along with who ran it, how long it took and the reason it failed.'
group: 'Query and model'
order: 3
updated: '2026-12-26'
---

The Query library holds the queries you want to keep. Run history logs every query that runs in the SQL editor, so last week's work is still there when you need it.

## Query library

In the SQL editor, **Save** stores the current query. Anyone with permission to read the Query library finds them on the **Query library** page in the sidebar. Each one shows who saved it, its connection and schema, and the opening lines of its SQL. You can search by name or by SQL, change the sort order, and flip between **All** and **Mine**.

| Action             | What it does                                                                                                                                                             |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Open in SQL editor | Loads the query into a new SQL editor tab on the right connection so you can run it straight away. Clicking the name works too.                                          |
| Edit               | Lets you rename it or change its SQL.                                                                                                                                    |
| Delete             | Once you confirm, removes it for the whole workspace. There's no undo.                                                                                                   |
| Verified Answers   | The second tab on the page. It pairs questions with SQL that is known to answer them correctly, and Ask AI follows it. See [Teach Ask AI your data](/docs/data-context). |

One person can't have two saved queries with the same name. When a connection is deleted, the queries saved against it go too.

> [!TIP]
> Give a saved query the name of the question it answers (Monthly orders and revenue, say), not the names of its tables. People search by question.

## Run history

**Run history** keeps a log of every SQL editor query run in the workspace. Turn to it to repeat a query, to check who ran a query, or to work out why one failed.

### The summary

At the top, three cards always describe the past 24 hours, no matter how the filters below are set: **Total Queries (24h)**, **Avg Execution Time** and **Failure Rate**.

### Each row

| Column            | What it shows                                                                                  |
| ----------------- | ---------------------------------------------------------------------------------------------- |
| Status            | Success, failed, stopped, or still running.                                                    |
| SQL Query Preview | The opening of the query, plus the error message if it failed. Click the row for the full SQL. |
| User              | The person who ran it.                                                                         |
| Source / Schema   | The connection used.                                                                           |
| Duration and Rows | The run time and the number of rows returned.                                                  |
| Executed At       | The time it ran.                                                                               |
| SQL editor        | Loads the query into the SQL editor so you can run or edit it.                                 |
| Copy SQL          | Copies the full query.                                                                         |
| Delete            | Takes a failed query out of the history.                                                       |

Use the **Columns** button beside the filters to hide any columns you don't want.

### Find a query

| Control            | What it does                                                                                           |
| ------------------ | ------------------------------------------------------------------------------------------------------ |
| Search run history | Matches queries on their SQL, on who ran them, or on the connection name.                              |
| Status             | **All**, **Success**, **Failed** or **Running**. Queries that were refused or stopped count as Failed. |
| User               | Show a single person's queries, or everybody's.                                                        |
| Timeframe          | Pick **Last 24 Hours** or **Last 7 Days**, widen it to **Last 30 Days**, or choose **All Time**.       |
| Export CSV         | Saves the list as currently filtered, up to 50,000 queries.                                            |
| New SQL Query      | Takes you to the SQL editor with a blank tab.                                                          |

You can delete failed queries only, and only if you ran them or you're a workspace admin. Successful runs remain until they age out of the history.

The workspace decides how long history lasts, through **Run History Retention (days)** under **Settings** > **Governance & guardrails**. Unless your admins set another value, it's 90 days. See [Governance and guardrails](/docs/settings-guardrails).

## Who sees what

Each role is given its own separate permissions for the Query library and for Run history, set in [Members and roles](/docs/members-and-roles):

| Permission           | What it allows                                                             |
| -------------------- | -------------------------------------------------------------------------- |
| Read Query library   | View all saved queries in the workspace.                                   |
| Manage Query library | Change and delete saved queries.                                           |
| Read Run history     | View every query run in the workspace, on the **Run history** page.        |
| Run SQL              | Load a query into the SQL editor, on any connection you're allowed to use. |

People who can run SQL but lack **Read Run history** still find their own runs on the **History** tab in the SQL editor.

```cards
[SQL editor](/docs/sql-lab): Write queries, run them and save them.
[Verified answers](/docs/data-context): Show Ask AI the correct SQL for questions that keep coming up.
```
