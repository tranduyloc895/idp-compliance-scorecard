import '@testing-library/jest-dom';
import { TestApiProvider } from '@backstage/test-utils';
import { fireEvent, render, screen, within } from '@testing-library/react';
import type { AIRecommendation, ComplianceApi, Finding, RuleRecommendation } from '../../api/ComplianceApi';
import { complianceApiRef } from '../../api/ref';
import { RecommendationPanel } from './RecommendationPanel';

const finding = {
  id: 7,
  finding_id: 'KYV-drop-all-capabilities-0123abcd',
  scan_id: 3,
  severity: 'high',
} as Finding;

const rule: RuleRecommendation = {
  finding_id: finding.finding_id,
  rule_id: 'WS-004',
  policy: 'WS-004',
  title: 'Drop capabilities',
  fix: 'Drop ALL capabilities',
  yaml_fix: 'kind: Deployment',
  diff: { status: 'changed', text: ' securityContext:\n+  capabilities:\n-  privileged: true' },
  reference: 'CIS 5.2.8',
  latency_ms: 0.5,
};

const ai = (over: Partial<AIRecommendation> = {}): AIRecommendation => ({
  finding_id: finding.finding_id,
  strategy_used: 'basic',
  model: 'gemini-3.5-flash-lite',
  root_cause: 'Capabilities are not dropped',
  yaml_fix: 'kind: Deployment',
  diff: { status: 'unchanged', text: null },
  impact_if_unfixed: 'x',
  cis_references: [],
  urgency: 'soon',
  confidence: 0.9,
  latency_ms: 1200,
  ...over,
});

function setup(api: Partial<ComplianceApi>) {
  render(
    <TestApiProvider apis={[[complianceApiRef, api as ComplianceApi]]}>
      <RecommendationPanel finding={finding} />
    </TestApiProvider>,
  );
}

describe('RecommendationPanel', () => {
  it('shows the diff of the rule-based patch', async () => {
    setup({ getRuleRecommendation: jest.fn().mockResolvedValue(rule) });
    fireEvent.click(screen.getByRole('button', { name: /Load Rule-based/ }));
    const diff = await screen.findByTestId('yaml-diff');
    expect(diff).toHaveAttribute('data-status', 'changed');
    expect(diff).toHaveTextContent('+ capabilities:');
    expect(diff).toHaveTextContent('are not collected');
  });

  it('fills all three compare columns without opening the other tabs first', async () => {
    const compareRecommendations = jest.fn().mockResolvedValue({
      rule_based: rule,
      basic: ai(),
      context_enriched: ai({ strategy_used: 'context_enriched', diff: { status: 'withheld', text: null } }),
    });
    setup({ compareRecommendations });
    fireEvent.click(screen.getByRole('tab', { name: /Compare/ }));
    fireEvent.click(screen.getByRole('button', { name: /3-way Comparison/ }));
    const grid = await screen.findByTestId('compare-grid');
    expect(within(grid).getByText('Drop ALL capabilities')).toBeInTheDocument();
    expect(within(grid).getAllByTestId('yaml-diff').map(d => d.getAttribute('data-status'))).toEqual([
      'changed',
      'unchanged',
      'withheld',
    ]);

    // Tab khác dùng lại kết quả, không gọi API lần nữa.
    fireEvent.click(screen.getByRole('tab', { name: /Rule-based/ }));
    expect(screen.getByTestId('rule-recommendation')).toHaveTextContent('WS-004');
    expect(compareRecommendations).toHaveBeenCalledTimes(1);
  });

  it('says which option failed instead of leaving a blank column', async () => {
    setup({
      compareRecommendations: jest
        .fn()
        .mockResolvedValue({ rule_based: null, basic: null, context_enriched: ai() }),
    });
    fireEvent.click(screen.getByRole('tab', { name: /Compare/ }));
    fireEvent.click(screen.getByRole('button', { name: /3-way Comparison/ }));
    const grid = await screen.findByTestId('compare-grid');
    expect(grid).toHaveTextContent('No matching rule');
    expect(grid).toHaveTextContent('AI recommendation failed');
  });
});
