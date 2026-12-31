"""Deterministic Indian motor-insurance business rules engine.

STRICT SEPARATION:
This module evaluates mandatory policy rules and coverage conflicts independently
of the ML model. A low ML score can NEVER suppress a mandatory rule failure.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from backend.app.models.entities import Policy
from backend.app.schemas.amendment import AmendmentPayload
from backend.ml.data.generate_synthetic_data import gr8_depreciation_pct, load_references
from backend.ml.data.schema import VALID_NCB_SLABS

_GR8_REF = load_references()["gr8"]


@dataclass
class RuleResult:
    rule_code: str
    rule_name: str
    severity: str  # MANDATORY | WARNING
    passed: bool
    message: str
    details: dict[str, Any] | None = None


@dataclass
class RuleEngineOutput:
    evaluations: list[RuleResult] = field(default_factory=list)

    @property
    def has_mandatory_failure(self) -> bool:
        return any(r.severity == "MANDATORY" and not r.passed for r in self.evaluations)

    @property
    def mandatory_failures(self) -> list[RuleResult]:
        return [r for r in self.evaluations if r.severity == "MANDATORY" and not r.passed]

    @property
    def warnings(self) -> list[RuleResult]:
        return [r for r in self.evaluations if r.severity == "WARNING" and not r.passed]


def compute_expected_gr8_idv(policy: Policy) -> float:
    dep_pct = gr8_depreciation_pct(float(policy.vehicle_age_years), _GR8_REF)
    return round(float(policy.ex_showroom_price_inr) * (1.0 - dep_pct / 100.0), 2)


def evaluate_rules(
    policy: Policy,
    payload: AmendmentPayload,
    docs_uploaded_count: int | None = None,
) -> RuleEngineOutput:
    """Evaluate mandatory rules and advisory warnings on a proposed amendment."""
    out = RuleEngineOutput()
    eff_docs = payload.docs_uploaded_count if docs_uploaded_count is None else docs_uploaded_count
    post_idv = (
        float(payload.proposed_idv_inr)
        if payload.proposed_idv_inr is not None
        else float(policy.current_idv_inr)
    )
    post_ncb = (
        int(payload.proposed_ncb_pct)
        if payload.proposed_ncb_pct is not None
        else int(policy.current_ncb_pct)
    )
    expected_idv = compute_expected_gr8_idv(policy)

    # 1. MANDATORY: Amendment effective date within valid policy period
    in_period = policy.policy_start_date <= payload.amendment_effective_date <= policy.policy_expiry_date
    out.evaluations.append(
        RuleResult(
            rule_code="RULE_POLICY_PERIOD",
            rule_name="Effective Date Within Policy Period",
            severity="MANDATORY",
            passed=in_period,
            message=(
                "Amendment effective date falls within policy period."
                if in_period
                else f"Effective date {payload.amendment_effective_date} is outside policy period ({policy.policy_start_date} to {policy.policy_expiry_date})."
            ),
            details={"policy_start": str(policy.policy_start_date), "policy_expiry": str(policy.policy_expiry_date)},
        )
    )

    # 2. MANDATORY: Valid GR-27 NCB slab
    ncb_valid = post_ncb in VALID_NCB_SLABS
    out.evaluations.append(
        RuleResult(
            rule_code="RULE_NCB_VALID_SLAB",
            rule_name="GR-27 Valid NCB Slab",
            severity="MANDATORY",
            passed=ncb_valid,
            message=(
                f"NCB {post_ncb}% conforms to GR-27 tariff slabs."
                if ncb_valid
                else f"Proposed NCB {post_ncb}% is invalid. Allowed GR-27 slabs: {list(VALID_NCB_SLABS)}."
            ),
            details={"proposed_ncb_pct": post_ncb, "valid_slabs": list(VALID_NCB_SLABS)},
        )
    )

    # 3. MANDATORY: TP-only policy conflict (cannot add OD add-ons or positive NCB without upgrading)
    tp_conflict = (
        policy.policy_type == "TP_ONLY"
        and payload.coverage_upgrade_flag == 0
        and (payload.addon_added_count > 0 or post_ncb > 0)
    )
    out.evaluations.append(
        RuleResult(
            rule_code="RULE_TP_ONLY_CONFLICT",
            rule_name="Third-Party Only Coverage Conflict",
            severity="MANDATORY",
            passed=not tp_conflict,
            message=(
                "No TP-only coverage conflict detected."
                if not tp_conflict
                else "OD add-ons or NCB cannot be applied to a TP_ONLY policy without upgrading to Comprehensive/OD cover."
            ),
        )
    )

    # 4. MANDATORY: IDV cannot be negative
    idv_non_neg = post_idv >= 0.0
    out.evaluations.append(
        RuleResult(
            rule_code="RULE_NEGATIVE_IDV",
            rule_name="Non-Negative IDV Check",
            severity="MANDATORY",
            passed=idv_non_neg,
            message="IDV value is structurally valid." if idv_non_neg else f"Proposed IDV ({post_idv}) cannot be negative.",
        )
    )

    # 5. MANDATORY: GR-17 OD ownership transfer requires transferor consent
    consent_ok = not (payload.ownership_transfer_flag == 1 and payload.transferor_consent_provided_flag == 0)
    out.evaluations.append(
        RuleResult(
            rule_code="RULE_OWNERSHIP_TRANSFER_CONSENT",
            rule_name="GR-17 Ownership Transfer Consent",
            severity="MANDATORY",
            passed=consent_ok,
            message=(
                "Transferor consent requirement satisfied."
                if consent_ok
                else "Ownership transfer (OD section under GR-17) requires explicit transferor consent and RC transfer documentation."
            ),
        )
    )

    # 6. MANDATORY: Positive NCB conflict with newly disclosed claim
    total_claims = int(policy.prior_claim_count) + int(payload.prior_claim_count_delta)
    ncb_claim_conflict = post_ncb > 0 and (payload.newly_disclosed_claim_flag == 1 or payload.prior_claim_count_delta > 0)
    out.evaluations.append(
        RuleResult(
            rule_code="RULE_NCB_CLAIM_CONFLICT",
            rule_name="GR-27 NCB vs Disclosed Claim Conflict",
            severity="MANDATORY",
            passed=not ncb_claim_conflict,
            message=(
                "No NCB vs disclosed claim conflict detected."
                if not ncb_claim_conflict
                else f"Policy cannot retain {post_ncb}% NCB when new/additional claims are disclosed (total claims: {total_claims}). NCB must be reset or verified for recovery."
            ),
            details={"post_ncb_pct": post_ncb, "total_claims": total_claims},
        )
    )

    # 7. WARNING: GR-17 14-day window exceeded
    gr17_ok = not (payload.ownership_transfer_flag == 1 and payload.gr17_transfer_delay_days > 14)
    out.evaluations.append(
        RuleResult(
            rule_code="RULE_GR17_TRANSFER_WINDOW",
            rule_name="GR-17 14-Day Notification Window",
            severity="WARNING",
            passed=gr17_ok,
            message=(
                "Ownership transfer notified within 14 days."
                if gr17_ok
                else f"Transfer delay ({payload.gr17_transfer_delay_days} days) exceeds the GR-17 14-day notification window."
            ),
        )
    )

    # 8. WARNING: IDV deviation outside ±15% of GR-8 expected value
    idv_band_ok = True
    if expected_idv > 0 and post_idv > 0:
        ratio = post_idv / expected_idv
        idv_band_ok = 0.85 <= ratio <= 1.15
    out.evaluations.append(
        RuleResult(
            rule_code="RULE_IDV_GR8_BAND",
            rule_name="GR-8 IDV Market Band (±15%)",
            severity="WARNING",
            passed=idv_band_ok,
            message=(
                "Proposed IDV is within ±15% of GR-8 depreciated baseline."
                if idv_band_ok
                else f"Proposed IDV ₹{post_idv:,.0f} deviates >15% from GR-8 baseline ₹{expected_idv:,.0f}."
            ),
            details={"proposed_idv_inr": post_idv, "expected_gr8_idv_inr": expected_idv},
        )
    )

    # 9. WARNING: Missing required supporting documents
    docs_ok = eff_docs >= payload.required_docs_count
    out.evaluations.append(
        RuleResult(
            rule_code="RULE_SUPPORTING_DOCS_GAP",
            rule_name="Supporting Document Completeness",
            severity="WARNING",
            passed=docs_ok,
            message=(
                "All required supporting PDF documents uploaded."
                if docs_ok
                else f"{eff_docs} of {payload.required_docs_count} required supporting PDFs uploaded."
            ),
        )
    )

    # 10. WARNING: Near-expiry coverage upgrade / IDV spike
    days_to_expiry = (policy.policy_expiry_date - payload.amendment_effective_date).days
    idv_change_pct = ((post_idv - policy.current_idv_inr) / policy.current_idv_inr) if policy.current_idv_inr > 0 else 0.0
    late_upgrade = days_to_expiry <= 45 and (payload.coverage_upgrade_flag == 1 or idv_change_pct > 0.12)
    out.evaluations.append(
        RuleResult(
            rule_code="RULE_LATE_COVERAGE_UPGRADE",
            rule_name="Near-Expiry Upgrade / IDV Increase",
            severity="WARNING",
            passed=not late_upgrade,
            message=(
                "No near-expiry upgrade/IDV spike detected."
                if not late_upgrade
                else f"Coverage upgrade or IDV increase ({idv_change_pct * 100:.1f}%) requested within {days_to_expiry} days of expiry."
            ),
        )
    )

    return out
