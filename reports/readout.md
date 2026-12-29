# Experiment readout: moving the first gate from level 30 to level 40

## Decision

**Keep the gate at level 30.** Moving it to level 40 lowered day-7 retention from 19.02% to 18.20% (-0.82 pts, 95% CI -1.33 pts to -0.31 pts, p = 0.0016). The Bayesian probability that level 40 is better is only 0.1%.

## Results

| Metric | gate_30 (control) | gate_40 (treatment) | Difference | 95% CI | p-value |
|---|---|---|---|---|---|
| Day-7 retention (primary) | 19.02% | 18.20% | -0.82 pts | -1.33 pts to -0.31 pts | 0.0016 |
| Day-1 retention | 44.82% | 44.23% | -0.59 pts | -1.24 pts to +0.06 pts | 0.0744 |
| Median rounds played (guardrail) | 17 | 16 | -1 | -1 to +0 | bootstrap |

A bootstrap with 2,000 resamples agrees with the z-test on day-7 retention: -0.82 pts, 95% CI -1.30 pts to -0.33 pts.

## Checks before trusting the result

- **Data quality:** 90,189 rows, 90,189 distinct users (no duplicates) and no missing values in rounds played. One player logged 49,854 rounds against a 99.9th percentile of 1074, so engagement is compared on the median, not the mean.
- **Sample ratio mismatch:** 44,700 control vs 45,489 treatment (chi-square p = 0.0086). The split is about 49.6% to 50.4%, which is a small but statistically detectable imbalance for a 50/50 design. In a real company I would ask the engineering team how users were assigned before shipping a decision, because a broken assignment can bias every metric. Here the retention gap points the same way in every check below, so I treat the result as directionally reliable but flag it.
- **Power:** with about 44,700 users per group and a 19.0% baseline, the test could detect a day-7 change of about 0.74 pts at 80% power. Detecting a 1-point change would need 24,660 users per group, so the test was well sized.

## Exploratory segments (not used for the decision)

Segments use rounds played, which happens after assignment and can itself be changed by the treatment, so these splits can be biased and only suggest where to look next. P-values are Holm-adjusted for three comparisons.

| Segment | Control users | Treatment users | Control D7 | Treatment D7 | Difference | Holm p |
|---|---|---|---|---|---|---|
| under 30 rounds | 28,044 | 28,876 | 4.3% | 3.9% | -0.33 pts | 0.098 |
| 30 to 99 rounds | 10,488 | 10,265 | 27.8% | 25.7% | -2.17 pts | 0.001 |
| 100+ rounds | 6,168 | 6,348 | 71.1% | 71.0% | -0.11 pts | 0.891 |

The drop is concentrated among players with 30 to 99 rounds, the group that actually reaches the gate, while players under 30 rounds show no significant difference after correction. That pattern fits the gate being the cause, though cuts on behavior after assignment cannot prove it.

## What I would do next

- Confirm how users were assigned to explain the sample ratio mismatch.
- Keep level 30 and test an earlier gate, such as level 25, since delaying the break made retention worse.
- Add revenue per player as a guardrail, because the gate is also where players can pay to skip ahead.
