/**
 * CompliancePage — Main compliance dashboard.
 *
 * Layout:
 *   1. AI Summary Panel (AI executive assessment)
 *   2. Score Overview + Domain Breakdown (side-by-side)
 *   3. Score Trend (line chart)
 *   4. Findings Table (sortable, filterable)
 *   5. Recommendation Panel (Rule + AI Basic + AI Enriched + Compare)
 */

import { useMemo, useState } from 'react';
import { makeStyles } from '@material-ui/core/styles';
import {
  Box,
  Grid,
  Typography,
  Button,
  Paper,
  CircularProgress,
  Snackbar,
  Chip,
} from '@material-ui/core';
import RefreshIcon from '@material-ui/icons/Refresh';
import SecurityIcon from '@material-ui/icons/Security';
import { useScores } from '../../hooks/useScores';
import { useFindings } from '../../hooks/useFindings';
import type { FindingFilters } from '../../hooks/useFindings';
import { ScoreOverview } from '../ScoreOverview/ScoreOverview';
import { DomainBreakdown } from '../DomainBreakdown/DomainBreakdown';
import { FindingsTable } from '../FindingsTable/FindingsTable';
import { ScoreTrend } from '../ScoreTrend/ScoreTrend';
import { RecommendationPanel } from '../RecommendationPanel/RecommendationPanel';
import { AISummaryPanel } from '../AISummaryPanel/AISummaryPanel';
import { WorkloadScoresPanel } from '../WorkloadScoresPanel/WorkloadScoresPanel';
import { useWorkloadScores } from '../../hooks/useWorkloadScores';
import { useApi } from '@backstage/core-plugin-api';
import { complianceApiRef } from '../../api/ref';
import type { Finding } from '../../api/ComplianceApi';
import { scanMessage, waitForScan } from '../../api/waitForScan';

const useStyles = makeStyles(theme => ({
  root: {
    background: '#020817',
    minHeight: '100vh',
    padding: theme.spacing(3),
  },
  pageHeader: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: theme.spacing(3),
  },
  pageTitle: {
    display: 'flex',
    alignItems: 'center',
    gap: theme.spacing(1.5),
    color: '#f1f5f9',
    fontWeight: 700,
  },
  titleIcon: {
    color: '#6366f1',
    fontSize: 28,
  },
  scanBtn: {
    background: '#6366f1',
    color: '#fff',
    fontWeight: 600,
    borderRadius: 8,
    padding: theme.spacing(0.75, 2),
    '&:hover': { background: '#4f46e5' },
  },
  panel: {
    background: '#0f172a',
    border: '1px solid #1e293b',
    borderRadius: 12,
    height: '100%',
  },
  loadingCenter: {
    display: 'flex',
    justifyContent: 'center',
    alignItems: 'center',
    minHeight: 300,
    flexDirection: 'column',
    gap: theme.spacing(2),
  },
  errorText: {
    color: '#f87171',
    textAlign: 'center' as const,
    padding: theme.spacing(4),
  },
}));

export function CompliancePage() {
  const client = useApi(complianceApiRef);
  const classes = useStyles();
  const { scores, history, loading: scoresLoading, error: scoresError, refresh: refreshScores } = useScores();
  const wl = useWorkloadScores();
  const [selectedWorkload, setSelectedWorkload] = useState<string | null>(null);
  const [selectedFinding, setSelectedFinding] = useState<Finding | null>(null);

  // GET /findings không có scan_id trả finding của MỌI scan, và engine tự scan 30 phút một lần:
  // lab 2026-12-07 bảng hiện 105 dòng cho workload A (35 finding × 3 scan). Luôn lọc theo đúng
  // scan đang hiển thị điểm: scan của điểm workload khi lọc theo workload, scan của điểm
  // cluster khi không lọc. Chưa có scan tương ứng (404) thì không gửi scan_id.
  // Khi điểm còn đang tải thì chưa biết scan nào → chưa gọi /findings (null).
  const clusterScanId = scores?.scan_id;
  const workloadScanId = wl.workloads?.scan_id;
  const workloadNamespace = wl.namespace;
  const findingFilters = useMemo<FindingFilters | null>(() => {
    if (selectedWorkload) {
      if (wl.loading) return null;
      return { namespace: workloadNamespace, workload: selectedWorkload, scan_id: workloadScanId, limit: 200 };
    }
    if (scoresLoading) return null;
    return { scan_id: clusterScanId, limit: 200 };
  }, [selectedWorkload, wl.loading, scoresLoading, clusterScanId, workloadScanId, workloadNamespace]);
  const {
    data: findingsData,
    loading: findingsLoading,
    error: findingsError,
    refresh: refreshFindings,
  } = useFindings(findingFilters);

  // Lọc finding theo workload (GET /findings?namespace=&workload=&scan_id=), bỏ lọc khi bấm lại.
  const selectWorkload = (name: string | null) => {
    setSelectedWorkload(name);
    setSelectedFinding(null);
  };
  const [scanning, setScanning] = useState(false);
  const [snackMsg, setSnackMsg] = useState('');

  const handleScan = async () => {
    setScanning(true);
    try {
      const { scan_id } = await client.triggerScan();
      const scan = await waitForScan(client, scan_id);
      setSnackMsg(scanMessage(scan));
      if (scan.status === 'completed') {
        refreshScores();
        refreshFindings();
        wl.refresh();
      }
    } catch (e: any) {
      setSnackMsg(`❌ Scan failed: ${e?.message}`);
    } finally {
      setScanning(false);
    }
  };

  if (scoresLoading) {
    return (
      <Box className={classes.root}>
        <Box className={classes.loadingCenter}>
          <CircularProgress style={{ color: '#6366f1' }} size={48} />
          <Typography style={{ color: '#94a3b8' }}>Loading compliance data...</Typography>
        </Box>
      </Box>
    );
  }

  if (scoresError) {
    return (
      <Box className={classes.root}>
        <Typography className={classes.errorText}>
          ⚠️ Failed to load compliance data: {scoresError}
        </Typography>
        <Box display="flex" justifyContent="center">
          <Button onClick={refreshScores} style={{ color: '#6366f1' }}>Retry</Button>
        </Box>
      </Box>
    );
  }

  return (
    <Box className={classes.root}>
      {/* Page Header */}
      <Box className={classes.pageHeader}>
        <Box className={classes.pageTitle}>
          <SecurityIcon className={classes.titleIcon} />
          <Box>
            <Typography variant="h5" style={{ color: '#f1f5f9', fontWeight: 700 }}>
              Compliance Scorecard
            </Typography>
            <Typography variant="caption" style={{ color: '#64748b' }}>
              Kubernetes security posture — Kyverno · Trivy · kube-bench
            </Typography>
          </Box>
        </Box>
        <Button
          variant="contained"
          className={classes.scanBtn}
          startIcon={scanning ? <CircularProgress size={16} style={{ color: '#fff' }} /> : <RefreshIcon />}
          onClick={handleScan}
          disabled={scanning}
        >
          {scanning ? 'Scanning...' : '🔄 Scan Now'}
        </Button>
      </Box>

      {/* Empty state: DB chưa có scan (GET /scores trả 404) */}
      {!scores && (
        <Box className={classes.loadingCenter}>
          <Typography variant="h6" style={{ color: '#e2e8f0' }}>
            No compliance scan yet
          </Typography>
          <Typography style={{ color: '#94a3b8' }}>
            Click “Scan Now” to collect Kyverno, Trivy and kube-bench results.
          </Typography>
        </Box>
      )}

      {/* AI Summary Panel (chỉ khi đã có dữ liệu scan) */}
      {scores && <AISummaryPanel scanId={scores.scan_id} />}

      {/* Score Overview + Domain Breakdown */}
      {scores && (
        <Grid container spacing={2} style={{ marginBottom: 16 }}>
          <Grid item xs={12} md={4}>
            <Paper className={classes.panel}>
              <ScoreOverview scores={scores} />
            </Paper>
          </Grid>
          <Grid item xs={12} md={8}>
            <Paper className={classes.panel}>
              <DomainBreakdown domains={scores.domains} />
            </Paper>
          </Grid>
        </Grid>
      )}

      {/* Điểm theo workload + hạ tầng (audit 5.3) */}
      {scores && (
        <WorkloadScoresPanel
          namespace={wl.namespace}
          workloads={wl.workloads?.workloads ?? null}
          infrastructure={wl.infrastructure}
          loading={wl.loading}
          error={wl.error}
          selectedWorkload={selectedWorkload}
          onSelectWorkload={selectWorkload}
        />
      )}

      {/* Score Trend */}
      {history.length > 0 && (
        <Paper className={classes.panel} style={{ marginBottom: 16 }}>
          <ScoreTrend history={history} />
        </Paper>
      )}

      {/* Findings Table */}
      <Paper className={classes.panel} style={{ marginBottom: 16 }} data-testid="findings-panel">
        <Box px={2} pt={2} display="flex" alignItems="center" style={{ gap: 8 }}>
          <Typography variant="caption" style={{ color: '#64748b' }}>
            {selectedWorkload ? 'Filtered by' : 'All workloads'}
            {findingsData ? ` · ${findingsData.total} results from engine` : ''}
          </Typography>
          {selectedWorkload && (
            <Chip
              size="small"
              label={`workload: ${selectedWorkload}`}
              onDelete={() => selectWorkload(null)}
              style={{ backgroundColor: '#312e81', color: '#e0e7ff' }}
            />
          )}
          {findingsError && (
            <Typography variant="caption" style={{ color: '#f87171' }}>⚠️ {findingsError}</Typography>
          )}
        </Box>
        <FindingsTable
          findings={findingsData?.items ?? []}
          loading={findingsLoading}
          onSelect={setSelectedFinding}
          selectedId={selectedFinding?.id}
        />
      </Paper>

      {/* Recommendation Panel */}
      <RecommendationPanel finding={selectedFinding} />

      {/* Scan result snackbar */}
      <Snackbar
        open={!!snackMsg}
        autoHideDuration={6000}
        onClose={() => setSnackMsg('')}
        message={snackMsg}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'right' }}
      />
    </Box>
  );
}
