# Dunning and collections policy

Owner: Finance (Pooja Agrawal). Applies to every Quillstack invoice from 1 April 2026.

## Automatic charges
Card, UPI AutoPay and NACH mandate customers are charged at 06:00 IST on the invoice date.
If a charge fails, we retry on a fixed ladder:

| Stage | When | What the customer gets |
| --- | --- | --- |
| Retry 1 | day 3 | email and in-app banner |
| Retry 2 | day 7 | email, WhatsApp message and a call from customer success for Scale and Enterprise |
| Final notice | day 14 | email from Finance; the account owner is copied |

After the final notice an invoice that is still unpaid is marked **Overdue**. Finance writes it off after 75 days.

## Bank transfers
Monthly invoices paid by bank transfer are due in 15 days, annual invoices in 30 days. The collections list
(the "Daily collections list" digest) goes to Finance every working morning at 10:00.

## When the payment gateway fails
If more than 5% of automatic charges fail in one morning, Finance and Support open a war room in Team chat.
We do not run the normal retry ladder on gateway errors: we re-run the failed charges by hand once the gateway
is back, and Support sends one apology email. This is what we did after the 19 August 2026 outage.

## What we measure
- Failed payment rate by day and by method (Finance and billing board).
- Average days to collect, by month.
- Outstanding and overdue amounts, by territory.
