import { useState, useEffect, useCallback } from 'react';
import type { FindingsQuery, FindingsResponse } from '../api/ComplianceApi';
import { useApi } from '@backstage/core-plugin-api';
import { complianceApiRef } from '../api/ref';

export type FindingFilters = FindingsQuery;

export interface UseFindingsResult {
  data: FindingsResponse | null;
  loading: boolean;
  error: string | null;
  filters: FindingFilters;
  setFilters: (f: FindingFilters) => void;
  refresh: () => void;
}

export function useFindings(initialFilters?: FindingFilters): UseFindingsResult {
  const client = useApi(complianceApiRef);
  const [data, setData] = useState<FindingsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filters, setFilters] = useState<FindingFilters>(initialFilters ?? {});

  const fetchData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const resp = await client.getFindings(filters);
      setData(resp);
    } catch (err: any) {
      setError(err?.message ?? 'Failed to load findings');
    } finally {
      setLoading(false);
    }
  }, [client, filters]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  return { data, loading, error, filters, setFilters, refresh: fetchData };
}
