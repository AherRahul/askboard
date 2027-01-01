---
title: 'Turn workspace features on and off'
navTitle: 'Workspace features'
description: 'Hide parts of Askboard from the whole workspace, owner and admins too, with nothing deleted, and bring them back with one switch whenever you choose.'
group: 'Workspace settings'
order: 5
updated: '2026-12-26'
---

Reach for these switches when your company hasn't signed off on a feature yet (AI is a common one), or when a team only needs part of the product and you'd like to keep things simple. They apply to everyone, including the workspace's owner and its admins.

## How it works

Go to **Settings** > **Workspace features**. Every part of the product has its own switch, and most of them also have smaller switches for their pieces. Type in **Search features** to jump to one by name. A feature that's off disappears for the entire workspace. It drops out of the sidebar and the quick launcher, and its pages and API no longer respond, whether a person or an AI is asking.

Only people with the **Manage Organization Settings** permission can change the switches. Each change you save is written to the [Audit trail](/docs/audit-log).

### Nothing is deleted

Turning a feature off leaves every role's permissions and all your data untouched. Turn it on again and everybody gets back the access they had before.

## What you can switch off

Each feature below is followed by the parts that have their own switch.

- **Boards**, with one part: Boards.
- **Charts Studio**, with one part: Charts.
- **Datasets & Models**, with one part: Datasets.
- **Sources**, with one part: Sources.
- **SQL editor**, with SQL editor, Query library and Run history.
- **Python editor**, with Run & Jobs, Scripts & Notebooks, Runtime Environments and Artifacts.
- **Automations**, with one part: Automations.
- **Alerts & digests**, with one part: Alerts & digests.
- **Ask AI**, with one part: Ask AI.
- **Team chat**, with one part: Team chat. The same switch sits at the top of **Settings** > **Team chat**.
- **AI Connectors (MCP)**, with AI Connectors, AI Toolsets and AI Access Levels.
- **Roles & Governance**, with Encryption keys and Access rules.

If your plan doesn't include a part, it shows **Not in your plan**, and you can't switch it here.

## What's always on

A few parts are essential for running the workspace. They carry the label **Always on - the workspace needs it** and have no off switch:

- **Team & Members**: the member list, invitations and role assignments.
- **Roles & Permissions**, inside **Roles & Governance**: custom roles and the rights each one grants.
- **Audit trail**: the workspace's record of who did what.
- **Organization Settings**: the workspace's settings and branding.

## Switch a feature off

```steps
## Flip the switch
Turn off a feature's main switch to turn off every part of it, or turn off the switch of a single part. Part switches only respond while the feature itself is on, so switch the feature on first if you want to change its parts.

## Save
At the top of the card, select **Save**. **Discard** throws away any switch changes you haven't saved yet.
```

Changes apply at once. If someone opens a link to a page that has been turned off, they don't get a blank screen: a message tells them an admin has turned it off for this workspace.

> [!NOTE]
> If only some people should have a feature, don't use these switches. Use roles instead (see [Members and roles](/docs/members-and-roles)).

```cards
[Members and roles](/docs/members-and-roles): Give a feature to some people and not to others.
[AI connectors policy](/docs/mcp-setup): Control AI clients in more detail than on or off.
```
