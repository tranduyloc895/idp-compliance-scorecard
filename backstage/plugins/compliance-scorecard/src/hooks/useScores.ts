import { useState, useEffect, useCallback } from 'react';
import type { ScoreHistoryPoint, ScoresResponse } from '../api/ComplianceApi';
import { useApi } from '@backstage/core-plugin-api';
import { complianceApiRef } from '../api/ref';

export interface UseScoresResult {
  scores: ScoresResponse | null;
  history: ScoreHistoryPoint[];
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

export function useScores(): UseScoresResult {
  const client = useApi(complianceApiRef);
  const [scores, setScores] = useState<ScoresResponse | null>(null);
  const [history, setHistory] = useState<ScoreHistoryPoint[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [latest, hist] = await Promise.all([
        client.getLatestScores(),
        client.getScoreHistory(10),
      ]);
      setScores(latest);
      setHistory(hist);
    } catch (err: any) {
      setError(err?.message ?? 'Failed to load scores');
    } finally {
      setLoading(false);
    }
  }, [client]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  return { scores, history, loading, error, refresh: fetchData };
}
