"""The conversations behind Paylark's story, as people had them (sample data for local development only).

Each scene is one conversation on one day: where it happened, when it started (India time) and the lines, in order.
`where` is "#channel", "dm:Name|Name", "group:Name|Name|Name" or "board:Board name" (the board's comment thread).
"@Name" (first name) becomes a mention. A line written as (who, text, (board, chart)) attaches that board tile as
a chart card. history.py spaces the lines a few minutes apart and posts them as the people themselves.
"""

from __future__ import annotations

from typing import Any

Line = tuple[str, str] | tuple[str, str, tuple[str, str]]
# (day, start "HH:MM", where, lines)
SCENES: list[tuple[str, str, str, list[Any]]] = [
    # --- April 2025: Askboard arrives -------------------------------------------------------------------------------
    ("2025-04-01", "10:20", "#general", [
        ("Kabir Malhotra", "Hello all, welcome to Askboard. This is where our boards, data and data questions will "
                           "live from now on. The lending database is connected as of this morning."),
        ("Kabir Malhotra", "Omkar and I will add people team by team over the next few weeks. Ask in "
                           "#data-requests if you need something."),
        ("Omkar Deshpande", "Payments database (MySQL) goes in this week. Read-only user, so nothing on Askboard "
                            "can change our systems."),
    ]),
    ("2025-04-03", "14:05", "#general", [
        ("Kabir Malhotra", "Welcome @Varun, our Head of Risk Analytics. Varun will build the first lending boards."),
        ("Varun Bhatia", "Thanks Kabir. First one will be a loan book overview, hopefully by next Tuesday."),
    ]),
    ("2025-04-08", "16:40", "#data-requests", [
        ("Varun Bhatia", "@Omkar the Loan book dataset is up. One row per loan, principal outstanding as of last "
                         "night. Can you check the zone join? Central looks small."),
        ("Omkar Deshpande", "Central is small, it only opened in January. Join is fine. I added zone head emails to "
                            "the zones table too, we will need them for access rules later."),
        ("Varun Bhatia", "Perfect, thanks."),
    ]),
    ("2025-04-15", "11:30", "#general", [
        ("Varun Bhatia", "First board is live: Lending portfolio overview. Loan book, disbursals by product and "
                         "30+ DPD.", ("Lending portfolio overview", "Loan book today")),
        ("Kabir Malhotra", "Nice. Everyone please bookmark this instead of the Monday Excel."),
    ]),
    ("2025-04-21", "15:20", "#risk-and-credit", [
        ("Varun Bhatia", "Made this channel for risk and credit discussions. @Zoya joined us today, welcome!"),
        ("Zoya Sheikh", "Hi all! Happy to be here. I will start with EMI collections and the DPD buckets."),
        ("Varun Bhatia", "Great. Use the month-end DPD snapshots table, not the live loans table, for trends."),
    ]),
    # --- May to August 2025 ------------------------------------------------------------------------------------------
    ("2025-05-05", "12:10", "#risk-and-credit", [
        ("Zoya Sheikh", "Credit risk board v1 is up. 30+ DPD by zone month by month and the bucket mix.",
         ("Credit risk", "30+ DPD by zone, month by month")),
        ("Varun Bhatia", "Looks good. @Rhea welcome to the team, please take the vintage curves next."),
        ("Rhea Dsouza", "On it. Monthly vintages, months on book up to 24?"),
        ("Varun Bhatia", "Yes, and keep product and zone so we can slice it."),
    ]),
    ("2025-05-12", "15:00", "#risk-and-credit", [
        ("Varun Bhatia", "Welcome @Prakash and @Ishita from Credit. You can see every risk board, and SQL on the "
                         "lending database."),
        ("Prakash Hegde", "Thank you. Ishita will mostly be on the underwriting funnel."),
        ("Ishita Chawla", "Hi everyone. I'll need decline reasons by bureau band, is that in the applications "
                          "table?"),
        ("Rhea Dsouza", "Yes, decision_reason and bureau_band are both there. I made a Loan applications dataset "
                        "last week, use that."),
    ]),
    ("2025-06-02", "11:15", "#paylark-pay-ops", [
        ("Nikhil Fernandes", "Paylark Pay ops channel. @Tejas and I will post daily success rate and bank issues "
                             "here."),
        ("Tejas Patil", "Morning all. Success rate yesterday was fine, only one HDFC dip around 9 pm."),
        ("Omkar Deshpande", "Payments dataset has payer bank and failure reason now. Board coming this week."),
    ]),
    ("2025-06-05", "17:20", "#paylark-pay-ops", [
        ("Nikhil Fernandes", "Paylark Pay payments board is live. Value, success rate, failures by bank.",
         ("Paylark Pay payments", "Payments value, month by month")),
        ("Kabir Malhotra", "This should go on the TV in the ops room once we have one."),
    ]),
    ("2025-07-01", "10:30", "#fraud-and-disputes", [
        ("Ayesha Khan", "Hello! Fraud and disputes channel is open. Alerts for open disputes will post here once "
                        "we set them up."),
        ("Nikhil Fernandes", "Welcome Ayesha. Disputes are in the payments database, Omkar can show you."),
    ]),
    ("2025-07-07", "16:05", "#fraud-and-disputes", [
        ("Ayesha Khan", "Set up an alert: if open disputes go above 15 it posts here every weekday at 10."),
        ("Ayesha Khan", "RBI turnaround is 30 days, so we want this number low."),
    ]),
    ("2025-08-04", "11:40", "#collections", [
        ("Debjani Ghosh", "Collections channel. @Manoj @Sreeja huddle notes go here from tomorrow."),
        ("Manoj Pandey", "Good morning all. North and Central call lists ready."),
        ("Sreeja Nair", "South and West ready. Need the PTP report daily if possible."),
        ("Zoya Sheikh", "PTP is coming in the Collections board, I'll share by Friday."),
    ]),
    ("2025-08-11", "18:10", "#collections", [
        ("Kabir Malhotra", "Collections board is live, with the call list on the second tab. Each of you sees only "
                           "your zones.", ("Collections", "Collection efficiency, last 30 days")),
        ("Debjani Ghosh", "Checked, I see only East. Thank you Kabir!"),
        ("Manoj Pandey", "North and Central only for me, correct."),
    ]),
    ("2025-08-15", "09:30", "#general", [
        ("Kabir Malhotra", "Happy Independence Day everyone!"),
        ("Raghav Menon", "Happy Independence Day team."),
    ]),
    ("2025-09-01", "16:00", "#general", [
        ("Kabir Malhotra", "Welcome @Amrita and @Karthik, our zone heads for North and South. You see your own "
                           "zone on the lending boards."),
        ("Amrita Saxena", "Thanks Kabir, this is much better than waiting for the Monday mail."),
        ("Karthik Subramanian", "Hello all. Already found the disbursal target chart, very useful."),
    ]),
    # --- Festive season 2025 -----------------------------------------------------------------------------------------
    ("2025-10-06", "10:15", "#risk-and-credit", [
        ("Rhea Dsouza", "BNPL applications up about 40% week on week. Festive season has started early.",
         ("Lending portfolio overview", "Disbursals by month and product")),
        ("Varun Bhatia", "Expected. Keep an eye on the partner shop mix, the new electronics shops are untested."),
        ("Prakash Hegde", "We have kept BNPL limits unchanged this year, no special festive limits."),
    ]),
    ("2025-10-20", "18:30", "#general", [
        ("Raghav Menon", "Happy Diwali to all of you and your families. Great year so far."),
        ("Kabir Malhotra", "Happy Diwali everyone!"),
        ("Debjani Ghosh", "Happy Diwali! Shubho Dipaboli to all."),
        ("Karthik Subramanian", "Happy Deepavali all!"),
    ]),
    ("2025-11-17", "10:30", "#general", [
        ("Kabir Malhotra", "Please welcome @Mohit (CFO) and @Nandita (CRO) to Askboard. Leadership sees every board, "
                           "read only."),
        ("Nandita Sen", "Thank you. I will be on the Credit risk board every Monday."),
        ("Mohit Khanna", "Hello all. Waiting for the finance boards!"),
    ]),
    ("2025-12-01", "18:30", "#leadership", [
        ("Raghav Menon", "Leadership channel for the four of us. Weekly numbers and board prep here please."),
        ("Kabir Malhotra", "Sure. I'll post the Monday snapshot here with links."),
        ("Nandita Sen", "Good idea."),
    ]),
    ("2025-12-31", "17:45", "#general", [
        ("Raghav Menon", "Thank you all for 2025. We crossed 60 crore in loan book this year. Happy new year!"),
        ("Mohit Khanna", "Happy new year all!"),
        ("Zoya Sheikh", "Happy new year!"),
    ]),
    # --- Finance arrives, FY-end push --------------------------------------------------------------------------------
    ("2026-01-19", "12:10", "#finance-close", [
        ("Kabir Malhotra", "Welcome @Deepa! This is the month-end close channel. Omkar will upload the finance "
                           "workbook as a source."),
        ("Deepa Venkatesh", "Thank you. The workbook has targets, opex budget and the P&L by month. I update it "
                            "after each close."),
        ("Omkar Deshpande", "Uploaded as Finance plan FY. Each sheet is a table. When you send a new version I "
                            "replace the file and the datasets pick it up."),
    ]),
    ("2026-02-03", "16:20", "#finance-close", [
        ("Deepa Venkatesh", "Finance & treasury board is up. P&L, opex against budget, targets.",
         ("Finance & treasury", "Income and profit, month by month")),
        ("Mohit Khanna", "Excellent. Can we have a cost of funds what-if? Treasury keeps asking."),
        ("Kabir Malhotra", "Yes, a slider is possible. Will add."),
    ]),
    ("2026-02-09", "11:00", "#general", [
        ("Kabir Malhotra", "Welcome @Lalitha, our Compliance Manager. Lalitha can see the Audit trail and the access "
                           "rules."),
        ("Lalitha Srinivasan", "Thank you Kabir. I'll set up a monthly compliance review board with you."),
    ]),
    ("2026-03-02", "10:05", "#risk-and-credit", [
        ("Prakash Hegde", "Scorecard v4 goes live on 1 April. Ishita and Rhea are doing the back-test this month."),
        ("Ishita Chawla", "Back-test on Oct to Dec applications: approval drops to about 52%, bad rate roughly half."),
        ("Nandita Sen", "Approved in principle. Send me the back-test deck by 15 March."),
        ("Rhea Dsouza", "Will do. Vintage curves split by scorecard will be ready from May once we have data."),
    ]),
    ("2026-03-25", "19:10", "#leadership", [
        ("Mohit Khanna", "March disbursals tracking about 8% above target. Biggest month for personal loans.",
         ("Lending portfolio overview", "Disbursals against target by zone")),
        ("Raghav Menon", "Good push. Please thank the sales teams. Let's not loosen credit for the last week."),
        ("Nandita Sen", "Agreed, no exceptions on policy."),
    ]),
    ("2026-03-31", "21:15", "#finance-close", [
        ("Deepa Venkatesh", "FY 2025-26 closed for disbursals. Final numbers after the close next week."),
        ("Mohit Khanna", "Thank you Deepa. Big year."),
    ]),
    ("2026-04-01", "09:45", "#risk-and-credit", [
        ("Prakash Hegde", "Scorecard v4 is live from today. Every application from now is decided on v4."),
        ("Ishita Chawla", "Approval rate chart now splits v3 and v4.",
         ("Underwriting funnel", "Approval rate by month, v3 and v4")),
        ("Varun Bhatia", "Let's review the first week next Wednesday."),
    ]),
    ("2026-04-15", "15:30", "#risk-and-credit", [
        ("Ishita Chawla", "Two weeks of v4: approval 51.8%, decision time slightly up because of bank statement "
                          "parsing."),
        ("Prakash Hegde", "Fine. Manual reviews are within capacity."),
        ("Zoya Sheikh", "No early DPD signal yet, too early. I'll watch the first EMIs in May."),
    ]),
    # --- The June outage ---------------------------------------------------------------------------------------------
    ("2026-06-14", "10:52", "#paylark-pay-ops", [
        ("Tejas Patil", "Success rate dropping fast. U31 errors from the sponsor bank switch."),
        ("Nikhil Fernandes", "Calling the bank now. @Omkar can you check it's not our side?"),
        ("Omkar Deshpande", "Our gateway logs are clean. It's upstream."),
        ("Nikhil Fernandes", "Bank confirms switch issue. ETA 30 minutes."),
    ]),
    ("2026-06-14", "12:10", "#paylark-pay-ops", [
        ("Tejas Patil", "Was back up at 11:40, now dropping again."),
        ("Nikhil Fernandes", "Second outage. Bank says hardware failover."),
    ]),
    ("2026-06-14", "13:58", "#paylark-pay-ops", [
        ("Tejas Patil", "Recovered at 13:55. Day's success rate is going to be ugly.",
         ("Paylark Pay payments", "Success rate, day by day")),
        ("Kabir Malhotra", "Thanks both. Please write the incident review by Wednesday."),
    ]),

    ("2026-06-15", "10:30", "#paylark-pay-ops", [
        ("Nikhil Fernandes", "Yesterday closed at about 79% success, around 3,000 failed payments. Settlements for "
                             "the week will go out a day late."),
        ("Nikhil Fernandes", "New alert: success rate under 96% checks every 15 minutes and posts here."),
        ("Mohit Khanna", "Please inform the top merchants about the late settlement."),
        ("Tejas Patil", "Mails going out to tier 1 merchants now."),
    ]),
    ("2026-06-17", "16:45", "#general", [
        ("Nikhil Fernandes", "Incident review for the 14 June UPI outage is in Documents. Short version: sponsor bank "
                             "switch failed twice, nothing lost, settlements a day late, second switch route by "
                             "August."),
    ]),
    ("2026-06-26", "16:30", "#general", [
        ("Varun Bhatia", "Today is @Rhea's last day. Rhea built our vintage curves and half the risk datasets. Thank "
                         "you Rhea, and all the best for the master's!"),
        ("Rhea Dsouza", "Thank you all, it was a great two years. The vintage notes are in the dataset "
                        "descriptions. Will miss you!"),
        ("Zoya Sheikh", "We will miss you Rhea! Keep in touch."),
        ("Kabir Malhotra", "All the best Rhea. Your charts stay, Zoya takes over the vintages."),
    ]),
    ("2026-07-31", "17:20", "#paylark-pay-ops", [
        ("Tejas Patil", "Signing off for my leave from tomorrow. Handover notes are with Nikhil."),
        ("Nikhil Fernandes", "Take care Tejas, see you in November."),
    ]),
    # --- East floods -------------------------------------------------------------------------------------------------
    ("2026-07-08", "09:40", "#collections", [
        ("Debjani Ghosh", "Heavy flooding in Assam and north Bengal. Field visits stopped in 6 districts from today."),
        ("Zoya Sheikh", "Noted. I'll tag the flooded districts so we can separate them in the DPD numbers."),
        ("Kabir Malhotra", "People first. No field visits until the state says it's safe."),
    ]),
    ("2026-07-21", "11:10", "#collections", [
        ("Debjani Ghosh", "Odisha also affected now. Calls only, no late fees on July EMIs in these districts as per "
                          "the code of conduct."),
        ("Manoj Pandey", "Debjani, if you need tele-callers, North team can take some East accounts."),
        ("Debjani Ghosh", "Yes please, 2 people from next week would help."),
    ]),
    ("2026-08-12", "17:30", "#risk-and-credit", [
        ("Zoya Sheikh", "East 30+ DPD near 10% now. Almost all of it is the flooded districts.",
         ("Credit risk", "30+ DPD by zone, month by month")),
        ("Nandita Sen", "Expected. Let's not restructure yet. What is the recovery plan?"),
        ("Debjani Ghosh", "Field visits restart 15 September if the water goes down. PTP rate on calls is already "
                          "improving."),
        ("Nandita Sen", "OK. Weekly update in the Monday review please."),
    ]),
    ("2026-09-16", "10:05", "#collections", [
        ("Debjani Ghosh", "Field visits restarted yesterday in Assam and Bengal. Teams are getting good PTPs."),
        ("Zoya Sheikh", "Collection efficiency in the East back above 90% this week."),
    ]),
    ("2026-11-09", "12:20", "#risk-and-credit", [
        ("Zoya Sheikh", "East is back under 4% 30+ DPD in the October snapshot. Floods are behind us.",
         ("Credit risk", "30+ DPD by zone, month by month")),
        ("Nandita Sen", "Very good work by Debjani's team. Please share this in the leadership review."),
    ]),
    # --- The fraud ring ----------------------------------------------------------------------------------------------
    ("2026-09-08", "15:25", "#fraud-and-disputes", [
        ("Ayesha Khan", "Fraudulent transaction disputes have tripled in two weeks. Mostly QR payments at three "
                        "phone shops.", ("Fraud & disputes", "Disputes by week and type")),
        ("Nikhil Fernandes", "Which shops?"),
        ("Ayesha Khan", "Thane, Surat and one in Mumbai. All onboarded in June."),
        ("Varun Bhatia", "Same shops are BNPL partners. Let me check the BNPL applications."),
    ]),
    ("2026-09-10", "16:45", "#fraud-ring-war-room", [
        ("Ayesha Khan", "Private room for the fraud ring. Please keep details here until we close it."),
        ("Varun Bhatia", "BNPL side: 400+ applications from these 3 shops since August, many from the same phones."),
        ("Omkar Deshpande", "Confirmed in the app events: same device IDs across applicants."),
        ("Nandita Sen", "Hold payouts to the three shops from today. Ayesha, please draft a rule."),
        ("Nikhil Fernandes", "Payouts held. Merchants informed it's a routine review."),
    ]),
    ("2026-09-12", "11:30", "#fraud-ring-war-room", [
        ("Ayesha Khan", "Draft FR-031: same phone, 3 or more applications in 7 days, decline and refer."),
        ("Prakash Hegde", "Approve from Credit. Please add a manual review queue so genuine families aren't blocked."),
        ("Zoya Sheikh", "Back-test: it catches 92% of the ring's applications, very few genuine."),
        ("Ayesha Khan", "Fraud & disputes board is live for this, please use it.",
         ("Fraud & disputes", "Fraud-ring payments, day by day")),
    ]),
    ("2026-09-18", "18:05", "#fraud-ring-war-room", [
        ("Ayesha Khan", "FR-031 is live. Three shops blocked today."),
        ("Nandita Sen", "Well done all. Keep the room open till month end for the clean-up."),
        ("Kabir Malhotra", "I'll add a weekly automation for new merchants with heavy disputes."),
    ]),
    ("2026-09-22", "15:40", "#fraud-ring-war-room", [
        ("Ayesha Khan", "FR-032 live too: new merchant, refund-heavy in the first 30 days."),
        ("Nikhil Fernandes", "Payouts to the three shops released only for genuine customer refunds."),
    ]),
    ("2026-09-30", "17:00", "#fraud-ring-war-room", [
        ("Ayesha Khan", "Closing this room. Summary: about 1.3 crore of chargebacks, both rules live, three shops "
                        "off-boarded and reported."),
        ("Nandita Sen", "Thank you everyone. Lessons go to the November risk committee."),
    ]),
    # --- Festive 2026, December --------------------------------------------------------------------------------------
    ("2026-10-26", "11:20", "#risk-and-credit", [
        ("Varun Bhatia", "BNPL festive volumes are coming in. This year Diwali is 8 November so the peak is in "
                         "November."),
        ("Zoya Sheikh", "BNPL 30+ DPD is still high from the fraud-ring loans, about 10%. Without them it is near 3%."),
        ("Nandita Sen", "Let's show both in the risk committee."),
    ]),
    ("2026-11-08", "19:00", "#general", [
        ("Raghav Menon", "Happy Diwali everyone! Thank you for a tough but good year."),
        ("Sreeja Nair", "Happy Diwali all!"),
        ("Omkar Deshpande", "Happy Diwali!"),
    ]),
    ("2026-12-15", "11:30", "#general", [
        ("Kabir Malhotra", "Invited Abhijit (East) and Sunil (West) as zone heads. Their boards will show only their "
                           "zones once they accept."),
    ]),
    ("2026-12-24", "17:30", "#general", [
        ("Raghav Menon", "Merry Christmas to all who celebrate. Enjoy the break."),
        ("Sreeja Nair", "Merry Christmas everyone!"),
        ("Karthik Subramanian", "Merry Christmas!"),
    ]),
    # --- Leadership --------------------------------------------------------------------------------------------------
    ("2026-06-29", "19:30", "#leadership", [
        ("Nandita Sen", "Floods in the East will push 30+ DPD up for two months. Provisioning impact is small."),
        ("Mohit Khanna", "I'll keep a buffer in the Q2 numbers."),
    ]),
    ("2026-09-11", "20:10", "#leadership", [
        ("Nandita Sen", "Fraud ring update: payouts held, rule in two days. Exposure about 1.5 crore."),
        ("Raghav Menon", "Do we need to inform the partner bank?"),
        ("Kabir Malhotra", "Lalitha is drafting the note. Will share tomorrow."),
    ]),
    ("2026-12-21", "18:45", "#leadership", [
        ("Kabir Malhotra", "Loan book passed 100 crore this month. Alert fired this morning.",
         ("Lending portfolio overview", "Loan book today")),
        ("Raghav Menon", "Big milestone. Thank you all, let's celebrate in January."),
        ("Mohit Khanna", "Superb."),
    ]),
    # --- Board comment threads ----------------------------------------------------------------------------------------
    ("2025-04-16", "12:00", "board:Lending portfolio overview", [
        ("Kabir Malhotra", "@Varun can we add disbursals by city? Leadership asks for it every month."),
        ("Varun Bhatia", "Yes, adding a map on a second tab."),
    ]),
    ("2025-09-03", "11:20", "board:Lending portfolio overview", [
        ("Amrita Saxena", "Are the targets per zone the same as the sales plan?"),
        ("Kabir Malhotra", "@Amrita yes, from the finance plan. Deepa will own them once she joins."),
    ]),
    ("2026-03-30", "10:40", "board:Lending portfolio overview", [
        ("Mohit Khanna", "March is going to beat target in every zone except Central."),
        ("Karthik Subramanian", "South at 112% as of today. Thanks to the team."),
    ]),
    ("2026-12-08", "16:10", "board:Lending portfolio overview", [
        ("Raghav Menon", "@Varun please add the Story Deck view for the board meeting."),
        ("Varun Bhatia", "Done. Five slides, from the loan book to cities and partners."),
    ]),
    ("2026-08-18", "12:30", "board:Credit risk", [
        ("Nandita Sen", "@Zoya East line is shocking. Is it only the flooded districts?"),
        ("Zoya Sheikh", "Almost all. Outside the 9 districts East is at about 2.6%."),
        ("Nandita Sen", "Please add that split to the Monday note."),
    ]),
    ("2026-10-12", "10:15", "board:Credit risk", [
        ("Varun Bhatia", "Vintage curves for v4 look very good at month six."),
        ("Prakash Hegde", "@Varun let's present this at the credit committee."),
    ]),
    ("2026-12-14", "11:05", "board:Credit risk", [
        ("Nandita Sen", "BNPL 30+ DPD above the 3% limit. Fraud-ring loans, right?"),
        ("Zoya Sheikh", "@Nandita yes. Excluding the three shops it's 2.8%. Write-off decision in January."),
    ]),
    ("2025-08-13", "09:50", "board:Collections", [
        ("Sreeja Nair", "@Kabir can the call list show promise to pay date?"),
        ("Kabir Malhotra", "Not in the loans table yet. @Zoya can we add it from collection actions?"),
        ("Zoya Sheikh", "Yes, next week."),
    ]),
    ("2026-07-27", "10:10", "board:Collections", [
        ("Debjani Ghosh", "East efficiency at 81% last 30 days. Floods."),
        ("Manoj Pandey", "North is helping with calls from today."),
    ]),
    ("2026-04-08", "15:00", "board:Underwriting funnel", [
        ("Prakash Hegde", "@Ishita approval rate dropped as expected. How is the decision time?"),
        ("Ishita Chawla", "About 7 hours on average. Bank statement parsing adds an hour."),
    ]),
    ("2026-06-16", "11:45", "board:Paylark Pay payments", [
        ("Mohit Khanna", "That 14 June dip, are we compensating merchants?"),
        ("Nikhil Fernandes", "@Mohit no compensation needed, only late settlement. All mails sent."),
    ]),
    ("2026-09-19", "10:30", "board:Fraud & disputes", [
        ("Lalitha Srinivasan", "@Ayesha please keep the rule list on this board for the compliance review."),
        ("Ayesha Khan", "Added the fraud rules table, newest first."),
    ]),
    ("2026-02-20", "17:10", "board:Finance & treasury", [
        ("Mohit Khanna", "The cost of funds slider is great. At 11.5% we lose about 30 lakh more a month."),
        ("Deepa Venkatesh", "@Mohit yes, and at 9.5% we are close to break-even by Q3."),
    ]),
    ("2026-12-04", "15:25", "board:Finance & treasury", [
        ("Deepa Venkatesh", "November actuals are in. Opex over budget mainly on collections agencies."),
        ("Kabir Malhotra", "@Deepa that's the East flood support, it should ease in December."),
    ]),
    ("2026-02-17", "11:00", "board:Compliance", [
        ("Lalitha Srinivasan", "@Kabir please confirm only Credit and Collections see the phone numbers."),
        ("Kabir Malhotra", "Confirmed. The access rule hides them for everyone else. You can check under Access "
                           "rules."),
    ]),
    # --- DMs ---------------------------------------------------------------------------------------------------------
    ("2025-04-02", "18:20", "dm:Kabir Malhotra|Omkar Deshpande", [
        ("Kabir Malhotra", "Can you make the read-only users for the payments DB tomorrow?"),
        ("Omkar Deshpande", "Already done, testing now."),
    ]),
    ("2026-06-14", "11:05", "dm:Kabir Malhotra|Nikhil Fernandes", [
        ("Kabir Malhotra", "Need anything from me on the outage?"),
        ("Nikhil Fernandes", "No, bank is on it. Will update the channel."),
    ]),
    ("2026-09-09", "21:30", "dm:Kabir Malhotra|Ayesha Khan", [
        ("Ayesha Khan", "Kabir, can I make a private channel for the fraud ring? Too many people in the main one."),
        ("Kabir Malhotra", "Yes, go ahead. Add Nandita."),
    ]),
    ("2026-12-22", "10:15", "dm:Kabir Malhotra|Deepa Venkatesh", [
        ("Deepa Venkatesh", "December workbook will come on 5 Jan. Can Omkar replace the file then?"),
        ("Kabir Malhotra", "Yes, I'll tell him."),
    ]),
    ("2026-12-24", "15:40", "dm:Kabir Malhotra|Varun Bhatia", [
        ("Varun Bhatia", "@Kabir loan book board for the January board meeting, can you review the Story Deck?"),
        ("Varun Bhatia", "Added a slide on cities and partners."),
    ]),
    ("2026-03-10", "12:00", "group:Prakash Hegde|Ishita Chawla|Rhea Dsouza", [
        ("Prakash Hegde", "Back-test deck for Nandita, who is doing which part?"),
        ("Ishita Chawla", "I'll do approval rate and decline reasons."),
        ("Rhea Dsouza", "I'll do the bad-rate estimate and vintages."),
    ]),
    ("2026-07-09", "09:15", "group:Debjani Ghosh|Manoj Pandey|Sreeja Nair", [
        ("Debjani Ghosh", "Floods are bad. Can we share tele-callers for 3 weeks?"),
        ("Sreeja Nair", "I can give 2 from Chennai."),
        ("Manoj Pandey", "2 from Lucknow."),
    ]),
    ("2026-12-23", "17:50", "group:Kabir Malhotra|Mohit Khanna|Nandita Sen", [
        ("Mohit Khanna", "@Kabir can we get the board pack PDF by the 3rd?"),
        ("Kabir Malhotra", "Month-end finance pack goes out on the 3rd automatically. I'll add the credit pages."),
        ("Nandita Sen", "Thanks."),
    ]),
]  # fmt: skip
