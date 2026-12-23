/**
 * EntityComplianceCard — Compact workload compliance score card for entity pages.
 *
 * Reads annotation `idp.compliance/workload: <namespace>/<deployment>` from the
 * current Backstage entity, queries `/scores/workloads?namespace=<ns>`, and shows
 * only that workload's score. Never falls back to the cluster-wide score.
 */

import { makeStyles } from '@material-ui/core/styles';
import {
  Box,
  Typography,
  CircularProgress,
  Button,
  Chip,
  Card,
  CardContent,
  CardActions,
} from '@material-ui/core';
import SecurityIcon from '@material-ui/icons/Security';
import { useEntity } from '@backstage/plugin-catalog-react';
import type { DomainScore } from '../../api/ComplianceApi';
import {
  COMPLIANCE_WORKLOAD_ANNOTATION,
  useEntityWorkloadScore,
} from '../../hooks/useEntityWorkloadScore';

const CLASSIFICATION_CONFIG: Record<string, { label: string; color: string; emoji: string }> = {
  excellent: { label: 'Excellent', color: '#22c55e', emoji: '🟢' },
  good:      { label: 'Good',      color: '#3b82f6', emoji: '🔵' },
  fair:      { label: 'Fair',      color: '#f59e0b', emoji: '🟡' },
  poor:      { label: 'Poor',      color: '#ef4444', emoji: '🔴' },
};

const DOMAIN_SHORT: Record<DomainScore['domain'], string> = {
  cluster_security: 'CS',
  workload_security: 'WS',
  supply_chain: 'SC',
  platform_config: 'PC',
};

const useStyles = makeStyles(theme => ({
  card: {
    background: 'linear-gradient(135deg, #0f172a 0%, #1e293b 100%)',
    border: '1px solid #334155',
    borderRadius: 12,
    height: '100%',
  },
  header: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: theme.spacing(1),
    marginBottom: theme.spacing(2),
    color: '#94a3b8',
    flexWrap: 'wrap',
  },
  headerLeft: {
    display: 'flex',
    alignItems: 'center',
    gap: theme.spacing(1),
  },
  headerIcon: {
    color: '#6366f1',
    fontSize: 20,
  },
  workloadTag: {
    fontSize: '0.72rem',
    color: '#cbd5e1',
    background: '#1e293b',
    border: '1px solid #334155',
    height: 22,
  },
  scoreRow: {
    display: 'flex',
    alignItems: 'baseline',
    justifyContent: 'center',
    gap: theme.spacing(1),
    marginBottom: theme.spacing(1.5),
  },
  scoreValue: {
    fontWeight: 700,
    lineHeight: 1,
    color: '#f1f5f9',
  },
  badge: {
    fontWeight: 600,
    fontSize: '0.82rem',
  },
  invalidNote: {
    color: '#fca5a5',
    textAlign: 'center' as const,
    display: 'block',
    marginTop: theme.spacing(0.75),
  },
  domainRow: {
    display: 'flex',
    gap: theme.spacing(0.5),
    flexWrap: 'wrap',
    justifyContent: 'center',
    marginBottom: theme.spacing(1.25),
  },
  domainChip: {
    background: '#1e293b',
    color: '#cbd5e1',
    height: 22,
    fontSize: '0.72rem',
  },
  severityRow: {
    display: 'flex',
    gap: theme.spacing(0.5),
    flexWrap: 'wrap',
    justifyContent: 'center',
    marginBottom: theme.spacing(1),
  },
  sevChip: {
    fontSize: '0.72rem',
    height: 22,
  },
  viewBtn: {
    color: '#6366f1',
    fontSize: '0.8rem',
  },
}));

function domainLabel(d: DomainScore): string {
  const short = DOMAIN_SHORT[d.domain] ?? d.domain;
  return d.status === 'ok' && d.score !== null ? `${short} ${Math.round(d.score)}` : `${short} — (${d.status})`;
}

export function EntityComplianceCard() {
  const classes = useStyles();
  const { entity } = useEntity();
  const { target, score, loading, error, refresh } = useEntityWorkloadScore(entity);

  const header = (
    <Box className={classes.header}>
      <Box className={classes.headerLeft}>
        <SecurityIcon className={classes.headerIcon} />
        <Typography variant="subtitle2" style={{ color: '#94a3b8', fontWeight: 600 }}>
          📋 Compliance Score
        </Typography>
      </Box>
      {target && (
        <Chip
          size="small"
          label={`${target.namespace}/${target.workload}`}
          className={classes.workloadTag}
          data-testid="entity-compliance-workload"
        />
      )}
    </Box>
  );

  if (loading) {
    return (
      <Card className={classes.card} data-testid="entity-compliance-card">
        <CardContent>
          {header}
          <Box display="flex" justifyContent="center" alignItems="center" minHeight={120}>
            <CircularProgress size={28} style={{ color: '#6366f1' }} />
          </Box>
        </CardContent>
      </Card>
    );
  }

  if (!target) {
    return (
      <Card className={classes.card} data-testid="entity-compliance-card">
        <CardContent>
          {header}
          <Typography
            style={{ color: '#94a3b8', fontSize: '0.84rem' }}
            data-testid="entity-compliance-no-data"
          >
            No compliance data: missing annotation <code>{COMPLIANCE_WORKLOAD_ANNOTATION}</code>{' '}
            (expected <code>&lt;namespace&gt;/&lt;deployment&gt;</code>).
          </Typography>
        </CardContent>
        <CardActions style={{ justifyContent: 'center', paddingTop: 0 }}>
          <Button size="small" href="/compliance" className={classes.viewBtn}>
            View Details →
          </Button>
        </CardActions>
      </Card>
    );
  }

  if (error) {
    return (
      <Card className={classes.card} data-testid="entity-compliance-card">
        <CardContent>
          {header}
          <Typography
            style={{ color: '#f87171', fontSize: '0.84rem' }}
            data-testid="entity-compliance-error"
          >
            ⚠️ Could not load compliance data
          </Typography>
        </CardContent>
        <CardActions>
          <Button size="small" onClick={refresh} className={classes.viewBtn}>
            Retry
          </Button>
        </CardActions>
      </Card>
    );
  }

  if (!score) {
    return (
      <Card className={classes.card} data-testid="entity-compliance-card">
        <CardContent>
          {header}
          <Typography
            style={{ color: '#94a3b8', fontSize: '0.84rem' }}
            data-testid="entity-compliance-no-data"
          >
            No compliance data for <code>{target.namespace}/{target.workload}</code> yet. Trigger a
            scan from the Compliance page.
          </Typography>
        </CardContent>
        <CardActions style={{ justifyContent: 'space-between', paddingTop: 0 }}>
          <Button size="small" onClick={refresh} className={classes.viewBtn}>
            Refresh
          </Button>
          <Button size="small" href="/compliance" className={classes.viewBtn}>
            View Details →
          </Button>
        </CardActions>
      </Card>
    );
  }

  const cls =
    (score.classification && CLASSIFICATION_CONFIG[score.classification]) ||
    CLASSIFICATION_CONFIG.fair;
  // Scan không hợp lệ (audit 5.2): điểm chỉ tính trên miền còn dữ liệu, không hiện như điểm hợp lệ
  const invalid = !score.valid;
  const badSources = Object.entries(score.sources ?? {})
    .filter(([, st]) => st !== 'ok')
    .map(([src, st]) => `${src} (${st})`);

  return (
    <Card className={classes.card} data-testid="entity-compliance-card">
      <CardContent>
        {header}

        <Box className={classes.scoreRow}>
          <Typography
            variant="h3"
            className={classes.scoreValue}
            style={{ color: invalid ? '#94a3b8' : cls.color }}
            data-testid="entity-compliance-score"
          >
            {invalid || score.overall_score === null ? '—' : score.overall_score.toFixed(2)}
          </Typography>
          <Typography style={{ color: '#475569', fontSize: '1rem' }}>/100</Typography>
        </Box>

        <Box display="flex" flexDirection="column" alignItems="center" mb={1.5}>
          {invalid ? (
            <>
              <Chip
                data-testid="entity-compliance-invalid"
                label={`⚠ Invalid scan · coverage ${Math.round(score.coverage * 100)}%`}
                className={classes.badge}
                style={{ background: '#f8717122', color: '#f87171', border: '1px solid #f87171' }}
              />
              {badSources.length > 0 && (
                <Typography variant="caption" className={classes.invalidNote}>
                  Missing data: {badSources.join(', ')}.
                </Typography>
              )}
            </>
          ) : (
            <Chip
              label={`${cls.emoji} ${cls.label}`}
              className={classes.badge}
              style={{
                background: `${cls.color}22`,
                color: cls.color,
                border: `1px solid ${cls.color}`,
              }}
            />
          )}
        </Box>

        <Box className={classes.domainRow}>
          {score.domains
            .filter(d => d.status !== 'not_applicable')
            .map(d => (
              <Chip
                key={d.domain}
                size="small"
                className={classes.domainChip}
                label={domainLabel(d)}
              />
            ))}
        </Box>

        <Box className={classes.severityRow} style={invalid ? { opacity: 0.55 } : undefined}>
          <Chip
            label={`🔴 ${score.critical_violations} Critical`}
            size="small"
            className={classes.sevChip}
            style={{ background: '#fef2f2', color: '#ef4444' }}
          />
          <Chip
            label={`🟠 ${score.high_violations} High`}
            size="small"
            className={classes.sevChip}
            style={{ background: '#fff7ed', color: '#f97316' }}
          />
        </Box>

        <Box
          display="flex"
          justifyContent="center"
          style={{ gap: 8, opacity: invalid ? 0.55 : 1 }}
          flexWrap="wrap"
        >
          <Chip
            label={`✅ ${score.total_passed} Passed`}
            size="small"
            className={classes.sevChip}
            style={{ background: '#f0fdf4', color: '#22c55e' }}
          />
          <Chip
            label={`❌ ${score.total_failed} Failed`}
            size="small"
            className={classes.sevChip}
            style={{ background: '#fafafa', color: '#64748b' }}
          />
        </Box>
      </CardContent>
      <CardActions style={{ justifyContent: 'space-between', paddingTop: 0 }}>
        <Button size="small" onClick={refresh} className={classes.viewBtn}>
          Refresh
        </Button>
        <Button size="small" href="/compliance" className={classes.viewBtn}>
          View Details →
        </Button>
      </CardActions>
    </Card>
  );
}
