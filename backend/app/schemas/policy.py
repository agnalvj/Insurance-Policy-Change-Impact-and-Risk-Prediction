"""Policy CRUD and non-additive policy-level risk summary schemas."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PolicyCreate(BaseModel):
    policy_number: str = Field(min_length=4, max_length=64)
    vehicle_category: Literal["PRIVATE_CAR", "TWO_WHEELER"]
    make: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=80)
    variant: str = Field(default="Standard", max_length=80)
    segment: str = Field(default="Hatchback", max_length=60)
    fuel_type: str = Field(default="PETROL", max_length=30)
    cubic_capacity: int = Field(ge=0, le=6000)
    vehicle_age_years: float = Field(ge=0.0, le=25.0)
    registration_number: str = Field(default="MH-01-AB-1234", max_length=32)
    rto_city: str = Field(default="Mumbai", max_length=80)
    rto_state: str = Field(default="Maharashtra", max_length=80)
    rto_zone: Literal["ZONE_A", "ZONE_B"] = "ZONE_A"
    owner_name: str = Field(min_length=1, max_length=150)
    owner_age_years: int = Field(default=35, ge=18, le=95)
    policy_type: Literal["COMPREHENSIVE", "OD_ONLY", "TP_ONLY"]
    policy_start_date: date
    policy_expiry_date: date
    policy_tenure_years: int = Field(default=1, ge=1, le=5)
    ex_showroom_price_inr: float = Field(gt=0)
    current_idv_inr: float = Field(default=0.0, ge=0.0)
    current_ncb_pct: Literal[0, 20, 25, 35, 45, 50] = 0
    voluntary_deductible_inr: int = Field(default=0, ge=0)
    addon_count: int = Field(default=0, ge=0, le=10)
    prior_claim_count: int = Field(default=0, ge=0, le=20)
    claim_free_years: int = Field(default=0, ge=0, le=25)
    od_premium_inr: float = Field(default=0.0, ge=0.0)
    tp_premium_inr: float = Field(default=0.0, ge=0.0)
    total_premium_inr: float = Field(default=0.0, ge=0.0)
    data_provenance: Literal["public", "derived", "synthetic"] = "synthetic"


class PolicyUpdate(BaseModel):
    owner_name: str | None = None
    owner_age_years: int | None = Field(default=None, ge=18, le=95)
    rto_city: str | None = None
    rto_state: str | None = None
    rto_zone: Literal["ZONE_A", "ZONE_B"] | None = None
    registration_number: str | None = None
    voluntary_deductible_inr: int | None = Field(default=None, ge=0)
    addon_count: int | None = Field(default=None, ge=0, le=10)


class PolicyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    policy_number: str
    vehicle_category: str
    make: str
    model: str
    variant: str
    segment: str
    fuel_type: str
    cubic_capacity: int
    vehicle_age_years: float
    registration_number: str
    rto_city: str
    rto_state: str
    rto_zone: str
    owner_name: str
    owner_age_years: int
    policy_type: str
    policy_start_date: date
    policy_expiry_date: date
    policy_tenure_years: int
    ex_showroom_price_inr: float
    current_idv_inr: float
    current_ncb_pct: int
    voluntary_deductible_inr: int
    addon_count: int
    prior_claim_count: int
    claim_free_years: int
    od_premium_inr: float
    tp_premium_inr: float
    total_premium_inr: float
    data_provenance: str
    created_by: int
    created_at: datetime
    updated_at: datetime


class RiskTrendPoint(BaseModel):
    amendment_id: int
    amendment_code: str
    version_number: int
    amendment_category: str
    amendment_effective_date: date
    risk_probability: float
    risk_probability_pct: float
    risk_tier: str
    model_version: str


class PolicyRiskSummary(BaseModel):
    policy_id: int
    policy_number: str
    amendment_count: int
    noisy_or_risk_probability: float
    noisy_or_risk_pct: float
    max_amendment_risk_probability: float
    max_amendment_risk_pct: float
    latest_amendment_risk_probability: float | None
    policy_risk_tier: str
    aggregation_note: str
    trend: list[RiskTrendPoint]
