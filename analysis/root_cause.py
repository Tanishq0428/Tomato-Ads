"""Week-21 GMV dip: locate it, decompose it, drill into segments, size it, rule out alternatives."""
import json, os
import duckdb, numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def main():
    con = duckdb.connect(os.path.join(ROOT, "warehouse.duckdb"))
    q = lambda s: con.execute(s).df()
    rows = []
    def add(section, label, value, baseline=None, note=""):
        rows.append({"section": section, "label": label, "value": None if value is None else float(value),
                     "baseline": None if baseline is None else float(baseline), "note": note})

    # 1. Where: week 21 against the median of weeks 17-20 and 22-25, per city.
    scan = q("""with w as (select city, week_no, sum(gmv_inr) g from fct_city_day group by 1,2)
      select city, max(g) filter (where week_no=21) wk21, median(g) filter (where week_no in (17,18,19,20,22,23,24,25)) base from w group by city""")
    scan["pct"] = scan.wk21 / scan.base - 1
    for r in scan.itertuples(): add("scan", r.city, r.wk21, r.base)
    city = scan.sort_values("pct").city.iloc[0]

    # 2. Decompose GMV = sessions x orders-per-session x AOV; split conversion into attempts and success.
    f = q(f"""select week_no, sum(sessions) sessions, sum(order_attempts) attempts, sum(delivered_orders) delivered,
              sum(payment_failed_orders) failed, sum(cancelled_orders) cancelled, sum(gmv_inr) gmv from fct_city_day
              where city='{city}' and week_no in (19,20,21,22,23) group by 1""").set_index("week_no")
    base = f.loc[[19, 20, 22, 23]].mean(); w = f.loc[21]
    parts = {"Traffic (sessions)": (w.sessions, base.sessions),
             "Order attempts per session": (w.attempts / w.sessions, base.attempts / base.sessions),
             "Payment success rate": (1 - w.failed / w.attempts, 1 - base.failed / base.attempts),
             "Not cancelled": (w.delivered / (w.attempts - w.failed), base.delivered / (base.attempts - base.failed)),
             "Average order value": (w.gmv / w.delivered, base.gmv / base.delivered)}
    total = np.log(w.gmv / base.gmv)
    for k, (v, b) in parts.items():
        add("decomposition", k, v, b, f"{np.log(v / b) / total:.0%} of the log change in GMV")

    # 3. Segments in the affected city during week 21 (baseline: same segment, weeks 19,20,22,23).
    for dim, col in (("platform", "platform"), ("app version", "app_version"), ("payment method", "payment_method")):
        s = q(f"""select {col} k, avg((status='payment_failed')::int) filter (where week_no=21) v,
                  avg((status='payment_failed')::int) filter (where week_no in (19,20,22,23)) b, count(*) filter (where week_no=21) n
                  from fct_orders where city='{city}' and week_no between 19 and 23 group by 1 order by 1""")
        for r in s.itertuples():
            if r.n: add(f"failure rate by {dim}", r.k, r.v, None if pd.isna(r.b) else r.b, f"{r.n} attempts in week 21")
    s = q(f"""select app_version v, payment_method m, count(*) n, avg((status='payment_failed')::int) r from fct_orders
              where city='{city}' and week_no=21 and platform='android' group by 1,2 order by 1,2""")
    for r in s.itertuples(): add("failure rate by version x method", f"{r.v} / {r.m}", r.r, None, f"{r.n} attempts")
    d = q(f"""select order_date d, avg((status='payment_failed')::int) r from fct_orders where city='{city}' and week_no between 20 and 22 group by 1 order by 1""")
    for r in d.itertuples(): add("daily failure rate", str(r.d)[:10], r.r)

    # 4. Size. Excess failures on the broken build x their order value; and a control-city comparison.
    bad = f"city='{city}' and week_no=21 and app_version='7.4.0' and payment_method='UPI'"
    normal = q(f"select avg((status='payment_failed')::int) r from fct_orders where city='{city}' and platform='android' and payment_method='UPI' and week_no in (19,20,22,23)").r[0]
    b = q(f"""select count(*) n, sum((status='payment_failed')::int) failed, avg((status='delivered')::int) filter (where status<>'payment_failed') deliv,
              avg(items_value_inr) filter (where status='payment_failed') v from fct_orders where {bad}""").iloc[0]
    excess = b.failed - normal * b.n
    direct = excess * b.deliv * b.v
    ctrl = q(f"""with w as (select week_no, sum(gmv_inr) filter (where city='{city}') t, sum(gmv_inr) filter (where city<>'{city}') c from fct_city_day
                 where week_no between 13 and 26 group by 1) select * from w order by 1""")
    ratio = ctrl[ctrl.week_no != 21].t / ctrl[ctrl.week_no != 21].c
    c21 = ctrl[ctrl.week_no == 21].c.iloc[0]; t21 = ctrl[ctrl.week_no == 21].t.iloc[0]
    exp = ratio.mean() * c21; half = 2.16 * ratio.std() * c21 * np.sqrt(1 + 1 / len(ratio))
    add("size", "Lost GMV: excess payment failures (UPI on 7.4.0)", direct, None, f"{excess:.0f} excess failed orders")
    add("size", "Lost GMV: control-city counterfactual", exp - t21, None, f"95% range ₹{exp - t21 - half:,.0f} to ₹{exp - t21 + half:,.0f}")
    add("size", "Lost GMV: simple change from week 20", f.loc[20].gmv - w.gmv)

    # 5. Alternatives. Rain: relation between city-day rain and GMV outside the incident.
    rain = q(f"""select city, date, week_no, rain_mm, gmv_inr, dayofweek(date) dow, is_festival from fct_city_day where not (city='{city}' and week_no=21)""")
    rain["y"] = np.log(rain.gmv_inr)
    rain["y"] -= rain.groupby(["city", "dow"]).y.transform("mean"); rain["x"] = rain.rain_mm - rain.groupby(["city", "dow"]).rain_mm.transform("mean")
    slope = np.polyfit(rain.x, rain.y, 1)[0]
    r21 = q(f"select avg(rain_mm) filter (where week_no=21) a, avg(rain_mm) filter (where week_no between 16 and 20) b from fct_city_day where city='{city}'").iloc[0]
    add("alternative", "Rain: GMV effect per 10 mm (%), all other city-days", slope * 10 * 100, None, "Controls for city and weekday")
    add("alternative", "Rain: mm per day in week 21 vs weeks 16-20", r21.a, r21.b)
    same = q(f"""select case when platform='ios' then 'iOS' when platform='web' then 'Web' else 'Android '||app_version end k,
                 avg((status='payment_failed')::int) r from fct_orders where city='{city}' and week_no=21 group by 1""")
    for r in same.itertuples(): add("alternative", f"Same city, same weather: {r.k} failure rate", r.r)

    out = pd.DataFrame(rows); con.register("rc", out); con.execute("create or replace table mart_root_cause as select * from rc")
    pd.set_option("display.width", 200); print(out.to_string())
    json.dump({"city": city}, open(os.path.join(ROOT, "docs/root_cause_city.json"), "w"))

if __name__ == "__main__":
    main()
