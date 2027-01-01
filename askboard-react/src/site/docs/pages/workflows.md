---
title: 'Move and shape data with automations'
navTitle: 'Automations'
description: 'Lay out a repeatable data job on a canvas: pull rows from a source, tidy and reshape them, then save or deliver the output, on demand or on a timetable.'
group: 'Alerts and automation'
order: 2
updated: '2026-12-26'
---

An automation is a chain of linked steps laid out on a canvas. You put it together once in the builder, try it with a dry run, and after that start it yourself whenever you want or hand it to a schedule.

## What automations do

A few examples of what people build:

- Each night, combine orders with sales targets, total them per region, and save the output as a table that boards read from.
- Every morning, load an uploaded file, strip out duplicate rows and missing values, and email the team a summary.
- Score customers in a Python step and post the scores in a Slack channel.

On the **Automations** page you'll see each automation listed with its state, its sources and destinations, its schedule and its most recent run. Opening one takes you to the builder. The step list is on the left, the canvas fills the middle, and **Properties** on the right holds the settings of whichever step is selected.

## Create an automation

```steps
## Begin
Go to **Automations** and select **Create automation**. Type a name, plus a description if you want one. For **Execution Trigger**, pick **Manual Trigger** if you'll start it yourself, or **Automated Schedule** to set its timing right now. Either can be changed afterwards.

## Add steps
Click a step in the palette or drag it onto the canvas, and use **Search components...** to look one up by name. Steps belong to three layers: **INPUT**, **PROCESSING** and **OUTPUT**. If the canvas is empty, **Start from a template** drops in a starter outline you can adapt.

## Link the steps
To join two steps, drag from the handle of one to the next. The **More** menu has two shortcuts: **Connect in order** wires each input through the processing steps to each output, and **Arrange by stage** lays the canvas out neatly.

## Set up each step
Click a step and fill in its **Properties**, for example the database and table it reads, the type of join and its keys, or the columns to total. Select **Save** to store the automation. **Unsaved changes** stays in the header until you do.
```

> [!TIP]
> The builder remembers your last 50 changes, so **Ctrl+Z** takes a mistake back. **Ctrl+S** saves, **Delete** removes the selected step or link, and **Esc** clears the selection.

You'll also find **Export as JSON**, **Import from JSON** and **Duplicate automation** in the **More** menu, which let you copy an automation or keep a backup.

## Available steps

The palette lists 17 steps, in this order.

| Layer      | Step              | What it does                                                                                                         |
| ---------- | ----------------- | -------------------------------------------------------------------------------------------------------------------- |
| Input      | API               | Call a REST, webhook or GraphQL endpoint. It can send a bearer token, an API key header or a user name and password. |
| Input      | Upload            | Load a file of up to 100 MB in CSV, Excel, Parquet or JSON format.                                                   |
| Input      | Database          | Query a connected database: a whole table, or one SELECT you write.                                                  |
| Input      | Dataset           | Pull rows from a dataset that already exists, with its row and column rules applied.                                 |
| Processing | Visual Transform  | Filter, select columns, group, add up, sort or limit rows without code.                                              |
| Processing | Python Script     | Change the data with your own pandas function.                                                                       |
| Processing | Filter            | Keep only the rows that pass conditions, date windows or empty-value rules.                                          |
| Processing | Join              | Join two inputs (inner, left, right or full), stack them with a union, or look up values.                            |
| Processing | Aggregate         | Group by columns and work out sum, avg, min, max, count or count distinct.                                           |
| Processing | Deduplicate       | Drop repeated rows based on key columns, keeping either the first or the last.                                       |
| Processing | Field Mapper      | Keep, reorder or rename columns.                                                                                     |
| Processing | Clean NA          | Drop rows with missing values, or fill them.                                                                         |
| Processing | Sort Rows         | Put rows in ascending or descending order.                                                                           |
| Output     | Email             | Send a message to up to 50 addresses, with a CSV or Excel file of the result if you like.                            |
| Output     | Slack             | Post to a channel, with a link to the run.                                                                           |
| Output     | WhatsApp          | Message up to 20 phone numbers from the workspace's WhatsApp Business number.                                        |
| Output     | Store to Database | Write the result to a table in a database connection, or to a workspace dataset.                                     |

### Step settings worth knowing

- **Database**: set **Read Mode** to **Incremental** and pick a **Watermark Column**, such as `updated_at`, to read only the rows that are newer than the last successful run. **Full** reads everything each time.
- **Filter** and **Join**: you set these up on their card on the canvas, not in Properties. Connect their inputs first, so the card knows the columns.
- **Python Script**: the script must define a `transform` function that takes a pandas DataFrame and returns one. It runs on Python 3.12 and stops after **Timeout (Seconds)**, 60 by default.
- **Clean NA**: choose **Drop rows with missing values**, **Fill with value**, **Fill with column mean**, **Fill with column median** or **Fill with previous value**.
- **Store to Database**: pick a **Write Mode**: **Append**, **Replace**, **Upsert** or **Create if missing**. **Upsert** needs a **Primary Key**. Writing to a database connection needs owner-level access on that connection.
- **WhatsApp**: it uses the message template set in **Settings** > **Integrations**. Without one, only people who messaged your number in the last 24 hours receive it.

Each output step has a **Trigger**: **On success**, **On failure** or **Always**. Message text can use run details such as `{{workflow_name}}`, `{{status}}`, `{{row_count}}` and `{{duration}}`.

```python
import pandas as pd

def transform(input_df: pd.DataFrame) -> pd.DataFrame:
    df = input_df.copy()
    df["margin"] = df["revenue"] - df["cost"]
    return df
```

## Test and run

These three buttons are in the builder's header.

- **Validate**: checks the automation without running it. There must be at least one input and one output, every input and step must lead to an output, nothing can link into an input or out of an output, there can be no loops, and every step's required settings must be filled in. **Validate automation** under **Run Controls** in Properties does the same.
- **Dry run**: goes through the input and processing steps and lets you see each one's output, with sample rows. Database, dataset and upload steps read at most 10,000 rows. API steps and every output step are skipped, so nothing is called, written or sent.
- **Run**: runs the automation for real, now.

While a run goes, a panel along the bottom of the canvas shows the run's number and each step's rows in and out. Only a dry run keeps sample rows to look at. **Runs** in the header opens the list of past runs, 20 runs a page, where you can stop a run that is still going.

## Schedule and publish

```steps
## Choose a schedule
In the header, select the schedule button (it reads **Manual** until a schedule exists). Turn on **Automated Schedule**, choose a frequency (anything from **Every few minutes** to **Monthly**, or **Custom (cron)** for a pattern like `0 2 * * *`), and select **Save Schedule**. Another way in is the **Schedule Preset** under **Execution Schedule** in Properties.

## Publish
Every new automation starts as a **DRAFT**, and a draft ignores its schedule. Once it's ready, select **Publish** under **Publication State** in Properties, and the state turns to **READY**. **Pause** holds scheduled runs for a while and **Resume** restarts them. **Unpublish** sends it back to draft.
```

> [!TIP]
> Saving a change to the steps or links of a published automation puts it back into **DRAFT**, and it stops running on schedule. Check the change with **Dry run** and then publish again. This keeps a half-done edit from running overnight.

## When a run fails

In Properties, the **Failures and retries** section has **Total Retries Allowed**, the number of times a failed run is attempted again (three by default, or **No retries**). **Retry Interval** sets how long to wait between tries, from 30 seconds to 1 hour.

Each processing and output step has its own **Error Handling**:

- **Fail automation**: the run stops here. This is the default.
- **Skip this step and continue**: the run carries on without this step.
- **Continue with empty output**: the next steps get no rows, with the same columns.

Open **Advanced** for more:

- **If the last run is still going**: **Skip the new run**, **Wait, then run** or **Run both at once**.
- **Stop a run after**: from 5 minutes to 6 hours. A run is stopped after 1 hour by default.
- **Retries for a failed step**: try one step again before the whole run fails.
- **Pause the automation**: **Never**, or after 3, 5 or 10 failed runs in a row.
- **When a run fails**: do nothing, notify the owner, or run one of the automation's output steps.

Every run, with the status of each step, is listed under **Runs**.

> [!NOTE]
> Each run reads data using the rights of the person it runs as. It can't get at anything that person couldn't, and access rules keep applying. Runs you start run as you. Scheduled runs run as whoever last published the automation. See [Members and roles](/docs/members-and-roles).

```cards
[Alerts & digests](/docs/alerts-and-reports): One check or one delivery? An alert is the simpler tool.
[Python editor](/docs/python-lab): Work out an automation step's Python interactively first.
```
