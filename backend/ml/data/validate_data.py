"""Automated data quality, domain consistency, censoring, and anti-shortcut validation."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from backend.ml.data.schema import (
    AMENDMENT_CATEGORIES,
    AMENDMENT_COLUMNS,
    DEFAULT_REFERENCE_CUTOFF_DATE,
    DEFAULT_REPORTING_LAG_DAYS,
    OUTCOME_COLUMNS,
    OUTCOME_STATUSES,
    POLICY_COLUMNS,
    PROVENANCE_VALUES,
    VALID_NCB_SLABS,
    VEHICLE_CATEGORIES,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
SYNTHETIC_DIR = REPO_ROOT / "datasets" / "synthetic"
PROCESSED_DIR = REPO_ROOT / "datasets" / "processed"


@dataclass
class ValidationCheck:
    name: str
    passed: bool
    detail: str


@dataclass
class ValidationReport:
    checks: list[ValidationCheck] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)

    @property
    def all_passed(self) -> bool:
        return all(c.passed for c in self.checks)

    @property
    def failures(self) -> list[ValidationCheck]:
        return [c for c in self.checks if not c.passed]

    def add(self, name: str, passed: bool, detail: str) -> None:
        self.checks.append(ValidationCheck(name=name, passed=bool(passed), detail=detail))


def run_all_validations(
    policies_df: pd.DataFrame,
    amendments_df: pd.DataFrame,
    outcomes_df: pd.DataFrame,
    unified_df: pd.DataFrame,
    cutoff_date_str: str = DEFAULT_REFERENCE_CUTOFF_DATE,
    reporting_lag_days: int = DEFAULT_REPORTING_LAG_DAYS,
) -> ValidationReport:
    """Execute all schema, integrity, censoring, realism, isolation, and anti-shortcut checks."""
    report = ValidationReport()
    cutoff_ts = pd.Timestamp(date.fromisoformat(cutoff_date_str))

    # 1. Schema conformance
    report.add(
        "schema_policies",
        tuple(policies_df.columns) == POLICY_COLUMNS,
        f"cols={len(policies_df.columns)} expected={len(POLICY_COLUMNS)}",
    )
    report.add(
        "schema_amendments",
        tuple(amendments_df.columns) == AMENDMENT_COLUMNS,
        f"cols={len(amendments_df.columns)} expected={len(AMENDMENT_COLUMNS)}",
    )
    report.add(
        "schema_outcomes",
        tuple(outcomes_df.columns) == OUTCOME_COLUMNS,
        f"cols={len(outcomes_df.columns)} expected={len(OUTCOME_COLUMNS)}",
    )

    # 2. Key uniqueness & foreign-key integrity
    pol_unique = policies_df["policy_id"].is_unique
    report.add("fk_policy_unique", pol_unique, f"policies={len(policies_df)}")
    amd_pk_unique = not amendments_df.duplicated(subset=["amendment_id", "version_number"]).any()
    report.add("fk_amendment_version_unique", amd_pk_unique, f"amendment_rows={len(amendments_df)}")
    out_pk_unique = not outcomes_df.duplicated(subset=["amendment_id", "version_number"]).any()
    report.add("fk_outcome_version_unique", out_pk_unique, f"outcome_rows={len(outcomes_df)}")
    all_amd_pol_exist = amendments_df["policy_id"].isin(set(policies_df["policy_id"])).all()
    report.add("fk_amendment_policy_exists", bool(all_amd_pol_exist), "all policy_ids matched")
    exact_1to1 = len(amendments_df) == len(outcomes_df) == len(unified_df)
    report.add(
        "fk_unified_row_parity",
        exact_1to1,
        f"amendments={len(amendments_df)} outcomes={len(outcomes_df)} unified={len(unified_df)}",
    )

    # 3. Provenance completeness
    prov_ok = (
        policies_df["data_provenance"].isin(PROVENANCE_VALUES).all()
        and amendments_df["data_provenance"].isin(PROVENANCE_VALUES).all()
        and outcomes_df["data_provenance"].isin(PROVENANCE_VALUES).all()
    )
    report.add("provenance_valid", bool(prov_ok), f"allowed={PROVENANCE_VALUES}")

    # 4. Observation window & censoring integrity
    o_exp = pd.to_datetime(outcomes_df["policy_expiry_date"])
    o_end = pd.to_datetime(outcomes_df["observation_end_date"])
    lag_diff = (o_end - o_exp).dt.days
    report.add(
        "obs_window_lag_exact",
        bool((lag_diff == reporting_lag_days).all()),
        f"expected_lag_days={reporting_lag_days}",
    )
    report.add(
        "outcome_status_enum",
        bool(outcomes_df["outcome_status"].isin(OUTCOME_STATUSES).all()),
        f"counts={outcomes_df['outcome_status'].value_counts().to_dict()}",
    )

    is_pending = outcomes_df["outcome_status"] == "PENDING"
    expected_pending = o_end > cutoff_ts
    report.add(
        "censoring_pending_matches_cutoff",
        bool((is_pending == expected_pending).all()),
        f"pending={int(is_pending.sum())} matured={int((~is_pending).sum())}",
    )

    pending_df = outcomes_df[is_pending]
    matured_df = outcomes_df[~is_pending]
    pending_nulls_ok = (
        pending_df["adverse_outcome"].isna().all()
        and pending_df["claim_dispute_flag"].isna().all()
        and pending_df["amendment_rejection_reversal_flag"].isna().all()
        and pending_df["material_admin_inconsistency_flag"].isna().all()
    )
    report.add("censoring_pending_strictly_null", bool(pending_nulls_ok), f"pending_rows={len(pending_df)}")

    matured_non_null = (
        matured_df["adverse_outcome"].isin([0, 1]).all()
        and matured_df["claim_dispute_flag"].isin([0, 1]).all()
        and matured_df["amendment_rejection_reversal_flag"].isin([0, 1]).all()
        and matured_df["material_admin_inconsistency_flag"].isin([0, 1]).all()
    )
    report.add("censoring_matured_binary", bool(matured_non_null), f"matured_rows={len(matured_df)}")

    union_expected = (
        (matured_df["claim_dispute_flag"] == 1)
        | (matured_df["amendment_rejection_reversal_flag"] == 1)
        | (matured_df["material_admin_inconsistency_flag"] == 1)
    ).astype(int)
    union_ok = (matured_df["adverse_outcome"].astype(int) == union_expected).all()
    report.add("outcome_granular_union_invariant", bool(union_ok), "adverse == OR(3 granular flags)")

    late_count = int(outcomes_df["is_late_reported"].sum())
    report.add("outcome_has_pending_and_late", len(pending_df) > 0 and late_count > 0, f"pending={len(pending_df)} late_reported={late_count}")

    # 5. Underwriter rejection != adverse outcome
    matured_u = unified_df[unified_df["outcome_status"] != "PENDING"]
    rejected_mask = matured_u["underwriter_review_outcome"].isin(["REJECTED", "INFO_REQUESTED_THEN_REJECTED"])
    rej_non_adv = int(((rejected_mask) & (matured_u["adverse_outcome"] == 0)).sum())
    app_adv = int(((~rejected_mask) & (matured_u["adverse_outcome"] == 1)).sum())
    report.add(
        "uw_rejection_distinct_from_adverse",
        rej_non_adv > 0 and app_adv > 0,
        f"rejected_non_adverse={rej_non_adv} approved_or_info_adverse={app_adv}",
    )

    # 6. Indian motor insurance domain realism
    amd_dt = pd.to_datetime(unified_df["amendment_effective_date"])
    p_start = pd.to_datetime(unified_df["policy_start_date"])
    p_exp = pd.to_datetime(unified_df["policy_expiry_date"])
    in_period = ((amd_dt >= p_start) & (amd_dt <= p_exp)).all()
    report.add("domain_amendment_within_policy_period", bool(in_period), "all dates inside [start, expiry]")

    ncb_ok = policies_df["current_ncb_pct"].isin(VALID_NCB_SLABS).all() and amendments_df["post_ncb_pct"].isin(VALID_NCB_SLABS).all()
    report.add("domain_valid_gr27_ncb_slabs", bool(ncb_ok), f"slabs={VALID_NCB_SLABS}")

    tp_pol = policies_df[policies_df["policy_type"] == "TP_ONLY"]
    tp_ok = (
        (tp_pol["current_idv_inr"] == 0).all()
        and (tp_pol["current_ncb_pct"] == 0).all()
        and (tp_pol["addon_count"] == 0).all()
        and (tp_pol["od_premium_inr"] == 0).all()
        and (tp_pol["voluntary_deductible_inr"] == 0).all()
    )
    report.add("domain_tp_only_consistency", bool(tp_ok), f"tp_only_policies={len(tp_pol)}")

    od_pol = policies_df[policies_df["policy_type"].isin(["COMPREHENSIVE", "OD_ONLY"])].copy()
    od_ok = (od_pol["current_idv_inr"] > 0).all() and (od_pol["od_premium_inr"] > 0).all()
    report.add("domain_od_comp_positive_idv_and_prem", bool(od_ok), f"od_comp_policies={len(od_pol)}")

    # Monotonic depreciation trend check across age brackets
    od_pol["idv_ratio"] = od_pol["current_idv_inr"] / od_pol["ex_showroom_price_inr"]
    od_pol["age_bin"] = pd.cut(od_pol["vehicle_age_years"], bins=[0, 1, 2, 3, 4, 5, 15])
    medians = od_pol.groupby("age_bin", observed=False)["idv_ratio"].median().dropna().tolist()
    mono_dec = all(medians[i] > medians[i + 1] for i in range(len(medians) - 1))
    report.add(
        "domain_idv_depreciation_monotonic",
        mono_dec,
        f"median_idv_ratios={[round(x, 3) for x in medians]}",
    )

    # Non-degenerate variance (no identical/flat synthetic values)
    unique_prems = od_pol["total_premium_inr"].nunique()
    report.add(
        "domain_non_degenerate_premiums",
        unique_prems > int(0.80 * len(od_pol)),
        f"unique_total_premiums={unique_prems}/{len(od_pol)}",
    )

    # 7. Policy-level isolation of held-out unseen scenario templates
    holdout_pols = set(amendments_df.loc[amendments_df["is_holdout_scenario_template"], "policy_id"])
    main_pols = set(amendments_df.loc[~amendments_df["is_holdout_scenario_template"], "policy_id"])
    overlap = len(holdout_pols.intersection(main_pols))
    report.add(
        "isolation_holdout_template_policies",
        overlap == 0 and len(holdout_pols) > 0,
        f"holdout_policies={len(holdout_pols)} main_policies={len(main_pols)} overlap={overlap}",
    )

    # 8. Subgroup coverage & target sanity
    vcat_ok = set(unified_df["vehicle_category"].unique()) == set(VEHICLE_CATEGORIES)
    acat_ok = set(unified_df["amendment_category"].unique()) == set(AMENDMENT_CATEGORIES)
    report.add("subgroup_categories_complete", vcat_ok and acat_ok, f"vcats={sorted(unified_df['vehicle_category'].unique())}")

    adv_rate = float(matured_u["adverse_outcome"].mean())
    report.add("target_overall_rate_plausible", 0.08 <= adv_rate <= 0.40, f"overall_matured_adverse_rate={adv_rate:.4f}")

    # Anti-shortcut correlation check across all numeric prediction-time features
    numeric_cols = [
        c for c in matured_u.select_dtypes(include=[np.number]).columns
        if c not in {
            "adverse_outcome", "claim_dispute_flag", "amendment_rejection_reversal_flag",
            "material_admin_inconsistency_flag", "reporting_lag_days",
        }
    ]
    corrs = {}
    y = matured_u["adverse_outcome"].astype(float)
    for col in numeric_cols:
        s = matured_u[col].astype(float)
        if s.std(ddof=0) > 0:
            corrs[col] = abs(float(s.corr(y)))
    max_col = max(corrs, key=corrs.get)
    max_abs_corr = corrs[max_col]
    report.add(
        "anti_shortcut_max_abs_corr",
        max_abs_corr < 0.70,
        f"max_feature={max_col} |r|={max_abs_corr:.4f} (threshold < 0.70)",
    )

    report.summary = {
        "total_checks": len(report.checks),
        "passed_checks": sum(1 for c in report.checks if c.passed),
        "failed_checks": sum(1 for c in report.checks if not c.passed),
        "overall_matured_adverse_rate": round(adv_rate, 4),
        "max_univariate_abs_corr": {"feature": max_col, "abs_r": round(max_abs_corr, 4)},
    }
    return report


def main() -> None:
    policies_df = pd.read_parquet(SYNTHETIC_DIR / "policies.parquet")
    amendments_df = pd.read_parquet(SYNTHETIC_DIR / "amendments.parquet")
    outcomes_df = pd.read_parquet(SYNTHETIC_DIR / "outcomes.parquet")
    unified_df = pd.read_parquet(PROCESSED_DIR / "unified_amendments_dataset.parquet")

    manifest_path = PROCESSED_DIR / "dataset_manifest.json"
    cutoff = DEFAULT_REFERENCE_CUTOFF_DATE
    lag = DEFAULT_REPORTING_LAG_DAYS
    if manifest_path.exists():
        with manifest_path.open(encoding="utf-8") as f:
            manifest = json.load(f)
            cutoff = manifest.get("reference_cutoff_date", cutoff)
            lag = int(manifest.get("reporting_lag_days", lag))

    report = run_all_validations(
        policies_df=policies_df,
        amendments_df=amendments_df,
        outcomes_df=outcomes_df,
        unified_df=unified_df,
        cutoff_date_str=cutoff,
        reporting_lag_days=lag,
    )

    for c in report.checks:
        tag = "PASS" if c.passed else "FAIL"
        print(f"[{tag}] {c.name}: {c.detail}")
    print("\nSummary:", json.dumps(report.summary, indent=2))

    out_path = PROCESSED_DIR / "validation_report.json"
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(
            {
                "all_passed": report.all_passed,
                "summary": report.summary,
                "checks": [{"name": c.name, "passed": c.passed, "detail": c.detail} for c in report.checks],
            },
            f,
            indent=2,
        )

    if not report.all_passed:
        sys.exit(1)


if __name__ == "__main__":
    main()
