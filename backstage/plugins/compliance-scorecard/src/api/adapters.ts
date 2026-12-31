/**
 * Lớp chuyển đổi giữa response thật của Compliance Engine (FastAPI) và kiểu dữ
 * liệu mà các component dùng (audit mục 5.1). Chỉ chứa hàm thuần, không phụ
 * thuộc React/Backstage, để kiểm được bằng `tsc` + Node trong CI
 * (scripts/contract-check.mjs).
 *
 * Nguồn contract backend: compliance-engine/app/api/routes/*.py
 */

import type {
  AIRecommendation,
  AISummaryResponse,
  CompareRecommendationsResponse,
  Finding,
  FindingsResponse,
  PatchDiff,
  PatchDiffStatus,
  RemediationPlanResponse,
  RuleRecommendation,
  ScanStatusResponse,
  ScoreHistoryPoint,
  ScoresResponse,
  WorkloadScoresResponse,
} from './ComplianceApi';

// ─── Raw backend shapes ──────────────────────────────────────────────────────

/** GET /findings → {cached, data: {findings, total, limit, offset}} */
export interface RawFindingsEnvelope {
  cached: boolean;
  data: {
    total: number;
    limit: number;
    offset: number;
    findings: RawFinding[];
  };
}

export interface RawFinding {
  id: number;
  finding_id: string;
  source: Finding['source'];
  category: string;
  severity: Finding['severity'];
  status: Finding['status'];
  /** Engine trước P2 không có trường này: mọi finding là check */
  finding_type?: Finding['finding_type'] | null;
  resource_kind: string;
  resource_name: string;
  resource_namespace: string | null;
  workload_kind?: string | null;
  workload_name?: string | null;
  title: string;
  description: string | null;
  severity_source?: string | null;
  metadata?: Record<string, unknown> | null;
  collected_at: string;
  scan_id: number;
}

/** GET /scores/workloads → {scan_id, namespace, scanned_at, count, workloads} */
export interface RawWorkloadScoresEnvelope {
  scan_id: number;
  namespace: string;
  scanned_at: string;
  count: number;
  workloads: (ScoresResponse & { cached?: boolean })[];
}

/** GET /scores/history → {history: [...], count} */
export interface RawHistoryEnvelope {
  history: ScoreHistoryPoint[];
  count: number;
}

/** GET /scans/{id} (chỉ các trường dashboard dùng) */
export interface RawScanStatus {
  scan_id: number;
  status: ScanStatusResponse['status'];
  valid?: boolean | null;
  error_message?: string | null;
}

/** `diff` trong mọi response khuyến nghị */
export interface RawPatchDiff {
  status: string;
  text: string | null;
}

/** GET /findings/{id}/recommendation */
export interface RawRuleRecommendation {
  finding_id: string;
  type: 'rule_based';
  rule_id: string;
  title: string;
  fix_description: string;
  yaml_fix: string;
  diff?: RawPatchDiff | null;
  reference: string;
  generated_at: string;
  latency_ms: number;
}

/** GET /findings/{id}/ai-recommendation (route đơn dùng `strategy`) */
export interface RawAIRecommendation {
  cached?: boolean;
  finding_id: string;
  type?: 'ai_generated';
  strategy?: AIRecommendation['strategy_used'];
  strategy_used?: AIRecommendation['strategy_used'];
  model: string;
  root_cause: string;
  yaml_fix: string;
  diff?: RawPatchDiff | null;
  impact_if_unfixed: string;
  cis_references: string[];
  urgency: AIRecommendation['urgency'];
  confidence: number;
  latency_ms: number | null;
  input_tokens?: number;
  output_tokens?: number;
  estimated_cost_usd?: number;
}

/** GET /findings/{id}/compare-recommendations */
export interface RawCompareEnvelope {
  finding_id: string;
  recommendations: {
    rule_based: ({ available: true } & Omit<RawRuleRecommendation, 'finding_id' | 'type' | 'generated_at'>) | { available: false };
    ai_basic: ({ available: true } & RawAIRecommendation) | { available: false };
    ai_context_enriched: ({ available: true } & RawAIRecommendation) | { available: false };
  };
}

/** GET /ai/summary */
export interface RawAISummaryResponse {
  scan_id?: number | null;
  scope?: 'cluster' | string;
  valid?: boolean;
  coverage?: number;
  overall_assessment: string;
  risk_level: AISummaryResponse['risk_level'];
  top_priorities?: AISummaryResponse['top_priorities'];
  remediation_phases?: AISummaryResponse['remediation_phases'];
  trend_prediction?: AISummaryResponse['trend_prediction'];
  generated_at: string;
  latency_ms?: number | null;
  model?: string | null;
  input_tokens?: number;
  output_tokens?: number;
  estimated_cost_usd?: number;
}

/** GET /ai/remediation-plan */
export interface RawRemediationPlanResponse {
  scan_id?: number | null;
  scope?: 'cluster' | string;
  valid?: boolean;
  coverage?: number;
  phases?: RemediationPlanResponse['phases'];
  total_findings: number;
  total_estimated_effort: string;
  generated_at: string;
  latency_ms?: number | null;
  model?: string | null;
  input_tokens?: number;
  output_tokens?: number;
  estimated_cost_usd?: number;
}

// ─── Adapters ────────────────────────────────────────────────────────────────

export function toFinding(raw: RawFinding): Finding {
  return {
    id: raw.id,
    finding_id: raw.finding_id,
    scan_id: raw.scan_id,
    source: raw.source,
    category: raw.category,
    severity: raw.severity,
    status: raw.status,
    finding_type: raw.finding_type ?? 'check',
    resource: {
      kind: raw.resource_kind,
      name: raw.resource_name,
      namespace: raw.resource_namespace,
    },
    workload:
      raw.workload_kind && raw.workload_name
        ? { kind: raw.workload_kind, name: raw.workload_name }
        : null,
    title: raw.title,
    description: raw.description ?? '',
    severity_source: raw.severity_source ?? null,
    metadata: raw.metadata ?? null,
    collected_at: raw.collected_at,
  };
}

export function toFindingsResponse(raw: RawFindingsEnvelope): FindingsResponse {
  const items = (raw.data?.findings ?? []).map(toFinding);
  return {
    items,
    total: raw.data?.total ?? items.length,
    // Backend không trả scan_id ở cấp danh sách; lấy từ finding đầu (null nếu rỗng).
    scan_id: items.length > 0 ? items[0].scan_id : null,
  };
}

export function toScoresResponse(raw: ScoresResponse & { cached?: boolean }): ScoresResponse {
  const { cached: _cached, ...rest } = raw;
  return rest;
}

export function toHistory(raw: RawHistoryEnvelope): ScoreHistoryPoint[] {
  return raw.history ?? [];
}

export function toWorkloadScores(raw: RawWorkloadScoresEnvelope): WorkloadScoresResponse {
  return {
    scan_id: raw.scan_id,
    namespace: raw.namespace,
    scanned_at: raw.scanned_at,
    workloads: (raw.workloads ?? []).map(toScoresResponse),
  };
}

const DIFF_STATUSES: readonly PatchDiffStatus[] = [
  'changed',
  'unchanged',
  'new_resource',
  'no_context',
  'not_comparable',
  'withheld',
  'invalid_yaml',
];

/** Engine cũ không có `diff`, hoặc engine mới hơn có status lạ: bỏ qua thay vì hiện sai. */
export function toPatchDiff(raw: RawPatchDiff | null | undefined): PatchDiff | null {
  const status = DIFF_STATUSES.find(s => s === raw?.status);
  return raw && status ? { status, text: raw.text ?? null } : null;
}

export function toScanStatus(raw: RawScanStatus): ScanStatusResponse {
  return {
    scan_id: raw.scan_id,
    status: raw.status,
    valid: raw.valid ?? null,
    error_message: raw.error_message ?? null,
  };
}

export function toRuleRecommendation(raw: RawRuleRecommendation): RuleRecommendation {
  return {
    finding_id: raw.finding_id,
    rule_id: raw.rule_id,
    policy: raw.rule_id,
    title: raw.title,
    fix: raw.fix_description,
    yaml_fix: raw.yaml_fix,
    diff: toPatchDiff(raw.diff),
    reference: raw.reference,
    latency_ms: raw.latency_ms ?? 0,
  };
}

export function toAIRecommendation(raw: RawAIRecommendation): AIRecommendation {
  return {
    finding_id: raw.finding_id,
    strategy_used: raw.strategy_used ?? raw.strategy ?? 'context_enriched',
    model: raw.model,
    root_cause: raw.root_cause,
    yaml_fix: raw.yaml_fix,
    diff: toPatchDiff(raw.diff),
    impact_if_unfixed: raw.impact_if_unfixed,
    cis_references: raw.cis_references ?? [],
    urgency: raw.urgency,
    confidence: raw.confidence,
    latency_ms: raw.latency_ms ?? 0,
    input_tokens: raw.input_tokens,
    output_tokens: raw.output_tokens,
    estimated_cost_usd: raw.estimated_cost_usd,
  };
}

export function toCompareResponse(raw: RawCompareEnvelope): CompareRecommendationsResponse {
  const r = raw.recommendations;
  return {
    rule_based:
      r.rule_based.available
        ? toRuleRecommendation({
            ...(r.rule_based as Omit<RawRuleRecommendation, 'finding_id' | 'type' | 'generated_at'>),
            finding_id: raw.finding_id,
            type: 'rule_based',
            generated_at: '',
          })
        : null,
    basic: r.ai_basic.available ? toAIRecommendation(r.ai_basic as RawAIRecommendation) : null,
    context_enriched: r.ai_context_enriched.available
      ? toAIRecommendation(r.ai_context_enriched as RawAIRecommendation)
      : null,
  };
}

export function toAISummaryResponse(raw: RawAISummaryResponse): AISummaryResponse {
  return {
    scan_id: raw.scan_id ?? null,
    scope: 'cluster',
    valid: raw.valid ?? true,
    coverage: raw.coverage ?? 1,
    overall_assessment: raw.overall_assessment,
    risk_level: raw.risk_level,
    top_priorities: (raw.top_priorities ?? []).map(p => ({
      ...p,
      severity: String(p.severity ?? '').trim().toLowerCase(),
    })),
    remediation_phases: raw.remediation_phases ?? [],
    trend_prediction: raw.trend_prediction ?? null,
    generated_at: raw.generated_at,
    latency_ms: raw.latency_ms ?? 0,
    model: raw.model ?? null,
    input_tokens: raw.input_tokens,
    output_tokens: raw.output_tokens,
    estimated_cost_usd: raw.estimated_cost_usd,
  };
}

export function toRemediationPlanResponse(raw: RawRemediationPlanResponse): RemediationPlanResponse {
  return {
    scan_id: raw.scan_id ?? null,
    scope: 'cluster',
    valid: raw.valid ?? true,
    coverage: raw.coverage ?? 1,
    phases: raw.phases ?? [],
    total_findings: raw.total_findings ?? 0,
    total_estimated_effort: raw.total_estimated_effort,
    generated_at: raw.generated_at,
    latency_ms: raw.latency_ms ?? 0,
    model: raw.model ?? null,
    input_tokens: raw.input_tokens,
    output_tokens: raw.output_tokens,
    estimated_cost_usd: raw.estimated_cost_usd,
  };
}
