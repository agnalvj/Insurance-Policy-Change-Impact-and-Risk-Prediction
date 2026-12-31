"""Reproducible, evidence-grounded synthetic data generator for Agnal (Milestone 1).

Generates realistic Indian motor-insurance policies (Private Cars & Two-Wheelers),
versioned mid-term amendments across all four categories, and outcome records honoring
the configurable policy-expiry + 90-day reporting-lag observation window.

IMPORTANT:
- Synthetic adverse outcomes are generated from documented scenario assumptions
  with realistic unobserved noise. They DO NOT establish real-world predictive validity.
- Policies assigned to the 4 held-out unseen scenario templates are strictly isolated
  at the `policy_id` level so they never appear in the main training/validation pool.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from backend.ml.data.schema import (
    AMENDMENT_COLUMNS,
    DEFAULT_REFERENCE_CUTOFF_DATE,
    DEFAULT_REPORTING_LAG_DAYS,
    OUTCOME_COLUMNS,
    POLICY_COLUMNS,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
REFERENCE_DIR = Path(__file__).resolve().parent / "reference"
EXTERNAL_DIR = REPO_ROOT / "datasets" / "external"
SYNTHETIC_DIR = REPO_ROOT / "datasets" / "synthetic"
PROCESSED_DIR = REPO_ROOT / "datasets" / "processed"


def _sigmoid(x: float) -> float:
    x_clipped = max(min(x, 30.0), -30.0)
    return 1.0 / (1.0 + math.exp(-x_clipped))


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_references() -> dict[str, Any]:
    """Load official/derived reference schedules from version-controlled JSON/CSV."""
    with (REFERENCE_DIR / "gr8_idv_depreciation.json").open(encoding="utf-8") as f:
        gr8 = json.load(f)
    with (REFERENCE_DIR / "gr27_ncb_slabs.json").open(encoding="utf-8") as f:
        gr27 = json.load(f)
    with (REFERENCE_DIR / "morth_tp_rates.json").open(encoding="utf-8") as f:
        tp_rates = json.load(f)
    with (REFERENCE_DIR / "rto_zones.json").open(encoding="utf-8") as f:
        rto_zones = json.load(f)
    catalog = pd.read_csv(REFERENCE_DIR / "indian_vehicle_catalog.csv")
    return {
        "gr8": gr8,
        "gr27": gr27,
        "tp_rates": tp_rates,
        "rto_zones": rto_zones,
        "catalog": catalog,
    }


def export_references_to_external() -> None:
    """Copy reference tables into datasets/external/ for transparent auditability."""
    EXTERNAL_DIR.mkdir(parents=True, exist_ok=True)
    for src in REFERENCE_DIR.iterdir():
        if src.is_file():
            shutil.copy2(src, EXTERNAL_DIR / src.name)


def gr8_depreciation_pct(vehicle_age_years: float, gr8_ref: dict[str, Any]) -> float:
    for slab in gr8_ref["slabs"]:
        if slab["min_age_years_exclusive"] < vehicle_age_years <= slab["max_age_years_inclusive"]:
            return float(slab["depreciation_pct"])
    return 75.0


def lookup_tp_base_premium(
    vehicle_category: str,
    cubic_capacity: int,
    fuel_type: str,
    tp_ref: dict[str, Any],
) -> float:
    # Documented MVP assumption: EV vehicles map to mid-lower equivalent CC bracket
    effective_cc = cubic_capacity
    if fuel_type == "EV":
        effective_cc = 1200 if vehicle_category == "PRIVATE_CAR" else 125
    for bracket in tp_ref["tp_base_1yr_inr"][vehicle_category]:
        if effective_cc <= bracket["max_cc_inclusive"]:
            return float(bracket["base_premium_inr"])
    return float(tp_ref["tp_base_1yr_inr"][vehicle_category][-1]["base_premium_inr"])


def compute_policy_premiums(
    vehicle_category: str,
    policy_type: str,
    cubic_capacity: int,
    fuel_type: str,
    vehicle_age_years: float,
    rto_zone: str,
    idv_inr: float,
    ncb_pct: int,
    voluntary_deductible_inr: int,
    addon_count: int,
    refs: dict[str, Any],
    rng: np.random.Generator,
) -> tuple[float, float, float, float, float]:
    """Compute realistic OD, TP, add-on, GST, and total annual INR premiums."""
    tp_ref = refs["tp_rates"]
    zone_mult = float(refs["rto_zones"]["zone_od_multipliers"][rto_zone])

    tp_premium = 0.0
    if policy_type in ("COMPREHENSIVE", "TP_ONLY"):
        tp_premium = lookup_tp_base_premium(vehicle_category, cubic_capacity, fuel_type, tp_ref)

    od_premium = 0.0
    addon_premium = 0.0
    if policy_type in ("COMPREHENSIVE", "OD_ONLY") and idv_inr > 0:
        # Base OD rate assumptions grounded in Indian market package quotes (% of IDV)
        if vehicle_category == "PRIVATE_CAR":
            if cubic_capacity <= 1000:
                base_od_rate = 0.0295
            elif cubic_capacity <= 1500:
                base_od_rate = 0.0320
            else:
                base_od_rate = 0.0345
        else:
            if cubic_capacity <= 150:
                base_od_rate = 0.0175
            elif cubic_capacity <= 350:
                base_od_rate = 0.0195
            else:
                base_od_rate = 0.0225

        age_factor = 1.0 + 0.025 * min(vehicle_age_years, 10.0)
        insurer_jitter = float(rng.uniform(0.95, 1.05))
        gross_od = idv_inr * base_od_rate * zone_mult * age_factor * insurer_jitter

        # Apply voluntary deductible discount (tariff-capped)
        ded_rows = tp_ref["voluntary_deductibles"][vehicle_category]
        ded_disc = 0.0
        for row in ded_rows:
            if row["deductible_inr"] == voluntary_deductible_inr:
                ded_disc = min(
                    gross_od * (row["od_discount_pct"] / 100.0),
                    float(row["max_discount_inr"]),
                )
                break
        after_ded = max(gross_od - ded_disc, 150.0)
        od_premium = round(after_ded * (1.0 - ncb_pct / 100.0), 2)

        # Realistic add-on loadings (Zero Dep, RSA, Engine Protect, Consumables, RTI)
        if addon_count > 0:
            per_addon_rate = float(rng.uniform(0.0022, 0.0040))
            flat_rsa = 249.0 if vehicle_category == "PRIVATE_CAR" else 99.0
            addon_premium = round(
                addon_count * (idv_inr * per_addon_rate) + flat_rsa * rng.uniform(0.92, 1.08),
                2,
            )

    subtotal = od_premium + tp_premium + addon_premium
    gst = round(subtotal * float(tp_ref["gst_rate"]), 2)
    total = round(subtotal + gst, 2)
    return (round(od_premium, 2), round(tp_premium, 2), addon_premium, gst, total)


def _sample_ncb_pct(vehicle_age_years: float, prior_claim_count: int, rng: np.random.Generator) -> int:
    """Assign GR-27-consistent NCB slab."""
    if prior_claim_count > 0 or vehicle_age_years < 1.0:
        # Most owners with prior claim reset to 0%, small share on protected/older claim-free cycle
        return 0 if rng.random() < 0.92 else int(rng.choice([20, 25]))
    max_years = min(int(math.floor(vehicle_age_years)), 5)
    possible = [0, 20, 25, 35, 45, 50][: max_years + 1]
    # Weight toward realistic accumulated NCB matching vehicle age
    weights = np.array([0.12 if i < len(possible) - 1 else 0.55 for i in range(len(possible))])
    weights = weights / weights.sum()
    return int(rng.choice(possible, p=weights))


def generate_policies(
    n_policies: int,
    refs: dict[str, Any],
    rng: np.random.Generator,
    holdout_fraction: float = 0.10,
) -> pd.DataFrame:
    """Generate realistic Indian private car & two-wheeler motor policies."""
    catalog = refs["catalog"]
    cars = catalog[catalog["vehicle_category"] == "PRIVATE_CAR"].reset_index(drop=True)
    tws = catalog[catalog["vehicle_category"] == "TWO_WHEELER"].reset_index(drop=True)
    car_probs = cars["market_weight"].to_numpy(dtype=float)
    car_probs /= car_probs.sum()
    tw_probs = tws["market_weight"].to_numpy(dtype=float)
    tw_probs /= tw_probs.sum()

    cities = refs["rto_zones"]["cities"]
    city_probs = np.array([c["weight"] for c in cities], dtype=float)
    city_probs /= city_probs.sum()

    start_min = date(2023, 1, 1)
    start_max = date(2026, 9, 30)
    span_days = (start_max - start_min).days

    # Strictly partition policies into holdout-template pool vs main pool
    n_holdout = int(round(n_policies * holdout_fraction))
    holdout_indices = set(rng.choice(n_policies, size=n_holdout, replace=False).tolist())

    rows: list[dict[str, Any]] = []
    for i in range(n_policies):
        policy_id = f"POL-IND-{100001 + i}"
        vehicle_category = "TWO_WHEELER" if rng.random() < 0.55 else "PRIVATE_CAR"
        if vehicle_category == "PRIVATE_CAR":
            veh = cars.iloc[int(rng.choice(len(cars), p=car_probs))]
            policy_type = str(rng.choice(["COMPREHENSIVE", "OD_ONLY", "TP_ONLY"], p=[0.74, 0.18, 0.08]))
        else:
            veh = tws.iloc[int(rng.choice(len(tws), p=tw_probs))]
            policy_type = str(rng.choice(["COMPREHENSIVE", "OD_ONLY", "TP_ONLY"], p=[0.66, 0.16, 0.18]))

        # Vehicle age distribution realistic for active Indian motor portfolios
        vehicle_age = float(
            np.clip(rng.gamma(shape=2.4, scale=1.9) + rng.uniform(0.05, 0.35), 0.15, 13.5)
        )
        vehicle_age = round(vehicle_age, 2)

        # Slightly favour older dates so ~80% of amendments are matured before 2026-12-30
        u = float(rng.random())
        if u < 0.80:
            day_offset = int(rng.integers(0, (date(2025, 9, 25) - start_min).days))
        else:
            day_offset = int(rng.integers((date(2025, 9, 26) - start_min).days, span_days + 1))
        policy_start = start_min + timedelta(days=day_offset)
        policy_expiry = policy_start + timedelta(days=364)
        manufacturing_year = int(max(policy_start.year - math.floor(vehicle_age), 2011))

        # City / RTO zone
        city_info = cities[int(rng.choice(len(cities), p=city_probs))]

        # Claims & NCB consistency
        claim_lambda = 0.24 if vehicle_category == "PRIVATE_CAR" else 0.16
        if city_info["zone"] == "ZONE_A":
            claim_lambda *= 1.18
        prior_claim_count = int(min(rng.poisson(lam=claim_lambda), 3))

        ex_showroom_base = float(veh["ex_showroom_price_inr"])
        # Smooth variant/dealer/city price variance (±3.5%) so values aren't identical/rounded
        ex_showroom = round(ex_showroom_base * float(rng.uniform(0.965, 1.035)), 0)
        dep_pct = gr8_depreciation_pct(vehicle_age, refs["gr8"])
        expected_gr8_idv = round(ex_showroom * (1.0 - dep_pct / 100.0), 2)

        if policy_type == "TP_ONLY":
            current_idv = 0.0
            current_ncb = 0
            claim_free_years = 0
            vol_ded = 0
            addon_count = 0
        else:
            idv_band = float(rng.normal(loc=1.0, scale=0.045))
            idv_band = float(np.clip(idv_band, 0.88, 1.12))
            current_idv = round(expected_gr8_idv * idv_band, 2)
            current_ncb = _sample_ncb_pct(vehicle_age, prior_claim_count, rng)
            ncb_to_yrs = {0: 0, 20: 1, 25: 2, 35: 3, 45: 4, 50: 5}
            claim_free_years = ncb_to_yrs[current_ncb]
            ded_choices = [
                d["deductible_inr"]
                for d in refs["tp_rates"]["voluntary_deductibles"][vehicle_category]
            ]
            ded_probs = [0.68, 0.16, 0.09, 0.05, 0.02] if vehicle_category == "PRIVATE_CAR" else [0.76, 0.10, 0.06, 0.04, 0.03, 0.01]
            vol_ded = int(rng.choice(ded_choices, p=ded_probs))
            if vehicle_age <= 5.0:
                addon_count = int(rng.choice([0, 1, 2, 3, 4], p=[0.20, 0.25, 0.28, 0.19, 0.08]))
            elif vehicle_age <= 7.0:
                addon_count = int(rng.choice([0, 1, 2], p=[0.52, 0.34, 0.14]))
            else:
                addon_count = int(rng.choice([0, 1], p=[0.84, 0.16]))

        od_prem, tp_prem, addon_prem, gst, total_prem = compute_policy_premiums(
            vehicle_category=vehicle_category,
            policy_type=policy_type,
            cubic_capacity=int(veh["cubic_capacity"]),
            fuel_type=str(veh["fuel_type"]),
            vehicle_age_years=vehicle_age,
            rto_zone=str(city_info["zone"]),
            idv_inr=current_idv,
            ncb_pct=current_ncb,
            voluntary_deductible_inr=vol_ded,
            addon_count=addon_count,
            refs=refs,
            rng=rng,
        )

        # Tenure years realistic (multi-year bundled TP still common on newer vehicles)
        if policy_type == "OD_ONLY":
            tenure_years = 1
        elif vehicle_age < 1.0:
            tenure_years = 3 if vehicle_category == "PRIVATE_CAR" else 5
        else:
            tenure_years = 1

        owner_age = int(np.clip(round(rng.normal(37 if vehicle_category == "PRIVATE_CAR" else 31, 9.5)), 19, 72))

        rows.append(
            {
                "policy_id": policy_id,
                "vehicle_category": vehicle_category,
                "make": str(veh["make"]),
                "model": str(veh["model"]),
                "variant": str(veh["variant"]),
                "segment": str(veh["segment"]),
                "fuel_type": str(veh["fuel_type"]),
                "cubic_capacity": int(veh["cubic_capacity"]),
                "vehicle_age_years": vehicle_age,
                "manufacturing_year": manufacturing_year,
                "rto_city": str(city_info["city"]),
                "rto_state": str(city_info["state"]),
                "rto_prefix": str(city_info["rto_prefix"]),
                "rto_zone": str(city_info["zone"]),
                "policy_type": policy_type,
                "policy_start_date": policy_start.isoformat(),
                "policy_expiry_date": policy_expiry.isoformat(),
                "ex_showroom_price_inr": ex_showroom,
                "expected_gr8_idv_inr": expected_gr8_idv,
                "current_idv_inr": current_idv,
                "current_ncb_pct": current_ncb,
                "voluntary_deductible_inr": vol_ded,
                "addon_count": addon_count,
                "prior_claim_count": prior_claim_count,
                "claim_free_years": claim_free_years,
                "owner_age_years": owner_age,
                "policy_tenure_years": tenure_years,
                "od_premium_inr": od_prem,
                "tp_premium_inr": tp_prem,
                "addon_premium_inr": addon_prem,
                "gst_inr": gst,
                "total_premium_inr": total_prem,
                "is_holdout_scenario_template": bool(i in holdout_indices),
                "data_provenance": "synthetic",
            }
        )

    df = pd.DataFrame(rows, columns=list(POLICY_COLUMNS))
    return df


def _choose_scenario(
    category: str,
    is_holdout: bool,
    policy_type: str,
    vehicle_category: str,
    rng: np.random.Generator,
) -> tuple[str, str]:
    """Select (scenario_template_id, amendment_subtype) strictly honoring holdout isolation."""
    if is_holdout:
        # 40% routine baseline + 60% unseen holdout template for realistic positive/negative mix
        if rng.random() < 0.40:
            routine_map = {
                "VEHICLE_INFO": ("SCN_ROUTINE_VEH_MINOR", "REG_DETAIL_UPDATE"),
                "COVERAGE_IDV": ("SCN_ROUTINE_COV_MINOR", "ADDON_UPDATE"),
                "OWNERSHIP_USAGE": ("SCN_ROUTINE_OWN_MINOR", "ADDRESS_PERSONAL_UPDATE"),
                "CLAIMS_RISK": ("SCN_ROUTINE_CLM_MINOR", "DECLARATION_CLARIFICATION"),
            }
            return routine_map[category]
        holdout_map = {
            "VEHICLE_INFO": ("SCN_HOLDOUT_01_VEH_DUAL_RETROFIT", "DUAL_SPEC_AND_RETROFIT"),
            "COVERAGE_IDV": ("SCN_HOLDOUT_02_COV_BUNDLE_SHIFT", "IDV_ADDON_DEDUCTIBLE_BUNDLE"),
            "OWNERSHIP_USAGE": ("SCN_HOLDOUT_03_OWN_INTERSTATE_DELAYED", "INTERSTATE_OWNERSHIP_TRANSFER"),
            "CLAIMS_RISK": ("SCN_HOLDOUT_04_CLM_LATE_COMPOUND", "LATE_CLAIM_AND_NCB_REVISION"),
        }
        return holdout_map[category]

    if category == "VEHICLE_INFO":
        opts = [
            ("SCN_ROUTINE_VEH_MINOR", "REG_DETAIL_UPDATE", 0.44),
            ("SCN_VEH_SPEC_MISMATCH", "MAKE_MODEL_VARIANT_CORRECTION", 0.22),
            ("SCN_VEH_CNG_RETROFIT", "FUEL_KIT_RETROFIT", 0.16 if vehicle_category == "PRIVATE_CAR" else 0.04),
            ("SCN_VEH_RTO_CORRECTION", "RTO_CORRECTION", 0.18 if vehicle_category == "PRIVATE_CAR" else 0.30),
        ]
    elif category == "COVERAGE_IDV":
        if policy_type == "TP_ONLY":
            opts = [
                ("SCN_ROUTINE_COV_MINOR", "DEDUCTIBLE_OR_POLICY_NOTE", 0.42),
                ("SCN_COV_UPGRADE_NO_DOC", "TP_TO_COMPREHENSIVE_UPGRADE", 0.58),
            ]
        else:
            opts = [
                ("SCN_ROUTINE_COV_MINOR", "ADDON_UPDATE", 0.42),
                ("SCN_IDV_LATE_SPIKE", "IDV_UPWARD_REVISION", 0.16),
                ("SCN_IDV_EXCESS_RATIO", "IDV_REVALUATION", 0.14),
                ("SCN_COV_UPGRADE_NO_DOC", "COVERAGE_TIER_CHANGE", 0.14),
                ("SCN_COV_NCB_OVERCLAIM", "NCB_ADJUSTMENT", 0.14),
            ]
    elif category == "OWNERSHIP_USAGE":
        opts = [
            ("SCN_ROUTINE_OWN_MINOR", "ADDRESS_PERSONAL_UPDATE", 0.42),
            ("SCN_OWN_GR17_DELAYED", "OWNERSHIP_TRANSFER", 0.22),
            ("SCN_OWN_NO_CONSENT_NCB", "OWNERSHIP_TRANSFER_WITH_NCB", 0.18),
            ("SCN_OWN_ZONE_SHIFT", "RELOCATION_ZONE_CHANGE", 0.18),
        ]
    else:  # CLAIMS_RISK
        opts = [
            ("SCN_ROUTINE_CLM_MINOR", "DECLARATION_CLARIFICATION", 0.42),
            ("SCN_CLM_NEW_DISCLOSURE_NCB", "NEWLY_DISCLOSED_CLAIM", 0.28),
            ("SCN_CLM_PRIOR_UNDERREPORT", "PRIOR_CLAIM_COUNT_CORRECTION", 0.20),
            ("SCN_MULTI_AMEND_CLUSTER", "RISK_DISCLOSURE_REVISION", 0.10),
        ]

    ids = [o[0] for o in opts]
    subtypes = [o[1] for o in opts]
    probs = np.array([o[2] for o in opts], dtype=float)
    probs /= probs.sum()
    idx = int(rng.choice(len(opts), p=probs))
    return ids[idx], subtypes[idx]


def _simulate_amendment_and_outcome(
    policy: pd.Series,
    amendment_id: str,
    version_number: int,
    amendment_date: date,
    prior_amendment_count: int,
    days_since_last: float,
    category: str,
    rng: np.random.Generator,
    cutoff_date: date,
    reporting_lag_days: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build one amendment row and its corresponding outcome row."""
    policy_start = date.fromisoformat(str(policy["policy_start_date"]))
    policy_expiry = date.fromisoformat(str(policy["policy_expiry_date"]))
    policy_len = max((policy_expiry - policy_start).days, 1)
    days_into = (amendment_date - policy_start).days
    days_to_exp = (policy_expiry - amendment_date).days
    frac_elapsed = round(days_into / policy_len, 4)
    is_near_expiry = int(days_to_exp <= 45)

    vcat = str(policy["vehicle_category"])
    ptype = str(policy["policy_type"])
    is_holdout = bool(policy["is_holdout_scenario_template"])
    cur_idv = float(policy["current_idv_inr"])
    exp_idv = float(policy["expected_gr8_idv_inr"])
    cur_ncb = int(policy["current_ncb_pct"])
    prior_claims = int(policy["prior_claim_count"])

    scenario_id, subtype = _choose_scenario(category, is_holdout, ptype, vcat, rng)

    # Initialize amendment deltas at benign defaults
    idv_change_abs = 0.0
    idv_change_pct = 0.0
    post_idv = cur_idv
    ncb_delta = 0
    post_ncb = cur_ncb
    ded_change = 0
    addon_added = 0
    addon_removed = 0
    cov_upgrade = 0
    cov_downgrade = 0
    own_transfer = 0
    gr17_delay = 0
    transferor_consent = 1
    zone_changed = 0
    state_changed = 0
    veh_spec_changed = 0
    fuel_retrofit = 0
    usage_shift = 0
    newly_disclosed_claim = 0
    prior_claim_delta = 0
    field_change_count = int(rng.choice([1, 2], p=[0.65, 0.35]))
    required_docs = 1
    docs_uploaded = 1

    # Populate realistic domain-grounded feature shifts per scenario
    if scenario_id == "SCN_ROUTINE_VEH_MINOR":
        field_change_count = int(rng.choice([1, 2]))
        veh_spec_changed = int(rng.random() < 0.15)
        required_docs = 1
        docs_uploaded = 1 if rng.random() < 0.90 else 0
    elif scenario_id == "SCN_VEH_SPEC_MISMATCH":
        veh_spec_changed = 1
        field_change_count = int(rng.integers(2, 5))
        idv_change_pct = round(float(rng.normal(0.06, 0.07)), 4)
        idv_change_abs = round(cur_idv * idv_change_pct, 2) if cur_idv > 0 else 0.0
        post_idv = max(cur_idv + idv_change_abs, 0.0)
        required_docs = 2
        docs_uploaded = int(rng.choice([0, 1, 2], p=[0.28, 0.42, 0.30]))
    elif scenario_id == "SCN_VEH_CNG_RETROFIT":
        veh_spec_changed = 1
        fuel_retrofit = 1
        field_change_count = int(rng.integers(2, 5))
        idv_change_abs = round(float(rng.uniform(22000, 68000)), 2) if cur_idv > 0 else 0.0
        post_idv = cur_idv + idv_change_abs
        idv_change_pct = round(idv_change_abs / cur_idv, 4) if cur_idv > 0 else 0.0
        required_docs = 3
        docs_uploaded = int(rng.choice([0, 1, 2, 3], p=[0.18, 0.32, 0.30, 0.20]))
    elif scenario_id == "SCN_VEH_RTO_CORRECTION":
        zone_changed = int(rng.random() < 0.45)
        state_changed = int(rng.random() < 0.35)
        field_change_count = int(rng.integers(1, 4))
        required_docs = 2
        docs_uploaded = int(rng.choice([0, 1, 2], p=[0.20, 0.38, 0.42]))
    elif scenario_id == "SCN_HOLDOUT_01_VEH_DUAL_RETROFIT":
        veh_spec_changed = 1
        fuel_retrofit = 1
        zone_changed = int(rng.random() < 0.40)
        field_change_count = int(rng.integers(3, 6))
        idv_change_abs = round(float(rng.uniform(18000, 65000)) if vcat == "PRIVATE_CAR" else float(rng.uniform(4000, 16000)), 2) if cur_idv > 0 else 0.0
        post_idv = cur_idv + idv_change_abs
        idv_change_pct = round(idv_change_abs / cur_idv, 4) if cur_idv > 0 else 0.0
        required_docs = 3
        docs_uploaded = int(rng.choice([0, 1, 2, 3], p=[0.24, 0.36, 0.26, 0.14]))

    elif scenario_id == "SCN_ROUTINE_COV_MINOR":
        addon_added = int(rng.choice([0, 1], p=[0.55, 0.45]))
        addon_removed = 0 if addon_added else int(rng.choice([0, 1], p=[0.75, 0.25]))
        idv_change_pct = round(float(rng.normal(0.0, 0.025)), 4) if cur_idv > 0 else 0.0
        idv_change_abs = round(cur_idv * idv_change_pct, 2)
        post_idv = max(cur_idv + idv_change_abs, 0.0)
        required_docs = 1
        docs_uploaded = 1 if rng.random() < 0.92 else 0
    elif scenario_id == "SCN_IDV_LATE_SPIKE":
        idv_change_pct = round(float(rng.uniform(0.11, 0.32)), 4)
        idv_change_abs = round(cur_idv * idv_change_pct, 2)
        post_idv = cur_idv + idv_change_abs
        field_change_count = int(rng.integers(2, 4))
        required_docs = 2
        docs_uploaded = int(rng.choice([0, 1, 2], p=[0.26, 0.44, 0.30]))
    elif scenario_id == "SCN_IDV_EXCESS_RATIO":
        sign = 1.0 if rng.random() < 0.65 else -1.0
        idv_change_pct = round(sign * float(rng.uniform(0.14, 0.28)), 4)
        idv_change_abs = round(cur_idv * idv_change_pct, 2)
        post_idv = max(cur_idv + idv_change_abs, 5000.0)
        field_change_count = int(rng.integers(1, 4))
        required_docs = 2
        docs_uploaded = int(rng.choice([0, 1, 2], p=[0.22, 0.40, 0.38]))
    elif scenario_id == "SCN_COV_UPGRADE_NO_DOC":
        cov_upgrade = 1
        addon_added = int(rng.integers(1, 3))
        if ptype == "TP_ONLY":
            post_idv = round(exp_idv * float(rng.uniform(0.92, 1.12)), 2)
            idv_change_abs = post_idv
            idv_change_pct = 0.25  # capped signal for new OD initiation
        else:
            idv_change_pct = round(float(rng.uniform(0.03, 0.14)), 4)
            idv_change_abs = round(cur_idv * idv_change_pct, 2)
            post_idv = cur_idv + idv_change_abs
        field_change_count = int(rng.integers(2, 5))
        required_docs = 2
        docs_uploaded = int(rng.choice([0, 1, 2], p=[0.36, 0.42, 0.22]))
    elif scenario_id == "SCN_COV_NCB_OVERCLAIM":
        valid_slabs = [0, 20, 25, 35, 45, 50]
        higher_slabs = [s for s in valid_slabs if s > cur_ncb]
        post_ncb = int(rng.choice(higher_slabs)) if higher_slabs else cur_ncb
        ncb_delta = post_ncb - cur_ncb
        field_change_count = int(rng.integers(1, 4))
        required_docs = 2
        docs_uploaded = int(rng.choice([0, 1, 2], p=[0.30, 0.45, 0.25]))
    elif scenario_id == "SCN_HOLDOUT_02_COV_BUNDLE_SHIFT":
        cov_upgrade = int(rng.random() < 0.70)
        cov_downgrade = 1 - cov_upgrade
        addon_added = int(rng.integers(1, 3)) if cov_upgrade else 0
        addon_removed = int(rng.integers(1, 3)) if cov_downgrade else 0
        ded_change = int(rng.choice([-2500, 2500, 5000]) if vcat == "PRIVATE_CAR" else rng.choice([-500, 500, 1000]))
        idv_change_pct = round(float(rng.uniform(0.08, 0.26)) * (1 if cov_upgrade else -1), 4)
        idv_change_abs = round(cur_idv * idv_change_pct, 2)
        post_idv = max(cur_idv + idv_change_abs, 0.0)
        field_change_count = int(rng.integers(3, 6))
        required_docs = 3
        docs_uploaded = int(rng.choice([0, 1, 2, 3], p=[0.26, 0.34, 0.26, 0.14]))

    elif scenario_id == "SCN_ROUTINE_OWN_MINOR":
        field_change_count = int(rng.choice([1, 2]))
        required_docs = 1
        docs_uploaded = 1 if rng.random() < 0.90 else 0
    elif scenario_id == "SCN_OWN_GR17_DELAYED":
        own_transfer = 1
        gr17_delay = int(rng.integers(10, 48))
        transferor_consent = int(rng.random() < 0.72)
        field_change_count = int(rng.integers(2, 5))
        required_docs = 3
        docs_uploaded = int(rng.choice([0, 1, 2, 3], p=[0.18, 0.34, 0.30, 0.18]))
    elif scenario_id == "SCN_OWN_NO_CONSENT_NCB":
        own_transfer = 1
        gr17_delay = int(rng.integers(5, 32))
        transferor_consent = int(rng.random() < 0.38)
        post_ncb = cur_ncb if rng.random() < 0.65 else 0
        ncb_delta = post_ncb - cur_ncb
        field_change_count = int(rng.integers(3, 6))
        required_docs = 3
        docs_uploaded = int(rng.choice([0, 1, 2, 3], p=[0.26, 0.36, 0.26, 0.12]))
    elif scenario_id == "SCN_OWN_ZONE_SHIFT":
        zone_changed = 1
        state_changed = int(rng.random() < 0.60)
        usage_shift = int(rng.random() < 0.45)
        field_change_count = int(rng.integers(2, 4))
        required_docs = 2
        docs_uploaded = int(rng.choice([0, 1, 2], p=[0.16, 0.34, 0.50]))
    elif scenario_id == "SCN_HOLDOUT_03_OWN_INTERSTATE_DELAYED":
        own_transfer = 1
        gr17_delay = int(rng.integers(15, 55))
        transferor_consent = int(rng.random() < 0.52)
        zone_changed = 1
        state_changed = 1
        usage_shift = int(rng.random() < 0.55)
        field_change_count = int(rng.integers(3, 6))
        required_docs = 3
        docs_uploaded = int(rng.choice([0, 1, 2, 3], p=[0.22, 0.34, 0.28, 0.16]))

    elif scenario_id == "SCN_ROUTINE_CLM_MINOR":
        field_change_count = int(rng.choice([1, 2]))
        required_docs = 1
        docs_uploaded = 1 if rng.random() < 0.88 else 0
    elif scenario_id == "SCN_CLM_NEW_DISCLOSURE_NCB":
        newly_disclosed_claim = 1
        prior_claim_delta = int(rng.choice([1, 2], p=[0.82, 0.18]))
        # Sometimes owner tries to retain existing NCB despite new claim disclosure
        post_ncb = cur_ncb if (cur_ncb > 0 and rng.random() < 0.65) else 0
        ncb_delta = post_ncb - cur_ncb
        field_change_count = int(rng.integers(2, 4))
        required_docs = 2
        docs_uploaded = int(rng.choice([0, 1, 2], p=[0.28, 0.40, 0.32]))
    elif scenario_id == "SCN_CLM_PRIOR_UNDERREPORT":
        prior_claim_delta = int(rng.choice([1, 2, 3], p=[0.68, 0.24, 0.08]))
        newly_disclosed_claim = int(rng.random() < 0.55)
        field_change_count = int(rng.integers(2, 5))
        required_docs = 2
        docs_uploaded = int(rng.choice([0, 1, 2], p=[0.30, 0.42, 0.28]))
    elif scenario_id == "SCN_MULTI_AMEND_CLUSTER":
        newly_disclosed_claim = int(rng.random() < 0.60)
        prior_claim_delta = int(rng.choice([0, 1], p=[0.40, 0.60]))
        usage_shift = int(rng.random() < 0.45)
        field_change_count = int(rng.integers(3, 6))
        required_docs = 2
        docs_uploaded = int(rng.choice([0, 1, 2], p=[0.32, 0.40, 0.28]))
    elif scenario_id == "SCN_HOLDOUT_04_CLM_LATE_COMPOUND":
        newly_disclosed_claim = 1
        prior_claim_delta = int(rng.choice([1, 2], p=[0.74, 0.26]))
        post_ncb = cur_ncb if (cur_ncb > 0 and rng.random() < 0.60) else 0
        ncb_delta = post_ncb - cur_ncb
        usage_shift = int(rng.random() < 0.40)
        field_change_count = int(rng.integers(3, 6))
        required_docs = 3
        docs_uploaded = int(rng.choice([0, 1, 2, 3], p=[0.28, 0.36, 0.24, 0.12]))

    # Objective derived fields available at prediction time
    post_idv_ratio = round(post_idv / exp_idv, 4) if exp_idv > 0 and post_idv > 0 else 0.0
    ncb_claim_conflict = int(
        (post_ncb > 0) and (prior_claims + prior_claim_delta > 0 or newly_disclosed_claim == 1)
    )
    doc_completeness = round(min(docs_uploaded / max(required_docs, 1), 1.0), 4)
    channel = str(rng.choice(["BRANCH_OPS", "BROKER_PORTAL", "DIRECT_WEB", "CALL_CENTER"], p=[0.34, 0.30, 0.22, 0.14]))

    # --- Latent probabilistic risk model (non-linear, noisy, multi-factor) ---
    # Gaussian unobserved heterogeneity prevents unrealistic trivial separability
    unobserved_noise = float(rng.normal(0.0, 1.05))

    base_intercept = -2.25
    if vcat == "PRIVATE_CAR":
        base_intercept += 0.16
    if policy["rto_zone"] == "ZONE_A":
        base_intercept += 0.14
    if category == "CLAIMS_RISK":
        base_intercept += 0.22
    elif category == "OWNERSHIP_USAGE":
        base_intercept += 0.14
    elif category == "COVERAGE_IDV":
        base_intercept += 0.06

    log_odds = base_intercept
    log_odds += 0.62 * (1.0 - doc_completeness)
    log_odds += 0.55 * float(is_near_expiry)
    log_odds += 0.35 * min(prior_amendment_count, 3) * 0.45
    log_odds += 0.16 * max(field_change_count - 2, 0)
    log_odds += 0.22 * (1.0 if version_number >= 2 else 0.0)
    log_odds += 0.14 * (1.0 if days_since_last < 30 and prior_amendment_count > 0 else 0.0)

    # Category-specific and interaction terms (no single column dominates)
    log_odds += 0.72 * float(ncb_claim_conflict)
    log_odds += 0.48 * float(newly_disclosed_claim)
    log_odds += 0.28 * min(prior_claim_delta, 2)
    log_odds += 0.50 * float(own_transfer == 1 and gr17_delay > 14)
    log_odds += 0.46 * float(own_transfer == 1 and transferor_consent == 0)
    log_odds += 0.30 * float(zone_changed == 1 and state_changed == 1)
    log_odds += 0.26 * float(usage_shift)
    log_odds += 0.42 * float(fuel_retrofit)
    log_odds += 0.36 * float(veh_spec_changed)
    log_odds += 0.40 * float(cov_upgrade == 1 and doc_completeness < 0.7)
    log_odds += 0.45 * float(abs(idv_change_pct) > 0.15)
    log_odds += 0.38 * float(post_idv_ratio > 1.18 or (0 < post_idv_ratio < 0.80))
    log_odds += 0.24 * float(ncb_delta > 0)
    # Realistic slight risk reduction when documentation is complete on non-claim changes
    log_odds -= 0.22 * float(doc_completeness == 1.0 and ncb_claim_conflict == 0)
    # Non-linear interaction: near expiry + missing docs
    log_odds += 0.44 * float(is_near_expiry == 1 and doc_completeness < 0.6)
    # Slight risk attenuation for older mature vehicles undergoing routine updates
    if float(policy["vehicle_age_years"]) > 7.0 and doc_completeness == 1.0:
        log_odds -= 0.18
    # Channel mild variance
    if channel == "BROKER_PORTAL" and doc_completeness < 0.8:
        log_odds += 0.18

    total_risk_p = _sigmoid(log_odds + unobserved_noise)

    # Granular latent probabilities correlated with domain mechanism (dispute, reversal, admin)
    p_dispute = total_risk_p * _sigmoid(
        -0.55 + 0.70 * newly_disclosed_claim + 0.55 * ncb_claim_conflict + 0.45 * float(abs(idv_change_pct) > 0.12) + 0.35 * is_near_expiry + float(rng.normal(0.0, 0.45))
    )
    p_reversal = total_risk_p * _sigmoid(
        -0.75 + 0.65 * float(own_transfer == 1 and transferor_consent == 0) + 0.50 * float(gr17_delay > 14) + 0.45 * (1.0 - doc_completeness) + float(rng.normal(0.0, 0.45))
    )
    p_admin = total_risk_p * _sigmoid(
        -0.80 + 0.55 * veh_spec_changed + 0.40 * fuel_retrofit + 0.35 * zone_changed + 0.14 * max(field_change_count - 1, 0) + float(rng.normal(0.0, 0.45))
    )

    # Ensure union probability approximates total_risk_p faithfully
    raw_union = 1.0 - (1.0 - p_dispute) * (1.0 - p_reversal) * (1.0 - p_admin)
    if raw_union > 1e-6:
        scale = min(max(total_risk_p / raw_union, 0.35), 2.2)
        p_dispute = min(p_dispute * scale, 0.92)
        p_reversal = min(p_reversal * scale, 0.92)
        p_admin = min(p_admin * scale, 0.92)

    # Underwriter review outcome is DISTINCT from downstream adverse outcome
    uw_reject_p = _sigmoid(-1.85 + 0.85 * (1.0 - doc_completeness) + 0.60 * ncb_claim_conflict + 0.45 * float(gr17_delay > 14) + float(rng.normal(0.0, 0.9)))
    uw_info_p = _sigmoid(-0.95 + 0.70 * (1.0 - doc_completeness) + 0.30 * float(field_change_count >= 3) + float(rng.normal(0.0, 0.8)))
    if rng.random() < uw_reject_p * 0.65:
        uw_outcome = "REJECTED" if rng.random() < 0.68 else "INFO_REQUESTED_THEN_REJECTED"
    elif rng.random() < uw_info_p * 0.55:
        uw_outcome = "INFO_REQUESTED_THEN_APPROVED"
    else:
        uw_outcome = "APPROVED"

    # Observation window & censoring logic
    observation_end = policy_expiry + timedelta(days=reporting_lag_days)
    is_matured = observation_end <= cutoff_date

    if not is_matured:
        outcome_status = "PENDING"
        adverse_flag: float = float("nan")
        dispute_flag: float = float("nan")
        reversal_flag: float = float("nan")
        admin_flag: float = float("nan")
        recorded_date = ""
        is_late_reported = False
    else:
        d_f = int(rng.random() < p_dispute)
        r_f = int(rng.random() < p_reversal)
        a_f = int(rng.random() < p_admin)
        adv = int((d_f == 1) or (r_f == 1) or (a_f == 1))
        outcome_status = "ADVERSE" if adv == 1 else "NO_ADVERSE"
        adverse_flag = float(adv)
        dispute_flag = float(d_f)
        reversal_flag = float(r_f)
        admin_flag = float(a_f)

        if adv == 1:
            # ~10% of adverse outcomes are late-reported inside the 90-day post-expiry lag window
            if rng.random() < 0.14:
                is_late_reported = True
                lag_day = int(rng.integers(1, reporting_lag_days + 1))
                recorded_dt = min(policy_expiry + timedelta(days=lag_day), observation_end)
            else:
                is_late_reported = False
                max_in_policy = max((policy_expiry - amendment_date).days, 1)
                in_pol_day = int(rng.integers(1, max_in_policy + 1))
                recorded_dt = amendment_date + timedelta(days=in_pol_day)
        else:
            is_late_reported = False
            recorded_dt = observation_end
        recorded_date = recorded_dt.isoformat()

    amendment_row = {
        "amendment_id": amendment_id,
        "policy_id": str(policy["policy_id"]),
        "version_number": version_number,
        "amendment_category": category,
        "amendment_subtype": subtype,
        "amendment_effective_date": amendment_date.isoformat(),
        "days_into_policy": days_into,
        "days_to_expiry": days_to_exp,
        "fraction_of_policy_elapsed": frac_elapsed,
        "is_near_expiry_flag": is_near_expiry,
        "prior_amendment_count_on_policy": prior_amendment_count,
        "days_since_last_amendment": round(days_since_last, 1),
        "idv_change_abs_inr": round(idv_change_abs, 2),
        "idv_change_pct": round(idv_change_pct, 4),
        "post_idv_to_expected_ratio": post_idv_ratio,
        "ncb_change_delta_pct": int(ncb_delta),
        "post_ncb_pct": int(post_ncb),
        "deductible_change_inr": int(ded_change),
        "addon_added_count": int(addon_added),
        "addon_removed_count": int(addon_removed),
        "coverage_upgrade_flag": int(cov_upgrade),
        "coverage_downgrade_flag": int(cov_downgrade),
        "ownership_transfer_flag": int(own_transfer),
        "gr17_transfer_delay_days": int(gr17_delay),
        "transferor_consent_provided_flag": int(transferor_consent),
        "rto_zone_changed_flag": int(zone_changed),
        "rto_state_changed_flag": int(state_changed),
        "vehicle_spec_changed_flag": int(veh_spec_changed),
        "fuel_or_retrofit_changed_flag": int(fuel_retrofit),
        "usage_personal_risk_shift_flag": int(usage_shift),
        "newly_disclosed_claim_flag": int(newly_disclosed_claim),
        "prior_claim_count_delta": int(prior_claim_delta),
        "ncb_claim_conflict_indicator": int(ncb_claim_conflict),
        "field_change_count": int(field_change_count),
        "required_docs_count": int(required_docs),
        "docs_uploaded_count": int(docs_uploaded),
        "doc_completeness_ratio": doc_completeness,
        "amendment_submission_channel": channel,
        "underwriter_review_outcome": uw_outcome,
        "scenario_template_id": scenario_id,
        "is_holdout_scenario_template": is_holdout,
        "data_provenance": "synthetic",
    }

    outcome_row = {
        "amendment_id": amendment_id,
        "policy_id": str(policy["policy_id"]),
        "version_number": version_number,
        "amendment_effective_date": amendment_date.isoformat(),
        "policy_expiry_date": policy_expiry.isoformat(),
        "reporting_lag_days": reporting_lag_days,
        "observation_end_date": observation_end.isoformat(),
        "outcome_status": outcome_status,
        "adverse_outcome": adverse_flag,
        "claim_dispute_flag": dispute_flag,
        "amendment_rejection_reversal_flag": reversal_flag,
        "material_admin_inconsistency_flag": admin_flag,
        "outcome_recorded_date": recorded_date,
        "is_late_reported": bool(is_late_reported),
        "data_provenance": "synthetic",
    }

    return amendment_row, outcome_row


def generate_amendments_and_outcomes(
    policies_df: pd.DataFrame,
    rng: np.random.Generator,
    cutoff_date: date,
    reporting_lag_days: int = DEFAULT_REPORTING_LAG_DAYS,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Generate realistic multi-amendment, versioned histories and outcomes per policy."""
    categories = ["VEHICLE_INFO", "COVERAGE_IDV", "OWNERSHIP_USAGE", "CLAIMS_RISK"]
    cat_probs = np.array([0.27, 0.30, 0.23, 0.20], dtype=float)

    amend_rows: list[dict[str, Any]] = []
    outcome_rows: list[dict[str, Any]] = []
    amend_counter = 1

    for _, policy in policies_df.iterrows():
        p_start = date.fromisoformat(str(policy["policy_start_date"]))
        p_expiry = date.fromisoformat(str(policy["policy_expiry_date"]))
        usable_days = (p_expiry - p_start).days - 2

        n_amend = int(rng.choice([1, 2, 3, 4], p=[0.42, 0.34, 0.17, 0.07]))
        raw_offsets = sorted(rng.integers(5, max(usable_days, 10), size=n_amend).tolist())
        # Ensure strictly non-decreasing realistic spacing
        prev_date: date | None = None
        prior_count = 0

        for idx, offset in enumerate(raw_offsets):
            amd_date = p_start + timedelta(days=int(offset))
            if prev_date is not None and amd_date <= prev_date:
                amd_date = min(prev_date + timedelta(days=int(rng.integers(1, 14))), p_expiry - timedelta(days=1))
            if amd_date <= p_start:
                amd_date = p_start + timedelta(days=1)
            if amd_date >= p_expiry:
                amd_date = p_expiry - timedelta(days=1)

            days_since_last = float((amd_date - prev_date).days) if prev_date is not None else -1.0
            amd_id = f"AMD-{200001 + amend_counter}"
            amend_counter += 1
            cat = str(rng.choice(categories, p=cat_probs))

            # Version 1
            a_row, o_row = _simulate_amendment_and_outcome(
                policy=policy,
                amendment_id=amd_id,
                version_number=1,
                amendment_date=amd_date,
                prior_amendment_count=prior_count,
                days_since_last=days_since_last,
                category=cat,
                rng=rng,
                cutoff_date=cutoff_date,
                reporting_lag_days=reporting_lag_days,
            )
            amend_rows.append(a_row)
            outcome_rows.append(o_row)

            # ~11% get a corrected resubmission version (v2), preserving v1 intact
            if rng.random() < 0.11:
                v2_date = min(amd_date + timedelta(days=int(rng.integers(2, 18))), p_expiry - timedelta(days=1))
                v2_days_since = float((v2_date - amd_date).days)
                a2_row, o2_row = _simulate_amendment_and_outcome(
                    policy=policy,
                    amendment_id=amd_id,
                    version_number=2,
                    amendment_date=v2_date,
                    prior_amendment_count=prior_count + 1,
                    days_since_last=v2_days_since,
                    category=cat,
                    rng=rng,
                    cutoff_date=cutoff_date,
                    reporting_lag_days=reporting_lag_days,
                )
                amend_rows.append(a2_row)
                outcome_rows.append(o2_row)
                prior_count += 1
                prev_date = v2_date
            else:
                prev_date = amd_date
            prior_count += 1

    amendments_df = pd.DataFrame(amend_rows, columns=list(AMENDMENT_COLUMNS))
    outcomes_df = pd.DataFrame(outcome_rows, columns=list(OUTCOME_COLUMNS))
    return amendments_df, outcomes_df


def build_unified_dataset(
    policies_df: pd.DataFrame,
    amendments_df: pd.DataFrame,
    outcomes_df: pd.DataFrame,
) -> pd.DataFrame:
    """Join policies, amendments, and outcomes cleanly preserving provenance columns."""
    pol = policies_df.rename(columns={"data_provenance": "policy_data_provenance"}).drop(
        columns=["is_holdout_scenario_template"]
    )
    amd = amendments_df.rename(columns={"data_provenance": "amendment_data_provenance"})
    out = outcomes_df.rename(columns={"data_provenance": "outcome_data_provenance"}).drop(
        columns=["policy_id", "amendment_effective_date", "policy_expiry_date"]
    )
    unified = amd.merge(pol, on="policy_id", how="inner", validate="many_to_one")
    unified = unified.merge(out, on=["amendment_id", "version_number"], how="inner", validate="one_to_one")
    unified["data_provenance"] = "synthetic"
    return unified


def run_generation(
    n_policies: int = 4800,
    seed: int = 42,
    cutoff_date_str: str = DEFAULT_REFERENCE_CUTOFF_DATE,
    reporting_lag_days: int = DEFAULT_REPORTING_LAG_DAYS,
    holdout_fraction: float = 0.10,
    write_files: bool = True,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Run full synthetic dataset generation pipeline."""
    rng = np.random.default_rng(seed)
    cutoff_date = date.fromisoformat(cutoff_date_str)
    refs = load_references()

    policies_df = generate_policies(n_policies, refs, rng, holdout_fraction=holdout_fraction)
    amendments_df, outcomes_df = generate_amendments_and_outcomes(
        policies_df, rng, cutoff_date=cutoff_date, reporting_lag_days=reporting_lag_days
    )
    unified_df = build_unified_dataset(policies_df, amendments_df, outcomes_df)

    matured = outcomes_df[outcomes_df["outcome_status"] != "PENDING"]
    pending = outcomes_df[outcomes_df["outcome_status"] == "PENDING"]

    manifest: dict[str, Any] = {
        "generator": "backend/ml/data/generate_synthetic_data.py",
        "seed": seed,
        "reference_cutoff_date": cutoff_date_str,
        "reporting_lag_days": reporting_lag_days,
        "holdout_policy_fraction": holdout_fraction,
        "counts": {
            "policies": int(len(policies_df)),
            "holdout_policies": int(policies_df["is_holdout_scenario_template"].sum()),
            "amendment_rows": int(len(amendments_df)),
            "unique_amendments": int(amendments_df["amendment_id"].nunique()),
            "resubmitted_v2_rows": int((amendments_df["version_number"] == 2).sum()),
            "matured_outcomes": int(len(matured)),
            "pending_outcomes": int(len(pending)),
            "matured_adverse_count": int((matured["adverse_outcome"] == 1).sum()),
            "matured_adverse_rate": round(float(matured["adverse_outcome"].mean()), 4) if len(matured) else 0.0,
            "late_reported_adverse_count": int(outcomes_df["is_late_reported"].sum()),
        },
        "files_sha256": {},
        "validity_disclaimer": (
            "Synthetic outcomes generated from documented business assumptions with Gaussian "
            "unobserved noise. Performance on these labels does NOT establish real-world "
            "predictive validity."
        ),
    }

    if write_files:
        export_references_to_external()
        SYNTHETIC_DIR.mkdir(parents=True, exist_ok=True)
        PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

        outputs = [
            (policies_df, SYNTHETIC_DIR / "policies"),
            (amendments_df, SYNTHETIC_DIR / "amendments"),
            (outcomes_df, SYNTHETIC_DIR / "outcomes"),
            (unified_df, PROCESSED_DIR / "unified_amendments_dataset"),
        ]
        for df, base_path in outputs:
            pq_path = base_path.with_suffix(".parquet")
            csv_path = base_path.with_suffix(".csv")
            df.to_parquet(pq_path, index=False)
            df.to_csv(csv_path, index=False)
            manifest["files_sha256"][str(pq_path.relative_to(REPO_ROOT)).replace("\\", "/")] = _sha256_file(pq_path)
            manifest["files_sha256"][str(csv_path.relative_to(REPO_ROOT)).replace("\\", "/")] = _sha256_file(csv_path)

        manifest_path = PROCESSED_DIR / "dataset_manifest.json"
        with manifest_path.open("w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2)

    return policies_df, amendments_df, outcomes_df, unified_df, manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate realistic synthetic Indian motor-insurance amendment dataset.")
    parser.add_argument("--n-policies", type=int, default=4800)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--cutoff-date", type=str, default=DEFAULT_REFERENCE_CUTOFF_DATE)
    parser.add_argument("--reporting-lag-days", type=int, default=DEFAULT_REPORTING_LAG_DAYS)
    parser.add_argument("--holdout-fraction", type=float, default=0.10)
    args = parser.parse_args()

    _, _, _, _, manifest = run_generation(
        n_policies=args.n_policies,
        seed=args.seed,
        cutoff_date_str=args.cutoff_date,
        reporting_lag_days=args.reporting_lag_days,
        holdout_fraction=args.holdout_fraction,
        write_files=True,
    )
    print(json.dumps(manifest["counts"], indent=2))
    print(f"Manifest saved to: {PROCESSED_DIR / 'dataset_manifest.json'}")


if __name__ == "__main__":
    main()
