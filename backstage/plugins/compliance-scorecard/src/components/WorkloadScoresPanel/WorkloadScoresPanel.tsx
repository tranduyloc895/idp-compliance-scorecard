/**
 * WorkloadScoresPanel — điểm từng workload (audit 5.3) và điểm hạ tầng (kube-bench).
 *
 * - Workload: chỉ WS/SC/PC (cluster_security not_applicable, bị ẩn).
 * - Domain missing/error hiện "—" kèm trạng thái, không bao giờ hiện 100 (audit 5.2).
 * - Bấm một workload để lọc bảng finding theo workload đó.
 */

import { makeStyles } from '@material-ui/core/styles';
import { Box, Chip, CircularProgress, Grid, Paper, Typography } from '@material-ui/core';
import type { DomainScore, ScoresResponse } from '../../api/ComplianceApi';

const CLASS_COLORS: Record<string, string> = {
  excellent: '#22c55e',
  good: '#3b82f6',
  fair: '#f59e0b',
  poor: '#ef4444',
};

const DOMAIN_SHORT: Record<DomainScore['domain'], string> = {
  cluster_security: 'CS',
  workload_security: 'WS',
  supply_chain: 'SC',
  platform_config: 'PC',
};

const useStyles = makeStyles(theme => ({
  panel: {
    background: '#0f172a',
    border: '1px solid #1e293b',
    borderRadius: 12,
    padding: theme.spacing(2),
    marginBottom: theme.spacing(2),
  },
  heading: { color: '#e2e8f0', fontWeight: 600, marginBottom: theme.spacing(1.5) },
  sub: { color: '#64748b' },
  card: {
    background: '#020817',
    border: '1px solid #1e293b',
    borderRadius: 10,
    padding: theme.spacing(1.5),
    cursor: 'pointer',
    height: '100%',
    '&:hover': { borderColor: '#6366f1' },
  },
  cardStatic: { cursor: 'default', '&:hover': { borderColor: '#1e293b' } },
  selected: { borderColor: '#6366f1', boxShadow: '0 0 0 1px #6366f1' },
  name: { color: '#f1f5f9', fontWeight: 600, wordBreak: 'break-all' },
  score: { fontWeight: 700, lineHeight: 1.1 },
  domains: { display: 'flex', flexWrap: 'wrap', gap: theme.spacing(0.5), marginTop: theme.spacing(1) },
  domainChip: { background: '#1e293b', color: '#cbd5e1', height: 22, fontSize: 11 },
}));

function domainLabel(d: DomainScore): string {
  const short = DOMAIN_SHORT[d.domain] ?? d.domain;
  return d.status === 'ok' && d.score !== null ? `${short} ${Math.round(d.score)}` : `${short} — (${d.status})`;
}

function ScoreCard({
  title,
  subtitle,
  scores,
  selected,
  onClick,
}: {
  title: string;
  subtitle?: string;
  scores: ScoresResponse;
  selected?: boolean;
  onClick?: () => void;
}) {
  const classes = useStyles();
  const color = (scores.classification && CLASS_COLORS[scores.classification]) || '#94a3b8';
  const cls = [classes.card, onClick ? '' : classes.cardStatic, selected ? classes.selected : '']
    .filter(Boolean)
    .join(' ');
  return (
    <Box
      className={cls}
      onClick={onClick}
      role={onClick ? 'button' : undefined}
      data-testid={`score-card-${title}`}
    >
      <Typography variant="body2" className={classes.name}>
        {title}
      </Typography>
      {subtitle && (
        <Typography variant="caption" className={classes.sub}>
          {subtitle}
        </Typography>
      )}
      <Box display="flex" alignItems="baseline" mt={1} style={{ gap: 8 }}>
        <Typography variant="h4" className={classes.score} style={{ color }}>
          {scores.overall_score === null ? '—' : scores.overall_score.toFixed(2)}
        </Typography>
        <Chip
          size="small"
          label={scores.classification ?? 'no data'}
          style={{ backgroundColor: `${color}22`, color, border: `1px solid ${color}` }}
        />
        {!scores.valid && (
          <Chip
            size="small"
            label={`coverage ${Math.round(scores.coverage * 100)}%`}
            style={{ backgroundColor: '#78350f55', color: '#fbbf24' }}
          />
        )}
      </Box>
      <Box className={classes.domains}>
        {scores.domains
          .filter(d => d.status !== 'not_applicable')
          .map(d => (
            <Chip key={d.domain} size="small" className={classes.domainChip} label={domainLabel(d)} />
          ))}
      </Box>
      <Typography variant="caption" className={classes.sub}>
        {scores.total_failed} failed / {scores.total_findings} results
      </Typography>
    </Box>
  );
}

interface Props {
  namespace: string;
  workloads: ScoresResponse[] | null;
  infrastructure: ScoresResponse | null;
  loading: boolean;
  error: string | null;
  selectedWorkload: string | null;
  onSelectWorkload: (name: string | null) => void;
}

export function WorkloadScoresPanel({
  namespace,
  workloads,
  infrastructure,
  loading,
  error,
  selectedWorkload,
  onSelectWorkload,
}: Props) {
  const classes = useStyles();
  return (
    <Paper className={classes.panel} data-testid="workload-scores-panel">
      <Typography variant="subtitle1" className={classes.heading}>
        Workload scores · namespace <code>{namespace}</code>
        <Typography component="span" variant="caption" className={classes.sub}>
          {'  '}click a workload to filter findings
        </Typography>
      </Typography>
      {loading && <CircularProgress size={24} style={{ color: '#6366f1' }} />}
      {error && <Typography style={{ color: '#f87171' }}>⚠️ {error}</Typography>}
      {!loading && !error && (
        <Grid container spacing={2}>
          {infrastructure && (
            <Grid item xs={12} sm={6} md={3}>
              <ScoreCard title="infrastructure" subtitle="kube-bench (node/control plane)" scores={infrastructure} />
            </Grid>
          )}
          {(workloads ?? []).map(w => {
            const name = w.workload_name ?? '?';
            return (
              <Grid item xs={12} sm={6} md={3} key={name}>
                <ScoreCard
                  title={name}
                  subtitle={w.workload_kind ?? undefined}
                  scores={w}
                  selected={selectedWorkload === name}
                  onClick={() => onSelectWorkload(selectedWorkload === name ? null : name)}
                />
              </Grid>
            );
          })}
          {!workloads && (
            <Grid item xs={12}>
              <Typography className={classes.sub}>
                No workload scores for namespace “{namespace}” yet.
              </Typography>
            </Grid>
          )}
        </Grid>
      )}
    </Paper>
  );
}
