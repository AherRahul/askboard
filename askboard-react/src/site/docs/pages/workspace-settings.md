---
title: 'Workspace settings: general and regional'
navTitle: 'General and regional'
description: 'How settings work, what lives in each section, and the General and regional page: plan, workspace name and address, timezone, fiscal year and currency.'
group: 'Workspace settings'
order: 1
updated: '2026-12-26'
---

Workspace settings affect every person in the workspace, and admins manage them in **Settings**. This page explains how settings behave in general, then walks through the **General & regional** section.

## Open and save settings

Select **Settings** in the sidebar. A list of sections runs down the left side, and each section is a page of its own. Viewing settings needs the **Read Organization Settings** permission; changing them needs **Manage Organization Settings**. Admins hold both. If you can only read, every value is visible to you but locked.

| Control            | What it does                                                                                                                          |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------- |
| Search settings... | Looks up a setting by its own name or by the name of its section. Pick a result to jump to that section with the setting highlighted. |
| Save changes       | Shows up in an **Unsaved changes** bar along the bottom as soon as you edit anything. It saves all your edits on that page together.  |
| Discard            | Also in that bar. It throws away the edits you haven't saved.                                                                         |

**Workspace features** works differently: its **Save** and **Discard** buttons are at the top of its card, not in a bar.

> [!NOTE]
> Leaving a page with edits still unsaved brings up a prompt first, so you can't lose them by mistake. The same prompt appears if you close or reload the browser tab.

## The settings sections

| Section                     | What you'll find                                                                                                                                                                                                | Guide                                                                |
| --------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| General & regional          | Plan details, workspace name and address, number format, timezone, fiscal year, the week's first day, and currency                                                                                              | This page                                                            |
| Currencies & exchange rates | The base currency, exchange rates (by hand, from a CSV file or a daily feed) and how they apply                                                                                                                 | [Currencies and exchange rates](/docs/currencies-and-exchange-rates) |
| Governance & guardrails     | Time and row limits for queries, the default data freshness, Python editor limits, and history retention                                                                                                        | [Governance and guardrails](/docs/settings-guardrails)               |
| Security & access           | Two-step sign-in, which domains invites may go to, email verification, passwords and sessions                                                                                                                   | [Security and access](/docs/settings-security)                       |
| Integrations                | Email, Slack, WhatsApp and AI services                                                                                                                                                                          | [Integrations](/docs/settings-integrations)                          |
| AI connectors (MCP)         | Command-line tools plus Claude, ChatGPT and Gemini                                                                                                                                                              | [Turn on and set the policy](/docs/mcp-setup)                        |
| Team chat                   | Chat on or off, direct and group messages, editing and deleting, @all limits, email and push defaults, how long messages are kept, default and archived channels, the chat encryption key, and 30 days of usage |                                                                      |
| Workspace features          | Turning parts of the product off for the whole workspace                                                                                                                                                        | [Workspace features](/docs/settings-features)                        |
| Appearance & branding       | Theme, accent colour, density, logo and the footer on digests                                                                                                                                                   | [Appearance and branding](/docs/settings-appearance)                 |
| Danger zone                 | Suspending or deleting the workspace                                                                                                                                                                            | [Danger zone and keys](/docs/settings-danger-zone)                   |

## Your plan and its limits

At the top of **General & regional** is a card about your plan and what comes next for it. Anyone who can open **Settings** can see it. Nobody can change the plan from here.

- New workspaces begin with a 14-day free trial, and the card gives the trial's end date. The trial has no limits.
- Under that, a tile per limit compares your usage with your plan: **Members** and **Custom roles**, then **Sources**, **Datasets**, **Charts** and **Boards**. Another four tiles (**Chat channels**, **Chat history**, **@all per day** and **Group message size**) hold your plan's limits for team chat. Where there's no cap, a tile reads something like 3 / no limit.
- A full limit turns its tile amber with the words **Limit reached**. From then on you can't add another of that thing unless you remove one or upgrade to a bigger plan. Nothing that already exists is taken away.
- If the trial or a paid period runs out with no plan, you get 7 days of grace in which the workspace still works. The card then carries a **Grace period** label and the date of the lock. After those days, the workspace stays locked until there's a plan. No data is deleted, and the workspace unlocks the moment a plan is active.
- During the trial and the grace days, the **Upgrade Plan** button at the foot of the sidebar takes you to the pricing page. On a paid plan, admins get the button when a limit is full.

When your plan comes with a support contact, the card lists it beneath the plan name. [Plans and limits](/docs/concepts#plans-and-limits) explains each stage in more detail.

## Workspace identity

The **Workspace details** card:

| Setting              | What it means                                                                                                                                                                                             |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Workspace name       | The workspace's name, as shown under your own name in the top right corner of each page. It's displayed here, but you can't edit it here.                                                                 |
| Workspace address    | Where your team goes to sign in, for example juniper-market followed by your installation's domain. It's fixed when the workspace is created, and each workspace has a different one. **Copy** copies it. |
| Number Format Locale | The style for writing numbers, for example English (United States) or English (India).                                                                                                                    |

If you need the name or the address changed, email the support address shown on the card. After an address change, the old address is never reused by another workspace, and anyone using its sign-in page is forwarded to the new one automatically.

## Regional, fiscal and currency standards

The **Region, time and money formats** card:

| Setting                 | What it decides                                                                                                                                                                                                                                 |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Primary Timezone        | The timezone used to work out date filters like Today and Last 7 days, identical for every person. New alerts, digests and automation schedules also start out in this timezone.                                                                |
| Fiscal Year Start Month | The month from which quarter and year groupings are counted, and filters like This quarter and This year.                                                                                                                                       |
| First Day of Week       | The day on which weekly groupings, and This week, begin.                                                                                                                                                                                        |
| Default Currency Format | Which currency appears when a number is displayed as money, unless a chart or board chooses a different one. Money columns tagged with a currency are converted into it ([Currencies and exchange rates](/docs/currencies-and-exchange-rates)). |

New workspaces start with UTC, a fiscal year beginning in January, weeks beginning on Monday, US dollars and English (United States).

## Changing these later

If you move the fiscal year start or the first day of the week, every chart groups quarters and weeks the new way from that point on, existing charts included. On a workspace people already use, let them know before making the change.

```cards
[Governance and guardrails](/docs/settings-guardrails): Limits on query time and rows, and how long history is kept.
[Security and access](/docs/settings-security): Two-step sign-in, invite domains, passwords and sessions.
```
