---
title: 'Analyze data with the Python editor'
navTitle: 'Python editor'
description: "When SQL alone can't answer a question, run Python beside your data in a sandbox where pandas and the common analysis libraries are already installed."
group: 'Query and model'
order: 2
updated: '2026-12-26'
---

The Python editor runs your code right beside your data. Its sandbox comes with pandas and the common analysis libraries preinstalled. Use it for work that SQL handles badly: reshaping, statistics, forecasts and models.

## The screen

On the left you'll find the data you've staged, in the middle your script, and below the script its output.

| Area                 | What's there                                                                                                                                      |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| DataFrames & Sources | Left-hand panel. It holds the form for adding a SQL DataFrame and lists the DataFrames you've staged.                                             |
| The toolbar          | **Save**, **Dataset**, **Scripts**, the tabs for your scripts, **Format** and **Export**.                                                         |
| The editor           | Where you write. It has line numbers, Python colouring and suggestions, and it flags problems while you type (errors in red, warnings in orange). |
| Under the editor     | **Run Script**, plus the run limits in force for this workspace.                                                                                  |
| Results              | **Results** and **Execution log**, both for the latest run.                                                                                       |

## Stage data as DataFrames

Scripts work on data you've staged beforehand. Staging runs a SQL query and loads what it returns as a pandas DataFrame.

```steps
## Pick the connection
In **DataFrames & Sources**, find **Start with a SQL query** (it becomes **Add a SQL DataFrame** after the first one) and set a **Database** and a **Schema**.

## Name it and add SQL
Enter a **Variable name**, orders for example. In **SQL query**, write a query that returns just the rows you want. To check them before going further, use **Preview SQL results**.

## Stage the DataFrame
Select **Stage DataFrame**. It now appears in **Staged DataFrames** along with its connection, and every run can use it. Buttons next to it let you re-run its query to look at the rows, change its query or name, or take it off the list.
```

Your script can reach a staged DataFrame two ways: by its own name, or through the tables dictionary.

```python
orders.tail(3)           # the variable name you chose
tables["orders"].dtypes  # the same DataFrame, looked up in tables
```

Variable names can't be Python keywords or built-in names. They also can't clash with the names the sandbox reserves: lab, tables, pd and np.

> [!TIP]
> Do as much filtering and aggregating in SQL as you can. The Python editor takes at most the first 10,000 rows from each staged query. Keeping staged data down to the rows and columns you really need makes runs quicker and keeps them from running out of memory.

## Write and run a script

Type your Python into the editor, then select **Run Script** or press Ctrl+Enter. Printed output and errors show up in **Execution log**. If a run drags on, **Stop** ends it.

```python
import pandas as pd

df = tables["orders"]
df["month"] = pd.to_datetime(df["order_date"]).dt.to_period("M").astype(str)

monthly = (
    df.pivot_table(index="month", columns="region", values="revenue", aggfunc="sum")
      .fillna(0)
      .reset_index()
)

print(f"{df['region'].nunique()} regions over {len(monthly)} months")
lab.output("Monthly revenue by region", monthly)
```

| Control     | What it does                                                                                |
| ----------- | ------------------------------------------------------------------------------------------- |
| Format      | Cleans up the layout of the script using Black. The shortcut is Shift+Alt+F.                |
| Export      | Saves the script to your computer as a .py file.                                            |
| Script tabs | Keep several scripts open together. **+** adds a tab, and double-clicking a tab renames it. |

## Show results with lab.output

Calling lab.output(name, value) places a result, labelled with that name, on the **Results** tab. How it appears depends on what value you give it:

| You pass                                                       | You get                                                                  |
| -------------------------------------------------------------- | ------------------------------------------------------------------------ |
| A pandas or Polars DataFrame (or a Series)                     | A searchable table that you can copy, export to CSV or save as a dataset |
| A Matplotlib figure or a seaborn plot                          | A picture, as a PNG                                                      |
| A Plotly figure                                                | A chart you can interact with                                            |
| Text                                                           | Plain text                                                               |
| Anything else that fits in JSON (lists, dictionaries, numbers) | JSON                                                                     |

A script that never calls lab.output but ends with a DataFrame named df still gets a result: Askboard shows that df for you. If one run produces several results, switch between them with the picker above the result. Inside a table, clicking a cell copies its value; the copy button copies the full table, and the download button saves it as a CSV file.

## Save and reopen scripts

Select **Save**, fill in a **Script Name** and, if you like, a **Description**, then select **Save Script**. Each further save of the same script adds a new version and keeps all the older ones. **Scripts** brings up **Saved Python Scripts**, where you can search, open a script, or go back to one of its earlier versions.

## Save a result as a dataset

Turning a table result into a dataset lets you chart the numbers Python produced, add them to boards and ask questions about them.

```steps
## Run it first
Check that the **Results** tab holds the table you're after.

## Open the Dataset dialog
**Save Dataset** shows the shape of the result (for example 5 rows and 4 columns) and lists its columns. Type a **Dataset Name**, and in **Description and context** explain what the numbers mean.

## Save the dataset
A Python result is always kept as a **Snapshot of this run** (DuckDB and Parquet). Charts read it fast, and Python never has to run again for them. Select **Save Dataset**.
```

Datasets can only be made from table results.

> [!WARNING]
> What's stored is the output of that single run, and Askboard never re-runs the script by itself. For fresh numbers, run the script once more and save what it returns. To refresh a Python result on a schedule, build an automation with a **Python Script** step (see [Automations](/docs/workflows)).

## Packages

Scripts run on Python 3.12 with a fixed package set. It includes pandas, Polars, NumPy, SciPy, statsmodels, scikit-learn, PyArrow, Matplotlib, seaborn and Plotly.

If your role is allowed to manage them, create runtime environments through **Manage environments** in the **Environment** menu below the editor. Each environment has its own Python version, its own packages chosen from the allowed set, and its own CPU, memory and time limits. One of them is the default. With more than one environment in the workspace, the same menu picks which one a script runs in. A run is held to whichever limit is lower, the environment's or the workspace's.

## Sandbox limits

Each run is sealed off. Scripts have no network access, can't launch other programs, and can see only the data you staged. The Python editor lists your workspace's limits beneath the editor. With default settings, a run stops after 10 s, gets 512 MB of memory and accepts up to 20,000 bytes of code, and up to 5 runs can go at once.

Admins set the time and memory limits, plus the largest number of rows a result table may hold, in **Settings** > **Governance & guardrails** under **Python editor and history limits**. [Governance and guardrails](/docs/settings-guardrails) has the details.

## When row or column rules cover you

Queries from the Python editor go straight to the connections. So if an access rule applies to you on a connection, Askboard won't let you stage SQL from it. Use the datasets, charts and boards on top of it instead, since they apply the rules. A role that genuinely needs raw access can be granted **Bypass Row & Column Security for Raw Access**.

```cards
[Create a dataset](/docs/datasets): Compare every way of making one.
[Schedule Python](/docs/workflows): Let an automation run your Python step for you.
```
