# Tomato Ads: is restaurant advertising incremental?

**Mostly not.** Sales reports 3.1x return on ad spend. Measured from the staggered rollout, Boost adds about **₹0.51 of food sales per ₹1** (95% range 0.08 to 0.95); sensitivity designs reach 0.89.
The week-21 dip is **Kolkata**: UPI payments failing on Android app 7.4.0, about ₹3.3-3.9 lakh of GMV.

| Deliverable | Where |
|---|---|
| Executive readout (2 pages) | [docs/executive_readout.pdf](docs/executive_readout.pdf) |
| 15 questions with queries | [docs/answers.md](docs/answers.md) |
| Metric definitions, ambiguity choices, data problems | [docs/metrics.md](docs/metrics.md) |
| Data dictionary | [docs/data_dictionary.md](docs/data_dictionary.md) |
| Star schema and tests | [dbt/](dbt) |
| Incrementality and root cause | [analysis/](analysis) |
| Semantic layer | [semantic/metrics.yml](semantic/metrics.yml) |
| Dashboards, analyst, `/api/ask` | [app/](app) |

## Run

```bash
pip install -r requirements.txt
./build.sh                               # models, tests, analyses, PDF
uvicorn app.server:app --port 8000       # /  /restaurant  /analyst
python -m pytest eval/test_safety.py -q
```

## Model
Facts: `fct_orders`, `fct_ad_clicks`, `fct_ad_daily`, `fct_city_day`, `fct_sessions`. Dimensions: `dim_restaurant`, `dim_city`, `dim_date`, `dim_campaign`.
`dbt build` runs 126 tests: 124 pass and 2 warn on purpose (billing before start date, spend above budget).

## Incrementality
* **Design:** restaurants that bought Boost in the 1 June cities against restaurants that later bought it in the 27 July cities (not yet treated). Pre weeks 1-8, effect weeks 12-16.
* **Checks:** event study, pre-trend slope test, placebo launch date, non-buyer spillover, randomisation over all 126 city assignments, synthetic control, second-wave replication.
* **Limits:** 9 cities; restaurants chose to buy, so this is the effect on buyers; late-city buyers drifted up about 1 order a week before their launch, which is why buyers-vs-non-buyers gives a higher figure.

## AI analyst
Order of work: refuse writes → ask if ambiguous → verified queries → semantic-layer compiler (answers only if it understands every content word) → LLM text-to-SQL if a key is set → ask to rephrase.
Safety: single-SELECT validation with a table allow-list, read-only connection, DuckDB external access disabled and locked, query timeout.

Set `ANTHROPIC_API_KEY` (or `OPENAI_API_KEY` + `LLM_MODEL` + optionally `OPENAI_BASE_URL`) to enable the LLM step. **The LLM step is tested only with a mocked model; its accuracy has not been measured.**

### Accuracy (no LLM)
Three sets of 20 questions were written by a separate AI agent that could not read the analyst code. Each was run once before any tuning on it.

| Set | First run, unseen (correct / asked back / wrong) | After tuning on that set |
|---|---|---|
| A | 5 / 15 / 0 | 20 / 0 / 0 |
| B | 12 / 7 / 1 | 20 / 0 / 0 |
| **C (latest)** | **10 / 9 / 1** | 20 / 0 / 0 |

**Expect about half of new questions to be answered without a model key.** The "after tuning" column measures memory of seen questions, not accuracy. The rules fail mostly by asking back.

**A wrong answer (set C):** "What was the ratio of Bengaluru's delivered GMV to Delhi's in September?" returned the two cities' GMV added together. The compiler treated two city names as a filter and dropped "ratio". It now computes the ratio, and asks back when two cities are named without saying how to combine them.

## Bonus
Budget planner, 4-week forecast with intervals, city-day anomaly alerts (flags the Kolkata failure on its first day, 24 August).

## Deploy
On Render: New → Blueprint → pick this repo. Any Docker host works.


