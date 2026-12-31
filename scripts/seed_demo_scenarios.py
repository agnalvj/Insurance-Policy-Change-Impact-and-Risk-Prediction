"""Idempotent end-to-end demo scenario seeder for Agnal (Milestone 5).

Creates the 3 demo role accounts, default active thresholds, synced ML registry,
and 4 realistic Indian motor-insurance demo policies + amendments scored by the
REAL active XGBoost v1.0.0 model + SHAP explainer + deterministic rules engine.
"""

from __future__ import annotations

import json
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import get_settings
from backend.app.core.database import Base, SessionLocal, engine
from backend.app.core.seed_demo_users import seed_database
from backend.app.models.entities import (
    Amendment,
    AmendmentVersion,
    OutcomeRecord,
    Policy,
    UnderwriterReview,
    User,
)
from backend.app.schemas.amendment import AmendmentPayload
from backend.app.services.amendment_service import (
    create_amendment,
    create_amendment_version,
)
from backend.app.services.audit_service import record_audit


def _get_or_create_policy(db: Session, spec: dict, actor: User) -> tuple[Policy, bool]:
    existing = db.execute(
        select(Policy).where(Policy.policy_number == spec["policy_number"])
    ).scalar_one_or_none()
    if existing is not None:
        return existing, False
    pol = Policy(**spec, created_by=actor.id)
    db.add(pol)
    db.flush()
    record_audit(
        db,
        action="POLICY_CREATED",
        entity_type="policy",
        entity_id=pol.id,
        actor=actor,
        after_state={"policy_number": pol.policy_number, "vehicle_category": pol.vehicle_category, "demo_seed": True},
    )
    db.commit()
    db.refresh(pol)
    return pol, True


def seed_demo_scenarios(db: Session) -> dict:
    """Seed 3 demo accounts, thresholds, ML registry, and 4 Indian motor scenarios."""
    base_seed = seed_database(db)
    settings = get_settings()

    pa = db.execute(select(User).where(User.email == settings.DEMO_POLICY_ADMIN_EMAIL.lower())).scalar_one()
    uw = db.execute(select(User).where(User.email == settings.DEMO_UNDERWRITER_EMAIL.lower())).scalar_one()

    scenarios_summary = []

    # Scenario A: Private Car — Routine Vehicle Info Update (Low/Clean -> no auto-approval)
    pol_a, created_a = _get_or_create_policy(
        db,
        {
            "policy_number": "POL-DEMO-CAR-01",
            "vehicle_category": "PRIVATE_CAR",
            "make": "Maruti Suzuki",
            "model": "Swift",
            "variant": "ZXi",
            "segment": "Hatchback",
            "fuel_type": "PETROL",
            "cubic_capacity": 1197,
            "vehicle_age_years": 2.4,
            "registration_number": "MH-01-DE-4510",
            "rto_city": "Mumbai",
            "rto_state": "Maharashtra",
            "rto_zone": "ZONE_A",
            "owner_name": "Kavita Menon",
            "owner_age_years": 36,
            "policy_type": "COMPREHENSIVE",
            "policy_start_date": date(2025, 4, 1),
            "policy_expiry_date": date(2026, 3, 31),
            "policy_tenure_years": 1,
            "ex_showroom_price_inr": 830000.0,
            "current_idv_inr": 581000.0,
            "current_ncb_pct": 25,
            "voluntary_deductible_inr": 0,
            "addon_count": 1,
            "prior_claim_count": 0,
            "claim_free_years": 2,
            "od_premium_inr": 14650.0,
            "tp_premium_inr": 3416.0,
            "total_premium_inr": 21317.88,
            "data_provenance": "synthetic",
        },
        pa,
    )
    if created_a:
        amd_a = create_amendment(
            db,
            policy=pol_a,
            payload=AmendmentPayload(
                amendment_category="VEHICLE_INFO",
                amendment_subtype="REG_DETAIL_UPDATE",
                amendment_effective_date=date(2025, 6, 15),
                field_change_count=1,
                required_docs_count=1,
                docs_uploaded_count=1,
                amendment_submission_channel="BRANCH_OPS",
                notes="Routine registration spelling correction with RC copy attached.",
            ),
            change_summary="Routine RC spelling correction",
            actor=pa,
        )
        scenarios_summary.append({
            "scenario": "A_ROUTINE_CLEAN",
            "policy_number": pol_a.policy_number,
            "amendment_code": amd_a.amendment_code,
            "workflow_status": amd_a.workflow_status,
            "risk_tier": amd_a.latest_risk_tier,
            "risk_probability_pct": round((amd_a.latest_risk_probability or 0) * 100, 2),
        })

    # Scenario B: Private Car — Mandatory NCB/Claim Rule Block (v1) -> Corrected Resubmission (v2) -> Approved
    pol_b, created_b = _get_or_create_policy(
        db,
        {
            "policy_number": "POL-DEMO-CAR-02",
            "vehicle_category": "PRIVATE_CAR",
            "make": "Hyundai",
            "model": "Creta",
            "variant": "SX",
            "segment": "Mid SUV",
            "fuel_type": "PETROL",
            "cubic_capacity": 1497,
            "vehicle_age_years": 3.1,
            "registration_number": "KA-01-MJ-7782",
            "rto_city": "Bengaluru",
            "rto_state": "Karnataka",
            "rto_zone": "ZONE_A",
            "owner_name": "Arjun Reddy",
            "owner_age_years": 41,
            "policy_type": "COMPREHENSIVE",
            "policy_start_date": date(2025, 2, 1),
            "policy_expiry_date": date(2026, 1, 31),
            "policy_tenure_years": 1,
            "ex_showroom_price_inr": 1527000.0,
            "current_idv_inr": 916200.0,
            "current_ncb_pct": 25,
            "voluntary_deductible_inr": 2500,
            "addon_count": 2,
            "prior_claim_count": 0,
            "claim_free_years": 2,
            "od_premium_inr": 24800.0,
            "tp_premium_inr": 3416.0,
            "total_premium_inr": 33294.88,
            "data_provenance": "synthetic",
        },
        pa,
    )
    if created_b:
        p_v1 = AmendmentPayload(
            amendment_category="CLAIMS_RISK",
            amendment_subtype="NEWLY_DISCLOSED_CLAIM",
            amendment_effective_date=date(2025, 9, 10),
            proposed_ncb_pct=25,
            newly_disclosed_claim_flag=1,
            prior_claim_count_delta=1,
            field_change_count=3,
            required_docs_count=2,
            docs_uploaded_count=0,
            amendment_submission_channel="BROKER_PORTAL",
            notes="Newly disclosed previous-insurer OD claim; NCB mistakenly left at 25%.",
        )
        amd_b = create_amendment(
            db,
            policy=pol_b,
            payload=p_v1,
            change_summary="Late claim disclosure (blocked by GR-27 NCB conflict)",
            actor=pa,
        )
        v1_status = amd_b.workflow_status
        p_v2 = p_v1.model_copy(update={"proposed_ncb_pct": 0, "docs_uploaded_count": 2})
        ver_2 = create_amendment_version(
            db,
            amendment=amd_b,
            policy=pol_b,
            payload=p_v2,
            change_summary="Reset NCB to 0% per GR-27 and uploaded previous claim settlement letters",
            actor=pa,
        )
        amd_b.workflow_status = "APPROVED"
        amd_b.assigned_underwriter_id = uw.id
        db.add(
            UnderwriterReview(
                amendment_id=amd_b.id,
                amendment_version_id=ver_2.id,
                decision="APPROVED",
                comments="Verified NCB reset to 0% and manual inspection of claim settlement PDFs.",
                reviewer_id=uw.id,
            )
        )
        record_audit(
            db,
            action="UNDERWRITER_REVIEW_APPROVED",
            entity_type="amendment",
            entity_id=amd_b.id,
            actor=uw,
            before_state={"workflow_status": ver_2.workflow_status_at_submission},
            after_state={"workflow_status": "APPROVED", "version_number": 2},
        )
        db.commit()
        scenarios_summary.append({
            "scenario": "B_BLOCKED_V1_RESUBMIT_V2_APPROVED",
            "policy_number": pol_b.policy_number,
            "amendment_code": amd_b.amendment_code,
            "v1_workflow_status": v1_status,
            "v2_workflow_status": ver_2.workflow_status_at_submission,
            "final_status": amd_b.workflow_status,
            "risk_tier": amd_b.latest_risk_tier,
            "risk_probability_pct": round((amd_b.latest_risk_probability or 0) * 100, 2),
        })

    # Scenario C: Two-Wheeler — GR-17 Delayed Ownership Transfer + Zone Shift + Missing Docs Near Expiry
    pol_c, created_c = _get_or_create_policy(
        db,
        {
            "policy_number": "POL-DEMO-TW-01",
            "vehicle_category": "TWO_WHEELER",
            "make": "Royal Enfield",
            "model": "Classic 350",
            "variant": "Halcyon",
            "segment": "Cruiser",
            "fuel_type": "PETROL",
            "cubic_capacity": 349,
            "vehicle_age_years": 2.8,
            "registration_number": "MH-12-RK-2291",
            "rto_city": "Pune",
            "rto_state": "Maharashtra",
            "rto_zone": "ZONE_A",
            "owner_name": "Siddharth Joshi",
            "owner_age_years": 29,
            "policy_type": "COMPREHENSIVE",
            "policy_start_date": date(2025, 1, 15),
            "policy_expiry_date": date(2026, 1, 14),
            "policy_tenure_years": 1,
            "ex_showroom_price_inr": 195000.0,
            "current_idv_inr": 136500.0,
            "current_ncb_pct": 20,
            "voluntary_deductible_inr": 0,
            "addon_count": 1,
            "prior_claim_count": 0,
            "claim_free_years": 1,
            "od_premium_inr": 2580.0,
            "tp_premium_inr": 1366.0,
            "total_premium_inr": 4656.28,
            "data_provenance": "synthetic",
        },
        pa,
    )
    if created_c:
        amd_c = create_amendment(
            db,
            policy=pol_c,
            payload=AmendmentPayload(
                amendment_category="OWNERSHIP_USAGE",
                amendment_subtype="OWNERSHIP_TRANSFER",
                amendment_effective_date=date(2025, 12, 22),
                ownership_transfer_flag=1,
                gr17_transfer_delay_days=28,
                transferor_consent_provided_flag=1,
                rto_zone_changed_flag=1,
                rto_state_changed_flag=1,
                field_change_count=4,
                required_docs_count=3,
                docs_uploaded_count=0,
                amendment_submission_channel="BROKER_PORTAL",
                notes="Interstate ownership transfer reported 28 days after sale; near expiry, pending docs.",
            ),
            change_summary="Delayed interstate ownership transfer near expiry",
            actor=pa,
        )
        scenarios_summary.append({
            "scenario": "C_HIGH_RISK_GR17_DELAYED",
            "policy_number": pol_c.policy_number,
            "amendment_code": amd_c.amendment_code,
            "workflow_status": amd_c.workflow_status,
            "risk_tier": amd_c.latest_risk_tier,
            "risk_probability_pct": round((amd_c.latest_risk_probability or 0) * 100, 2),
        })

    # Scenario D: Two-Wheeler — Multi-Amendment Policy (Noisy-OR Trend) + Late-Reported Matured Outcome
    pol_d, created_d = _get_or_create_policy(
        db,
        {
            "policy_number": "POL-DEMO-TW-02",
            "vehicle_category": "TWO_WHEELER",
            "make": "Honda",
            "model": "Activa 6G",
            "variant": "DLX",
            "segment": "Scooter",
            "fuel_type": "PETROL",
            "cubic_capacity": 110,
            "vehicle_age_years": 3.5,
            "registration_number": "KL-07-CT-8834",
            "rto_city": "Kochi",
            "rto_state": "Kerala",
            "rto_zone": "ZONE_B",
            "owner_name": "Lakshmi Pillai",
            "owner_age_years": 32,
            "policy_type": "COMPREHENSIVE",
            "policy_start_date": date(2024, 1, 1),
            "policy_expiry_date": date(2024, 12, 31),
            "policy_tenure_years": 1,
            "ex_showroom_price_inr": 80500.0,
            "current_idv_inr": 48300.0,
            "current_ncb_pct": 25,
            "voluntary_deductible_inr": 500,
            "addon_count": 1,
            "prior_claim_count": 0,
            "claim_free_years": 2,
            "od_premium_inr": 760.0,
            "tp_premium_inr": 714.0,
            "total_premium_inr": 1739.32,
            "data_provenance": "synthetic",
        },
        pa,
    )
    if created_d:
        amd_d1 = create_amendment(
            db,
            policy=pol_d,
            payload=AmendmentPayload(
                amendment_category="VEHICLE_INFO",
                amendment_subtype="RTO_CORRECTION",
                amendment_effective_date=date(2024, 4, 12),
                rto_zone_changed_flag=0,
                field_change_count=2,
                required_docs_count=2,
                docs_uploaded_count=2,
                amendment_submission_channel="DIRECT_WEB",
            ),
            change_summary="RTO address correction",
            actor=pa,
        )
        amd_d2 = create_amendment(
            db,
            policy=pol_d,
            payload=AmendmentPayload(
                amendment_category="COVERAGE_IDV",
                amendment_subtype="IDV_UPWARD_REVISION",
                amendment_effective_date=date(2024, 10, 18),
                proposed_idv_inr=59500.0,
                coverage_upgrade_flag=1,
                addon_added_count=1,
                field_change_count=3,
                required_docs_count=2,
                docs_uploaded_count=1,
                amendment_submission_channel="BROKER_PORTAL",
            ),
            change_summary="Late upward IDV revision (+23%) with 1/2 docs",
            actor=pa,
        )
        # Record a matured late-reported claim dispute during the 90-day post-expiry lag
        out_rec = db.execute(
            select(OutcomeRecord).where(OutcomeRecord.amendment_id == amd_d2.id)
        ).scalar_one()
        out_rec.outcome_status = "ADVERSE"
        out_rec.adverse_outcome = 1
        out_rec.claim_dispute_flag = 1
        out_rec.amendment_rejection_reversal_flag = 0
        out_rec.material_admin_inconsistency_flag = 0
        out_rec.is_late_reported = True
        out_rec.outcome_recorded_date = pol_d.policy_expiry_date + timedelta(days=34)
        out_rec.notes = "Late-reported IDV dispute filed 34 days post policy expiry (within 90-day lag)."
        out_rec.recorded_by = uw.id
        record_audit(
            db,
            action="OUTCOME_RECORD_UPDATED",
            entity_type="outcome_record",
            entity_id=out_rec.id,
            actor=uw,
            after_state={"outcome_status": "ADVERSE", "is_late_reported": True, "claim_dispute_flag": 1},
        )
        db.commit()
        scenarios_summary.append({
            "scenario": "D_MULTI_AMEND_NOISY_OR_AND_LATE_OUTCOME",
            "policy_number": pol_d.policy_number,
            "amendment_codes": [amd_d1.amendment_code, amd_d2.amendment_code],
            "latest_risk_tier": amd_d2.latest_risk_tier,
            "latest_risk_probability_pct": round((amd_d2.latest_risk_probability or 0) * 100, 2),
        })

    # Ensure counts stay accurate even if re-run idempotently
    total_policies = len(db.execute(select(Policy)).scalars().all())
    total_amendments = len(db.execute(select(Amendment)).scalars().all())
    total_versions = len(db.execute(select(AmendmentVersion)).scalars().all())
    return {
        "base_seed": base_seed,
        "newly_seeded_scenarios": scenarios_summary,
        "totals": {
            "policies": total_policies,
            "amendments": total_amendments,
            "amendment_versions": total_versions,
        },
    }


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        result = seed_demo_scenarios(db)
        print(json.dumps(result, indent=2))
    finally:
        db.close()


if __name__ == "__main__":
    main()
