/**
 * ComplianceClient — Backstage fetch-based client for Compliance Engine API.
 *
 * All requests go through Backstage backend proxy:
 *   /api/proxy/compliance-engine/* → ${COMPLIANCE_ENGINE_URL}/api/v1/*
 *
 * Backstage proxy bỏ prefix /api/proxy/compliance-engine và nối phần còn lại
 * vào target (target đã gồm /api/v1). Response được chuyển qua ./adapters.ts.
 */

import type {
  ComplianceApi,
  ScoresResponse,
  ScoreHistoryPoint,
  FindingsResponse,
  FindingsQuery,
  RuleRecommendation,
  AIRecommendation,
  CompareRecommendationsResponse,
  AISummaryResponse,
  RemediationPlanResponse,
  BatchAnalyzeResponse,
  WorkloadScoresResponse,
  ScanStatusResponse,
} from './ComplianceApi';
import {
  RawAIRecommendation,
  RawAISummaryResponse,
  RawCompareEnvelope,
  RawFindingsEnvelope,
  RawHistoryEnvelope,
  RawRemediationPlanResponse,
  RawRuleRecommendation,
  RawScanStatus,
  RawWorkloadScoresEnvelope,
  toAIRecommendation,
  toAISummaryResponse,
  toCompareResponse,
  toFindingsResponse,
  toHistory,
  toRemediationPlanResponse,
  toRuleRecommendation,
  toScanStatus,
  toScoresResponse,
  toWorkloadScores,
} from './adapters';

export class ComplianceApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** Proxy endpoint trong app-config.yaml: `proxy.endpoints['/compliance-engine']`. */
const PROXY_PATH = '/compliance-engine';

export interface ComplianceClientOptions {
  /** Backstage DiscoveryApi: getBaseUrl('proxy') → <backend.baseUrl>/api/proxy */
  discoveryApi: { getBaseUrl(pluginId: string): Promise<string> };
  /** Backstage FetchApi: gắn token người dùng, proxy backend mới yêu cầu xác thực. */
  fetchApi: { fetch: typeof fetch };
}

export class ComplianceClient implements ComplianceApi {
  private readonly discoveryApi: ComplianceClientOptions['discoveryApi'];
  private readonly fetchApi: ComplianceClientOptions['fetchApi'];

  constructor(options: ComplianceClientOptions) {
    this.discoveryApi = options.discoveryApi;
    this.fetchApi = options.fetchApi;
  }

  private async url(path: string): Promise<string> {
    return `${await this.discoveryApi.getBaseUrl('proxy')}${PROXY_PATH}${path}`;
  }

  private async get<T>(path: string): Promise<T> {
    const res = await this.fetchApi.fetch(await this.url(path));
    if (!res.ok) {
      const text = await res.text();
      throw new ComplianceApiError(res.status, `Compliance API error ${res.status}: ${text}`);
    }
    return res.json() as Promise<T>;
  }

  private async post<T>(path: string, body: unknown): Promise<T> {
    const res = await this.fetchApi.fetch(await this.url(path), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(`Compliance API error ${res.status}: ${text}`);
    }
    return res.json() as Promise<T>;
  }

  async getLatestScores(): Promise<ScoresResponse | null> {
    try {
      return toScoresResponse(await this.get<ScoresResponse & { cached?: boolean }>('/scores'));
    } catch (e) {
      // 404 = DB chưa có scan nào: dashboard hiển thị empty state thay vì lỗi.
      if (e instanceof ComplianceApiError && e.status === 404) return null;
      throw e;
    }
  }

  async getScoresByNamespace(namespace: string): Promise<ScoresResponse> {
    return toScoresResponse(
      await this.get<ScoresResponse & { cached?: boolean }>(`/scores/${encodeURIComponent(namespace)}`),
    );
  }

  async getWorkloadScores(namespace: string, scanId?: number): Promise<WorkloadScoresResponse> {
    const q = new URLSearchParams({ namespace });
    if (scanId !== undefined) q.set('scan_id', String(scanId));
    return toWorkloadScores(await this.get<RawWorkloadScoresEnvelope>(`/scores/workloads?${q}`));
  }

  async getInfrastructureScores(): Promise<ScoresResponse> {
    return toScoresResponse(await this.get<ScoresResponse>('/scores/infrastructure'));
  }

  async getScoreHistory(limit = 10): Promise<ScoreHistoryPoint[]> {
    return toHistory(await this.get<RawHistoryEnvelope>(`/scores/history?limit=${limit}`));
  }

  async getFindings(filters?: FindingsQuery): Promise<FindingsResponse> {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(filters ?? {})) {
      if (v !== undefined && v !== null && v !== '') params.set(k, String(v));
    }
    const qs = params.toString();
    return toFindingsResponse(await this.get<RawFindingsEnvelope>(`/findings${qs ? `?${qs}` : ''}`));
  }

  async triggerScan(namespace?: string): Promise<{ scan_id: number; status: string }> {
    return this.post<{ scan_id: number; status: string }>('/scans', {
      namespace: namespace ?? null,
    });
  }

  async getScan(scanId: number): Promise<ScanStatusResponse> {
    return toScanStatus(await this.get<RawScanStatus>(`/scans/${scanId}`));
  }

  async getRuleRecommendation(findingDbId: number): Promise<RuleRecommendation> {
    return toRuleRecommendation(
      await this.get<RawRuleRecommendation>(`/findings/${findingDbId}/recommendation`),
    );
  }

  async getAIRecommendation(
    findingDbId: number,
    strategy: 'basic' | 'context_enriched' = 'context_enriched',
  ): Promise<AIRecommendation> {
    return toAIRecommendation(
      await this.get<RawAIRecommendation>(`/findings/${findingDbId}/ai-recommendation?strategy=${strategy}`),
    );
  }

  async compareRecommendations(findingDbId: number): Promise<CompareRecommendationsResponse> {
    return toCompareResponse(
      await this.get<RawCompareEnvelope>(`/findings/${findingDbId}/compare-recommendations`),
    );
  }

  async getAISummary(): Promise<AISummaryResponse> {
    return toAISummaryResponse(await this.get<RawAISummaryResponse>('/ai/summary'));
  }

  async getRemediationPlan(): Promise<RemediationPlanResponse> {
    return toRemediationPlanResponse(await this.get<RawRemediationPlanResponse>('/ai/remediation-plan'));
  }

  async batchAnalyze(
    findingIds: string[],
    strategy: 'basic' | 'context_enriched',
  ): Promise<BatchAnalyzeResponse> {
    return this.post<BatchAnalyzeResponse>('/ai/batch-analyze', {
      finding_ids: findingIds,
      strategy,
    });
  }
}
