import { useState, useEffect, useCallback } from 'react';
import type { FindingsQuery, FindingsResponse } from '../api/ComplianceApi';
import { useApi } from '@backstage/core-plugin-api';
import { complianceApiRef } from '../api/ref';

export type FindingFilters = FindingsQuery;

export interface UseFindingsResult {
  data: FindingsResponse | null;
  loading: boolean;
  error: string | null;
  refresh: () => void;
}

/**
 * `filters = null`: chưa biết scan đang hiển thị (điểm đang tải) → chưa gọi API.
 * Trước đây hook gọi `/findings?limit=200` (không scan_id) ngay khi trang tải, rồi
 * gọi lại khi có scan_id: request đầu thừa và trả finding của mọi scan.
 */
export function useFindings(filters: FindingFilters | null): UseFindingsResult {
  const client = useApi(complianceApiRef);
  const [data, setData] = useState<FindingsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  // So sánh theo giá trị: object filter mới mỗi lần render không gây gọi lại
  const key = filters === null ? null : JSON.stringify(filters);

  const fetchData = useCallback(async () => {
    if (key === null) return;
    setLoading(true);
    setError(null);
    try {
      const resp = await client.getFindings(JSON.parse(key) as FindingFilters);
      setData(resp);
    } catch (err: any) {
      setError(err?.message ?? 'Failed to load findings');
    } finally {
      setLoading(false);
    }
  }, [client, key]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  return { data, loading, error, refresh: fetchData };
}
