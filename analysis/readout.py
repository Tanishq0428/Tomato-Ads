"""Builds docs/executive_readout.pdf (2 pages) from the warehouse, so every number is current."""
import io, json, os
import duckdb, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fd = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data/fonts/ttf")
pdfmetrics.registerFont(TTFont("DV", f"{fd}/DejaVuSans.ttf")); pdfmetrics.registerFont(TTFont("DVB", f"{fd}/DejaVuSans-Bold.ttf"))
pdfmetrics.registerFontFamily("DV", normal="DV", bold="DVB", italic="DV", boldItalic="DVB")
con = duckdb.connect(os.path.join(ROOT, "warehouse.duckdb"), read_only=True)
one = lambda s: con.execute(s).fetchone()
inc = con.execute("select * from mart_incrementality").df().set_index("method")
p = inc[inc.kind == "primary"].iloc[0]
alt = inc[inc.kind == "sensitivity"].iloc[0]; rep = inc[inc.kind == "replication"].iloc[0]; city = inc[inc.index.str.startswith("Whole-city")].iloc[0]
chk = json.load(open(os.path.join(ROOT, "docs/incrementality_checks.json")))
seg = con.execute("select * from mart_segment_lift").df()
S = lambda d, s: seg[(seg.dimension == d) & (seg.segment == s)].iloc[0]
rc = {r[0]: (r[1], r[2]) for r in con.execute("select label, value, baseline from mart_root_cause where section in ('size','decomposition') or label like '7.4.0 / UPI'").fetchall()}
naive = one("select sum(attributed_gmv_inr)/sum(cost_inr) from fct_ad_clicks")[0]
over = one("select sum(over_budget_inr), count(*) filter (where over_budget_inr>0.01*daily_budget_inr) from fct_ad_daily")
early = one("select count(*), sum(cost_inr) from fct_ad_clicks where is_before_campaign_start")
cpc = one("select avg(cost_inr) from fct_ad_clicks")[0]
per_inc = p.spend / p.inc_orders
rc_share = con.execute("select note from mart_root_cause where label='Payment success rate'").fetchone()[0].split(" of")[0]
share = p.inc_orders / p.attr_orders

def figure(fn, w, h):
    fig, ax = plt.subplots(figsize=(w / 25.4, h / 25.4), dpi=220)
    plt.rcParams.update({"font.size": 8})
    fn(ax); ax.spines[["top", "right"]].set_visible(False); ax.tick_params(labelsize=7.5)
    b = io.BytesIO(); fig.tight_layout(pad=0.4); fig.savefig(b, format="png"); plt.close(fig); b.seek(0)
    return Image(b, w * mm, h * mm)

def fig_event(ax):
    e = con.execute("select * from mart_event_study where grp='buyers' and metric='orders' order by week_no").df()
    ax.fill_between(e.week_no, e.lo, e.hi, color="#257de0", alpha=.15, lw=0); ax.plot(e.week_no, e.gap, "o-", color="#257de0", ms=3)
    ax.axhline(0, color="#999", lw=.8); ax.axvline(8.5, color="#999", lw=.8, ls="--")
    ax.set_title("Extra orders per advertiser per week (early vs late cities)", fontsize=8, loc="left"); ax.set_xlabel("data week; dashed line = 1 June launch", fontsize=7)

def fig_kol(ax):
    d = con.execute("select week_no, sum(gmv_inr)/1e5 g from fct_city_day where city='Kolkata' group by 1 order by 1").df()
    ax.bar(d.week_no, d.g, color=["#f47230" if w == 21 else "#257de0" for w in d.week_no]); ax.set_title("Kolkata weekly GMV, ₹ lakh (week 21 = 24-30 Aug)", fontsize=8, loc="left")

H1 = ParagraphStyle("h1", fontName="DVB", fontSize=14, leading=17, spaceAfter=5)
H2 = ParagraphStyle("h2", fontName="DVB", fontSize=11, leading=14, spaceBefore=6, spaceAfter=3)
B = ParagraphStyle("b", fontName="DV", fontSize=10, leading=13.2, spaceAfter=4)
C = ParagraphStyle("c", parent=B, fontSize=8.5, leading=10.5, spaceAfter=0)
L = ParagraphStyle("l", parent=B, leftIndent=11, bulletIndent=2, spaceAfter=3)
bl = lambda t: Paragraph(t, L, bulletText="•")
def tbl(rows, widths):
    t = Table([[Paragraph(str(c), C) for c in r] for r in rows], colWidths=[w * mm for w in widths])
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), .4, colors.HexColor("#dddddd")), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f0f0ee")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t
rng = lambda r, k="iroas": f"{r[k]:.2f} ({r[k + '_lo']:.2f} to {r[k + '_hi']:.2f})"

story = [
 Paragraph("Boost is mostly taking credit for orders that would have happened anyway", H1),
 Paragraph(f"Sales reports <b>{naive:.1f}x</b> return on ad spend. That figure credits Boost with every order placed within 24 hours of a click. Measured against restaurants that had not yet received Boost, "
           f"each ₹1 of spend adds about <b>₹{p.iroas:.2f}</b> of food sales (95% range ₹{p.iroas_lo:.2f} to ₹{p.iroas_hi:.2f}). About <b>{share:.0%}</b> of credited orders are extra. "
           f"One extra order costs the restaurant about ₹{per_inc:,.0f} in ads.", B),
 Paragraph("Decisions we recommend", H2),
 bl("<b>Stop quoting 3x.</b> Report incremental ROAS, with its range, to restaurants and to leadership."),
 bl(f"<b>Test a much lower price.</b> At the current average click cost of ₹{cpc:.2f}, spend exceeds the extra sales it creates. Holding click volume and lift fixed, sales only match spend at about ₹{cpc * p.iroas:.0f} a click, and it must be cheaper still for a restaurant to profit after food costs. Trial a price near half today's in a few randomly chosen areas, or bill on measured extra orders."),
 bl("<b>Run a permanent random holdout</b> (for example 10% of customers see no Boost ad). It replaces this one-off natural experiment with a live, reliable number per segment."),
 bl("<b>Target with tests, not the current averages.</b> Lift looks stronger for large restaurants and for Chinese, Healthy and Biryani; it is near zero for Street Food and South Indian. Ranges are wide, so shift budget gradually and verify with the holdout."),
 bl(f"<b>Fix billing now.</b> ₹{over[0]:,.0f} was charged above daily budgets and ₹{early[1]:,.0f} ({early[0]} clicks) before campaigns started. Cap at the budget and credit restaurants."),
 bl("<b>Gate app releases on payment success</b>, by city, version and method, and alert within a day."),
 Paragraph("Why we believe the estimate", H2),
 figure(fig_event, 174, 52),
 Paragraph(f"Boost reached four cities on 1 June and five on 27 July. We compare restaurants that bought it in the first group with restaurants that bought it <i>later</i> in the second, so both sides are buyers. "
           f"Before June the two moved together (slope difference p = {chk['parallel_trends']['orders']['p_value']:.2f}), a pretend launch in early May shows no effect, and re-assigning the early label to every possible set of four cities gives p = {chk['randomisation_p']['orders'][0]:.3f}.", B),
 PageBreak(),
 Paragraph("How far the number could move", H2),
 tbl([["Check", "Extra orders / advertiser / week", "Incremental ROAS (95% range)"],
      ["Main estimate, weeks 12-16", rng(p, "inc_orders"), rng(p)],
      ["Whole city, all restaurants (nets out stolen orders)", f"{city.inc_orders:.2f} per restaurant", rng(city)],
      ["Synthetic control (adopters)", f"{inc.loc['Synthetic control, adopters only'].inc_orders:.2f}", f"{inc.loc['Synthetic control, adopters only'].iroas:.2f}"],
      ["Second launch wave, 27 July (weaker design)", rng(rep, "inc_orders"), rng(rep)],
      ["Buyers vs non-buyers (likely too high)", rng(alt, "inc_orders"), rng(alt)]], [78, 50, 46]),
 Spacer(1, 4),
 Paragraph(f"The range that matters is roughly 0.5 to 0.9. The higher figures come from designs that cannot separate Boost from buyers' own momentum: late-city buyers also drifted up before they had ads. No overall central estimate reaches 1.0, though some upper bounds and two cuisine segments do. "
           f"Limits: only 9 cities, a five-week main window, and restaurants chose to buy, so this is the effect on buyers, not on those who declined. Restaurant margins are not in the data.", B),
 tbl([["Segment", "Incremental ROAS (95% range)", "Attributed ROAS"]] + [[n, f"{S(d, s).iroas:.2f} ({S(d, s).iroas_lo:.2f} to {S(d, s).iroas_hi:.2f})", f"{S(d, s).naive_roas:.1f}x"]
      for n, d, s in [("Large restaurants", "size_tier", "large"), ("Small restaurants", "size_tier", "small"), ("Chinese", "cuisine", "Chinese"), ("Healthy", "cuisine", "Healthy"), ("Street Food", "cuisine", "Street Food"), ("South Indian", "cuisine", "South Indian")]], [78, 60, 36]),
 Paragraph("Attributed ROAS does not rank segments the way incremental ROAS does, so optimising on it would move money to the wrong places.", C),
 Paragraph("The week-21 dip: Kolkata, a broken app release", H2),
 figure(fig_kol, 174, 43),
 Paragraph(f"UPI payments failed on Android app 7.4.0 from 24 to 29 August: <b>{rc['7.4.0 / UPI'][0]:.0%}</b> of those attempts failed. iOS, web and Android 7.3.5 in the same city and week were normal, and 7.4.1 on 30 August ended it. "
           f"Traffic was flat; the fall in payment success explains {rc_share} of the drop. Lost GMV is <b>₹{rc['Lost GMV: excess payment failures (UPI on 7.4.0)'][0]/1e5:.1f} to {rc['Lost GMV: control-city counterfactual'][0]/1e5:.1f} lakh</b>.", B),
 Paragraph("<b>Correlation is not cause here.</b> Kolkata also had heavy rain that week. Across other city-days rain goes with slightly <i>higher</i> GMV, and users on other builds in the same rain were unaffected. "
           "Version 7.4.0 shipped only in Kolkata, so we cannot compare it elsewhere; engineering should confirm the defect in payment logs.", B),
 Paragraph("Definitions: GMV is delivered food value, excluding fees, before discounts. Attribution is last click, same customer and restaurant, 24 hours. Data: 6 April to 4 October 2026, duplicates removed.", C),
]
doc = SimpleDocTemplate(os.path.join(ROOT, "docs/executive_readout.pdf"), pagesize=A4, leftMargin=18*mm, rightMargin=18*mm, topMargin=14*mm, bottomMargin=12*mm, title="Tomato Ads: executive readout")
doc.build(story)
