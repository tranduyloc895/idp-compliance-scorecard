import { useCallback, useEffect, useState } from 'react';
import { configApiRef, useApi } from '@backstage/core-plugin-api';
import type { ScoresResponse, WorkloadScoresResponse } from '../api/ComplianceApi';
import { ComplianceApiError } from '../api/ComplianceClient';
import { complianceApiRef } from '../api/ref';

export const DEFAULT_WORKLOAD_NAMESPACE = 'compliance-test';

export interface UseWorkloadScoresResult {
  namespace: string;
  /** null: chưa có scan nào có điểm workload cho namespace (404) */
  workloads: WorkloadScoresResponse | null;
  /** null: chưa có điểm hạ tầng (404) */
  infrastructure: ScoresResponse | null;
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

async function orNullOn404<T>(p: Promise<T>): Promise<T | null> {
  try {
    return await p;
  } catch (e) {
    if (e instanceof ComplianceApiError && e.status === 404) return null;
    throw e;
  }
}

/** Điểm theo workload (audit 5.3) và điểm hạ tầng (kube-bench) của scan mới nhất. */
export function useWorkloadScores(): UseWorkloadScoresResult {
  const client = useApi(complianceApiRef);
  const config = useApi(configApiRef);
  const namespace =
    config.getOptionalString('compliance.workloadNamespace') ?? DEFAULT_WORKLOAD_NAMESPACE;
  const [workloads, setWorkloads] = useState<WorkloadScoresResponse | null>(null);
  const [infrastructure, setInfrastructure] = useState<ScoresResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [w, infra] = await Promise.all([
        orNullOn404(client.getWorkloadScores(namespace)),
        orNullOn404(client.getInfrastructureScores()),
      ]);
      setWorkloads(w);
      setInfrastructure(infra);
    } catch (err: any) {
      setError(err?.message ?? 'Failed to load workload scores');
    } finally {
      setLoading(false);
    }
  }, [client, namespace]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  return { namespace, workloads, infrastructure, loading, error, refresh: fetchData };
}
