import { useState, useCallback } from 'react';
import type { RuleRecommendation, AIRecommendation, AISummaryResponse } from '../api/ComplianceApi';
import { useApi } from '@backstage/core-plugin-api';
import { complianceApiRef } from '../api/ref';

export interface UseRecommendationResult {
  ruleRec: RuleRecommendation | null;
  basicRec: AIRecommendation | null;
  enrichedRec: AIRecommendation | null;
  aiSummary: AISummaryResponse | null;
  loading: boolean;
  error: string | null;
  loadForFinding: (findingDbId: number) => void;
  loadAISummary: () => void;
  compareAll: (findingDbId: number) => void;
}

export function useRecommendation(): UseRecommendationResult {
  const client = useApi(complianceApiRef);
  const [ruleRec, setRuleRec] = useState<RuleRecommendation | null>(null);
  const [basicRec, setBasicRec] = useState<AIRecommendation | null>(null);
  const [enrichedRec, setEnrichedRec] = useState<AIRecommendation | null>(null);
  const [aiSummary, setAISummary] = useState<AISummaryResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadForFinding = useCallback(async (findingDbId: number) => {
    setLoading(true);
    setError(null);
    try {
      const rule = await client.getRuleRecommendation(findingDbId);
      setRuleRec(rule);
    } catch (err: any) {
      setError(err?.message ?? 'Failed to load recommendation');
    } finally {
      setLoading(false);
    }
  }, [client]);

  const compareAll = useCallback(async (findingDbId: number) => {
    setLoading(true);
    setError(null);
    try {
      const { basic, context_enriched } = await client.compareRecommendations(findingDbId);
      setBasicRec(basic);
      setEnrichedRec(context_enriched);
    } catch (err: any) {
      setError(err?.message ?? 'Failed to compare recommendations');
    } finally {
      setLoading(false);
    }
  }, [client]);

  const loadAISummary = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const summary = await client.getAISummary();
      setAISummary(summary);
    } catch (err: any) {
      setError(err?.message ?? 'Failed to load AI summary');
    } finally {
      setLoading(false);
    }
  }, [client]);

  return {
    ruleRec,
    basicRec,
    enrichedRec,
    aiSummary,
    loading,
    error,
    loadForFinding,
    loadAISummary,
    compareAll,
  };
}
