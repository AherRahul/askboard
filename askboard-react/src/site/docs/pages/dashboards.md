---
title: 'Build and use boards'
navTitle: 'Boards'
description: 'Put the charts about one topic on a single page, with shared filters that narrow them all at once. Build it one time and everyone with access sees up-to-date numbers.'
group: 'Charts and boards'
order: 3
updated: '2026-12-26'
---

Each time someone opens a board, its charts read their datasets again, so nobody has to rebuild it to see this week's numbers. You put it together once in edit mode; viewers then explore it with filters, tabs and saved views without changing anything.

## Create a board

```steps
## Start it
In the sidebar choose **Boards**, then **New board**. Have a board that was exported from a different workspace? Open the **...** menu beside **New board**, choose **Import board**, and then pick which dataset each group of charts should use in this workspace.

## Name it
The new board opens in edit mode as Untitled board. Click the name at the top left and type a better one.

## Add charts
The side panel on the right opens on its **Add** tab. Under **Charts**, your saved charts are listed; type in **Search charts...** to find one. Click a chart to add it to the canvas, or drag it to the spot you want. Under **Blocks** you'll find layout pieces: **Header**, **Text**, **Section**, **KPI card**, **Divider** and **Spacer**.

## Save
Choose **Save**, or **Save & close** to save and return to the board. The header shows **Unsaved changes** until then. This browser also holds on to your edits: if the tab closes before you've saved, the editor offers **Restore** when you come back.
```

## Arrange charts

To move a tile, grab its title bar and drag. To resize it, pull on a corner or an edge. The canvas is 12 columns wide, so four tiles three columns wide fill a row. On a phone, tiles stack in a single column in reading order.

Click a tile to open the **Selected** tab of the side panel. There you can:

- set its exact place and size under **Grid position and size**;
- give it a **Title on this board** and a **Description**;
- switch **Show the title** or **Border** off, and choose its **Padding** and **Background**;
- **Duplicate** the tile, or take it off with **Remove**. Removing a tile never deletes the chart itself.

By default a tile only moves into free space and the others stay put. Switch on **Auto-arrange tiles** on the **Board** tab if you'd rather tiles float up to fill gaps while you drag. The same tab has a description for the board and a choice of 10 light themes.

> [!TIP]
> Place the handful of numbers people check first, KPI cards for example, in the top row. Put trends in the middle and detailed tables last.

## Add filters

While editing, open the **Board** tab and choose **Add filter**. In **Add board filter**, give it a **Filter name**, pick the **Dataset** and **Column**, and choose a **Filter type**:

- **Dropdown (Single Select)** or **Dropdown (Multi Select)** for a list of values;
- **Search Filter** to type values;
- **Date range**;
- **Number range**.

You can also set a **Default value**, mark the filter **Locked** so viewers see its value but can't change it, or make it depend on another filter so it only offers the values left after that one. Under **Applies to** keep **Entire board**, or tick the charts it should narrow. A filter only reaches charts whose dataset has a column with the same name; the others ignore it. Use the eye icon next to a filter to hide it from viewers.

Viewers use the filter bar above the charts without editing anything. While a filter is narrowing a chart, the chart shows a **Filtered** badge. Clicking a bar, slice, point or region filters the board's other charts by it too, and a chip in the filter bar shows the click so it can be removed.

## Tabs, saved views and stories

- **Add Tab**: break a large board up into tabs, for example Overview, Regions and Products. A tab's menu can rename, duplicate, move or delete it; deleting a tab removes its tiles but not the charts.
- **Saved Views**: save the current tab and filter choices under a name, such as Europe this quarter, with **Save View**, and return to it in one click. Choose **Set as default** to open the board on that view.
- **Cover page**: switch it on in the **Board** tab for an opening page with the title, a subtitle and an agenda of the tabs.

- **Parameters**: add what-if controls (a slider, a dropdown or an input) that charts read, so viewers can try a scenario such as a 10% price rise. They sit under the filter bar, with **Reset** to go back to the defaults.
- **Story Deck**: with **Add Slide**, capture the current tab, filters and what-if values as a slide, add a line on what the audience should notice, and reorder the slides. **Present** plays them full screen, one slide at a time; Left and Right move, Esc leaves.

## Draft, publish and version history

Every new board begins as a draft. Use the **Draft** switch in the editor's header to publish it once it's ready, or the **DRAFT** badge on its card on the **Boards** page, which publishes in one click.

Every save is kept as a version. On the **Board** tab choose **Versions** to open **Version history**, look at an earlier version, and choose **Restore this version** to bring it back. Restoring adds a new version, so nothing is lost. If someone else saved the board while you were editing, saving tells you and offers to overwrite their version.

## Keep data fresh

Opening a board makes its charts read their datasets, and **Refresh data** makes them read again whenever you ask. To keep a board current without anyone pressing a button, for example on a wall screen, open the **Board** tab, choose **Refresh schedule** and switch on **Refresh on a schedule**. Pick how often (from **Every 15 minutes** to **Every weekday at...**, or **Custom (cron)** at least 15 minutes apart) and the **Time zone**. Each scheduled refresh imports new rows for any imported dataset the board reads, then runs its charts again.

Want several boards to play in turn on a TV? [Show boards on a TV](/docs/sharing-and-embedding#show-boards-on-a-tv) explains how.

## View a board

The buttons along the top of a board:

- **Refresh data**: read the latest numbers now.
- **Fullscreen**: show only the board, with everything else hidden. Handy for presenting or a wall screen.
- **Share**: people, public links and embeds. See [Share, embed and export boards](/docs/sharing-and-embedding).
- **Download as PDF**: get the board as a PDF, exactly as it looks to you, filters included.
- **Presentation mode**: show the cover page and then each tab full screen, one page at a time, with your current filters. It needs a cover page or at least two tabs.
- **Data lineage**: the path from each data source, through its dataset and chart, to this board.
- **Edit board**: appears only for people allowed to change the board.

Hover over a chart to see exact values. Each tile's menu has **Expand**, **View data**, **Refresh data** and **Open chart**, plus **Chart data** and **Dataset rows** to download a CSV when your role allows it.

## See who uses a board

Askboard doesn't keep a usage report for boards yet. The one count it keeps is on each public link and embed, whose card shows how many times it was opened.

```cards
[Share and embed](/docs/sharing-and-embedding): Send a board to colleagues, put it on a site or export it.
[Schedule it as a digest](/docs/alerts-and-reports): Have the board emailed as a PDF each Monday morning.
```
