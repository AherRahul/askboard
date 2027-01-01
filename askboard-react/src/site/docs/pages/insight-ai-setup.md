---
title: 'Set up Ask AI'
navTitle: 'Set up Ask AI'
description: "Link Ask AI to your organization's own AI provider account, choose a model and set how much the assistant is allowed to do. It's a one-time job for an admin and takes a few minutes."
group: 'Ask AI'
order: 1
updated: '2026-12-26'
---

Ask AI uses an AI provider key that belongs to your organization. Its requests are therefore charged to your account and fall under your provider's terms. At present the assistant answers through Anthropic (Claude). Other providers already appear in the settings dialog; [Provider and model settings](/docs/insight-ai-setup#provider-and-model-settings) explains which ones work today.

## Before you start

- An Anthropic API key. You don't have to give a model id: if you leave it blank, Ask AI falls back to its default Claude model.
- You need **Configure Ask AI** (admins hold it), on a plan with **AI & LLM services** included.
- Data to ask about: at least one source, and preferably a few datasets built on top of it.

## Turn on Ask AI

```steps
## Find the AI settings
Open **Settings** > **Integrations** and choose **Configure** on the **AI services** card. This opens the **Set up AI services** dialog.

## Store your key
In **Select AI Provider**, pick **Claude AI (Anthropic)**, then paste the key into **Claude AI API Key**. Askboard encrypts keys when it saves them and never returns them to the browser, so a saved key appears as dots. To keep it, leave the dots alone; to replace it, type over them; to remove it, empty the field.

## Enable the assistant
Switch on **Ask AI assistant** to reveal more fields. Make sure **Provider** shows **Anthropic (Claude)**. Only fill in **Model** if you want something other than the default model.

## Save
Choose **Close**. Closing the dialog doesn't save: an **Unsaved changes** bar appears at the foot of the page, and nothing is stored until you choose **Save changes** on it. **Discard** throws your changes away.
```

After a key is stored, the pill on the card switches from **Not connected** to **Connected**, and the card's footer lists the providers that have a key.

Then open **Ask AI** from the sidebar. If anything is still missing, you'll see **Ask AI isn't set up yet** with a pointer back to these settings, and people allowed to configure Ask AI also see why (a missing key, for example). Once everything is set, a new chat opens with four suggested questions. Next step: [Ask questions with Ask AI](/docs/insight-ai).

## Provider and model settings

Two provider fields in the dialog do two different jobs. **Select AI Provider**, at the top, is where keys are stored: one each for **OpenAI**, **Claude AI (Anthropic)**, **Gemini AI** and **Groq AI**. **Provider**, inside the **Ask AI assistant** box, is the service the assistant really sends its requests to.

| Assistant provider     | Works today | Model                                                                                 | Other fields                                                                                             |
| ---------------------- | ----------- | ------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------- |
| **Anthropic (Claude)** | Yes         | Optional. Leave it blank to get the default Claude model, or enter a Claude model id. | **Anthropic workspace ID**, needed only if the key was issued at organization level.                     |
| **OpenAI**             | Not yet     | The form requires one.                                                                | None.                                                                                                    |
| **Google (Gemini)**    | Not yet     | The form requires one.                                                                | None.                                                                                                    |
| **OpenAI-compatible**  | Not yet     | The form requires one.                                                                | **Base URL** (an https address, for example `https://api.groq.com/openai/v1`) plus **API key override**. |

Pick any assistant provider other than **Anthropic (Claude)** and Ask AI won't answer for now; the setup reason reads "This provider isn't available yet." Keys for the other providers can still be stored, though the assistant doesn't use them yet.

### API key override

An optional key used by Ask AI alone, instead of the key stored for its provider. If you leave it blank, the stored key above is used. For an **OpenAI-compatible** provider the form requires it, since that kind of service has no stored key.

### Choosing a model

The assistant gets its work done by calling tools: finding a dataset, running a query, drawing a chart. Choose a model that handles tool use well. For most questions, the default Claude model does a good job. A bigger model can help with complex questions that need many steps, but each answer costs more. Change the model whenever you like; it takes effect from the next question.

## Raw SQL access

Most of the time Ask AI answers from datasets, and datasets always enforce access rules. If no dataset fits a question, the assistant tells you, and it can propose a new dataset for you to create. Admins can additionally allow it to write SQL of its own against a database connection. The **Raw SQL access** setting controls when that's permitted:

- **Off - datasets only** (default): the assistant never writes its own SQL. Verified answers saved against a whole source, rather than a dataset, can't run either.
- **Allowed where no row or column rule applies**: the assistant may use raw SQL, but not on a connection where an active row or column rule applies to whoever is asking.
- **Always allow**: raw SQL works on all connections. Raw SQL ignores row-level security, just as the SQL editor does, so only choose this if row rules don't restrict anyone's access.

On top of the setting, the person asking must hold **Run SQL** and **Export Raw Chart Rows**. Any answer built on raw SQL is flagged **Unfiltered query**, telling readers that row security was not applied.

> [!NOTE]
> Ask AI only writes SQL. Python isn't supported yet.

## How answers are produced

The assistant can work in one of two ways:

- **Explore - the assistant picks its own tools** (default): it works out, one step at a time, what to look up and what to query, which suits open-ended questions. There's a step budget for every answer. If the budget runs out, the assistant answers with what it has so far, and the answer is marked **Stopped at the step limit**.
- **Plan first - far fewer requests**: the assistant starts by drafting a query plan. Askboard checks that plan and runs it, and the assistant then writes its answer from the results. This normally takes two requests to your provider, so it costs less and is faster. Questions that don't fit a plan are handled by exploring instead.

### Free and trial keys

Keys on entry-level or trial plans are often limited to a handful of requests per minute, or a small number per day. As each question needs two requests at minimum, such keys run dry quickly. **Plan first** makes the fewest requests, but for regular use you'll want a key on a paid plan. If the provider turns a request down because of its limits, the answer reads "The AI provider is limiting requests from this workspace." and shows **Try again**.

Askboard adds its own limit as well: each member can ask 30 questions in any 10-minute window. Go beyond that and Ask AI asks you to wait a minute.

## Who can use it

- **Use Ask AI**: lets someone ask questions. Grant it to every role that needs the assistant.
- **Configure Ask AI**: lets someone change these settings. People without it see the dialog read-only, with the message "You need Configure Ask AI to change this."

The assistant reaches only what the asker can already see, through the same datasets and the same row and column rules. Roles are covered in [Members, roles and permissions](/docs/members-and-roles) if you need to adjust them.

## What is sent to the AI provider

For each question, your provider receives the question itself, the date and your workspace's time zone, descriptions of the tables, columns and datasets that matter for it, whatever query results the answer needs, and any attached files. Unless **Raw SQL access** is **Always allow**, rows and columns hidden from the asker by row and column security are never read, which means they're never sent. Columns that appear to hold personal data are never sampled.

## What the assistant knows up front

Each time a chat begins, Askboard hands the assistant a brief overview of the workspace: which tables have descriptions, plus the datasets and verified answers. To see what it received, use the **Knows** button at the top of the chat. Nothing improves answers more than describing your data well: see [Teach Ask AI your data](/docs/data-context).

## Turn it off

To stop the assistant, switch **Ask AI assistant** off in the same dialog and save. Or disable Ask AI across the workspace in **Settings** > **Workspace features**. Nothing gets deleted, and your conversations are waiting when you switch it back on.

```cards
[Ask questions with Ask AI](/docs/insight-ai): Asking, following up, attaching files and checking answers.
[Example questions and answers](/docs/insight-ai-questions): Ways to phrase a question and what you get back.
```
