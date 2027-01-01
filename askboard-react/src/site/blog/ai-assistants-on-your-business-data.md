---
title: "Letting Claude or ChatGPT query your business data, without handing over the keys"
description: "The Model Context Protocol lets AI clients use tools such as your BI workspace. What MCP is, what can go wrong, and the controls that keep an AI client inside the right limits."
tags: ["AI", "MCP"]
date: "2026-11-18"
updated: "2026-12-26"
published: true
---

People already ask Claude, ChatGPT and Gemini about their work. The obvious next step is to let those assistants look at the company's numbers directly. The Model Context Protocol (MCP) makes that easy. Doing it safely takes a little more thought.

## What MCP is

MCP is an open standard for connecting AI clients to tools. A service such as a BI workspace runs an MCP server that lists the tools it offers, for example "run a query on a dataset" or "create a chart". The AI client reads that list and calls the tools when a question needs them.

The client stays the same; the server decides what is possible.

## What can go wrong

**Shared credentials.** The quickest set-up gives the AI client a database password. Now every question runs with that account's full access, whoever is asking.

**Too many tools.** If the server offers "delete dashboard" and "email this report to anyone", an AI that misreads a request can do real damage.

**No record.** When something changes, you need to know whether a person or an AI did it, and on whose behalf.

## The controls that matter

**Connect as a person, not as a system.** Each member should connect their own AI client, by signing in or with a personal API key. The client then has exactly that member's rights, including their row and column rules, and nobody else's.

**Choose the toolsets.** An admin should decide which groups of tools AI clients may use at all, and the highest access level: read, write or admin.

**Keep a person in the loop for risky steps.** Deleting something, publishing a dashboard, or sending data to other people should wait for a human to approve it.

**Keep a kill switch.** One switch that stops every AI connection at once is worth having before you need it.

**Log everything.** Every tool call should be recorded with the member, the client and what changed.

## How it looks in Askboard

Askboard has a built-in MCP server that works with Claude, Claude Code, ChatGPT, Gemini and Gemini CLI. AI connectors start switched off. An admin turns them on and sets the policy once: which of the toolsets are allowed, the highest access level, and which actions need approval. Browser clients sign in; command-line tools use a personal API key. Every AI action shows up in the AI log, and changes can be undone where that makes sense.

## A safe first week

1. Turn connectors on with the Read access level and the core toolset.
2. Let a few people connect and ask real questions.
3. Look at the AI log together at the end of the week.
4. Only then allow creating charts, and keep approvals on for anything that reaches other people.

Start with [AI connectors: how they work](/docs/ai-connectors).
