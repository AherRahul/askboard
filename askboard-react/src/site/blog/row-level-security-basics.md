---
title: "Row-level security, explained without the jargon"
description: "Row-level security lets one dashboard show each person only their own rows. What it is, how it differs from column rules and permissions, and the mistakes to avoid."
tags: ["Security", "Row-level security"]
date: "2026-11-18"
updated: "2026-12-26"
published: true
---

Imagine one sales dashboard for the whole company. The Europe team should see European deals, the India team Indian ones, and the head of sales everything. Without row-level security you would build three copies of the dashboard and keep them in step forever. With it you build one.

## The idea in one sentence

Row-level security (RLS) adds a filter to every query a person runs, based on who they are, so the same chart shows different rows to different people.

A rule usually has two parts: a condition, such as `region = 'Europe'`, and the people it covers, usually a role such as "Europe sales". When someone in that role opens a chart, the condition is added to the query before it reaches the database.

## Row rules, column rules and permissions

These three are often mixed up:

- **Permissions** decide which things a person can open: this dashboard, that dataset.
- **Row rules** decide which rows they see inside the things they can open.
- **Column rules** hide whole columns, such as salary or a customer's phone number, from roles that shouldn't see them.

You usually need all three. Permissions without row rules give a regional manager every region's numbers. Row rules without column rules can still expose a sensitive field.

## Where RLS has to apply

A rule is only as good as the places it reaches. Check that yours applies to:

- every chart and dashboard tile, including filter drop-downs (a list of customer names is data too);
- downloads and scheduled reports;
- public links and embedded dashboards, which run as some role;
- AI answers, whether from a built-in assistant or an AI client connected over MCP;
- raw SQL. If a covered person can open a SQL editor on the same connection, the rule can be bypassed with one query.

In Askboard, rules are added to every query that reads a dataset, and someone a row rule covers can't query that connection directly in the SQL editor or the Python editor unless their role allows it.

## Mistakes to avoid

**Failing open.** If a rule breaks, for example because the column it uses was renamed, what happens? A safe system shows no rows. An unsafe one shows all of them. Ask which one you have.

**Rules on the wrong layer.** A rule on one dashboard protects that dashboard. A rule on the dataset protects everything built on it.

**Nobody knows who is covered.** Keep the list of roles each rule applies to short, and check it when people change teams.

## Getting started

Start with one dataset and one rule. Pick a person in the covered role, open the dashboard as they would see it, and compare it with your own view. Once that works, add the next rule.

The details are in [Access rules](/docs/row-and-column-security).
