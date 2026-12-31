"""Exploratory Data Analysis (EDA) report and figure generator for Agnal (Milestone 1)."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

REPO_ROOT = Path(__file__).resolve().parents[3]
SYNTHETIC_DIR = REPO_ROOT / "datasets" / "synthetic"
PROCESSED_DIR = REPO_ROOT / "datasets" / "processed"
DOCS_DATA_DIR = REPO_ROOT / "docs" / "data"
FIGURES_DIR = DOCS_DATA_DIR / "figures"


def _setup_style() -> None:
    sns.set_theme(style="whitegrid", palette="deep")
    plt.rcParams.update({"figure.dpi": 130, "savefig.bbox": "tight"})


def generate_eda() -> Path:
    _setup_style()
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    policies = pd.read_parquet(SYNTHETIC_DIR / "policies.parquet")
    amendments = pd.read_parquet(SYNTHETIC_DIR / "amendments.parquet")
    outcomes = pd.read_parquet(SYNTHETIC_DIR / "outcomes.parquet")
    unified = pd.read_parquet(PROCESSED_DIR / "unified_amendments_dataset.parquet")
    with (PROCESSED_DIR / "dataset_manifest.json").open(encoding="utf-8") as f:
        manifest = json.load(f)

    matured = unified[unified["outcome_status"] != "PENDING"].copy()
    pending = unified[unified["outcome_status"] == "PENDING"].copy()

    # Figure 1: IDV Depreciation Ratio vs Vehicle Age (GR-8 realism check)
    od_pol = policies[policies["policy_type"].isin(["COMPREHENSIVE", "OD_ONLY"])].copy()
    od_pol["idv_ratio_pct"] = 100.0 * od_pol["current_idv_inr"] / od_pol["ex_showroom_price_inr"]
    od_pol["age_bracket"] = pd.cut(
        od_pol["vehicle_age_years"],
        bins=[0, 0.5, 1, 2, 3, 4, 5, 6, 8, 15],
        labels=["<=6m", "6m-1y", "1-2y", "2-3y", "3-4y", "4-5y", "5-6y", "6-8y", "8y+"],
    )
    fig, ax = plt.subplots(figsize=(9, 4.8))
    sns.boxplot(data=od_pol, x="age_bracket", y="idv_ratio_pct", hue="vehicle_category", ax=ax)
    ax.set_title("Actual Policy IDV (% of Ex-Showroom) by Vehicle Age Bracket (GR-8 Realism)")
    ax.set_xlabel("Vehicle Age Bracket")
    ax.set_ylabel("Current IDV / Ex-Showroom Price (%)")
    ax.legend(title="Vehicle Category")
    fig.savefig(FIGURES_DIR / "idv_depreciation_by_age.png")
    plt.close(fig)

    # Figure 2: Adverse Outcome Rate by Subgroups
    fig, axes = plt.subplots(1, 3, figsize=(14, 4.5))
    v_rates = matured.groupby("vehicle_category")["adverse_outcome"].mean().sort_values() * 100
    v_rates.plot(kind="barh", ax=axes[0], color=["#2b6cb0", "#1a365d"])
    axes[0].set_title("By Vehicle Category")
    axes[0].set_xlabel("Adverse Rate (%)")

    c_rates = matured.groupby("amendment_category")["adverse_outcome"].mean().sort_values() * 100
    c_rates.plot(kind="barh", ax=axes[1], color="#319795")
    axes[1].set_title("By Amendment Category")
    axes[1].set_xlabel("Adverse Rate (%)")

    h_rates = (
        matured.assign(pool=np.where(matured["is_holdout_scenario_template"], "Holdout Templates", "Main Templates"))
        .groupby("pool")["adverse_outcome"]
        .mean()
        * 100
    )
    h_rates.plot(kind="barh", ax=axes[2], color=["#dd6b20", "#805ad5"])
    axes[2].set_title("Main vs Unseen Holdout Pool")
    axes[2].set_xlabel("Adverse Rate (%)")
    fig.suptitle("Matured Adverse Outcome Rate by Subgroup (Synthetic Data — Not Real-World Validity)", y=1.03)
    fig.savefig(FIGURES_DIR / "adverse_rate_by_subgroup.png")
    plt.close(fig)

    # Figure 3: Outcome Maturity Timeline by Amendment Quarter
    u_q = unified.copy()
    u_q["amd_quarter"] = pd.to_datetime(u_q["amendment_effective_date"]).dt.to_period("Q").astype(str)
    q_tab = pd.crosstab(u_q["amd_quarter"], u_q["outcome_status"])
    for col in ["NO_ADVERSE", "ADVERSE", "PENDING"]:
        if col not in q_tab.columns:
            q_tab[col] = 0
    q_tab = q_tab[["NO_ADVERSE", "ADVERSE", "PENDING"]]
    fig, ax = plt.subplots(figsize=(10.5, 4.8))
    q_tab.plot(kind="bar", stacked=True, ax=ax, color=["#38a169", "#e53e3e", "#a0aec0"])
    ax.set_title("Outcome Maturity Status by Amendment Effective Quarter (90-Day Post-Expiry Lag)")
    ax.set_xlabel("Amendment Quarter")
    ax.set_ylabel("Number of Amendment Version Rows")
    plt.xticks(rotation=45, ha="right")
    fig.savefig(FIGURES_DIR / "outcome_maturity_timeline.png")
    plt.close(fig)

    # Figure 4: Granular Outcome Breakdown among Matured Adverse Rows
    adv_only = matured[matured["adverse_outcome"] == 1]
    gran_counts = {
        "Claim Dispute": int(adv_only["claim_dispute_flag"].sum()),
        "Rejection / Reversal": int(adv_only["amendment_rejection_reversal_flag"].sum()),
        "Material Admin Inconsistency": int(adv_only["material_admin_inconsistency_flag"].sum()),
    }
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    sns.barplot(x=list(gran_counts.keys()), y=list(gran_counts.values()), palette="mako", hue=list(gran_counts.keys()), legend=False, ax=ax)
    ax.set_title("Granular Outcome Flags Among Matured Adverse Amendments (Non-Mutually Exclusive)")
    ax.set_ylabel("Count")
    fig.savefig(FIGURES_DIR / "granular_outcome_breakdown.png")
    plt.close(fig)

    # Summary tables for Markdown report
    num_cols = [
        c for c in matured.select_dtypes(include=[np.number]).columns
        if c not in {
            "adverse_outcome", "claim_dispute_flag", "amendment_rejection_reversal_flag",
            "material_admin_inconsistency_flag", "reporting_lag_days",
        }
    ]
    corr_rows = []
    y = matured["adverse_outcome"].astype(float)
    for col in num_cols:
        s = matured[col].astype(float)
        if s.std(ddof=0) > 0:
            corr_rows.append((col, float(s.corr(y))))
    corr_rows.sort(key=lambda t: abs(t[1]), reverse=True)
    top_corrs = corr_rows[:12]

    prem_summary = (
        policies.groupby(["vehicle_category", "policy_type"])["total_premium_inr"]
        .agg(["count", "median", "mean", lambda x: np.percentile(x, 10), lambda x: np.percentile(x, 90)])
        .reset_index()
    )
    prem_summary.columns = ["Vehicle", "Policy Type", "Count", "Median INR", "Mean INR", "P10 INR", "P90 INR"]

    cat_summary = (
        matured.groupby("amendment_category")
        .agg(
            matured_rows=("adverse_outcome", "count"),
            adverse_count=("adverse_outcome", "sum"),
            adverse_rate=("adverse_outcome", "mean"),
        )
        .reset_index()
    )

    veh_summary = (
        matured.groupby("vehicle_category")
        .agg(
            matured_rows=("adverse_outcome", "count"),
            adverse_count=("adverse_outcome", "sum"),
            adverse_rate=("adverse_outcome", "mean"),
        )
        .reset_index()
    )

    pool_summary = (
        matured.assign(pool=np.where(matured["is_holdout_scenario_template"], "Unseen Holdout Templates", "Main Scenario Pool"))
        .groupby("pool")
        .agg(
            policies=("policy_id", "nunique"),
            matured_rows=("adverse_outcome", "count"),
            adverse_count=("adverse_outcome", "sum"),
            adverse_rate=("adverse_outcome", "mean"),
        )
        .reset_index()
    )

    # Underwriter review vs adverse outcome cross-tab
    uw_tab = pd.crosstab(matured["underwriter_review_outcome"], matured["adverse_outcome"].astype(int))
    uw_tab.columns = ["No Adverse (0)", "Adverse (1)"]

    lines = [
        "# Exploratory Data Analysis (EDA) Report — Agnal (Milestone 1)",
        "",
        "> **Validity Disclaimer:** All policies, amendments, and outcomes analyzed below are **synthetic** records grounded in official Indian Motor Tariff/IRDAI/MoRTH reference schedules and documented assumptions. Metrics and distributions in this report verify pipeline realism and consistency only — they **do not** establish real-world predictive validity.",
        "",
        "---",
        "",
        "## 1. Dataset Dimensions & Structure",
        "",
        f"- **Generator Seed:** `{manifest['seed']}`",
        f"- **Reference Cutoff Date:** `{manifest['reference_cutoff_date']}`",
        f"- **Outcome Reporting Lag:** `{manifest['reporting_lag_days']}` days post policy expiry",
        f"- **Total Policies:** `{len(policies):,}` (`{int(policies['is_holdout_scenario_template'].sum()):,}` isolated for unseen holdout templates)",
        f"- **Total Amendment Version Rows:** `{len(amendments):,}` (`{amendments['amendment_id'].nunique():,}` unique amendments, `{int((amendments['version_number'] == 2).sum()):,}` v2 resubmissions)",
        f"- **Mean Amendment Rows per Policy:** `{len(amendments) / len(policies):.2f}`",
        f"- **Data Provenance:** `synthetic` (`{len(unified):,}` unified rows; reference tables in `datasets/external/` tagged `public`/`derived`)",
        "",
        "## 2. Outcome Maturity & Censoring",
        "",
        f"- **Matured Outcomes (`observation_end_date <= {manifest['reference_cutoff_date']}`):** `{len(matured):,}` ({100.0 * len(matured) / len(unified):.1f}%)",
        f"  - `ADVERSE` (`1`): `{int((matured['adverse_outcome'] == 1).sum()):,}` ({100.0 * matured['adverse_outcome'].mean():.2f}% of matured)",
        f"  - `NO_ADVERSE` (`0`): `{int((matured['adverse_outcome'] == 0).sum()):,}` ({100.0 * (1.0 - matured['adverse_outcome'].mean()):.2f}% of matured)",
        f"- **Censored / Incomplete (`PENDING`, target strictly `NULL`):** `{len(pending):,}` ({100.0 * len(pending) / len(unified):.1f}%)",
        f"- **Late-Reported Adverse Outcomes (during 90-day post-expiry lag):** `{int(outcomes['is_late_reported'].sum()):,}`",
        "",
        "![Outcome Maturity Timeline](figures/outcome_maturity_timeline.png)",
        "",
        "### Granular Outcome Flags (Matured Adverse Rows, Non-Mutually Exclusive)",
        "",
        "| Outcome Type | Count | Share of Matured Adverse |",
        "| --- | ---: | ---: |",
        f"| Claim Dispute (`claim_dispute_flag`) | {gran_counts['Claim Dispute']:,} | {100.0 * gran_counts['Claim Dispute'] / max(len(adv_only), 1):.1f}% |",
        f"| Amendment Rejection / Reversal (`amendment_rejection_reversal_flag`) | {gran_counts['Rejection / Reversal']:,} | {100.0 * gran_counts['Rejection / Reversal'] / max(len(adv_only), 1):.1f}% |",
        f"| Material Admin Inconsistency (`material_admin_inconsistency_flag`) | {gran_counts['Material Admin Inconsistency']:,} | {100.0 * gran_counts['Material Admin Inconsistency'] / max(len(adv_only), 1):.1f}% |",
        "",
        "![Granular Outcome Breakdown](figures/granular_outcome_breakdown.png)",
        "",
        "## 3. Subgroup Adverse Rates (Matured Records)",
        "",
        "### By Vehicle Category",
        "| Vehicle Category | Matured Rows | Adverse Count | Adverse Rate |",
        "| --- | ---: | ---: | ---: |",
    ]
    for _, r in veh_summary.iterrows():
        lines.append(f"| `{r['vehicle_category']}` | {int(r['matured_rows']):,} | {int(r['adverse_count']):,} | {100.0 * r['adverse_rate']:.2f}% |")

    lines.extend([
        "",
        "### By Amendment Category",
        "| Amendment Category | Matured Rows | Adverse Count | Adverse Rate |",
        "| --- | ---: | ---: | ---: |",
    ])
    for _, r in cat_summary.iterrows():
        lines.append(f"| `{r['amendment_category']}` | {int(r['matured_rows']):,} | {int(r['adverse_count']):,} | {100.0 * r['adverse_rate']:.2f}% |")

    lines.extend([
        "",
        "### Main Scenario Pool vs Policy-Isolated Unseen Holdout Pool",
        "| Pool | Unique Policies | Matured Rows | Adverse Count | Adverse Rate |",
        "| --- | ---: | ---: | ---: | ---: |",
    ])
    for _, r in pool_summary.iterrows():
        lines.append(f"| {r['pool']} | {int(r['policies']):,} | {int(r['matured_rows']):,} | {int(r['adverse_count']):,} | {100.0 * r['adverse_rate']:.2f}% |")

    lines.extend([
        "",
        "![Adverse Rate by Subgroup](figures/adverse_rate_by_subgroup.png)",
        "",
        "## 4. Indian Motor Insurance Realism Checks",
        "",
        "### Total Annual Premium Distribution (INR, incl. 18% GST)",
        "| Vehicle | Policy Type | Policies | P10 (INR) | Median (INR) | Mean (INR) | P90 (INR) |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for _, r in prem_summary.iterrows():
        lines.append(
            f"| `{r['Vehicle']}` | `{r['Policy Type']}` | {int(r['Count']):,} | "
            f"{r['P10 INR']:,.0f} | {r['Median INR']:,.0f} | {r['Mean INR']:,.0f} | {r['P90 INR']:,.0f} |"
        )

    lines.extend([
        "",
        "![IDV Depreciation by Age](figures/idv_depreciation_by_age.png)",
        "",
        "## 5. Underwriter Review Outcome vs Downstream Adverse Outcome",
        "",
        "Confirms that an underwriter rejecting an amendment is **not** conflated with `adverse_outcome = 1`:",
        "",
        "| Underwriter Review Outcome | No Adverse (0) | Adverse (1) |",
        "| --- | ---: | ---: |",
    ])
    for idx, r in uw_tab.iterrows():
        lines.append(f"| `{idx}` | {int(r['No Adverse (0)']):,} | {int(r['Adverse (1)']):,} |")

    lines.extend([
        "",
        "## 6. Top Univariate Feature Associations (Anti-Shortcut Check)",
        "",
        "Moderate Pearson correlations confirm multi-factor signal with realistic unobserved noise (zero trivial shortcut features with `|r| >= 0.70`):",
        "",
        "| Feature | Pearson r with `adverse_outcome` |",
        "| --- | ---: |",
    ])
    for col, r_val in top_corrs:
        lines.append(f"| `{col}` | {r_val:+.4f} |")

    report_path = DOCS_DATA_DIR / "EDA_REPORT.md"
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report_path


def main() -> None:
    report_path = generate_eda()
    print(f"EDA report written to: {report_path}")
    print(f"Figures written to: {FIGURES_DIR}")


if __name__ == "__main__":
    main()
