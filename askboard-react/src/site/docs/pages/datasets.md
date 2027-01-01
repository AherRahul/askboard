---
title: 'Create a dataset'
navTitle: 'Create a dataset'
description: 'Save a table or a query as a dataset, the single shared version of your data that every chart, board, alert and Ask AI answer is built on.'
group: 'Query and model'
order: 4
updated: '2026-12-26'
---

A dataset gives a name to a table or a query, so you define it one time and reuse it everywhere. Charts, boards, alerts and Ask AI all work from datasets, which means the whole team is looking at one agreed version of the data.

## What a dataset is

The usual path: connect a database, look around in the SQL editor or the Python editor, then save the part you need as a dataset. Each chart sits on one dataset, never more. Datasets come in two kinds:

| Kind                | What it is                                                                                                                |
| ------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| Physical (table)    | An existing table or view from a connection, taken unchanged. Think orders or customers.                                  |
| Virtual (SQL query) | Whatever a query returns, with its joins, filters or totals already worked out, for example revenue per month and region. |

## Ways to create one

| Starting point | Pick it when                                                          | Kind                       |
| -------------- | --------------------------------------------------------------------- | -------------------------- |
| A table        | Each row of the table is already one of the things you plan to chart. | Physical                   |
| A SQL query    | You already have the SQL and would rather paste it in directly.       | Virtual                    |
| SQL editor     | You've been trying queries and want to save the one that worked.      | Virtual                    |
| Python editor  | pandas produces the numbers, for reshaping, statistics or a model.    | A stored result of the run |

> [!TIP]
> No two datasets in a workspace can share a name. Name each one for what a single row holds, for example Orders or Monthly revenue by region, so it's obvious what a chart is counting.

## From a table

```steps
## Open the dialog
Go to **Datasets** and select **Create Dataset**. The **New dataset** dialog walks you through **Source**, **Query mode** and **Name**.

## Source: pick a table
Select the **Connection**, and Askboard fills in its usual **Schema**. Keep **Table** selected and choose one from the list; typing in **Find a table…** shortens the list. Uploaded files appear as a table named after their connection. Select **Next**.

## Pick a query mode
Select **Direct query** or **Import query** (both are explained further down), then **Next**. Your workspace's default mode is already selected.

## Name and create
**Name** is filled in with the table's name, which you can edit, and you can write a **Description (optional)**. Select **Create dataset** to finish and land on the new dataset's page.
```

## From a SQL query

At the **Source** step, switch from **Table** to **SQL query**, write your query in the **SQL** box, and continue the same way. Askboard validates the query when you select **Next**, and the dataset takes its columns from whatever the query returns.

> [!NOTE]
> Unsure whether the query is correct? Test it in the SQL editor before anything else. Saving from the SQL editor, described next, stores the exact query you ran.

## From the SQL editor

Most datasets start here: you explore, refine the query until it's right, and save it.

```steps
## Get the query right
Keep editing and running it until the result is the data you'd like to chart.

## Open the Dataset dialog
Select **Dataset** in the toolbar over the editor. Type a name in **Dataset Name**, then fill in **Description and context**.

## Pick a mode and save
Choose **Direct Query** or **Import Query**, then **Save**. Askboard follows up with **Create Chart**, which takes you into the chart editor on your new dataset.
```

The [SQL editor](/docs/sql-lab) guide covers the rest of this dialog, import options included.

## From the Python editor

```steps
## Produce a table from your script
In the Python editor, pass the DataFrame to lab.output("name", df), then run the script.

## Save it as a dataset
Select **Dataset**, look over the shape and column list it shows, type a **Dataset Name** and a description, then select **Save Dataset**.
```

What gets saved is the output of that one run. Askboard never re-runs the script on its own. To get new numbers, run the script and save again, or set up an [automation](/docs/workflows) that runs Python on a schedule. More on this in the [Python editor](/docs/python-lab) guide.

## Live or imported

| Query mode   | How it works                                                                                                                                                                                                          |
| ------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Direct query | Each chart queries the database at the moment it runs, so the data is never stale. To stop a busy board from firing one query over and over, results may be cached for a time that the dataset's data freshness sets. |
| Import query | Askboard saves a snapshot in Parquet files, and charts query that with DuckDB. Charts are quick and your database does no work. The snapshot updates on a schedule, or any time you refresh it by hand.               |

Import suits sources that are slow or expensive to query, a warehouse that charges for each query for example. Direct suits data that must be current to the minute. A dataset can move from one mode to the other at any time from its **Source** tab.

### Import settings

| Setting          | What it does                                                                                                                                                                                               |
| ---------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Refresh          | **Manual**, **Hourly**, **Daily** and **Weekly** are the choices.                                                                                                                                          |
| Incremental key  | Optional. Pick a column whose values only ever increase, like updated_at or an id. When it's set, each refresh fetches just the rows that came after the last snapshot rather than the whole source again. |
| Partition column | Optional. Usually a date column. The saved snapshot is split into one folder per value of it (one per day for a date).                                                                                     |

In the SQL editor save dialog these appear as **Full Refresh**, which replaces all the data, and **Semi Refresh**, which uses the incremental key to bring in rows that are new or changed. Semi Refresh can also replace rows that match on the **Unique key columns**. When an import fails, charts go on reading the most recent snapshot that succeeded.

## The Datasets page

At the top are four counts: **Total datasets**, **Physical tables**, **Virtual views** and **Imported**. Click any of them to filter the list. A dataset's card shows its connection, **Source**, **Mode** and **Rows** (Live when it's a direct query), plus the number of charts on it and either its freshness or the time of its last import.

| Control                | What it does                                                                                                                                  |
| ---------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| Filters                | A search box plus **All**, **Physical**, **Virtual** or **Imported**.                                                                         |
| Sort                   | Last modified, recently created, name, or most used.                                                                                          |
| Grid view or List view | Switch between cards and a denser table.                                                                                                      |
| Open SQL editor        | Takes you to the SQL editor. **Open Python editor** is in the menu next to it.                                                                |
| On each dataset        | The name opens the dataset's page. Actions: **Create chart from dataset**, **Refresh import** (for imported datasets) and **Delete dataset**. |

> [!WARNING]
> If charts are built on a dataset, deleting it deletes them too and pulls them off their boards. A dataset that an automation or an access rule still relies on can't be deleted at all. Before deleting, open the dataset and look at **Used by** (explained in [Used by](/docs/dataset-editor#used-by)).

## Then chart it

From the dataset, select **Create chart from dataset**. Or, straight after saving from the SQL editor or the Python editor, select **Create Chart**. If many people will use the dataset, add metrics and column descriptions to it first, as described in [Metrics, columns and settings](/docs/dataset-editor).

```cards
[Metrics, columns and settings](/docs/dataset-editor): Write shared calculations and document each column.
[Build a chart](/docs/charts): Turn your new dataset into a chart.
```
