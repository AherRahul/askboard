---
title: 'Governance and guardrails'
navTitle: 'Governance and guardrails'
description: 'Control how long a query can run, how many rows it can return, how long chart answers are reused, the limits on the Python editor, and how long history is kept.'
group: 'Workspace settings'
order: 2
updated: '2026-12-26'
---

Guardrails keep a single heavy query or script from slowing the workspace down for everyone. They live in two cards under **Settings** > **Governance & guardrails**. Editing them requires the **Manage Organization Settings** permission; people with read access can see the values but not change them.

## Query timeouts and row limits

The **Query limits** card limits the SQL editor, Ask AI, and charts and boards that query a database directly.

| Setting                  | Effect                                                                                                                                                                                                                                                                                                                              |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Statement Timeout Limit  | How many seconds a query can run before it is cancelled, from 1 to 3,600 (default 30). Askboard sets it on the database session itself (statement_timeout for PostgreSQL, MAX_EXECUTION_TIME for MySQL), which means the database halts the query too. A dataset can set a shorter query timeout of its own, but not a longer one.  |
| Default Data Freshness   | The time a live chart's result is held and shared before the query is run again: **Real-time (1 min)**, **Standard (5 min)** (the default), **Hourly (1 hour)**, **Daily (24 hours)** or **Always fresh**. Datasets and charts can choose their own. Imported datasets ignore it, because their charts read the most recent import. |
| Maximum Row Return Limit | A switch that's off by default. When it's on, **Row limit** sets the maximum number of rows a single query can return, between 1 and 1,000,000, starting at 50,000. When it's off, the limits of each dataset and database apply instead.                                                                                           |

When a query goes over the timeout, it's stopped and a message explains why. When it would return more rows than the limit allows, you only get rows up to the limit, with the SQL editor marking its pages as limited.

## Python editor limits

In the **Python editor and history limits** card, under **Python editor sandbox**:

| Setting                     | Controls                                                                              | Range          | Default |
| --------------------------- | ------------------------------------------------------------------------------------- | -------------- | ------- |
| Execution Timeout (seconds) | The longest a single run can last                                                     | 1 to 10        | 10      |
| Memory Ceiling (MB)         | The memory a single run can use                                                       | 128 to 512     | 512     |
| Max Result Rows             | The row limit for a result table; longer tables are cut and the run's log mentions it | 1 to 1,000,000 | 100,000 |

The Python editor displays the limits in force below its editor, so people see them before running anything. A runtime environment may impose stricter limits of its own. See [Python editor](/docs/python-lab).

## How long history is kept

In the same card, under **How long history is kept**:

| Setting                      | Controls                                               | Range       | Default |
| ---------------------------- | ------------------------------------------------------ | ----------- | ------- |
| Run History Retention (days) | How many days entries stay in Run history              | 1 to 3,650  | 90      |
| Audit Trail Retention (days) | How many days events stay in the Audit trail           | 30 to 3,650 | 365     |
| Import Version Retention     | The number of snapshots kept for each imported dataset | 1 to 50     | 3       |

> [!WARNING]
> Lowering a retention value permanently deletes older entries at the next clean-up. Saving a shorter value asks you to confirm with **Shorten**. Export any records you need for an audit before you do this.

## Choosing values

A few sensible starting points:

- For most boards, the 30-second statement timeout is enough. Analysts running heavy SQL may need longer.
- If you turn the row limit on, its starting value of 50,000 rows keeps the browser responsive.
- **Standard (5 min)** freshness works for most boards. Save **Always fresh** for data that changes minute by minute, since it runs every query every time.
- Set the Audit trail retention to whatever your security or compliance policy demands.

```cards
[Security and access](/docs/settings-security): Two-step sign-in, invite domains, passwords and sessions.
[SQL editor](/docs/sql-lab): How limits show up for people using the SQL editor.
```
