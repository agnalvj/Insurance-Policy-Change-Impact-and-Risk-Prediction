"""Policy-level and time-based data splitting with unseen scenario template holdout.

Guarantees:
1. Incomplete (`PENDING`) outcome records are strictly excluded — never coerced to 0.
2. Zero `policy_id` overlap across train, val, test, and holdout_templates.
3. Policy cohorts are ordered chronologically by earliest `policy_start_date` so
   validation and test represent strictly later cohorts than training.
4. Held-out unseen synthetic scenario templates live in an isolated evaluation set.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd


@dataclass
class DatasetSplits:
    train: pd.DataFrame
    val: pd.DataFrame
    test: pd.DataFrame
    holdout_templates: pd.DataFrame
    split_metadata: dict[str, Any]


def create_policy_time_splits(
    df: pd.DataFrame,
    train_frac: float = 0.65,
    val_frac: float = 0.15,
) -> DatasetSplits:
    """Split unified amendments dataframe into leak-free policy-grouped temporal splits."""
    if not (0.4 < train_frac < 0.85 and 0.05 < val_frac < 0.35 and (train_frac + val_frac) < 0.95):
        raise ValueError(f"Invalid split fractions: train_frac={train_frac}, val_frac={val_frac}")

    pending_mask = (df["outcome_status"] == "PENDING") | df["adverse_outcome"].isna()
    excluded_pending_count = int(pending_mask.sum())
    matured = df.loc[~pending_mask].copy()
    matured["adverse_outcome"] = matured["adverse_outcome"].astype(int)

    holdout_mask = matured["is_holdout_scenario_template"].astype(bool)
    holdout_templates = matured.loc[holdout_mask].reset_index(drop=True)
    main = matured.loc[~holdout_mask].copy()

    # Order unique main policies chronologically by earliest policy_start_date, then policy_id
    pol_dates = (
        main.assign(_pstart=pd.to_datetime(main["policy_start_date"]))
        .groupby("policy_id", as_index=False)["_pstart"]
        .min()
        .sort_values(["_pstart", "policy_id"])
        .reset_index(drop=True)
    )

    n_pols = len(pol_dates)
    train_end = int(round(n_pols * train_frac))
    val_end = int(round(n_pols * (train_frac + val_frac)))

    train_pols = set(pol_dates.iloc[:train_end]["policy_id"])
    val_pols = set(pol_dates.iloc[train_end:val_end]["policy_id"])
    test_pols = set(pol_dates.iloc[val_end:]["policy_id"])
    holdout_pols = set(holdout_templates["policy_id"])

    # Strict disjointness assertions
    assert len(train_pols & val_pols) == 0, "Policy leak between train and val"
    assert len(train_pols & test_pols) == 0, "Policy leak between train and test"
    assert len(val_pols & test_pols) == 0, "Policy leak between val and test"
    assert len((train_pols | val_pols | test_pols) & holdout_pols) == 0, (
        "Policy leak between main splits and holdout templates"
    )

    train_df = main.loc[main["policy_id"].isin(train_pols)].reset_index(drop=True)
    val_df = main.loc[main["policy_id"].isin(val_pols)].reset_index(drop=True)
    test_df = main.loc[main["policy_id"].isin(test_pols)].reset_index(drop=True)

    # Assert no PENDING rows and no null targets anywhere
    for name, part in [("train", train_df), ("val", val_df), ("test", test_df), ("holdout_templates", holdout_templates)]:
        assert (part["outcome_status"] != "PENDING").all(), f"PENDING rows leaked into {name}"
        assert part["adverse_outcome"].notna().all(), f"Null targets leaked into {name}"

    # Assert temporal cohort ordering
    max_train_start = pd.to_datetime(train_df["policy_start_date"]).max()
    min_val_start = pd.to_datetime(val_df["policy_start_date"]).min()
    max_val_start = pd.to_datetime(val_df["policy_start_date"]).max()
    min_test_start = pd.to_datetime(test_df["policy_start_date"]).min()
    assert max_train_start <= min_val_start, "Temporal cohort ordering violated (train -> val)"
    assert max_val_start <= min_test_start, "Temporal cohort ordering violated (val -> test)"

    def _stats(part: pd.DataFrame) -> dict[str, Any]:
        return {
            "rows": int(len(part)),
            "policies": int(part["policy_id"].nunique()),
            "adverse_count": int(part["adverse_outcome"].sum()),
            "adverse_rate": round(float(part["adverse_outcome"].mean()), 4),
            "policy_start_min": str(part["policy_start_date"].min()),
            "policy_start_max": str(part["policy_start_date"].max()),
            "amendment_date_min": str(part["amendment_effective_date"].min()),
            "amendment_date_max": str(part["amendment_effective_date"].max()),
        }

    metadata = {
        "strategy": "policy_grouped_chronological_cohort_plus_unseen_template_holdout",
        "excluded_pending_rows": excluded_pending_count,
        "total_matured_rows": int(len(matured)),
        "train_fraction_policies": train_frac,
        "val_fraction_policies": val_frac,
        "test_fraction_policies": round(1.0 - train_frac - val_frac, 4),
        "splits": {
            "train": _stats(train_df),
            "val": _stats(val_df),
            "test": _stats(test_df),
            "holdout_templates": _stats(holdout_templates),
        },
        "overlap_checks": {
            "train_val": 0,
            "train_test": 0,
            "val_test": 0,
            "main_holdout_templates": 0,
        },
    }

    return DatasetSplits(
        train=train_df,
        val=val_df,
        test=test_df,
        holdout_templates=holdout_templates,
        split_metadata=metadata,
    )
