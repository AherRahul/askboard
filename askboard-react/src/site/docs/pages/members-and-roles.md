---
title: 'Members, roles and permissions'
navTitle: 'Members and roles'
description: 'Bring people into your workspace, assign roles, build your own roles out of individual rights, and restrict a role to chosen sources, datasets, charts or boards.'
group: 'People and access'
order: 1
updated: '2026-12-26'
---

Members are everyone in your workspace, and roles set what each member is allowed to do. Two roles come built in; add custom ones when your team needs finer control.

## The built-in roles

Askboard ships with two:

| Role   | Rights                                                                                                                               | Usually given to                   |
| ------ | ------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------- |
| admin  | Full control over everything: data, content, members, roles, settings and access rules. An admin can promote other members to admin. | Whoever runs Askboard for the team |
| member | No rights of its own. Pair it with a custom role, for example Analyst or Viewer, that spells out what the person may do.             | All other people                   |

Whoever created the workspace is its owner and shows as **Owner** in the members list. The owner always has full access and can never be removed or switched off. A workspace may have several admins, and Askboard won't let you take away the last active one.

Members can hold several roles at once, and get the combined rights of all of them. Neither built-in role can be edited or deleted.

## Add people

Choose **Team & roles** in the sidebar. The page shows all members, plus every invite still waiting to be accepted.

### Invite by email

```steps
## Start an invite
Choose **Invite user** on **Team & roles**.

## Fill in the details
Type the person's **Email**, choose a **Role**, then select **Send invite**.

## Wait for them to join
An email with a joining link goes to them. If your workspace has no email set up, copy the **Invite link** that appears and pass it on yourself. Each link can be used once and runs out after 7 days.
```

Invites that haven't been accepted show in the members list as **Pending**. From an invite's menu you can **Copy invite link**, **Resend invite** (no more than five times a day) or **Cancel invite**.

The link asks for different things depending on who opens it:

- **New to Askboard**: first and last name, a password and acceptance of the terms, and possibly a mobile number.
- **Already has an account**: the email is already filled in, and they sign in with their existing password.

### Create a user directly

To set up the account yourself, choose **Create user**. The **Create new user** form wants a **Full Name**, an **Email** and an **Initial Role**. After you choose **Create User**, a **Temporary password** is shown a single time, along with the address to **Sign in at**. Copy it, hand it over by a secure route, and ask the person to change it when they first sign in.

If that email already belongs to an account, the person just joins your workspace and uses the password they already have.

> [!NOTE]
> When admins have entered domains in **Allowed Invite Domains (Perimeter Security)** under **Settings** > **Security & access**, only email addresses at those domains can be invited. Your plan may also cap the number of members. Each pending invite counts towards that cap until it's accepted, cancelled or expired.

## Create a custom role

```steps
## Name the role
On **Team & roles**, choose **Roles** and then **Create role** to open the **New role** page. Enter a **Name**, for example Financial analyst, and a brief **Description**.

## Tick its rights
**Rights** are grouped by area, for instance Boards, Charts, Datasets, Sources, Python editor and Automations. Tick each one the role should have; **Search rights...** helps you find a right fast.

## Create it
Choose **Create role** in the bar along the bottom of the page. The new role now appears on the **Roles** page, where you can open it to edit its rights, restrict what it can reach, or delete it.
```

Each custom role has a **Switched on** switch. Turning a role off strips its rights, scopes and access rules from everyone holding it, until you turn it back on. A role used by a public link, an embed or a TV screen can't be deleted.

## What the permissions mean

Most areas come with two rights, and a few have extra ones:

- **Read**: view and open items of that kind, as with **Read Boards**.
- **Manage**: create, edit and delete those items, as with **Manage Charts**.
- **Export**: downloads, split into separate rights: **Export Chart Images**, **Export Aggregated Chart Data**, **Export Raw Chart Rows** and **Export Board Presentation**. This lets a role look at a chart without being able to download the rows behind it.
- **Run**: use a tool, as with **Run SQL**, **Run Python**, **Use Ask AI** or **Connect AI Clients**.

Be careful with one right in particular. **Bypass Row & Column Security for Raw Access** lets people query a connection in the SQL and Python editors even if access rules apply to them. See [Access rules](/docs/row-and-column-security).

> [!TIP]
> To give a role to a member, or to add a right to a role, you must hold every right that role contains. This keeps anyone from granting more access than they have themselves. Admins and the owner are never blocked by this.

## Limit a role to specific resources

Out of the box, a role's rights cover every item of the relevant kind. To narrow a custom role, open it and choose **Limit what it reaches**. Change **Reach** to **Only these** and select the sources, datasets, charts or boards the role may reach.

Reach passes downwards. A role scoped to a source can also reach the datasets built on that source, the charts built on those datasets, and the boards showing those charts. Anything reached this way shows a grey tick with **via** and the name of the item above it. Deleting a scoped item can only shrink what the role reaches, never grow it.

To restrict which rows and columns people see inside a dataset, use [access rules](/docs/row-and-column-security).

## Manage members

Each member's row ends with a menu:

- **Edit user details**: change the name or roles, or switch off **Can sign in**. A member who is inactive can't sign in, but keeps everything they created.
- **Check their access**: shows the person's roles, the full set of rights those roles give, what they can reach, and the access rules that apply to them.
- **Send password reset link**: emails them a link for choosing a new password.
- **Reset two-step sign-in (lost phone)**: use this when a member has lost their phone. Their recovery codes stop working, and they set up two-step sign-in again the next time they sign in.
- **Remove member**: takes the person out of this workspace. Their account itself remains, since they may be in other workspaces. Any AI apps they connected in this workspace are cut off, and what they made stays. To have them back, send a new invite.

You can't remove the owner, and you can't remove yourself.

## Permissions that are switched off

Under **Settings** > **Workspace features**, admins can turn parts of the product off for the whole workspace. While a part is off, nobody holds its rights, not even admins, regardless of their roles. Essential parts can't be turned off. Turning a part on again restores its rights immediately, without any role edits.

```cards
[Access rules](/docs/row-and-column-security): Control the rows and columns each person can see.
[Profile and two-step sign-in](/docs/account-security): Secure your own account with a code from your phone.
```
