"""Paylark's everyday Team chat between the story scenes: huddles, data requests, bank issues, month-end and the rest
(sample data for local development only).

Each template is a short exchange in one place. history.py picks working days in each place's active months
(busier around the story's events), fills the slots and posts the lines as the people themselves. Roles A, B and
C are drawn from the pools given; "@B" mentions whoever plays B. Slots: {zone} {zone2} {product} {bank} {city}
{month} {day} {n} {n2} {n3} {pct} to {pct9}, {lakh} {crore} {rupees}.
"""

from __future__ import annotations

from typing import Any

MANAGERS = ["Debjani Ghosh", "Manoj Pandey", "Sreeja Nair"]
HEADS = ["Amrita Saxena", "Karthik Subramanian"]
RISK = ["Varun Bhatia", "Zoya Sheikh", "Rhea Dsouza"]
CREDIT = ["Prakash Hegde", "Ishita Chawla"]
DATA = ["Omkar Deshpande", "Kabir Malhotra"]
PAYOPS = ["Nikhil Fernandes", "Tejas Patil"]
LEADERS = ["Raghav Menon", "Mohit Khanna", "Nandita Sen"]
EVERYONE_ELSE = ["Varun Bhatia", "Zoya Sheikh", "Rhea Dsouza", "Prakash Hegde", "Ishita Chawla", "Nikhil Fernandes",
                 "Tejas Patil", "Ayesha Khan", "Debjani Ghosh", "Manoj Pandey", "Sreeja Nair", "Amrita Saxena",
                 "Karthik Subramanian", "Deepa Venkatesh", "Lalitha Srinivasan", "Mohit Khanna",
                 "Nandita Sen"]  # fmt: skip

# place -> (messages to aim for, [(role pools, lines)])
Template = tuple[dict[str, list[str]], list[tuple[str, str]]]
CHATTER: dict[str, tuple[int, list[Template]]] = {
    "#collections": (420, [
        ({"A": MANAGERS}, [("A", "Huddle done. {zone}: {n} promises to pay yesterday, {n2} broken.")]),
        ({"A": MANAGERS, "B": MANAGERS}, [("A", "Morning. {zone} call list is longer today, month-start EMIs bounced."),
                                         ("B", "Same here. NACH bounces are up after the salary delay at a few "
                                               "companies.")]),
        ({"A": MANAGERS, "B": ["Zoya Sheikh"]}, [("A", "@B the call list shows a closed loan in {city}. Paid "
                                                       "yesterday by UPI."),
                                                ("B", "It refreshes every morning at 6:30, it drops off tomorrow.")]),
        ({"A": MANAGERS}, [("A", "{zone} efficiency last 30 days at {pct}. Target is 96, we are close.")]),
        ({"A": MANAGERS, "B": MANAGERS}, [("A", "Agency in {city} is not updating outcomes on time again."),
                                         ("B", "Escalate to the vendor manager, we had the same issue last month."),
                                         ("A", "Done, mail sent.")]),
        ({"A": MANAGERS, "B": ["Kabir Malhotra", "Zoya Sheikh"]},
         [("A", "Can we get PTP kept rate by agent team?"),
          ("B", "Collections actions has agent_team, I'll add it as a filter on the board."),
          ("A", "Thank you!")]),
        ({"A": MANAGERS}, [("A", "Reminder: no calls after 7 pm borrower's time. One complaint from {city} this "
                                 "week.")]),
        ({"A": MANAGERS, "B": HEADS}, [("A", "@B {zone} had {n} new 30+ DPD accounts this week, mostly personal "
                                             "loans."),
                                      ("B", "Noted. Any pattern by employer or city?"),
                                      ("A", "Mostly two small companies in {city} that delayed salaries.")]),
        ({"A": MANAGERS}, [("A", "Legal notices sent for {n} accounts above 90 DPD in {zone}.")]),
        ({"A": MANAGERS, "B": MANAGERS}, [("A", "Field team in {city} short by two people this week."),
                                         ("B", "We can lend one from the nearest branch if needed.")]),
        ({"A": MANAGERS}, [("A", "Good day in {zone}: {lakh} recovered on 60+ DPD accounts.")]),
        ({"A": ["Zoya Sheikh"], "B": MANAGERS}, [("A", "Collected against target by zone is updated for {month}."),
                                                ("B", "{zone} at {pct}. We'll close the gap next month.")]),
        ({"A": MANAGERS}, [("A", "{n} borrowers in {zone} asked for EMI date change to the 10th. Sent to credit "
                                 "ops.")]),
        ({"A": MANAGERS, "B": ["Varun Bhatia", "Zoya Sheikh"]},
         [("A", "Is the 30+ DPD on the board including written-off loans?"),
          ("B", "No, written-off loans are out of the loan book. They show separately in the written off metric.")]),
    ]),
    "#risk-and-credit": (360, [
        ({"A": RISK}, [("A", "{month} DPD snapshot is in. 30+ DPD overall {pct3}, East {pct4}.")]),
        ({"A": RISK, "B": ["Nandita Sen"]}, [("A", "Monday note for @B: book grew {pct5} last month, 30+ DPD flat."),
                                           ("B", "Thanks. Any zone to worry about?"),
                                           ("A", "{zone} slightly up, mostly BNPL.")]),
        ({"A": CREDIT, "B": RISK}, [("A", "Manual review queue at {n} today. Is the auto-approval threshold "
                                         "right?"),
                                   ("B", "It's working as designed. Volumes are just higher this week.")]),
        ({"A": RISK, "B": CREDIT}, [("A", "Bureau band 650-699 approvals look high this month."),
                                   ("B", "We approved more salaried borrowers there, within policy."),
                                   ("A", "OK, will watch the vintage.")]),
        ({"A": RISK}, [("A", "Roll rate 1-30 to 31-60 is {pct6} this month, a little better than last.")]),
        ({"A": CREDIT}, [("A", "Policy note: FOIR cap stays at 50% for personal loans. No changes this quarter.")]),
        ({"A": RISK, "B": RISK}, [("A", "Vintage curves refreshed. {month} vintage tracking below the 2025 "
                                       "average."),
                                 ("B", "Nice, v4 effect showing.")]),
        ({"A": ["Ayesha Khan"], "B": RISK}, [("A", "Any spike in first EMI defaults from {city}?"),
                                           ("B", "Slightly, {n} loans. Sending you the list.")]),
        ({"A": RISK, "B": ["Kabir Malhotra"]}, [("A", "@B the Loan book by DPD bucket dataset took long this "
                                                    "morning."),
                                               ("B", "It's on the morning import now, should be fast from tomorrow.")]),
        ({"A": CREDIT}, [("A", "Decline reasons this week: most are bureau score and FOIR, as usual.")]),
        ({"A": RISK, "B": ["Nandita Sen"]}, [("A", "Gross NPA at {pct7}, well under the 2% ceiling."),
                                           ("B", "Good. Keep provisioning as is.")]),
        ({"A": CREDIT, "B": CREDIT}, [("A", "Can we lower the MSME minimum vintage to 2 years?"),
                                     ("B", "Let's wait for the Q-end numbers. MSME is our best book, no rush.")]),
        ({"A": RISK}, [("A", "Credit risk board refreshed, pivot now shows today's buckets.")]),
    ]),
    "#paylark-pay-ops": (360, [
        ({"A": PAYOPS}, [("A", "Yesterday: success rate {pct8}, {n} failed payments. {bank} had a short dip in the "
                               "evening.")]),
        ({"A": PAYOPS, "B": PAYOPS}, [("A", "{bank} timing out since 10:20."),
                                     ("B", "Raised with the sponsor bank. They see it too."),
                                     ("A", "Recovered at 10:50.")]),
        ({"A": PAYOPS}, [("A", "Weekly settlements done. {n} merchants paid, all on time.")]),
        ({"A": PAYOPS, "B": ["Mohit Khanna"]}, [("A", "Payments value this month crossed {crore} already."),
                                               ("B", "Good. Which category is growing fastest?"),
                                               ("A", "Grocery and pharmacy, mostly tier 2 cities.")]),
        ({"A": PAYOPS, "B": ["Omkar Deshpande"]}, [("A", "@B the payments dataset shows no data after 2 pm."),
                                                  ("B", "MySQL replica was lagging. Fixed, try now."),
                                                  ("A", "Working, thanks.")]),
        ({"A": PAYOPS}, [("A", "Merchant in {city} complaining about a missing payout. Checked, it was a holiday, "
                               "goes out tomorrow.")]),
        ({"A": PAYOPS}, [("A", "{n} new merchants onboarded this week, most in {zone}.")]),
        ({"A": ["Nikhil Fernandes"], "B": ["Ayesha Khan"]}, [("A", "@B one merchant in {city} with many refunds, "
                                                                 "can you look?"),
                                                            ("B", "Checking. Looks like a genuine returns issue, "
                                                                  "not fraud.")]),
        ({"A": PAYOPS}, [("A", "Failure reasons yesterday: mostly 'Insufficient balance', nothing on our side.")]),
        ({"A": PAYOPS, "B": PAYOPS}, [("A", "TV in the ops room is showing old numbers."),
                                     ("B", "Refreshes every 5 minutes. Restarted the TV, fine now.")]),
        ({"A": PAYOPS}, [("A", "MDR income for {month} is in the settlements dataset now.")]),
    ]),
    "#fraud-and-disputes": (230, [
        ({"A": ["Ayesha Khan"]}, [("A", "Disputes this week: {n} raised, {n2} closed. Nothing unusual.")]),
        ({"A": ["Ayesha Khan"], "B": PAYOPS}, [("A", "@B chargeback from {bank} on a {city} merchant, amount "
                                                     "{rupees}."),
                                              ("B", "Merchant has the delivery proof, sending it.")]),
        ({"A": ["Ayesha Khan"], "B": ["Lalitha Srinivasan"]}, [("A", "Disputes closed within 30 days: {pct9} last "
                                                                     "quarter."),
                                                              ("B", "Thank you. I'll put it in the compliance "
                                                                    "review.")]),
        ({"A": ["Ayesha Khan"], "B": ["Varun Bhatia"]}, [("A", "Seeing a few BNPL applications with mismatched "
                                                              "PAN and phone in {city}."),
                                                        ("B", "Send me the IDs, I'll check the bureau data.")]),
        ({"A": ["Ayesha Khan"]}, [("A", "Fraud rules export for this week is uploaded. Precision stable.")]),
        ({"A": ["Prakash Hegde"], "B": ["Ayesha Khan"]}, [("A", "Are genuine customers getting caught by the "
                                                               "phone rule?"),
                                                         ("B", "{n} in the manual queue this week, all cleared within "
                                                               "a day.")]),
    ]),
    "#data-requests": (330, [
        ({"A": EVERYONE_ELSE, "B": DATA}, [("A", "Can I get {product} disbursals by city for {month}?"),
                                          ("B", "Use the Lending portfolio overview, second tab, filter Product. "
                                                "Saved a view for you."),
                                          ("A", "Got it, thanks!")]),
        ({"A": EVERYONE_ELSE, "B": DATA}, [("A", "Getting 'This uses a column you can't see' on a chart."),
                                          ("B", "That's the personal data rule: phone and PAN are only for Credit "
                                                "and Collections. Use the chart without those columns."),
                                          ("A", "Understood.")]),
        ({"A": EVERYONE_ELSE, "B": ["Omkar Deshpande"]}, [("A", "Can the board show data till yesterday? It shows "
                                                               "till the day before."),
                                                         ("B", "Morning import runs at 6:30. If you open before "
                                                               "that, you see the day before."),
                                                         ("A", "Ah OK.")]),
        ({"A": EVERYONE_ELSE, "B": DATA}, [("A", "Please add me to the {zone} digest."),
                                          ("B", "Done, you will get it from Monday.")]),
        ({"A": EVERYONE_ELSE, "B": RISK}, [("A", "What's the difference between 30+ DPD and GNPA on the boards?"),
                                          ("B", "30+ DPD is the share of the book more than 30 days late. GNPA is "
                                                "90 days or more. Both are in the Data glossary.")]),
        ({"A": EVERYONE_ELSE, "B": DATA}, [("A", "Can I export this chart to Excel?"),
                                          ("B", "Yes, from the tile menu, Download data. CSV opens in Excel.")]),
        ({"A": DATA}, [("A", "Heads up: Paylark Lending will be slow for 10 minutes at 7 pm for maintenance.")]),
        ({"A": EVERYONE_ELSE, "B": ["Omkar Deshpande"]}, [("A", "SQL editor says I can't read Paylark Lending."),
                                                         ("B", "Access rules cover your role on that source, so the "
                                                               "editor can't read it. Use the datasets, or ask us for "
                                                               "a query."),
                                                         ("A", "OK, will ask here then.")]),
        ({"A": EVERYONE_ELSE, "B": DATA}, [("A", "Is there a dataset with EMIs by payment mode?"),
                                          ("B", "EMI collections has payment_mode. Saved a chart for you.")]),
        ({"A": DATA}, [("A", "New in Askboard: verified answers. Ask the data team for a number once, then "
                             "everyone gets the same one.")]),
        ({"A": EVERYONE_ELSE, "B": DATA}, [("A", "Board is slow this morning."),
                                          ("B", "Payments database had a long backup, back to normal now.")]),
    ]),
    "#general": (190, [
        ({"A": ["Kabir Malhotra", "Raghav Menon"]}, [("A", "Town hall on Friday at 4 pm, ground floor. Q{n3} "
                                                         "numbers and plans.")]),
        ({"A": EVERYONE_ELSE}, [("A", "Lunch order from the canteen is late today, FYI.")]),
        ({"A": ["Kabir Malhotra"]}, [("A", "Askboard tip: star a board and it opens on your Home page.")]),
        ({"A": EVERYONE_ELSE, "B": EVERYONE_ELSE}, [("A", "Anyone has a spare HDMI cable for meeting room 3?"),
                                                   ("B", "Left one on the table.")]),
        ({"A": ["Raghav Menon"]}, [("A", "Thank you all for a strong {month}. Loan book growth on track.")]),
        ({"A": EVERYONE_ELSE}, [("A", "Office closed on Monday for the festival holiday. Have a good long "
                                      "weekend!")]),
        ({"A": ["Kabir Malhotra"]}, [("A", "Askboard tip: the bell shows when someone mentions you in Team chat "
                                           "or a board comment.")]),
        ({"A": EVERYONE_ELSE, "B": EVERYONE_ELSE}, [("A", "Happy birthday @B!"), ("B", "Thank you!")]),
    ]),
    "#finance-close": (150, [
        ({"A": ["Deepa Venkatesh"]}, [("A", "{month} close: day 1. Interest income booked, waiting for the bank "
                                            "statements.")]),
        ({"A": ["Deepa Venkatesh"], "B": ["Omkar Deshpande"]}, [("A", "@B new workbook for {month} is in the shared "
                                                                     "drive."),
                                                               ("B", "Replaced the file. Finance & treasury shows "
                                                                     "{month} now."),
                                                               ("A", "Perfect, thanks!")]),
        ({"A": ["Mohit Khanna"], "B": ["Deepa Venkatesh"]}, [("A", "Opex over budget again?"),
                                                           ("B", "Slightly, collections agencies and cloud. Will "
                                                                 "share the variance by cost head.")]),
        ({"A": ["Deepa Venkatesh"]}, [("A", "{month} close done. P&L on the Finance & treasury board.")]),
        ({"A": ["Mohit Khanna"], "B": ["Kabir Malhotra"]}, [("A", "@B can the month-end pack go to the board "
                                                                "members too?"),
                                                           ("B", "Only people on Askboard. I'll send the PDF to "
                                                                 "you to forward.")]),
    ]),
    "#leadership": (90, [
        ({"A": ["Kabir Malhotra"]}, [("A", "Monday snapshot: loan book up {pct5} last month, 30+ DPD {pct3}, "
                                           "payments value up.")]),
        ({"A": ["Nandita Sen"], "B": ["Raghav Menon"]}, [("A", "Risk committee next Thursday. Agenda: {zone}, BNPL "
                                                             "and provisioning."),
                                                        ("B", "OK. Add the scorecard review.")]),
        ({"A": ["Mohit Khanna"], "B": ["Raghav Menon"]}, [("A", "Cost of funds offer from the new lender at 10.2%."),
                                                         ("B", "Good, take it if the tenor is three years.")]),
    ]),
}  # fmt: skip

# Extra weight for the busy months, by place: (first day, last day, multiplier)
BUSY: dict[str, list[tuple[str, str, float]]] = {
    "#collections": [("2026-07-01", "2026-09-30", 2.2), ("2026-03-15", "2026-04-10", 1.4)],
    "#risk-and-credit": [("2026-03-01", "2026-04-30", 2.0), ("2026-07-15", "2026-09-30", 1.8),
                         ("2025-10-01", "2025-11-15", 1.5)],
    "#paylark-pay-ops": [("2026-06-10", "2026-06-30", 2.5), ("2025-10-10", "2025-11-10", 1.4),
                         ("2026-10-20", "2026-11-20", 1.4)],
    "#fraud-and-disputes": [("2026-08-15", "2026-10-15", 2.6)],
    "#finance-close": [("2026-03-20", "2026-04-15", 2.0)],
    "#data-requests": [("2025-04-01", "2025-06-30", 1.5)],
}  # fmt: skip

SLOTS: dict[str, list[Any]] = {
    "zone": ["North", "South", "East", "West", "Central"],
    "product": ["Personal loan", "BNPL", "MSME loan"],
    "bank": ["HDFC Bank", "ICICI Bank", "SBI", "Axis Bank", "Kotak", "Bank of Baroda", "PNB", "Canara Bank"],
    "city": ["Lucknow", "Jaipur", "Pune", "Nagpur", "Indore", "Bhopal", "Guwahati", "Kolkata", "Bhubaneswar",
             "Chennai", "Coimbatore", "Hyderabad", "Bengaluru", "Kochi", "Ahmedabad", "Surat", "Thane", "Patna",
             "Kanpur", "Raipur"],
}  # fmt: skip

# Direct messages and small groups: (people pools, lines). Two roles make a DM ("dm:A|B"), three a group DM.
DIRECT_TARGET = 300
DIRECT: list[Template] = [
    ({"A": ["Kabir Malhotra"], "B": ["Omkar Deshpande"]},
     [("A", "Did the 6:30 imports finish? Loan book looked a day old on my phone."),
      ("B", "Finished at 6:41, the lending replica was slow. It's fresh now."),
      ("A", "Thanks. Can we move it to 6:15 next week?"),
      ("B", "Yes, will change the schedule.")]),
    ({"A": ["Omkar Deshpande"], "B": ["Kabir Malhotra"]},
     [("A", "{n2} new access requests in #data-requests this week. All within policy, approving them."),
      ("B", "Go ahead. Keep the access rule on Paylark Lending for zone heads as it is.")]),
    ({"A": ["Kabir Malhotra"], "B": ["Varun Bhatia"]},
     [("A", "Can you add a note on the Credit risk board comments about the {zone} uptick before Monday?"),
      ("B", "Will do. It's mostly BNPL in two cities."),
      ("A", "Perfect.")]),
    ({"A": ["Varun Bhatia"], "B": ["Kabir Malhotra"]},
     [("A", "Vintage curves dataset is slow when I split by zone and product."),
      ("B", "Try it now, Omkar switched it to the daily import at 6:45."),
      ("A", "Much faster, thanks!")]),
    ({"A": ["Kabir Malhotra"], "B": ["Nikhil Fernandes"]},
     [("A", "{bank} success rate dipped at lunch. Anything on your side?"),
      ("B", "Their switch had a short issue, NPCI notice came at 2. Back above {pct8} now.")]),
    ({"A": ["Nikhil Fernandes"], "B": ["Kabir Malhotra"]},
     [("A", "Can the TV on the ops floor also show the fraud board?"),
      ("B", "Added it to the playlist. It flips between the two boards.")]),
    ({"A": ["Kabir Malhotra"], "B": ["Zoya Sheikh"]},
     [("A", "Thanks for the Monday pack, Nandita liked the vintage section."),
      ("B", "Glad it helped! I'll keep the same layout.")]),
    ({"A": ["Zoya Sheikh"], "B": ["Kabir Malhotra"]},
     [("A", "The 30+ DPD alert email went to Rhea as well, should we keep her on it?"),
      ("B", "Yes for now, she covers the North book.")]),
    ({"A": ["Kabir Malhotra"], "B": ["Deepa Venkatesh"]},
     [("A", "Is the {month} workbook final? I want to refresh the Finance & treasury board once."),
      ("B", "Final as of this morning. Go ahead.")]),
    ({"A": ["Mohit Khanna"], "B": ["Kabir Malhotra"]},
     [("A", "Can I get cost of funds by lender for the board meeting?"),
      ("B", "It's on Finance & treasury, second tab. I'll send you the PDF too.")]),
    ({"A": ["Raghav Menon"], "B": ["Kabir Malhotra"]},
     [("A", "Nice work on the boards. The team actually opens them now."),
      ("B", "Thank you! Next is the call list for collections on phones.")]),
    ({"A": ["Kabir Malhotra"], "B": ["Nandita Sen"]},
     [("A", "Draft of the risk committee pack is on the Credit risk board, my notes are in its comments."),
      ("B", "Thanks, will read it tonight.")]),
    ({"A": ["Ayesha Khan"], "B": ["Kabir Malhotra"]},
     [("A", "Can Lalitha see dispute amounts but not card or UPI ids?"),
      ("B", "Yes, the column rule hides payer ids for Compliance. She sees amounts and status.")]),
    ({"A": ["Lalitha Srinivasan"], "B": ["Kabir Malhotra"]},
     [("A", "For the RBI inspection I need the audit trail for board access in {month}."),
      ("B", "Settings, Audit trail, filter by boards.")]),
    ({"A": ["Kabir Malhotra"], "B": ["Debjani Ghosh"]},
     [("A", "How is the call list working for the East team?"),
      ("B", "Much better than the Excel. Agents like the most overdue first order.")]),
    ({"A": ["Varun Bhatia"], "B": ["Zoya Sheikh"]},
     [("A", "Can you check the {month} roll rates before I send the pack?"),
      ("B", "Checked. 1-30 to 31-60 at {pct6}, matches the board."),
      ("A", "Thanks!")]),
    ({"A": ["Zoya Sheikh"], "B": ["Rhea Dsouza"]},
     [("A", "Can you take the North vintage cut today?"),
      ("B", "Sure, will share by 5.")]),
    ({"A": ["Nikhil Fernandes"], "B": ["Tejas Patil"]},
     [("A", "Settlement file from {bank} is late again."),
      ("B", "Chasing them. Will update in the channel once it lands.")]),
    ({"A": ["Omkar Deshpande"], "B": ["Nikhil Fernandes"]},
     [("A", "MySQL replica lag was 4 minutes this morning, the success rate tile may look flat."),
      ("B", "Noticed, thanks for the heads up.")]),
    ({"A": ["Ayesha Khan"], "B": ["Nikhil Fernandes"]},
     [("A", "{n2} merchants in {city} with repeat chargebacks. Can you hold settlements?"),
      ("B", "On hold from tomorrow. Send me the list.")]),
    ({"A": ["Prakash Hegde"], "B": ["Ishita Chawla"]},
     [("A", "Approval rate is up this week. Anything in the policy changed?"),
      ("B", "No change. More salaried applications from the {city} campaign.")]),
    ({"A": ["Deepa Venkatesh"], "B": ["Mohit Khanna"]},
     [("A", "Opex variance by cost head is on the board now."),
      ("B", "Good. Let's discuss collections agency spend on Thursday.")]),
    ({"A": ["Amrita Saxena"], "B": ["Manoj Pandey"]},
     [("A", "{city} branch says their collections number on the board is low."),
      ("B", "It is right, two agencies changed this month. I'll call the branch.")]),
    ({"A": ["Karthik Subramanian"], "B": ["Sreeja Nair"]},
     [("A", "South call list is long today. Need help from my team?"),
      ("B", "Two people for the afternoon would help, thanks.")]),
    ({"A": ["Omkar Deshpande"], "B": ["Varun Bhatia"]},
     [("A", "Added emi_due_date to the EMI collections dataset."),
      ("B", "Perfect, that's what I needed for the bucket chart.")]),
    ({"A": ["Kabir Malhotra"], "B": ["Omkar Deshpande"], "C": ["Varun Bhatia"]},
     [("A", "Quick one: do we keep the 6:30 refresh for Lending or move to 7?"),
      ("B", "6:30 is fine for the database, imports finish by 6:45."),
      ("C", "Keep 6:30 please, Zoya builds the pack at 8.")]),
    ({"A": ["Debjani Ghosh"], "B": ["Manoj Pandey"], "C": ["Sreeja Nair"]},
     [("A", "Can we align the huddle time to 9:15 for all zones?"),
      ("B", "Fine with me."),
      ("C", "Works.")]),
    ({"A": ["Nikhil Fernandes"], "B": ["Ayesha Khan"], "C": ["Omkar Deshpande"]},
     [("A", "Merchant dispute export for {month}, who owns it this time?"),
      ("B", "I'll do it from the Fraud & disputes board."),
      ("C", "Ping me if the CSV looks short.")]),
]  # fmt: skip

# Board comment threads: board -> (people pools, lines).
BOARD_TARGET = 150
BOARD_TALK: dict[str, list[Template]] = {
    "Lending portfolio overview": [
        ({"A": [*LEADERS, "Varun Bhatia"], "B": ["Varun Bhatia", "Kabir Malhotra"]},
         [("A", "Disbursed this month is ahead of last year. Which product?"),
          ("B", "Mostly {product}, {zone} zone leads.")]),
        ({"A": HEADS}, [("A", "{zone} numbers match our branch report this month.")]),
        ({"A": ["Varun Bhatia"]}, [("A", "Refreshed with {month} close. Loan book now {crore} higher than a quarter "
                                         "ago.")]),
    ],
    "Credit risk": [
        ({"A": RISK, "B": ["Nandita Sen", "Varun Bhatia"]},
         [("A", "{month} DPD snapshot loaded. East is the one to watch."),
          ("B", "Thanks. Add it to the risk committee agenda.")]),
        ({"A": ["Nandita Sen"], "B": RISK},
         [("A", "Why does BNPL 30+ DPD look higher than last quarter?"),
          ("B", "Festive vintages maturing. Same pattern as last year, see the vintage tab.")]),
    ],
    "Collections": [
        ({"A": MANAGERS}, [("A", "{zone}: collection efficiency at {pct} for the month so far.")]),
        ({"A": MANAGERS, "B": ["Zoya Sheikh"]},
         [("A", "Can the call list show the agent team?"), ("B", "Added the column, refresh the page.")]),
    ],
    "Paylark Pay payments": [
        ({"A": [*PAYOPS, "Mohit Khanna"], "B": ["Nikhil Fernandes"]},
         [("A", "Why the dip on the success rate chart this week?"),
          ("B", "{bank} had a two hour issue on {day}. Back to normal.")]),
    ],
    "Fraud & disputes": [
        ({"A": ["Ayesha Khan"]}, [("A", "{n2} new chargebacks this week, all within the 30 day window.")]),
        ({"A": ["Lalitha Srinivasan", "Nikhil Fernandes"], "B": ["Ayesha Khan"]},
         [("A", "Is the money saved by fraud rules net of reversals?"), ("B", "Yes, net. Explained in the chart "
                                                                              "description.")]),
    ],
    "Finance & treasury": [
        ({"A": ["Deepa Venkatesh"]}, [("A", "{month} P&L loaded. Check the opex variance before the review.")]),
        ({"A": ["Mohit Khanna"], "B": ["Deepa Venkatesh"]},
         [("A", "Cost of funds trending down, good."), ("B", "New lines at lower rates since the last quarter.")]),
    ],
    "Underwriting funnel": [
        ({"A": CREDIT, "B": CREDIT}, [("A", "Hours to a decision went up this week."),
                                     ("B", "Manual review queue. Two underwriters were on leave.")]),
    ],
    "Compliance": [
        ({"A": ["Lalitha Srinivasan"]}, [("A", "Monthly review done for {month}. No open findings.")]),
    ],
}  # fmt: skip
