# Pricing

This Actor uses pay-per-event pricing. The sole configured event is **Checked Product SKU** (`item-checked`). Despite the event display name, the code attempts one charge per product row written to the dataset, including all included variants in that row. The current Store configuration has no separate Actor start event and shows **User pays platform usage costs: No**. Rates in USD verified December 18, 2026. [Store pricing](https://apify.com/lingfong/shopify-catalog-monitor/pricing) · [Apify pay-per-event pricing](https://docs.apify.com/actors/monetize/pay-per-event)

| Tier | Per 1,000 events | Per event |
| --- | ---: | ---: |
| No discount | $2.00 | $0.002 |
| Bronze | $1.80 | $0.0018 |
| Silver | $1.60 | $0.0016 |
| Gold | $1.40 | $0.0014 |

A run with zero emitted rows attempts zero `item-checked` events. At the undiscounted rate, 30 charged product rows would cost $0.06 in this event. Check the run's charged event count for the actual amount.

The Actor calls `Actor.push_data` for a row before attempting `Actor.charge`. An internal canary run skips custom event charges. Rows suppressed by change detection or fingerprint history avoid the custom event. Repeated rows after history eviction or storage failure can trigger new attempts. Delivery, storage writes and charging are separate operations. A failed or interrupted run can have already emitted and charged some rows. [Change detection details](limitations.md)
