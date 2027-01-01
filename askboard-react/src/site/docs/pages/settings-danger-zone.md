---
title: 'Danger zone and encryption keys'
navTitle: 'Danger zone and keys'
description: 'Who can suspend or permanently delete a workspace and what follows, plus how the key protecting your stored passwords and tokens is managed and rotated.'
group: 'Workspace settings'
order: 7
updated: '2026-12-26'
---

Two actions in **Settings** > **Danger zone** hit every member of the workspace at the same moment: suspending it and deleting it. **Encryption keys** are covered here as well; it's where the key that encrypts your stored passwords and tokens is looked after.

## Who can use the danger zone

The **Suspend or delete this workspace** card has two rows, **Suspend workspace** and **Permanently delete workspace**, each with its own button. Both buttons stay greyed out for everyone, admins and the owner included, until Askboard support allows a particular member to use them. Suspending and deleting are allowed separately.

This isn't a permission in any role, so it can't be given under **Team & roles**. Members who may use neither button see "Only members Askboard support has allowed to suspend or delete this workspace can use these."

## Suspend the workspace

Choosing **Suspend Workspace** cuts off all access to the workspace immediately, for example while you investigate a security problem. Nothing in the workspace is changed or deleted, and a suspension can be reversed.

```steps
## Choose Suspend Workspace
In the **Suspend workspace** row, choose **Suspend Workspace**.

## Give a reason
In **Reason**, say why you're suspending it, in 10 to 500 characters.

## Confirm with the name
In **Type the workspace name to confirm**, type the name shown under the field exactly, with the same capital letters. Then choose **Suspend workspace**.
```

Everyone is signed out straight away, you included, and the sign-in page tells you the workspace is suspended. While it stays suspended, anyone who tries to sign in sees "This workspace is suspended. Contact your admin.", invitations can't be accepted, and connected AI apps are turned away. The suspension and its reason are recorded in the [Audit trail](/docs/audit-log).

> [!WARNING]
> Suspending locks admins out too, so nobody can lift a suspension from inside the workspace. To reactivate it, contact Askboard support.

## Delete the workspace

> [!WARNING]
> Deleting can't be undone. It destroys every dataset, chart, board, run history entry and setting in the workspace, along with the files uploaded to it. Export anything you need first.

```steps
## Choose Delete Workspace
In the **Permanently delete workspace** row, choose **Delete Workspace**.

## Confirm
Type the workspace's exact name in **Workspace name**, and why you're deleting it in **Reason for deleting** (10 to 500 characters). Then choose **Delete workspace**.
```

Everyone is signed out at once, and you're taken to the main sign-in page, because the workspace's address stops working. The rest of the removal finishes in the background.

- People's own accounts aren't deleted, so anyone who belongs to another workspace can still sign in there.
- The workspace's address can't be used by a new workspace for 30 days.
- Askboard keeps a record of who deleted the workspace, when and why.

## Encryption keys

Passwords and other secrets for your database connections are encrypted before they're stored. So are the passwords and tokens on the [Integrations](/docs/settings-integrations) page, your Ask AI provider keys, and credentials saved in automation steps. Each workspace has its own key for this, and that key is in turn protected by a master key held by the server Askboard runs on.

The settings are on the **Encryption keys** tab, which you reach from **Access rules** in the sidebar. Viewing needs the **Read Encryption keys** permission, and changing settings or rotating the key needs **Manage Encryption keys**. Without it, the fields and buttons are locked.

| Setting            | What it means                                                                                                                                                                                                                                              |
| ------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Key Provider**   | Where the master key lives. **Application Key**, the key of the server Askboard runs on, is the only choice that works today. **AWS KMS**, **GCP KMS**, **Azure Key Vault** and **HashiCorp Vault** are listed but marked **Not available in this build**. |
| **Rotation Days**  | How many days to wait between automatic rotations, from 1 to 3,650. A new workspace starts at 90.                                                                                                                                                          |
| **Key ID / Alias** | A name for the key, 1 to 120 characters. With **Application Key** it's a label for your own records.                                                                                                                                                       |

Choose **Save Settings** to keep changes to these three. This tab doesn't use the **Unsaved changes** bar.

### Rotate the key

Choose **Rotate Now**, then **Rotate now** to confirm. A new key is made, and every stored secret is encrypted again with it in the background. Connections keep working throughout: the old key still opens secrets until the rotation is complete. While it runs, the button reads **Rotating...**, and when it's done you're told how many connections were re-encrypted. Only one rotation can run at a time.

If a rotation fails, the page says "The last rotation failed. Try again." Connections keep working with the current key in the meantime.

Once a day, Askboard also rotates the key of any workspace whose next rotation date has passed. That date is the last rotation plus **Rotation Days**, so a key that has never been rotated has no date yet. Choose **Rotate Now** once to start the schedule. Once there is a date, changing **Rotation Days** moves it to match.

Changes to these settings and every rotation are recorded in the [Audit trail](/docs/audit-log). Automatic rotations are recorded as done by the system.

### Status cards

The cards beside the settings show the key's state:

| Card                      | What it shows                                                                                                                                                      |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **Status**                | **Healthy**. **Rotation due** once the next rotation date has passed. **Needs attention** if a stored connection secret can't be opened with the workspace's keys. |
| **Master Key**            | **Configured**, or **Missing** if the server has no master key set up.                                                                                             |
| **Protected Connections** | How many connections' secrets open correctly, out of all your connections. A file connection with no secrets counts as protected.                                  |
| **Last Rotation**         | When the key was last rotated, or a dash if it never has been.                                                                                                     |
| **Next Rotation**         | When the next automatic rotation is due, or a dash before the first rotation.                                                                                      |

If **Status** says **Needs attention** or **Master Key** says **Missing**, contact Askboard support.

For what you see when you edit a connection's saved password, see [How credentials are protected](/docs/connect-a-database#how-credentials-are-protected).

```cards
[Audit trail](/docs/audit-log): Every change and who made it, including suspensions and key rotations.
[Security and access](/docs/settings-security): Two-step sign-in, passwords and sessions.
[Connect a database](/docs/connect-a-database): Add a connection and see how its credentials are kept.
[Integrations](/docs/settings-integrations): Email, Slack, WhatsApp and AI services.
```
