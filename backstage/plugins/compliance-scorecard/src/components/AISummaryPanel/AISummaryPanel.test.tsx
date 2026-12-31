import '@testing-library/jest-dom';
import { TestApiProvider } from '@backstage/test-utils';
import { render, screen, waitFor } from '@testing-library/react';
import type { AISummaryResponse, ComplianceApi } from '../../api/ComplianceApi';
import { complianceApiRef } from '../../api/ref';
import { AISummaryPanel } from './AISummaryPanel';

function makeMockApi(summary: AISummaryResponse): ComplianceApi {
  return {
    getLatestScores: jest.fn(),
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
    getAISummary: jest.fn().mockResolvedValue(summary),
    getRemediationPlan: jest.fn(),
    batchAnalyze: jest.fn(),
  };
}

describe('AISummaryPanel', () => {
  it('displays cluster-wide scope ("toàn cụm") with scan_id, normalizes uppercase severity icons, and hides null trend', async () => {
    const api = makeMockApi({
      scan_id: 5,
      scope: 'cluster',
      valid: true,
      coverage: 1.0,
      overall_assessment: 'Cluster has critical image vulnerabilities.',
      risk_level: 'critical',
      top_priorities: [
        {
          finding_id: 'TRV-IMG-CRITICAL-143595de',
          title: 'Fixable CRITICAL image CVEs',
          severity: 'CRITICAL',
          fix_summary: 'Rebuild base image',
          estimated_effort: '1h',
        },
        {
          finding_id: 'KYV-require-probes-70cc79e8',
          title: 'Missing health probes',
          severity: 'MEDIUM',
          fix_summary: 'Add readinessProbe',
          estimated_effort: '15m',
        },
      ],
      remediation_phases: [
        {
          phase: 'immediate',
          description: 'Fix critical CVEs',
          finding_ids: ['TRV-IMG-CRITICAL-143595de'],
          total_estimated_effort: '1h',
        },
      ],
      trend_prediction: null,
      generated_at: '2026-12-25T02:00:00Z',
      latency_ms: 1420,
    });

    render(
      <TestApiProvider apis={[[complianceApiRef, api]]}>
        <AISummaryPanel scanId={5} />
      </TestApiProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId('ai-summary-scope')).toHaveTextContent('toàn cụm');
    });
    expect(screen.getByTestId('ai-summary-scope')).toHaveTextContent('Scan #5');
    expect(screen.queryByTestId('ai-summary-trend')).not.toBeInTheDocument();
    expect(screen.queryByTestId('ai-summary-invalid')).not.toBeInTheDocument();
    expect(screen.getByText(/🔴 Fixable CRITICAL image CVEs/)).toBeInTheDocument();
    expect(screen.getByText(/🟡 Missing health probes/)).toBeInTheDocument();
    expect(screen.queryByText(/⚪/)).not.toBeInTheDocument();
  });

  it('shows trend badge when available and warning badge when cluster scan is invalid', async () => {
    const api = makeMockApi({
      scan_id: 6,
      scope: 'cluster',
      valid: false,
      coverage: 0.35,
      overall_assessment: 'Incomplete scan data due to Kyverno timeout.',
      risk_level: 'high',
      top_priorities: [],
      remediation_phases: [],
      trend_prediction: 'improving',
      generated_at: '2026-12-25T02:05:00Z',
      latency_ms: 980,
    });

    render(
      <TestApiProvider apis={[[complianceApiRef, api]]}>
        <AISummaryPanel scanId={6} />
      </TestApiProvider>,
    );

    await waitFor(() => {
      expect(screen.getByTestId('ai-summary-invalid')).toHaveTextContent('coverage 35%');
    });
    expect(screen.getByTestId('ai-summary-trend')).toHaveTextContent('Improving');
  });
});

