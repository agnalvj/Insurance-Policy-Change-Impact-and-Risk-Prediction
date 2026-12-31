# Data Sources, Limitations & Synthetic Assumptions — Agnal (Milestone 1)

**Project:** Insurance Policy Change Impact and Risk Prediction – Agnal  
**Purpose:** Maintain complete transparency and auditability over every public source, regulatory schedule, limitation, and synthetic-data assumption used in Milestone 1.

> **Critical Validity Disclaimer:** Performance on synthetic adverse outcomes **does not** establish real-world predictive validity. Synthetic data is used strictly to ground domain realism, test leakage-free ML pipelines, verify subgroup monitoring, and support full-stack MVP development.

---

## 1. Source Hierarchy

1. **Tier 1 — Official Regulatory & Tariff Sources:** IRDAI, Ministry of Road Transport and Highways (MoRTH), India Motor Tariff (IMT General Regulations GR-8, GR-17, GR-27), General Insurance Council, and insurer policy wording frameworks.
2. **Tier 2 — Public Market & Open Datasets:** Kaggle and Hugging Face datasets covering Indian vehicle pricing, specifications, static motor policies, and industry aggregate premiums.
3. **Tier 3 — Documented Engineering Assumptions:** Used explicitly where official or public data is unavailable (e.g., post-5-year IDV depreciation, amendment event frequencies, latent outcome log-odds parameters).

---

## 2. Tier 1 — Official Regulatory Baselines Used

All Tier 1 schedules are stored in version-controlled JSON files under `backend/ml/data/reference/` and exported to `datasets/external/` during generation:

| Schedule / Rule | Official Basis | Exact Values Encoded | Reference File | Provenance |
| --- | --- | --- | --- | --- |
| **IDV Depreciation (GR-8)** | India Motor Tariff GR-8 (Private Cars & Two-Wheelers) | `<=6m`: 5%, `6m–1y`: 15%, `1–2y`: 20%, `2–3y`: 30%, `3–4y`: 40%, `4–5y`: 50% | `gr8_idv_depreciation.json` | `public` |
| **IDV Depreciation (>5 years)** | GR-8 states mutual agreement; modeled with smooth assumption curve | `5–6y`: 55%, `6–7y`: 60%, `7–8y`: 65%, `8–10y`: 70%, `>10y`: 75% | `gr8_idv_depreciation.json` | `derived` |
| **No Claim Bonus (GR-27)** | India Motor Tariff GR-27 (OD component only; belongs to owner; 90-day renewal window) | `0%`, `20%` (1 yr), `25%` (2 yr), `35%` (3 yr), `45%` (4 yr), `50%` (5+ yr cap) | `gr27_ncb_slabs.json` | `public` |
| **Ownership Transfer (GR-17)** | India Motor Tariff GR-17 / Motor Vehicles Act Sec. 157 | TP deemed transferred (apply within **14 days**); OD does **not** transfer automatically — requires consent & NCB adjustment | Modeled in scenarios & features | `public` |
| **1-Year Base TP Premiums** | MoRTH / IRDAI notifications (uniform across Zone A & B; +18% GST) | Cars: `<=1000cc` ₹2,094, `1000–1500cc` ₹3,416, `>1500cc` ₹7,897; Two-Wheelers: `<=75cc` ₹538, `75–150cc` ₹714, `150–350cc` ₹1,366, `>350cc` ₹2,804 | `morth_tp_rates.json` | `public` |
| **Geographical Zones** | India Motor Tariff Zoning | **Zone A (8 Metros):** Ahmedabad, Bengaluru, Chennai, Hyderabad, Kolkata, Mumbai, New Delhi (NCR), Pune. **Zone B:** Rest of India | `rto_zones.json` | `public` |
| **Voluntary Deductible Slabs** | India Motor Tariff structure (OD only) | Cars: ₹0 / ₹2,500 / ₹5,000 / ₹7,500 / ₹15,000; Two-Wheelers: ₹0 / ₹500 / ₹750 / ₹1,000 / ₹1,500 / ₹3,000 | `morth_tp_rates.json` | `public` / `derived` (upper TW caps) |

---

## 3. Tier 2 — Public Datasets Investigated & Documented Limitations

**Core Finding:** No publicly available Indian motor-insurance dataset provides **historical mid-term policy amendments (endorsements) linked to verified downstream adverse outcomes** (claim disputes, amendment reversals, or material administrative inconsistencies over a matured observation window).

| Platform | Dataset | Contents Observed | Why Insufficient Alone |
| --- | --- | --- | --- |
| Kaggle | **Car Insurance Claim Prediction** | Indian car policy attributes, tenure, vehicle age, city population density, binary claim indicator | Static policy snapshot; **no** mid-term amendments, versions, or amendment-attributable adverse outcomes |
| Kaggle | **Motor Insurance Dataset (Dineth De Zoysa)** | Cars & bikes, insurance type, make/model, year, sum insured, policy premium | No amendment lifecycle, version history, or outcome observation window |
| Kaggle | **Motor Insurance Premium Data India (2016–2023)** | Year-wise Gross Direct Premium (OD & TP) aggregates | Macro aggregate data only — no policy-level records |
| Kaggle | **Indian Car Market Dataset / Indian Used Car Dataset** | Ex-showroom/resale prices (INR), fuel type, CC, OEM models | Vehicle pricing/spec reference only; no insurance endorsements |
| Kaggle | **Indian Bike Sales Dataset / BikeDekho Features** | Hero, Bajaj, TVS, Royal Enfield, Honda specs & pricing | Vehicle catalog only; no policy amendment events |
| Hugging Face | **`shambhuraje/Indian-Motorcycle-Pricing-and-Buyer-Behavior`** | Indian motorcycle pricing & buyer behavior tabular data | No insurance policy/amendment records |
| Hugging Face | **`Turtlemint-India/motor-insurance-embeddings`** | Insurance domain text embeddings | NLP embeddings, not tabular amendment-to-outcome ground truth |

> **Catalog note:** `backend/ml/data/reference/indian_vehicle_catalog.csv` encodes 44 representative Indian private cars (22) and two-wheelers (22) with approximate ex-showroom prices in INR, cubic capacity, fuel types, and relative market weights. It is explicitly tagged `data_provenance = derived` (market-representative reference catalog, not claimed as a verbatim OEM price feed).

---

## 4. Tier 3 — Documented Synthetic-Data Assumptions

| Area | Assumption | Rationale |
| --- | --- | --- |
| **Vehicle Mix** | 55% Two-Wheelers, 45% Private Cars | Reflects higher two-wheeler volume in India while retaining strong private-car coverage for subgroup ML evaluation |
| **Policy Type Mix** | Cars: 74% Comprehensive, 18% OD-Only, 8% TP-Only; Two-Wheelers: 66% Comprehensive, 16% OD-Only, 18% TP-Only | Reflects higher TP-only share among older two-wheelers in India |
| **Zone A OD Multiplier** | `1.12` (12% higher OD rate than Zone B) | Grounded in market guidance of ~10–15% higher metro OD rates due to traffic density & claim frequency |
| **Base OD Rates (% of IDV)** | Cars: 2.95%–3.45% by CC; Two-Wheelers: 1.75%–2.25% by CC; mild age loading (`+2.5%/yr` capped) + `±5%` insurer jitter | Produces realistic Indian annual comprehensive/OD premiums without flat identical values |
| **EV TP Mapping** | Nexon EV → 1,200cc car bracket; Ather 450X → 125cc TW bracket | Simplified MVP assumption; real-world IRDAI EV TP uses kW brackets |
| **Policy Date Range & Cutoff** | Start dates `2023-01-01` to `2026-09-30` (365-day policies); cutoff `2026-12-30`; lag `90` days | Produces ~80% matured outcomes and ~20% genuinely `PENDING` censored records |
| **Amendment Multiplicity** | 1 (42%), 2 (34%), 3 (17%), 4 (7%) per policy; ~11% get a `v2` resubmission | Exercises policy-level grouping (no leakage across splits) and versioning history |
| **Category Mix** | Vehicle Info 27%, Coverage/IDV 30%, Ownership/Usage 23%, Claims/Risk 20% | Realistic endorsement mix with sufficient samples in every category |
| **Held-Out Scenario Isolation** | 10% of policies (`~480` policies) isolated exclusively to holdout pool with 4 unseen templates + 40% routine baselines | Zero `policy_id` overlap between main and unseen-template pools for out-of-distribution testing in Milestone 2 |
| **Latent Outcome Model** | Additive log-odds + non-linear interactions (`near_expiry × missing_docs`, `GR-17 delay`, `NCB/claim conflict`) + Gaussian unobserved noise (`σ = 1.05`) | Prevents artificial trivial separability; ensures realistic uncertainty and overlap |
| **Granular Outcomes** | Three separate Bernoulli flags (`claim_dispute_flag`, `amendment_rejection_reversal_flag`, `material_admin_inconsistency_flag`); `adverse_outcome = OR(all 3)` | Preserves distinct outcome types while training one unified binary model |
| **Underwriter Review vs Outcome** | Generated via separate noisy probabilities (`underwriter_review_outcome`) | Prevents conflating underwriter rejections with downstream adverse outcomes |
| **Late-Reported Disputes** | ~14% of matured adverse outcomes recorded inside the 90-day post-expiry lag window | Explicitly tests lag-window maturity tracking |

---

## 5. Held-Out Unseen Synthetic Scenario Templates

These four scenario templates are **never** used in the main pool and share **zero `policy_id`s** with the main pool:

1. `SCN_HOLDOUT_01_VEH_DUAL_RETROFIT` — Simultaneous vehicle spec change + fuel/retrofit kit + partial zone shift.
2. `SCN_HOLDOUT_02_COV_BUNDLE_SHIFT` — Bundled IDV change + coverage upgrade/downgrade + deductible shift + add-on change.
3. `SCN_HOLDOUT_03_OWN_INTERSTATE_DELAYED` — Interstate ownership transfer with GR-17 delay, zone/state change, and usage shift.
4. `SCN_HOLDOUT_04_CLM_LATE_COMPOUND` — Late newly disclosed claim + prior claim delta + attempted NCB retention + usage shift.

---

## 6. Provenance Tagging Summary

- `public`: GR-8 (<=5y), GR-27 NCB slabs, GR-17 rule, MoRTH 1-year TP rates, Zone A/B city list.
- `derived`: Post-5-year IDV depreciation assumption, Zone A OD multiplier, upper two-wheeler voluntary deductible caps, `indian_vehicle_catalog.csv`.
- `synthetic`: All generated policy rows, amendment rows, outcome rows, and unified dataset rows.
