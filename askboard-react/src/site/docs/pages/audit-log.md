---
title: 'Audit trail'
navTitle: 'Audit trail'
description: 'Find out who did what in your workspace and when: sign-ins, edits to members, roles and settings, and data changes. Filter it, open any event, or export it as a CSV file.'
group: 'People and access'
order: 3
updated: '2026-12-26'
---

Turn to the Audit trail for security reviews, or whenever you need to know how something changed and who changed it.

## Open the Audit trail

Pick **Access rules** in the sidebar and open the **Audit trail** tab at the top. **AI log** and **Encryption keys** sit in the same row of tabs.

Opening it requires either **Read Audit trail** or **Read Roles**. Admins hold both.

## Read an event

Events are listed newest first, 25 to a page, and each row shows:

- **Time**: the moment it happened, in your browser's time zone.
- **Actor**: the email of whoever did it. When AI acted on someone's behalf, the event shows **Ask AI for** followed by that person. Automated jobs appear as **System**.
- **Action**: the kind of action, for example create, update, delete, signup, login or invite.
- **Entity**: the item affected, given as a type plus an id, for example `chart#11` or `connection#3`.
- **IP** and **User agent**: the origin of the request, if it's known.

Click any row to open the full event. Besides the fields above, it shows the **Actor type** and the **Before** and **After** values, with the changed parts highlighted. Secret values are masked, and passwords, codes and tokens are never logged in the first place. Events can't be edited by anyone.

## Filter, search and export

- **All actions**: limit the list to one kind of action.
- **All entities**: limit it to one kind of item, for example boards or roles.
- **All actors**: limit it to what one person did.
- **All dates**: choose a preset (**Today**, **Last 7 days**, **Last 30 days** or **Last 90 days**) or a **Custom range**.
- **Search name or SQL...**: look for events containing some text. The search runs when you press **Enter** or choose **Search**; every other filter takes effect the moment you pick it.
- **Export CSV**: downloads the events matching your filters, as many as 100,000, for an auditor for example. Exporting is itself logged.

## What is recorded

- Sign-ups, sign-ins and sign-outs.
- Members being invited, added, changed or removed, and any change to who holds which role.
- Roles, rights and access rules being created, changed or deleted.
- Admins resetting two-step sign-in or sending password reset links.
- Connections, datasets, charts, boards and saved queries being created, changed or deleted.
- Automations, alerts, digests, sharing and exports.
- Changes to workspace settings, with old and new values (secrets masked).

> [!NOTE]
> Actions by AI clients and Ask AI have a separate, more detailed record on the **AI log** tab. Queries that people ran are kept in **Run history**.

## How long it's kept

Retention is set by admins with **Audit Trail Retention (days)** in **Settings** > **Governance & guardrails**. The default is 365 days, and any value from 30 to 3,650 days is allowed. If you need events for longer than that, export them.

```cards
[Members and roles](/docs/members-and-roles): Let people read the Audit trail.
[Security and access](/docs/settings-security): Two-step sign-in, invite domains and email checks.
```
