---
title: 'Ask questions with Ask AI'
navTitle: 'Ask questions'
description: 'Ask about your data in everyday words. Ask AI picks a dataset, runs the query and replies with the figures, adds a chart when you want one, and shows the steps it took.'
group: 'Ask AI'
order: 2
updated: '2026-12-26'
---

Brief Ask AI as you would a colleague who already knows your data. For each answer it chooses a dataset, queries it under your permissions and keeps a log of its steps, so you can check the result before you rely on it.

## Ask a question

```steps
## Open Ask AI
Pick **Ask AI** from the sidebar. An empty chat greets you with **What would you like to know?** and four suggested questions you can start from.

## Type your question
Write your question in **Ask about your data...** and press Enter or choose **Send**. Use Shift+Enter for a line break. A question can be up to 4,000 characters long. Choosing a suggested question sends it word for word.
```

As the answer is produced, each step shows up while it runs, followed by **Thinking...** and then the text as it streams in. The stop button takes the place of **Send**; choose it to halt the answer, which is then marked **Stopped.**

An **Ask AI isn't set up yet** message means nobody has set up Ask AI for your workspace. An admin can do that by following [Set up Ask AI](/docs/insight-ai-setup).

> [!NOTE]
> Spoken questions aren't supported yet, so type your question.

## Read the answer

Under an answer you might find:

- **Sources and steps**: a one-line summary, for example "1 query, 4 rows from 1 source", shown on any answer that read data. Open it to see the steps (covered in the next section).
- A usage line, for example "11,625 tokens · 2 model calls". It tells you how much of your AI provider's capacity went into the answer, and how much was served from cache.
- **Unfiltered query**: the answer relied on raw SQL, which isn't limited by row-level security. More in [Raw SQL access](/docs/insight-ai-setup#raw-sql-access) on the setup page.
- **Stopped at the step limit**: the assistant ran out of steps before it was done. Be careful with this answer, and try asking something narrower.

When something fails, a card explains what happened, and most such cards offer **Try again**. "The AI provider is limiting requests from this workspace." tells you your provider's limit was hit; "This answer took too long and was stopped." means the answer ran past its time limit.

## Check how it got there

Every step that read data is listed under **Sources and steps**. For each one you see the dataset or source it used, the number of rows returned and, if the assistant wrote its own SQL, the exact statement it ran, with a button to copy it. A step may also have a tag:

- **Verified answer**: instead of writing a query, the step used a verified answer your team saved.
- **Row-level security**: row rules were in force for this step.
- **Not filtered**: the step ran raw SQL, so no row rules were applied.

> [!TIP]
> Look at **Sources and steps** before you copy a figure into a report. If the dataset, column or time range is wrong, say so and the assistant will have another go.

## Ask for a chart

To get a chart, ask for one in your question, for example "Plot revenue per product category as bars" or "Give me orders per month as a line chart". Ask AI draws the chart in the answer using exactly the rows behind the numbers. It isn't saved anywhere. To keep it, ask the assistant to propose it as a chart; a **Proposed chart** card then appears with a **Save chart** button.

## Follow up and correct

Each chat keeps track of the conversation so far, which means follow-ups can be brief: "split that by channel", "just Europe", "what about the previous year?". When you correct the assistant, spell it out: "use order_date rather than the month column", or "margin is profit divided by revenue".

Now and then the assistant needs you to decide something before it carries on, for example which of two date columns you meant. It asks a short question with up to four options. Choose one, or type a different answer in the box underneath.

## Choose the data for a chat

In a chat you started, two controls sit at the top:

- **All sources**: sets what the chat can draw on. Pick a single source to keep the assistant to that source and the datasets built from it. Your access stays exactly the same whichever scope you pick.
- **Knows**: a button labelled something like **Knows 12 tables**, or **Knows nothing yet**. It opens **What this chat already knows**, which shows how many tables are described and how many columns, datasets and verified answers the chat was given when it began, broken down by source. Every description you add means less guessing for the assistant.

## Attach files

Use the paper clip (**Attach files**) to add files to a question. You might attach a screenshot of a report you want to check the numbers against, or a list of product codes to look up. Each file uploads the moment you choose it, and **Send** holds off until uploads finish. One question can carry up to 5 files.

| Kind                | Formats                                                             | Limit per file                                                                |
| ------------------- | ------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| Images              | PNG, JPEG, GIF, WebP                                                | 5 MB                                                                          |
| Text and data files | CSV, TSV, TXT, Markdown, JSON, NDJSON or JSONL, SQL, log, YAML, XML | 10 MB. Only the first 12,000 characters of a text file are read.              |
| Spreadsheets        | XLSX, XLS                                                           | 10 MB. Every sheet is read as CSV text and cut at the same 12,000 characters. |

If you upload a file and never send the question, the file is deleted after 24 hours.

> [!NOTE]
> The assistant reads an attached file as part of what you asked. The file isn't linked to your database, so it can't be queried like a table. If you need to query a file, add it as a connection instead, as shown in [Upload a file](/docs/upload-a-file).

## Your conversations

The list on the left holds your chats, most recent at the top. On a phone, open it with the conversations button. Hover over a chat to rename it (pencil) or delete it (bin). **New chat** opens a clean conversation that has no memory of your other chats.

Each chat takes up to 60 questions. Beyond that it shows "This chat is long. Start a new chat to keep answers fast."

## Share a conversation

In a chat you started, choose **Share** at the top. Everyone in the workspace who can use Ask AI can then read it, and its link is copied for you. The button changes to **Make private**. Others can see who shared the chat, but only you can ask questions in it.

Sharing never shows anyone more than their own access permits. If a reader has different row or column rules from yours on the data behind an answer, the answer is replaced with "This answer used data you can't see the same way." and its charts are redrawn under that reader's rules.

## When Ask AI makes things

If you ask, Ask AI can create charts and datasets, propose boards, and set up alerts and digests. It always works within your permissions, and:

- **Straight away, by default**: new charts and datasets are created immediately, with you as the owner. Admins can switch this so that every change waits for approval.
- **Approval**: these wait for you: adding or publishing a board, sending a digest or alert to anyone other than you, and changing something that a digest sends to other people. The chat shows **Waiting for your approval** with a countdown and a **Review and approve** button.
- **Undo**: whenever the assistant changes something, the chat says what it did and offers **Open** plus an undo button.

Proposals arrive as cards: **Proposed chart** (with **Save chart**), **Proposed dataset** (with **Create dataset**) and **Proposed board** (with **Add board**, which always asks for your approval). More in [Approvals, undo and the AI log](/docs/ai-approvals).

## Write questions that get good answers

| Vague          | Better                                                                              | What makes it better                                      |
| -------------- | ----------------------------------------------------------------------------------- | --------------------------------------------------------- |
| Sales?         | How much revenue did we make last month, and was it up or down on the month before? | It has a measure, a period and something to compare with. |
| Best sellers   | List the 5 products with the highest unit sales so far this year.                   | It gives a count, a ranking measure and a time span.      |
| Europe numbers | Plot Europe's revenue for each month of 2026 as a line chart.                       | It names the filter and the kind of chart.                |
| Profit?        | Show profit margin for each category, sorted from highest to lowest.                | It spells out the calculation and the sort order.         |

[Example questions and answers](/docs/insight-ai-questions) has more question patterns and shows what each one returns.

```cards
[Example questions and answers](/docs/insight-ai-questions): What to ask and what you get back.
[Teach Ask AI your data](/docs/data-context): The change that does most for answer quality.
```
