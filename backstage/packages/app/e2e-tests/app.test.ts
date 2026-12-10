/*
 * E2E dashboard tuân thủ (chạy trong CI bởi scripts/backstage-e2e.sh, hoặc với Backstage thật):
 *   PLAYWRIGHT_URL=http://<host>:7007 E2E_EVIDENCE_DIR=<dir> yarn test:e2e
 *
 * Kiểm: đăng nhập guest, catalog, trang /compliance (điểm cluster, 3 workload, hạ tầng),
 * lọc finding theo workload, recommendation rule-based, card trên EntityPage, template ở Create.
 * Mọi request proxy /api/proxy/compliance-engine (trừ /ai/*) phải 200; ghi console + network.
 */
import { test, expect, Page } from '@playwright/test';
// Test Playwright chạy trên Node, không phải bundle frontend.
// eslint-disable-next-line no-restricted-imports
import { mkdirSync, writeFileSync } from 'fs';
// eslint-disable-next-line no-restricted-imports
import { join } from 'path';

const EVIDENCE = process.env.E2E_EVIDENCE_DIR ?? 'e2e-test-report/evidence';
const NS = process.env.E2E_WORKLOAD_NAMESPACE ?? 'compliance-test';
const WORKLOADS = (process.env.E2E_WORKLOADS ?? 'workload-a-poor,workload-b-excellent,workload-c-fair').split(',');
const FILTER_WORKLOAD = process.env.E2E_FILTER_WORKLOAD ?? 'workload-a-poor';

mkdirSync(EVIDENCE, { recursive: true });

async function shot(page: Page, name: string) {
  await page.screenshot({ path: join(EVIDENCE, `${name}.png`), fullPage: true });
}

test('compliance dashboard renders engine data', async ({ page }) => {
  test.setTimeout(180_000);
  const consoleLines: string[] = [];
  const proxy: { status: number; url: string }[] = [];
  // Console "Failed to load resource" không ghi URL: lưu mọi response >= 400 để truy nguồn.
  const httpErrors: { status: number; method: string; url: string }[] = [];
  page.on('console', m => consoleLines.push(`[${m.type()}] ${m.text()}`));
  page.on('pageerror', e => consoleLines.push(`[pageerror] ${e.message}`));
  page.on('response', r => {
    if (r.url().includes('/api/proxy/compliance-engine')) proxy.push({ status: r.status(), url: r.url() });
    if (r.status() >= 400) httpErrors.push({ status: r.status(), method: r.request().method(), url: r.url() });
  });

  // EC2 lab chạy HTTP trên IP, không phải secure context: trình duyệt không có
  // crypto.randomUUID và crypto.subtle. localhost luôn là secure context, nên gỡ hai API này
  // trước khi app tải để giả lập (lab 2026-12-07: trang trắng sau khi đăng nhập guest).
  await page.addInitScript(() => {
    Reflect.deleteProperty(Crypto.prototype, 'randomUUID');
    Reflect.deleteProperty(Crypto.prototype, 'subtle');
  });

  try {
    // 1. Guest sign-in + catalog
    await page.goto('/');
    const enter = page.getByRole('button', { name: 'Enter' });
    await expect(enter).toBeVisible({ timeout: 60_000 });
    await enter.click();
    await expect(page.getByText('Retail Store Platform Catalog')).toBeVisible({ timeout: 30_000 });
    // API gốc đã bị gỡ ở trên, nên 'function' ở đây là polyfill của app.
    expect(await page.evaluate(() => typeof crypto.randomUUID)).toBe('function');
    // Số entity catalog được kiểm qua API trong scripts/backstage-e2e.sh.
    await shot(page, '01-catalog');

    // 2. Dashboard: cluster score, workload + infrastructure cards
    await page.goto('/compliance');
    const panel = page.getByTestId('workload-scores-panel');
    await expect(panel).toBeVisible({ timeout: 60_000 });
    await expect(panel).toContainText(NS);
    for (const w of WORKLOADS) {
      await expect(page.getByTestId(`score-card-${w}`)).toBeVisible();
    }
    await expect(page.getByTestId('score-card-infrastructure')).toBeVisible();
    await shot(page, '02-compliance-overview');

    // 3. Filter findings by workload
    // Đăng ký chờ response TRƯỚC khi click (request có thể xong trước khi kịp chờ).
    // Request phải có scan_id: thiếu nó engine trả finding của mọi scan (lab 2026-12-07).
    const filtered = page.waitForResponse(
      r =>
        r.url().includes(`workload=${FILTER_WORKLOAD}`) &&
        r.url().includes('scan_id=') &&
        r.status() === 200,
    );
    await page.getByTestId(`score-card-${FILTER_WORKLOAD}`).click();
    await filtered;
    await expect(page.getByText(`workload: ${FILTER_WORKLOAD}`).first()).toBeVisible();
    const rows = page.getByTestId('findings-panel').locator('tbody tr');
    await expect(rows.first()).toBeVisible({ timeout: 30_000 });
    await shot(page, '03-findings-filtered');

    // 4. Rule-based recommendation for a FAIL finding of that workload
    const failRow = rows.filter({ hasText: /fail/i }).first();
    await failRow.click();
    await page.getByRole('button', { name: /Load Rule-based Recommendation/i }).click();
    await expect(page.getByTestId('rule-recommendation')).toBeVisible({ timeout: 30_000 });
    await shot(page, '04-recommendation');

    // 5. Entity page card
    const entityScores = page.waitForResponse(
      r => r.url().endsWith('/api/proxy/compliance-engine/scores') && r.status() === 200,
    );
    await page.goto('/catalog/default/component/ui');
    await entityScores;
    const score = page.getByTestId('entity-compliance-score');
    await expect(score).toBeVisible({ timeout: 30_000 });
    await score.scrollIntoViewIfNeeded();
    await shot(page, '05-entity-ui');

    // 6. Golden Path template in Create (audit #26)
    await page.goto('/create');
    await expect(page.getByText('Create a New Microservice')).toBeVisible({ timeout: 30_000 });
    await shot(page, '06-create');
  } finally {
    writeFileSync(join(EVIDENCE, 'console.txt'), `${consoleLines.join('\n')}\n`);
    writeFileSync(join(EVIDENCE, 'proxy-requests.json'), `${JSON.stringify(proxy, null, 2)}\n`);
    writeFileSync(join(EVIDENCE, 'http-errors.json'), `${JSON.stringify(httpErrors, null, 2)}\n`);
  }

  const bad = proxy.filter(p => p.status !== 200 && !p.url.includes('/ai/'));
  expect(bad, `non-200 proxy responses: ${JSON.stringify(bad)}`).toEqual([]);
  const pluginErrors = consoleLines.filter(
    l => /^\[(error|pageerror)\]/.test(l) && /compliance|proxy/i.test(l) && !/\/ai\//.test(l),
  );
  expect(pluginErrors, pluginErrors.join('\n')).toEqual([]);
});

// Fixture scan không hợp lệ: đúng trạng thái lab 2026-12-07 lúc 05:00–05:15 UTC (scan 4,
// CronJob). API server trả 429 cho Kyverno nên chỉ kube-bench ok: coverage 0.35, overall
// 28.75 chỉ là điểm Cluster Security. Số liệu lấy từ docs/evidence/backstage/
// 20261207T035224Z-eks/engine/{scores,scores-history}.json (lịch sử scan 2–4).
const noData = (domain: string, weight: number) => ({
  domain,
  status: 'error',
  score: null,
  weight,
  total_checks: 0,
  passed: 0,
  failed: 0,
  warned: 0,
  critical_count: 0,
  high_count: 0,
  medium_count: 0,
  low_count: 0,
});
const INVALID_SCAN_4 = {
  scan_id: 4,
  overall_score: 28.75,
  classification: 'poor',
  scanned_at: '2026-12-07T05:00:03.338605',
  namespace: null,
  scope: 'cluster',
  workload_kind: null,
  workload_name: null,
  coverage: 0.35,
  valid: false,
  sources: { 'kube-bench': 'ok', kyverno: 'error', trivy: 'ok' },
  source_counts: { 'kube-bench': 16 },
  total_findings: 16,
  total_passed: 7,
  total_failed: 3,
  critical_violations: 0,
  high_violations: 3,
  domains: [
    {
      domain: 'cluster_security',
      status: 'ok',
      score: 28.75,
      weight: 0.35,
      total_checks: 16,
      passed: 7,
      failed: 3,
      warned: 6,
      critical_count: 0,
      high_count: 3,
      medium_count: 0,
      low_count: 0,
    },
    noData('workload_security', 0.35),
    noData('supply_chain', 0.2),
    noData('platform_config', 0.1),
  ],
};
const HISTORY_SCANS_2_TO_4 = {
  history: [
    { scan_id: 2, overall_score: 17.9, classification: 'poor', scanned_at: '2026-12-07T04:00:13.733013', total_findings: 4846, total_failed: 4489, coverage: 1.0, valid: true },
    { scan_id: 3, overall_score: 18.46, classification: 'poor', scanned_at: '2026-12-07T04:30:03.945017', total_findings: 4804, total_failed: 4472, coverage: 1.0, valid: true },
    { scan_id: 4, overall_score: 28.75, classification: 'poor', scanned_at: '2026-12-07T05:00:03.338605', total_findings: 4329, total_failed: 4316, coverage: 0.35, valid: false },
  ],
  count: 3,
};

test('invalid scan is shown as invalid, not as a cluster score', async ({ page }) => {
  test.setTimeout(120_000);
  const json = (body: unknown) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) });
  await page.route(/\/api\/proxy\/compliance-engine\/scores$/, route => route.fulfill(json(INVALID_SCAN_4)));
  await page.route(/\/api\/proxy\/compliance-engine\/scores\/history/, route =>
    route.fulfill(json(HISTORY_SCANS_2_TO_4)),
  );

  await page.goto('/');
  const enter = page.getByRole('button', { name: 'Enter' });
  await expect(enter).toBeVisible({ timeout: 60_000 });
  await enter.click();
  await expect(page.getByText('Retail Store Platform Catalog')).toBeVisible({ timeout: 30_000 });

  await page.goto('/compliance');
  // Thẻ cluster: không hiện 29/100 Poor, mà "Invalid scan" + nguồn thiếu
  const invalid = page.getByTestId('score-invalid');
  await expect(invalid).toBeVisible({ timeout: 60_000 });
  await expect(invalid).toContainText('coverage 35%');
  await expect(page.getByText(/Missing data: kyverno \(error\)/)).toBeVisible();
  await expect(page.getByText('—', { exact: true }).first()).toBeVisible();
  // Domain Breakdown: miền lỗi là "no data", không phải thanh 0
  await expect(page.getByTestId('domain-no-data')).toContainText('Workload Security (error)');
  await expect(page.getByTestId('domain-no-data')).toContainText('Supply Chain (error)');
  // Trend: scan 4 không được vẽ như một điểm
  await expect(page.getByTestId('trend-invalid-scans')).toContainText('#4');
  await shot(page, '07-invalid-scan');
});
