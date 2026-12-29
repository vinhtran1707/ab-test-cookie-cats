"""Run the full Cookie Cats A/B test readout.

Usage: python analysis.py
Writes reports/results.json, reports/readout.md and two charts.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent / "src"))
from abtest import (  # noqa: E402
    bootstrap_diff,
    holm_adjust,
    minimum_detectable_effect,
    prob_b_beats_a,
    required_sample_size,
    srm_check,
    two_proportion_test,
)

ROOT = Path(__file__).parent
DATA = ROOT / "data" / "cookie_cats.csv"
OUT = ROOT / "reports"
CONTROL, TREATMENT = "gate_30", "gate_40"


def load(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(f"CREATE OR REPLACE TABLE players AS SELECT * FROM read_csv_auto('{DATA}')")
    con.execute((ROOT / "sql" / "metrics.sql").read_text())


def main() -> dict:
    OUT.mkdir(exist_ok=True)
    con = duckdb.connect()
    load(con)

    summary = {
        row[0]: dict(zip([d[0] for d in con.description], row))
        for row in con.execute("SELECT * FROM variant_summary").fetchall()
    }
    quality = dict(
        zip(
            [d[0] for d in con.execute("SELECT * FROM quality_checks").description],
            con.execute("SELECT * FROM quality_checks").fetchone(),
        )
    )
    c, t = summary[CONTROL], summary[TREATMENT]

    # 1. Sample ratio mismatch
    chi2, srm_p = srm_check(c["users"], t["users"])

    # 2. Power: what could this test detect?
    mde_d7 = minimum_detectable_effect(c["d7_rate"], min(c["users"], t["users"]))
    n_needed_1pt = required_sample_size(c["d7_rate"], 0.01)

    # 3. Primary and secondary metrics
    d7 = two_proportion_test(c["retained_d7"], c["users"], t["retained_d7"], t["users"])
    d1 = two_proportion_test(c["retained_d1"], c["users"], t["retained_d1"], t["users"])
    p_beat_d7 = prob_b_beats_a(c["retained_d7"], c["users"], t["retained_d7"], t["users"])
    p_beat_d1 = prob_b_beats_a(c["retained_d1"], c["users"], t["retained_d1"], t["users"])

    # 4. Bootstrap check on D7 and the engagement guardrail (median rounds,
    #    because the mean is dominated by a few players with tens of thousands)
    players = con.execute("SELECT version, retention_7, sum_gamerounds FROM players").df()
    a = players[players.version == CONTROL]
    b = players[players.version == TREATMENT]
    boot_d7, boot_lo, boot_hi, boot_samples = bootstrap_diff(
        a.retention_7.astype(float).to_numpy(), b.retention_7.astype(float).to_numpy()
    )
    med_diff, med_lo, med_hi, _ = bootstrap_diff(
        a.sum_gamerounds.to_numpy(), b.sum_gamerounds.to_numpy(), stat=np.median, n_boot=1000
    )

    # 5. Exploratory segments with Holm correction
    seg_rows = con.execute("SELECT * FROM segment_summary").fetchall()
    segs: dict[str, dict] = {}
    for segment, version, users, retained in seg_rows:
        segs.setdefault(segment, {})[version] = (retained, users)
    segment_results = []
    for segment, groups in sorted(segs.items()):
        (sa, na), (sb, nb) = groups[CONTROL], groups[TREATMENT]
        r = two_proportion_test(sa, na, sb, nb)
        segment_results.append(
            {
                "segment": segment.split(": ", 1)[1],
                "control_users": na,
                "treatment_users": nb,
                "control_d7": r.rate_a,
                "treatment_d7": r.rate_b,
                "abs_diff": r.abs_diff,
                "p_value": r.p_value,
            }
        )
    for row, adj in zip(segment_results, holm_adjust([s["p_value"] for s in segment_results])):
        row["p_holm"] = adj

    results = {
        "data_quality": {
            "rows": quality["rows_total"],
            "distinct_users": quality["distinct_users"],
            "null_rounds": quality["null_rounds"],
            "max_rounds": quality["max_rounds"],
            "p999_rounds": quality["p999_rounds"],
        },
        "assignment": {
            "control_users": c["users"],
            "treatment_users": t["users"],
            "srm_chi2": chi2,
            "srm_p": srm_p,
        },
        "power": {
            "baseline_d7": c["d7_rate"],
            "mde_d7_abs": mde_d7,
            "users_per_group_for_1pt_d7": n_needed_1pt,
        },
        "d7_retention": d7.__dict__ | {"prob_treatment_better": p_beat_d7},
        "d1_retention": d1.__dict__ | {"prob_treatment_better": p_beat_d1},
        "d7_bootstrap": {"diff": boot_d7, "ci_low": boot_lo, "ci_high": boot_hi},
        "guardrail_median_rounds": {
            "control": float(a.sum_gamerounds.median()),
            "treatment": float(b.sum_gamerounds.median()),
            "diff": med_diff,
            "ci_low": med_lo,
            "ci_high": med_hi,
        },
        "segments_exploratory": segment_results,
    }

    (OUT / "results.json").write_text(json.dumps(results, indent=2, default=float))
    charts(results, boot_samples)
    write_readout(results)
    return results


def charts(r: dict, boot_samples: np.ndarray) -> None:
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(boot_samples * 100, bins=50, color="#4C72B0", alpha=0.85)
    ax.axvline(0, color="black", lw=1)
    ax.axvline(r["d7_bootstrap"]["diff"] * 100, color="#C44E52", lw=2, label="Observed difference")
    ax.set_xlabel("Day-7 retention, treatment minus control (percentage points)")
    ax.set_ylabel("Bootstrap samples")
    ax.set_title("Moving the gate to level 40 lowers day-7 retention")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "d7_bootstrap.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(7, 2.6))
    metrics = ["Day-1 retention", "Day-7 retention"]
    keys = ["d1_retention", "d7_retention"]
    diffs = [r[k]["abs_diff"] * 100 for k in keys]
    errs = [
        [(r[k]["abs_diff"] - r[k]["ci_low"]) * 100 for k in keys],
        [(r[k]["ci_high"] - r[k]["abs_diff"]) * 100 for k in keys],
    ]
    ax.errorbar(diffs, metrics, xerr=errs, fmt="o", color="#C44E52", capsize=6)
    ax.axvline(0, color="black", lw=1)
    ax.set_ylim(-0.6, 1.6)
    ax.set_xlabel("Treatment minus control (percentage points, 95% CI)")
    ax.set_title("Effect of gate_40 on retention")
    fig.tight_layout()
    fig.savefig(OUT / "effects.png", dpi=150)
    plt.close(fig)


def pct(x: float, digits: int = 1) -> str:
    return f"{x * 100:.{digits}f}%"


def pts(x: float, digits: int = 2) -> str:
    return f"{x * 100:+.{digits}f} pts"


def write_readout(r: dict) -> None:
    a, d7, d1 = r["assignment"], r["d7_retention"], r["d1_retention"]
    g, p = r["guardrail_median_rounds"], r["power"]
    lines = [
        "# Experiment readout: moving the first gate from level 30 to level 40",
        "",
        "## Decision",
        "",
        f"**Keep the gate at level 30.** Moving it to level 40 lowered day-7 retention from "
        f"{pct(d7['rate_a'], 2)} to {pct(d7['rate_b'], 2)} ({pts(d7['abs_diff'])}, 95% CI "
        f"{pts(d7['ci_low'])} to {pts(d7['ci_high'])}, p = {d7['p_value']:.4f}). The Bayesian "
        f"probability that level 40 is better is only {pct(d7['prob_treatment_better'], 1)}.",
        "",
        "## Results",
        "",
        "| Metric | gate_30 (control) | gate_40 (treatment) | Difference | 95% CI | p-value |",
        "|---|---|---|---|---|---|",
        f"| Day-7 retention (primary) | {pct(d7['rate_a'], 2)} | {pct(d7['rate_b'], 2)} | "
        f"{pts(d7['abs_diff'])} | {pts(d7['ci_low'])} to {pts(d7['ci_high'])} | {d7['p_value']:.4f} |",
        f"| Day-1 retention | {pct(d1['rate_a'], 2)} | {pct(d1['rate_b'], 2)} | "
        f"{pts(d1['abs_diff'])} | {pts(d1['ci_low'])} to {pts(d1['ci_high'])} | {d1['p_value']:.4f} |",
        f"| Median rounds played (guardrail) | {g['control']:.0f} | {g['treatment']:.0f} | "
        f"{g['diff']:+.0f} | {g['ci_low']:+.0f} to {g['ci_high']:+.0f} | bootstrap |",
        "",
        f"A bootstrap with 2,000 resamples agrees with the z-test on day-7 retention: "
        f"{pts(r['d7_bootstrap']['diff'])}, 95% CI {pts(r['d7_bootstrap']['ci_low'])} to "
        f"{pts(r['d7_bootstrap']['ci_high'])}.",
        "",
        "## Checks before trusting the result",
        "",
        f"- **Data quality:** {r['data_quality']['rows']:,} rows, {r['data_quality']['distinct_users']:,} "
        f"distinct users (no duplicates) and no missing values in rounds played. One player logged {r['data_quality']['max_rounds']:,} rounds "
        f"against a 99.9th percentile of {r['data_quality']['p999_rounds']:.0f}, so engagement is compared "
        "on the median, not the mean.",
        f"- **Sample ratio mismatch:** {a['control_users']:,} control vs {a['treatment_users']:,} treatment "
        f"(chi-square p = {a['srm_p']:.4f}). The split is about 49.6% to 50.4%, which is a small but "
        "statistically detectable imbalance for a 50/50 design. In a real company I would ask the "
        "engineering team how users were assigned before shipping a decision, because a broken "
        "assignment can bias every metric. Here the retention gap points the same way in every check "
        "below, so I treat the result as directionally reliable but flag it.",
        f"- **Power:** with about {min(a['control_users'], a['treatment_users']):,} users per group and a "
        f"{pct(p['baseline_d7'])} baseline, the test could detect a day-7 change of about "
        f"{p['mde_d7_abs'] * 100:.2f} pts at 80% power. Detecting a 1-point change would need "
        f"{p['users_per_group_for_1pt_d7']:,} users per group, so the test was well sized.",
        "",
        "## Exploratory segments (not used for the decision)",
        "",
        "Segments use rounds played, which happens after assignment and can itself be changed by the "
        "treatment, so these splits can be biased and only suggest where to look next. "
        "P-values are Holm-adjusted for three comparisons.",
        "",
        "| Segment | Control users | Treatment users | Control D7 | Treatment D7 | Difference | Holm p |",
        "|---|---|---|---|---|---|---|",
    ]
    for s in r["segments_exploratory"]:
        lines.append(
            f"| {s['segment']} | {s['control_users']:,} | {s['treatment_users']:,} | "
            f"{pct(s['control_d7'])} | {pct(s['treatment_d7'])} | {pts(s['abs_diff'])} | {s['p_holm']:.3f} |"
        )
    lines += [
        "",
        "The drop is concentrated among players with 30 to 99 rounds, the group that actually reaches "
        "the gate, while players under 30 rounds show no significant difference after correction. That "
        "pattern fits the gate being the cause, though cuts on behavior after assignment cannot prove it.",
        "",
        "## What I would do next",
        "",
        "- Confirm how users were assigned to explain the sample ratio mismatch.",
        "- Keep level 30 and test an earlier gate, such as level 25, since delaying the break made "
        "retention worse.",
        "- Add revenue per player as a guardrail, because the gate is also where players can pay to "
        "skip ahead.",
    ]
    (OUT / "readout.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    res = main()
    print(json.dumps({k: res[k] for k in ["assignment", "power", "d7_retention", "d1_retention",
                                          "guardrail_median_rounds"]}, indent=2, default=float))
    print(json.dumps(res["segments_exploratory"], indent=2, default=float))
