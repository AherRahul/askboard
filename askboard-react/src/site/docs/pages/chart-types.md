---
title: 'Chart types reference'
navTitle: 'Chart types'
description: 'All 35 Askboard chart types, sorted into nine groups. Pick the one that fits your question and check which slots it needs filled.'
group: 'Charts and boards'
order: 2
updated: '2026-12-26'
---

Start from the question you're asking. Is it about how something changed over time, how values are spread, how two measures relate, how a total splits into parts, or where something happens? Each group below gathers the types that answer one kind of question.

In the **Choose Visualization** window the same nine groups are listed on the left, after **All charts** (all 35) and **Featured** (nine popular types). You can switch a chart to another type at any time in the editor without losing the columns you placed. How to fill the slots is covered in [Build a chart](/docs/charts).

> [!NOTE]
> All 35 types are drawn as charts. Pie (3D) and Bar (3D) are drawn with depth on a flat page, so they print and export like any other chart, and the Pivot cube shows one value per face: turn it with the tabs above it or by clicking its side. The Bubble, Density and Flow maps place rows by latitude and longitude on the world map and zoom to where your points are; rows without usable coordinates are counted in a note under the map.

In the tables, **Required** slots must have a column before the chart can run; **Optional** slots can stay empty.

## Evolution

For tracking a number through days, months or other periods.

| Type             | Use it for                                                                                                                | Required                                  | Optional |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------- | -------- |
| Line             | Following how a measure changes over time, with optional average and trend lines.                                         | X Axis, Y Metrics                         | Series   |
| Slope            | Two periods for many items: who went up, who went down and who overtook whom.                                             | X Axis (the periods), Y Metrics           | Series   |
| Bump             | Ranking over time, when the order matters more than the exact numbers.                                                    | X Axis (the time), Y Metrics              | Series   |
| Stream           | How a mix shifts over time, drawn around a floating centre line instead of from zero.                                     | X Axis (the time), Y Metrics              | Series   |
| Control chart    | Telling ordinary ups and downs apart from a real change, using the mean and limits three standard deviations either side. | X Axis (the time), Y Metrics (one number) | Series   |
| Calendar heatmap | Daily values laid out like a calendar, to spot quiet days and weekly patterns. The date is always grouped by day.         | Date, Daily Value                         | None     |
| Cohort retention | The retention triangle: how many people from each starting group came back in later periods.                              | Cohort, Periods Since (a number), Value   | None     |

## Distribution

For how values are spread, not just their total.

| Type      | Use it for                                                                                      | Required                    | Optional |
| --------- | ----------------------------------------------------------------------------------------------- | --------------------------- | -------- |
| Ridgeline | Laying the distributions of many categories side by side on one scale, to compare their shapes. | Category, Values (a number) | None     |
| Beeswarm  | Showing every single value as a dot, placed so that no dot hides another.                       | Values (a number)           | Category |

## Correlation

For how two or more measures relate.

| Type                 | Use it for                                                                                                           | Required                              | Optional                          |
| -------------------- | -------------------------------------------------------------------------------------------------------------------- | ------------------------------------- | --------------------------------- |
| Scatter              | Two measures plotted against each other, split into quadrants that separate leaders from laggards.                   | X Axis, Y Axis (numbers)              | Each Point, Point Size, Colour By |
| Bubble               | Like Scatter, except that a third measure, such as revenue or headcount, sets how big each bubble is.                | X Axis, Y Axis, Bubble Size (numbers) | Each Point, Colour By             |
| Hexbin               | A scatter that stays readable with tens of thousands of points, by shading hexagons by how many points fall in them. | X Axis, Y Axis (numbers)              | Point Size, Group By              |
| Parallel coordinates | Comparing five to ten measures together to find the item with an unusual profile.                                    | Y Metrics (at least two numbers)      | X Axis, Series                    |

With Scatter and Bubble, leave **Each Point** empty to draw one point per row, or pick a column, such as product, to draw one point per value with the measures added up.

## Flow

For stages in order, or things moving between groups.

| Type   | Use it for                                                               | Required                 | Optional |
| ------ | ------------------------------------------------------------------------ | ------------------------ | -------- |
| Funnel | Stages one after another, and how many drop out between each pair.       | Stages, One Measure Each | Stage    |
| Chord  | Two-way flows within one set of things, such as transfers between teams. | Source, Target, Value    | None     |

A Funnel works two ways: put one measure per stage in **Stages, One Measure Each** (the order you add them is the order of the stages), or put one measure there and pick a **Stage** column, whose values become the stages, largest first.

## KPI

For a single figure people should read at a glance.

| Type       | Use it for                                                                           | Required | Optional                                                |
| ---------- | ------------------------------------------------------------------------------------ | -------- | ------------------------------------------------------- |
| Big Number | A single headline figure, plus its trend, a comparison and progress toward a target. | Metric   | Trend Dimension, Secondary Comparison, Freshness Column |
| Gauge      | One number on a dial, measured against its target.                                   | Value    | Target                                                  |
| Bullet     | Each category's actual compared with its target, all on the same scale.              | Value    | Category, Target                                        |

Gauge and Bullet show the **Target** slot once **Value** is filled. Without a target column, enter a fixed target number in **Customize**.

## Map

For where something happens.

| Type        | Use it for                                                                                                      | Required                                                     | Optional   |
| ----------- | --------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------ | ---------- |
| Filled map  | Shading countries, or the states and union territories of India, by a value.                                    | Region (country name or code), Value                         | None       |
| Bubble map  | A circle at each place, sized by a value: stores, customers, incidents.                                         | Latitude, Longitude                                          | Size, Name |
| Density map | A glow showing where points cluster, burning brighter where they are denser (or heavier).                       | Latitude, Longitude                                          | Weight     |
| Flow map    | Lines running from each starting point to its end point, thicker where more moves: shipments, trips, transfers. | From: Latitude, From: Longitude, To: Latitude, To: Longitude | Value      |

A Filled map accepts names such as "Maharashtra" or "Germany" and codes such as "MH" or "DE". You choose the map in **Customize**, under **Boundaries**. Any name missing from the chosen map is listed below the chart rather than silently ignored.

## Part of a Whole

For splitting a total into its shares.

| Type           | Use it for                                                                                                         | Required             | Optional                  |
| -------------- | ------------------------------------------------------------------------------------------------------------------ | -------------------- | ------------------------- |
| Pie            | Shares of a total as a pie, donut or rose, with small slices folded into Other.                                    | Category, Value      | Hierarchy, Small Multiple |
| Pie (3D)       | The same shares as an extruded 3D pie or donut.                                                                    | Category, Value      | Hierarchy, Small Multiple |
| Waterfall      | How a starting value turns into a final total, one rise or fall at a time.                                         | Category, Value      | None                      |
| Waffle         | Shares shown on a grid of 100 squares that a reader can count.                                                     | Category, Value      | None                      |
| Circle packing | Groups inside groups, drawn as circles within circles and sized by value.                                          | Group, Value         | Parent / Level 2          |
| Marimekko      | Size and mix at once: each column's width is its share of the total, and its height is split by the mix inside it. | Columns, Rows, Value | None                      |

## Ranking

For putting categories side by side.

| Type     | Use it for                                                                                                     | Required          | Optional |
| -------- | -------------------------------------------------------------------------------------------------------------- | ----------------- | -------- |
| Bar      | Comparing categories with grouped, stacked or 100% stacked bars, upright or horizontal.                        | X Axis, Y Metrics | Series   |
| Bar (3D) | A field of 3D bars, one per category, with each series placed as a row in depth.                               | X Axis, Y Metrics | Series   |
| Dot plot | Ranking many categories by the position of a dot instead of the length of a bar, with up to three values each. | X Axis, Y Metrics | Series   |
| Tornado  | How far, and which way, each driver moves a result, biggest first; two values run back to back.                | Driver, Value     | None     |

## Other

For exact figures in rows and columns.

| Type       | Use it for                                                                        | Required                                                           | Optional       |
| ---------- | --------------------------------------------------------------------------------- | ------------------------------------------------------------------ | -------------- |
| Table      | A grid you can sort and search, either summed up by dimensions or as raw records. | Dimensions or Metrics (Aggregate mode), Columns (Raw records mode) | Detail Columns |
| Pivot      | Rows set against columns, with subtotals and totals.                              | Values                                                             | Rows, Columns  |
| Pivot cube | Pivot tables on the faces of a cube, one per value, that you turn by dragging.    | Values                                                             | Rows, Columns  |

A Table starts in **Aggregate** mode, which needs at least one dimension or metric. Switch **Query mode** to **Raw records** to list rows as they are, by picking columns.

```cards
[Build a chart](/docs/charts): Create a chart, place its columns and style it.
[Build and use boards](/docs/dashboards): Arrange your charts on a page with shared filters.
```
