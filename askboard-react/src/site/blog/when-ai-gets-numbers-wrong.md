---
title: "When an AI answer gets your numbers wrong, and how to stop it"
description: "An AI assistant can write correct SQL and still give the wrong answer. Most of the time the cause is missing context, not a bad model. Here is how to spot it and fix it."
tags: ["AI", "Data quality"]
date: "2026-12-15"
updated: "2026-12-26"
published: true
---

Ask an AI assistant "what was revenue last month?" and you will usually get a confident number. Sometimes that number is wrong, and nothing on the screen tells you so. The SQL runs, the chart draws, and the mistake only surfaces when someone in finance holds up a different figure in a meeting.

In our experience the model is rarely the problem. The problem is that the question carries meaning your tables don't.

## Where the wrong answers come from

**Ambiguous columns.** A table with `amount`, `net_amount` and `amount_inr` invites a guess. The assistant picks one, and it may not be the one your finance team means by "revenue".

**Rules that live in people's heads.** "Revenue excludes refunded orders and test accounts" is obvious to everyone on the team and invisible to anyone reading the schema.

**Time that isn't what it looks like.** Is "last month" the calendar month or the last thirty days? Are dates stored in UTC while the business reports in local time? Each choice moves the number.

**Several tables that look alike.** `orders`, `orders_v2` and `orders_clean` may all exist. Only one of them is trusted.

## Make every answer checkable

The first fix isn't about accuracy at all: it is about being able to tell. An answer you can't inspect is an answer you have to trust. In Askboard, Ask AI shows the datasets it read and the SQL it ran next to every answer, so a reviewer can see in seconds that it summed `amount` instead of `net_amount`.

Make it a habit: for any number that will be repeated in a meeting, open the query once.

## Give the assistant the context it is missing

**Describe the columns that matter.** One sentence per important column is enough: "net_amount: order value after discounts and refunds, in rupees. Use this for revenue." The assistant reads these descriptions before it writes SQL.

**Save verified answers for the questions people ask every week.** When you have the right SQL for "monthly revenue", save it with the question. The next time someone asks something close, the assistant starts from the query your team already checked instead of writing a new one.

**Hide the tables nobody should use.** If `orders_v2` is a leftover, don't make it part of a dataset. Fewer look-alike choices mean fewer wrong guesses.

## Catch the drift

Context goes stale. A new column appears, a rule changes, a table is rebuilt. Two cheap habits keep you ahead of it:

1. When an answer is wrong, fix the cause, not just the answer: correct the description or the verified query, so the same question is right next time.
2. Put the key numbers on a dashboard with an alert. If the AI's answer and the dashboard disagree, someone notices on the same day.

AI doesn't remove the need for clear definitions. It makes them pay off, because every description you write is read on every question anyone asks.

Read more in [Teach Ask AI your data](/docs/data-context).
