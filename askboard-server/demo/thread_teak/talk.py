"""Thread & Teak's Team chat and board comments, February 2025 to December 2026, in the people's own words.

Two kinds of messages:

- MESSAGES and BOARD_COMMENTS are written by hand: the story (setting up Askboard, the sales, the Kolkata floods,
  the denim fault, the 2026 Big Festive Sale, people joining and leaving). Numbers quoted are the sample data's own.
- routine(facts) makes the everyday traffic from the sample data itself: the Monday on-time post in #supply-chain,
  the weekly spend, tickets, platform and category notes, month-end closes, sale announcements and wraps, daily
  sale summaries, app releases, welcomes, data requests and the data crew's Monday plan. history.py reads the
  numbers (facts) from the sample databases and files, so every figure is real.

history.py posts everything in time order through Askboard's own chat service, as the person who wrote it, with
the clock set to the moment given here (India time). `@Firstname` becomes a real mention and `@all` an @all; other
@handles (creators on Instagram) stay plain text. A fifth item puts a board chart card under the message.
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from typing import Any

# Channels: name -> (owner, created, topic, private, members besides the owner). #general exists from the first
# day and everyone is in it. A member is added when they join the company (or when the channel opens, if later).
CHANNELS: dict[str, tuple[str, str, str, bool, list[str]]] = {
    "leadership": ("Harish Kamath", "2025-02-17 10:15", "Founders and department heads. Weekly numbers, hiring, "
                   "plans.", True, ["Lavanya Subramaniam", "Meera Iyer", "Manoj Yadav", "Tanya Fernandes",
                                    "Rekha Venkatesh"]),
    "data-requests": ("Meera Iyer", "2025-02-24 10:20", "Ask the data team for a dataset, chart or fix. Say what it "
                      "is for and by when.", False, ["Zoya Mirza", "Prakash Iyengar", "Neeraj Goyal",
                                                     "Varun Saxena"]),
    "supply-chain": ("Manoj Yadav", "2025-03-03 10:50", "Warehouses, couriers, delivery promises, RTO and stock.",
                     False, ["Zoya Mirza", "Prakash Iyengar", "Sunil Patil", "Partha Dutta"]),
    "growth-marketing": ("Tanya Fernandes", "2025-04-14 10:20", "Spend, installs, creators, coupons and sale plans.",
                         False, ["Siddharth Rao", "Varun Saxena", "Meera Iyer"]),
    "customer-experience": ("Rekha Venkatesh", "2025-05-05 10:30", "Tickets, CSAT, returns and refunds.", False,
                            ["Zoya Mirza", "Meera Iyer", "Imran Shaikh"]),
    "category-team": ("Ira Bhattacharya", "2025-06-02 11:30", "Category heads and the category analysts.", False,
                      ["Kunal Ahuja", "Zoya Mirza", "Shreya Banerjee", "Divya Nair"]),
    "product-app": ("Aniket Deshpande", "2025-08-04 11:40", "The Android and iOS apps and the website: funnel, "
                    "releases.", False, ["Varun Saxena", "Zoya Mirza"]),
    "big-festive-sale-2025": ("Zoya Mirza", "2025-09-22 10:30", "Big Festive Sale 2025, 26 Sep to 19 Oct: daily "
                              "numbers and issues.", False,
                              ["Tanya Fernandes", "Siddharth Rao", "Manoj Yadav", "Sunil Patil", "Partha Dutta",
                               "Rekha Venkatesh", "Aniket Deshpande", "Varun Saxena", "Harish Kamath",
                               "Meera Iyer"]),
    "diwali-2026-war-room": ("Zoya Mirza", "2026-10-05 10:35", "Big Festive Sale 2026, 16 Oct to 6 Nov: live "
                             "numbers, issues and decisions.", False,
                             ["Tanya Fernandes", "Siddharth Rao", "Manoj Yadav", "Sunil Patil", "Partha Dutta",
                              "Rekha Venkatesh", "Imran Shaikh", "Aniket Deshpande", "Varun Saxena", "Meera Iyer",
                              "Harish Kamath", "Kunal Ahuja", "Ira Bhattacharya"]),
}  # fmt: skip

# Channels archived once their job was done: name -> (who archived it, when).
ARCHIVED = {"big-festive-sale-2025": ("Zoya Mirza", "2025-10-24 17:00")}

# Direct messages and group DMs: key -> (who opened it, when, everyone in it at the start, [(added later, when)]).
DIRECT: dict[str, tuple[str, str, list[str], list[tuple[str, str]]]] = {
    "meera-prakash": ("Meera Iyer", "2025-02-04 11:30", ["Meera Iyer", "Prakash Iyengar"], []),
    "meera-zoya": ("Meera Iyer", "2025-02-10 10:45", ["Meera Iyer", "Zoya Mirza"], []),
    "data-crew": ("Meera Iyer", "2025-02-11 10:00", ["Meera Iyer", "Zoya Mirza", "Prakash Iyengar"],
                  [("Varun Saxena", "2025-04-07 10:30")]),
    "meera-harish": ("Harish Kamath", "2025-02-17 11:30", ["Harish Kamath", "Meera Iyer"], []),
    "lavanya-neeraj": ("Lavanya Subramaniam", "2025-02-25 11:55", ["Lavanya Subramaniam", "Neeraj Goyal"], []),
    "meera-lavanya": ("Lavanya Subramaniam", "2025-03-05 16:00", ["Lavanya Subramaniam", "Meera Iyer"], []),
    "warehouses": ("Manoj Yadav", "2025-06-16 12:00", ["Manoj Yadav", "Sunil Patil", "Partha Dutta"], []),
    "siddharth-varun": ("Siddharth Rao", "2025-04-21 15:45", ["Siddharth Rao", "Varun Saxena"], []),
    "ira-shreya": ("Ira Bhattacharya", "2025-09-22 11:35", ["Ira Bhattacharya", "Shreya Banerjee"], []),
    "cx-data": ("Rekha Venkatesh", "2026-10-28 11:30", ["Rekha Venkatesh", "Imran Shaikh", "Zoya Mirza"], []),
}  # fmt: skip

EXEC, SUPPLY, CATEGORY = "Executive overview", "Supply chain & delivery", "Category performance"
WAR, CX, APPS, GROWTH = (
    "Diwali 2026 sale war room",
    "Returns & customer experience",
    "App & funnel",
    "Growth & marketing",
)
FINANCE = "Finance"

# (conversation, who, when, text[, (board, chart)])
MESSAGES: list[tuple] = [
    # --- #general ---
    ("general", "Meera", "2025-02-03 10:30", "Hello and welcome to Askboard, our new home for numbers. The data team "
     "is setting it up this month: sources and the first datasets, then boards. Ping me here if you can't sign in."),
    ("general", "Harish", "2025-02-17 09:50", "Thanks Meera. Leadership is in from today. One request to every head: "
     "by the end of March each weekly review should run off a board here, not off spreadsheets on mail."),
    ("general", "Lavanya", "2025-02-17 10:05", "+1. Finance moves the month-end pack here once the payments dataset "
     "is ready."),
    ("general", "Meera", "2025-02-27 17:10", "The Executive overview board is live: GMV, orders, COD share and the "
     "trend since January 2025 in one place. Leadership gets it as a PDF every Monday at 9 from next week.",
     (EXEC, "GMV by month")),
    ("general", "Harish", "2025-02-27 17:25", "Looks good. Nice to see February without waiting for the Friday mail."),
    ("general", "Meera", "2025-03-07 17:00", "Heads up: access rules are on from today. Warehouse managers see their "
     "own FC, and customer phone numbers and emails are hidden outside care, finance and supply chain. More rules "
     "come as teams join. If something you need is hidden, tell me."),
    ("general", "Meera", "2025-03-10 10:30", "Quick guide for everyone joining: boards are where the numbers live, "
     "Team chat is here, and for a new chart or dataset ask in #data-requests. Please ask us before making your own "
     "copy of a board."),
    ("general", "Rekha", "2025-05-05 11:45", "Customer experience is in. Ticket numbers on a board soon, I hope!"),
    ("general", "Manoj", "2025-06-02 12:30", "Hyderabad FC is live from today, our fifth fulfilment centre. South "
     "India orders get a day faster."),
    ("general", "Shreya", "2025-09-15 12:40", "Hello! Shreya here, category analyst. I'll be building the category "
     "views with Zoya."),
    ("general", "Gautam", "2026-01-12 12:15", "Hi all, Gautam from the agency side. Working with Siddharth on "
     "performance marketing and creators till July."),
    ("general", "Aniket", "2026-03-12 11:00", "@all App 5.0 is out on Android and iOS: new search, one-tap UPI, saved "
     "sizes and a two-step checkout. Please update and tell #product-app what breaks."),
    ("general", "Shreya", "2026-06-26 17:10", "Today is my last day here. Thank you all for a great nine months, "
     "especially the category team. The category board is with Zoya now."),
    ("general", "Ira", "2026-06-26 17:20", "All the best Shreya! The denim analysis was a lifesaver."),
    ("general", "Meera", "2026-06-26 17:25", "Thank you Shreya. Her saved queries and Python scripts stay in the "
     "workspace."),
    ("general", "Partha", "2026-07-08 10:00", "Kolkata FC update: heavy rain and waterlogging around the hub. "
     "Deliveries in the city are running two to three days late this week."),
    ("general", "Siddharth", "2026-07-31 17:45", "Gautam's agency contract ends today and his Askboard sign-in is "
     "switched off from this evening. Creator payout questions to me from now on."),
    ("general", "Zoya", "2026-10-05 10:45", "The festive sale war room is #diwali-2026-war-room. Everyone working the "
     "sale, please join. The board comes next week."),
    ("general", "Harish", "2026-10-17 10:15", "@all Day one of the Big Festive Sale: 13.2 lakh GMV and 734 orders, "
     "our biggest day ever. Thank you everyone, especially the warehouse teams who worked through the night."),
    ("general", "Manoj", "2026-10-17 10:40", "Thanks Harish. Bhiwandi and Gurugram are on double shifts till Diwali."),
    ("general", "Tanya", "2026-11-09 10:30", "Sale wrap: 1.73 crore GMV against a plan of 1.63 crore, up 59% on last "
     "year. Full story on the war room board, After the sale tab."),
    ("general", "Lavanya", "2026-11-09 10:45", "Great work all. October close is on Thursday, please get vendor bills "
     "in."),
    ("general", "Aniket", "2026-11-24 12:00", "App 5.3 is rolling out on Android and iOS today. Wishlists now remember "
     "your size, and the size chart opens from the product photo."),
    ("general", "Divya", "2026-12-18 15:40", "Nandini Rao joins in January as Category Head for Beauty. Her invite is "
     "out, she will see Beauty from day one."),
    ("general", "Manoj", "2026-12-22 11:20", "Farhan, our Hyderabad FC manager, is getting Askboard too. Invite sent "
     "today."),
    ("general", "Tanya", "2026-12-23 10:00", "Year-End Sale is live from today till the 31st, up to 60% off."),
    ("general", "Harish", "2026-12-24 18:00", "Merry Christmas everyone, and thank you for a record year. See you in "
     "2027."),
    # --- #leadership (private) ---
    ("leadership", "Harish", "2025-02-17 10:20", "Private channel for the leadership team. Weekly numbers, hiring and "
     "anything not ready for everyone."),
    ("leadership", "Lavanya", "2025-02-17 10:35", "Can the investor update pack come from Askboard this quarter?"),
    ("leadership", "Meera", "2025-02-17 10:50", "Yes. Executive overview by the end of February, with a Monday "
     "digest."),
    ("leadership", "Harish", "2025-03-03 09:40", "Executive overview is good. One ask: GMV for the financial year "
     "too, not only the calendar year."),
    ("leadership", "Meera", "2025-03-03 10:00", "Executive stays on the calendar year for the sale story. The Finance "
     "board will have GMV this financial year, month by month."),
    ("leadership", "Harish", "2025-10-20 10:00", "Big Festive Sale 2025 closed at 1.09 crore. Good first festive "
     "season on Askboard. Next year we plan it on the boards from day one."),
    ("leadership", "Harish", "2026-06-29 18:00", "Shreya has left. @Meera please make sure the category board is "
     "owned by Zoya now."),
    ("leadership", "Meera", "2026-06-29 18:10", "Done, and her access is removed. Her work stays in the workspace."),
    ("leadership", "Tanya", "2026-10-06 12:00", "Festive sale plan is 1.63 crore. I think we can do 1.75."),
    ("leadership", "Lavanya", "2026-10-06 12:15", "Let's keep 1.63 as the plan. Cash flow is planned on it."),
    ("leadership", "Harish", "2026-10-21 21:30", "Ahead of plan after six days. On-time delivery is the worry. "
     "@Manoj?"),
    ("leadership", "Manoj", "2026-10-21 21:50", "77% last week and lower this week. Extra pickups from Thursday, and "
     "customers get a delay SMS."),
    ("leadership", "Rekha", "2026-10-22 10:00", "Tickets are more than double September, mostly where is my order. "
     "CSAT is holding around 3.9."),
    ("leadership", "Harish", "2026-11-09 11:00", "1.73 crore, 6% over plan. Well done all. On-time needs a proper plan "
     "before the January end of season sale."),
    ("leadership", "Manoj", "2026-11-09 11:20", "I'll bring a peak plan by 15 December: more courier partners and a "
     "third shift at Gurugram."),
    ("leadership", "Lavanya", "2026-11-23 10:30", "The Finance board has what-if sliders now: next year's GMV at the "
     "growth you pick, and the COD to UPI move. Please try them before Thursday's planning meeting."),
    ("leadership", "Tanya", "2026-11-23 10:50", "25% growth looks right for us. Home & living can do more."),
    ("leadership", "Manoj", "2026-12-15 17:30", "Peak plan for 2027 is on mail. In short: two more couriers, a third "
     "shift at Gurugram, and a Kolkata flood plan from June."),
    ("leadership", "Harish", "2026-12-15 17:50", "Approved. Lavanya, please budget it."),
    ("leadership", "Harish", "2026-12-24 17:00", "December is at 74 lakh with a week to go. 2026 closes just above 10 "
     "crore GMV."),
    ("leadership", "Lavanya", "2026-12-24 17:15", "Against 7.3 crore in 2025, so up about 39%. Good year."),
    ("leadership", "Harish", "2026-12-24 17:30", "@Meera can we have a 2027 targets board ready for the first "
     "leadership call of January? GMV, on-time and CSAT against the plan."),
    # --- #growth-marketing ---
    ("growth-marketing", "Tanya", "2025-04-14 10:25", "Channel for growth and performance marketing: spend, installs, "
     "creators, coupons and sale plans."),
    ("growth-marketing", "Siddharth", "2025-04-15 10:40", "Hi all. @Varun can we get the Monday spend tracker into "
     "Askboard?"),
    ("growth-marketing", "Varun", "2025-04-17 12:00", "Done. The Marketing spend dataset has paid media by channel, "
     "influencers by tier and offline by medium."),
    ("growth-marketing", "Varun", "2025-05-02 17:10", "Growth & marketing board is up: spend by channel, ROAS, the "
     "paid media funnel and where our customers live.", (GROWTH, "Return on ad spend by paid channel")),
    ("growth-marketing", "Siddharth", "2025-05-02 17:30", "Thanks Varun. Can it default to this financial year?"),
    ("growth-marketing", "Varun", "2025-05-02 17:45", "It does: April onwards unless a chart says otherwise."),
    ("growth-marketing", "Gautam", "2026-01-13 12:30", "Hello! I'll keep the creator sheet updated weekly. Is the "
     "Influencer campaigns file the source?"),
    ("growth-marketing", "Varun", "2026-01-14 15:20", "Yes, the Influencer campaigns upload, and a dataset on it from "
     "today. Send me the CSV each week and I'll load it."),
    ("growth-marketing", "Gautam", "2026-01-22 15:00", "Creator fees against revenue: nano and micro creators give the "
     "best return per rupee, macro creators are mostly reach.", (GROWTH, "Creators: fee against revenue")),
    ("growth-marketing", "Tanya", "2026-01-22 15:20", "Good. For the summer end of season sale let's put 70% of the "
     "creator budget on micro and mid-tier."),
    ("growth-marketing", "Siddharth", "2026-07-29 16:00", "@Gautam please hand over the creator contacts and the "
                                                          "payout "
     "sheet before Friday."),
    ("growth-marketing", "Gautam", "2026-07-29 16:20", "Sure, by tomorrow afternoon. It has been a good run, thanks "
     "team."),
    ("growth-marketing", "Gautam", "2026-07-31 15:00", "Handover done, the sheet is with Siddharth. Signing off!"),
    ("growth-marketing", "Tanya", "2026-07-31 15:10", "Thank you Gautam, all the best."),
    ("growth-marketing", "Siddharth", "2026-09-11 16:40", "Google Shopping has the best return again this financial "
     "year. YouTube is lowest."),
    ("growth-marketing", "Tanya", "2026-09-11 16:55", "YouTube is brand, not performance. But let's cap it for the "
     "festive month."),
    ("growth-marketing", "Tanya", "2026-10-06 11:15", "Festive sale plan: 1.63 crore GMV over 22 days. Last year's "
                                                      "sale "
     "did 1.09 crore. Paid budget is up 40%."),
    ("growth-marketing", "Siddharth", "2026-10-06 11:40", "Meta and Google Shopping get most of the increase. App "
     "install ads only in the first week."),
    ("growth-marketing", "Siddharth", "2026-10-14 12:10", "Creator posts are lined up for the sale, mostly Instagram "
     "reels, each creator with their own coupon code."),
    ("growth-marketing", "Siddharth", "2026-10-19 10:30", "First three days: Google Shopping ROAS holding, Meta "
                                                          "dipping "
     "a bit as CPMs went up."),
    ("growth-marketing", "Tanya", "2026-10-19 10:45", "Expected. Meta for retargeting only from Wednesday."),
    ("growth-marketing", "Tanya", "2026-11-02 11:00", "@Varun how many new customers did we get in October?"),
    ("growth-marketing", "Varun", "2026-11-02 11:20", "1,669 first orders in October against 603 in September. Our "
     "best month for new customers this year."),
    ("growth-marketing", "Siddharth", "2026-11-09 12:00", "Post-sale: spend is back to normal from today."),
    ("growth-marketing", "Siddharth", "2026-11-16 15:30", "Creator sheet updated with the sale results. @delhinotes81 "
     "and @denimdiaries14 brought in the most revenue."),
    ("growth-marketing", "Tanya", "2026-11-23 11:10", "Wedding Edit runs till the 30th. Siddharth, search only, no "
     "social."),
    ("growth-marketing", "Tanya", "2026-12-14 11:30", "Year-End Sale from 23 Dec. Smaller budget, mostly retargeting "
     "and app push. @Varun can we see push campaign results on a board?"),
    ("growth-marketing", "Varun", "2026-12-14 12:00", "Push campaigns are in the App analytics source already. I'll "
     "add a chart in January, after the Year-End Sale."),
    ("growth-marketing", "Siddharth", "2026-12-21 10:15", "Meta stays off till the 23rd, then retargeting only for "
     "the Year-End Sale."),
    ("growth-marketing", "Tanya", "2026-12-23 11:00", "Year-End Sale is live. Fingers crossed. @Meera can the 2027 "
     "plan board have spend against GMV by month?"),
    # --- #data-requests ---
    ("data-requests", "Meera", "2025-02-24 10:25", "Post requests for datasets, charts or fixes here. Please say what "
     "decision it is for and by when. Zoya and Prakash pick them up."),
    ("data-requests", "Neeraj", "2025-02-26 11:30", "Request: payments by method with gateway fees and COD handling "
     "fees, monthly. For the February close if possible. @Zoya"),
    ("data-requests", "Zoya", "2025-02-26 11:50", "Sure. You have dataset rights now, so let's build it together on "
     "Tuesday. Refunds in the same one?"),
    ("data-requests", "Neeraj", "2025-02-26 12:05", "Yes please, refunds and net received."),
    ("data-requests", "Neeraj", "2025-03-04 11:40", "Payments dataset is there, thanks Zoya! COD costs us far more per "
     "thousand collected than I thought. UPI costs nothing."),
    ("data-requests", "Manoj", "2025-03-04 12:10", "Request from supply chain: shipments with the promised date and "
     "the delivered date, so we can see on-time by warehouse and courier. Also RTO. @Zoya @Prakash"),
    ("data-requests", "Zoya", "2025-03-05 15:40", "Done, the Shipments dataset is up. On time means delivered on or "
     "before the promised date."),
    ("data-requests", "Manoj", "2025-03-05 16:05", "Checked Bhiwandi for February against the courier reports: it "
     "matches."),
    ("data-requests", "Manoj", "2025-03-26 11:00", "Can the supply chain board refresh before 6 am? The warehouse call "
     "is at 9 and we print it."),
    ("data-requests", "Zoya", "2025-03-27 11:05", "Done, it refreshes at 6 every morning."),
    ("data-requests", "Siddharth", "2025-04-16 15:00", "Why can't I see margin on Order lines? It says the column is "
     "hidden."),
    ("data-requests", "Meera", "2025-04-16 15:20", "That's the cost and margin rule from last Friday. Growth sees GMV "
     "and discounts, not buying cost. If a campaign needs margin, ask Zoya for the number."),
    ("data-requests", "Siddharth", "2025-04-16 15:25", "Ok, fair. And the SQL editor won't let me query the Shop "
     "database at all?"),
    ("data-requests", "Meera", "2025-04-16 15:40", "Yes: when a rule covers you on a source, the SQL editor won't "
     "query that source directly, otherwise the rule could be skipped. The spend tracker works as before."),
    ("data-requests", "Siddharth", "2025-04-22 10:10", "Need ROAS by channel and month from the tracker."),
    ("data-requests", "Varun", "2025-04-22 10:40", "It's on the Marketing spend dataset. You also have a saved query, "
     "ROAS by channel and month, from yesterday."),
    ("data-requests", "Rekha", "2025-05-05 12:20", "Can we get the help desk tickets in? It exports a SQLite file "
     "every night."),
    ("data-requests", "Prakash", "2025-05-06 15:20", "Uploaded as Support desk tickets this afternoon. @Zoya can you "
     "make the dataset?"),
    ("data-requests", "Zoya", "2025-05-07 14:30", "Support tickets dataset done: first reply in minutes, time to "
     "solve in hours, CSAT where the customer gave one."),
    ("data-requests", "Rekha", "2025-05-07 15:00", "Thanks Zoya. Can I see tickets by warehouse too?"),
    ("data-requests", "Zoya", "2025-05-07 15:20", "warehouse_code is a column already, you can filter on it."),
    ("data-requests", "Zoya", "2025-06-11 12:20", "Category monthly scorecard is now copied into Askboard every "
     "morning at 6:30, so the category numbers open fast."),
    ("data-requests", "Aniket", "2025-08-11 16:30", "Request: the app funnel by app version. I want to show "
     "leadership where people drop off."),
    ("data-requests", "Varun", "2025-08-11 17:00", "App sessions has the app version and every funnel step. I'll put "
     "a funnel on a board for you."),
    ("data-requests", "Prakash", "2025-09-19 18:30", "Order lines and Shipments are now copied into Askboard every "
     "morning, at 6:00 and 6:15. Boards on them will open much faster in the sale."),
    ("data-requests", "Ira", "2025-09-22 11:00", "Can we see sales by subcategory against last year? Kids especially. "
     "@Shreya"),
    ("data-requests", "Shreya", "2025-09-22 11:30", "Yes, the category scorecard has growth on last year. I'll put it "
     "on a category board in two weeks."),
    ("data-requests", "Divya", "2026-03-04 10:15", "Is there a way to see stock by warehouse for Home & living?"),
    ("data-requests", "Prakash", "2026-03-04 14:55", "Stock by warehouse has it, from the Monday counts, with days of "
     "cover. It's on the Supply chain & delivery board too."),
    ("data-requests", "Varun", "2026-04-02 12:45", "@Aniket ran it in the Python editor: app 5 lifted conversion on "
     "Android from 2.8% to 4.5% and on iOS from 3.6% to 5.0%, and the test says it's not luck. The script is App 5.0 "
     "conversion lift, tested."),
    ("data-requests", "Aniket", "2026-04-02 13:05", "Superb, using this in Friday's product review."),
    ("data-requests", "Imran", "2026-10-28 11:30", "During the sale we're getting a lot of COD parcels back. Can we "
                                                   "get "
     "a list of COD orders from risky pincodes before they are shipped?"),
    ("data-requests", "Zoya", "2026-10-29 16:20", "Started: the Python script COD pincodes most likely to come back "
     "ranks pincodes by RTO, smoothed so tiny pincodes don't jump to the top. @Prakash can we make it a daily "
     "automation?"),
    ("data-requests", "Prakash", "2026-10-29 16:45", "Yes, after the sale peak. I'll mail the list to care and supply "
     "chain every morning."),
    ("data-requests", "Prakash", "2026-11-10 17:20", "COD call list automation is live from tomorrow, 7 am. The first "
     "run failed on a column name, the next two on Postgres numbers arriving as Decimal; both fixed and the fourth "
     "run went through."),
    ("data-requests", "Imran", "2026-11-11 09:40", "Got today's list. The team is calling them before noon."),
    ("data-requests", "Rekha", "2026-11-12 10:15", "Can we have CSAT by agent team on the CX board?"),
    ("data-requests", "Zoya", "2026-11-12 11:00", "You have a saved query for it, CSAT by agent team, last 90 days. "
     "Want it on the board as well?"),
    ("data-requests", "Rekha", "2026-11-12 11:10", "The saved query is enough for now, thanks."),
    ("data-requests", "Neeraj", "2026-11-20 10:30", "Is our definition of GMV written down somewhere? The auditors "
     "asked."),
    ("data-requests", "Meera", "2026-11-20 11:10", "Yes, in the Data glossary under the Shop database's orders table, "
     "with the other business terms: GMV, AOV, RTO, FC, Teak Club. Verified answers cover the common questions."),
    ("data-requests", "Varun", "2026-12-02 10:30", "Added a verified answer: on-time delivery last month. November "
     "was 81%, the sale's first week pulled it down."),
    ("data-requests", "Kunal", "2026-12-15 12:00", "Can someone check Men's fashion returns for November? Feels high "
     "after the Wedding Edit."),
    ("data-requests", "Zoya", "2026-12-15 14:30", "Checked: 9.9% of items in November, a bit under the year's 10.8%. "
     "Nothing unusual by reason either."),
    ("data-requests", "Manoj", "2026-12-22 11:30", "@Prakash please add Farhan to the low stock mail once he accepts "
     "the invite."),
    ("data-requests", "Prakash", "2026-12-22 11:45", "Will do."),
    # --- #category-team ---
    ("category-team", "Ira", "2025-06-02 11:35", "Channel for the category heads and analysts. Kunal and Zoya added."),
    ("category-team", "Kunal", "2025-06-02 17:20", "Checked: I only see Men's fashion and Footwear in Order lines. "
     "Works."),
    ("category-team", "Ira", "2025-06-02 17:35", "Same, Women's fashion and Kids for me."),
    ("category-team", "Zoya", "2025-06-04 12:30", "Products dataset is up: every SKU with brand, category, price and "
     "launch date."),
    ("category-team", "Shreya", "2025-10-08 17:10", "Category performance board is up: the overview, and brands and "
     "products on their own tab.", (CATEGORY, "Category group ranking by month")),
    ("category-team", "Zoya", "2025-10-09 11:20", "Note: each of you sees only your own groups on this board, because "
     "of the access rule."),
    ("category-team", "Divya", "2026-03-02 11:20", "Thanks Ira. First ask: Home & living by subcategory, it has grown "
     "every month this year."),
    ("category-team", "Shreya", "2026-06-05 16:40", "@Kunal saved a query, Rivet & Row slim fit returns by reason. "
     "Size too small is most of May and early June, as you said."),
    ("category-team", "Kunal", "2026-06-05 17:00", "Yes, the May lot. The waist was cut a size small. We're pulling it "
     "this month and fixing the size chart."),
    ("category-team", "Shreya", "2026-06-09 15:30", "Reviews say the same: runs small jumps in May and June. The "
     "script is in the Python editor."),
    ("category-team", "Kunal", "2026-06-09 15:50", "Good. I want this on the category board so the brand team sees "
                                                   "it."),
    ("category-team", "Shreya", "2026-06-26 16:50", "Handing over: my saved queries and the denim script stay in the "
     "workspace, and Zoya has the context."),
    ("category-team", "Zoya", "2026-06-26 17:00", "Got it, thanks Shreya. Category asks to me from Monday."),
    ("category-team", "Divya", "2026-10-14 10:30", "Home & living cover at Gurugram fell from 78 days in early "
     "September to 42 on Monday's count, and 7 SKUs are out. Before the sale! @Zoya can you confirm?"),
    ("category-team", "Zoya", "2026-10-14 11:15", "Confirmed from Stock by warehouse: 42 days and 7 SKUs out on 12 "
     "October."),
    ("category-team", "Divya", "2026-10-14 11:30", "Escalating with supply chain."),
    ("category-team", "Ira", "2026-10-22 15:00", "Sarees are flying. Saanjh Chanderi Saree is our top product this "
     "year, 16.6 lakh."),
    ("category-team", "Kunal", "2026-10-22 15:20", "Saanjh is own label, right? Margin?"),
    ("category-team", "Ira", "2026-10-22 15:30", "Yes, own label, about 55% gross margin on the bubble chart."),
    ("category-team", "Zoya", "2026-11-10 16:00", "Sale returns are still coming in. I'll do the returns review on "
     "24 Nov, when most of them are back."),
    ("category-team", "Zoya", "2026-11-24 15:00", "Returns review, share of items sent back this year: Women's "
     "fashion 12%, Footwear 11.5%, Men's 10.8%, Kids 6.7%, Home & living 4.8%, Beauty 2.6%. The sale weeks look like "
     "the rest."),
    ("category-team", "Divya", "2026-11-24 15:20", "Beauty at 2.6% is why I want more Beauty brands. Nandini's hiring "
     "is approved."),
    ("category-team", "Ira", "2026-12-07 11:00", "@Zoya Kids subcategories, 2026 against 2025: which ones are "
     "falling?"),
    ("category-team", "Zoya", "2026-12-07 14:20", "Boys' clothing: down 6% in Q2 and 15% in Q3. Girls' clothing flat, "
     "Baby & infant still growing. It's in the Subcategory scorecard on the Category performance board."),
    ("category-team", "Ira", "2026-12-07 14:40", "Thanks. Boys' clothing it is. Planning a range reset for spring."),
    ("category-team", "Divya", "2026-12-09 17:30", "Home & living at 2.51 crore this year against 1.37 crore in 2025, "
     "January to November. Loving the slope chart.", (CATEGORY, "Category group growth, 2025 to 2026")),
    ("category-team", "Ira", "2026-12-09 17:45", "Kids is flat though, about 26 lakh both years. We need to talk "
     "about the Kids range."),
    ("category-team", "Kunal", "2026-12-10 11:00", "Footwear is 1.48 crore this year, up from 1.12. Sneakers doing "
     "most of it."),
    ("category-team", "Divya", "2026-12-18 15:30", "Nandini starts on 4 January and takes Beauty from me. Please add "
     "her here when she joins."),
    # --- #supply-chain ---
    ("supply-chain", "Manoj", "2025-03-03 10:55", "Supply chain channel: warehouses, couriers, RTO and stock. Zoya and "
     "Prakash added, the warehouse managers join as they get Askboard."),
    ("supply-chain", "Manoj", "2025-03-11 11:40", "@Zoya can we see on-time by warehouse by month on a board?"),
    ("supply-chain", "Zoya", "2025-03-11 15:50", "On the way, with the lanes map and stock value."),
    ("supply-chain", "Zoya", "2025-03-25 17:40", "Supply chain & delivery board is live: the on-time gauge, day by "
     "day, by warehouse, RTO and stock value.", (SUPPLY, "On-time rate by warehouse, month by month")),
    ("supply-chain", "Manoj", "2025-04-07 10:50", "Set up a digest at 8:30 with the board as a PDF, for the warehouse "
     "call."),
    ("supply-chain", "Manoj", "2025-04-08 10:35", "Alert set: if on-time over the last 30 days drops under 92%, it "
     "posts here every morning."),
    ("supply-chain", "Sunil", "2025-07-07 11:30", "Got the first low stock mail. We'll raise the POs today."),
    ("supply-chain", "Partha", "2026-07-15 10:30", "Kolkata on-time is under 55% with the floods. Pickups only from "
     "the dry side of the city."),
    ("supply-chain", "Manoj", "2026-07-15 10:50", "Understood. Moving Kolkata's East pincodes to Bhubaneswar dispatch "
     "for two weeks."),
    ("supply-chain", "Sunil", "2026-09-15 11:10", "Morning. Bhiwandi is ready for festive volumes from 10 Oct."),
    ("supply-chain", "Partha", "2026-09-15 11:20", "Kolkata is back to normal after the floods. July and August were "
     "bad: on-time was 51% and 43%."),
    ("supply-chain", "Manoj", "2026-09-16 18:20", "RTO by warehouse from the SQL editor: COD RTO is still four to five "
     "times prepaid everywhere."),
    ("supply-chain", "Partha", "2026-09-21 10:30", "Kolkata at 94% so far in September, best in the network this "
     "month."),
    ("supply-chain", "Manoj", "2026-09-29 16:50", "Saved a query: RTO by pincode for cash on delivery. Some non-metro "
     "pincodes are well above 25%."),
    ("supply-chain", "Manoj", "2026-10-05 10:00", "Sale prep: 60 extra people at Bhiwandi and 40 at Gurugram from 12 "
     "Oct. Couriers confirmed two pickups a day."),
    ("supply-chain", "Manoj", "2026-10-19 09:45", "On-time last week was 77%. This week will be worse. Talking to "
     "Delhivery and Ekart now."),
    ("supply-chain", "Partha", "2026-10-22 18:10", "Kolkata is at 76% for October so far. The Puja holidays hurt "
     "pickups."),
    ("supply-chain", "Manoj", "2026-10-26 10:15", "Last week 69.6%, our lowest this year outside the floods. Ekart is "
     "the weakest courier in the peak, around 69%."),
    ("supply-chain", "Sunil", "2026-10-26 10:30", "Moved the Mumbai pincodes from Ekart to Xpressbees for this week."),
    ("supply-chain", "Manoj", "2026-11-02 10:20", "Still 70.5% last week. Diwali week now, then volumes drop."),
    ("supply-chain", "Manoj", "2026-11-09 10:00", "Week of 2 Nov: 70.6%. Pickups are normal from today."),
    ("supply-chain", "Partha", "2026-11-16 10:10", "Last week back to 94.3% across the network."),
    ("supply-chain", "Manoj", "2026-11-16 10:25", "Good. Thanks everyone, that was a tough four weeks."),
    ("supply-chain", "Prakash", "2026-11-25 11:00", "@Manoj you're on the COD call list mail too, every morning at 7."),
    ("supply-chain", "Manoj", "2026-11-25 11:15", "Yes, getting it. Imran's team calls first, and we hold dispatch for "
     "the ones who don't answer."),
    ("supply-chain", "Manoj", "2026-12-08 09:45", "Gurugram on-time is dropping again, fog season. Harpreet says "
     "pickups are late most mornings."),
    ("supply-chain", "Partha", "2026-12-14 10:00", "Kolkata at 96% in December so far."),
    ("supply-chain", "Manoj", "2026-12-17 16:00", "Gurugram at 85% for December. Moving north India pincodes to "
     "surface routes with an extra day on the promise date."),
    ("supply-chain", "Sunil", "2026-12-21 09:30", "Stock count done. Bhiwandi has 21 SKUs out of stock, mostly winter "
     "wear."),
    ("supply-chain", "Manoj", "2026-12-22 11:10", "Farhan from Hyderabad FC is invited to Askboard. Sunil, Partha, "
     "please help him with the board when he joins."),
    ("supply-chain", "Partha", "2026-12-22 11:25", "Sure."),
    ("supply-chain", "Manoj", "2026-12-24 09:40", "Gurugram again: 85% in December while the others are above 92%. "
     "@Zoya can we split the 30-day gauge by warehouse on the board?"),
    ("supply-chain", "Zoya", "2026-12-24 10:05", "Yes, next week. Till then the by-warehouse chart has it."),
    # --- #customer-experience ---
    ("customer-experience", "Rekha", "2025-05-05 10:35", "CX channel: tickets, CSAT, returns and refunds."),
    ("customer-experience", "Rekha", "2025-05-07 14:45", "The tickets dataset is ready, with every ticket since "
     "January."),
    ("customer-experience", "Rekha", "2025-05-21 17:20", "Returns & customer experience board is live: tickets by "
     "reason, CSAT by time to solve, open tickets.", (CX, "CSAT by time to solve")),
    ("customer-experience", "Rekha", "2025-05-26 11:10", "Alerts set: if more than 20 tickets are open, or CSAT this "
     "month slips under 3.9, it mails me. And a weekly digest on Mondays."),
    ("customer-experience", "Imran", "2026-02-09 10:30", "Hi all. Returns and refunds team here."),
    ("customer-experience", "Imran", "2026-02-16 17:40", "CSAT drops from 4.17 for tickets solved in a day to 3.33 "
     "when it takes five days or more. That's the case for more agents in the sale."),
    ("customer-experience", "Imran", "2026-09-18 15:10", "July and August were mostly where is my order tickets from "
     "Kolkata, the floods."),
    ("customer-experience", "Rekha", "2026-09-23 12:00", "First reply is 85 to 95 minutes on average. The target is "
     "under an hour by next year."),
    ("customer-experience", "Imran", "2026-09-23 12:20", "Can we see tickets by channel? WhatsApp feels slower."),
    ("customer-experience", "Rekha", "2026-09-23 12:40", "Tickets by channel and priority is on our board already, "
     "bottom right."),
    ("customer-experience", "Rekha", "2026-10-21 16:10", "Saved a query: CSAT by agent team, last 90 days."),
    ("customer-experience", "Imran", "2026-10-22 12:30", "Sale week one: where is my order is more than a third of "
     "the tickets. Courier delays."),
    ("customer-experience", "Imran", "2026-10-28 11:00", "Lots of RTO complaints from customers who chose COD and "
     "weren't home. Asked the data team for a call list before dispatch."),
    ("customer-experience", "Rekha", "2026-11-03 10:30", "October closed at 1,323 tickets, CSAT 3.93. Not bad for the "
     "volume."),
    ("customer-experience", "Imran", "2026-11-11 09:50", "COD call list came in at 7 from the automation. Calling from "
     "9."),
    ("customer-experience", "Imran", "2026-11-18 14:00", "Size and fit tickets are low now that the denim issue is "
     "fixed."),
    ("customer-experience", "Rekha", "2026-12-01 10:30", "November: 1,147 tickets, CSAT 4.01, back above 4 after "
     "October."),
    ("customer-experience", "Imran", "2026-12-01 10:45", "Most refunds now go to the original payment method, Teak "
     "Wallet credit is second."),
    ("customer-experience", "Rekha", "2026-12-08 11:00", "Targets for 2027 agreed with Harish: first reply within an "
     "hour, solved within 2 days, CSAT 4.2. They're on the board now as tiles against each target.",
     (CX, "First reply this month")),
    ("customer-experience", "Imran", "2026-12-24 09:20", "Alert mail this morning: 24 open tickets. Mostly Year-End "
     "Sale coupon questions, clearing them by noon."),
    ("customer-experience", "Rekha", "2026-12-24 09:35", "Thanks Imran. Let's get it under 20 before Christmas."),
    # --- #product-app ---
    ("product-app", "Aniket", "2025-08-04 11:45", "Product and app channel: funnel, releases, ratings."),
    ("product-app", "Aniket", "2025-08-20 16:10", "App & funnel board is up: conversion this month, the funnel, "
     "visits day by day and the retention grid.", (APPS, "Shopping funnel, last 90 days")),
    ("product-app", "Varun", "2025-08-20 16:30", "The visits heatmap is going to light up in the festive sale."),
    ("product-app", "Aniket", "2025-08-21 15:05", "Alert set: if this month's conversion drops under 3% it posts here. "
     "Usually means a broken release."),
    ("product-app", "Aniket", "2026-03-26 16:00", "Two weeks of app 5: conversion is clearly up on Android and iOS. "
     "New chart on the board, app 4 against app 5.", (APPS, "Conversion: app 4 against app 5")),
    ("product-app", "Varun", "2026-03-26 16:20", "I'll run a proper test on it before the product review."),
    ("product-app", "Aniket", "2026-09-17 15:20", "Android: most sessions are on 5.x already, a few still on 4.9."),
    ("product-app", "Varun", "2026-09-17 15:40", "Website conversion is about 2.2%. The apps are double that since "
     "5.0."),
    ("product-app", "Aniket", "2026-10-05 10:10", "About yesterday's conversion alert: October had only three days "
     "in it, and a quiet weekend before the sale. Crash logs for 5.2 are clean, nothing is broken. It's back over 3% "
     "this morning."),
    ("product-app", "Aniket", "2026-10-12 11:00", "Load test for the sale passed: checkout holds four times "
     "September's traffic."),
    ("product-app", "Aniket", "2026-10-17 11:30", "Visits on day one were three times a normal Friday. No crashes "
     "reported."),
    ("product-app", "Varun", "2026-10-20 12:00", "Conversion in the first sale week is well above September."),
    ("product-app", "Aniket", "2026-11-25 11:40", "5.3 adoption on day one is already decent on Android."),
    ("product-app", "Varun", "2026-12-01 16:00", "App conversion was 4.07% in November and is 4.9% so far in "
     "December."),
    ("product-app", "Aniket", "2026-12-01 16:20", "5.3 or the Wedding Edit tail? Let's see in two weeks."),
    ("product-app", "Varun", "2026-12-15 11:30", "December still at 4.9%. Looks like 5.3 helps; I'll test it the way "
     "we did 5.0."),
    ("product-app", "Aniket", "2026-12-15 11:45", "Great, let's present it in the January product review."),
    # --- #big-festive-sale-2025 ---
    ("big-festive-sale-2025", "Zoya", "2025-09-22 10:35", "Channel for the Big Festive Sale 2025, 26 Sep to 19 Oct. "
     "Daily numbers here every night."),
    ("big-festive-sale-2025", "Tanya", "2025-09-22 11:00", "Plan is 1.05 crore over 24 days. Diwali is on the 20th, "
     "so the last weekend matters most."),
    ("big-festive-sale-2025", "Manoj", "2025-09-24 10:15", "Hyderabad's first festive season. Extra pickups booked "
     "for all five FCs."),
    ("big-festive-sale-2025", "Rekha", "2025-10-06 12:00", "Where is my order tickets are up a lot this week. Adding "
     "temporary agents."),
    ("big-festive-sale-2025", "Manoj", "2025-10-13 10:30", "On-time is under 75% this week. Courier hubs are full "
     "everywhere."),
    ("big-festive-sale-2025", "Tanya", "2025-10-20 11:00", "Sale wrap: 1.09 crore against the 1.05 crore plan. Thanks "
     "all, and happy Diwali!"),
    ("big-festive-sale-2025", "Zoya", "2025-10-24 16:50", "Archiving this channel. Next year's war room starts in "
     "October."),
    # --- #diwali-2026-war-room ---
    ("diwali-2026-war-room", "Zoya", "2026-10-05 10:40", "War room for the Big Festive Sale, 16 Oct to 6 Nov. Live "
     "numbers, issues, decisions. Keep it short please. Every problem posted here gets an owner within 30 minutes."),
    ("diwali-2026-war-room", "Tanya", "2026-10-05 11:00", "Plan for reference: 1.63 crore GMV over 22 days. Last "
     "year's sale did 1.09 crore."),
    ("diwali-2026-war-room", "Varun", "2026-10-08 15:00", "Creator coupon codes are set up, one per creator, so every "
     "order can be traced."),
    ("diwali-2026-war-room", "Zoya", "2026-10-14 18:10", "War room board is ready. Live tab: GMV against plan, orders, "
     "on-time and COD in the sale, and GMV day by day. There's a cover and story slides for the review after the "
     "sale.", (WAR, "Festive season GMV, day by day")),
    ("diwali-2026-war-room", "Zoya", "2026-10-15 18:35", "Digest every 2 hours, 10 am to 10 pm, to leadership and "
     "growth."),
    ("diwali-2026-war-room", "Tanya", "2026-10-15 19:15", "Shared a public link with the media agency, so they see the "
     "live tab without a login."),
    ("diwali-2026-war-room", "Aniket", "2026-10-16 10:30", "App is stable, traffic three times normal."),
    ("diwali-2026-war-room", "Zoya", "2026-10-16 13:15", "Strong morning, already past a normal full day."),
    ("diwali-2026-war-room", "Zoya", "2026-10-16 23:50", "Day one: 13.19 lakh GMV and 734 orders. Best day ever."),
    ("diwali-2026-war-room", "Manoj", "2026-10-17 10:00", "Bhiwandi and Gurugram are working through the night. "
     "Dispatch is about 6 hours behind."),
    ("diwali-2026-war-room", "Zoya", "2026-10-17 22:30", "Day two: 11.96 lakh. 25 lakh in two days."),
    ("diwali-2026-war-room", "Siddharth", "2026-10-18 21:00", "Paused two Meta ad sets, CPMs too high today."),
    ("diwali-2026-war-room", "Rekha", "2026-10-19 10:20", "Tickets are up sharply, where is my order on top. Added 12 "
     "temporary agents."),
    ("diwali-2026-war-room", "Manoj", "2026-10-19 11:00", "On-time last week 77%. We'll be under 75% this week."),
    ("diwali-2026-war-room", "Partha", "2026-10-20 12:30", "Kolkata is also hit by the Puja holidays at the courier "
     "hubs."),
    ("diwali-2026-war-room", "Zoya", "2026-10-21 19:00", "Six days: 55.8 lakh. Plan pace for six days was about 44 "
     "lakh."),
    ("diwali-2026-war-room", "Tanya", "2026-10-22 11:00", "Good. Holding paid spend steady, no increase."),
    ("diwali-2026-war-room", "Kunal", "2026-10-23 16:30", "Sneakers selling out in sizes 8 and 9. Can't restock before "
     "Diwali."),
    ("diwali-2026-war-room", "Manoj", "2026-10-26 10:40", "Last week on-time 69.6%. Ekart worst at about 69%. Moving "
     "some Mumbai pincodes to Xpressbees."),
    ("diwali-2026-war-room", "Rekha", "2026-10-27 12:00", "CSAT is down a little this week, mostly delay complaints."),
    ("diwali-2026-war-room", "Imran", "2026-10-28 11:10", "Many COD parcels coming back this week: customers not home "
     "or refusing."),
    ("diwali-2026-war-room", "Zoya", "2026-10-29 16:30", "Made a pincode RTO risk list in the Python editor, sharing "
                                                         "it "
     "with Imran's team for calls."),
    ("diwali-2026-war-room", "Ira", "2026-10-30 18:00", "Sarees and ethnic sets are leading Women's fashion this "
                                                        "sale."),
    ("diwali-2026-war-room", "Zoya", "2026-11-01 22:15", "1 Nov: 9.67 lakh, the best Sunday of the sale."),
    ("diwali-2026-war-room", "Manoj", "2026-11-02 10:30", "Last week 70.5%. Diwali week now, then it eases."),
    ("diwali-2026-war-room", "Zoya", "2026-11-04 22:00", "4 Nov: 9.62 lakh. Diwali gifting at its peak."),
    ("diwali-2026-war-room", "Zoya", "2026-11-06 23:30", "Sale over. 22 days, 1.73 crore against a plan of 1.63 "
     "crore, 6% ahead. Up 59% on last year's 1.09 crore."),
    ("diwali-2026-war-room", "Harish", "2026-11-06 23:45", "Fantastic. Thank you all."),
    ("diwali-2026-war-room", "Zoya", "2026-11-07 10:20", "Paused the 2-hourly digest. The board stays; After the sale "
     "tab next week."),
    ("diwali-2026-war-room", "Tanya", "2026-11-07 11:15", "Added story slides to the board for Monday's review. @Zoya "
     "can you check the narrative once?"),
    ("diwali-2026-war-room", "Zoya", "2026-11-07 11:40", "Looks good. Fixed the on-time numbers on slide 2."),
    ("diwali-2026-war-room", "Manoj", "2026-11-09 11:30", "On-time is back to normal from this week."),
    ("diwali-2026-war-room", "Zoya", "2026-11-12 15:00", "After the sale tab is up: the sale against plan, growth by "
     "category group and the COD share.", (WAR, "Every 2026 sale against its plan")),
    ("diwali-2026-war-room", "Rekha", "2026-11-12 15:20", "COD stayed at about 20% even in the sale. Good for RTO."),
    ("diwali-2026-war-room", "Harish", "2026-11-13 10:00", "Great review on Monday. Thanks for the story slides, Tanya "
     "and Zoya."),
    # --- group DM: the data crew ---
    ("data-crew", "Meera", "2025-02-11 10:05", "Data crew group for quick stuff. This month: Prakash the sources, Zoya "
     "the order datasets. Varun joins in April for app and marketing."),
    ("data-crew", "Prakash", "2025-02-11 10:20", "Shop database is connected with the read-only login."),
    ("data-crew", "Zoya", "2025-02-12 17:20", "Order lines and Orders datasets done. Metrics: GMV, orders, AOV, "
     "margin, return rate. A label on every column."),
    ("data-crew", "Meera", "2025-02-12 17:35", "Super. Please add descriptions everywhere, people read them in the "
     "chart builder."),
    ("data-crew", "Prakash", "2025-03-05 12:30", "Uploaded the sale calendar, every sale since January 2025 with the "
     "growth team's plan."),
    ("data-crew", "Meera", "2025-03-07 16:30", "Access rules are done. Please check your boards and tell me if a tile "
     "looks empty."),
    ("data-crew", "Meera", "2025-03-18 16:10", "Uploaded two playbooks to Documents: the returns policy and the COD "
                                               "and "
     "RTO guidelines."),
    ("data-crew", "Prakash", "2025-04-16 16:50", "Spend tracker is uploaded, one sheet each for paid media, "
     "influencers and offline."),
    ("data-crew", "Varun", "2025-05-30 16:50", "Rule preview shows a category head gets only their own groups' rows. "
     "Looks right."),
    ("data-crew", "Zoya", "2025-06-11 12:10", "Category monthly scorecard is an imported dataset now, 6:30 every "
     "morning."),
    ("data-crew", "Prakash", "2025-08-05 11:40", "App analytics is connected: the MongoDB copy runs every night, three "
     "collections."),
    ("data-crew", "Prakash", "2025-09-19 18:25", "Order lines and Shipments are on daily copies now. Sale traffic "
     "won't hit the Shop database."),
    ("data-crew", "Prakash", "2026-01-13 17:00", "Creator CSV is uploaded as Influencer campaigns."),
    ("data-crew", "Meera", "2026-06-26 12:00", "Shreya's last day today. Zoya, please take over the category board "
     "and her saved queries."),
    ("data-crew", "Meera", "2026-09-21 16:10", "Added the festive sale playbook to Documents."),
    ("data-crew", "Meera", "2026-12-23 18:00", "Thanks all for this year. Glossary, verified answers and automations "
     "are in good shape. Let's plan the 2027 list after the break."),
    ("data-crew", "Zoya", "2026-12-24 11:30", "@Meera draft of the 2027 targets board is in my drafts. Can you look "
     "before Monday?"),
    # --- DM: Meera and Prakash ---
    ("meera-prakash", "Meera", "2025-02-04 11:35", "Welcome Prakash! First job: the Shop database with a read-only "
     "login. I'll send you the connection details."),
    ("meera-prakash", "Prakash", "2025-02-04 11:50", "Thanks Meera. I'll ask DevOps for a reader account today."),
    ("meera-prakash", "Meera", "2025-03-14 18:00", "I've made you an admin too, so people and settings don't wait for "
     "me when I'm out."),
    ("meera-prakash", "Prakash", "2025-03-14 18:10", "Got it, thanks. I'll keep the roles tidy."),
    ("meera-prakash", "Prakash", "2025-08-05 12:00", "Mongo copy is running. 72 thousand rows on the first copy."),
    ("meera-prakash", "Prakash", "2026-12-23 17:30", "Two invites are out, Nandini and Farhan. Their roles are set."),
    ("meera-prakash", "Prakash", "2026-12-24 16:45", "@Meera the low stock automation needs Farhan's email once he "
     "joins. Shall I add him to the warehouse rule too?"),
    # --- DM: Meera and Zoya ---
    ("meera-zoya", "Meera", "2025-02-10 10:50", "Welcome Zoya! Start with the order datasets, I'll share the table "
     "list."),
    ("meera-zoya", "Zoya", "2025-02-10 11:00", "Thanks. Looking at the schema now, the order_lines view has most of "
     "it."),
    ("meera-zoya", "Zoya", "2025-02-26 18:00", "Executive overview is ready for your review before tomorrow."),
    ("meera-zoya", "Meera", "2025-02-26 18:20", "Looks good. Make the COD chart monthly, and use lakh and crore on the "
     "big numbers."),
    ("meera-zoya", "Meera", "2026-11-09 12:45", "Great work on the war room. Leadership loved the story slides."),
    ("meera-zoya", "Zoya", "2026-11-09 13:00", "Thanks! Tanya wrote half the slides."),
    ("meera-zoya", "Zoya", "2026-12-03 16:50", "Added a verified answer: fastest-growing category this financial "
     "year. Home & living, up about 80%."),
    ("meera-zoya", "Meera", "2026-12-03 17:05", "Thanks, I'll ask Prakash to verify it."),
    ("meera-zoya", "Zoya", "2026-12-24 12:10", "Leaving a bit early today. The 2027 board draft is shared with you."),
    # --- DM: Harish and Meera ---
    ("meera-harish", "Harish", "2025-02-17 11:35", "Meera, good start. Can I get the weekly numbers on Monday mornings "
     "before the call?"),
    ("meera-harish", "Meera", "2025-02-17 11:50", "Yes, as a digest from the Executive overview, every Monday at 9."),
    ("meera-harish", "Harish", "2025-10-21 09:30", "The sale numbers were on my phone every morning. That's what I "
     "wanted."),
    ("meera-harish", "Meera", "2025-10-21 09:45", "Glad it worked. Next year we'll have a proper war room board."),
    ("meera-harish", "Harish", "2026-06-29 17:45", "Shreya is leaving, can Zoya take the category board without "
     "slowing the denim work?"),
    ("meera-harish", "Meera", "2026-06-29 17:55", "Yes, Zoya has the context. Kunal's team has the returns view "
     "already."),
    ("meera-harish", "Harish", "2026-12-24 17:35", "Also, thank the data team from me. Board meeting went well."),
    # --- DM: Lavanya and Meera ---
    ("meera-lavanya", "Lavanya", "2025-03-05 16:05", "Meera, the auditors will want our GMV definition in writing "
     "this year."),
    ("meera-lavanya", "Meera", "2025-03-05 16:20", "We'll write it in the Data glossary, with the other business "
     "terms."),
    ("meera-lavanya", "Lavanya", "2026-10-23 11:00", "Can Finance get a what-if for the 2027 plan? Growth and the COD "
     "to UPI move."),
    ("meera-lavanya", "Meera", "2026-10-23 11:20", "Neeraj is building it on the Finance board this week."),
    ("meera-lavanya", "Lavanya", "2026-12-22 18:30", "@Meera year-end numbers for the board pack by 5 January please."),
    # --- DM: Lavanya and Neeraj ---
    ("lavanya-neeraj", "Lavanya", "2025-03-05 12:00", "Neeraj, can you check the Payments dataset against the "
     "February bank statement?"),
    ("lavanya-neeraj", "Neeraj", "2025-03-06 15:00", "Matches within 0.3%. The difference is refunds in transit."),
    ("lavanya-neeraj", "Neeraj", "2026-07-06 12:20", "Set an alert in case COD goes back above 25% of orders. It's "
     "about 23% now, the first month under a quarter."),
    ("lavanya-neeraj", "Lavanya", "2026-07-06 12:35", "Good. COD costs us 23 per thousand collected, UPI nothing."),
    ("lavanya-neeraj", "Neeraj", "2026-11-23 10:15", "The Finance board has the what-if sliders now. Try the COD to "
                                                     "UPI "
     "one: the fee saving is small, the RTO saving is not."),
    ("lavanya-neeraj", "Lavanya", "2026-11-23 10:25", "Will use it in the planning meeting."),
    # --- group DM: warehouses ---
    ("warehouses", "Manoj", "2025-06-16 12:05", "Warehouse managers' group, now that Partha is here. Harpreet, Ramesh "
     "and Farhan join when they get Askboard."),
    ("warehouses", "Sunil", "2025-06-16 12:20", "Ok. Do we see each other's numbers on the boards?"),
    ("warehouses", "Manoj", "2025-06-16 12:30", "No, each of you sees your own FC only. I see all of them."),
    ("warehouses", "Partha", "2025-06-16 15:30", "Confirmed, the board shows only Kolkata for me."),
    ("warehouses", "Manoj", "2026-10-19 21:30", "Tomorrow both shifts from 6 am. Courier pickups at 11 and 5."),
    ("warehouses", "Sunil", "2026-10-19 21:40", "Done."),
    ("warehouses", "Partha", "2026-10-19 21:45", "Ok."),
    ("warehouses", "Partha", "2026-12-21 09:45", "Kolkata count done: 21 SKUs out of stock, mostly winter wear too."),
    # --- group DM: care and data ---
    ("cx-data", "Rekha", "2026-10-28 11:35", "Zoya, Imran needs a list of risky COD orders each morning. Can we do "
     "it?"),
    ("cx-data", "Zoya", "2026-10-28 11:50", "Yes. I'll start with RTO by pincode, give me a day."),
    ("cx-data", "Zoya", "2026-10-29 16:40", "First version is in the Python editor. Prakash will automate it after the "
     "sale."),
    ("cx-data", "Imran", "2026-11-11 10:00", "First mail came. Very useful, thanks both."),
    # --- DM: Ira and Shreya ---
    ("ira-shreya", "Ira", "2025-09-22 11:40", "Shreya, can you also add own label against partner brands on the "
     "board?"),
    ("ira-shreya", "Shreya", "2025-09-22 12:00", "Yes, label type is a column already."),
    ("ira-shreya", "Ira", "2026-06-26 16:30", "Will miss you! Keep in touch."),
    ("ira-shreya", "Shreya", "2026-06-26 16:40", "Of course. Thanks for everything, Ira."),
    # --- DM: Siddharth and Varun ---
    ("siddharth-varun", "Siddharth", "2025-04-21 15:50", "So I can't run SQL on the shop data?"),
    ("siddharth-varun", "Varun", "2025-04-21 16:05", "Not directly. Tell me what you need and I'll make it without the "
     "cost columns."),
    ("siddharth-varun", "Siddharth", "2025-04-21 16:15", "First orders by coupon code for the summer sale, then."),
    ("siddharth-varun", "Varun", "2026-12-08 16:05", "Coupon use in the sale, top 15 codes: ran it today, sending you "
     "the CSV."),
]  # fmt: skip

# Board comments (the thread beside each board): (board, who, when, text)
BOARD_COMMENTS: list[tuple[str, str, str, str]] = [
    (EXEC, "Harish", "2025-03-03 10:30", "Can we see GMV for the financial year too? @Meera"),
    (EXEC, "Meera", "2025-03-03 11:00", "It will be on the Finance board: GMV this financial year, month by month."),
    (EXEC, "Meera", "2025-10-21 10:00", "October is the sale month, so it will stand out on the GMV line every year."),
    (EXEC, "Lavanya", "2026-10-12 09:45", "COD share is under 20% in September, lowest so far."),
    (EXEC, "Neeraj", "2026-10-12 10:10", "@Lavanya and UPI is now half of all orders."),
    (EXEC, "Harish", "2026-12-21 09:15", "December pace is fine for a month without a big sale."),
    (EXEC, "Meera", "2026-12-21 09:40", "Agreed. The Year-End Sale starts Wednesday, we'll see a bump after."),
    (SUPPLY, "Manoj", "2025-06-17 09:30", "@Sunil @Partha please check this board before the 9 am call every day."),
    (SUPPLY, "Sunil", "2025-06-17 09:45", "Will do."),
    (SUPPLY, "Partha", "2026-10-26 10:50", "The lanes map shows the north-east lanes from Kolkata are the slowest."),
    (SUPPLY, "Manoj", "2026-12-17 16:10", "The Gurugram dip this month is fog. North India promise dates get one extra "
     "day from Monday."),
    (CATEGORY, "Divya", "2026-03-03 10:15", "Great board. @Shreya can we have Home & living subcategories on the "
     "Brands tab?"),
    (CATEGORY, "Shreya", "2026-03-03 11:30", "It's the circles chart on Brands and products. Home & living is the "
     "biggest circle."),
    (CATEGORY, "Kunal", "2026-06-12 11:00", "New Returns tab has the Rivet & Row jeans chart. Watch May and June."),
    (CATEGORY, "Ira", "2026-12-07 14:45", "Boys' clothing down 15% in Q3. Range reset planned for spring."),
    (WAR, "Harish", "2026-10-16 23:55", "13 lakh on day one!"),
    (WAR, "Tanya", "2026-10-17 09:30", "@Zoya can we see the sale against plan per day?"),
    (WAR, "Zoya", "2026-10-17 10:15", "The plan is for the whole sale, not per day. The GMV tile at the top shows the "
     "sale so far against the 1.63 crore plan."),
    (WAR, "Tanya", "2026-11-07 11:20", "Story slides are ready for Monday."),
    (WAR, "Meera", "2026-11-09 12:30", "Great board, everyone. Keeping it as the template for next year's sale."),
    (FINANCE, "Lavanya", "2026-10-22 17:20", "The what-if sliders are useful. @Neeraj keep 25% growth as the default."),
    (FINANCE, "Neeraj", "2026-10-22 17:35", "Done."),
    (CX, "Imran", "2026-02-16 17:50", "The CSAT by time to solve chart says it all."),
    (CX, "Rekha", "2026-12-08 11:10", "Added our 2027 targets as tiles at the top: first reply, hours to solve and "
     "CSAT, each against its target."),
    (CX, "Meera", "2026-12-08 12:00", "Nice. The hours to solve tile is already under target."),
    (APPS, "Aniket", "2026-03-27 10:30", "Added conversion by platform, app 4 against app 5. Android gained the most."),
    (APPS, "Varun", "2026-03-27 11:00", "The test agrees, I'll share the script in #data-requests."),
    (GROWTH, "Siddharth", "2025-05-05 11:00", "Note: ROAS is what each channel reports, so it overlaps between "
     "channels. Use it to compare channels, not to add up."),
    (GROWTH, "Tanya", "2026-01-22 15:30", "Creators chart is a good addition. @Siddharth let's review it monthly."),
]  # fmt: skip


# --- Routine traffic from the data ------------------------------------------------------------------------------------

LAST_DAY = date(2026, 12, 25)
WH_NAMES = {"BHW": "Bhiwandi", "GGN": "Gurugram", "BLR": "Bengaluru", "CCU": "Kolkata", "HYD": "Hyderabad"}
WH_MANAGERS = {"BHW": "Sunil", "CCU": "Partha"}
GROUP_HEADS = {"Women's fashion": "Ira", "Kids": "Ira", "Men's fashion": "Kunal", "Footwear": "Kunal",
               "Home & living": "Divya", "Beauty": "Divya"}  # fmt: skip
RELEASES = [  # app version, day, what changed
    ("4.8", "2025-08-05", "faster product pages and a new filters panel"),
    ("4.9", "2025-12-02", "a size guide on every product and order tracking on the home screen"),
    ("5.0", "2026-03-12", "new search, one-tap UPI, saved sizes and a two-step checkout"),
    ("5.1", "2026-06-02", "returns pickup booking in the app and Teak Wallet refunds"),
    ("5.2", "2026-09-08", "festive collections on the home screen and faster checkout on older phones"),
]
HOLIDAYS = [  # (when to post, who, text)
    ("2025-03-13 17:30", "Harish", "Happy Holi everyone! Office closes at 4 tomorrow."),
    ("2025-08-14 17:00", "Harish", "Happy Independence Day in advance. See you on Monday."),
    ("2025-10-17 17:30", "Harish", "Happy Diwali everyone, and thank you for a great sale. Rest well."),
    ("2025-12-24 17:30", "Harish", "Merry Christmas! Thank you for a great first year on Askboard."),
    ("2026-01-01 10:00", "Harish", "Happy New Year, everyone. Big year ahead: app 5, and a bigger festive sale."),
    ("2026-03-03 17:30", "Harish", "Happy Holi! Enjoy the long weekend."),
    ("2026-08-14 17:00", "Harish", "Happy Independence Day in advance, everyone."),
    ("2026-11-06 18:00", "Harish", "Happy Diwali to you and your families. What a sale."),
]  # fmt: skip
DATA_ASKS: list[tuple[str, str, str, str]] = [  # (who asks, the ask, who answers, the answer)
    ("Lavanya", "Can the month-end pack show net received after refunds, not only collected?", "Zoya",
     "Done: the Finance board's first chart has both lines."),
    ("Manoj", "Courier-wise on-time for last month please, for the courier review on Thursday.", "Zoya",
     "It's the Courier filter on the Supply chain board. Saved a query too if you want the table."),
    ("Neeraj", "Refunds by mode for this financial year?", "Zoya",
     "There's a saved query for it now, Refunds by mode, this financial year."),
    ("Harish", "Top 20 cities by GMV this year, for the investor deck.", "Varun",
     "Sales by city has it, and the map on the Executive overview. Sent you the CSV too."),
    ("Tanya", "Can we see coupon cost by campaign?", "Varun",
     "Coupon redemptions dataset is up, campaign is a column. Chart next week."),
    ("Siddharth", "Installs by channel for the last 8 weeks please.", "Varun",
     "Paid media funnel on the Growth board, filter to the weeks you want."),
    ("Rekha", "Tickets per 1,000 orders by month, so the volume doesn't fool us in the sale.", "Zoya",
     "Good idea. Added a saved query for now, a chart after the sale."),
    ("Sunil", "Can I get Bhiwandi's RTO by pincode?", "Prakash",
     "The saved query RTO by pincode, cash on delivery, works for you. Your rule keeps it to Bhiwandi."),
    ("Ira", "Size returns for Women's fashion by brand?", "Zoya",
     "Returns dataset has reason and brand. Filter to Size too small on the Returns chart."),
    ("Kunal", "Sneaker stock cover by warehouse?", "Prakash",
     "Stock by warehouse, filter Footwear. Gurugram is lowest this week."),
    ("Aniket", "Sessions by app version for the last two weeks?", "Varun",
     "Funnel by app version, last 90 days is a saved query. Narrow the dates there."),
    ("Neeraj", "Can Payments show the provider for UPI?", "Prakash",
     "provider is in the dataset now: PhonePe, Google Pay, Paytm and BHIM."),
    ("Manoj", "Can the RTO chart split cash on delivery and prepaid?", "Zoya",
     "Done, two lines now."),
    ("Rekha", "First reply time by shift?", "Zoya",
     "shift is on the Support tickets dataset. Try the SQL editor or I can chart it."),
    ("Tanya", "New customers by month for 2025, for the plan.", "Varun",
     "On the Growth board, and a verified answer is coming for it."),
    ("Divya", "Home & living returns by subcategory?", "Zoya",
     "On the Category board's Returns tab, filter Home & living."),
    ("Siddharth", "Can I get the ROAS numbers every Monday without asking?", "Varun",
     "Set up a digest of the Growth board for you, Mondays at 9."),
    ("Partha", "Why is Kolkata's stock value lower than last month?", "Prakash",
     "Winter wear moved to Bhiwandi. The Monday count has it by category."),
    ("Lavanya", "Can the Executive overview default to this month?", "Zoya",
     "The big numbers are this month already; the trend charts show every month."),
    ("Imran", "Refund amount by reason for the last 90 days?", "Zoya",
     "The Returns dataset has it. Pinned a chart for you on the CX board's thread."),
    ("Harish", "Can I see the board on my phone?", "Meera",
     "Yes, open the link in the Monday digest. Boards work on the phone."),
    ("Kunal", "Can I get Men's fashion GMV by brand, own label vs partner?", "Zoya",
     "Category group, label and year on the Brands tab has it."),
    ("Aniket", "Average visit length by platform?", "Varun",
     "How long a visit lasts, by platform, on the App & funnel board."),
    ("Neeraj", "COD handling fees by courier?", "Prakash",
     "Not in the payments data yet. I'll ask the couriers for the invoice file."),
    ("Manoj", "Delivery promise misses by zone?", "Zoya",
     "Days to deliver by zone is on the Supply chain board, with the promise in its description."),
    ("Tanya", "Which sales beat their plan this year?", "Zoya",
     "The Sale calendar dataset has plan and actual for every sale. A chart is coming for the festive review."),
]  # fmt: skip
CREW_WORK = {  # the data crew's Monday plan: who and the jobs they pick from
    "Zoya": ["the Executive overview tidy-up", "two data requests from finance", "the returns review",
             "dataset descriptions", "the category board", "the sale plan numbers", "the CX board",
             "verified answers", "the supply chain board"],
    "Prakash": ["the nightly copies", "source tests", "the Data glossary", "access rule checks",
                "the automations", "the help desk export", "dataset refresh times", "role clean-up"],
    "Varun": ["the growth board", "the app funnel", "the creator sheet", "coupon analysis",
              "the retention grid", "new customer numbers"],
}  # fmt: skip
CREW_REPLIES = ["On it.", "Ok.", "Fine by me.", "Will do.", "Done by Wednesday.", "Ok, and the data requests."]
ACKS = ["Thanks.", "Noted.", "Ok, thanks.", "Good.", "Thanks, makes sense.", "Got it."]


def inr(value: float) -> str:
    """Indian style: 1.73 crore, 13.2 lakh, or plain rupees under a lakh."""
    if value >= 1e7:
        return f"{value / 1e7:.2f} crore"
    if value >= 1e5:
        return f"{value / 1e5:.1f} lakh"
    return f"₹{value:,.0f}"


def pct(share: float) -> str:
    return f"{share * 100:.1f}%"


def _at(day: date, hour: int, minute: int) -> str:
    return f"{day:%Y-%m-%d} {hour:02d}:{minute:02d}"


def _workday(day: date) -> date:
    """The day itself, or the next Monday when it falls on a weekend."""
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def _next_month(day: date) -> date:
    return date(day.year + (day.month == 12), day.month % 12 + 1, 1)


def routine(facts: dict[str, Any], joined: dict[str, date], left: dict[str, date]) -> list[tuple]:
    """Everyday messages from the data, seeded so a rebuild writes the same ones. `joined` and `left` hold each
    person's first and last day (by first name), so nobody posts before they join or after they leave."""
    rng = random.Random(20250203)
    out: list[tuple] = []

    def here(who: str, day: date) -> bool:
        return joined[who] <= day and (who not in left or day <= left[who])

    def say(conv: str, who: str, day: date, hour: int, minute: int, text: str, card: tuple | None = None) -> None:
        if day > LAST_DAY or not here(who, day):
            return
        row = (conv, who, _at(day, hour, minute), text)
        out.append((*row, card) if card else row)

    # #supply-chain: the Monday on-time post, from the second week of March 2025
    for row in facts["ontime_weeks"]:
        post = row["week"] + timedelta(days=7)
        if post < date(2025, 3, 10):
            continue
        worst = min(row["by_wh"], key=row["by_wh"].get)
        best = max(row["by_wh"], key=row["by_wh"].get)
        say(
            "supply-chain",
            "Manoj",
            post,
            9,
            rng.randint(30, 59),
            rng.choice(
                [
                    f"On-time last week: {pct(row['rate'])} across the network. Lowest {WH_NAMES[worst]} at "
                    f"{pct(row['by_wh'][worst])}, best {WH_NAMES[best]} at {pct(row['by_wh'][best])}. "
                    f"RTO {pct(row['rto'])}.",
                    f"Last week {pct(row['rate'])} on time, {row['shipments']:,} parcels. "
                    f"{WH_NAMES[worst]} needs a look at {pct(row['by_wh'][worst])}. RTO {pct(row['rto'])}.",
                    f"Weekly numbers: on-time {pct(row['rate'])}, RTO {pct(row['rto'])}. {WH_NAMES[best]} led at "
                    f"{pct(row['by_wh'][best])}.",
                ]
            ),
        )
        if worst in WH_MANAGERS and row["by_wh"][worst] < row["rate"] - 0.01 and rng.random() < 0.8:
            reason = rng.choice(["two courier pickups were missed", "we were short on packers on Saturday",
                                 "the hub was closed for a day", "rain slowed the last mile",
                                 "a big inward load took the dock"])  # fmt: skip
            say(
                "supply-chain",
                WH_MANAGERS[worst],
                post,
                10,
                rng.randint(5, 50),
                f"{WH_NAMES[worst]} at {pct(row['by_wh'][worst])}: {reason}. Should be back this week.",
            )
        elif rng.random() < 0.25:
            say("supply-chain", rng.choice(["Sunil", "Partha", "Zoya"]), post, 10, rng.randint(5, 50), rng.choice(ACKS))

    # #leadership: the month's GMV on the second working day, and Harish's reply
    months = facts["gmv_months"]
    for i, row in enumerate(months):
        post = _workday(_next_month(row["month"]) + timedelta(days=1))
        if post < date(2025, 3, 3) or i == 0:
            continue
        change = row["gmv"] / months[i - 1]["gmv"] - 1
        last_year = next((m for m in months if m["month"] == row["month"].replace(year=row["month"].year - 1)), None)
        yoy = (
            f", and {'+' if row['gmv'] >= last_year['gmv'] else ''}{pct(row['gmv'] / last_year['gmv'] - 1)} on "
            f"last year"
            if last_year
            else ""
        )
        say(
            "leadership",
            "Lavanya",
            post,
            10,
            rng.randint(0, 40),
            f"{row['month']:%B} closed at {inr(row['gmv'])} GMV from {row['orders']:,} orders, "
            f"{'+' if change >= 0 else ''}{pct(change)} on {months[i - 1]['month']:%B}{yoy}.",
            (EXEC, "GMV by month") if rng.random() < 0.3 else None,
        )
        if rng.random() < 0.7:
            say(
                "leadership",
                "Harish",
                post,
                11,
                rng.randint(0, 50),
                rng.choice(
                    [
                        "Thanks Lavanya.",
                        "Good month.",
                        "Ok. Let's discuss on Thursday.",
                        "Noted, thanks.",
                        "Steady. Let's keep the costs in check.",
                        "Good. What drove it?",
                    ]
                    if change >= 0
                    else ["Softer month. Expected after the sale?", "Let's look at this on Thursday.", "Ok, noted."]
                ),
            )

    # Lavanya and Neeraj: the month-end close, with COD and UPI shares
    for row in facts["cod_months"]:
        post = _workday(_next_month(row["month"]) + timedelta(days=2))
        if post < date(2025, 3, 4):
            continue
        say(
            "lavanya-neeraj",
            "Neeraj",
            post,
            16,
            rng.randint(0, 50),
            f"Close pack for {row['month']:%B} is ready. COD was {pct(row['cod'])} of orders, UPI "
            f"{pct(row['upi'])}. Refunds {inr(row['refunds'])}.",
        )
        say(
            "lavanya-neeraj",
            "Lavanya",
            post,
            17,
            rng.randint(5, 55),
            rng.choice(
                [
                    "Thanks, reviewing tonight.",
                    "Thanks Neeraj.",
                    "Good, send it to the auditors too.",
                    "Ok. Anything unusual in refunds?",
                    "Thanks. Board pack on Friday.",
                ]
            ),
        )

    # #customer-experience: Monday tickets and CSAT
    for row in facts["ticket_weeks"]:
        post = row["week"] + timedelta(days=7)
        if post < date(2025, 5, 12) or not row["tickets"]:
            continue
        csat = f"CSAT {row['csat']:.2f}" if row["csat"] else "no CSAT scores yet"
        say(
            "customer-experience",
            "Rekha",
            post,
            10,
            rng.randint(0, 40),
            rng.choice(
                [
                    f"Last week: {row['tickets']:,} tickets, {csat}, "
                    f"first reply {row['first_reply']:.0f} minutes on average.",
                    f"Tickets last week {row['tickets']:,}, {csat}. First reply {row['first_reply']:.0f} minutes.",
                    f"Weekly care numbers: {row['tickets']:,} tickets, {csat}, "
                    f"{row['first_reply']:.0f} minutes to first reply.",
                ]
            ),
        )
        if rng.random() < 0.45:
            say(
                "customer-experience",
                "Imran",
                post,
                11,
                rng.randint(0, 50),
                rng.choice(
                    [
                        "Returns queue is clear.",
                        "Refund tickets are mostly bank transfer delays.",
                        "Ok, thanks.",
                        "Size and fit tickets are steady.",
                        "Two agents on leave this week, first reply may slip.",
                    ]
                ),
            )

    # #product-app: orders by platform on Tuesdays, from August 2025
    for row in facts["platform_weeks"]:
        post = row["week"] + timedelta(days=8)
        if post < date(2025, 8, 12):
            continue
        total = row["android"] + row["ios"] + row["web"]
        apps = (row["android"] + row["ios"]) / total if total else 0
        say(
            "product-app",
            "Aniket",
            post,
            11,
            rng.randint(0, 50),
            f"Orders by platform last week: Android {row['android']:,}, iOS {row['ios']:,}, website {row['web']:,}. "
            f"The apps were {pct(apps)} of orders.",
        )
        if rng.random() < 0.3:
            say("product-app", "Varun", post, 12, rng.randint(0, 50), rng.choice(ACKS))

    # #growth-marketing: Tuesday paid media note, from April 2025
    for row in facts["spend_weeks"]:
        post = row["week"] + timedelta(days=8)
        if post < date(2025, 4, 22) or not row["spend"]:
            continue
        say(
            "growth-marketing",
            "Siddharth",
            post,
            10,
            rng.randint(0, 50),
            rng.choice(
                [
                    f"Paid media last week: {inr(row['spend'])} spent, ROAS {row['roas']:.2f}. Best {row['best']} at "
                    f"{row['best_roas']:.2f}, weakest {row['worst']} at {row['worst_roas']:.2f}.",
                    f"Spend last week {inr(row['spend'])}, return {row['roas']:.2f} per rupee. "
                    f"{row['best']} on top again.",
                    f"Weekly paid media: {inr(row['spend'])}, ROAS {row['roas']:.2f}. {row['worst']} is the drag at "
                    f"{row['worst_roas']:.2f}.",
                ]
            ),
        )
        if rng.random() < 0.35:
            say(
                "growth-marketing",
                "Tanya",
                post,
                11,
                rng.randint(0, 50),
                rng.choice(
                    [
                        "Ok.",
                        "Keep YouTube capped.",
                        "Fine. Shift a bit more to Google Shopping.",
                        "Thanks Siddharth.",
                        "Let's hold the budget this week.",
                    ]
                ),
            )

    # #category-team: a category head on their own groups, Mondays from June 2025
    for i, row in enumerate(facts["category_weeks"]):
        post = row["week"] + timedelta(days=7)
        if post < date(2025, 6, 9) or i == 0:
            continue
        before = facts["category_weeks"][i - 1]["by_group"]
        heads = [h for h in ("Ira", "Kunal", "Divya") if here(h, post)]
        head = heads[rng.randrange(len(heads))]
        parts = []
        for group in [g for g, h in GROUP_HEADS.items() if h == head]:
            now_, then = row["by_group"].get(group, 0), before.get(group, 0)
            change = f", {'+' if now_ >= then else ''}{pct(now_ / then - 1)} on the week before" if then else ""
            parts.append(f"{group} {inr(now_)}{change}")
        say("category-team", head, post, 11, rng.randint(0, 50), "Last week: " + "; ".join(parts) + ".")
        if rng.random() < 0.3:
            analyst = "Shreya" if here("Shreya", post) else "Zoya"
            say(
                "category-team",
                analyst,
                post,
                12,
                rng.randint(0, 50),
                rng.choice(
                    [
                        "Matches the board.",
                        "Sale weeks will look higher, compare with the same week last year.",
                        "I'll add it to the scorecard review.",
                        "Thanks, noted.",
                    ]
                ),
            )

    # Sales: announced in #general on the first day and wrapped after the last (the 2026 festive sale and the
    # Year-End Sale are written by hand)
    for sale in facts["sales"]:
        start, end = sale["start"], sale["end"]
        if start < date(2025, 2, 3) or sale["name"].startswith(("Big Festive Sale 2026", "Year-End Sale 2026")):
            continue
        who = "Tanya" if here("Tanya", start) else "Harish"
        say(
            "general",
            who,
            _workday(start),
            9,
            rng.randint(30, 55),
            f"{sale['name']} is live till {end:%d %B}: {sale['offer'][0].lower()}{sale['offer'][1:]}.",
        )
        wrap = _workday(end + timedelta(days=1))
        if sale["actual"] and wrap <= LAST_DAY:
            ahead = sale["actual"] / sale["plan"] - 1
            say(
                "general",
                who,
                wrap,
                10,
                rng.randint(0, 50),
                f"{sale['name']} wrap: {inr(sale['actual'])} GMV against a plan of {inr(sale['plan'])}, "
                f"{'+' if ahead >= 0 else ''}{pct(ahead)}. Thanks everyone.",
            )

    # Daily summaries in the two festive sale channels (days written by hand are skipped)
    written = {date(2026, 10, 16), date(2026, 10, 17), date(2026, 10, 21), date(2026, 11, 1), date(2026, 11, 4),
               date(2026, 11, 6)}  # fmt: skip
    for day, (gmv, orders) in sorted(facts["sale_days"].items()):
        if day in written:
            continue
        channel = "big-festive-sale-2025" if day.year == 2025 else "diwali-2026-war-room"
        say(
            channel,
            "Zoya",
            day,
            22,
            rng.randint(10, 50),
            rng.choice(
                [
                    f"{day:%d %b}: {inr(gmv)} GMV, {orders:,} orders.",
                    f"Today: {inr(gmv)} from {orders:,} orders.",
                    f"{day:%A}: {orders:,} orders, {inr(gmv)} GMV.",
                ]
            ),
        )

    # App releases
    for version, day, what in RELEASES:
        released = datetime.strptime(day, "%Y-%m-%d").date()
        say("product-app", "Aniket", released, 12, 0, f"App {version} is out on Android and iOS: {what}.")
        say(
            "product-app",
            "Aniket",
            released + timedelta(days=7),
            11,
            30,
            f"{version} adoption after a week looks fine. No crash spike.",
        )

    # Welcomes in #general on the day each person joins
    for who, day in sorted(joined.items(), key=lambda kv: kv[1]):
        if who == "Meera":
            continue
        greeter = "Prakash" if who != "Prakash" and rng.random() < 0.3 else "Meera"
        say(
            "general",
            greeter,
            day,
            15,
            rng.randint(0, 40),
            rng.choice(
                [
                    f"Welcome @{who}! Your boards are under Boards on the left, ask anything in #data-requests.",
                    f"Please welcome @{who}, who joins us today.",
                    f"Welcome to Askboard, @{who}.",
                ]
            ),
        )

    for stamp, who, text in HOLIDAYS:
        moment = datetime.strptime(stamp, "%Y-%m-%d %H:%M")
        say("general", who, moment.date(), moment.hour, moment.minute, text)

    # #data-requests: everyday asks, about one a week, each answered the same day
    day = date(2025, 3, 12)
    asks = list(DATA_ASKS)
    while day <= LAST_DAY:
        rng.shuffle(asks)
        for asker, ask, helper, answer in asks:
            if here(asker, day) and here(helper, day):
                say("data-requests", asker, day, 11, rng.randint(0, 50), ask)
                say("data-requests", helper, day, 14 + rng.randint(0, 2), rng.randint(0, 50), answer)
                say("data-requests", asker, day, 17, rng.randint(0, 40), rng.choice(ACKS))
                break
        day = _workday(day + timedelta(days=rng.randint(5, 9)))

    # The data crew's Monday plan
    day = date(2025, 2, 17)
    while day <= LAST_DAY:
        crew = [p for p in ("Zoya", "Prakash", "Varun") if here(p, day)]
        jobs = ", ".join(f"{p} {rng.choice(CREW_WORK[p])}" for p in crew)
        say("data-crew", "Meera", day, 9, rng.randint(15, 45), f"This week: {jobs}.")
        for person in crew:
            if rng.random() < 0.55:
                say("data-crew", person, day, 9 + rng.randint(1, 2), rng.randint(0, 59), rng.choice(CREW_REPLIES))
        day += timedelta(days=7)
    return out


def routine_comments(facts: dict[str, Any]) -> list[tuple[str, str, str, str]]:
    """Board comments from the data: the month on the Executive overview, the close on Finance, bad weeks on Supply
    chain."""
    rng = random.Random(20250204)
    out: list[tuple[str, str, str, str]] = []
    for row in facts["gmv_months"]:
        post = _workday(_next_month(row["month"]) + timedelta(days=3))
        if date(2025, 3, 1) <= post <= LAST_DAY and rng.random() < 0.6:
            out.append(
                (
                    EXEC,
                    rng.choice(["Harish", "Lavanya", "Meera"]),
                    _at(post, 10, rng.randint(0, 50)),
                    f"{row['month']:%B}: {inr(row['gmv'])}. "
                    + rng.choice(
                        [
                            "In line with the plan.",
                            "Sale months stand out on the line.",
                            "Steady.",
                            "Watch the COD share next to it.",
                        ]
                    ),
                )
            )
        if date(2025, 3, 21) <= post <= LAST_DAY and rng.random() < 0.5:
            out.append(
                (
                    FINANCE,
                    "Neeraj",
                    _at(post, 15, rng.randint(0, 50)),
                    f"{row['month']:%B} close numbers are in. Collected and net received are on the first chart.",
                )
            )
    for row in facts["ontime_weeks"]:
        post = row["week"] + timedelta(days=7)
        if date(2025, 3, 26) <= post <= LAST_DAY and row["rate"] < 0.85:
            out.append(
                (
                    SUPPLY,
                    "Manoj",
                    _at(post, 12, rng.randint(0, 50)),
                    f"On-time {pct(row['rate'])} last week. See the by-warehouse chart before the call.",
                )
            )
    return out
