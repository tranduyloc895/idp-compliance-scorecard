/**
 * ComplianceApi — TypeScript interface for Compliance Engine REST API.
 *
 * All methods go through the Backstage backend proxy:
 *   /api/proxy/compliance-engine/* → ${COMPLIANCE_ENGINE_URL}/api/v1/*
 *
 * Đây là kiểu dữ liệu phía component. Response thật của backend được chuyển
 * đổi trong ./adapters.ts (audit 5.1).
 */

// ─── Response Types ──────────────────────────────────────────────────────────

/** Audit 5.2: domain thiếu dữ liệu có status khác 'ok' và score null (không phải 100). */
export type DomainStatus = 'ok' | 'missing' | 'error' | 'not_applicable';

/** Audit 5.3: đơn vị chấm điểm. */
export type ScoreScope = 'cluster' | 'namespace' | 'workload' | 'infrastructure';

export type SourceState = 'ok' | 'missing' | 'error';

export interface DomainScore {
  domain: 'cluster_security' | 'workload_security' | 'supply_chain' | 'platform_config';
  status: DomainStatus;
  score: number | null;
  weight: number;
  total_checks: number;
  passed: number;
  failed: number;
  warned: number;
  critical_count: number;
  high_count: number;
  medium_count: number;
  low_count: number;
}

export interface ScoresResponse {
  scan_id: number;
  /** null khi không domain nào có dữ liệu */
  overall_score: number | null;
  classification: 'excellent' | 'good' | 'fair' | 'poor' | null;
  domains: DomainScore[];
  scanned_at: string;
  namespace: string | null;
  scope: ScoreScope;
  workload_kind: string | null;
  workload_name: string | null;
  /** Σ weight domain ok / Σ weight domain áp dụng (0–1) */
  coverage: number;
  /** true khi mọi domain áp dụng có dữ liệu */
  valid: boolean;
  sources: Record<string, SourceState>;
  source_counts: Record<string, number>;
  total_findings: number;
  total_passed: number;
  total_failed: number;
  critical_violations: number;
  high_violations: number;
}

export interface FindingResource {
  kind: string;
  name: string;
  namespace: string | null;
}

export interface Finding {
  /** DB id — dùng cho URL recommendation (/findings/{id}/recommendation) */
  id: number;
  /** ID logic, ví dụ KYV-..., TRV-..., CIS-... */
  finding_id: string;
  scan_id: number;
  source: 'kyverno' | 'trivy' | 'kube-bench';
  category: string;
  severity: 'critical' | 'high' | 'medium' | 'low' | 'info';
  status: 'pass' | 'fail' | 'warn' | 'skip';
  /**
   * check: kết quả PASS/FAIL được chấm điểm và đếm (Kyverno rule, CIS test, check
   * theo image của Trivy). vulnerability: CVE chi tiết của check theo image, không
   * vào điểm và bộ đếm (phương án P2 chấm Supply Chain).
   */
  finding_type: 'check' | 'vulnerability';
  resource: FindingResource;
  /** Workload sở hữu resource (ReplicaSet/Pod → Deployment); null cho finding cluster-scoped */
  workload: { kind: string; name: string } | null;
  title: string;
  description: string;
  /** Nguồn xác định mức độ cho Trivy ('trivy' | 'cvss_fallback'); null với Kyverno/kube-bench */
  severity_source?: 'trivy' | 'cvss_fallback' | string | null;
  /** Metadata gọn từ collector (image, container_name, policy, score, test_number...) */
  metadata?: Record<string, unknown> | null;
  collected_at: string;
}

export interface FindingsResponse {
  items: Finding[];
  total: number;
  scan_id: number | null;
}

/** Một điểm trong GET /scores/history */
export interface ScoreHistoryPoint {
  scan_id: number;
  overall_score: number | null;
  classification: ScoresResponse['classification'];
  scanned_at: string;
  total_findings: number;
  total_failed: number;
  coverage: number | null;
  valid: boolean | null;
}

/** GET /scores/workloads?namespace=... — điểm từng workload của một scan (audit 5.3) */
export interface WorkloadScoresResponse {
  scan_id: number;
  namespace: string;
  scanned_at: string;
  workloads: ScoresResponse[];
}

export type PatchDiffStatus =
  | 'changed'
  | 'unchanged'
  | 'new_resource'
  | 'no_context'
  | 'not_comparable'
  | 'withheld'
  | 'invalid_yaml';

/** Khác biệt giữa bản vá và cấu hình đang chạy (engine: app/recommender/patch_diff.py). */
export interface PatchDiff {
  status: PatchDiffStatus;
  /** Unified diff không có tiêu đề; null khi không so được */
  text: string | null;
}

/** GET /scans/{id} */
export interface ScanStatusResponse {
  scan_id: number;
  status: 'pending' | 'running' | 'completed' | 'failed';
  /** null khi lần quét chưa xong */
  valid: boolean | null;
  error_message: string | null;
}

export interface RuleRecommendation {
  finding_id: string;
  rule_id: string;
  /** = rule_id (giữ tên cũ cho component) */
  policy: string;
  title: string;
  fix: string;
  yaml_fix: string;
  /** null khi engine chưa hỗ trợ diff */
  diff: PatchDiff | null;
  reference: string;
  latency_ms: number;
}

export interface CompareRecommendationsResponse {
  rule_based: RuleRecommendation | null;
  basic: AIRecommendation | null;
  context_enriched: AIRecommendation | null;
}

export interface AIRecommendation {
  finding_id: string;
  strategy_used: string;
  model: string;
  root_cause: string;
  yaml_fix: string;
  diff: PatchDiff | null;
  impact_if_unfixed: string;
  cis_references: string[];
  urgency: 'immediate' | 'soon' | 'low';
  confidence: number;
  latency_ms: number;
  input_tokens?: number;
  output_tokens?: number;
  estimated_cost_usd?: number;
}

export interface PriorityFix {
  finding_id: string;
  title: string;
  severity: 'critical' | 'high' | 'medium' | 'low' | 'info' | string;
  fix_summary: string;
  estimated_effort: string;
}

export interface RemediationPhase {
  phase: 'immediate' | 'this_sprint' | 'backlog';
  description: string;
  finding_ids: string[];
  total_estimated_effort: string;
}

export interface AISummaryResponse {
  scan_id: number | null;
  scope: 'cluster';
  valid: boolean;
  coverage: number;
  overall_assessment: string;
  risk_level: 'critical' | 'high' | 'moderate' | 'low';
  top_priorities: PriorityFix[];
  remediation_phases: RemediationPhase[];
  trend_prediction: 'improving' | 'stable' | 'declining' | null;
  generated_at: string;
  latency_ms: number;
  model?: string | null;
  input_tokens?: number;
  output_tokens?: number;
  estimated_cost_usd?: number;
}

export interface RemediationPlanResponse {
  scan_id: number | null;
  scope: 'cluster';
  valid: boolean;
  coverage: number;
  phases: RemediationPhase[];
  total_findings: number;
  total_estimated_effort: string;
  generated_at: string;
  latency_ms?: number;
  model?: string | null;
  input_tokens?: number;
  output_tokens?: number;
  estimated_cost_usd?: number;
}

export interface BatchAnalyzeRequest {
  finding_ids: string[];
  strategy: 'basic' | 'context_enriched';
}

export interface BatchAnalyzeResponse {
  results: AIRecommendation[];
  successful: number;
  failed: number;
  total_latency_ms: number;
}

// ─── API Interface ────────────────────────────────────────────────────────────

/** Query của GET /findings (engine: app/api/routes/findings.py). */
export interface FindingsQuery {
  severity?: string;
  category?: string;
  status?: string;
  source?: string;
  namespace?: string;
  workload?: string;
  scan_id?: number;
  finding_type?: Finding['finding_type'];
  limit?: number;
  offset?: number;
}

export interface ComplianceApi {
  /** GET /scores — latest cluster-wide scores; null khi chưa có scan nào (404) */
  getLatestScores(): Promise<ScoresResponse | null>;

  /** GET /scores/{namespace} — scores for a specific namespace */
  getScoresByNamespace(namespace: string): Promise<ScoresResponse>;

  /** GET /scores/workloads — điểm riêng từng workload trong namespace */
  getWorkloadScores(namespace: string, scanId?: number): Promise<WorkloadScoresResponse>;

  /** GET /scores/infrastructure — kube-bench + ClusterPolicyReport */
  getInfrastructureScores(): Promise<ScoresResponse>;

  /** GET /scores/history — score history for trend chart */
  getScoreHistory(limit?: number): Promise<ScoreHistoryPoint[]>;

  /** GET /findings — findings with optional filters */
  getFindings(filters?: FindingsQuery): Promise<FindingsResponse>;

  /** POST /scans — trigger a new compliance scan */
  triggerScan(namespace?: string): Promise<{ scan_id: number; status: string }>;

  /** GET /scans/{id} — trạng thái một lần quét */
  getScan(scanId: number): Promise<ScanStatusResponse>;

  /** GET /findings/{id}/recommendation — rule-based; id = Finding.id (DB id) */
  getRuleRecommendation(findingDbId: number): Promise<RuleRecommendation>;

  /** GET /findings/{id}/ai-recommendation — AI recommendation */
  getAIRecommendation(
    findingDbId: number,
    strategy?: 'basic' | 'context_enriched',
  ): Promise<AIRecommendation>;

  /** GET /findings/{id}/compare-recommendations — rule + 2 AI strategies */
  compareRecommendations(findingDbId: number): Promise<CompareRecommendationsResponse>;

  /** GET /ai/summary — AI executive summary */
  getAISummary(): Promise<AISummaryResponse>;

  /** GET /ai/remediation-plan — AI remediation plan */
  getRemediationPlan(): Promise<RemediationPlanResponse>;

  /** POST /ai/batch-analyze — batch AI recommendation */
  batchAnalyze(
    findingIds: string[],
    strategy: 'basic' | 'context_enriched',
  ): Promise<BatchAnalyzeResponse>;
}
