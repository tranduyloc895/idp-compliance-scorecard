import { createApiRef } from '@backstage/core-plugin-api';
import type { ComplianceApi } from './ComplianceApi';

/**
 * ApiRef của Compliance Engine client. Tách khỏi ComplianceApi.ts vì file đó được
 * biên dịch độc lập (tsconfig.contract.json) cho scripts/contract-check.mjs,
 * không có dependency Backstage.
 */
export const complianceApiRef = createApiRef<ComplianceApi>({
  id: 'plugin.compliance-scorecard.service',
});
