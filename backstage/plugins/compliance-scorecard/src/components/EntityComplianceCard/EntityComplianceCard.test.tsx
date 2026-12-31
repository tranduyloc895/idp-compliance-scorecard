import '@testing-library/jest-dom';
import type { Entity } from '@backstage/catalog-model';
import { EntityProvider } from '@backstage/plugin-catalog-react';
import { TestApiProvider } from '@backstage/test-utils';
import { render, screen, waitFor } from '@testing-library/react';
import type { ComplianceApi, ScoresResponse, WorkloadScoresResponse } from '../../api/ComplianceApi';
import { ComplianceApiError } from '../../api/ComplianceClient';
import { complianceApiRef } from '../../api/ref';
import {
  COMPLIANCE_WORKLOAD_ANNOTATION,
  parseWorkloadAnnotation,
} from '../../hooks/useEntityWorkloadScore';
import { EntityComplianceCard } from './EntityComplianceCard';

function makeEntity(name: string, workloadAnnotation?: string): Entity {
  const annotations: Record<string, string> = {};
  if (workloadAnnotation !== undefined) {
    annotations[COMPLIANCE_WORKLOAD_ANNOTATION] = workloadAnnotation;
  }
  return {
    apiVersion: 'backstage.io/v1alpha1',
    kind: 'Component',
    metadata: {
      name,
      annotations,
    },
    spec: {
      type: 'service',
      lifecycle: 'production',
      owner: 'platform-team',
    },
  };
}

function classify(score: number | null): ScoresResponse['classification'] {
  if (score === null) return null;
  if (score >= 90) return 'excellent';
  if (score >= 75) return 'good';
  if (score >= 60) return 'fair';
  return 'poor';
}

function makeWorkloadScore(
  workloadName: string,
  overallScore: number | null,
  overrides: Partial<ScoresResponse> = {},
): ScoresResponse {
  return {
    scan_id: 3,
    overall_score: overallScore,
    classification: classify(overallScore),
    scanned_at: '2026-12-23T03:30:29.300712',
    namespace: 'retail-store',
    scope: 'workload',
    workload_kind: 'Deployment',
    workload_name: workloadName,
    coverage: 1.0,
    valid: true,
    sources: { kyverno: 'ok', trivy: 'ok' },
    source_counts: { kyverno: 9, trivy: 3 },
    total_findings: 12,
    total_passed: 4,
    total_failed: 8,
    critical_violations: 1,
    high_violations: 4,
    domains: [
      {
        domain: 'cluster_security',
        status: 'not_applicable',
        score: null,
        weight: 0.35,
        total_checks: 0,
        passed: 0,
        failed: 0,
        warned: 0,
        critical_count: 0,
        high_count: 0,
        medium_count: 0,
        low_count: 0,
      },
      {
        domain: 'workload_security',
        status: 'ok',
        score: 0,
        weight: 0.35,
        total_checks: 4,
        passed: 0,
        failed: 4,
        warned: 0,
        critical_count: 0,
        high_count: 3,
        medium_count: 1,
        low_count: 0,
      },
      {
        domain: 'supply_chain',
        status: 'ok',
        score: 20,
        weight: 0.2,
        total_checks: 5,
        passed: 2,
        failed: 3,
        warned: 0,
        critical_count: 1,
        high_count: 1,
        medium_count: 1,
        low_count: 0,
      },
      {
        domain: 'platform_config',
        status: 'ok',
        score: 66.67,
        weight: 0.1,
        total_checks: 3,
        passed: 2,
        failed: 1,
        warned: 0,
        critical_count: 0,
        high_count: 0,
        medium_count: 0,
        low_count: 1,
      },
    ],
    ...overrides,
  };
}

function makeMockApi(impl: Partial<ComplianceApi>): ComplianceApi {
  return {
    getLatestScores: jest.fn().mockRejectedValue(new Error('must not call getLatestScores')),
    getScoresByNamespace: jest.fn(),
    getWorkloadScores: jest.fn(),
    getInfrastructureScores: jest.fn(),
    getScoreHistory: jest.fn(),
    getFindings: jest.fn(),
    triggerScan: jest.fn(),
    getScan: jest.fn(),
    getRuleRecommendation: jest.fn(),
    getAIRecommendation: jest.fn(),
    compareRecommendations: jest.fn(),
    getAISummary: jest.fn(),
    getRemediationPlan: jest.fn(),
    batchAnalyze: jest.fn(),
    ...impl,
  };
}

describe('parseWorkloadAnnotation', () => {
  it('parses valid <namespace>/<deployment> annotation', () => {
    expect(parseWorkloadAnnotation(makeEntity('catalog-svc', 'retail-store/catalog'))).toEqual({
      namespace: 'retail-store',
      workload: 'catalog',
    });
  });

  it('returns null when annotation is missing or malformed', () => {
    expect(parseWorkloadAnnotation(makeEntity('ui'))).toBeNull();
    expect(parseWorkloadAnnotation(makeEntity('ui', 'retail-store'))).toBeNull();
    expect(parseWorkloadAnnotation(makeEntity('ui', '/ui'))).toBeNull();
    expect(parseWorkloadAnnotation(makeEntity('ui', 'retail-store/'))).toBeNull();
    expect(parseWorkloadAnnotation(makeEntity('ui', 'a/b/c'))).toBeNull();
  });
});

describe('EntityComplianceCard', () => {
  it('renders the matching workload score for catalog-svc -> retail-store/catalog without calling cluster /scores', async () => {
    const response: WorkloadScoresResponse = {
      scan_id: 3,
      namespace: 'retail-store',
      scanned_at: '2026-12-23T03:30:29.300712',
      workloads: [
        makeWorkloadScore('ui', 16.41),
        makeWorkloadScore('catalog', 40.64),
      ],
    };
    const api = makeMockApi({
      getWorkloadScores: jest.fn().mockResolvedValue(response),
    });

    render(
      <TestApiProvider apis={[[complianceApiRef, api]]}>
        <EntityProvider entity={makeEntity('catalog-svc', 'retail-store/catalog')}>
          <EntityComplianceCard />
        </EntityProvider>
      </TestApiProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId('entity-compliance-score')).toHaveTextContent('40.64');
    });
    expect(screen.getByTestId('entity-compliance-workload')).toHaveTextContent('retail-store/catalog');
    expect(api.getWorkloadScores).toHaveBeenCalledWith('retail-store');
    expect(api.getLatestScores).not.toHaveBeenCalled();
  });

  it('shows no-data state on 404 without falling back to cluster score', async () => {
    const api = makeMockApi({
      getWorkloadScores: jest
        .fn()
        .mockRejectedValue(new ComplianceApiError(404, 'No workload scores')),
    });

    render(
      <TestApiProvider apis={[[complianceApiRef, api]]}>
        <EntityProvider entity={makeEntity('ui', 'retail-store/ui')}>
          <EntityComplianceCard />
        </EntityProvider>
      </TestApiProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId('entity-compliance-no-data')).toBeInTheDocument();
    });
    expect(screen.getByTestId('entity-compliance-no-data')).toHaveTextContent('retail-store/ui');
    expect(screen.queryByTestId('entity-compliance-score')).not.toBeInTheDocument();
    expect(api.getLatestScores).not.toHaveBeenCalled();
  });

  it('shows no-data state when workload is absent from namespace response', async () => {
    const api = makeMockApi({
      getWorkloadScores: jest.fn().mockResolvedValue({
        scan_id: 3,
        namespace: 'retail-store',
        scanned_at: '2026-12-23T03:30:29.300712',
        workloads: [makeWorkloadScore('ui', 16.41)],
      }),
    });

    render(
      <TestApiProvider apis={[[complianceApiRef, api]]}>
        <EntityProvider entity={makeEntity('orders', 'retail-store/orders')}>
          <EntityComplianceCard />
        </EntityProvider>
      </TestApiProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId('entity-compliance-no-data')).toBeInTheDocument();
    });
    expect(screen.getByTestId('entity-compliance-no-data')).toHaveTextContent('retail-store/orders');
    expect(api.getLatestScores).not.toHaveBeenCalled();
  });

  it('shows no-data state when annotation is missing without calling API', async () => {
    const api = makeMockApi({});

    render(
      <TestApiProvider apis={[[complianceApiRef, api]]}>
        <EntityProvider entity={makeEntity('legacy-svc')}>
          <EntityComplianceCard />
        </EntityProvider>
      </TestApiProvider>,
    );

    expect(screen.getByTestId('entity-compliance-no-data')).toBeInTheDocument();
    expect(api.getWorkloadScores).not.toHaveBeenCalled();
    expect(api.getLatestScores).not.toHaveBeenCalled();
  });

  it('preserves invalid scan handling with dash score and missing source note', async () => {
    const invalidWorkload = makeWorkloadScore('ui', 28.75, {
      valid: false,
      coverage: 0.35,
      sources: { kyverno: 'error', trivy: 'ok' },
    });
    const api = makeMockApi({
      getWorkloadScores: jest.fn().mockResolvedValue({
        scan_id: 4,
        namespace: 'retail-store',
        scanned_at: '2026-12-23T03:30:29.300712',
        workloads: [invalidWorkload],
      }),
    });

    render(
      <TestApiProvider apis={[[complianceApiRef, api]]}>
        <EntityProvider entity={makeEntity('ui', 'retail-store/ui')}>
          <EntityComplianceCard />
        </EntityProvider>
      </TestApiProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId('entity-compliance-score')).toHaveTextContent('—');
    });
    expect(screen.getByTestId('entity-compliance-invalid')).toHaveTextContent('coverage 35%');
    expect(screen.getByText(/Missing data: kyverno \(error\)/)).toBeInTheDocument();
  });
});

