# Cash on delivery and RTO guidelines

Owner: Manoj Yadav, Head of Supply Chain, with Lavanya Subramaniam (finance). Last reviewed: October 2026.

Cash on delivery (COD) is still one in five of our orders. It brings in new customers in smaller cities, but
it costs much more than a prepaid order, mostly because of RTO: orders the customer refuses or that cannot be
delivered and come back to the warehouse.

## Why COD costs more

- The courier charges a COD handling fee of Rs 35 on every COD order delivered.
- RTO means we pay shipping twice (out and back) and the stock is stuck for 7 to 12 days.
- In 2026 about 20% of COD orders came back as RTO, against under 4% of prepaid orders.

## What we do about it

1. **Address check before dispatch (since April 2026).** COD orders with an incomplete address or a pincode
   that does not match the city get an automatic WhatsApp and IVR call to confirm. Unconfirmed orders after
   24 hours are cancelled before they are shipped.
2. **UPI nudge at checkout.** Customers choosing COD see a "Pay by UPI and save Rs 50" offer. Growth runs this
   as the UPI50 coupon.
3. **COD limits.** No COD above Rs 7,500 per order, and no COD for customers with two RTOs in the last 90 days.
4. **Pincode rules.** Pincodes with RTO above 35% over the last 60 days move to prepaid only. Supply chain reviews
   the list every Monday on the Supply chain & delivery board.

## How we measure it

- **RTO rate**: shipments returned to origin divided by shipments dispatched (Shipments dataset).
- **COD share**: COD orders divided by all orders (Orders dataset).
- **RTO cost**: shipping cost counted twice for every RTO shipment.

The "COD share above 25%" alert in Askboard tells the growth and supply chain teams when the weekly COD share
climbs back up, which usually happens during big sales when many first-time customers order.
