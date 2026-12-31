# Datasets Directory — Agnal

This directory stores dataset artifacts across the **hybrid public + synthetic data strategy** for **Insurance Policy Change Impact and Risk Prediction – Agnal**.

> **Status (Milestone 0):** No datasets have been downloaded or generated yet. Data engineering begins in **Milestone 1**.

## Directory Layout

| Folder | Purpose | Committed to Git? |
| --- | --- | --- |
| `raw/` | Unmodified downloaded public datasets (e.g., Indian vehicle listings, motor insurance reference tables) with download metadata. | No (`.gitkeep` only) |
| `external/` | Reference lookup tables derived from official sources (e.g., Indian Motor Tariff GR-8 depreciation slabs, NCB slab schedules, RTO state/zone codes, IRDAI guidelines). | No (`.gitkeep` only) |
| `synthetic/` | Generated synthetic policy, amendment, version, and outcome records produced by reproducible scripts with fixed seeds. | No (`.gitkeep` only) |
| `processed/` | Cleaned, validated, feature-engineered, and split datasets prepared for ML training and evaluation. | No (`.gitkeep` only) |

## Source Hierarchy

Every data element and assumption must follow this priority order:

1. **Official sources:** IRDAI publications, Ministry of Road Transport and Highways (MoRTH) / Vahan references, Indian Motor Tariff (GR-8 depreciation, NCB rules), OEM vehicle specifications, and public insurer policy wording documents.
2. **Market sources:** Public Indian insurance quotes, used/new vehicle pricing datasets (Kaggle, Hugging Face), and public industry reports.
3. **Documented assumptions:** Explicitly recorded engineering assumptions used only where reliable public evidence is unavailable.

**Integrity rule:** Never fabricate sources or claim a dataset contains fields it does not have. If public Indian datasets lack historical policy amendments linked to adverse outcomes, that limitation must be explicitly documented in `docs/data/` and `PROJECT_DOCUMENTATION.md`.

## Record-Level Provenance

Every record persisted in unified datasets must carry an explicit `data_provenance` tag:

- `public` — Directly sourced from a verifiable public dataset or official publication.
- `derived` — Computed deterministically from `public` records and/or documented regulatory schedules (e.g., depreciated IDV, vehicle age at amendment).
- `synthetic` — Generated via documented statistical distributions and scenario templates (e.g., amendment events, policy-amendment histories, simulated adverse outcomes).

## Realism & Outcome Caveat

- Synthetic data must enforce internal Indian motor-insurance consistency (IDV vs. vehicle price/age depreciation, OD/TP/comprehensive coverage logic, NCB vs. claim history, amendment dates inside valid policy periods).
- Synthetic adverse outcomes are **not** real-world ground truth. Metrics evaluated on synthetic outcomes **must not** be presented as proof of production predictive validity.
