---
title: 'Quickstart: from data to a shared board'
navTitle: 'Quickstart'
description: 'Sign up, upload a file, look at it in the SQL editor, save a dataset, draw a chart, add it to a board and share that. Start to finish, it takes around fifteen minutes.'
group: 'Start here'
order: 1
updated: '2026-12-26'
---

Analysis in Askboard always follows one path. Data comes in, you look it over, the part you need becomes a dataset, the dataset becomes a chart, and the result gets shared. This guide takes you along that path one time, from creating an account to a board your team can open.

## Before you start

You need some data to work with. The easiest is a file whose first row holds the column names, such as a CSV export from a sales or billing system. A database works just as well if you have its address and a login that can only read.

Any CSV with a date column, a column to group by and a column of numbers will do. This page follows Juniper Market, a made-up online shop, whose orders file has columns such as order_date, region and revenue.

## 1. Create your workspace

```steps
## Create an account
Go to the sign-up page and fill in **First Name**, **Last Name**, **Email** and **Mobile number** (pick your country from the list first). Under **Workspace name**, type your company's name, such as Juniper Market; the line below it shows the web address your team will sign in at, made from that name. Choose a **Password** of at least 12 characters that mixes at least three of lowercase letters, capitals, digits and symbols. Tick the box to accept the terms, then choose **Create Account**.

## Confirm your email
Askboard emails you a 6-digit code. Type it under **Confirm your email** and choose **Verify**. If the code doesn't arrive, **Resend code** becomes available after a short wait. Once the code is accepted, you're signed in and taken to your new workspace.
```

Your workspace starts a 14-day free trial straight away, and no payment card is needed. See [Plans and limits](/docs/concepts#plans-and-limits) for what happens when the trial ends.

> [!TIP]
> As the person who created the workspace, you're its admin. That means you can bring people in, set up roles and change any setting. People you invite later can be admins too, or members with the rights you give them.

## 2. Connect your data

In this guide you upload a file. Connecting a database server uses the same dialog with a different form.

```steps
## Go to Sources
Select **Sources** in the left sidebar, and then **Add source**.

## Pick a source
In the **Files** group, select **CSV file**. Next to it in that group are **Excel file**, **JSON file**, **Parquet file** and **SQLite**. Database servers sit in the groups above it: **Relational databases**, **Cloud data warehouses**, **Query engines** and **Analytical databases**.

## Add the file and connect
Drop the file on the area marked **Drop a CSV file here or browse**, or click it to pick the file. If **Name** is still empty, it's filled in from the file name. Change it to something short such as Orders, because the name becomes the table's name in SQL. Then choose **Connect**.
```

Your connection now shows up on the **Sources** page. [Upload a file](/docs/upload-a-file) covers every file type and what to check before you upload.

## 3. Explore it in the SQL editor

Look at the rows before you chart anything, and decide which question the chart is meant to answer. The SQL editor gets you there fastest.

````steps
## Pick your connection in the SQL editor
Select **SQL editor** in the sidebar and choose your connection from **Source**. The **Schema browser** lists its tables. Open the arrow beside a table to see its columns, or choose **Query** next to it for a ready-made SELECT * query.

## Write and run the query
Enter the query in the editor, then select **Run Query** or use the shortcut Ctrl+Enter (⌘+Enter on a Mac). This one counts the orders in each region, totals their revenue and works out the average order value:

```sql
SELECT region,
       COUNT(*) AS orders,
       SUM(revenue) AS revenue,
       ROUND(SUM(revenue) / COUNT(*), 2) AS avg_order_value
FROM Orders
GROUP BY region
ORDER BY orders DESC
```

The rows appear under the editor.
````

Rather not write SQL? You can do the same work with pandas in the [Python editor](/docs/python-lab), or put your question to [Ask AI](/docs/insight-ai) in plain English instead.

## 4. Save the query as a dataset

A dataset is a named table or query. Every chart, board, alert and Ask AI answer is built on one, which keeps the whole team working from a single definition of the data.

```steps
## Open the dataset dialog
Leave the query where it is and select **Dataset** on the toolbar over the editor. That opens the **Save Dataset** dialog.

## Name and describe it
Call it Orders by region, or anything you like, in **Dataset Name**. In **Description and context**, write what a single row means, for example: one row per sales region, counting every order.

## Pick the mode and save
Set **Query Mode** to **Direct Query**, which makes charts read live data, and select **Save**. A message then appears with **Create Chart**; it takes you to the chart editor with your new dataset loaded.
```

> [!NOTE]
> You don't have to write SQL to make a dataset. On the **Datasets** page, **Create Dataset** builds one straight from a table. [Create a dataset](/docs/datasets) explains every way to make one.

## 5. Build a chart

```steps
## Start a chart
Choose **Create Chart** in the message that follows saving the dataset. The editor opens on that dataset and shows it as a table; switch **Visualization type** to Bar. You can also start from the **Charts** page: choose **Create Chart**, pick **Bar** in **Choose Visualization**, then choose **Select**.

## Choose the data
Under **Chart source**, pick your dataset. If you came from the SQL editor, it's already chosen. Its columns are listed underneath.

## Place the columns
Put the region column on **X AXIS** and the revenue column in **Y METRICS**, either by dragging a column onto the slot or with the slot's add button. Numbers are added up with **SUM** to start with; open it to switch to AVG, COUNT, COUNT DISTINCT, MIN, MAX, FIRST or LAST. The preview redraws as you go.

## Name and save
Replace the starting name, Untitled Bar, with something people will recognise, such as Revenue by region, and choose **Save**.
```

[Build a chart](/docs/charts) goes through the editor in full.

## 6. Make a board

```steps
## Create the board
Open the **Boards** page and select **New board**. The new board opens straight away in edit mode.

## Add your charts
In the side panel's **Add** tab, find your chart under **Charts** and click it, or drag it onto the grid. Move and resize the tiles until the layout reads well, and type a name for the board in the box at the top.

## Save
Choose **Save & close**. To change the board later, open it and choose **Edit board**.
```

## 7. Share it

Open the board and choose **Share**. The dialog has three tabs: **People** shares it with colleagues in your workspace, **Public links** makes a link for people without an account, and **Embed** gives you the code to show it on your own site. [Share, embed and export boards](/docs/sharing-and-embedding) covers each one.

## Next steps

```cards
[How it fits together](/docs/concepts): How connections, datasets, charts and boards depend on each other.
[Ask questions with Ask AI](/docs/insight-ai): Put questions about your data in plain English and receive answers and charts.
[Invite your team](/docs/members-and-roles): Bring people into the workspace and choose what each person is allowed to do.
[Set up an alert](/docs/alerts-and-reports): Hear about it when a number crosses a line you care about.
```
