"""Bonus: anomaly alerts, GMV forecast with intervals, and a budget reallocation planner."""
import os
import duckdb, numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rng = np.random.default_rng(11)

def save(con, name, df):
    con.register("tmp_df", df); con.execute(f"create or replace table {name} as select * from tmp_df"); con.unregister("tmp_df")

def anomalies(con):
    """Each city-day against its own trailing 28 days. Only past data is used, so it works live."""
    d = con.execute("select city, date, order_attempts n, payment_failed_orders f, gmv_inr g from fct_city_day order by city, date").df()
    total = d.groupby("date").g.sum()
    d["share"] = d.g / d.date.map(total)          # city's share of national GMV removes common shocks
    out = []
    for city, x in d.groupby("city"):
        x = x.reset_index(drop=True)
        for i in range(28, len(x)):
            h, r = x.iloc[i - 28:i], x.iloc[i]
            p = h.f.sum() / h.n.sum(); rate = r.f / r.n
            z = (rate - p) / np.sqrt(p * (1 - p) / r.n)
            if z > 5 and rate > 2 * p:
                out.append((r.date, city, "Payment failure rate", rate, p, z))
            same = h[pd.to_datetime(h.date).dt.dayofweek == pd.Timestamp(r.date).dayofweek].share
            med = same.median(); mad = max(1.4826 * (h.share / h.share.median() - 1).abs().median(), 0.02)
            z2 = (r.share / med - 1) / mad
            if z2 < -4:
                out.append((r.date, city, "GMV share of all-India", r.share, med, z2))
    return pd.DataFrame(out, columns=["date", "city", "metric", "value", "expected", "z"]).sort_values(["date", "city"])

MODELS = {
    "mean of last 4 weeks": lambda y, h: np.repeat(y[-4:].mean(), h),
    "mean of last 8 weeks": lambda y, h: np.repeat(y[-8:].mean(), h),
    "damped trend (12 weeks)": lambda y, h: y[-4:].mean() + np.polyfit(np.arange(12), y[-12:], 1)[0] * (1.5 + 0.5 * np.cumsum(0.8 ** np.arange(h))),
}

def forecast(con, H=4):
    w = con.execute("select city, week_no, sum(gmv_inr) g from fct_city_day group by 1,2").df().pivot(index="week_no", columns="city", values="g")
    w.loc[21, "Kolkata"] = w.loc[[19, 20, 22, 23], "Kolkata"].mean()      # do not learn from the incident
    w["All India"] = w.sum(axis=1)
    rows = []
    for city in w.columns:
        y = w[city].values
        errs = {m: [[] for _ in range(H)] for m in MODELS}
        for end in range(12, len(y) - 1):
            for m, fn in MODELS.items():
                pred = fn(y[:end], H)
                for h in range(min(H, len(y) - end)):
                    errs[m][h].append(y[end + h] / pred[h] - 1)
        best = min(MODELS, key=lambda m: np.mean(np.abs(np.concatenate([np.array(e) for e in errs[m]]))))
        mape = float(np.mean(np.abs(np.concatenate([np.array(e) for e in errs[best]]))))
        pred = MODELS[best](y, H)
        for t, v in zip(w.index, y):
            rows.append((city, int(t), float(v), None, None, None, best, mape))
        for h in range(H):
            half = float(np.quantile(np.abs(errs[best][h]), 0.9))
            rows.append((city, len(y) + h + 1, None, float(pred[h]), float(pred[h] * (1 - half)), float(pred[h] * (1 + half)), best, mape))
    return pd.DataFrame(rows, columns=["city", "week_no", "actual", "forecast", "lo", "hi", "model", "backtest_mape"])

def allocate(spend, a, shift, b=0.5):
    """Maximise sum a_i * s_i^b with the total fixed and each s_i within (1±shift) of today."""
    lo, hi = spend * (1 - shift), spend * (1 + shift)
    a = np.maximum(a, 0)
    f = lambda lam: np.clip((np.maximum(a * b, 1e-12) / lam) ** (1 / (1 - b)), lo, hi)
    l, h = 1e-9, 1e9
    for _ in range(200):
        m = np.sqrt(l * h)
        l, h = (m, h) if f(m).sum() > spend.sum() else (l, m)
    return f(np.sqrt(l * h))

def budget(con):
    seg = con.execute("select * from mart_segment_lift").df()
    primary = con.execute("select iroas from mart_incrementality where kind='primary'").fetchone()[0]
    shares = con.execute("select r.restaurant_id, sum(k.spend_inr) s from fct_ad_daily k join dim_restaurant r using (restaurant_id) where week_no>=23 group by 1").df()
    rest = con.execute("select restaurant_id, cuisine, daily_budget_inr from dim_restaurant where ran_boost").df()
    pre = con.execute("""select restaurant_id, count(*)/8.0 base from fct_orders where is_delivered and week_no<=8 group by 1""").df()
    rest = rest.merge(shares, on="restaurant_id").merge(pre, on="restaurant_id")
    cuts = rest.base.quantile([1/3, 2/3]).values
    rest["size_tier"] = np.where(rest.base <= cuts[0], "small", np.where(rest.base <= cuts[1], "mid", "large"))
    out = []
    for dim in ("size_tier", "cuisine"):
        s = seg[seg.dimension == dim].set_index("segment")
        se = (s.iroas_hi - s.iroas_lo) / 3.92
        tau2 = max(float(s.iroas.var(ddof=1) - (se ** 2).mean()), 0.02)     # between-segment variance
        k = tau2 / (tau2 + se ** 2)
        post = primary + k * (s.iroas - primary); post_sd = np.sqrt(k) * se    # shrink noisy segments to the average
        spend = (rest.groupby(dim).s.sum() / 4).reindex(s.index)            # weekly spend, last 4 weeks
        a = (post * spend / spend ** 0.5).values
        for shift in (0.2, 0.3, 0.5):
            new = allocate(spend.values, a, shift)
            draws = rng.normal(post.values, post_sd.values, (4000, len(s)))
            gain = ((draws * spend.values) * ((new / spend.values) ** 0.5 - 1)).sum(axis=1)
            for i, name in enumerate(s.index):
                out.append((dim, shift, name, float(spend.iloc[i]), float(new[i]), float(post.iloc[i]), float(gain.mean()),
                            float(np.quantile(gain, .05)), float(np.quantile(gain, .95)), float((gain > 0).mean())))
    return pd.DataFrame(out, columns=["dimension", "max_shift", "segment", "weekly_spend", "proposed_spend", "iroas_shrunk", "gain_gmv_week", "gain_lo", "gain_hi", "p_gain"])

def main():
    con = duckdb.connect(os.path.join(ROOT, "warehouse.duckdb"))
    a = anomalies(con); save(con, "mart_anomalies", a)
    f = forecast(con); save(con, "mart_forecast", f)
    b = budget(con); save(con, "mart_budget_plan", b)
    print(a.to_string()); print(f[f.city == "All India"].tail(5).to_string()); print(f.groupby("city").backtest_mape.first())
    print(b[b.max_shift == 0.3].round(2).to_string())

if __name__ == "__main__":
    main()
