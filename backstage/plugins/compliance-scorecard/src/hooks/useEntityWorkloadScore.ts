import { useCallback, useEffect, useState } from 'react';
import type { Entity } from '@backstage/catalog-model';
import { useApi } from '@backstage/core-plugin-api';
import type { ScoresResponse } from '../api/ComplianceApi';
import { ComplianceApiError } from '../api/ComplianceClient';
import { complianceApiRef } from '../api/ref';

export const COMPLIANCE_WORKLOAD_ANNOTATION = 'idp.compliance/workload';

export interface WorkloadTarget {
  namespace: string;
  workload: string;
}

/**
 * Parse annotation `idp.compliance/workload: <namespace>/<deployment>`.
 * Trả về null nếu thiếu hoặc sai định dạng.
 */
export function parseWorkloadAnnotation(entity: Entity): WorkloadTarget | null {
  const raw = entity.metadata.annotations?.[COMPLIANCE_WORKLOAD_ANNOTATION];
  if (!raw) return null;
  const parts = raw.trim().split('/');
  if (parts.length !== 2) return null;
  const namespace = parts[0].trim();
  const workload = parts[1].trim();
  if (!namespace || !workload) return null;
  return { namespace, workload };
}

export interface UseEntityWorkloadScoreResult {
  target: WorkloadTarget | null;
  score: ScoresResponse | null;
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

/**
 * Đọc điểm compliance của đúng workload gắn trên entity qua annotation
 * `idp.compliance/workload` (gọi GET /scores/workloads?namespace=<ns>).
 * Không fallback sang điểm cluster khi thiếu dữ liệu hoặc 404.
 */
export function useEntityWorkloadScore(entity: Entity): UseEntityWorkloadScoreResult {
  const client = useApi(complianceApiRef);
  const parsed = parseWorkloadAnnotation(entity);
  const namespace = parsed?.namespace ?? null;
  const workload = parsed?.workload ?? null;

  const [score, setScore] = useState<ScoresResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(Boolean(namespace && workload));
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  const refresh = useCallback(() => setTick(t => t + 1), []);

  useEffect(() => {
    if (!namespace || !workload) {
      setScore(null);
      setError(null);
      setLoading(false);
      return undefined;
    }

    let cancelled = false;
    setLoading(true);
    setError(null);

    client
      .getWorkloadScores(namespace)
      .then(res => {
        if (cancelled) return;
        const match = res.workloads.find(w => w.workload_name === workload) ?? null;
        setScore(match);
      })
      .catch(err => {
        if (cancelled) return;
        // 404 = namespace chưa có điểm workload: trả về no-data, không thay bằng điểm cluster.
        if (err instanceof ComplianceApiError && err.status === 404) {
          setScore(null);
          setError(null);
          return;
        }
        setScore(null);
        setError(err instanceof Error ? err.message : 'Failed to load compliance score');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [client, namespace, workload, tick]);

  return {
    target: namespace && workload ? { namespace, workload } : null,
    score,
    loading,
    error,
    refresh,
  };
}

