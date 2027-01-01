---
title: 'Teach Ask AI your data'
navTitle: 'Data glossary and verified answers'
description: 'Write descriptions of your tables and columns once, and store the SQL behind the questions your team asks most. Ask AI and connected AI clients can then answer from facts rather than guesswork.'
group: 'Ask AI'
order: 4
updated: '2026-12-26'
---

Left to itself, an assistant sees nothing but table names, column names and data types. Add a few sentences on what the data means and a handful of verified answers, and its guesses become answers your team can trust.

## Why it matters

With no context, the assistant fills the gaps by guessing. Does revenue include discounts or not? Is each row a whole order, or a single line from one? When someone says "last month", is that the calendar month or the most recent month that has data? Each description you add takes one of those guesses away, both for Ask AI and for any AI client connected over MCP.

Context can go in three places:

- **Data glossary**: descriptions for the tables and columns of your databases. Any dataset built on a described table gains from them.
- **Verified answers**: a question together with SQL known to answer it correctly. Rather than writing a query of its own, the assistant runs this SQL.
- **Dataset metrics and columns**: calculations and descriptions stored with the dataset itself; [Metrics, columns and settings](/docs/dataset-editor) covers them.

## Describe tables in the Data glossary

Opening the Data glossary requires **Read Sources**. Reading columns and saving descriptions also require **Manage Sources**.

```steps
## Pick a table
Choose **Data glossary** in the sidebar. Select a source from the **Source:** list, then a table from the list on the left. Filter that list with **All**, **Done** and **Todo**; **Todo** narrows it to tables that have no description yet.

## Load the columns
Choose **Fetch columns and sample values**, or **Read Columns** at the top of the table. Askboard fetches each column's type, and whether it allows empty values, directly from the database, and takes a sample of its values: as many as 20 distinct values per column, the most common first, or simply a count if there are more than that. With those values, the assistant filters on data that actually exists, so a filter for "Europe" uses Europe rather than EU. If the table changes later, choose **Re-sync Columns**. New columns appear, deleted ones disappear, and whatever you wrote for the remaining columns stays.

## Write the table description
In **Table business purpose & granularity**, explain what the table contains and what a single row stands for. Three quick templates each add a line for you to complete: **+ Granularity**, **+ Primary Key** and **+ Business Rules**.

## Save your work
Press Ctrl+S (Cmd+S on a Mac) or choose **Save Changes**, and the button changes to **Saved**. If you switch to another table with edits still unsaved, the Data glossary asks you before discarding them.
```

Here is what a table description might look like:

```text
Juniper Market orders since January 2025, one row for each item in an order.
All money columns (revenue, cost, profit) are US dollars, before tax and delivery.
order_line_id is unique. A returned item keeps its row, with returned set to true.
```

## Describe each column

After the columns have been read, they appear under **Column descriptions**, below the table description. Each entry has:

- **Column name & type**: how the database itself defines the column, tagged "nullable" if it can be empty.
- **Display label**: a friendly name, for example "Order date" in place of order_date.
- **What it means**: a plain-words explanation of the column, including its unit, such as "Profit per line in US dollars: revenue minus cost." A column is only counted as documented once it has a business meaning; giving it a label isn't enough.
- **Sample values**: actual values taken from the database. Askboard never samples a column that looks like personal data, whether because of its name, because a dataset on the same table marks it as personal, or because every value in it is an email address. Values from such columns never reach the AI.

A progress line above the list, for example "8 of 12 columns documented", shows how far you've got. Until every column is documented, a reminder also stays there, warning that undocumented columns leave the AI guessing.

> [!TIP]
> Begin with the columns people actually ask about: amounts, dates, statuses and anything holding a code. Self-explanatory columns such as country can come later.

## AI readiness

Cards along the top of the Data glossary show how thoroughly the selected source is described:

- **Active source**: the source on screen, and the number of sources connected.
- **Total tables**: the tables it contains, with their schemas.
- **Described tables**: the number with a description, and the percentage of all tables that represents.
- **AI readiness**: reads **Needs Context** while under half the tables are described, **Partially Grounded** from half upwards, and **Production Ready** when every table has a description. It also shows how many tables are still missing context.

## Verified answers

Some questions come up again and again. For those, write the correct SQL once. Whenever a question matches, Ask AI runs your verified answer rather than writing a query, so "revenue by channel this quarter" gives the same result every time. Under **Sources and steps**, that step carries the **Verified answer** tag.

```steps
## Add an answer
Go to **Query library** in the sidebar, open the **Verified Answers** tab and choose **Add answer**.

## Write the question and the SQL
Type the **Question** in everyday words. Under **Applies to**, choose either one dataset or one source. Then write the **SQL**, which must be a single SELECT statement, and use **Note** for anything easy to miss. **Run SQL** lets you test it: it runs exactly as Ask AI would and shows the first few rows, or the error from the database.

## Verify it
When someone has checked the result, tick **Mark as verified** and choose **Save answer**. You can also verify later with **Verify** on the answer's card, or remove the mark with **Withdraw**. The page keeps a count of verified answers, for example "3 of 5 verified".
```

Below is an answer that applies to the Orders dataset. In the SQL, you refer to the dataset as if it were a table:

```sql
-- Question: How much did each sales channel bring in this quarter?
-- Note: this quarter is the calendar quarter we are in, up to today.
SELECT channel, COUNT(*) AS order_lines, SUM(revenue) AS total_revenue
FROM "Orders"
WHERE order_date >= DATE_TRUNC('quarter', CURRENT_DATE)
GROUP BY channel
ORDER BY total_revenue DESC
```

When an answer applies to a dataset, it reads that dataset alone, under the access rules of whoever is asking. When it applies to a whole source, it runs as raw SQL, and therefore works only if [Raw SQL access](/docs/insight-ai-setup#raw-sql-access) permits raw SQL for that person. If you edit an answer's SQL, or change what it applies to, the verified mark is removed until someone checks it again.

> [!NOTE]
> With the **Data glossary** toolset (listed in [MCP tools](/docs/mcp-tools)), an AI client can write table descriptions and draft verified answers on your behalf. Anything it drafts starts out not verified. Review it as you would a colleague's work before you verify it.

## Dataset descriptions and metrics

A dataset has its own description, column descriptions and metrics too. A metric like gross_margin spells out for the assistant exactly how margin is worked out, so the figures in its answers agree with your charts. More in [Metrics, columns and settings](/docs/dataset-editor).

## What to write

### Good descriptions

- Spell out what a row represents: "each row is one order line", "each row is one customer on one day".
- Include units and currency: "US dollars", "seconds", "a fraction, where 0.1 means 10%".
- Write down the rules people tend to get wrong: "tax and shipping are not included", "a cancelled order is not deleted; its status becomes 'cancelled'".
- Decode any codes: "status: A is active, S is suspended, C is closed".
- If a better column exists, name it: "for finance reporting, use net_revenue".

### Avoid

- Restating the column name, as in "Customer ID: the customer's ID".
- Secrets and personal data. Whatever you write in a description is sent to your AI provider.

```cards
[Example questions and answers](/docs/insight-ai-questions): The kind of question a well-described workspace handles.
[Metrics, columns and settings](/docs/dataset-editor): Dataset descriptions and metric definitions.
```
