---
title: 'Troubleshooting'
navTitle: 'Troubleshooting'
description: 'Fixes for the problems that come up most: failed connections, empty charts, stopped queries, silent alerts, Ask AI errors, AI clients, sign-in and plan limits.'
group: 'Help'
order: 1
updated: '2026-12-26'
---

Every answer below explains the cause first and then the fix. Many fixes need an admin, and where one does, the answer says so.

## Connections

### My database connection fails its test

**Test connection** works through a series of steps and halts at the first one that fails, naming that step and the reason. In order, it checks the address, reaches the server, sets up encryption, signs in, opens the database and reads its schema.

- **It can't reach the server**: confirm the host name and port, and make sure your firewall allows Askboard in on that port.
- **Sign-in fails**: confirm the user name and password.
- **The database expects encrypted connections**: tick **Encrypt the connection (SSL/TLS)** and pick the **SSL mode**.
- **The message says the host is on a private network**: Askboard refuses private addresses (localhost, 10.x.x.x, 192.168.x.x and the like) unless whoever runs your Askboard installation allows them. Give the database's public host name instead.

More detail is in [Connect a database](/docs/connect-a-database).

### Some of my tables are missing

The list shows exactly what the database login is allowed to see. Grant that login read access on the schemas you want, and then select **Refresh** in the SQL editor schema browser so it loads the schemas and tables again. When an entire connection is absent from the SQL editor, open its options and check that **Available in the SQL editor** is turned on.

### My file upload was refused

The message names the check the file failed:

- **Wrong extension**: the name has to end in the extension of the type you picked, for example .csv for a CSV file.
- **Not really that type**: what's inside has to match the type you picked. Renaming a file doesn't get it through. A CSV or JSON file that is actually an Excel workbook, a zip, a Parquet or SQLite file, or a PDF is refused too. Save it again as CSV (UTF-8) and upload the new file.
- **Too big**: the message states the largest size your installation takes. That's 200 MB unless your administrator set something else.
- **No rows**: there's nothing in the file.

Askboard reads CSV files saved from Excel without trouble, UTF-16 text included. More detail is in [Upload a file](/docs/upload-a-file#supported-files).

## Charts and data

### A chart shows no data

Look at the filters on the chart and on the board. Between them, they may rule out every row. A row rule can also leave nothing for you to see, and when a rule can't be applied, the chart says it is showing no rows and asks you to contact an admin. In the chart editor, **Show query** reveals the exact query the chart sends to the database. More detail is in [Build a chart](/docs/charts).

### Two charts disagree on the same total

Almost always, the two charts aren't counting the same way. One may use a different aggregation, have a filter the other lacks, or sit on another dataset. Write the calculation one time, as a metric on the dataset, and point both charts at it. More detail is in [Metrics](/docs/dataset-editor#metrics).

### A board shows old numbers

- **Import query datasets** keep a snapshot of the data. On the dataset, select **Refresh now**; on the **Datasets** page, select **Refresh import**; or run its **Refresh** schedule more often.
- **Direct query datasets** may keep serving a chart's earlier answer for a time. How long depends on **Data freshness** on the chart or the dataset, or the workspace default when neither sets it. To fetch current numbers straight away, select **Refresh data** on the board.

More detail is in [Live or imported](/docs/datasets#live-or-imported).

## SQL and Python editors

### The SQL editor says an access rule applies to me

You fall under an access rule on that connection. Because of it, the SQL and Python editors can't query the connection's tables directly. Work through the datasets, charts and boards built on top of it instead, since those apply the rules. If you think your role ought to have **Bypass Row & Column Security for Raw Access**, raise it with an admin. More detail is in [When row or column rules cover you](/docs/sql-lab#when-row-or-column-rules-cover-you).

### My query was stopped

It went past the workspace time limit, which is 30 seconds unless your admins set another value. Make the query do less, by filtering or aggregating inside it, or have an admin raise **Statement Timeout Limit** under **Settings** > **Governance & guardrails**.

When the workspace sets a **Maximum Row Return Limit**, a query that would bring back more rows stops at that limit. You also can't have more than 3 queries running together, so let one finish or stop it. More detail is in [Time and row limits](/docs/sql-lab#time-and-row-limits).

### My Python script stopped

Every run is capped in time and in memory, and both caps are listed below the editor. Load fewer rows and columns into the sandbox, or do the filtering and aggregating in SQL first. If the job truly needs more room, talk to an admin about the Python editor limits in **Settings** > **Governance & guardrails**. More detail is in [Sandbox limits](/docs/python-lab#sandbox-limits).

## Alerts and digests

### My alert never sent anything

Nothing goes out unless the alert's condition holds. Inside the alert, **Check against the data** tells you whether the condition holds at this moment, and **Send a test** proves that delivery works. Also confirm that the channel is configured in **Settings** > **Integrations**, that the alert isn't paused, and, if your workspace restricts email domains, that every recipient is on an allowed one. The alert's **Delivery log** lists each send and each failure. More detail is in [Alerts and reports](/docs/alerts-and-reports).

### My alert is marked broken

Its condition relies on a column that has disappeared from the source. Open the alert, switch the condition to a column that still exists, and save. More detail is in [If a column disappears](/docs/alerts-and-reports#if-a-column-disappears).

### My alert refuses sum(revenue) on a dataset

From a dataset, an alert reads no more than the first 500 rows, so any total it worked out could be wrong, and Askboard refuses that condition. Use a chart as the source instead. The database totals the numbers for the chart, and the alert's condition then reads the chart's rows. The other option is a condition on individual rows, for example revenue < 1000. More detail is in [Totals need a chart](/docs/alerts-and-reports#totals-need-a-chart).

## Ask AI

### Ask AI says no model is configured

Either no one has set it up in this workspace yet, or someone turned it off. An admin fixes this in **Settings** > **Integrations**: **Configure** on the **AI services** card, save a Claude key, turn on **Ask AI assistant**, and save. Leaving the model blank uses the default one. More detail is in [Set up Ask AI](/docs/insight-ai-setup).

### Ask AI says something went wrong while answering

Most of the time the AI provider turned the request away. Common causes: a wrong key, a key with no credit left, a model name that doesn't exist, or a provider that can't be reached. Have an admin look over the key and model in **Settings** > **Integrations**, and then ask your question again.

### Ask AI reports a rate limit from the provider

The provider key has reached one of its limits, for example requests per minute or a daily quota. Free and trial keys sometimes allow only a handful. Each question uses two requests or more. You can wait and select **Try again**. An admin can also choose **Plan first** under **How answers are produced**, the setting that uses the fewest requests. Or ask your provider for a higher limit. More detail is in [How answers are produced](/docs/insight-ai-setup#how-answers-are-produced).

Separately, Askboard allows each person 30 questions per 10 minutes. Go past that and the message tells you to try again in a minute.

### Ask AI gave me a wrong number

Below the answer, open **Sources and steps**. You'll see which dataset or source it used and the SQL it ran. If the column, filter or time range is wrong, tell it what to change. Most mistakes go away once tables and columns are described in the Data glossary and you've added verified answers. More detail is in [Teach Ask AI your data](/docs/data-context).

## AI connectors (MCP)

### My AI client won't connect

Go through this list from the top:

1. The workspace has **Allow AI connectors** turned on.
2. **Connect AI Clients** is part of your role.
3. Your personal API key is still valid (not expired, not revoked), and the client passes it in an `Authorization: Bearer` header.
4. The client points at the **MCP server URL** shown in **Settings** > **AI connectors (MCP)**.

If the client uses OAuth to sign in and its return address isn't Claude, ChatGPT or Gemini, its host must also be listed in **Extra allowed client hosts**. More detail is in [Connect a client](/docs/mcp-connect-clients).

### It says my account is already in use

An Askboard account can be linked to just one account per AI app at once, and a different account of that app is linked already (a second Claude account, say). Go to **Settings** > **AI connectors (MCP)**, open **Personal keys and clients**, disconnect the old account and then connect the new one. Claude on the web, Claude on the desktop and Claude Code that signs in through the browser are all treated as the same app. A personal API key isn't counted at all. More detail is in [How AI app accounts are counted](/docs/mcp-keys#each-ai-app-links-to-one-account).

### My AI client can't see a tool such as run_sql

The tool's toolset may be off for your connection, not permitted for your role, or not permitted in the workspace. An admin may also have put the tool in **Turned-off tools**. On top of that, the **Raw SQL & Python** toolset only appears when the workspace sets **Let AI clients run their own SQL** to **Policy-gated** and you hold both **Run SQL** and **Export Raw Chart Rows**. More detail is in [Tools and prompts reference](/docs/mcp-tools).

### An approval link says the request has expired

Requests wait 30 minutes for someone to approve them and then expire, with nothing carried out. Have the AI make the request again, then approve that new one. More detail is in [Approvals, undo and the AI log](/docs/ai-approvals).

## Access and sign-in

### I can't see a board or page that others see

There are three likely reasons: none of your roles include it, your role only reaches other resources, or the workspace has turned that part of the product off. An admin can find out by choosing **Check their access** on your row in **Team & roles**. More detail is in [Members and roles](/docs/members-and-roles).

### I can't invite someone

The message gives the reason. It is one of these:

- The workspace accepts invites only for certain email domains.
- The plan has reached its member limit, and invites still waiting for an answer count toward it.
- The role you're handing out has rights that you don't have yourself.

### My verification code didn't arrive

Look in your spam folder first, and then select **Resend code**. A new code can be requested 60 seconds after the previous one. Codes last 10 minutes, only the latest one is valid, and five wrong attempts cancel it. If a banner asks you to confirm your email address, **Send link** sends that email again. More detail is in [Profile and two-step sign-in](/docs/account-security).

## Plan limits

### Reaching a plan limit

Once you're at the limit for something, another board for example, you can't add more of it. Remove one, or switch to a bigger plan. The message tells you which limit you hit and offers those same two ways out. Nothing you've already made gets deleted. If you try a service that isn't part of your plan, the message says your plan doesn't include it.

### My workspace is locked

Your 14-day free trial or your paid period ran out with no plan in place, and the 7 grace days that follow are also over. Throughout the grace days, admins see a banner giving the date the workspace locks. No data is deleted, and the workspace unlocks the moment a plan is active. On the locked screen, admins get **See plans** and **Contact sales**, and everyone else is told to speak to an admin.

## Still stuck?

Write to [{{support_email}}](mailto:{{support_email}}). Tell us what you were trying to do, what you thought would happen and what happened. A screenshot is useful, and so is the **Request ID** at the end of any error message.

> [!TIP]
> A lot of settings are admin-only. When a page tells you that you can't do something, the fastest help is usually an admin in your own workspace (see [Members and roles](/docs/members-and-roles)).

If you've found a security problem, please report it privately to [{{security_email}}](mailto:{{security_email}}).
