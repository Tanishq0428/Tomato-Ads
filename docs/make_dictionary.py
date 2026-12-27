import os, yaml, duckdb
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
con = duckdb.connect(os.path.join(ROOT, "warehouse.duckdb"), read_only=True)
out = ["# Data dictionary", "", "Generated from `dbt/models/marts/schema.yml` and the warehouse. Facts join dimensions on `restaurant_id`, `campaign_id`, `city`, `date`.", ""]
for m in yaml.safe_load(open(os.path.join(ROOT, "dbt/models/marts/schema.yml")))["models"]:
    types = {r[0]: r[1] for r in con.execute(f"describe {m['name']}").fetchall()}
    n = con.execute(f"select count(*) from {m['name']}").fetchone()[0]
    out += [f"## {m['name']}", f"{m['description']} ({n:,} rows)", "", "| Column | Type | Meaning | Tests |", "|---|---|---|---|"]
    for c in m["columns"]:
        tests = ", ".join(t if isinstance(t, str) else next(iter(t)) for t in c.get("data_tests", []))
        out.append(f"| {c['name']} | {types.get(c['name'], '')} | {c['description']} | {tests} |")
    out.append("")
out += ["## Analysis result tables", "", "| Table | Contents |", "|---|---|", "| mart_incrementality | Every causal estimate, placebo and sensitivity check |", "| mart_event_study | Weekly early-vs-late gap |",
        "| mart_segment_lift | Incremental ROAS by cuisine, size, rating, budget, objective |", "| mart_root_cause | Week-21 decomposition, segments, sizing |", "| mart_anomalies | City-day alerts |", "| mart_forecast | Weekly GMV forecast with intervals |", "| mart_budget_plan | Reallocation scenarios |"]
open(os.path.join(ROOT, "docs/data_dictionary.md"), "w").write("\n".join(out))
