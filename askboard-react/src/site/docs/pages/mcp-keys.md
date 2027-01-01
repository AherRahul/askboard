---
title: 'Personal API keys and connections'
navTitle: 'API keys and connections'
description: 'Each AI connection belongs to a single person, either as a personal API key they created or as an app they signed in to. Choose what each one may do, cut it back later, and stop any of them instantly.'
group: 'AI connectors (MCP)'
order: 4
updated: '2026-12-26'
---

You'll find your keys and connected apps in **Settings** > **AI connectors (MCP)**, under **Personal keys and clients**. The section only appears if you have the **Connect AI Clients** permission.

## Keys or sign-in?

- **Personal API keys**: used by Claude Code, the Gemini CLI and scripts, and by any other client that authenticates with a bearer key. Askboard generates the key, and the client gets it when you paste it in.
- **Connected AI clients**: used by Claude, ChatGPT and Gemini. The app sends you to an Askboard sign-in page where you approve it, so there's nothing to copy.

## Create a personal API key

```steps
## Start a key
Open **Settings** > **AI connectors (MCP)**, pick **Personal keys and clients** in the section list and choose **New key**. If AI connectors are off for the workspace, that button is disabled.

## Name it
Pick a name that says where the key will live, for example "Claude Code on my laptop". That way you'll know which key to revoke later. A name can be at most 80 characters.

## Choose how long it lasts
**Expires after** offers 7, 30, 60 or 90 days, with 30 selected to start. Any length beyond your workspace's maximum is left out. If that maximum is some other number of days, it is added as an extra choice. The hint below the field states the maximum.

## Choose what it may do
Under **Access**, tick the levels you want: Read is always on, plus Write, and Admin where it's allowed. Under **Toolsets**, tick the toolsets; Core is always on. Anything your workspace or role rules out appears greyed out, with the reason shown. **Use workspace defaults** puts both lists back to the workspace's starting set. At the bottom, a summary such as "Read + Write · 4 toolsets · 30 days" recaps what you picked.

## Confirm it's you
In the **Confirm it's you** box, type the code from your authenticator app. If you don't use two-step sign-in, ask for **Email me a code** instead and type the six digits from that email.

## Create and copy
Choose **Create key**. A **Copy your new key** dialog appears with the key (it begins with aidv_pat_) and a Claude Code command that's ready to run. Both are hidden on screen, but their copy buttons copy the real text. Copy the key now and choose **I've copied it**. Askboard stores only a fingerprint of the key, so there's no way to see it again.
```

You can hold at most 20 active keys at once, and personal API keys must be part of your workspace's plan.

> [!TIP]
> Keep each key to the toolsets its job requires. For answering questions, Core is enough; a key that builds boards needs Charts and Boards on top.

## Your keys

Your active keys are listed on the **Personal API keys** card:

- **Name**: what you called it, followed by the key's first few characters so you can tell similar keys apart.
- **Access** and **Toolsets**: the limits of what the key can do.
- **Last used**: the most recent time a client used the key. If you can't recall using a key lately, consider revoking it.
- **Expires**: the date it stops working. It turns amber when that's 3 days away or less, so make a replacement before then.
- The bin icon (**Revoke**): ends the key at once, with no confirmation. The next call from a client using it fails with an error.

### Narrow a key

Select a key's row to open **Edit key**. There you can take access levels and toolsets away from the key, but you can't add any. Read and Core can't be removed. If you need more access or more toolsets, create a new key.

## Connected AI clients

The **Connected AI clients** card shows the Claude, ChatGPT and Gemini sessions you've approved, along with their **Access**, **Toolsets** and **Last used**. **Disconnect** signs that client out immediately. To use it again, connect once more from the app.

How long an app stays signed in is set by your workspace; the sign-in page shows it as "Signed in for up to" a number of days. When that time runs out, the app makes you sign in once more.

## Each AI app links to one account

At any moment, your Askboard account can be linked to one Claude account, one ChatGPT account and one Gemini account. Try to connect a second account of an app you've already linked, and the sign-in page tells you your account is already in use. In that case, disconnect the first account, then connect the new one. If you reconnect the same app, the new connection simply takes the place of the old one.

For this rule, Claude on the web, the Claude desktop app and a Claude Code signed in through the browser all count as the same app. If you want Claude Code alongside Claude, connect Claude Code with a personal API key, since keys are never counted here.

## For admins: every connection

Members holding **Manage AI Connectors** can open **Who uses AI connectors** in the section list. It shows the keys and connected apps of every member, and any of them can be revoked from there. When someone is removed from the workspace, their connections end as well. To end just one connection and keep the person, revoke it from that list. [Every connection in the workspace](/docs/mcp-setup#every-connection-in-the-workspace) on the policy page has the details.

## Keeping keys safe

- Guard a key as you would a password. Keep it out of chats, support tickets and any code you commit.
- Give each machine or tool its own key, so that revoking one leaves the rest working.
- Choose the shortest expiry you can live with.
- If you think a key has leaked, revoke it before anything else, and only then make a replacement.

```cards
[Connect a client](/docs/mcp-connect-clients): Where the key goes.
[Approvals, undo and activity](/docs/ai-approvals): What each connection has done.
```
