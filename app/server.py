"""Web app: dashboards, analyst and the test hook POST /api/ask."""
import os, time
from collections import defaultdict, deque
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import analyst, db

app = FastAPI(title="Tomato Ads analyst")
STATIC = os.path.join(os.path.dirname(__file__), "static")
_hits = defaultdict(deque)

class Ask(BaseModel):
    question: str

@app.post("/api/ask")
def api_ask(body: Ask, request: Request):
    # light per-client limit so a public link cannot run up LLM costs
    q, now = _hits[request.client.host if request.client else "?"], time.time()
    while q and now - q[0] > 60: q.popleft()
    if len(q) >= int(os.environ.get("RATE_PER_MINUTE", "120")): raise HTTPException(429, "Too many questions; try again in a minute.")
    q.append(now)
    return analyst.ask(body.question)

@app.get("/api/health")
def health():
    return {"ok": True, "llm": bool(analyst.llm_config())}

@app.get("/api/team")
def team():
    r = db.records
    return {
        "weekly": r("""with g as (select week_no, sum(gmv_inr) gmv from fct_city_day group by 1),
                       a as (select week_no, sum(spend_inr) spend, sum(attributed_gmv_inr) attr, sum(clicks) clicks, sum(viewable_impressions) views, sum(over_budget_inr) over_budget from fct_ad_daily group by 1)
                       select week_no, gmv, coalesce(spend,0) spend, coalesce(attr,0) attr, clicks*1.0/nullif(views,0) ctr, coalesce(over_budget,0) over_budget from g left join a using (week_no) order by 1"""),
        "cities": r("""select city, sum(spend_inr) spend, sum(attributed_gmv_inr)/sum(spend_inr) roas, sum(clicks)/sum(viewable_impressions) ctr,
                       sum(converted_clicks)/sum(clicks) cvr, count(distinct restaurant_id) advertisers, sum(over_budget_inr) over_budget from fct_ad_daily group by 1 order by spend desc"""),
        "incrementality": r("select * from mart_incrementality"),
        "events": r("select * from mart_event_study where grp='buyers' and metric='orders' order by week_no"),
        "segments": r("select * from mart_segment_lift order by dimension, iroas desc"),
        "root_cause": r("select * from mart_root_cause"),
        "kolkata": r("select week_no, sum(gmv_inr) gmv from fct_city_day where city='Kolkata' group by 1 order by 1"),
        "anomalies": r("select strftime(date, '%Y-%m-%d') date, city, metric, value, expected, z from mart_anomalies order by date"),
        "forecast": r("select * from mart_forecast order by city, week_no"),
        "budget": r("select * from mart_budget_plan"),
    }

@app.get("/api/restaurants")
def restaurants():
    return db.records("select restaurant_id, name, city, cuisine from dim_restaurant where ran_boost order by city, name", limit=2000)

@app.get("/api/restaurant/{rid}")
def restaurant(rid: str):
    r = db.records
    info = r("select restaurant_id, name, city, cuisine, rating, daily_budget_inr, cpc_bid_inr, objective, cast(boost_start as varchar) boost_start from dim_restaurant where restaurant_id=? and ran_boost", [rid])
    if not info: raise HTTPException(404, "No Boost campaign for that restaurant.")
    weekly = r("""with o as (select week_no, count(*) filter (where is_delivered) orders, sum(gmv_inr) gmv from fct_orders where restaurant_id=? group by 1),
                  a as (select week_no, sum(spend_inr) spend, sum(clicks) clicks, sum(attributed_orders) attr_orders, sum(attributed_gmv_inr) attr_gmv,
                        sum(viewable_impressions) views, sum(over_budget_inr) over_budget from fct_ad_daily where restaurant_id=? group by 1)
                  select week_no, orders, gmv, coalesce(spend,0) spend, coalesce(clicks,0) clicks, coalesce(views,0) views, coalesce(attr_orders,0) attr_orders,
                         coalesce(attr_gmv,0) attr_gmv, coalesce(over_budget,0) over_budget from o left join a using (week_no) order by 1""", [rid, rid])
    seg = r("select segment, iroas, iroas_lo, iroas_hi, inc_orders, attr_orders from mart_segment_lift where dimension='cuisine' and segment=?", [info[0]["cuisine"]])
    overall = r("select iroas, iroas_lo, iroas_hi, inc_orders, attr_orders from mart_incrementality where kind='primary'")[0]
    return {"info": info[0], "weekly": weekly, "cuisine_estimate": seg[0] if seg else None, "overall_estimate": overall}

@app.get("/readout.pdf")
def readout():
    return FileResponse(os.path.join(db.ROOT, "docs/executive_readout.pdf"), media_type="application/pdf")

@app.get("/")
def home():
    return FileResponse(os.path.join(STATIC, "index.html"))

@app.get("/restaurant")
def restaurant_page():
    return FileResponse(os.path.join(STATIC, "restaurant.html"))

@app.get("/analyst")
def analyst_page():
    return FileResponse(os.path.join(STATIC, "analyst.html"))

app.mount("/static", StaticFiles(directory=STATIC), name="static")
