---
title: 'MCP tools, toolsets and prompts'
navTitle: 'Tools and prompts reference'
description: 'The full list of tools in the Askboard MCP server, sorted by toolset with the risk of each one, followed by the ready-made prompts and the resources a client can read.'
group: 'AI connectors (MCP)'
order: 5
updated: '2026-12-26'
---

Askboard's MCP server has 72 tools, split into 11 toolsets. Four toolsets come with every new connection: Core, Charts, Boards and Schedules, 34 tools between them. You can switch on the rest for a single connection, as far as your workspace and your role permit.

## Risk levels

Each tool carries one of three risk labels:

- **Read**: looks at data and changes nothing. A connection needs the Read access level to use it.
- **Write**: makes or edits something on your behalf, and needs the Write access level. Under the default workspace policy the change is made at once. If your workspace is set to ask before every change, the tool holds it until you approve.
- **Asks first**: is never carried out on the spot. The client gets back an approval link, and nothing happens until you respond. More on this in [Approvals, undo and the AI log](/docs/ai-approvals).

The **Workspace admin** toolset is stricter: all of its tools need the Admin access level, including the ones that only read.

> [!NOTE]
> A tool always acts as you, so your permissions apply and so do your row and column rules. If your role doesn't permit a tool, or an admin has switched it off, the client never sees it in its list.

> [!NOTE]
> The client is never given a database id. Instead, every dataset, chart, board, connection and member gets a code (a dataset's code starts with ds_, for example). Codes work only through the connector and only inside your workspace. If a client sends a bare number or a code it made up, the call is refused.

## Core (on by default)

Core is part of every connection. It tells the client who you are, helps it find data, and lets it query that data.

| Tool             | Purpose                                                                                                                                                                             | Risk |
| ---------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---- |
| whoami           | Returns your name, workspace, time zone and roles, plus what this connection is allowed to do. Clients usually call it before anything else.                                        | Read |
| search           | Looks up boards, charts and datasets in the workspace by name.                                                                                                                      | Read |
| find_data        | Hunts for data that answers a question, across verified answers, datasets and described tables.                                                                                     | Read |
| list_datasets    | Lists every dataset available to you.                                                                                                                                               | Read |
| describe_dataset | Gives a dataset's columns (name, label, type, description), its metrics and its date range.                                                                                         | Read |
| find_values      | Returns the values actually stored in a column, most common first, so that a filter uses values that really exist.                                                                  | Read |
| query_dataset    | Runs a query on a dataset with metrics, dimensions, filters, a time grain or range, sorting and a limit. Your row and column rules are enforced. It can also run a verified answer. | Read |
| get_result       | Fetches further pages of a big result.                                                                                                                                              | Read |
| fetch            | Gets a single item, for example a chart or a board, from its code.                                                                                                                  | Read |
| check_action     | Tells the client whether an action that was waiting for approval got approved, and what came of it.                                                                                 | Read |

## Charts (on by default)

Tools for the chart catalogue and chart suggestions, for making and editing charts, and for turning a table into a dataset.

| Tool              | Purpose                                                                                                                                                      | Risk  |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----- |
| get_chart_catalog | Lists the chart types, the category of each, and the settings each one accepts.                                                                              | Read  |
| recommend_charts  | Proposes chart types that suit a dataset and a goal, ranked best first, each with settings to start from.                                                    | Read  |
| validate_chart    | Tests a chart's type and settings against a dataset before the chart is made.                                                                                | Read  |
| list_charts       | Lists the charts visible to you, with the most recently changed at the top.                                                                                  | Read  |
| get_chart         | Returns a chart's type, its dataset and its settings.                                                                                                        | Read  |
| show_chart        | Displays a chart as a short summary plus a link that opens it in Askboard.                                                                                   | Read  |
| create_chart      | Makes a new chart that you own and saves it with the workspace's charts.                                                                                     | Write |
| update_chart      | Edits a chart's name, type, description or settings. If a digest sends the chart to other people, it asks first.                                             | Write |
| create_dataset    | Makes a dataset you own, either from a single table or from a description of the tables, joins, filters and totals you want. Askboard writes the SQL itself. | Write |

## Boards (on by default)

Tools to build boards, edit them and read them.

| Tool                | Purpose                                                                                                                                                           | Risk       |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------- |
| list_dashboards     | Lists the boards visible to you, with the most recently changed at the top.                                                                                       | Read       |
| get_dashboard       | Returns a board's version, tabs, tiles, layout and filters.                                                                                                       | Read       |
| get_dashboard_data  | Returns the figures shown on a board's tiles.                                                                                                                     | Read       |
| show_dashboard      | Displays a board as a short summary plus a link that opens it in Askboard.                                                                                        | Read       |
| build_dashboard     | Prepares a complete board: tiles from existing or new charts, filters and a theme. Nothing is added until you say yes on the approval page.                       | Asks first |
| edit_dashboard      | Edits a board: adds, changes, moves or removes tiles and filters, renames it or sets its description. If a digest sends the board to other people, it asks first. | Write      |
| duplicate_dashboard | Makes a copy of a board as a new draft. The copy only appears once you say yes.                                                                                   | Asks first |
| publish_dashboard   | Publishes a draft board, so that everyone who can open boards can see it.                                                                                         | Asks first |
| share_dashboard     | Lets chosen workspace members view or edit a board that is already published.                                                                                     | Asks first |

## Schedules (on by default)

Alerts and scheduled digests. If you are the only person who receives one, the change goes through at once. If it would reach anyone else, it waits for your approval.

| Tool              | Purpose                                                                                                                                            | Risk  |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- | ----- |
| list_schedules    | Shows the alerts and digests.                                                                                                                      | Read  |
| preview_schedule  | Takes a schedule written in words ("every Monday at 9:00", say) and works out when it would run.                                                   | Read  |
| create_alert      | Sets up an alert on a chart or a dataset. If anyone besides you would receive it, it asks first.                                                   | Write |
| create_report     | Turns a chart, dataset or board into a scheduled digest. If anyone besides you would receive it, it asks first.                                    | Write |
| update_schedule   | Edits an alert or a digest. Adding any recipient other than you asks first.                                                                        | Write |
| send_schedule_now | Sends a digest immediately. For an alert, it checks the condition now and sends only if the alert fires. Sending to anyone besides you asks first. | Write |

An AI-made digest can be emailed only to your own domain or to a domain your admins have allowed for AI-made digests. Any other address is refused.

## Automations

Tools to draft automations, check them and run them.

| Tool                  | Purpose                                                                                       | Risk  |
| --------------------- | --------------------------------------------------------------------------------------------- | ----- |
| list_workflows        | Shows the automations.                                                                        | Read  |
| get_workflow          | Returns the steps of an automation.                                                           | Read  |
| get_workflow_catalog  | Lists the kinds of step an automation can include.                                            | Read  |
| validate_workflow     | Checks an automation for problems before you run it.                                          | Read  |
| get_workflow_runs     | Returns earlier runs and how each one turned out.                                             | Read  |
| create_workflow       | Makes a new automation.                                                                       | Write |
| update_workflow       | Edits an automation.                                                                          | Write |
| run_workflow          | Starts an automation. If it would send messages to other people or write data, it asks first. | Write |
| set_workflow_schedule | Puts an automation on a schedule.                                                             | Write |
| cancel_workflow_run   | Stops an automation that is running.                                                          | Write |

## Semantic layer

Refreshing datasets, and recording their metrics and what their columns mean.

| Tool                     | Purpose                                                                                     | Risk  |
| ------------------------ | ------------------------------------------------------------------------------------------- | ----- |
| update_dataset_semantics | Writes a dataset's description, its column labels and column descriptions, and its metrics. | Write |
| refresh_dataset          | Refreshes a dataset that was imported.                                                      | Write |

## Data glossary

Documenting tables and columns, and saving verified answers.

| Tool                   | Purpose                                                                                                                                | Risk  |
| ---------------------- | -------------------------------------------------------------------------------------------------------------------------------------- | ----- |
| get_documentation_gaps | Shows which tables, columns, datasets and metrics have no description yet.                                                             | Read  |
| update_data_context    | Writes a table's entry in the Data glossary: the table's description plus each column's label and meaning.                             | Write |
| create_verified_query  | Saves a verified answer, which pairs a question with the SQL that answers it. It is marked not verified until a person has checked it. | Write |

## Warehouse

Your database connections and how their tables are built.

| Tool             | Purpose                                                                                                                       | Risk |
| ---------------- | ----------------------------------------------------------------------------------------------------------------------------- | ---- |
| list_connections | Lists the database connections available to you and how many tables in each are described.                                    | Read |
| inspect_schema   | Shows a connection's schemas and tables, and marks the tables that have a Data glossary description.                          | Read |
| describe_table   | Returns a table's columns and their types, along with its Data glossary description, labels and meanings.                     | Read |
| inspect_columns  | Gives details about columns plus sample values: up to 20 distinct values, or a count of them. Personal data is never sampled. | Read |

## Raw SQL & Python

This toolset lets a client send SQL straight to a database. The workspace's raw SQL setting (**Policy-gated**) must allow it, and you must hold the **Run SQL** and **Export Raw Chart Rows** rights yourself. Even then, it is refused on any connection where row rules apply to you.

| Tool    | Purpose                                                                                              | Risk |
| ------- | ---------------------------------------------------------------------------------------------------- | ---- |
| run_sql | Runs a single read-only SQL query on a database connection. Row rules do not filter what comes back. | Read |

The name mentions Python, but AI clients cannot run Python yet. The toolset contains run_sql and nothing else.

## Delete & restore

Tools that delete charts, boards, alerts, digests and automations, or bring back an older board. Every delete and every restore asks you first.

| Tool                      | Purpose                                            | Risk       |
| ------------------------- | -------------------------------------------------- | ---------- |
| list_dashboard_versions   | Shows the version history of a board.              | Read       |
| restore_dashboard_version | Takes a board back to one of its earlier versions. | Asks first |
| delete_chart              | Removes a chart.                                   | Asks first |
| delete_dashboard          | Removes a board.                                   | Asks first |
| delete_schedule           | Removes an alert or a digest.                      | Asks first |
| delete_workflow           | Removes an automation.                             | Asks first |

## Workspace admin

Tools to manage members, roles and access rules, and to search the Audit trail. Three things must all be true: **Allow admin tools** is on in the workspace policy, the connection has the Admin access level, and you hold the matching rights yourself.

| Tool                   | Purpose                                | Risk       |
| ---------------------- | -------------------------------------- | ---------- |
| list_members           | Shows the workspace's members.         | Read       |
| list_roles             | Shows the roles.                       | Read       |
| list_security_policies | Lists every access rule.               | Read       |
| query_audit_log        | Searches the Audit trail.              | Read       |
| invite_member          | Sends an invitation to a new member.   | Asks first |
| remove_member          | Takes a member out of the workspace.   | Asks first |
| set_member_role        | Gives a member a different role.       | Asks first |
| upsert_role            | Adds a role or edits one.              | Asks first |
| set_role_scope         | Restricts a role to certain resources. | Asks first |
| grant_ai_access        | Lets a role use AI connections.        | Asks first |
| upsert_security_policy | Adds an access rule or edits one.      | Asks first |
| delete_security_policy | Removes an access rule.                | Asks first |

## Prompts

Prompts are ready-made starting points. Most clients put them in a prompt menu or a slash-command list. You fill in a few details, and the prompt then guides the AI through the tools the job needs. A prompt only shows up when your connection includes every tool it relies on.

| Prompt                 | Details you give                 | Purpose                                                                                                                                                   |
| ---------------------- | -------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Explore a dataset      | dataset                          | Describes the dataset, then answers three to five of the most useful opening questions about it, naming the filters and period behind each answer.        |
| Answer a data question | question                         | Uses your data to answer a business question, picking a verified answer if one fits, and names the dataset, filters and period it relied on.              |
| Choose charts          | dataset, goal                    | Selects chart types and settings that serve the goal, checks each one, and explains why it picked them.                                                   |
| Build a board          | requirements, dataset (optional) | Plans a board from your requirements, shows you the plan, then prepares the board. Nothing is added until you approve.                                    |
| Schedule a digest      | what, when, to (optional)        | Sets up a chart or board to go out on a schedule, and confirms the next send times before it does. Sending to anyone besides you waits for your approval. |
| Document a dataset     | dataset                          | Writes descriptions for a dataset's columns and metrics. Both the Data glossary and Semantic layer toolsets must be on for it.                            |

## Resources

Resources are reference documents a client can read directly, with no tool call. A resource is offered only when the tool it belongs to is offered too:

- **Chart catalogue**: all chart types, with the settings of each.
- **Board themes**: the themes available to boards.
- **Automation node types**: the kinds of step an automation may include.
- **Dataset description**: the description of any dataset, looked up by its code.

## Not every client shows everything

Tools work in any MCP client. Prompts and resources are another matter: whether you see them depends on the client. Charts and boards arrive as a summary with a link. Interactive views inside the chat aren't available yet.

```cards
[Turn on and set the policy](/docs/mcp-setup): Pick the toolsets your workspace permits.
[API keys and connections](/docs/mcp-keys): Pick the toolsets for a single connection.
```
