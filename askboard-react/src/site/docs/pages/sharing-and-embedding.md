---
title: 'Share, embed and export boards'
navTitle: 'Sharing and embedding'
description: 'Every way to put a board in front of people: access for colleagues, public links with no sign-in, embeds in your own site, TV screens and PDF downloads.'
group: 'Charts and boards'
order: 4
updated: '2026-12-26'
---

Most sharing begins with the **Share** button at the top of a board. The same window also opens from the share icon on the board's card on the **Boards** page.

## Ways to share

- **Link to this view**: **Copy link** gives you an address that opens on your current tab and filters. It works for workspace members who can already open the board.
- **People**: add named colleagues, even ones whose role doesn't cover this board on its own.
- **Public links**: an address that opens with no sign-in, for whoever holds it.
- **Embed**: place the board in a page of a trusted website.

## Share with people in your workspace

Go to the **People** tab and set the level menu to **Can view** or **Can edit**. Start typing in **Add people by name or email** and select the right person from the results. Everyone you add is listed under **People with access**, and their level menu there also holds **Remove access**. Members whose role already covers the board can open it without being added, so the list doesn't show them.

> [!NOTE]
> Adding a person never lifts them above what their role permits. When someone's role has no access to boards at all, the results tell you so and you can't add them. Move them to a role that has that permission first (see [Members, roles and permissions](/docs/members-and-roles)).

## Public links

```steps
## Create the link
Open the **Public links** tab and select **New public link**.

## Decide what visitors see
Pick a role under **Visitors see data as this role**. Whatever that role can reach, its access rules included, is what the link shows. For **Filters on the link**, pick one of three: **Filters stay editable**, **Lock the filters I've set** (this freezes the values the board has at this moment) or **Filters can't be changed**.

## Add limits
Set **Expires** to **In 5 hours** or **In 1 day** for a short life, to **In 5 days**, **In 10 days** or **In 1 month** for a longer one, or to **Never**. You can also set a **Password (optional)**. To allow PDF downloads, turn on **Let visitors download a PDF**.

## Save and copy
Naming the link is optional, and only you see the name. Select **Create link**, then **Copy link** to copy the address.
```

Every link gets a card with its role, expiry, settings and a count of how often it has been opened. **Turn off** on the card pauses a link, and **Turn on** brings it back. If the address has spread wider than you intended, use **Swap for a new link**: you get a fresh address to hand out, and the old one dies straight away. **Delete** removes the link permanently.

> [!WARNING]
> A public link opens for anybody who holds the address, so be careful where you post it. New links start with the admin role selected. Switch to the role with the smallest access that still covers what you want to show. If the address leaks, a password and an expiry date keep the harm small.

## Embed in your site

Go to the **Embed** tab and select **New embed**. An embed behaves much like a public link: it shows what a role you choose can see, and it can have an expiry. In **Trusted sites**, enter each site allowed to show it on its own line, for example `https://intranet.juniper-market.example.com`. Writing `https://*.example.com` covers all subdomains of that site. On any other site the browser refuses to show it.

If the view should never change, turn on **Filters can't be changed**. Select **Create embed**, use **Copy code** to copy the snippet, and paste it into your page.

> [!NOTE]
> An embed's address behaves like a public link, so anyone holding it can open it directly, outside your page. Replace it if it leaks.

## Show each viewer only their own rows

Picture one board inside an app that lots of stores log in to, where every store should see its own sales and nothing else. A single embed handles this. You tell the embed which column records who owns each row, and your server tells it who is viewing. Branches, customers, dealers or any other owner of rows work the same way.

````steps
## Switch it on
When you create the embed, or afterwards on its card, flip the **Limit each viewer to their own rows** switch, then choose a column in **Limit rows by**, for example `store_id`. If some charts lack that column, the form lists them: in this embed they stay empty, so no viewer can see rows that belong to someone else. The form also tells you when the chosen role carries row rules of its own. Those rules keep applying, so choose a role that can read the rows of every store.

## Keep the secret on your server
You'll find the **Embed secret** on the embed's card. Keep it where your server keeps its other secrets, for instance in `DATAVIZ_EMBED_SECRET`. It must never appear in a web page or a mobile app, because anyone who holds it can read every store's rows. **Generate a new secret** swaps in a new one, and any token signed with the old secret is rejected immediately.

## Sign a token for the viewer
While your server builds the page, it creates a short-lived signed token (a JWT, HS256) listing the rows the logged-in person is allowed to see. The card shows this code, with your column already in it, in Node.js, Python and PHP versions:

```text
const jwt = require("jsonwebtoken");

// On your server, for the signed-in user of your page:
const viewerToken = jwt.sign(
  { rows: { store_id: user.storeId } },
  process.env.DATAVIZ_EMBED_SECRET,
  { algorithm: "HS256", expiresIn: "1h" }
);
```

## Add the token to the embed address
Place the token after a `#` in the address, which keeps it out of every server log:

```text
<iframe src="https://askboard.example.com/embed/dashboards/EMBED_ID#viewer=VIEWER_TOKEN" title="Board" width="100%" height="640" style="border:0" loading="lazy" allow="fullscreen"></iframe>
```

## Test it
Type one store's value on the card and select **Open as this viewer**. You get that store's exact view before writing a line of code.
````

### Token contents

| Claim  | What it holds                                                                                                                                                                            |
| ------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `exp`  | The moment the token expires, no more than 24 hours from now. One hour works well.                                                                                                       |
| `rows` | One value per column the embed is limited by, for example `{"store_id": 42}`. For a person with several stores, give a list of up to 1,000 values, for example `{"store_id": [42, 57]}`. |

### When a page outlives its token

One minute before the token expires, the embed posts the message `dataviz:viewer-expiring` to your page. Reply with a fresh token and the board keeps going with no reload. If no reply comes in time, the embed asks the person to reload the page.

```text
// The embed asks for a new token a minute before the old one runs out.
window.addEventListener("message", async (event) => {
  if (event.origin !== "https://askboard.example.com") return;
  if (event.data && event.data.type === "dataviz:viewer-expiring") {
    const token = await fetch("/your/viewer-token").then((reply) => reply.text());
    event.source.postMessage({ type: "dataviz:viewer", token }, event.origin);
  }
});
```

> [!NOTE]
> Viewers have no way to switch to someone else's rows: an edited token, or one signed with a different secret, is rejected. The limit covers every chart, table and filter list, and it stacks with the access rules of the embed's role. Titles and text typed onto the board read the same for all viewers.

## Show boards on a TV

You can loop several boards on a TV, tab after tab, with nobody signed in on the TV itself. All it needs is a web browser, so a TV, a streaming stick or a small computer will work.

````steps
## Open the TV page on the TV
Using the TV's browser, open your usual Askboard address with `/tv` added at the end, like this:

```text
https://askboard.example.com/tv
```

A code made of six letters and numbers appears on the screen. Each code is valid for 10 minutes, and when it expires the TV puts up a new one by itself.

## Add the TV
From your computer or phone, go to **Boards**, open the **...** menu, pick **TV screens** and then **Add a TV**. Enter the **Code on the TV** and a **Name**, Reception for example.

## Pick the boards
Add as many as 20 boards and drag them into playing order. Pick a duration under **Each page stays**, set **Read new numbers every** to how often the TV fetches fresh numbers (5 minutes is the shortest choice), and choose the role under **The TV sees what this role sees**.

## Start playing
Select **Add this TV** and the TV begins within a few seconds. When a tab is taller than the screen, the TV shows it one part at a time.
````

Each workspace can have as many as 5 TVs. After a TV starts playing:

- **Pause it**: turn its switch off in the list. Within a minute the TV stops, and it resumes once you turn the switch back on.
- **Use another TV**: open its menu, choose **Connect a TV** and enter the code shown on the new TV. The previous TV returns to showing a code.
- **No internet**: the screen holds on to the last numbers it fetched and shows how old they are.
- **Remove it**: the TV returns to showing a code. Removing it leaves the boards untouched.

> [!NOTE]
> Anyone in the room can read the TV, so give it a role limited to what those people are allowed to see. If the person who picked the boards leaves the workspace, the TV waits until another member saves its boards again.

## Export to PDF

At the top of the board, select **Download as PDF**. Set the **Paper** size (**A4** or **US Letter**), the **Orientation** and the **Colors** (**As on screen** or **Printer-friendly**). Decide whether to add the **Cover page** and **List the active filters on every page**, then select **Download PDF**. The file shows the board as it is at this moment, with your current tab and filters. Your role must have the **Export Board Presentation** permission.

## Send it on a schedule

To get a board as a PDF in your inbox every week, set up a scheduled digest ([Alerts & digests](/docs/alerts-and-reports) explains how).

```cards
[Alerts & digests](/docs/alerts-and-reports): Email a board on a regular schedule.
[Access rules](/docs/row-and-column-security): Links, embeds and TVs follow the rules of the role they use.
```
