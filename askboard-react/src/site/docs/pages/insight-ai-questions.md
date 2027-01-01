---
title: 'Ask AI: example questions and answers'
navTitle: 'Example questions and answers'
description: 'Sample questions about an invented retail orders dataset, the kind of answer Ask AI gives to each, and how to steer it when an answer is nearly but not quite right.'
group: 'Ask AI'
order: 3
updated: '2026-12-26'
---

Use this page to see how to phrase a question and what you'll get back. The questions are samples written for an invented company. We describe the answers rather than quote them, because your data, your model and the day you ask all change the exact words and figures.

## About these examples

Imagine a workspace called "Juniper Market" that holds a single dataset, Orders. Each row is one order line. Among its columns are order_date, region, channel (Online, Retail or Partner), customer_segment, product, category, revenue, profit and a returned flag. Both the table and its columns have descriptions in the Data glossary, so the assistant knows revenue is in US dollars and that each row is a single line rather than a whole order.

Each question below comes with the usual answer, the typical line shown under it, and the thing to keep an eye on.

## Totals and margins

### Across every order, how much revenue and profit did we make, and what's the overall margin?

**What comes back:** a sentence or two giving total revenue, total profit and the margin in percent.

**Under the answer:** **Sources and steps** followed by 1 query, 1 row and 1 source, since the whole question boils down to one total.

**Watch for:** rounding. A model will sometimes chop a percentage off rather than round it. If you're going to publish the figure, ask for extra decimals, or calculate it yourself from the totals in **Sources and steps**.

### Which region earned the most revenue, and what margin did it make?

**What comes back:** the top region with its revenue and margin, often followed by the remaining regions for comparison.

**Under the answer:** a single query returning one row per region, so the row count equals your number of regions.

**Watch for:** the revenue column it picked, if your dataset has several (for example gross and net). The query is shown in the step under **Sources and steps**.

## Rankings

### Name the top 5 products by revenue.

**What comes back:** five products as a numbered list, biggest first, each with its revenue.

**Under the answer:** a single query returning five rows.

**Watch for:** ties, and the time span. If the question has no period, the ranking runs over all the data. Say "this year" or "in 2026" if you want just part of it.

## Comparisons and follow-ups

### Compare revenue and margin for the Online, Retail and Partner channels.

**What comes back:** the three channels side by side. A frequent mistake at this point is giving profit as an amount of money when you asked for margin as a percentage.

**Under the answer:** a single query returning three rows.

**Watch for:** whether you got the measure you asked for. If you see profit instead of margin, there's no need to start over: send the follow-up below.

### Now show me each channel's margin as a percentage.

**What comes back:** the margin for every channel, often with the sum shown (profit divided by revenue).

**Under the answer:** often no **Sources and steps** at all. That's expected here, because the assistant is using figures already in the chat and has no need to read the data again.

**Watch for:** rounding, as before. Notice that you didn't need to restate the channels or the figures: the chat keeps them in memory.

> [!TIP]
> If an answer is nearly right, tell the assistant what's missing rather than asking again from the start: "in percent", "2026 only", "sort descending".

## Shares, filters and counts

### What percentage of revenue do Enterprise customers account for?

**What comes back:** the percentage, plus the Enterprise total and the grand total it was worked out from.

**Under the answer:** often two queries: one for the segment, one for all the data.

**Watch for:** your wording. Suppose the column is customer_segment with the values Consumer, Small Business and Enterprise. Then "Enterprise customers" will match, but "big accounts" might not.

### How much revenue did Europe bring in during September 2026?

**What comes back:** one number for that region and that month.

**Under the answer:** a single query. Before it runs, the assistant may look up which values the region column actually holds, so that it filters on "Europe" as stored and not on "EU".

**Watch for:** which date column is used. When your data has both an order date and a ship date, say which one you mean.

### How many order lines came back as returns, and what percentage of all lines is that?

**What comes back:** the number of returned lines, their share of all lines, and now and then the number that weren't returned.

**Under the answer:** a single query returning a row or two.

**Watch for:** whether rows are lines or orders. In this dataset the description says each row is an order line, so the assistant counts lines.

## Charts

### Draw a bar chart of revenue per product category.

**What comes back:** a brief answer naming the strongest and weakest categories, with a bar chart beneath the text.

**Under the answer:** a single query. The chart is drawn from the same rows as the figures.

**Watch for:** the chart isn't saved. To keep it, ask the assistant to propose it, then choose **Save chart** on the card that appears.

### Plot 2026 revenue month by month as a line chart.

**What comes back:** the total for the year, the best month and a line chart, at times with a small table of months above it.

**Under the answer:** one or two queries, returning a row for each month.

**Watch for:** a year still in progress. A good answer points out that the data ends partway through the year. If it doesn't, ask which months the chart covers.

## When an answer is wrong

Answers that come from a query use your own data, and the figures are usually correct. Most errors happen when the assistant replies without querying at all. A tell-tale case: you ask about a recent month and are told it only has data for an earlier period, there's no **Sources and steps** under the reply, and the usage line shows just one model call. In that case it replied from the workspace summary it received at the start of the chat, and never ran a query.

### Signs and fixes

- If an answer has no **Sources and steps**, it didn't read any data. For a follow-up built on figures already in the chat, that's normal. For a fresh question, treat the answer as a guess.
- Tell it to check, for example "Query the data for that" or "Look it up: which is the most recent order month?"
- Try a more capable model, or set **How answers are produced** to **Plan first** (see [Set up Ask AI](/docs/insight-ai-setup#how-answers-are-produced)).
- In the Data glossary, write a description for each date column that states the period it covers.
- For anything you publish, do the rounding yourself, because models often truncate decimals instead of rounding them.

## Question patterns that work

| Goal              | Example wording                                                |
| ----------------- | -------------------------------------------------------------- |
| A total           | How much revenue did we make in 2026?                          |
| A ranking         | List this year's 5 best-selling products by units.             |
| A comparison      | Online versus Retail: which does better on revenue and margin? |
| A share           | What percentage of revenue is from Enterprise customers?       |
| A filtered number | How much revenue came from Europe in September 2026?           |
| A trend           | How has revenue moved month to month over the past 6 months?   |
| A chart           | Draw a bar chart of revenue per category.                      |
| A follow-up       | Split by channel. Just Europe. Show it as a percentage.        |

A good question names four things: what to measure (revenue, units, orders), how to break it down (by region, by month), the time period, and either how many results you want or the sort order. Stick to your data's own vocabulary: with a column called customer_segment, say "segment", not "tier".

## What it can't answer

- Questions your data can't answer. It can show you that revenue dropped in March, but not the reasons customers spent less.
- Data you don't have access to. It reads through your permissions and your row and column rules, so two people may get different answers and both be right.
- Data that lives in a different workspace, or in a file that was never uploaded. A file you attach is read alongside the question; it isn't joined to your data.

```cards
[Ask questions with Ask AI](/docs/insight-ai): A tour of the chat page.
[Teach Ask AI your data](/docs/data-context): Less guessing, better answers.
```
