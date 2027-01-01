---
title: "Your first KPI dashboard on top of a SQL database"
description: "From a database connection to a dashboard people open every morning: choosing the KPIs, writing the queries, building the charts and keeping the numbers trusted."
tags: ["Dashboards", "SQL"]
date: "2026-11-18"
updated: "2026-11-18"
published: true
---

A good KPI dashboard answers one question at a glance: are we on track? A bad one shows forty charts and answers nothing. This guide walks from a SQL database to a dashboard that gets opened every morning.

## 1. Pick four numbers

Before any SQL, write down the four numbers the team argues about most. For an online store that might be revenue, orders, average order value and return rate. For a support desk: tickets, first reply time, replies within target and satisfaction.

Four is not a rule, but it forces a choice. Everything else on the dashboard exists to explain these four.

## 2. Connect with a read-only user

Create a database user that can only read the tables you need, and connect with it. A dashboard never needs to write, and a read-only user means a mistake in a query can't change your data.

## 3. Write one query per subject, not per chart

Start in a SQL editor and write the query that returns the rows behind your KPIs, at the level of detail you need: one row per order, per ticket, per deal. Check the totals against a number you already trust.

Then save that query as a **dataset**. Every chart on the dashboard is built from datasets, so the definition of "revenue" lives in one place. Add the calculations people repeat, such as average order value or return rate, as **metrics** on the dataset rather than in each chart.

## 4. Build the charts

- **KPI cards** for the four numbers, each compared with the previous period.
- **One trend line** for the most important number over time.
- **Two or three breakdowns** that explain movements: by region, by channel, by product.
- **One table** of the rows people act on, such as the largest open deals.

Choose the simplest chart that answers each question. A bar chart beats a pie chart once there are more than four slices.

## 5. Add filters that apply to everything

Filters for date range and the one or two dimensions people slice by, such as region or channel, let one dashboard replace a dozen copies. Make sure each filter narrows every chart on the page.

## 6. Share it, and make it come to people

Share the dashboard with the team, and schedule it as a report so it arrives in their inbox or Slack each Monday. Add an alert on the KPI that matters most, so a bad day is noticed on the day.

## 7. Keep it trusted

Put a short description on each dataset and its main columns. When someone asks "where does this number come from?", the answer should be one click away. If two dashboards disagree, fix the dataset, not the chart.

You can see the result of these steps in our [live examples](/examples), and follow along in the [quickstart](/docs/quickstart).
