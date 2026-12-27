"""Incrementality of Boost from the staggered rollout.

Primary design: restaurants that bought Boost in the four early cities (treated from their start date)
against restaurants that LATER bought Boost in the five late cities (not yet treated until 27 Jul).
Both groups chose to buy, which removes the selection problem in buyer-vs-non-buyer comparisons.
Pre period: weeks 1-8 (6 Apr-31 May). Effect window: weeks 12-16 (22 Jun-26 Jul), after every early
campaign had started. Week 21+ is never used in the primary estimate.
"""
import itertools, json, os
import duckdb, numpy as np, pandas as pd
from scipy import optimize, stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EARLY = ["Bengaluru", "Chennai", "Hyderabad", "Pune"]
PRE, POST, RAMP = list(range(1, 9)), list(range(12, 17)), [9, 10, 11]
Y = ["orders", "gmv", "spend", "attr_orders", "attr_gmv"]
rng = np.random.default_rng(7)

def panel(con):
    return con.execute("""
    with w as (select distinct week_no as wk from dim_date),
    o as (select restaurant_id, week_no wk, count(*) filter (where is_delivered) orders, sum(gmv_inr) gmv from fct_orders group by 1,2),
    k as (select restaurant_id, week_no wk, sum(cost_inr) spend, sum(attributed_orders) attr_orders, sum(attributed_gmv_inr) attr_gmv from fct_ad_clicks group by 1,2)
    select r.restaurant_id, r.city, r.cuisine, r.rating, r.ran_boost, r.daily_budget_inr, r.objective, w.wk,
      coalesce(orders,0) orders, coalesce(gmv,0) gmv, coalesce(spend,0) spend, coalesce(attr_orders,0) attr_orders, coalesce(attr_gmv,0) attr_gmv
    from dim_restaurant r cross join w left join o using (restaurant_id, wk) left join k using (restaurant_id, wk)
    order by r.restaurant_id, w.wk""").df()

def changes(p, pre=PRE, post=POST):
    """Per restaurant: post-period weekly mean minus pre-period weekly mean."""
    a = p[p.wk.isin(pre)].groupby("restaurant_id")[Y].mean()
    b = p[p.wk.isin(post)].groupby("restaurant_id")[Y].mean()
    info = p.drop_duplicates("restaurant_id").set_index("restaurant_id")[["city", "cuisine", "rating", "ran_boost", "daily_budget_inr", "objective"]]
    d = info.join(b - a)
    for c in Y:
        d["post_" + c] = b[c]; d["pre_" + c] = a[c]
    d["early"] = d.city.isin(EARLY)
    return d

def estimate(t, c):
    """DiD of means. Incremental ROAS = incremental GMV / spend in the same restaurant-weeks."""
    o = t.orders.mean() - c.orders.mean(); g = t.gmv.mean() - c.gmv.mean(); s = t.post_spend.mean()
    return {"inc_orders": o, "inc_gmv": g, "spend": s, "iroas": g / s if s else np.nan,
            "attr_orders": t.post_attr_orders.mean(), "attr_gmv": t.post_attr_gmv.mean(),
            "naive_roas": t.post_attr_gmv.mean() / s if s else np.nan}

def city_cluster(d_t, d_c):
    """Cities are the unit of launch, so uncertainty comes from the 4 vs 5 city means (Welch t)."""
    out = {}
    s = d_t.post_spend.mean()
    for k, col in (("inc_orders", "orders"), ("inc_gmv", "gmv")):
        a = d_t.groupby("city")[col].mean().values; b = d_c.groupby("city")[col].mean().values
        va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
        se = np.sqrt(va + vb); df = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
        est = d_t[col].mean() - d_c[col].mean(); h = stats.t.ppf(.975, df) * se
        out[k] = (est - h, est + h)
    out["iroas"] = tuple(v / s for v in out["inc_gmv"]) if s else (np.nan, np.nan)
    return out

def bootstrap(d_t, d_c, n=4000):
    """Restaurant bootstrap, stratified by city."""
    groups_t = [g[["orders", "gmv", "post_spend"]].values for _, g in d_t.groupby("city")]
    groups_c = [g[["orders", "gmv", "post_spend"]].values for _, g in d_c.groupby("city")]
    draws = []
    for _ in range(n):
        a = np.vstack([g[rng.integers(0, len(g), len(g))] for g in groups_t]).mean(0)
        b = np.vstack([g[rng.integers(0, len(g), len(g))] for g in groups_c]).mean(0)
        draws.append((a[0] - b[0], a[1] - b[1], (a[1] - b[1]) / a[2] if a[2] else 0))
    lo, hi = np.percentile(draws, [2.5, 97.5], axis=0)
    return {"inc_orders": (lo[0], hi[0]), "inc_gmv": (lo[1], hi[1]), "iroas": (lo[2], hi[2])}

def randomisation_p(d, col):
    """Re-assign 'early' to every possible set of 4 of the 9 cities."""
    cities = sorted(d.city.unique())
    stat = lambda s: d[d.city.isin(s)][col].mean() - d[~d.city.isin(s)][col].mean()
    obs = stat(EARLY); allv = [stat(s) for s in itertools.combinations(cities, 4)]
    return float(np.mean([abs(v) >= abs(obs) - 1e-12 for v in allv])), len(allv)

def synth(series, treated, donors, fit_weeks):
    """Synthetic control: non-negative donor weights summing to 1, fit on demeaned pre-period."""
    Yt = series[treated].mean(axis=1); X = series[donors]
    A = (X - X.loc[fit_weeks].mean()).loc[fit_weeks].values; b = (Yt - Yt.loc[fit_weeks].mean()).loc[fit_weeks].values
    n = len(donors)
    scale = A.std() or 1.0; A, b = A / scale, b / scale   # scale-free fit so SLSQP converges
    res = optimize.minimize(lambda w: ((A @ w - b) ** 2).sum() + 1e-2 * (w ** 2).sum(), np.ones(n) / n,
                            bounds=[(0, 1)] * n, constraints={"type": "eq", "fun": lambda w: w.sum() - 1}, method="SLSQP", options={"ftol": 1e-12, "maxiter": 500})
    w = res.x
    gap = (Yt - Yt.loc[fit_weeks].mean()) - (X - X.loc[fit_weeks].mean()) @ w
    return gap, dict(zip(donors, w.round(3)))

def main():
    con = duckdb.connect(os.path.join(ROOT, "warehouse.duckdb"))
    p = panel(con)
    d = changes(p)
    adv_t, adv_c = d[d.early & d.ran_boost], d[~d.early & d.ran_boost]
    non_t, non_c = d[d.early & ~d.ran_boost], d[~d.early & ~d.ran_boost]
    rows = []
    def add(method, est, ci=None, note="", kind="estimate"):
        if ci and not np.isfinite(est["iroas"]): ci = {**ci, "iroas": (np.nan, np.nan)}
        r = {"method": method, "kind": kind, **{k: float(v) for k, v in est.items()}, "note": note}
        for k in ("inc_orders", "inc_gmv", "iroas"):
            r[k + "_lo"], r[k + "_hi"] = (map(float, ci[k]) if ci else (None, None))
        rows.append(r)

    main_est = estimate(adv_t, adv_c)
    ci = city_cluster(adv_t, adv_c)
    add("PRIMARY: early adopters vs not-yet-treated adopters (weeks 12-16)", main_est, ci, "95% CI from city-level variation (4 vs 5 cities)", "primary")
    add("Same, restaurant bootstrap CI", main_est, bootstrap(adv_t, adv_c), "95% CI, restaurants resampled within city")
    d2 = changes(p, post=list(range(9, 17)))
    a, b = d2[d2.early & d2.ran_boost], d2[~d2.early & d2.ran_boost]
    add("Including ramp-up weeks (9-16)", estimate(a, b), city_cluster(a, b), "Intention to treat from launch")

    # Whole market: every restaurant, so cannibalisation between restaurants is netted out.
    all_t, all_c = d[d.early], d[~d.early]
    add("Whole-city DiD, all restaurants (net of cannibalisation)", estimate(all_t, all_c), city_cluster(all_t, all_c), "Per restaurant-week in the city")

    # Synthetic control on city weekly GMV and orders per restaurant.
    for label, mask in (("all restaurants", slice(None)), ("adopters only", p.ran_boost)):
        q = p[mask] if label == "adopters only" else p
        s = {c: q[q.wk <= 16].groupby(["wk", "city"])[c].mean().unstack() for c in ("orders", "gmv", "spend", "attr_orders", "attr_gmv")}
        donors = [c for c in s["orders"].columns if c not in EARLY]
        go, wo = synth(s["orders"], EARLY, donors, PRE); gg, wg = synth(s["gmv"], EARLY, donors, PRE)
        spend = s["spend"][EARLY].loc[POST].values.mean()
        add(f"Synthetic control, {label}", {"inc_orders": go.loc[POST].mean(), "inc_gmv": gg.loc[POST].mean(), "spend": spend,
            "iroas": gg.loc[POST].mean() / spend, "attr_orders": s["attr_orders"][EARLY].loc[POST].values.mean(),
            "attr_gmv": s["attr_gmv"][EARLY].loc[POST].values.mean(), "naive_roas": s["attr_gmv"][EARLY].loc[POST].values.mean() / spend},
            None, "Donor weights (GMV): " + ", ".join(f"{k} {v:.2f}" for k, v in wg.items() if v > .01))

    # Upper-bound style alternative: buyers against non-buyers (selection on trend not removed).
    ddd = dict(main_est)
    ddd["inc_orders"] = adv_t.orders.mean() - non_t.orders.mean(); ddd["inc_gmv"] = adv_t.gmv.mean() - non_t.gmv.mean()
    ddd["iroas"] = ddd["inc_gmv"] / ddd["spend"]
    add("Sensitivity: buyers vs non-buyers in early cities", ddd, city_cluster(adv_t, non_t), "Likely biased upward: late-city buyers also drifted up before they had ads", "sensitivity")

    # Replication on the second wave: late adopters (weeks 20-26 vs 12-16), already-treated early adopters as control.
    d3 = changes(p[~((p.city == "Kolkata") & (p.wk == 21))], pre=POST, post=list(range(20, 27)))
    a, b = d3[~d3.early & d3.ran_boost], d3[d3.early & d3.ran_boost]
    add("Replication: second-wave cities (27 Jul launch)", estimate(a, b), city_cluster(a, b), "Assumes the early-city effect stayed stable after week 16; excludes Kolkata week 21", "replication")

    # Placebos: pretend launch happened inside the pre-period; and test non-buyers.
    d4 = changes(p, pre=[1, 2, 3, 4], post=[5, 6, 7, 8])
    a, b = d4[d4.early & d4.ran_boost], d4[~d4.early & d4.ran_boost]
    pl = estimate(a, b); pl.update(spend=0.0, iroas=np.nan, naive_roas=np.nan, attr_orders=0.0, attr_gmv=0.0)
    add("Placebo: fake launch in week 5 (should be ~0)", pl, city_cluster(a, b), "", "placebo")
    pn = estimate(non_t, non_c); pn.update(spend=0.0, iroas=np.nan, naive_roas=np.nan, attr_orders=0.0, attr_gmv=0.0)
    add("Placebo: non-buyers, early vs late (spillover check)", pn, city_cluster(non_t, non_c), "", "placebo")

    inc = pd.DataFrame(rows)
    con.register("inc", inc); con.execute("create or replace table mart_incrementality as select * from inc")

    # Event study: gap between buyer groups each week, relative to the pre-period average.
    ev = []
    for label, grp in (("buyers", True), ("non-buyers", False)):
        q = p[(p.ran_boost == grp) & (p.wk <= 16)].copy(); q["early"] = q.city.isin(EARLY)
        for col in ("orders", "gmv"):
            m = q.groupby(["city", "wk"])[col].mean().unstack()
            m = m.sub(m[PRE].mean(axis=1), axis=0)
            e, l = m[m.index.isin(EARLY)], m[~m.index.isin(EARLY)]
            for wk in m.columns:
                gap = e[wk].mean() - l[wk].mean(); se = np.sqrt(e[wk].var() / len(e) + l[wk].var() / len(l))
                ev.append({"grp": label, "metric": col, "week_no": int(wk), "gap": float(gap), "lo": float(gap - 2.36 * se), "hi": float(gap + 2.36 * se)})
    ev = pd.DataFrame(ev); con.register("ev", ev); con.execute("create or replace table mart_event_study as select * from ev")

    # Parallel trends: difference in pre-period weekly slopes across cities.
    trend = {}
    for col in ("orders", "gmv"):
        q = p[p.ran_boost & p.wk.isin(PRE)]
        sl = q.groupby(["city", "wk"])[col].mean().unstack().apply(lambda r: np.polyfit(PRE, r.values, 1)[0], axis=1)
        e, l = sl[sl.index.isin(EARLY)], sl[~sl.index.isin(EARLY)]
        trend[col] = {"slope_gap_per_week": float(e.mean() - l.mean()), "p_value": float(stats.ttest_ind(e, l, equal_var=False).pvalue)}

    # Segments: same DiD inside each segment (segment defined before treatment).
    size = d.pre_orders
    cuts = size[d.ran_boost].quantile([1 / 3, 2 / 3]).values
    d["size_tier"] = np.where(size <= cuts[0], "small", np.where(size <= cuts[1], "mid", "large"))
    d["rating_band"] = pd.cut(d.rating, [0, 3.7, 4.2, 5], labels=["<=3.7", "3.8-4.2", ">4.2"]).astype(str)
    d["budget"] = d.daily_budget_inr.map(lambda x: None if pd.isna(x) else f"₹{int(x)}")
    seg = []
    for dim in ("cuisine", "size_tier", "rating_band", "budget", "objective"):
        buyers = d[d.ran_boost]
        for val in sorted(buyers[dim].dropna().unique()):
            t = buyers[buyers.early & (buyers[dim] == val)]; c = buyers[~buyers.early & (buyers[dim] == val)]
            if len(t) < 5 or len(c) < 5: continue
            e = estimate(t, c); b = bootstrap(t, c, 2000)
            seg.append({"dimension": dim, "segment": str(val), "n_treated": len(t), "n_control": len(c), "inc_orders": e["inc_orders"], "attr_orders": e["attr_orders"],
                        "spend_week": e["spend"], "iroas": e["iroas"], "iroas_lo": b["iroas"][0], "iroas_hi": b["iroas"][1], "naive_roas": e["naive_roas"]})
    seg = pd.DataFrame(seg); con.register("seg", seg); con.execute("create or replace table mart_segment_lift as select * from seg")

    extra = {"parallel_trends": trend, "randomisation_p": {c: randomisation_p(d[d.ran_boost], c) for c in ("orders", "gmv")},
             "incremental_share_of_attributed_orders": main_est["inc_orders"] / main_est["attr_orders"]}
    json.dump(extra, open(os.path.join(ROOT, "docs/incrementality_checks.json"), "w"), indent=1)
    pd.set_option("display.width", 250)
    print(inc[["method", "inc_orders", "inc_orders_lo", "inc_orders_hi", "iroas", "iroas_lo", "iroas_hi", "naive_roas"]].round(2).to_string())
    print(seg.round(2).to_string()); print(json.dumps(extra, indent=1))
    print(inc.note[inc.method.str.startswith("Synth")].tolist())

if __name__ == "__main__":
    main()
