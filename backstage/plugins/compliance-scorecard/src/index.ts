/**
 * @internal/plugin-compliance-scorecard — Public API exports
 */
export {
  plugin as complianceScorecardPlugin,
  CompliancePage,
  EntityComplianceCard,
} from './plugin';
export { complianceApiRef } from './api/ref';
export { ComplianceClient } from './api/ComplianceClient';
export {
  COMPLIANCE_WORKLOAD_ANNOTATION,
  parseWorkloadAnnotation,
} from './hooks/useEntityWorkloadScore';
export type {
  ComplianceApi,
  ScoresResponse,
  FindingsResponse,
  FindingsQuery,
  AISummaryResponse,
  WorkloadScoresResponse,
} from './api/ComplianceApi';
