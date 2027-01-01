---
title: 'Currencies and exchange rates'
navTitle: 'Currencies and exchange rates'
description: 'Show money from many currencies in one: set the workspace currency, add exchange rates by hand, from a CSV file or from a daily feed, tag the columns that hold money, and switch a chart or a board to another currency.'
group: 'Workspace settings'
order: 1.5
updated: '2026-12-26'
---

When your data holds amounts in more than one currency, adding them up as they are gives a number nobody can use. Askboard can convert them for you: you keep a list of exchange rates, mark which columns hold money and in which currency, and every chart and board shows those amounts in the one currency you choose.

## How it fits together

1. **The workspace currency** is the currency money is shown in when nobody picks another.
2. **Exchange rates** say what one currency is worth in another, from a given day onwards.
3. **Tagged money columns** say which currency each amount is in. Only tagged columns are ever converted.
4. **Show amounts in**, on a chart, and the **currency switcher**, on a board, pick the currency people see.

A workspace with no rates, or a dataset with no tagged columns, works exactly as before: nothing is converted.

## Set the workspace currency

Go to **Settings** > **General & regional** and pick the workspace currency in the **Region, time and money formats** card. The list holds every active currency, and you can type to search it. Changing it needs the **Manage Organization Settings** permission. See [General and regional](/docs/workspace-settings) for the other settings on that page.

The number format locale decides how numbers are grouped, with one rule for money: lakhs and crores are for rupees only. In an English (India) workspace, rupees read ₹96,71,977 (or ₹96.7 L when space is short), while every other currency is grouped in thousands, so dollars read $9,671,977 (or $9.7M). Plain numbers, such as counts, keep the locale's own grouping.

## Add exchange rates

Rates live in **Settings** > **Currencies & exchange rates**. Everyone in the workspace can see them; adding, changing or removing them needs **Manage Organization Settings**.

### The base currency

Every rate is written against one **base currency**: a rate of 0.92 for EUR means 1 unit of the base buys 0.92 euros, from its date onwards. The base is the workspace currency at the moment you add your first rate.

You don't need a rate for every pair of currencies. To go from pounds to rupees, Askboard divides the rupee rate by the pound rate, both against the base. You can change the base later, as long as the new base has rates of its own: Askboard recalculates every stored rate against it, so your converted numbers stay the same.

### Add a rate by hand

Pick the currency, type the rate and choose the day it applies from. A currency can have one rate per day; to correct a day that already has one, edit it in the list instead of adding another. A rate must be above zero, and the base itself never needs one.

The list shows each rate with its date, where it came from (added by hand, imported from a file, or from the daily feed), and who changed it last. You can edit or delete any of them.

### Import rates from a CSV file

For many rates at once, import a CSV file of up to 2 MB with these three columns, in any order:

```csv
currency,rate,effective_on
EUR,0.92,2026-12-01
GBP,0.79,2026-12-01
INR,84.6,2026-12-01
```

A column called `date` works in place of `effective_on`. A row for a currency and day that already has a rate updates it. Before anything is saved, Askboard checks the whole file and tells you how many rates it would add and update, with the line number of each row it can't read. If any row has a problem, nothing is saved, so fix the file and try again.

You can also download every rate as `exchange-rates.csv`, in the same layout with a `source` column added. It's a handy starting point for your next import.

### A daily feed

Some Askboard installations offer a daily feed of reference rates from the European Central Bank. Where it is offered, you can turn it on in **Currencies & exchange rates**, and the rates arrive each day by themselves; you can also fetch the latest ones straight away. Where it isn't offered, the switch doesn't appear: add rates by hand or from a file instead.

## Choose how rates apply

The rate mode, set in **Currencies & exchange rates**, decides which rate each amount uses.

| Rate mode                    | How amounts convert                                                                                                                                                                                         |
| ---------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Each row's month (the start) | Every row converts at the average rate of its own month, taken from the dataset's main date column. A sale from March uses March's rates, so last year's numbers don't move when this month's rates change. |
| Latest rate                  | Every row converts at the newest rate, whatever its date. Good for showing what everything is worth today.                                                                                                  |

A dataset without a main date column, and any row with an empty date, always uses the latest rate.

## Tag the columns that hold money

Askboard only converts columns you have tagged, so a count or a percentage is never touched by mistake. On the dataset's **Columns** tab, give each money column its currency in one of two ways:

- **A fixed currency**, when every row is in the same one: the revenue column of a store that only sells in euros, for example.
- **A currency column**, when each row carries its own: point the money column at the column that holds each row's currency code, such as USD, EUR or INR.

Setting one clears the other. Only number columns that come from the data can be tagged, not calculated columns. See [Metrics, columns and settings](/docs/dataset-editor) for the rest of the Columns tab.

## Show a chart in another currency

In the chart editor, open **Customize** and find **Show amounts in** under the value format. It lists every currency, with a search box. Tagged money columns are converted into the currency you pick, and the chart's axes, labels, tooltips and totals are written in it. Leave it on **Workspace currency** to follow the workspace setting.

When a chart's amounts were converted, a short note under it says how, for example "Converted from USD to EUR at each month's average rate."

> [!NOTE]
> Charts saved before exchange rates existed keep their currency choice. If a chart's data has no tagged columns, **Show amounts in** only changes the currency symbol, as it always did.

## Show a board in another currency

A board can have a currency of its own. In the board editor, open the **Board** panel and pick one under **Currency**: every converted amount on the board is then shown in it. Leave it on **Each chart's own setting** and each chart uses its own **Show amounts in**, else the workspace currency.

When the workspace has exchange rates, viewers also get a currency switcher at the top of the board. It offers the workspace currency, the base currency and every currency with a rate. The pick is part of the page address, so a link you share opens in the same currency, and **Download as PDF** prints the board in it too. Public links have the same switcher, and TV screens show boards in their own currency.

The order of precedence, from strongest to weakest:

1. The viewer's pick in the currency switcher.
2. The board's own currency.
3. Each chart's **Show amounts in**.
4. The workspace currency.

## When a rate is missing

If an amount is in a currency that has no rate yet, Askboard can't convert it, so it leaves that amount empty rather than show a wrong number. The note under the chart says which currencies had no rate, for example "No rate for GBP, so those amounts are empty." On a board, the tile's footer shows the same warning. Add a rate for that currency and the amounts appear on the next refresh.

A rate only applies from its own date, so in **Each row's month** mode give each currency a rate on or before the first day of your data. Rows dated before a currency's first rate use the earliest rate there is.

```cards
[General and regional](/docs/workspace-settings): The workspace currency and number format.
[Metrics, columns and settings](/docs/dataset-editor): Tag money columns on a dataset.
[Build a chart](/docs/charts): The chart editor and its Customize tab.
[Boards](/docs/dashboards): Build a board and set its currency.
```
