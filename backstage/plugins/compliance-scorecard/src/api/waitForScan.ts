import type { ComplianceApi, ScanStatusResponse } from './ComplianceApi';

const sleep = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));

/** Hỏi trạng thái tới khi lần quét xong hoặc lỗi; hết giờ thì trả trạng thái cuối cùng. */
export async function waitForScan(
  client: Pick<ComplianceApi, 'getScan'>,
  scanId: number,
  { intervalMs = 1000, timeoutMs = 60_000 } = {},
): Promise<ScanStatusResponse> {
  const deadline = Date.now() + timeoutMs;
  for (;;) {
    const scan = await client.getScan(scanId);
    if (scan.status === 'completed' || scan.status === 'failed' || Date.now() >= deadline) return scan;
    await sleep(intervalMs);
  }
}

/** Câu thông báo sau khi bấm Scan Now. */
export function scanMessage(scan: ScanStatusResponse): string {
  if (scan.status === 'failed') return `❌ Scan #${scan.scan_id} failed: ${scan.error_message ?? 'unknown error'}`;
  if (scan.status !== 'completed') return `⏳ Scan #${scan.scan_id} is still running. Refresh later.`;
  if (!scan.valid) return `⚠️ Scan #${scan.scan_id} is incomplete: ${scan.error_message ?? 'missing data'}`;
  return `✅ Scan #${scan.scan_id} completed`;
}
