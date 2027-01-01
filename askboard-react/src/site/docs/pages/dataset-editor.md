---
title: 'Edit a dataset: metrics, columns and settings'
navTitle: 'Metrics, columns and settings'
description: 'Write shared calculations a single time, document each column, set row limits and freshness, and check what relies on a dataset before you edit it.'
group: 'Query and model'
order: 5
updated: '2026-12-26'
---

The dataset page turns raw data into something the team can rely on. Here you write each calculation a single time, explain the columns, set limits, and see everything that relies on the dataset.

## Open a dataset

Go to the **Datasets** page and click the name of a dataset. It opens on the **Source** tab. Next to it are **Columns**, **Metrics**, **Preview**, **Settings** and **Used by**.

Across the top you'll see the name and connection, then the place the data comes from (schema and table, Virtual view (SQL), or the Python editor). After that comes the mode, **Direct query** or **Import query**, and a state badge: **Synced**, **Importing**, **Import failed**, **Schema changed** or **No connection**. Use **Create chart** to build a chart from this dataset, or the bin button to delete the dataset.

> [!NOTE]
> You need the Manage datasets permission to make changes. If you don't have it, the page tells you it is read-only and you can only look.

## How changes are saved

Edits to columns and metrics save on their own shortly after you stop typing, with Saving... followed by Saved. Edits on the **Source** and **Settings** tabs are held in an **Unsaved changes** bar along the bottom: use **Save changes** to keep them or **Discard** to throw them away. Leaving the page with edits still held brings up a prompt first.

When an edit would break something that depends on the dataset, Askboard holds the save and shows you the damage first. The dialog lists every affected chart, board, calculated column and access rule. Choose **Save anyway** to go through with it.

## Source

| Card                 | What it holds                                                                                                                                                                                                                                                                                                          |
| -------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Query mode           | **Direct query** sends a query to the database each time a chart runs, and can cache results if you want. **Import query** keeps a Parquet snapshot, and charts read it through DuckDB. See [Live or imported](/docs/datasets#live-or-imported).                                                                       |
| Import settings      | Imports only: **Refresh**, the run time (plus the **Day** for weekly runs), **Incremental key**, **Partition column** and, once there's an incremental key, **Unique key columns**. **Refresh now** starts an import immediately. The card also shows when the last import ran, its row count and the snapshot's size. |
| SQL query            | Datasets built from a query: the query, which you can edit here, plus **Open in SQL editor** and **Copy query**.                                                                                                                                                                                                       |
| Table                | Datasets built from a table: the **Schema** and **Table**, and the SQL used to read them, which **Copy query** puts on your clipboard.                                                                                                                                                                                 |
| Python editor result | Datasets saved from the Python editor: a snapshot of that one run. To update it, run the script in the Python editor again and save.                                                                                                                                                                                   |

If columns change in the source, the **Source** tab reports how many appeared and how many went away. **Sync columns** brings the dataset back in line.

## Columns

Every column should have a display name and a note on what it contains. These notes appear when someone hovers over the column in the chart editor. Ask AI and connected AI clients also read them to pick the correct column, which keeps a word like revenue meaning one thing across the team.

| Item                 | What it is                                                                                                                                        |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| Column documentation | A count of the columns that have a description. Ask AI has to guess about the rest, so try to cover every one.                                    |
| Display name         | A friendly label used in place of the raw name, for example order_date shown as Order date.                                                       |
| Description          | Grain, units and anything open to two readings. For example: quantity times unit price minus discount, in US dollars, without tax or shipping.    |
| Protected by 1 rule  | An access rule applies to this column.                                                                                                            |
| Undocumented only    | Narrows the list to columns that have no description yet.                                                                                         |
| Sync from source     | Reloads the columns once the table or query has changed. If the reload would break something, you see what first, and **Sync anyway** carries on. |

> [!NOTE]
> A table's columns only need describing one time, in the [Data glossary](/docs/data-context). Every dataset on that table benefits.

### Calculated columns

A calculated column derives its value from other columns in the same dataset. It's defined in one place and every chart on the dataset can use it. Select **New calculated column**, fill in a **Name** and a **Formula**, and then select **Add column**. Column names go in square brackets, the way Power BI writes them, and **Insert a column** types one in for you.

| Formula                               | What you get                        |
| ------------------------------------- | ----------------------------------- |
| [net_amount] - [cost]                 | The difference, row by row          |
| DIVIDE([profit], [revenue])           | The ratio, empty where revenue is 0 |
| IF([quantity] > 10, 'Bulk', 'Single') | A label for each row                |
| UPPER([region])                       | The region in capitals              |

Available pieces: + - * / and brackets; comparisons; AND, OR and NOT; IF, DIVIDE, COALESCE, ROUND, ABS, UPPER, LOWER and CASE WHEN; plus any function your own database provides. Sums and averages don't go here; make them metrics. Each calculated column carries a **Calculated** badge, and its card lets you edit or delete it.

## Metrics

Metrics are for numbers that must be worked out one agreed way. Write gross margin as a metric and every chart on the dataset that uses it shows the same figure. Ask AI uses metrics as well.

```steps
## Add a metric
Select **Add metric**. Askboard immediately adds and saves a metric named new_metric with the formula COUNT(*), which counts rows. The cursor waits in its key so you can rename it.

## Fill it in
Enter a **Key**, a **Label** and a **Formula**. The table below explains each one.

## Use it
Edits save while you type, and the bin button removes a metric once you confirm. The chart editor lists metrics alongside the dataset's columns with an **FX** mark, and you can use them as they are.
```

| Field   | What to type                                                                                  | Example                               |
| ------- | --------------------------------------------------------------------------------------------- | ------------------------------------- |
| Key     | An identifier made of lowercase letters, digits and underscores. It must begin with a letter. | gross_margin                          |
| Label   | What people read in the chart editor.                                                         | Gross margin                          |
| Formula | An aggregating calculation, in Power BI style.                                                | DIVIDE(SUM([profit]), SUM([revenue])) |

Inside a formula you can use SUM, AVG (or AVERAGE), MIN, MAX, COUNT, COUNT(*), COUNTROWS() and DISTINCTCOUNT([column]). The operators and functions allowed in calculated columns work here too, and so does plain SQL such as SUM(sales). Queries and window functions (OVER) aren't allowed, and Askboard rejects a formula that doesn't aggregate anything.

| Formula                                           | What it gives       |
| ------------------------------------------------- | ------------------- |
| DISTINCTCOUNT([order_id])                         | Orders              |
| DIVIDE(SUM([revenue]), DISTINCTCOUNT([order_id])) | Average order value |
| SUM(IF([returned], 1, 0))                         | Returned lines      |

> [!TIP]
> Prefer DIVIDE(a, b) to a / b. If b is 0, for example in a month with no sales, the result is left empty and nothing fails. Use DIVIDE(a, b, 0) to show 0 there instead.

## Preview

This tab shows the top rows of the dataset, filtered to what you may see. Any row and column rules that apply to you are in force, and the tab tells you so. Choose **First 10 rows**, **First 50 rows** or **First 100 rows**, capped at the dataset's preview row limit. **Run again** fetches fresh rows rather than a recent cached answer. It's a quick way to confirm that a SQL-based dataset returns the rows you intended.

## Settings

### Profile and ownership

| Setting           | What it's for                                                                                                                     |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Description       | A sentence or two on the purpose of the dataset.                                                                                  |
| Business owner    | The person to contact with questions.                                                                                             |
| Documentation URL | Where your team's own write-up lives, if there is one.                                                                            |
| Tags              | Keywords that make it easier to find.                                                                                             |
| Certification     | **Draft**, **Certified**, **Experimental** or **Deprecated**. Mark trusted datasets Certified, and mark ones to avoid Deprecated. |

### Limits and freshness

| Setting                 | What it does                                                                                                                                                                                                                                                                              |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Preview row limit       | The number of rows a preview can show. Defaults to 100.                                                                                                                                                                                                                                   |
| Chart row limit         | The largest number of rows any chart built on this dataset may read. Defaults to 10,000.                                                                                                                                                                                                  |
| Query timeout (seconds) | Queries that run past this are cancelled. Defaults to 120, and can't exceed the workspace's own query time limit.                                                                                                                                                                         |
| Data freshness          | How long a chart may keep using its last answer before querying the database again. The choices are **Real-time** (up to 1 minute), **Standard (5 minutes)**, **Hourly**, **Daily** and **Always fresh**; Inherit takes the workspace default. A chart's own setting beats the dataset's. |

Imported datasets have no freshness setting. Their charts read the most recent import, so how fresh they are depends on the import's refresh schedule.

> [!WARNING]
> **Always fresh** means each board view may send its queries to your database. Keep it for data that changes minute to minute.

### Filter autocomplete

With **Offer matching values in filters as people type** on, board filters built on this dataset offer matching values while people are typing. **Only suggest values where** accepts a condition, for example is_active = true AND status = 'COMPLETE', and suggestions then come only from rows that meet it.

## Used by

This tab lists everything that depends on the dataset: charts, the boards that display those charts or filter on the dataset, alerts and digests, automations, and access rules. Look here before you change the source or remove the dataset.

> [!WARNING]
> A column that is renamed, removed, or dropped by an edit to the SQL query can break charts that rely on it. Before saving a change like that, the page shows you which charts are affected.

### Delete a dataset

Use the bin button in the header, or **Delete dataset** on the **Datasets** page.

| What uses it                                             | What happens                                                                                                                                                                           |
| -------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Nothing                                                  | Confirm and it's gone. There is no undo.                                                                                                                                               |
| Charts, and the boards, alerts and digests built on them | Those charts are deleted along with the dataset and disappear from their boards. Tick the box to agree to deleting the charts, type the dataset's name, and select **Delete dataset**. |
| An automation or an access rule                          | Deleting is blocked for now. First remove them, or point them at a different dataset.                                                                                                  |

```cards
[Build a chart](/docs/charts): Put your new metrics and documented columns to work.
[Teach Ask AI your data](/docs/data-context): Document a table once and every dataset and AI answer benefits.
```
