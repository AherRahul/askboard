---
title: 'Explore data with the SQL editor'
navTitle: 'SQL editor'
description: "Look through a connection's tables, write SQL to answer a question, and save the finished query for later or as a dataset for charts and boards."
group: 'Query and model'
order: 1
updated: '2026-12-26'
---

Use the SQL editor to learn what a connection holds. You can browse the tables, write SQL to answer a question, and once a query does what you want, save it as a dataset that charts and boards build on.

## Run a query

````steps
## Pick a connection
In the **SQL editor**, choose the connection from **Source**. If it has several schemas, also choose a **Schema**. Its tables then show up in the **Schema browser**.

## Write SQL
Start typing in the editor, and the SQL editor offers matching table, column and function names as you go.

```sql
SELECT DATE_TRUNC('month', order_date) AS month,
       COUNT(*) AS orders,
       SUM(revenue) AS total_revenue
FROM Orders
WHERE order_date >= DATE '2025-01-01'
GROUP BY 1
ORDER BY 1
```

## Execute it
Select **Run Query**, or use the shortcut Ctrl+Enter (⌘+Enter on a Mac). With part of the query highlighted, just that part runs. The page stays responsive during long queries because they run in the background, and **Stop** cancels one.
````

## The schema browser

On the left, a panel lists the tables of the connection you picked. An eye icon marks the views.

| Control                  | What it does                                                                                                                       |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------- |
| Search tables...         | Narrows the list to matching names.                                                                                                |
| The arrow beside a table | Expands the table to show each column and its type. Columns are fetched when you first expand a table.                             |
| Clicking a table         | Inserts the table name at the cursor in the editor. Clicking a column inserts that column's name.                                  |
| Query, or a double-click | Fills the editor with a SELECT * query on the table and runs it, except on connections where **No automatic data previews** is on. |
| Refresh                  | Loads the schemas and tables again after something in the database has changed.                                                    |

When the panel shows **No sources yet**, you need a connection before anything else. [Connect a database](/docs/connect-a-database) and [Upload a file](/docs/upload-a-file) explain how. A connection is listed here only if **Available in the SQL editor** is switched on in its options.

## The toolbar

| Button     | What it does                                                                                                                                                                                                                          |
| ---------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Save       | Stores the query as a saved query (more on this below). If the tab came from a saved query, it updates that one rather than making a new one. Ctrl+S works too.                                                                       |
| Dataset    | Turns the query into a dataset (more on this below).                                                                                                                                                                                  |
| Query tabs | Keep several queries open side by side. **+** adds a tab, and double-clicking a tab lets you rename it. This browser remembers your open tabs, so you'll find them again tomorrow. Hovering over a tab shows when its query last ran. |
| Share      | Copies a link to this query and connection in the SQL editor. The person who opens it must be allowed to use that connection in the SQL editor.                                                                                       |
| Export     | Saves the query to your computer as a .sql file.                                                                                                                                                                                      |

## Format and explain

These sit beside **Run Query**, below the editor:

- **Format** spreads the statement over several lines and indents it evenly, which makes it easier to read. The shortcut is Shift+Alt+F.
- **Explain** asks the database for the plan it would use, and doesn't run the query. That plan tells you why a query is slow. Highlight part of the query to get the plan for that part only. You'll find the plan on the **Plan** tab of the results.

Any warning from the database or from Askboard about the query you ran appears at the far right of the same row.

## Results, logs and history

The results area below the editor shows 500 rows per page, and **Previous** and **Next** page through them. Drag the divider above the results to make the area taller or shorter. It has these tabs:

| Tab           | What it shows                                                                                                                                  |
| ------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| Results       | The returned rows. **Search rows...** filters the rows on the current page. A note appears if your workspace caps the rows a query can return. |
| Execution log | A record of the run: status, connection, schema, row count, and any message the database sent back.                                            |
| Query stats   | **Duration**, **Rows** and **Columns**.                                                                                                        |
| Plan          | The output of **Explain**, after you've requested it.                                                                                          |
| History       | Queries you ran recently. Pick one to load it into the editor again.                                                                           |

### Download results

On the right-hand side of the tabs:

- **Download** gives you the current page of rows as a CSV file.
- **Download all** gives you every row as CSV. Askboard re-runs the query one page at a time. Very large results are cut off at a ceiling, 100,000 rows unless your administrator set a different one, and you're told when that happens.
- **Expand** lets the results fill the screen, and **Restore** puts the editor back.

## Save a query

Select **Save**, enter a **Name** (for example, Monthly revenue by region) and select **Save** once more. Everyone with permission to read it then finds it under **Query library** in the sidebar. [Query library and Run history](/docs/saved-queries-and-history) has more on them.

## Save a query as a dataset

When you plan to chart a query, set an alert on it or put questions about it to Ask AI, make it a dataset. Doing this from the SQL editor stores the very SQL you just tested.

```steps
## Open the Dataset dialog
Keep the query in the editor and select **Dataset**. A query you've already run has known columns. For one you haven't run, Askboard validates the SQL as the dialog opens.

## Name it and add context
Type a **Dataset Name**. In **Description and context**, say what a single row represents and anything else people ought to know, for example: one row per calendar month, from January 2025 onwards.

## Pick a query mode
With **Direct Query**, charts query the database each time they load. With **Import Query**, charts read a stored snapshot that refreshes on a schedule. The difference is explained in [Live or imported](/docs/datasets#live-or-imported).

## Save and start a chart
Select **Save**. A message then appears with **Create Chart**. It takes you to the chart editor, where the new dataset is already picked. Until you click it, you stay in the SQL editor.
```

### Import options

Choosing **Import Query** brings up a few more choices about refreshing the snapshot:

| Option       | What it does                                                                                                                                                                                                                                                                                                  |
| ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Full Refresh | Swaps out all the data every time it refreshes.                                                                                                                                                                                                                                                               |
| Semi Refresh | Brings in just the rows that are new or have changed, using an **Incremental key**, which is a column that only ever increases (updated_at or an id, for example). You can also set **Unique key columns** so that a row with a matching key overwrites the earlier one rather than being added alongside it. |
| Refresh      | **Manual**, **Hourly**, **Daily** and **Weekly** are the choices.                                                                                                                                                                                                                                             |

Two things are set later, on the dataset's **Source** tab: a partition column, and the time of day a daily or weekly refresh runs. See [Metrics, columns and settings](/docs/dataset-editor).

## Limits and safety

### Read-only by default

Out of the box, the SQL editor only runs statements that read data, and runs them one at a time. A statement that modifies data or tables is rejected, unless the connection permits it through **Allow DDL and DML** (or, for those two statements, **Allow CREATE TABLE AS** and **Allow CREATE VIEW AS**). On an uploaded file you can query only that connection's own tables, and any function that would read some other file is rejected.

### Time and row limits

Queries have a time limit of 30 seconds unless your admins picked another value. A workspace may also cap the number of rows a query brings back. Admins set both in **Settings** > **Governance & guardrails** (see [Governance and guardrails](/docs/settings-guardrails)). If a query goes over the time limit, the SQL editor stops it and tells you why.

Each person can run 3 queries at the same time, and the whole workspace 10. To start another, let one finish or stop it.

### When row or column rules cover you

Queries in the SQL editor go straight to the tables. So when an access rule applies to you on a connection, the SQL editor refuses to query that connection and explains why. Use the datasets, charts and boards that sit on top of it, since they apply the rules. A role that genuinely needs raw access can be granted **Bypass Row & Column Security for Raw Access**.

```cards
[Create a dataset](/docs/datasets): All the ways to create one, and the difference between live and imported.
[Go further in Python](/docs/python-lab): Pull query results into pandas and keep working in Python.
```
