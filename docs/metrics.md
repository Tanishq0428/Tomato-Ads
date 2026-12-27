# Metric definitions and how the spec's ambiguities were resolved

Executable definitions live in [`semantic/metrics.yml`](../semantic/metrics.yml).

| Metric | Definition |
|---|---|
| GMV | Sum of `items_value_inr` over delivered orders |
| Ad spend | Sum of `cost_inr` over all Boost clicks |
| CTR | Clicks / viewable impressions |
| Conversion rate | Clicks credited with a delivered order / clicks |
| AOV | GMV / delivered orders |
| ROAS (attributed) | GMV of credited orders / ad spend |
| Incremental ROAS | Extra GMV caused by Boost (difference-in-differences) / ad spend in the same restaurant-weeks |

## Open questions in the spec

| Question | Choice | Why | Alternative |
|---|---|---|---|
| Which revenue? | Food value only | Delivery fees are not the restaurant's sale. Who funds discounts is unknown, so they are not subtracted | Over 24 h, net of discount plus fee gives ROAS 3.11x; plus fee 3.21x |
| Which orders count? | Delivered only | Cancelled and failed orders earn nothing | All attempts: GMV ₹46.6 cr, ROAS 3.31x |
| Attribution window | 24 h, last click, same customer and restaurant | Orders within 24 h of a click arrive at about 1,800 an hour; after 24 h the rate falls to about 180 an hour, which looks like chance | ROAS 0.78x at 6 h, 3.71x at 3 days, 3.79x at 7 days |
| Which impressions? | Viewable | An ad that was not seen cannot be clicked | CTR 2.29% on served, 3.52% on viewable |
| Active campaign | Served at least one impression that day | Dates alone disagree with delivery on some rows | |
| Week | Data week: week 1 starts Mon 6 April 2026 | The data starts on that Monday. ISO week 21 (May) shows no dip | Read the brief's "week 21" as 24-30 August |

## Data problems found and handled

| Problem | Size | Handling |
|---|---|---|
| Duplicate order rows | 1,200 | One row per `order_id`, keeping the copy with a customer id |
| Old city names (Bangalore, Bombay, Calcutta, New Delhi) | 369 rows | Mapped to current names |
| Missing `customer_id` | about 0.05% of orders | Kept in GMV; cannot be attributed |
| Clicks billed before campaign start | 368 clicks, ₹3,561 | Kept in spend (restaurants paid), flagged, dbt warning |
| Daily spend above budget | ₹69,088 in total | Flagged, dbt warning; recommend crediting |
