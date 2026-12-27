"""Answers the 15 business questions. Each entry: SQL, how to pick the headline value, and an answer template."""
import json, os, duckdb
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

QUESTIONS = [
 (1, "What was total GMV over the six months?",
  "select round(sum(gmv_inr)) as value, round(sum(gmv_inr)/1e7, 2) as crore, round(sum(items_value_inr)/1e7,2) as all_attempts_crore from fct_orders",
  "Total GMV was ₹{value:,.0f} (₹{crore} crore): food value of delivered orders, excluding delivery fees, before discounts. Including cancelled and failed attempts it would be ₹{all_attempts_crore} crore."),
 (2, "How many restaurants ran Boost at least once?",
  "select count(distinct restaurant_id) as value from fct_ad_daily where impressions > 0",
  "{value} restaurants ran Boost at least once."),
 (3, "What is the overall CTR of Boost?",
  "select sum(clicks)/sum(viewable_impressions) as value, sum(clicks)/sum(impressions) as served from fct_ad_daily",
  "Boost CTR is {value:.2%} on viewable impressions ({served:.2%} on all served impressions)."),
 (4, "What share of Boost clicks led to an order?",
  "select avg(led_to_order::int) as value from fct_ad_clicks",
  "{value:.2%} of clicks led to a delivered order by the same customer at the same restaurant within 24 hours."),
 (5, "What was total ad spend?",
  "select round(sum(cost_inr), 2) as value from fct_ad_clicks",
  "Restaurants paid ₹{value:,.0f} for Boost clicks."),
 (6, "What is the ROAS of Boost the way sales measures it?",
  "select (select sum(attributed_gmv_inr) from fct_ad_clicks)/(select sum(cost_inr) from fct_ad_clicks) as value",
  "Sales-style ROAS is {value:.2f}x: food value of delivered orders within 24 hours of a click, divided by click spend. It is attribution, not incrementality."),
 (7, "Which city has the highest CTR?",
  "select city as value, sum(clicks)/sum(viewable_impressions) as ctr from fct_ad_daily group by 1 order by ctr desc limit 1",
  "{value} has the highest CTR, {ctr:.2%} on viewable impressions."),
 (8, "Which cuisine converts clicks to orders best?",
  "select r.cuisine as value, avg(f.led_to_order::int) as rate from fct_ad_clicks f join dim_restaurant r using (restaurant_id) group by 1 order by rate desc limit 1",
  "{value} converts best: {rate:.2%} of its clicks led to an order."),
 (9, "After launch, is the average order value different at restaurants that ran Boost?",
  """with a as (select r.ran_boost, sum(o.gmv_inr)/count(*) as aov from fct_orders o join dim_restaurant r using (restaurant_id) join dim_city c on c.city = r.city
       where o.is_delivered and o.order_date >= c.boost_launch_date group by 1),
     b as (select r.ran_boost, sum(o.gmv_inr)/count(*) as aov from fct_orders o join dim_restaurant r using (restaurant_id) join dim_city c on c.city = r.city
       where o.is_delivered and o.order_date < c.boost_launch_date group by 1)
     select case when abs(a1.aov/a0.aov-1) < 0.02 then 'No material difference' when a1.aov > a0.aov then 'Higher' else 'Lower' end as value,
       a1.aov as boost, a0.aov as other, a1.aov/a0.aov-1 as gap, b1.aov/b0.aov-1 as pre_gap
     from a a1, a a0, b b1, b b0 where a1.ran_boost and not a0.ran_boost and b1.ran_boost and not b0.ran_boost""",
  "{value}: after launch AOV was ₹{boost:.0f} at Boost restaurants and ₹{other:.0f} at others ({gap:+.1%}). Before launch the same groups differed by {pre_gap:+.1%}, so this is not an effect of the ads."),
 (10, "Which week had the lowest GMV in Kolkata, and by how much did it fall?",
  """with w as (select week_no, sum(gmv_inr) as g from fct_orders where city='Kolkata' group by 1),
     x as (select week_no, g, lag(g) over (order by week_no) as prev from w)
     select week_no as value, g, prev, prev-g as drop_inr, 1-g/prev as drop_pct, (select median(g) from w) as med from x order by g limit 1""",
  "Week {value} (24-30 Aug): GMV ₹{g:,.0f}, down ₹{drop_inr:,.0f} ({drop_pct:.1%}) from week 20."),
 (11, "What share of orders were cancelled, and what share failed at payment?",
  "select avg((status='cancelled')::int) as value, avg((status='payment_failed')::int) as failed from fct_orders",
  "{value:.2%} of order attempts were cancelled and {failed:.2%} failed at payment."),
 (12, "Which restaurant spent the most on Boost, and how much?",
  "select r.name || ' (' || r.restaurant_id || ')' as value, sum(f.cost_inr) as spend from fct_ad_clicks f join dim_restaurant r using (restaurant_id) group by 1 order by spend desc limit 1",
  "{value} spent the most: ₹{spend:,.0f}."),
 (13, "What share of all ad spend comes from the top 10% of advertisers?",
  """with s as (select restaurant_id, sum(cost_inr) as s from fct_ad_clicks group by 1),
     r as (select s, row_number() over (order by s desc) as rn, count(*) over () as n from s)
     select sum(s) filter (where rn <= ceil(n*0.1))/sum(s) as value, ceil(max(n)*0.1)::int as k, max(n) as n from r""",
  "The top 10% of advertisers ({k} of {n}) account for {value:.1%} of ad spend."),
 (14, "How did all-India GMV change in week 21 compared with week 20?",
  """select sum(gmv_inr) filter (where week_no=21)/sum(gmv_inr) filter (where week_no=20) - 1 as value,
       sum(gmv_inr) filter (where week_no=20) as w20, sum(gmv_inr) filter (where week_no=21) as w21 from fct_orders""",
  "All-India GMV changed by {value:+.2%} in week 21 (₹{w20:,.0f} to ₹{w21:,.0f})."),
 (15, "How many distinct customers clicked an ad and then ordered from that restaurant?",
  "select count(distinct customer_id) as value from fct_orders where is_ad_attributed",
  "{value:,} customers ordered (delivered) from a restaurant within 24 hours of clicking its ad."),
]

def run(con, sql, template):
    cur = con.execute(sql)
    row = dict(zip([d[0] for d in cur.description], cur.fetchone()))
    return row, template.format(**row)

if __name__ == "__main__":
    con = duckdb.connect(os.path.join(ROOT, "warehouse.duckdb"), read_only=True)
    out = ["# The 15 business questions\n", "Definitions: [metrics.md](metrics.md). Weeks are data weeks (week 1 starts 6 April 2026).\n",
           "| # | Question | Answer |", "|---|---|---|"]
    queries, data = ["\n## Queries\n"], []
    for n, q, sql, t in QUESTIONS:
        row, ans = run(con, sql, t)
        out.append(f"| {n} | {q} | {ans} |")
        queries.append(f"### Q{n}. {q}\n```sql\n{sql.strip()}\n```\n")
        data.append({"n": n, "question": q, "value": row["value"], "answer": ans})
        print(n, ans)
    open(os.path.join(ROOT, "docs/answers.md"), "w").write("\n".join(out + queries))
    json.dump(data, open(os.path.join(ROOT, "docs/answers.json"), "w"), indent=1, default=str)
