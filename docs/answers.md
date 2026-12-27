# The 15 business questions

Definitions: [metrics.md](metrics.md). Weeks are data weeks (week 1 starts 6 April 2026).

| # | Question | Answer |
|---|---|---|
| 1 | What was total GMV over the six months? | Total GMV was ₹440,228,493 (₹44.02 crore): food value of delivered orders, excluding delivery fees, before discounts. Including cancelled and failed attempts it would be ₹46.6 crore. |
| 2 | How many restaurants ran Boost at least once? | 411 restaurants ran Boost at least once. |
| 3 | What is the overall CTR of Boost? | Boost CTR is 3.52% on viewable impressions (2.29% on all served impressions). |
| 4 | What share of Boost clicks led to an order? | 5.24% of clicks led to a delivered order by the same customer at the same restaurant within 24 hours. |
| 5 | What was total ad spend? | Restaurants paid ₹7,774,394 for Boost clicks. |
| 6 | What is the ROAS of Boost the way sales measures it? | Sales-style ROAS is 3.12x: food value of delivered orders within 24 hours of a click, divided by click spend. It is attribution, not incrementality. |
| 7 | Which city has the highest CTR? | Ahmedabad has the highest CTR, 5.11% on viewable impressions. |
| 8 | Which cuisine converts clicks to orders best? | Pizza converts best: 5.96% of its clicks led to an order. |
| 9 | After launch, is the average order value different at restaurants that ran Boost? | No material difference: after launch AOV was ₹574 at Boost restaurants and ₹574 at others (-0.1%). Before launch the same groups differed by +3.3%, so this is not an effect of the ads. |
| 10 | Which week had the lowest GMV in Kolkata, and by how much did it fall? | Week 21 (24-30 Aug): GMV ₹1,498,844, down ₹396,176 (20.9%) from week 20. |
| 11 | What share of orders were cancelled, and what share failed at payment? | 3.95% of order attempts were cancelled and 1.59% failed at payment. |
| 12 | Which restaurant spent the most on Boost, and how much? | Che Street Food Kitchen 93 (RCHE093) spent the most: ₹40,784. |
| 13 | What share of all ad spend comes from the top 10% of advertisers? | The top 10% of advertisers (42 of 411) account for 19.3% of ad spend. |
| 14 | How did all-India GMV change in week 21 compared with week 20? | All-India GMV changed by +0.67% in week 21 (₹17,249,386 to ₹17,364,122). |
| 15 | How many distinct customers clicked an ad and then ordered from that restaurant? | 34,483 customers ordered (delivered) from a restaurant within 24 hours of clicking its ad. |

## Queries

### Q1. What was total GMV over the six months?
```sql
select round(sum(gmv_inr)) as value, round(sum(gmv_inr)/1e7, 2) as crore, round(sum(items_value_inr)/1e7,2) as all_attempts_crore from fct_orders
```

### Q2. How many restaurants ran Boost at least once?
```sql
select count(distinct restaurant_id) as value from fct_ad_daily where impressions > 0
```

### Q3. What is the overall CTR of Boost?
```sql
select sum(clicks)/sum(viewable_impressions) as value, sum(clicks)/sum(impressions) as served from fct_ad_daily
```

### Q4. What share of Boost clicks led to an order?
```sql
select avg(led_to_order::int) as value from fct_ad_clicks
```

### Q5. What was total ad spend?
```sql
select round(sum(cost_inr), 2) as value from fct_ad_clicks
```

### Q6. What is the ROAS of Boost the way sales measures it?
```sql
select (select sum(attributed_gmv_inr) from fct_ad_clicks)/(select sum(cost_inr) from fct_ad_clicks) as value
```

### Q7. Which city has the highest CTR?
```sql
select city as value, sum(clicks)/sum(viewable_impressions) as ctr from fct_ad_daily group by 1 order by ctr desc limit 1
```

### Q8. Which cuisine converts clicks to orders best?
```sql
select r.cuisine as value, avg(f.led_to_order::int) as rate from fct_ad_clicks f join dim_restaurant r using (restaurant_id) group by 1 order by rate desc limit 1
```

### Q9. After launch, is the average order value different at restaurants that ran Boost?
```sql
with a as (select r.ran_boost, sum(o.gmv_inr)/count(*) as aov from fct_orders o join dim_restaurant r using (restaurant_id) join dim_city c on c.city = r.city
       where o.is_delivered and o.order_date >= c.boost_launch_date group by 1),
     b as (select r.ran_boost, sum(o.gmv_inr)/count(*) as aov from fct_orders o join dim_restaurant r using (restaurant_id) join dim_city c on c.city = r.city
       where o.is_delivered and o.order_date < c.boost_launch_date group by 1)
     select case when abs(a1.aov/a0.aov-1) < 0.02 then 'No material difference' when a1.aov > a0.aov then 'Higher' else 'Lower' end as value,
       a1.aov as boost, a0.aov as other, a1.aov/a0.aov-1 as gap, b1.aov/b0.aov-1 as pre_gap
     from a a1, a a0, b b1, b b0 where a1.ran_boost and not a0.ran_boost and b1.ran_boost and not b0.ran_boost
```

### Q10. Which week had the lowest GMV in Kolkata, and by how much did it fall?
```sql
with w as (select week_no, sum(gmv_inr) as g from fct_orders where city='Kolkata' group by 1),
     x as (select week_no, g, lag(g) over (order by week_no) as prev from w)
     select week_no as value, g, prev, prev-g as drop_inr, 1-g/prev as drop_pct, (select median(g) from w) as med from x order by g limit 1
```

### Q11. What share of orders were cancelled, and what share failed at payment?
```sql
select avg((status='cancelled')::int) as value, avg((status='payment_failed')::int) as failed from fct_orders
```

### Q12. Which restaurant spent the most on Boost, and how much?
```sql
select r.name || ' (' || r.restaurant_id || ')' as value, sum(f.cost_inr) as spend from fct_ad_clicks f join dim_restaurant r using (restaurant_id) group by 1 order by spend desc limit 1
```

### Q13. What share of all ad spend comes from the top 10% of advertisers?
```sql
with s as (select restaurant_id, sum(cost_inr) as s from fct_ad_clicks group by 1),
     r as (select s, row_number() over (order by s desc) as rn, count(*) over () as n from s)
     select sum(s) filter (where rn <= ceil(n*0.1))/sum(s) as value, ceil(max(n)*0.1)::int as k, max(n) as n from r
```

### Q14. How did all-India GMV change in week 21 compared with week 20?
```sql
select sum(gmv_inr) filter (where week_no=21)/sum(gmv_inr) filter (where week_no=20) - 1 as value,
       sum(gmv_inr) filter (where week_no=20) as w20, sum(gmv_inr) filter (where week_no=21) as w21 from fct_orders
```

### Q15. How many distinct customers clicked an ad and then ordered from that restaurant?
```sql
select count(distinct customer_id) as value from fct_orders where is_ad_attributed
```
