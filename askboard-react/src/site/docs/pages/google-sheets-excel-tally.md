---
title: 'Google Sheets, Excel online, forms and TallyPrime'
navTitle: 'Google Sheets, Excel and Tally'
description: 'Keep an up-to-date copy of Google Sheets, Google Forms, Excel workbooks in OneDrive or SharePoint, TallyPrime books and tally.so forms: giving access, the fields on each form, and how updates run.'
group: 'Bring in data'
order: 3
updated: '2026-12-26'
---

Five apps connect to Askboard as app connections: Google Sheets, Google Forms, Microsoft Excel in OneDrive or SharePoint, TallyPrime and Tally forms (tally.so). Askboard reads the app, keeps what it finds as tables in storage that belongs to your workspace alone, and reads it again on the schedule you choose. The app itself is only read, never changed.

Askboard queries that copy with DuckDB, just as it does an uploaded file, so the SQL editor, datasets, charts and row and column rules all work on it. In the SQL editor, the tables of an app connection sit in one schema that carries the connection's name.

## What each connector reads

| Source in the picker                   | What it reads                                                 | Tables it makes                             | How Askboard gets in                                                               |
| -------------------------------------- | ------------------------------------------------------------- | ------------------------------------------- | ---------------------------------------------------------------------------------- |
| Google Sheets                          | Every tab of a spreadsheet, or only the tabs you name         | One per tab, named after the tab            | A service account, your own Google account or an open link                         |
| Google Forms                           | Every response to a form                                      | One, called `responses`                     | A service account or your own Google account                                       |
| Microsoft Excel (OneDrive, SharePoint) | Every sheet of an .xlsx workbook, or only the sheets you name | One per sheet, named after the sheet        | Your organization's own app, your own Microsoft account or an open link            |
| TallyPrime                             | Ledgers, groups, stock items and vouchers of one company      | Six, listed under [TallyPrime](#tallyprime) | A helper program running beside TallyPrime, or a private-network address for Tally |
| Tally forms (tally.so)                 | Every submission to a form                                    | One, called `submissions`                   | An API key from tally.so                                                           |

A tab or sheet name becomes a table name in lower case, with each character other than a letter, a digit or an underscore turned into an underscore. A tab called Sales 2026 gives the table `sales_2026`. If two names come out the same, the second gets `_2`, the next `_3`, and so on.

Two choices depend on how your Askboard installation is set up. **Your own account** is listed only when the installation has Google or Microsoft sign-in configured, and **Tally's address on a private network** only when it allows private addresses.

## Add an app connection

```steps
## Get access ready
Depending on the app, share the file with a service account, register an app, create an API key, or plan to sign in with your own account. The section for each app below says what it needs.

## Pick the app
In the sidebar, select **Sources**, then **Add source**, and pick the app under **Apps & spreadsheets**.

## Fill in the form
Enter a **Name** that tells your team which source this is, then complete the app's fields. **Keep it up to date** sets how often the copy is refreshed.

## Test, then connect
**Test connection** opens the source and reads a little of it, then says what it found, for example how many rows it read from the first tab. Select **Connect**. The first update starts straight away, except for TallyPrime through the helper program, which waits for the program to send.
```

When the first update finishes, build [datasets](/docs/datasets) on the new tables as you would on a database. You need the right to manage sources to add, edit or update an app connection.

## Google Sheets

Under **Open it as**, pick how Askboard reaches the spreadsheet:

- **A service account**, the default. Create a service account in Google Cloud, download a JSON key for it, and copy that whole key into **Service account key (JSON)**. Then share the spreadsheet with the `client_email` address in that key, as a viewer.
- **Your own account**. Select **Sign in to Google** and grant read-only access in the window that opens. The form then names the account you signed in with. If nothing opens, allow pop-ups for the site and try again.
- **An open link**. No sign-in is used, so the spreadsheet has to be shared with anyone who has the link. That also means anyone holding the link can read it: use this only for data that is public already.

| Field                      | What to enter                                                                                                       |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| Spreadsheet link           | The spreadsheet's address, the one with /spreadsheets/d/ in it.                                                     |
| Open it as                 | A service account, your own account or an open link.                                                                |
| Service account key (JSON) | Only for a service account. It must hold `client_email` and `private_key`. Stored encrypted.                        |
| Google account             | Only for your own account: the **Sign in to Google** button.                                                        |
| Tabs                       | Empty reads every tab. To read only some, list their names with commas between.                                     |
| Column names are in row    | The row that holds the column names: 1 unless your header sits lower, and at most 1,000. Rows above it are skipped. |
| Keep it up to date         | How often to refresh the copy, 15 minutes by default.                                                               |

With a service account or your own account, a name in **Tabs** that the spreadsheet doesn't have stops the test and every update, with a message naming the missing tab.

With an open link and **Tabs** left empty, only the first tab is read, as a table called `sheet1`, because a link doesn't reveal tab names. To read more, list them in **Tabs**. With a service account or your own account, numbers come through without the sheet's formatting, so 1,250.00 arrives as the number 1250.

## Google Forms

Under **Open it as**, choose:

- **A service account**, the default. Paste its JSON key into **Service account key (JSON)** and add the key's `client_email` as an editor of the form. Google only shows responses to a form's editors.
- **Your own account**. Select **Sign in to Google** with an account that edits the form, and grant read-only access.

Forms have no open-link choice.

| Field                      | What to enter                                                                                                        |
| -------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| Form's edit link           | The address of the form's editor page, with /forms/d/ in it. The link people use to answer (/forms/d/e/) is refused. |
| Open it as                 | A service account or your own account.                                                                               |
| Service account key (JSON) | Only for a service account. Stored encrypted.                                                                        |
| Google account             | Only for your own account.                                                                                           |
| Keep it up to date         | How often to refresh the copy, 15 minutes by default.                                                                |

The copy is one table, `responses`, with a row per response. It starts with `response_id` and `submitted_at` (the last time that response was submitted), adds `respondent_email` when the responses carry email addresses, then has a column for each question, in the form's order and named after the question. A grid question gives a column per grid row, such as Rating [Delivery]. When a question takes several answers, they share one cell with commas between them, and an uploaded file shows up as its file name.

## Excel in OneDrive or SharePoint

Under **Open it as**, choose:

- **Your organization's own app**, the default. Someone who manages Microsoft 365 for your company registers an app in Microsoft Entra and grants it the Files.Read.All application permission, which reads files and can't change them. You fill in the app's **Directory (tenant) ID**, **Application (client) ID** and **Client secret**.
- **Your own account**. Select **Sign in to Microsoft** and grant access in the window that opens.
- **An open link**. No sign-in; the workbook must be shared with anyone who has the link. As with Sheets, keep this for data that is public already.

| Field                                          | What to enter                                                                                              |
| ---------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| Workbook link                                  | In Excel, choose Share, then Copy link. It must be a sharepoint.com, onedrive.live.com or 1drv.ms address. |
| Open it as                                     | Your organization's own app, your own account or an open link.                                             |
| Directory (tenant) ID, Application (client) ID | Only for your organization's own app, from its app registration.                                           |
| Client secret                                  | Only for your organization's own app. Stored encrypted.                                                    |
| Microsoft account                              | Only for your own account: the **Sign in to Microsoft** button.                                            |
| Sheets                                         | Empty reads every sheet. To read only some, list their names with commas between.                          |
| Column names are in row                        | As for Google Sheets: 1 unless the header sits lower.                                                      |
| Keep it up to date                             | How often to refresh the copy, 15 minutes by default.                                                      |

Each sheet becomes a table holding the values Excel last calculated and saved in the workbook. A sheet named in **Sheets** that the workbook doesn't have stops the test and every update. Askboard reads .xlsx workbooks of up to 200 MB; for an older .xls file, upload it as a file instead.

Microsoft Forms responses come through the same way. In Microsoft Forms, open **Responses**, then **Open in Excel**, and connect the workbook that holds them. Every response arrives as a row.

## TallyPrime

Before you connect, let TallyPrime answer other programs. Press F1 and go to **Settings** > **Connectivity** (a few releases name it **Advanced Configuration**), then have it act as Server or Both on port 9000.

Under **How to reach Tally**, there are two routes:

- **The helper program**, the default and the one to prefer. A small program on the computer where TallyPrime runs asks Tally for the data and sends it to your workspace. Nothing on your office network has to accept connections from the internet.
- **Tally's address on a private network**. Askboard asks Tally itself, at the **Host** and **Port** you enter, on the schedule in **Keep it up to date**. It's only offered when your installation allows private addresses.

| Field              | What to enter                                                                                                                 |
| ------------------ | ----------------------------------------------------------------------------------------------------------------------------- |
| How to reach Tally | The helper program, or Tally's address on a private network.                                                                  |
| Host and Port      | Only for a private-network address: the Tally computer, such as 192.168.1.20, and its port. An empty **Port** means 9000.     |
| Company            | The company, spelled just the way Tally spells it. Leave it empty to read the company that is open in Tally.                  |
| Vouchers from      | The first day of voucher history to read, written dd-mm-yyyy. Left empty, it's 1 April of the previous financial year.        |
| Keep it up to date | Used only with a private-network address: every hour unless you pick another interval. The helper program keeps its own pace. |

### The helper program

```steps
## Connect TallyPrime
Pick **TallyPrime**, keep the helper program as the way to reach Tally, fill in **Company** and **Vouchers from** if you need them, and select **Connect**. The connection's card says it's waiting for the Tally program.

## Download the program
On the connection's card, select **Get the Tally program**, then **Download for Windows**. The download, AskboardTally.zip, holds the program (askboard_tally.py), a README.txt and a config.json with this connection's details and key.

## Start it on the Tally computer
Install Python 3.9 or later, unzip the folder, open a Command Prompt inside it and run python askboard_tally.py. Keep the computer switched on and TallyPrime open with the company loaded.
```

The program reaches Tally on the same computer, on port 9000. It sends as soon as it starts and again every 15 minutes, until you close its window. Running `python askboard_tally.py --once` sends a single time and stops, which suits Windows Task Scheduler. The README also shows how to build one .exe file with PyInstaller; keep config.json in the same folder as the .exe.

The program only reads from Tally. Its config.json is written when you download it, with the company and the voucher start date as they stood then, so download the program again after changing **Company** or **Vouchers from**. The key in config.json works for this one connection, and Askboard stores only a hash of it. Each new download makes a fresh key and switches the previous one off, so after downloading again, replace the files on the Tally computer. If your workspace turns a key down, the program stops and asks you to download it again.

Until the first data arrives, the card says it's waiting for the Tally program. After that, it shows how long ago the program last sent data, along with the table and row counts, and **Test connection** reports the same time. **Update now** isn't offered on this route, because the program decides when to send. Anything it sends less than 15 minutes after its previous upload is turned away, and the program waits for its next turn.

### What TallyPrime becomes

| Table             | A row for each                                                   | Columns                                                                                          |
| ----------------- | ---------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| `ledgers`         | Ledger                                                           | name, parent, opening_balance, closing_balance, guid                                             |
| `ledger_groups`   | Group                                                            | name, parent, guid                                                                               |
| `stock_items`     | Stock item                                                       | name, parent, base_units, opening_quantity, opening_value, closing_quantity, closing_value, guid |
| `vouchers`        | Voucher dated from **Vouchers from** up to the day of the update | guid, date, voucher_type, voucher_number, party_ledger, narration                                |
| `voucher_entries` | Ledger line of a voucher                                         | voucher_guid, ledger, amount                                                                     |
| `voucher_items`   | Stock line of a voucher                                          | voucher_guid, stock_item, quantity, unit, rate, amount                                           |

To see a voucher's lines, join `voucher_entries` or `voucher_items` to `vouchers` on `voucher_guid` = `guid`. Amounts, balances, quantities and rates arrive as numbers, and the unit of a quantity goes in its own `unit` column.

## Tally forms (tally.so)

In tally.so, open **Settings** > **API keys** and create a key. It must belong to the tally.so account that owns the form.

| Field              | What to enter                                         |
| ------------------ | ----------------------------------------------------- |
| Form link          | The form's link, such as https://tally.so/r/abc123.   |
| API key            | The key you created. Stored encrypted.                |
| Keep it up to date | How often to refresh the copy, 15 minutes by default. |

The copy is one table, `submissions`, with a row per submission: `submission_id`, `submitted_at`, then a column for each question, named after it. Several choices in one answer are joined with commas, and other structured answers are kept as JSON text.

## How updates work

- **Keep it up to date** offers every 5, 15 or 30 minutes, every hour, every 6 or 12 hours, every day, and **Only when I ask**. Every app starts at 15 minutes, apart from TallyPrime at a private-network address, which starts at every hour.
- The next update is due one interval after the previous one ended, whether that one worked or failed. **Only when I ask** never runs by itself.
- Each update reads the source in full, writes new tables and swaps them in together, so nobody sees a half-finished copy.
- **Update now** on the connection's card starts an update at once. Only one update runs per connection at a time; asking for another meanwhile gets a note that one is already running. While it runs, the card shows a spinner and the **Sources** page refreshes itself every few seconds.
- After each update, datasets on the connection pick up new columns and their cached results are cleared, so charts show the new data the next time they load.
- Editing the connection and changing what is read (the link, tabs, header row, sign-in, key, company or voucher date) starts a fresh copy as soon as you select **Save**. The helper program route is the exception: there, download the program again, as [The helper program](#the-helper-program) explains. Changing only **Keep it up to date** just moves the next run.
- A record of each update is kept for 90 days.

Keep the column names in the source steady. As with a replaced file, datasets and charts built on a column carry on working only while that column is still there.

### When an update fails

The last good copy stays in place, so charts keep working on it. The card turns red with the reason, the failure is written to the [Audit trail](/docs/audit-log), and the next scheduled update tries again.

| The reason says                                      | What to do                                                                                                                                                               |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| The file or form wasn't found                        | Check the link, and that the file is still shared with the service account or with the account that signed in. For tally.so, check that the key's account owns the form. |
| Google or Microsoft refused access                   | Share the file with the service account again (as an editor, for a form), or sign in again.                                                                              |
| Google refused the service account key               | Make a new JSON key for the service account and paste it in.                                                                                                             |
| Microsoft refused the app's sign-in                  | Check the tenant ID, client ID and client secret, and that the app still holds Files.Read.All.                                                                           |
| tally.so turned down the API key                     | Check the key under **Settings** > **API keys** in tally.so, or create a new one.                                                                                        |
| The sign-in has ended                                | Edit the connection and sign in again.                                                                                                                                   |
| The account that connected it has left the workspace | Someone still in the workspace edits the connection and signs in with their own account, or switches to another way in.                                                  |
| It isn't open to anyone with the link                | Share the file with anyone who has the link, or switch to a service account, an app or a sign-in.                                                                        |
| Tally didn't answer, or has no such company          | Check that TallyPrime is open, answers on that port and has the company loaded, and that **Company** matches its spelling.                                               |
| The app asked Askboard to slow down                  | Nothing; the next update tries again. If it keeps happening, pick a longer interval.                                                                                     |

While a workspace is locked for want of a plan, scheduled updates are skipped, **Update now** is refused and uploads from the Tally program are turned away. Updates carry on once a plan is active again.

## Access and security

- Askboard only reads. The access it asks of Google is read-only, a Microsoft sign-in asks for Files.Read.All, and a sync never writes to the source.
- Keys, client secrets, API keys and sign-ins are encrypted before they're saved, and the browser never gets them back. While you edit the connection, a saved secret shows **Leave blank to keep the saved one**.
- A sign-in with your own account belongs to you. Nobody else can use it for another connection, and if you leave the workspace, updates that depend on it stop until someone connects the file again.
- Each app connection counts toward the **Sources** limit of your plan. See [Plans and limits](/docs/concepts#plans-and-limits).

## Upload a file instead

An upload is still the better route for data that rarely changes, for a file you can't share with a service account or sign in to, for an older .xls workbook, or for a TallyPrime report that isn't one of the six tables. Save the data as CSV or Excel, then pick **CSV file** or **Excel file** under **Files** in the same picker. [Upload a file](/docs/upload-a-file) covers the file types and how tables are named.

An uploaded file doesn't refresh itself. To bring in newer data, select **Edit** on the connection, drop in the new file and select **Save**.

> [!TIP]
> For a sheet that only changes when you edit it, set **Keep it up to date** to **Only when I ask** and select **Update now** after each round of edits.

```cards
[Create a dataset](/docs/datasets): Make the new tables ready for charts.
[Upload a file](/docs/upload-a-file): One-off data, or a format the app connectors don't read.
[Connect a database](/docs/connect-a-database): Live queries against databases and warehouses.
```
