export type UserRole = 'POLICY_ADMIN' | 'UNDERWRITER' | 'AUDITOR_MANAGER';
export type VehicleCategory = 'PRIVATE_CAR' | 'TWO_WHEELER';
export type PolicyType = 'COMPREHENSIVE' | 'OD_ONLY' | 'TP_ONLY';
export type AmendmentCategory =
  | 'VEHICLE_INFO'
  | 'COVERAGE_IDV'
  | 'OWNERSHIP_USAGE'
  | 'CLAIMS_RISK';
export type SubmissionChannel =
  | 'BRANCH_OPS'
  | 'BROKER_PORTAL'
  | 'DIRECT_WEB'
  | 'CALL_CENTER';
export type RiskTier = 'LOW' | 'MEDIUM' | 'HIGH';
export type OutcomeStatus = 'PENDING' | 'ADVERSE' | 'NO_ADVERSE';

export interface UserRead {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_minutes: number;
}

export interface MessageResponse {
  message: string;
  dev_reset_token?: string | null;
}

export interface PolicyCreate {
  policy_number: string;
  vehicle_category: VehicleCategory;
  make: string;
  model: string;
  variant: string;
  segment: string;
  fuel_type: string;
  cubic_capacity: number;
  vehicle_age_years: number;
  registration_number: string;
  rto_city: string;
  rto_state: string;
  rto_zone: 'ZONE_A' | 'ZONE_B';
  owner_name: string;
  owner_age_years: number;
  policy_type: PolicyType;
  policy_start_date: string;
  policy_expiry_date: string;
  policy_tenure_years: number;
  ex_showroom_price_inr: number;
  current_idv_inr: number;
  current_ncb_pct: 0 | 20 | 25 | 35 | 45 | 50;
  voluntary_deductible_inr: number;
  addon_count: number;
  prior_claim_count: number;
  claim_free_years: number;
  od_premium_inr: number;
  tp_premium_inr: number;
  total_premium_inr: number;
  data_provenance?: 'public' | 'derived' | 'synthetic';
}

export interface PolicyRead extends PolicyCreate {
  id: number;
  data_provenance: 'public' | 'derived' | 'synthetic';
  created_by: number;
  created_at: string;
  updated_at: string;
}

export interface RiskTrendPoint {
  amendment_id: number;
  amendment_code: string;
  version_number: number;
  amendment_category: AmendmentCategory;
  amendment_effective_date: string;
  risk_probability: number;
  risk_probability_pct: number;
  risk_tier: RiskTier;
  model_version: string;
}

export interface PolicyRiskSummary {
  policy_id: number;
  policy_number: string;
  amendment_count: number;
  noisy_or_risk_probability: number;
  noisy_or_risk_pct: number;
  max_amendment_risk_probability: number;
  max_amendment_risk_pct: number;
  latest_amendment_risk_probability: number | null;
  policy_risk_tier: RiskTier;
  aggregation_note: string;
  trend: RiskTrendPoint[];
}

export interface AmendmentPayload {
  amendment_category: AmendmentCategory;
  amendment_subtype: string;
  amendment_effective_date: string;
  proposed_idv_inr?: number | null;
  proposed_ncb_pct?: number | null;
  deductible_change_inr: number;
  addon_added_count: number;
  addon_removed_count: number;
  coverage_upgrade_flag: number;
  coverage_downgrade_flag: number;
  ownership_transfer_flag: number;
  gr17_transfer_delay_days: number;
  transferor_consent_provided_flag: number;
  rto_zone_changed_flag: number;
  rto_state_changed_flag: number;
  vehicle_spec_changed_flag: number;
  fuel_or_retrofit_changed_flag: number;
  usage_personal_risk_shift_flag: number;
  newly_disclosed_claim_flag: number;
  prior_claim_count_delta: number;
  field_change_count: number;
  required_docs_count: number;
  docs_uploaded_count: number;
  amendment_submission_channel: SubmissionChannel;
  notes?: string | null;
}

export interface ShapFactor {
  feature: string;
  display_name: string;
  shap_value: number;
  direction: string;
}

export interface RecommendedAction {
  action_code: string;
  priority: string;
  title: string;
  rationale: string;
}

export interface RuleEvaluationRead {
  rule_code: string;
  rule_name: string;
  severity: 'MANDATORY' | 'WARNING';
  passed: boolean;
  message: string;
  details?: Record<string, unknown> | null;
}

export interface RiskAssessmentRead {
  assessment_stage: 'PRELIMINARY' | 'FINAL';
  risk_probability: number;
  risk_probability_pct: number;
  risk_tier: RiskTier;
  risk_increasing_factors: ShapFactor[];
  risk_decreasing_factors: ShapFactor[];
  explanation_disclaimer: string;
  recommendations: RecommendedAction[];
  thresholds_used: { low_max: number; medium_max: number };
  model_version: string;
  predicted_at: string;
}

export interface PreliminaryAssessResponse {
  assessment: RiskAssessmentRead;
  rule_evaluations: RuleEvaluationRead[];
  has_mandatory_failure: boolean;
  projected_workflow_status: string;
}

export interface AmendmentVersionRead {
  id: number;
  amendment_id: number;
  version_number: number;
  amendment_effective_date: string;
  payload_snapshot: Record<string, unknown>;
  change_summary: string | null;
  workflow_status_at_submission: string;
  submitted_by: number;
  created_at: string;
  rule_evaluations: RuleEvaluationRead[];
  risk_assessments: RiskAssessmentRead[];
}

export interface AmendmentSummaryRead {
  id: number;
  amendment_code: string;
  policy_id: number;
  amendment_category: AmendmentCategory;
  amendment_subtype: string;
  current_version_number: number;
  workflow_status: string;
  latest_risk_tier: RiskTier | null;
  latest_risk_probability: number | null;
  has_mandatory_failure: boolean;
  assigned_underwriter_id: number | null;
  created_by: number;
  created_at: string;
  updated_at: string;
}

export interface AmendmentDetailRead extends AmendmentSummaryRead {
  versions: AmendmentVersionRead[];
}

export interface FieldDiff {
  field: string;
  from_value: unknown;
  to_value: unknown;
}

export interface VersionCompareResponse {
  amendment_id: number;
  from_version: number;
  to_version: number;
  payload_diffs: FieldDiff[];
  from_risk_probability_pct: number | null;
  to_risk_probability_pct: number | null;
  from_risk_tier: RiskTier | null;
  to_risk_tier: RiskTier | null;
  from_model_version: string | null;
  to_model_version: string | null;
  from_mandatory_failures: number;
  to_mandatory_failures: number;
}

export interface OcrExtractedField {
  value: unknown;
  confidence: number;
  page: number;
  method: string;
  snippet: string;
}

export interface OcrDiscrepancy {
  code: string;
  severity: 'WARNING' | 'INFO' | string;
  field: string;
  extracted_value: unknown;
  expected_value: unknown;
  message: string;
}

export interface DocumentOcrRead {
  id: number;
  document_id: number;
  run_number: number;
  status: 'QUEUED' | 'PROCESSING' | 'COMPLETED' | 'FAILED' | string;
  engine_name: string;
  engine_version: string | null;
  extraction_mode: 'PENDING' | 'NATIVE_TEXT' | 'TESSERACT_OCR' | 'HYBRID' | 'FAILED' | string;
  page_count: number;
  pages_processed: number;
  ocr_pages_count: number;
  overall_confidence: number | null;
  raw_text: string | null;
  extracted_fields: Record<string, OcrExtractedField>;
  discrepancies: OcrDiscrepancy[];
  error_message: string | null;
  verification_status: 'UNVERIFIED' | 'VERIFIED' | 'FLAGGED_MISMATCH' | string;
  verified_by: number | null;
  verified_at: string | null;
  verification_notes: string | null;
  created_by: number | null;
  created_at: string;
  completed_at: string | null;
}

export interface DocumentRead {
  id: number;
  amendment_version_id: number;
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  sha256_checksum: string;
  document_type: string;
  uploaded_by: number;
  uploaded_at: string;
  latest_ocr?: DocumentOcrRead | null;
}

export interface UnderwriterReviewRead {
  id: number;
  amendment_id: number;
  amendment_version_id: number;
  decision: 'APPROVED' | 'REJECTED' | 'INFO_REQUESTED';
  comments: string;
  reviewer_id: number;
  created_at: string;
}

export interface OutcomeRead {
  id: number;
  amendment_id: number;
  amendment_effective_date: string;
  policy_expiry_date: string;
  reporting_lag_days: number;
  observation_end_date: string;
  outcome_status: OutcomeStatus;
  adverse_outcome: number | null;
  claim_dispute_flag: number | null;
  amendment_rejection_reversal_flag: number | null;
  material_admin_inconsistency_flag: number | null;
  is_late_reported: boolean;
  notes: string | null;
  outcome_recorded_date: string | null;
  recorded_by: number | null;
  updated_at: string;
}

export interface OutcomeUpdateRequest {
  outcome_status: OutcomeStatus;
  claim_dispute_flag?: 0 | 1 | null;
  amendment_rejection_reversal_flag?: 0 | 1 | null;
  material_admin_inconsistency_flag?: 0 | 1 | null;
  is_late_reported?: boolean;
  outcome_recorded_date?: string | null;
  notes?: string | null;
}

export interface ThresholdConfigRead {
  id: number;
  low_max: number;
  medium_max: number;
  reason: string;
  is_active: boolean;
  updated_by: number | null;
  created_at: string;
}

export interface AuditLogRead {
  id: number;
  actor_user_id: number | null;
  actor_role: string | null;
  action: string;
  entity_type: string;
  entity_id: string;
  before_state: Record<string, unknown> | null;
  after_state: Record<string, unknown> | null;
  created_at: string;
}

export interface MetricSlice {
  n_samples: number;
  n_positive: number;
  positive_rate: number;
  precision: number;
  recall: number;
  f1: number;
  roc_auc: number | null;
  pr_auc: number | null;
  fnr: number;
  fpr: number;
  flagged_rate: number;
  brier_score: number;
  ece: number;
}

export interface EvalSplitBlock {
  overall: MetricSlice;
  by_vehicle_category: Record<string, MetricSlice>;
  by_amendment_category: Record<string, MetricSlice>;
  worst_subgroup_roc_auc?: number | null;
  worst_subgroup_fnr?: number | null;
}

export interface ModelRegistryRead {
  id: number;
  model_version: string;
  algorithm: string;
  artifact_path: string;
  artifact_sha256: string;
  status: 'CANDIDATE' | 'ACTIVE' | 'ARCHIVED' | 'REJECTED';
  metrics: {
    validation?: EvalSplitBlock;
    test?: EvalSplitBlock;
    holdout_templates?: EvalSplitBlock;
  };
  default_thresholds: { low_max: number; medium_max: number };
  approved_by: number | null;
  approved_at: string | null;
  created_at: string;
}

export interface AnalyticsDashboardResponse {
  total_policies: number;
  total_amendments: number;
  total_versions: number;
  by_workflow_status: Record<string, number>;
  by_risk_tier: Record<string, number>;
  by_amendment_category: Record<string, number>;
  outcome_status_counts: Record<string, number>;
  mandatory_failure_count: number;
  active_model_version: string | null;
  active_thresholds: { low_max: number; medium_max: number };
}

export interface RetrainReadinessResponse {
  retraining_mode: string;
  auto_deployed: boolean;
  ready_for_candidate_training: boolean;
  minimum_matured_outcomes_required: number;
  matured_db_outcomes: number;
  pending_excluded_outcomes: number;
  matured_adverse_outcomes: number;
  active_model_version: string | null;
  reason: string;
  message: string;
}
