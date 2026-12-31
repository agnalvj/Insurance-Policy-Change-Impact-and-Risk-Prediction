import { ArrowDownRight, ArrowUpRight, Info, ShieldAlert } from 'lucide-react';
import type { RiskAssessmentRead, RuleEvaluationRead, ShapFactor } from '../types/api';
import { MandatoryRuleBadge, RiskTierBadge, RuleSeverityBadge } from './RiskBadge';

interface RiskAssessmentPanelProps {
  assessment: RiskAssessmentRead;
  ruleEvaluations: RuleEvaluationRead[];
  hasMandatoryFailure: boolean;
}

function ShapBarList({
  factors,
  positive,
}: {
  factors: ShapFactor[];
  positive: boolean;
}) {
  if (factors.length === 0) {
    return <p className="text-xs text-slate-500">No strong {positive ? 'risk-increasing' : 'risk-decreasing'} factors above threshold.</p>;
  }
  const maxAbs = Math.max(...factors.map((f) => Math.abs(f.shap_value)), 0.05);
  return (
    <div className="space-y-2.5">
      {factors.map((f) => {
        const pct = Math.min(100, Math.round((Math.abs(f.shap_value) / maxAbs) * 100));
        return (
          <div key={`${f.feature}-${f.direction}`}>
            <div className="flex items-center justify-between text-xs">
              <span className="font-medium text-slate-700">{f.display_name}</span>
              <span className={`tabular-nums font-semibold ${positive ? 'text-rose-700' : 'text-emerald-700'}`}>
                {f.shap_value >= 0 ? `+${f.shap_value.toFixed(3)}` : f.shap_value.toFixed(3)}
              </span>
            </div>
            <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-slate-100">
              <div
                className={`h-full rounded-full ${positive ? 'bg-rose-500' : 'bg-emerald-500'}`}
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function RiskAssessmentPanel({
  assessment,
  ruleEvaluations,
  hasMandatoryFailure,
}: RiskAssessmentPanelProps) {
  return (
    <div className="space-y-5">
      {/* Top Split: ML Prediction vs Mandatory Rule State */}
      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              ML Risk Prediction ({assessment.assessment_stage})
            </span>
            <RiskTierBadge tier={assessment.risk_tier} />
          </div>
          <div className="mt-3 flex items-baseline gap-3">
            <span className="tabular-nums text-4xl font-bold text-slate-900">
              {assessment.risk_probability_pct.toFixed(1)}%
            </span>
            <span className="text-xs text-slate-500">
              predicted adverse-outcome probability
            </span>
          </div>
          <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500">
            <span>Model: <strong className="font-mono text-slate-700">{assessment.model_version}</strong></span>
            <span>Thresholds: LOW ≤ {(assessment.thresholds_used.low_max * 100).toFixed(0)}%, HIGH &gt; {(assessment.thresholds_used.medium_max * 100).toFixed(0)}%</span>
            <span>At: {new Date(assessment.predicted_at).toLocaleString()}</span>
          </div>
          <p className="mt-3 rounded-lg bg-slate-50 p-2.5 text-xs text-slate-600">
            ML provides a statistical risk estimate only and <strong>never</strong> makes final approval decisions.
          </p>
        </div>

        <div className={`rounded-xl border p-5 shadow-sm ${hasMandatoryFailure ? 'border-red-300 bg-red-50/70' : 'border-slate-200 bg-white'}`}>
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-600">
              Deterministic Business Rules (Separate from ML)
            </span>
            <MandatoryRuleBadge hasFailure={hasMandatoryFailure} />
          </div>
          {hasMandatoryFailure ? (
            <div className="mt-3 flex items-start gap-2.5 text-sm text-red-900">
              <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-red-700" />
              <p>
                One or more <strong>mandatory tariff/policy rules failed</strong>. This amendment is placed on{' '}
                <code className="rounded bg-red-100 px-1 py-0.5 text-xs font-semibold">BLOCKED_ON_HOLD</code>{' '}
                regardless of ML score until corrected and resubmitted.
              </p>
            </div>
          ) : (
            <p className="mt-3 text-sm text-slate-700">
              All mandatory policy checks passed. {assessment.risk_tier === 'LOW' ? 'Low-risk amendments enter the simplified human review queue with no automatic approval.' : 'Routed to underwriter review based on risk tier.'}
            </p>
          )}
          <div className="mt-4 space-y-2">
            {assessment.recommendations.map((rec, i) => (
              <div key={`${rec.action_code}-${i}`} className="rounded-lg border border-slate-200 bg-white p-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-slate-900">{rec.title}</span>
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-700">
                    {rec.priority}
                  </span>
                </div>
                <p className="mt-0.5 text-xs text-slate-600">{rec.rationale}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* SHAP Explainability */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold text-slate-900">
            SHAP Contributing Factors (Model Associations)
          </h3>
          <span className="inline-flex items-center gap-1 rounded-md bg-blue-50 px-2 py-1 text-[11px] font-medium text-blue-800">
            <Info className="h-3.5 w-3.5" />
            Associations only — NOT causal explanations
          </span>
        </div>
        <div className="mt-4 grid gap-6 md:grid-cols-2">
          <div>
            <p className="mb-2 flex items-center gap-1 text-xs font-semibold text-rose-700">
              <ArrowUpRight className="h-4 w-4" /> Factors Increasing Predicted Risk
            </p>
            <ShapBarList factors={assessment.risk_increasing_factors} positive={true} />
          </div>
          <div>
            <p className="mb-2 flex items-center gap-1 text-xs font-semibold text-emerald-700">
              <ArrowDownRight className="h-4 w-4" /> Factors Decreasing Predicted Risk
            </p>
            <ShapBarList factors={assessment.risk_decreasing_factors} positive={false} />
          </div>
        </div>
      </div>

      {/* Rule Evaluation Table */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-100 px-5 py-3">
          <h3 className="text-sm font-semibold text-slate-900">Business Rule Evaluations ({ruleEvaluations.length})</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-100 text-left text-xs">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="px-4 py-2.5 font-medium">Rule</th>
                <th className="px-4 py-2.5 font-medium">Severity</th>
                <th className="px-4 py-2.5 font-medium">Status</th>
                <th className="px-4 py-2.5 font-medium">Detail</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {ruleEvaluations.map((r) => (
                <tr key={r.rule_code} className={!r.passed && r.severity === 'MANDATORY' ? 'bg-red-50/40' : ''}>
                  <td className="px-4 py-2.5">
                    <div className="font-medium text-slate-800">{r.rule_name}</div>
                    <div className="font-mono text-[10px] text-slate-400">{r.rule_code}</div>
                  </td>
                  <td className="px-4 py-2.5 font-medium text-slate-600">{r.severity}</td>
                  <td className="px-4 py-2.5"><RuleSeverityBadge severity={r.severity} passed={r.passed} /></td>
                  <td className="px-4 py-2.5 text-slate-600">{r.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
