---
title: 'Upload a file: CSV, Excel, JSON, Parquet or SQLite'
navTitle: 'Upload a file'
description: "Don't have a database handy? Give Askboard a database file or a spreadsheet export, and it becomes a connection you query, chart and share like the rest."
group: 'Bring in data'
order: 2
updated: '2026-12-26'
---

Each uploaded file turns into its own connection. You'll find its tables in the SQL editor, you can make datasets from them, and to a chart they look no different from tables in a database.

## Supported files

| Type in the picker | Extensions             | What to know                                                                                                                                    |
| ------------------ | ---------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| CSV file           | .csv                   | Separated by commas or tabs, with column names on the first row. Askboard reads UTF-8, Windows (the way Excel saves) and UTF-16 text correctly. |
| Excel file         | .xlsx, .xls            | Each sheet with data in it turns into a table, taking its column names from the sheet's first row.                                              |
| JSON file          | .json, .jsonl, .ndjson | Either an array of objects or JSON Lines, where every line holds one object.                                                                    |
| Parquet file       | .parquet               | The file carries its own column names and types, and Askboard uses them.                                                                        |
| SQLite             | .sqlite, .sqlite3, .db | An entire SQLite database. Every table in it turns into a table here; views are left out.                                                       |

Uploads are stored in storage that belongs to your workspace alone. You can't point a file connection at a path on some server; you always upload the actual file.

## Upload a file

```steps
## Go to Sources
In the sidebar, select **Sources** and then **Add source**.

## Pick a file type
In the **Files** group, pick the matching type. Spreadsheets use **CSV file** or **Excel file**, a database file uses **SQLite**, and the remaining choices are **JSON file** and **Parquet file**.

## Add the file and name it
Drag the file onto the upload area (for CSV it says **Drop a CSV file here or browse**), or click the area to pick the file from your computer. An empty **Name** takes the file's name automatically. Replace it with the short name you'd like the table to have.

## Connect
Select **Connect**. Askboard confirms the file is genuinely the type you selected, reads it and saves the data. You'll then see the new connection listed on the **Sources** page.
```

> [!NOTE]
> Every Askboard installation has a maximum file size, which is 200 MB unless your administrator set another value. Larger files are rejected, and the message states the limit. Break the file into smaller ones, or put the data in a database and connect to that.

Some files are rejected before anything is saved. If the extension doesn't fit the type you chose, you're asked to pick the correct type. If the contents aren't actually that type, you're told the file isn't valid. An empty file is rejected for having no rows.

## How the table is named

CSV, JSON and Parquet files each produce a single table that takes the connection's name. Characters other than letters, digits and underscores become underscores, so naming the connection Sales Data gives you a table named Sales_Data.

Excel workbooks produce a table for every sheet that has data, and each table gets the connection's name, an underscore and the sheet's name. So a workbook connected as Targets with the sheets North and South produces Targets_North and Targets_South. A workbook with only one sheet of data produces a single table with the connection's name, the same as a CSV file. SQLite files keep their tables' original names.

Table names are set once, when you create the connection. Renaming the connection afterwards leaves them alone, so existing queries, datasets and charts that rely on them don't break. Replacing an Excel file keeps them too: a sheet that already has a table, found by the sheet's name, keeps that table's name, and only a sheet that is new to the connection is named by the rule above. A renamed sheet counts as new.

## Prepare your file

- Column names go on the first row, and each must be unique. Short names with no spaces are the simplest to type in SQL.
- Stick to a single kind of value per column. Enter dates as real dates (2026-03-31 is the safest format), and leave currency symbols off numbers.
- Delete any total rows and any notes above or under the data, or they'll be read in as rows too.

## Replace the data

For fresher data, go to the **Sources** page, select **Edit** on the connection, drop the new file onto the upload area and select **Save**. Keep the columns the same as last time so that datasets and charts built on the file go on working. When the columns don't match, Askboard still saves the file, then lists what's different: columns added, columns removed and columns whose type changed. Review that list before you select **Done**.

If the data changes daily, you can avoid uploading it over and over by connecting the database it comes from, or by letting an automation load the file for you.

```cards
[Create a dataset](/docs/datasets): Get the uploaded table ready for charts.
[Query it in the SQL editor](/docs/sql-lab): Look over the data before building on it.
```
