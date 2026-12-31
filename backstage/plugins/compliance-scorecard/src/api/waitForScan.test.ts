import type { ScanStatusResponse } from './ComplianceApi';
import { toPatchDiff } from './adapters';
import { scanMessage, waitForScan } from './waitForScan';

const scan = (over: Partial<ScanStatusResponse>): ScanStatusResponse => ({
  scan_id: 9,
  status: 'completed',
  valid: true,
  error_message: null,
  ...over,
});

describe('waitForScan', () => {
  it('polls until the scan completes', async () => {
    const getScan = jest
      .fn()
      .mockResolvedValueOnce(scan({ status: 'pending', valid: null }))
      .mockResolvedValueOnce(scan({ status: 'running', valid: null }))
      .mockResolvedValue(scan({}));
    await expect(waitForScan({ getScan }, 9, { intervalMs: 1 })).resolves.toMatchObject({ status: 'completed' });
    expect(getScan).toHaveBeenCalledTimes(3);
  });

  it('returns the last status when time runs out', async () => {
    const getScan = jest.fn().mockResolvedValue(scan({ status: 'running', valid: null }));
    await expect(waitForScan({ getScan }, 9, { intervalMs: 1, timeoutMs: 5 })).resolves.toMatchObject({
      status: 'running',
    });
  });

  it('reports failed and incomplete scans', () => {
    expect(scanMessage(scan({ status: 'failed', error_message: 'K8s client not available' }))).toContain(
      'failed: K8s client not available',
    );
    expect(scanMessage(scan({ valid: false, error_message: 'kyverno: error' }))).toContain('incomplete');
    expect(scanMessage(scan({ status: 'running', valid: null }))).toContain('still running');
    expect(scanMessage(scan({}))).toBe('✅ Scan #9 completed');
  });
});

describe('toPatchDiff', () => {
  it('ignores a missing or unknown diff', () => {
    expect(toPatchDiff(undefined)).toBeNull();
    expect(toPatchDiff({ status: 'something-new', text: 'x' })).toBeNull();
    expect(toPatchDiff({ status: 'changed', text: '+a' })).toEqual({ status: 'changed', text: '+a' });
  });
});
