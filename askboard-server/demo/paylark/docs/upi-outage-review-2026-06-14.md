# Incident review: UPI payments failing on 14 June 2026

Owner: Payments Operations (Nikhil Fernandes). Blameless review, shared with the Paylark Pay team and Leadership.

## What happened
Between 10:40 and 13:55 on Sunday 14 June 2026, our sponsor bank's UPI switch went down twice. Payments to Paylark Pay
merchants failed with response code U31 ("Sponsor bank switch down"). Our success rate for the day fell to about 79%,
against about 97% on a normal Sunday.

## Timeline (India time)
- 10:40 - first U31 failures. The on-call analyst sees the success-rate alert in Team chat (#paylark-pay-ops).
- 10:52 - the bank confirms a switch problem on their side.
- 11:35 - partial recovery, then a second failure at 11:50.
- 13:55 - the switch is stable. Success rate back above 96% by 14:30.
- 15 to 17 June - settlements for the week of 14 June go out one day late; merchants get an SMS from us.

## Impact
- About 3,000 payments failed in the window; most customers retried and paid in the next hour.
- No money was lost. Reversed payments were credited back within T+1.
- Settlements for that week were marked "Settled late" with a one-day delay.

## What we changed
1. The UPI success rate alert now checks every 15 minutes, not every hour, and posts to #paylark-pay-ops.
2. We added the "Success rate day by day" chart to the Paylark Pay payments board, with its normal range.
3. We asked the bank for a second switch route; it went live on 3 August 2026.

## Where to look in Askboard
Paylark Pay payments board: success rate day by day, failed payments by bank and reason, and the daily calendar.
