---
title: 'Alerts & digests'
navTitle: 'Alerts & digests'
description: 'An alert watches a number and tells people when it goes past a limit you set. A digest delivers data or a board on a fixed schedule, changed or not.'
group: 'Alerts and automation'
order: 1
updated: '2026-12-26'
---

Alerts and digests share one page and one setup window. What sets them apart is the moment they send.

## Alerts and digests

- **Alert**: runs a check on a schedule and only notifies people when the condition is met, for example refunds over 5% or zero orders today.
- **Digest**: delivers on every run, for example a CSV of the week's sales or a board PDF each Monday morning.

## Before you start

| Channel   | What to set up                                                                                                                                                     | What it sends                                                    |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------- |
| Email     | Ready to use if the Askboard server is able to send mail. If you'd rather use your own mail server, configure **Email (SMTP)** in **Settings** > **Integrations**. | A message, optionally with a CSV, PDF or image attached          |
| Slack     | Connect **Slack Workspace** in **Settings** > **Integrations**.                                                                                                    | A brief summary posted to a channel or sent to one person        |
| WhatsApp  | Connect **WhatsApp Business** in **Settings** > **Integrations** with the phone number ID and access token, plus a message template so messages can reach anyone.  | A brief summary sent to a phone number                           |
| Team chat | No setup step: it works whenever team chat is switched on for the workspace (**Settings** > **Team chat**).                                                        | A brief summary posted to team chat channels in the owner's name |

Channels that aren't configured show **Not set up** in the **Channel** list. More in [Integrations](/docs/settings-integrations).

## Create an alert

```steps
## Open a new alert
In the sidebar, select **Alerts & digests** and then **New alert**.

## Name it and pick a source
Use a **Name** that tells people what went wrong when it fires, for example Region revenue below 250k. Pick the **Channel**. Then pick where the data comes from: a **Dataset** or a **Chart**, not both. For conditions on totals, pick a chart, because the database does the adding up for it (see [Totals need a chart](#totals-need-a-chart)).

## Set the condition
In **Fires when**, use **Add a comparison** to assemble the condition from the source's columns. Prefer typing? Select **Type it instead** and write the condition by hand (the rules are below). Beneath the rows, a line shows the exact condition that will be saved.

## Set the schedule
Fill in **Repeats**, **Timezone** and **Time**. Underneath, a box spells the schedule out in words and shows the next three run times so you can check them.

## Add people and create
Enter the **Recipients**. Use **Check against the data** to find out if the condition is true at this moment, and **Send a test** to confirm messages get through. Finish with **Create**.
```

As you work through the form, a red box above the buttons lists whatever is still blocking the save.

## Writing conditions

Every condition sets a column, or a total of one, against a value. Askboard validates it while you type and points out any part it can't read. In the builder, a row reads like a sentence: **Any row's** or a total such as **Total**, then a column, then a comparison such as **is above** or **is one of**, then a value.

| Condition                                   | Fires when                                                                                         |
| ------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| `revenue > 1000`                            | At least one row shows revenue over 1,000                                                          |
| `sum(revenue) < 50000`                      | Revenue adds up to less than 50,000 (the source must be a chart)                                   |
| `row_count = 0`                             | Nothing came back from the source                                                                  |
| `avg(discount) > 0.1 and region = 'Europe'` | Average discount is over 10%, and at least one row belongs to Europe                               |
| `status in ('failed', 'error')`             | At least one row's status is one of the two listed                                                 |
| `discount is null or discount > 0.5`        | At least one row has an empty discount or a big one                                                |
| `amount between 10 and 20`                  | At least one row has an amount of 10 to 20, counting both ends                                     |
| `product like 'Gift%'`                      | At least one row has a product starting with Gift (`%` stands for any text, `_` for one character) |

How conditions work:

- `sum`, `avg`, `min`, `max`, `count` and `count_distinct` are totals, and so are `first`, `last` and `row_count`. Each returns a single value for the entire result.
- Comparisons on ordinary columns are tested on each row separately. If even one row makes the full condition true, the alert fires.
- Join comparisons together using `and`, `or`, `not` and parentheses. Values can be combined with `+`, `-`, `*` and `/`.
- Put text inside single quotes. Upper or lower case in column names makes no difference.
- Empty values fail every comparison. To check for them, write `is null`.

### Totals need a chart

From a dataset, an alert only reads the first 500 rows. A total like `sum` or `row_count` would therefore miss part of the data, so Askboard won't accept it. Pick a **Chart** as the source: the database computes the chart's totals, and the condition reads the rows the chart returns, for example one per region. Otherwise, write the condition about individual rows, for example `revenue < 1000`.

### If a column disappears

Should the source lose a column that the condition depends on, the alert gets a **BROKEN** mark, pauses its checks until it's fixed, and emails its owner. That way it can't fire by mistake on every run. To bring it back, open the alert, correct the condition and save.

## Schedules

The **Repeats** options are **Every few minutes**, **Hourly**, **Daily**, **Weekdays (Mon-Fri)**, **Weekly** and **Monthly**, all in the timezone you select. Anything outside those needs **Custom (cron)**, where you enter a cron expression or a plain phrase:

```text
every tuesday and thursday at 7:30
0 18 L * *       (18:00 on the last day of every month)
```

The shortest gap between runs is 5 minutes.

## Scheduled digests

Start with **New digest** rather than **New alert**. Digests skip the condition and deliver on every run. For email, you also choose a **Format**:

- **CSV**: the dataset's or chart's rows. Files over 10 MB are trimmed to fit, and the message states the number of rows included.
- **PDF**: the **Board** you pick, rendered the way the digest's owner sees it, including the cover page if it has one.
- **Image**: a picture of the chart. Only works when the source is a chart.
- **No attachment**: just the message.

Only email carries attachments. Slack, WhatsApp and team chat get a brief summary, which is why their **Format** is locked to **Summary only**.

## Recipients

| Channel   | What to type                                                                                            | Up to |
| --------- | ------------------------------------------------------------------------------------------------------- | ----- |
| Email     | Email addresses with commas between them                                                                | 50    |
| Slack     | Either a channel (`#sales` or `C0123456`) or one person (`U0123456`)                                    | 20    |
| WhatsApp  | Numbers written in international form, for example `+14155550134`                                       | 20    |
| Team chat | Pick channels from the list: public channels and the private ones you belong to, archived ones left out | 5     |

When Slack is connected through a webhook alone, every message lands in the channel that webhook belongs to. If an email address isn't a member of your workspace, a warning reminds you that the person will receive whatever data you can see.

> [!NOTE]
> When admins have set allowed domains in **Settings** > **Security & access**, every email recipient has to be on one of them. This stops data from leaving the company by accident.

## Pause, test and review deliveries

The **Alerts & digests** page shows each alert and digest with its status, its last trigger time and its recipients. Use the count cards or the **Alerts**, **Active**, **Paused** and **Digests** pills to filter. From a row you can open the **Delivery log**, choose **Send now**, **Pause** or **Resume**, or **Delete** it. Click a row to edit it, and use **Duplicate** in the edit window to copy it.

The **Delivery log** shows every run with the newest at the top: whether it fired, went out or failed, the recipients, and the reason for any failure. A failed scheduled send gets two more attempts, after 1 minute and after 5 minutes. The delivery log keeps 90 days of runs.

If Ask AI or a connected AI client creates an alert or digest that sends data to other people, it waits for your approval before it runs. More in [Approvals, undo and the AI log](/docs/ai-approvals).

```cards
[Automations](/docs/workflows): Multi-step jobs: load data, transform it, then notify people.
[Boards](/docs/dashboards): Make the board that a PDF digest delivers.
```
