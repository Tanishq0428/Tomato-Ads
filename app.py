"""Tomato Ads dashboard. data.json is exported from the tested warehouse (dbt + analysis/)."""
import json, os
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Tomato Ads", layout="wide")
D = json.load(open(os.path.join(os.path.dirname(__file__), "data.json")))
T = {k: pd.DataFrame(v) for k, v in D.items()}
inc = T["incrementality"]; p = inc[inc.kind == "primary"].iloc[0]; W = T["weekly"]

st.title("Tomato Ads: is Boost incremental?")
team, rest = st.tabs(["Ads team", "Restaurant view"])

with team:
    naive = W.attr.sum() / W.spend.sum()
    c = st.columns(4)
    c[0].metric("GMV, 26 weeks", f"₹{W.gmv.sum()/1e7:.2f} cr")
    c[1].metric("Ad spend", f"₹{W.spend.sum()/1e5:.1f} lakh")
    c[2].metric("ROAS sales reports", f"{naive:.2f}x")
    c[3].metric("Incremental ROAS", f"{p.iroas:.2f}x", help=f"95% range {p.iroas_lo:.2f} to {p.iroas_hi:.2f}")
    st.subheader("Extra weekly orders per advertiser, early vs late cities")
    st.line_chart(T["events"].set_index("week_no")[["gap", "lo", "hi"]])
    st.caption("Around zero in weeks 1-8 (parallel trends). Boost launched in week 9 in four cities.")
    st.subheader("Every estimate, including placebo checks")
    st.dataframe(inc[["method", "inc_orders", "iroas", "iroas_lo", "iroas_hi"]].round(2), hide_index=True, width="stretch")
    st.subheader("Where it works")
    dim = st.selectbox("Split by", sorted(T["segments"].dimension.unique()))
    s = T["segments"]; st.dataframe(s[s.dimension == dim][["segment", "iroas", "iroas_lo", "iroas_hi", "naive_roas"]].round(2), hide_index=True, width="stretch")
    st.caption("Small groups and wide ranges: test before moving budget.")
    st.subheader("Budget planner (same total spend, at most 30% change per group)")
    b = T["budget"]; b = b[(b.max_shift == 0.3) & (b.dimension == dim)] if dim in ("cuisine", "size_tier") else b[(b.max_shift == 0.3) & (b.dimension == "size_tier")]
    st.dataframe(b[["segment", "weekly_spend", "proposed_spend"]].round(0), hide_index=True, width="stretch")
    st.subheader("Week 21: Kolkata")
    a, z = st.columns(2)
    a.caption("Weekly GMV (₹)"); a.bar_chart(T["kolkata"].set_index("week_no").gmv)
    rc = T["root_cause"]; pf = rc[rc.section == "daily failure rate"]
    z.caption("Daily payment failure rate, weeks 20-22"); z.line_chart(pf.set_index("label").value)
    st.write("**Cause:** UPI payments failed on Android app 7.4.0 (24-29 August). Lost GMV about ₹3.3 to 3.9 lakh.")
    st.dataframe(rc[rc.section == "decomposition"][["label", "value", "baseline", "note"]], hide_index=True, width="stretch")
    st.subheader("Cities")
    st.dataframe(T["cities"].round(3), hide_index=True, width="stretch")
    st.subheader("Anomaly alerts")
    st.dataframe(T["anomalies"], hide_index=True, width="stretch")

with rest:
    r = T["rest"]
    labels = {x.id: f"{x.city}: {x['name']}" for _, x in r.iterrows()}
    rid = st.selectbox("Restaurant", list(labels), format_func=labels.get)
    h = T["rweek"]; h = h[h.id == rid].set_index("w"); last = h.tail(4); share = p.inc_orders / p.attr_orders
    c = st.columns(4)
    c[0].metric("You paid, last 4 weeks", f"₹{last.spend.sum():,.0f}")
    c[1].metric("Orders after an ad click", int(last.attr.sum()))
    c[2].metric("Of those, likely extra", round(last.attr.sum() * share))
    c[3].metric("Billed above daily budget (all weeks)", f"₹{h.over_b.sum():,.0f}")
    st.info(f"Across advertisers, about {share:.0%} of orders credited to Boost are extra. Each ₹1 of ads brings about ₹{p.iroas:.2f} of extra food sales. This is a group estimate, not a measurement of your restaurant.")
    st.caption("Your weekly orders"); st.line_chart(h[["orders", "attr"]].rename(columns={"orders": "All orders", "attr": "Credited to ads"}))
