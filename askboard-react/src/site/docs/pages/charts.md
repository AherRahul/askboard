---
title: 'Build a chart'
navTitle: 'Charts'
description: 'Each chart answers a single question using a single dataset. Choose a type, drop columns into its slots, style it and save it for use on boards.'
group: 'Charts and boards'
order: 1
updated: '2026-12-26'
---

All charts are built in one editor with three panes. The left pane lists the dataset's columns, the middle pane holds the chart's settings, and the right pane shows a live preview. The preview redraws as you work, so you can see each change straight away.

## Create a chart

```steps
## Pick a chart type
In the sidebar choose **Charts**, then **Create Chart**. The **Choose Visualization** window opens. Look through **All charts**, the **Featured** types or a single category (**Evolution** covers change over time, **Part of a Whole** covers shares), or search with **Search visualization types...**. Pick a card and choose **Select** (or double-click the card).

## Pick the data
Select a dataset in **Chart source**; that's what the chart will read. Its columns appear under **Columns**, each with a small icon that tells you whether it holds text, a number, a date or a yes/no value.

## Place the columns
On the **Data** tab, drag each column into a slot, or pick one from a list with **Add dimension** or **Add metric** below the slot. Once every required slot has a column, the preview runs. If the columns can't make this type of chart, say a text column in a slot that needs numbers, or the rows your filters return hold no numbers to plot, the preview says so and why, rather than drawing an empty chart. Saved charts on a board show the same message.

## Name and save
The name at the top starts as Untitled plus the type, for example Untitled Bar. Click it, type a better name and choose **Save** to keep the chart.
```

> [!TIP]
> Can't decide on a type? Start with any of them. You can open **Visualization type** later and pick another; the columns you placed move to the matching slots of the new type. [Chart types](/docs/chart-types) describes the purpose of every type.

## The chart editor

- **Chart source**: the dataset the chart reads. If you switch to another dataset, slots whose columns exist there keep them and the rest are emptied.
- **Visualization type**: change the type whenever you like. Dimensions move to the new type's dimension slots and measures to its measure slots; anything that doesn't fit is dropped.
- **Data** and **Customize**: the two tabs in the middle. **Data** says what the chart shows; **Customize** says how it looks.
- **Show query**: opens the SQL the chart runs, so you can check exactly what is being counted, and copy it.
- **Checks**: a button in the header says how many problems stop the chart from being saved, such as "2 to fix", or **Ready to save** when there are none. Choose a problem in its list and the editor scrolls to the slot it's about.
- **The preview**: above the chart you can download its data, open it larger with **Maximize preview**, or copy a link to a saved chart. The footer says whether the numbers are live or cached, with **Refresh** to run the chart again.
- **Undo** and **Redo**: step backwards and forwards through your changes, up to 50 steps.

## Map your data

Each chart type has its own slots. Most charts use these three:

- **X Axis**: what runs along the bottom, categories or dates, such as region, product or order date.
- **Y Metrics**: the numbers to show. Each one is aggregated, as a sum unless you pick another from its menu: **AVG**, **COUNT**, **COUNT DISTINCT**, **MIN**, **MAX**, **FIRST** or **LAST**. Metrics already saved on the dataset are offered here too.
- **Series**: an extra column that splits each bar or line into groups, such as region, so you can compare them side by side or stacked.

When you place a date column on a dimension slot, a **Time grain** section appears so you can group it by **Day**, **Month** or **Year**.

### Calculated columns

Choose **f(x)** next to **Columns** to open **Create Calculated Field**. Give it a **Field name**, pick its **Data type** and write a **Formula** that refers to columns in square brackets, such as `[price] * [quantity]`. Then choose **Add Field**.

A calculated field normally belongs to this chart only. Tick **Save on the dataset** to make it available to every chart on the dataset; that needs a role that can change datasets. For a measure everyone should share, you can also define a metric on the dataset itself.

### Filters and comparisons

In the **Filters** section, select **Add filter** and choose a column to cut the data down, say to a single region or to the **Last 90 days**. Text, number, yes/no and date columns each get the right kind of filter.

The **Compare to** section is visible, but comparing with an earlier period isn't available yet in Askboard.

> [!NOTE]
> A chart's own filters are always in force. On a board, the board's filters are added to them and narrow the chart even more for each viewer.

## Customize the look

The **Customize** tab is where you set how a chart looks. Every type has **General settings** for a title and subtitle. Depending on the type you'll also find:

- axis titles, a log scale, label rotation and fixed minimum and maximum values;
- the number format: **Number**, **Currency**, **Percent** or **Compact**;
- the legend position, gridlines, tooltips and data labels;
- colours for each series;
- sorting and a **Top N** limit;
- for lines, an **Average line**, a **Trend line**, highlights for the latest point or the lowest and highest points, and reference lines.

Moving averages, forecasts, confidence bands and conditional colours aren't available yet. Each of the other chart types has settings of its own as well, such as the camera and depth of the 3D charts or the hexagon size of a Hexbin; [Chart types](/docs/chart-types) describes every type.

## Save and reuse

A saved chart can sit on as many boards as you like. The header shows how often it's used (for example "Used 2 times"), and a change you save to the chart shows up everywhere it appears. To place it straight away, choose **Add to board**, pick one of your recently changed boards and choose **Save and add**.

The **Charts** page lists every chart as a card or in a list. A card shows the chart's dataset, type, **Mode** (how fresh its numbers are) and when it was last changed, plus whether any board or alert uses it. Its buttons let you add it to your favourites, edit it, duplicate it to try a variation, see **Where it's used**, or delete it.

```cards
[Chart types reference](/docs/chart-types): Every chart type, what it's good for and which slots it needs.
[Build and use boards](/docs/dashboards): Put charts on one page and add filters that narrow them together.
```
