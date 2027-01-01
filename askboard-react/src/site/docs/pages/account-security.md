---
title: 'Manage your profile, password and sign-in security'
navTitle: 'Profile and two-step sign-in'
description: 'Update your name, mobile number and password, protect your account with two-step sign-in from an authenticator app, store recovery codes, and regain access if you forget your password.'
group: 'Your account'
order: 1
updated: '2026-12-26'
---

One account covers you in every workspace you're a member of. Keep your details and password current, and switch on two-step sign-in, so that someone who steals your password still can't get in.

## Open your settings

Click your name in the top-right corner of any page and choose **User Settings** from the menu.

## Change your name, number or password

```steps
## Update your name
Change **Full name**, then choose **Save Changes**.

## Set your mobile number
Enter it in **Mobile number** with your country code at the front, then choose **Save Changes**.

## Pick a new password
Fill in **New password (optional)**. A password must be 12 characters or more and mix at least three of these: lowercase letters, uppercase letters, digits, symbols. Your workspace can insist on a longer one. Next, type your **Current password**, enter the new one again in **Confirm new password**, then save with **Save Changes**.
```

> [!NOTE]
> Once you change your password, every other device you're signed in on is signed out.

### Signed-in devices

The **Signed-in devices** section of **User Settings** lists every browser where you're still signed in, showing its address and when it was last used. **Sign out** ends one session; **Sign out everywhere else** ends all of them apart from the one you're using.

## Turn on two-step sign-in

Two-step sign-in adds a second check: as well as your password, you enter a code from your phone. Any authenticator app that makes time-based codes will do, for example Google Authenticator, Microsoft Authenticator or 1Password.

```steps
## Begin
In **User Settings**, find **Two-step sign-in** and choose **Set up two-step sign-in**. You'll see a QR code, with the same key spelled out under **Can't scan it? Type this key into the app:**.

## Add it to your app
Open your authenticator app, choose **Scan a QR code** and aim it at the screen. If the app can't scan, add an account by hand and type in the key.

## Enter a code
Type the 6-digit code shown in the app and choose **Turn on**. A fresh code appears every 30 seconds.
```

> [!WARNING]
> Treat the QR code and the key as your account's secret. Don't share them, and don't let anyone see them.

## Recovery codes

Turning on two-step sign-in gives you 10 recovery codes, which are shown only once. Each code can stand in for a phone code one time. Choose **Copy** or **Download .txt**, then **I've saved them**. Store them in a password manager or on paper, not only on the phone.

From then on, the card shows the date you switched it on and the number of recovery codes left. For a new set, choose **Make new codes** and enter a code from your app; the previous codes stop working immediately.

Each time you sign in with a recovery code, a banner shows how many you still have, so you can make new ones before you run out.

To switch two-step sign-in off, choose **Turn off** and enter either a code from your app or a recovery code. You can't switch it off if your workspace makes two-step sign-in compulsory.

## Lost your phone

- **With a recovery code**: choose **Use a recovery code** on the sign-in page and enter it. After that, set up two-step sign-in again on the new phone.
- **Without one**: an admin in your workspace can open your account in **Team & roles** and use **Reset two-step sign-in (lost phone)**. You'll set it up again the next time you sign in.

## Forgot your password

Choose **Forgot password?** on the sign-in page and we'll send you an email with a link for setting a new password. The link is valid for 60 minutes. A reset link can also be sent to you by an admin, from **Team & roles**.

You can also sign in without a password: type in your email and pick **Email me a link**. That link can be used once and lasts 15 minutes. If you have two-step sign-in, it still applies.

> [!NOTE]
> Five wrong passwords make that device wait 15 minutes before it can try again. Resetting your password removes the wait. Five wrong two-step codes also pause code entry for 15 minutes, though recovery codes keep working.

## Email and mobile verification

Depending on how Askboard has been set up, you may be asked during sign-up to verify your email, your mobile number, or both of them, using a 6-digit code. If your workspace requires a confirmed email and you haven't confirmed yours, a banner shows **Confirm your email to keep using your workspace.** Choose **Send link** to have the email sent again.

Connecting an AI app such as Claude, or creating a personal API key, also asks you for a code. With two-step sign-in on, use the code from your authenticator app. With it off, pick **Email me a code** and type in the 6-digit code we email you, which stays valid for 10 minutes. If a code arrives that you didn't request, keep it to yourself and change your password.

> [!TIP]
> An admin can make two-step sign-in compulsory for the whole workspace: see [Security and access](/docs/settings-security).

```cards
[Security and access](/docs/settings-security): Make two-step sign-in compulsory and control who can be invited.
[Troubleshooting](/docs/troubleshooting): Help with sign-in and other everyday problems.
```
