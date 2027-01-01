# Quillstack revenue metrics: how we count them

Owner: Revenue Operations (Sana Qureshi). Last reviewed: October 2026.

This note is the single definition of the revenue numbers on the SaaS metrics and Board meeting deck boards.
If a number in a deck does not match these rules, the deck is wrong.

## Recurring revenue
- **MRR** is the monthly recurring revenue of every paying account in a month, in US dollars, after any
  negotiated discount and before tax. Annual plans count one twelfth of the annual price each month.
- **ARR** is MRR times 12. We never add one-off fees (onboarding, data migration) to MRR or ARR.
- **ARPA** is MRR divided by the number of paying accounts in the same month.
- Indian invoices are raised in rupees and South-East Asian ones in local currency; MRR is always the USD list
  price after discount, so exchange rates do not move it.

## MRR movements
Every month, each account's MRR is compared with the month before:
- **New**: an account paying for the first time.
- **Expansion**: more seats, an upgrade to a bigger plan, or a price change at renewal.
- **Contraction**: fewer seats or a downgrade.
- **Churn**: the account stopped paying. Its whole MRR of the month before counts as churned MRR.
- **Reactivation**: an account that churned earlier and pays again.

Net new MRR = New + Expansion + Reactivation - Contraction - Churn.
**Quick ratio** = (New + Expansion + Reactivation) / (Contraction + Churn). Above 4 is healthy for us.

## Retention
- **Net revenue retention (NRR)**: MRR today from the accounts that paid 12 months ago, divided by their MRR 12
  months ago. Expansion counts, new accounts do not.
- **Gross revenue retention (GRR)**: the same, but no account can count for more than it paid 12 months ago, so
  only churn and contraction pull it down.
- **Logo churn rate**: accounts that churned in a month divided by paying accounts at the start of the month.

## The April 2026 price change
List prices rose on 1 April 2026: Starter by 15%, Growth by 9%, Scale by 8% and Enterprise by 6%. Monthly plans
moved at once; annual plans move at their renewal. The rise shows as Expansion with the reason "Price change".
