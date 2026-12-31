"""Hybrid recommendation engine & risk-based workflow router.

Combines:
- ML adverse-outcome probability & risk tier (never makes final approval decision)
- SHAP contributing factors (associations, not causal claims)
- Deterministic business-rule evaluation results

Workflow guarantees:
- Any mandatory rule failure -> BLOCKED_ON_HOLD (never silently ignored).
- Mandatory pass + LOW -> SIMPLIFIED_QUEUE (NO automatic approval).
- Mandatory pass + MEDIUM -> UNDERWRITER_REVIEW.
- Mandatory pass + HIGH -> PRIORITY_UNDERWRITER_REVIEW.
"""

from __future__ import annotations

from typing import Any

from backend.app.services.rules_engine import RuleEngineOutput


def generate_recommendations_and_route(
    prediction: dict[str, Any],
    rule_output: RuleEngineOutput,
) -> tuple[list[dict[str, str]], str]:
    """Return (recommended_actions, workflow_status)."""
    actions: list[dict[str, str]] = []
    tier = prediction["risk_tier"]

    if rule_output.has_mandatory_failure:
        failed_codes = ", ".join(r.rule_code for r in rule_output.mandatory_failures)
        actions.append(
            {
                "action_code": "RESOLVE_MANDATORY_RULE_VIOLATION",
                "priority": "CRITICAL",
                "title": "Resolve mandatory policy rule violations",
                "rationale": f"Blocked due to failed mandatory rule(s): {failed_codes}. Correct and resubmit as a new version or escalate for authorised review.",
            }
        )
        if any("CONFLICT" in r.rule_code for r in rule_output.mandatory_failures):
            actions.append(
                {
                    "action_code": "FLAG_COVERAGE_CONFLICT",
                    "priority": "HIGH",
                    "title": "Flag possible coverage / NCB conflict",
                    "rationale": "Deterministic rule check detected an incompatible coverage or NCB/claim combination.",
                }
            )
        workflow_status = "BLOCKED_ON_HOLD"
    else:
        if tier == "HIGH":
            workflow_status = "PRIORITY_UNDERWRITER_REVIEW"
            actions.append(
                {
                    "action_code": "ESCALATE_DETAILED_REVIEW",
                    "priority": "HIGH",
                    "title": "Escalate for priority underwriter review",
                    "rationale": f"ML predicted adverse-outcome risk is {prediction['risk_probability_pct']:.1f}% (HIGH tier).",
                }
            )
        elif tier == "MEDIUM":
            workflow_status = "UNDERWRITER_REVIEW"
            actions.append(
                {
                    "action_code": "SEND_TO_UNDERWRITER",
                    "priority": "MEDIUM",
                    "title": "Route to underwriter review queue",
                    "rationale": f"ML predicted adverse-outcome risk is {prediction['risk_probability_pct']:.1f}% (MEDIUM tier).",
                }
            )
        else:
            workflow_status = "SIMPLIFIED_QUEUE"
            actions.append(
                {
                    "action_code": "SEND_TO_UNDERWRITER",
                    "priority": "LOW",
                    "title": "Queue for simplified human review (no auto-approval)",
                    "rationale": f"Mandatory checks passed and ML risk is {prediction['risk_probability_pct']:.1f}% (LOW tier). Final approval requires human underwriter sign-off.",
                }
            )

    # Advisory warning-driven actions (independent of ML score)
    warn_codes = {w.rule_code for w in rule_output.warnings}
    if "RULE_SUPPORTING_DOCS_GAP" in warn_codes:
        actions.append(
            {
                "action_code": "REQUEST_SUPPORTING_DOCUMENTS",
                "priority": "MEDIUM",
                "title": "Request missing supporting PDF documents",
                "rationale": "Supporting document count is below the required count for this amendment.",
            }
        )
    if "RULE_GR17_TRANSFER_WINDOW" in warn_codes or "RULE_IDV_GR8_BAND" in warn_codes:
        actions.append(
            {
                "action_code": "REQUEST_ADDITIONAL_INFO",
                "priority": "MEDIUM",
                "title": "Request additional underwriting justification",
                "rationale": "One or more advisory checks flagged GR-17 transfer delay or IDV deviation beyond ±15% of GR-8 baseline.",
            }
        )
    if "RULE_LATE_COVERAGE_UPGRADE" in warn_codes and workflow_status != "PRIORITY_UNDERWRITER_REVIEW":
        actions.append(
            {
                "action_code": "REQUEST_ADDITIONAL_INFO",
                "priority": "MEDIUM",
                "title": "Verify near-expiry upgrade / IDV change intent",
                "rationale": "Coverage upgrade or notable IDV increase requested within 45 days of policy expiry.",
            }
        )

    return actions, workflow_status
