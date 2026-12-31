#!/usr/bin/env node
// Kiểm tra response THẬT của Compliance Engine (do engine-smoke.sh lưu) đi qua
// lớp adapter của plugin Backstage và ra đúng kiểu component cần (audit 5.1).
//
//   node scripts/contract-check.mjs <evidence-dir>
//
// Yêu cầu: đã biên dịch adapter:
//   npx tsc -p backstage/plugins/compliance-scorecard/tsconfig.contract.json
import { createRequire } from 'node:module';
import { readFileSync, existsSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const adapters = require(join(root, 'backstage/plugins/compliance-scorecard/dist-contract/adapters.js'));

const dir = process.argv[2];
if (!dir) {
  console.error('usage: contract-check.mjs <evidence-dir>');
  process.exit(2);
}
const load = name => JSON.parse(readFileSync(join(dir, name), 'utf8'));

let failures = 0;
const check = (cond, msg) => {
  if (cond) {
    console.log(`  ok   ${msg}`);
  } else {
    console.log(`  FAIL ${msg}`);
    failures += 1;
  }
};
const isNum = v => typeof v === 'number' && Number.isFinite(v);
const isStr = v => typeof v === 'string';
const isNumOrNull = v => v === null || isNum(v);
const DOMAIN_STATUS = ['ok', 'missing', 'error', 'not_applicable'];
// Audit 5.2: score có mặt khi và chỉ khi domain có dữ liệu
const domainConsistent = d =>
  isStr(d.domain) && DOMAIN_STATUS.includes(d.status) && isNum(d.weight) &&
  (d.status === 'ok' ? isNum(d.score) : d.score === null);
const scoreShape = (s, scope) =>
  s.scope === scope && isNum(s.coverage) && s.coverage >= 0 && s.coverage <= 1 &&
  typeof s.valid === 'boolean' && isNumOrNull(s.overall_score) &&
  typeof s.sources === 'object' && typeof s.source_counts === 'object' &&
  Array.isArray(s.domains) && s.domains.length === 4 && s.domains.every(domainConsistent);

console.log('scan.json -> ScanStatusResponse');
const scanStatus = adapters.toScanStatus(load('scan.json'));
check(scanStatus.status === 'completed' && scanStatus.valid === true, 'scan status completed, valid');
check(scanStatus.error_message === null, 'error_message null for a valid scan');

console.log('scores.json -> ScoresResponse');
const scores = adapters.toScoresResponse(load('scores.json'));
check(isNum(scores.overall_score), 'overall_score is number');
check(['excellent', 'good', 'fair', 'poor'].includes(scores.classification), 'classification enum');
check(Array.isArray(scores.domains) && scores.domains.length === 4, '4 domains');
check(scores.domains.every(domainConsistent), 'domain fields (status ok <=> score number)');
check(scoreShape(scores, 'cluster'), 'scope=cluster, coverage, valid, sources');
check(scores.valid === true && scores.coverage === 1, 'fixture cluster scan is valid with full coverage');
check(!('cached' in scores), 'cached flag stripped');

console.log('history.json -> ScoreHistoryPoint[]');
const history = adapters.toHistory(load('history.json'));
check(Array.isArray(history) && history.length >= 1, 'history is non-empty array');
check(history.every(h => isNumOrNull(h.overall_score) && isStr(h.scanned_at) && isNum(h.scan_id)), 'history point fields');

console.log('workloads.json -> WorkloadScoresResponse');
const wl = adapters.toWorkloadScores(load('workloads.json'));
check(isNum(wl.scan_id) && isStr(wl.namespace), 'scan_id, namespace');
check(Array.isArray(wl.workloads) && wl.workloads.length === 3, '3 workload scores (A/B/C)');
check(wl.workloads.every(w => scoreShape(w, 'workload') && isStr(w.workload_kind) && isStr(w.workload_name)), 'workload score shape');
check(wl.workloads.every(w => !('cached' in w)), 'cached flag stripped');

console.log('infrastructure.json -> ScoresResponse');
const infra = adapters.toScoresResponse(load('infrastructure.json'));
check(scoreShape(infra, 'infrastructure') && infra.namespace === null, 'scope=infrastructure, namespace null');

console.log('findings.json -> FindingsResponse');
const findings = adapters.toFindingsResponse(load('findings.json'));
check(Array.isArray(findings.items) && findings.items.length > 0, 'items non-empty');
check(isNum(findings.total) && findings.total >= findings.items.length, 'total >= items');
const f = findings.items[0];
check(isNum(f.id), 'finding.id (DB id) is number');
check(isStr(f.finding_id), 'finding.finding_id is string');
check(f.resource && isStr(f.resource.kind) && isStr(f.resource.name), 'finding.resource object');
check(['kyverno', 'trivy', 'kube-bench'].includes(f.source), 'finding.source enum');
// P2: findings.json lấy finding_type=check; CVE chi tiết nằm ở findings-vulnerability.json
check(findings.items.every(i => i.finding_type === 'check'), 'finding.finding_type = check (finding_type=check)');
check(findings.items.some(i => i.source === 'trivy'), 'trivy image checks present among checks');
check(
  findings.items.every(i => i.severity_source === null || isStr(i.severity_source)),
  'finding.severity_source is string|null',
);
check(
  findings.items
    .filter(i => i.source === 'trivy')
    .every(i => ['trivy', 'cvss_fallback'].includes(i.severity_source)),
  'trivy check findings expose severity_source (trivy|cvss_fallback)',
);
check(
  findings.items.every(i => i.metadata === null || (typeof i.metadata === 'object' && !Array.isArray(i.metadata))),
  'finding.metadata is object|null',
);
const vulns = adapters.toFindingsResponse(load('findings-vulnerability.json'));
check(vulns.total > 0 && vulns.items.every(i => i.finding_type === 'vulnerability' && i.source === 'trivy'),
  'findings-vulnerability.json -> finding_type = vulnerability, source trivy');
check(
  vulns.items.every(i => ['trivy', 'cvss_fallback'].includes(i.severity_source)),
  'trivy vulnerability findings expose severity_source',
);
check(findings.items.every(i => i.workload === null || (isStr(i.workload.kind) && isStr(i.workload.name))), 'finding.workload object|null');
check(findings.items.some(i => i.workload !== null), 'some findings attributed to a workload');

if (existsSync(join(dir, 'recommendation.json'))) {
  console.log('recommendation.json -> RuleRecommendation');
  const rec = adapters.toRuleRecommendation(load('recommendation.json'));
  check(isStr(rec.rule_id) && rec.rule_id.length > 0, 'rule_id');
  check(rec.policy === rec.rule_id, 'policy mirrors rule_id');
  check(isStr(rec.fix) && rec.fix.length > 0, 'fix (from fix_description)');
  check(isStr(rec.yaml_fix), 'yaml_fix');
  check(rec.diff !== null && isStr(rec.diff.status), 'diff status known to the plugin');
  check(rec.diff?.status !== 'changed' || /^[+-]/m.test(rec.diff.text ?? ''), 'changed diff has +/- lines');
} else {
  console.log('  FAIL recommendation.json missing');
  failures += 1;
}

console.log('AISummary / RemediationPlan contract -> AISummaryResponse / RemediationPlanResponse');
const rawSummarySample = existsSync(join(dir, 'ai-summary.json'))
  ? load('ai-summary.json')
  : {
      scan_id: scores.scan_id,
      scope: 'cluster',
      valid: scores.valid,
      coverage: scores.coverage,
      overall_assessment: 'Cluster security assessment sample.',
      risk_level: 'high',
      top_priorities: [
        {
          finding_id: f.finding_id,
          title: f.title,
          severity: 'HIGH',
          fix_summary: 'Apply remediation patch',
          estimated_effort: '15m',
        },
      ],
      remediation_phases: [
        {
          phase: 'this_sprint',
          description: 'Address high findings',
          finding_ids: [f.finding_id],
          total_estimated_effort: '1h',
        },
      ],
      trend_prediction: null,
      generated_at: '2026-12-25T00:00:00Z',
      latency_ms: 420.5,
      model: 'gemini-3.5-flash-lite',
    };
const aiSummary = adapters.toAISummaryResponse(rawSummarySample);
check(aiSummary.scope === 'cluster', 'aiSummary.scope = cluster');
check(aiSummary.scan_id === null || isNum(aiSummary.scan_id), 'aiSummary.scan_id is number|null');
check(typeof aiSummary.valid === 'boolean' && isNum(aiSummary.coverage), 'aiSummary.valid & coverage');
check(
  aiSummary.trend_prediction === null ||
    ['improving', 'stable', 'declining'].includes(aiSummary.trend_prediction),
  'aiSummary.trend_prediction is enum|null',
);
check(
  aiSummary.top_priorities.every(p => p.severity === p.severity.toLowerCase()),
  'aiSummary.top_priorities[*].severity normalized lowercase',
);

const aiPlan = adapters.toRemediationPlanResponse({
  scan_id: scores.scan_id,
  scope: 'cluster',
  valid: scores.valid,
  coverage: scores.coverage,
  phases: [
    {
      phase: 'immediate',
      description: 'Fix critical checks',
      finding_ids: [f.finding_id],
      total_estimated_effort: '30m',
    },
  ],
  total_findings: 1,
  total_estimated_effort: '30m',
  generated_at: '2026-12-25T00:00:00Z',
});
check(aiPlan.scope === 'cluster' && isNum(aiPlan.scan_id), 'aiPlan.scope = cluster & scan_id');
check(typeof aiPlan.valid === 'boolean' && isNum(aiPlan.coverage), 'aiPlan.valid & coverage');

if (failures > 0) {
  console.error(`contract-check: ${failures} failure(s)`);
  process.exit(1);
}
console.log('contract-check: OK');
