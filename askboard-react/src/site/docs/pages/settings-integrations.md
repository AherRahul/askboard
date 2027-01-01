---
title: 'Integrations: AI, email, Slack and WhatsApp'
navTitle: 'Integrations'
description: 'Hook Askboard up to the outside services it uses: your AI provider, your own mail server, Slack and WhatsApp Business. Configure each one, test it and save.'
group: 'Workspace settings'
order: 4
updated: '2026-12-26'
---

Integrations link the workspace to services outside it. One is the AI provider that Ask AI answers with. The others are the channels that alerts, scheduled digests and automation steps send through: email, Slack and WhatsApp. You'll find them all under **Settings** > **Integrations**.

## The integrations

The page holds one card, **Messaging and AI services**. A line at its top counts how many of the four services are connected, and inside it each service has a card of its own:

| Card                  | What it's for                                                 | Footer while it isn't set up          |
| --------------------- | ------------------------------------------------------------- | ------------------------------------- |
| **AI services**       | Your AI provider keys and the Ask AI assistant                | **No services configured**            |
| **WhatsApp Business** | Your company's WhatsApp Business number, for sending messages | **Needs a phone number ID and token** |
| **Slack Workspace**   | Posts in your Slack channels                                  | **Inactive**                          |
| **Email (SMTP)**      | Email sent from your own mail server                          | **Needs a host and user**             |

Each card carries a **Connected** or **Not connected** badge, and a button (**Connect**, **Configure** or **Manage**) that opens its settings in a dialog.

A dialog doesn't save anything by itself. When you're done, choose **Close**, then **Save changes** in the **Unsaved changes** bar at the bottom of the page. **Discard** in the same bar throws your changes away. Saved changes are used from the next message sent.

- **Your plan.** Which services you can use depends on your plan. A card your plan doesn't include is marked **Not in plan**, and its button becomes **Upgrade**, which takes you to your plan under **General & regional**.
- **Who can change them.** The email, Slack and WhatsApp cards need the **Manage Organization Settings** permission, and the AI card needs **Configure Ask AI**. Admins have both. Without them you can still open a dialog and read it, but its fields are locked.
- **Sources live elsewhere.** Database connections aren't set up here. **Manage sources** opens the **Sources** page instead; see [Connect a database](/docs/connect-a-database).

## AI and LLM services

The **AI services** card is where you store your AI provider keys and switch on the Ask AI assistant. Choose **Configure** to open it. You can store keys for **OpenAI**, **Claude AI (Anthropic)**, **Gemini AI** and **Groq AI**, but in this version the assistant answers only through Anthropic (Claude). Every field in the dialog is explained in [Set up Ask AI](/docs/insight-ai-setup).

## Email (SMTP)

Until this card is connected, alerts, digests and automation emails go out through Askboard's own mail settings. Add your company's mail server if you'd rather they came from your own domain. Invitations and account emails, such as password reset links, always come from Askboard's own mail settings.

```steps
## Open the dialog
Select **Configure** on the **Email (SMTP)** card to bring up **Configure Email (SMTP)**.

## Enter your server's details
- **SMTP Host**: your mail server's name, such as `smtp.example.com`.
- **SMTP Port**: 587 unless your mail provider says otherwise. It's filled in for you.
- **SMTP User**: the account Askboard signs in as.
- **SMTP From**: the sender people see, such as `reports@example.com`. You can add a display name too: `Juniper Market Reports <reports@example.com>`.
- **SMTP Password**: the account's password, or an app password if your provider uses them.
- **SMTP TLS**: encrypts the connection, and is on by default. On port 465 the connection is encrypted from the start; on other ports it switches to encryption (STARTTLS) once connected. Turn it off only if your server doesn't support it.

## Send a test email and save
Choose **Test SMTP**. A message titled "Test email from Askboard" is sent to you, and the dialog says **Test email sent to** followed by your address. Then choose **Close** and **Save changes**.
```

The card counts as connected once **SMTP Host** and **SMTP User** are saved, and its footer then shows the host and port.

## Slack

```steps
## Create a webhook in Slack
In Slack, add an incoming webhook for the channel where alerts and digests should appear, and copy its URL. It starts with `https://hooks.slack.com/`.

## Add it here
On the **Slack Workspace** card, choose **Connect**, then paste the address into **Slack Webhook URL**.

## Post a test message and save
Choose **Send Test Message**. The line "Askboard is connected to this channel." appears in the channel, and the dialog says **Test message sent.** Then choose **Close** and **Save changes**.
```

A webhook always posts to the one channel it was made for. If you'd like each alert to choose its own channels or people, also paste a Slack app's bot token into **Bot token (optional)**. It starts with `xoxb-`. With a token saved, messages go to the channels and people listed as an alert's recipients.

> [!NOTE]
> **Send Test Message** posts through the webhook. If you save only a bot token, test with **Send a test** in an alert instead.

## WhatsApp Business

WhatsApp messages leave Askboard through Meta's WhatsApp Cloud API, from a business number that belongs to you. Before you start, you'll need a WhatsApp Business account whose phone number is linked to an app in Meta for Developers.

````steps
## Find the phone number ID
Open your app in Meta for Developers and go to WhatsApp, then API Setup. Pick the number you want messages sent from and copy its phone number ID. That ID is a separate long number, not the phone number.

## Create a token that lasts
The token shown on Meta's API Setup page is temporary and expires after roughly a day. For a lasting one, go to Meta Business Settings and create a system user. Assign it both your app and your WhatsApp Business account, then generate a token for it that has the `whatsapp_business_messaging` permission.

## Add a message template
Recommended. Free-form WhatsApp messages only get through to people who wrote to your business number within the past 24 hours. If you want to reach anyone, set up a template in the Utility category with a single variable in its body, and wait until Meta approves it. Meta doesn't allow the body to start or end with the variable. For example:

```text
Juniper Market alert: {{1}} Open Askboard for details.
```

## Connect it here
On the **WhatsApp Business** card, choose **Connect**. Fill in **Phone number ID** and **Access token**. If you made a template, also enter its name in **Message template (optional)**, such as `askboard_alert`, and its language code in **Template language**, such as `en`, `en_US` or `hi` (`en` is filled in for you).

## Test the connection and save
Choose **Test connection**. Askboard signs in to Meta and checks which sending number it will use. No one is messaged during the test. A good result reads like "Connected. Messages will come from +1 415-555-0134 (Juniper Market)." Then choose **Close** and **Save changes**.
````

The card shows as connected after both the access token and the phone number ID have been saved. The phone number ID must be 10 to 20 digits, and a template name may use only lower-case letters, digits and underscores.

To check that messages really reach a phone, create an alert that sends on WhatsApp and choose **Send a test**. Write phone numbers in international format, starting with + and the country code, such as `+14155550134`.

> [!TIP]
> A configured channel becomes a choice in the **Channel** list when you create an alert or digest. Channels without setup appear there as **Not set up**. Automation output steps can send through it as well.

## How keys and passwords are kept

- Askboard encrypts passwords, tokens and webhook URLs when it stores them, and never returns them to your browser. See [Encryption keys](/docs/settings-danger-zone#encryption-keys).
- A saved one shows only as dots, with a hint such as "Leave as is to keep the current password." under it. Leave the field empty to keep it, or type a new value to replace it.
- To stop sending from your own mail server, clear **SMTP Host** and save; email then goes out through Askboard's own mail settings again. To stop WhatsApp, clear **Phone number ID** and save.
- A saved Slack webhook URL or bot token can be replaced from this page, but not removed.
- The test buttons use what's in the dialog, and fall back to the saved password or token when you leave that field empty. A test never saves anything. Each workspace can run up to 10 tests a minute.

AI provider keys are stored the same way. See [Set up Ask AI](/docs/insight-ai-setup) for how to keep, replace or remove them.

```cards
[Set up Ask AI](/docs/insight-ai-setup): Provider, model and raw SQL settings for the assistant.
[Alerts & digests](/docs/alerts-and-reports): Deliver by email, Slack or WhatsApp on a schedule, or when a number changes.
[Automations](/docs/workflows): Send a run's results by email, Slack or WhatsApp.
[Connect a database](/docs/connect-a-database): Database connections are set up under Sources.
```
