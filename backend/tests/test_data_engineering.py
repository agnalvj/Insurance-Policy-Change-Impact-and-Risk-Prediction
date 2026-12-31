"""Automated tests for Milestone 1 — Data Engineering."""

from __future__ import annotations

import pandas as pd

from backend.ml.data.generate_synthetic_data import load_references, run_generation
from backend.ml.data.schema import (
    LEAKAGE_FORBIDDEN_COLUMNS,
    VALID_NCB_SLABS,
)
from backend.ml.data.validate_data import run_all_validations


def test_reference_schedules_match_official_values() -> None:
    refs = load_references()
    # GR-8 official slabs <= 5 years
    slabs = {s["label"]: s["depreciation_pct"] for s in refs["gr8"]["slabs"]}
    assert slabs["Not exceeding 6 months"] == 5
    assert slabs["Exceeding 6 months to 1 year"] == 15
    assert slabs["Exceeding 1 year to 2 years"] == 20
    assert slabs["Exceeding 2 years to 3 years"] == 30
    assert slabs["Exceeding 3 years to 4 years"] == 40
    assert slabs["Exceeding 4 years to 5 years"] == 50

    # GR-27 valid NCB slabs
    assert tuple(refs["gr27"]["valid_values"]) == VALID_NCB_SLABS

    # MoRTH 1-year base TP rates
    car_tp = [b["base_premium_inr"] for b in refs["tp_rates"]["tp_base_1yr_inr"]["PRIVATE_CAR"]]
    tw_tp = [b["base_premium_inr"] for b in refs["tp_rates"]["tp_base_1yr_inr"]["TWO_WHEELER"]]
    assert car_tp == [2094, 3416, 7897]
    assert tw_tp == [538, 714, 1366, 2804]

    # Vehicle catalog covers both categories cleanly
    cat = refs["catalog"]
    assert set(cat["vehicle_category"].unique()) == {"PRIVATE_CAR", "TWO_WHEELER"}
    assert len(cat) >= 40


def test_generator_is_deterministic() -> None:
    p1, a1, o1, u1, m1 = run_generation(n_policies=120, seed=123, write_files=False)
    p2, a2, o2, u2, m2 = run_generation(n_policies=120, seed=123, write_files=False)
    pd.testing.assert_frame_equal(p1, p2)
    pd.testing.assert_frame_equal(a1, a2)
    pd.testing.assert_frame_equal(o1, o2)
    pd.testing.assert_frame_equal(u1, u2)
    assert m1["counts"] == m2["counts"]


def test_generated_dataset_passes_all_validations() -> None:
    policies, amendments, outcomes, unified, manifest = run_generation(
        n_policies=1200, seed=42, write_files=False
    )
    report = run_all_validations(
        policies_df=policies,
        amendments_df=amendments,
        outcomes_df=outcomes,
        unified_df=unified,
        cutoff_date_str=manifest["reference_cutoff_date"],
        reporting_lag_days=manifest["reporting_lag_days"],
    )
    failed = [(c.name, c.detail) for c in report.failures]
    assert report.all_passed, f"Validation failures: {failed}"


def test_holdout_template_policies_strictly_isolated() -> None:
    _, amendments, _, _, _ = run_generation(n_policies=400, seed=77, write_files=False)
    holdout_pols = set(amendments.loc[amendments["is_holdout_scenario_template"], "policy_id"])
    main_pols = set(amendments.loc[~amendments["is_holdout_scenario_template"], "policy_id"])
    assert len(holdout_pols) > 0
    assert len(holdout_pols.intersection(main_pols)) == 0
    holdout_templates = set(
        amendments.loc[amendments["scenario_template_id"].str.startswith("SCN_HOLDOUT_"), "policy_id"]
    )
    assert holdout_templates.issubset(holdout_pols)
    assert len(holdout_templates.intersection(main_pols)) == 0


def test_leakage_forbidden_columns_cover_outcomes_and_metadata() -> None:
    required_forbidden = {
        "adverse_outcome",
        "outcome_status",
        "claim_dispute_flag",
        "amendment_rejection_reversal_flag",
        "material_admin_inconsistency_flag",
        "outcome_recorded_date",
        "is_late_reported",
        "underwriter_review_outcome",
        "scenario_template_id",
        "is_holdout_scenario_template",
        "data_provenance",
    }
    assert required_forbidden.issubset(set(LEAKAGE_FORBIDDEN_COLUMNS))
