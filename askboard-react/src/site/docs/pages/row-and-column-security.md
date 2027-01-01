---
title: 'Access rules for rows and columns'
navTitle: 'Access rules'
description: "Access rules control, for each person, which rows of a dataset they can read and which columns stay hidden from them, wherever that dataset's data turns up."
group: 'People and access'
order: 2
updated: '2026-12-26'
---

Access rules attach to a dataset, not to individual charts or boards. That way a single rule guards the data everywhere it appears. Admins can create rules, and so can anyone whose role includes **Manage Access rules**.

## How rules work

A rule is one of two kinds:

- **Row-level rule**: a condition, for example `channel = 'Online'`, that a row has to satisfy before anyone covered can see it. Rows that don't satisfy it are dropped from every result.
- **Column-level rule**: a list of columns to hide, for example cost or customer email. Anyone the rule covers can neither see those columns nor use them.

Each rule covers whoever it's assigned to, which can be one or several roles, particular members, or everyone. When a person is covered by more than one row rule on the same dataset, a row must pass every one of them.

### Rules fail safe

Should a rule become impossible to apply (say its column has been removed from the dataset), it blocks every row instead of letting them all through. A rule assigned to nobody does nothing.

### Find your way around

Choose **Access rules** in the sidebar to see all rules. You can search them with **Search rules...**, switch between **Row-Level Rules** and **Column-Level Rules**, and filter by status. Tabs along the top take you to **Audit trail**, **AI log** and **Encryption keys** as well.

The **Security Health** card counts the datasets that have a working active rule, with tiles for **Row rules**, **Column rules** and **Drafts**. A rule that can't be applied isn't counted. The card also raises a warning for:

- an active rule that can't be applied and therefore blocks everything
- a dataset reading the same table as a protected dataset, without any of that dataset's rules
- a dataset that has columns marked as personal data and no rules at all

When there's nothing to report, the card shows **No problems found with active rules.** instead.

### Rules sit on datasets, not tables

Putting a rule on the Order lines dataset does nothing for a second dataset that uses the same table, for example Sales by month, which adds up order lines per month. Security Health points this out with a warning like "Sales by month reads the same table as Order lines but has none of its rules". Either give the rule to each dataset that reads the table, or restrict who can use the unprotected one.

## Create a row rule

```steps
## Open the rule form
Choose **Access rules** in the sidebar, then **New rule**.

## Name it and pick the dataset
Give it a **Rule name** that describes its job, for example Regional Sales Filter. Leave **Rule type** set to **Row-level rule** and choose the **Target Dataset**.

## Pick who it covers
In **Applies to**, add roles, members or **Everyone**; **Search roles and members...** helps you find them. Until you add someone, a new rule covers no one.

## Enter the condition
Type the condition under **Which rows to show**. Alternatively, build it with **Add a condition: column**: choose a column, an operator and a value, then **Add**. Once the condition is valid, the form shows **This condition can be applied.**

## Test, activate and save
Try the rule out first (see below). New rules are drafts and aren't enforced. To enforce this one, set **Status** to **Active**, then choose **Save rule**.
```

## Conditions and variables

Conditions compare dataset columns against values:

```sql
channel = 'Online'
revenue >= 500 AND returned = FALSE AND customer_segment NOT IN ('Staff', 'Test')
```

- **Operators**: `=`, `<>`, `<`, `<=`, `>`, `>=`, `BETWEEN ... AND ...`, `IN (...)`, `NOT IN (...)`, `IS NULL`, `IS NOT NULL`, `LIKE` and `ILIKE`. Join them with `AND`, `OR`, `NOT` and brackets.
- **Values**: numbers, text inside single quotes, `TRUE`, `FALSE`, `NULL`, or a variable. You can wrap a column or a value in `LOWER()`, `UPPER()`, `TRIM()` or `COALESCE()`.
- **Missing values**: a row is let through only if the condition comes out true. A missing value never counts as true, so `region <> 'HR'` hides rows that have no region as well.
- **Column names**: checked when you save. A mistyped name gets a suggestion of the nearest real one.

Conditions are limited to 4,000 characters.

### Conditions that depend on who is looking

With variables, a single rule can serve everyone. Each variable is swapped for the value belonging to whoever is reading the data. Don't put quotes around them.

| Variable        | Becomes                                                         |
| --------------- | --------------------------------------------------------------- |
| `${user.email}` | The reader's email address                                      |
| `${user.id}`    | The reader's user ID                                            |
| `${user.name}`  | The reader's name                                               |
| `${user.roles}` | The names of the reader's roles. Only use it inside `IN (...)`. |

```sql
LOWER(account_manager_email) = LOWER(${user.email})
```

Apply that single rule to **Everyone**, and every account manager sees just their own accounts. When a variable is empty for a particular person, the rule blocks every row for that person.

## Hide columns

Set the **Rule type** to **Column-level rule**, choose the dataset and who the rule covers, then tick the columns under **Columns to hide**. People covered by the rule no longer see those columns in chart editors, previews, exports or AI answers. Any query naming a hidden column is refused, however the name is spelled. Calculated columns derived from a hidden column are hidden as well.

## Test before you switch it on

Open the rule dialog and use **Test as a member**: choose a member, then select **Show what they'd see**. The first rows of the dataset appear exactly as that person would see them, with this rule and all their other active rules in force. If they'd get no rows at all, you'll see **Sees nothing**.

For an overview of who is covered by what, choose **Who's covered** on the **Access rules** page and select a dataset. You get every member, their roles, the row rules that apply to them and the columns kept from them.

## Where rules apply

Askboard writes rules into the query itself, so they're enforced in:

- Charts and boards. That includes public links, embeds and TV screens, which see whatever their chosen role sees. Embeds have one more option: limiting each viewer to rows of their own. [Show each viewer only their own rows](/docs/sharing-and-embedding#show-each-viewer-only-their-own-rows) explains how.
- Options in board filters, and dataset previews.
- Downloads, PDF exports and scheduled digests.
- AI clients connected through MCP, and Ask AI answers.

## SQL and Python editors

These two tools query a connection's tables directly. For that reason, anyone covered by an active rule on a connection's datasets is blocked from querying that connection at all, in the SQL editor or the Python editor. Automation steps that read the connection directly follow the same rule.

If a role genuinely needs raw access, give it **Bypass Row & Column Security for Raw Access**. Its charts and boards remain subject to the rules.

```cards
[Members and roles](/docs/members-and-roles): Most rules are assigned to roles.
[Sharing and embedding](/docs/sharing-and-embedding): Pick the role a public link or embed views data as.
```
