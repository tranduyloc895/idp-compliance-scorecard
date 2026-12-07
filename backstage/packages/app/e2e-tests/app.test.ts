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
