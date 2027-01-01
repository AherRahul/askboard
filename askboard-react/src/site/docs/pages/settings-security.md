---
title: 'Security and access settings'
navTitle: 'Security and access'
description: "Make two-step sign-in compulsory, restrict invitations to your company's email domains, and set email verification, minimum password length and how long an idle session lasts."
group: 'Workspace settings'
order: 3
updated: '2026-12-26'
---

**Settings** > **Security & access** controls how people sign in, whom you can invite, and when an idle session ends. You need the **Manage Organization Settings** permission to change anything here. Your edits sit in the **Unsaved changes** bar until you choose **Save changes**.

## Require two-step sign-in

When this is on, every member must enter a code from an authenticator app each time they sign in. Members who haven't set it up yet are prompted to scan a QR code in their app when they next sign in. The card also counts how many members already use two-step sign-in, in the form "4 of 6 members have two-step sign-in on".

```steps
## Use it yourself first
Askboard won't let you require two-step sign-in until you use it yourself. Click your name at the top right, choose **User Settings**, then **Set up two-step sign-in**; [Profile and two-step sign-in](/docs/account-security) walks you through it. If you only just turned it on, sign out and back in with a code, because the switch only becomes available once your current sign-in used a code.

## Make it compulsory
Switch on **Require two-step sign-in**, then choose **Save changes**.
```

> [!TIP]
> Give people notice before turning this on, so their phone is handy at their next sign-in. If a member loses their phone, an admin can reset it from **Team & roles** with **Reset two-step sign-in (lost phone)**, after which the member sets it up again at their next sign-in.

## Allowed invite domains

The **Allowed Invite Domains (Perimeter Security)** card restricts membership to email domains you trust, such as your company's and your partners'. Once you list any domains:

- Inviting someone, or creating a user directly, with an address on an unlisted domain fails immediately with an access policy error.
- Email alerts, digests and emails sent by automations can only reach addresses on the listed domains.

Domains must match exactly. Listing juniper-market.com does not cover mail.juniper-market.com.

| Control                      | Use                                                                                                                                                     |
| ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Add Domain                   | Type a domain (the part after the @), for example juniper-market.com, then press Enter or choose **Add Domain**. The cross next to a domain removes it. |
| Edit as comma-separated list | Paste in or change many domains in one go, then choose **Done**.                                                                                        |
| No domains listed            | People can be invited from any email domain.                                                                                                            |

The list holds up to 50 domains.

## Passwords, verification and sessions

The **Sign-in and sessions** card has three settings:

| Setting                                                           | Effect                                                                                                                                                                                                                                                                                                                                                                               |
| ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Members must confirm their email                                  | On by default. Any member whose email isn't confirmed sees a reminder on every page asking them to confirm it, with **Send link** to have a confirmation link emailed to them.                                                                                                                                                                                                       |
| Minimum password length                                           | The shortest password a member may choose, between 12 and 128 characters (12 by default). Every password also needs at least 3 of the following: lowercase letters, uppercase letters, digits, symbols. The minimum takes effect the next time a password is set, so current passwords carry on working. For a member of several workspaces, the highest minimum among them is used. |
| Idle session timeout (minutes; can only lower the platform limit) | How long a member can be inactive before being signed out: between 5 and 43,200 minutes, with 10,080 (7 days) as the default. It can only cut the app's own limit short, which is 12 hours, or 7 days for anyone who selected **Remember me** at sign-in. For a member of several workspaces, the strictest timeout among them is used.                                              |

```cards
[Profile and two-step sign-in](/docs/account-security): How members set up two-step sign-in.
[Audit trail](/docs/audit-log): Check sign-ins and changes.
```
