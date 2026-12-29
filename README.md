# A/B Test Readout: Cookie Cats Gate Experiment

An end-to-end analysis of a real A/B test on 90,189 players, from data quality checks to a ship-or-don't-ship decision.

Cookie Cats is a mobile puzzle game. Players hit a "gate" that makes them wait or pay before they can keep playing. The team tested moving the first gate from **level 30 (control)** to **level 40 (treatment)** and tracked whether players came back 1 day and 7 days after installing.

## Decision

**Keep the gate at level 30.** Moving it to level 40 lowered day-7 retention from **19.02% to 18.20%** (-0.82 points, 95% CI -1.33 to -0.31, p = 0.0016). The Bayesian probability that level 40 is better is 0.1%.

![Effect of gate_40 on retention](reports/effects.png)

The full write-up for a product team is in [reports/readout.md](reports/readout.md).

## What the analysis covers

| Step | Method | Why it matters |
|---|---|---|
| Metrics in SQL | DuckDB views in [sql/metrics.sql](sql/metrics.sql) | Retention, engagement, and segments come straight from the raw table, the way they would from a warehouse |
| Data quality | Duplicate and null checks, outlier review | One player logged 49,854 rounds, so engagement is compared on the median |
| Sample ratio mismatch | Chi-square goodness of fit | The split was 44,700 vs 45,489 (p = 0.0086), which is flagged for follow-up before trusting a launch |
| Power | Sample size and minimum detectable effect | The test could detect a 0.74-point change in day-7 retention, so it was well sized |
| Primary metric | Two-proportion z-test with 95% CI | Day-7 retention dropped significantly |
| Robustness | Bootstrap (2,000 resamples) and Bayesian Beta-Binomial | Three methods agree on the direction and size |
| Guardrail | Bootstrap CI on median rounds played | Engagement did not improve to offset the retention loss |
| Segments | Holm-corrected tests by engagement level | The drop is concentrated among players who reach the gate, labeled exploratory because the split uses post-assignment behavior |

![Bootstrap distribution](reports/d7_bootstrap.png)

## Run it

```bash
pip install -r requirements.txt
python analysis.py   # writes reports/results.json, reports/readout.md, and the charts
pytest -q            # 10 unit tests for the statistics functions
```

The statistics helpers in [src/abtest/stats.py](src/abtest/stats.py) are reusable for any conversion test. The z-test is checked against SciPy's chi-square, and the sample size and minimum detectable effect functions are checked against each other.

## Data

`data/cookie_cats.csv` is the public Cookie Cats A/B test dataset originally released for a DataCamp project and widely shared for teaching. Each row is one player: `userid`, `version` (gate_30 or gate_40), `sum_gamerounds` in the first 14 days, and `retention_1` / `retention_7`.
