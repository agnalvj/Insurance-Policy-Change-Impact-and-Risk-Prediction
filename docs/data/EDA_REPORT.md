# Exploratory Data Analysis (EDA) Report — Agnal (Milestone 1)

> **Validity Disclaimer:** All policies, amendments, and outcomes analyzed below are **synthetic** records grounded in official Indian Motor Tariff/IRDAI/MoRTH reference schedules and documented assumptions. Metrics and distributions in this report verify pipeline realism and consistency only — they **do not** establish real-world predictive validity.

---

## 1. Dataset Dimensions & Structure

- **Generator Seed:** `42`
- **Reference Cutoff Date:** `2026-12-30`
- **Outcome Reporting Lag:** `90` days post policy expiry
- **Total Policies:** `4,800` (`480` isolated for unseen holdout templates)
- **Total Amendment Version Rows:** `10,103` (`9,109` unique amendments, `994` v2 resubmissions)
- **Mean Amendment Rows per Policy:** `2.10`
- **Data Provenance:** `synthetic` (`10,103` unified rows; reference tables in `datasets/external/` tagged `public`/`derived`)

## 2. Outcome Maturity & Censoring

- **Matured Outcomes (`observation_end_date <= 2026-12-30`):** `8,153` (80.7%)
  - `ADVERSE` (`1`): `2,329` (28.57% of matured)
  - `NO_ADVERSE` (`0`): `5,824` (71.43% of matured)
- **Censored / Incomplete (`PENDING`, target strictly `NULL`):** `1,950` (19.3%)
- **Late-Reported Adverse Outcomes (during 90-day post-expiry lag):** `319`

![Outcome Maturity Timeline](figures/outcome_maturity_timeline.png)

### Granular Outcome Flags (Matured Adverse Rows, Non-Mutually Exclusive)

| Outcome Type | Count | Share of Matured Adverse |
| --- | ---: | ---: |
| Claim Dispute (`claim_dispute_flag`) | 1,057 | 45.4% |
| Amendment Rejection / Reversal (`amendment_rejection_reversal_flag`) | 930 | 39.9% |
| Material Admin Inconsistency (`material_admin_inconsistency_flag`) | 894 | 38.4% |

![Granular Outcome Breakdown](figures/granular_outcome_breakdown.png)

## 3. Subgroup Adverse Rates (Matured Records)

### By Vehicle Category
| Vehicle Category | Matured Rows | Adverse Count | Adverse Rate |
| --- | ---: | ---: | ---: |
| `PRIVATE_CAR` | 3,635 | 1,089 | 29.96% |
| `TWO_WHEELER` | 4,518 | 1,240 | 27.45% |

### By Amendment Category
| Amendment Category | Matured Rows | Adverse Count | Adverse Rate |
| --- | ---: | ---: | ---: |
| `CLAIMS_RISK` | 1,642 | 584 | 35.57% |
| `COVERAGE_IDV` | 2,458 | 638 | 25.96% |
| `OWNERSHIP_USAGE` | 1,866 | 547 | 29.31% |
| `VEHICLE_INFO` | 2,187 | 560 | 25.61% |

### Main Scenario Pool vs Policy-Isolated Unseen Holdout Pool
| Pool | Unique Policies | Matured Rows | Adverse Count | Adverse Rate |
| --- | ---: | ---: | ---: | ---: |
| Main Scenario Pool | 3,499 | 7,305 | 2,016 | 27.60% |
| Unseen Holdout Templates | 395 | 848 | 313 | 36.91% |

![Adverse Rate by Subgroup](figures/adverse_rate_by_subgroup.png)

## 4. Indian Motor Insurance Realism Checks

### Total Annual Premium Distribution (INR, incl. 18% GST)
| Vehicle | Policy Type | Policies | P10 (INR) | Median (INR) | Mean (INR) | P90 (INR) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `PRIVATE_CAR` | `COMPREHENSIVE` | 1,609 | 12,426 | 25,051 | 28,244 | 48,406 |
| `PRIVATE_CAR` | `OD_ONLY` | 376 | 7,534 | 20,064 | 23,553 | 44,688 |
| `PRIVATE_CAR` | `TP_ONLY` | 175 | 4,031 | 4,031 | 4,356 | 4,031 |
| `TWO_WHEELER` | `COMPREHENSIVE` | 1,713 | 1,325 | 2,216 | 2,478 | 3,964 |
| `TWO_WHEELER` | `OD_ONLY` | 486 | 480 | 1,186 | 1,411 | 2,494 |
| `TWO_WHEELER` | `TP_ONLY` | 441 | 843 | 843 | 1,071 | 1,612 |

![IDV Depreciation by Age](figures/idv_depreciation_by_age.png)

## 5. Underwriter Review Outcome vs Downstream Adverse Outcome

Confirms that an underwriter rejecting an amendment is **not** conflated with `adverse_outcome = 1`:

| Underwriter Review Outcome | No Adverse (0) | Adverse (1) |
| --- | ---: | ---: |
| `APPROVED` | 4,015 | 1,449 |
| `INFO_REQUESTED_THEN_APPROVED` | 989 | 458 |
| `INFO_REQUESTED_THEN_REJECTED` | 255 | 162 |
| `REJECTED` | 565 | 260 |

## 6. Top Univariate Feature Associations (Anti-Shortcut Check)

Moderate Pearson correlations confirm multi-factor signal with realistic unobserved noise (zero trivial shortcut features with `|r| >= 0.70`):

| Feature | Pearson r with `adverse_outcome` |
| --- | ---: |
| `doc_completeness_ratio` | -0.2348 |
| `required_docs_count` | +0.2225 |
| `field_change_count` | +0.2112 |
| `newly_disclosed_claim_flag` | +0.1471 |
| `ncb_claim_conflict_indicator` | +0.1452 |
| `prior_claim_count_delta` | +0.1435 |
| `ownership_transfer_flag` | +0.0926 |
| `is_near_expiry_flag` | +0.0894 |
| `prior_amendment_count_on_policy` | +0.0872 |
| `transferor_consent_provided_flag` | -0.0866 |
| `docs_uploaded_count` | -0.0860 |
| `gr17_transfer_delay_days` | +0.0837 |
