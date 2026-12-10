/**
 * ScoreTrend — Line chart showing score history (Recharts).
 *
 * Displays overall score trend across last N scans with classification
 * threshold reference lines at 75 (Good) and 90 (Excellent).
 */

import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  ReferenceLine,
  Dot,
} from 'recharts';
import { makeStyles } from '@material-ui/core/styles';
import { Box, Typography } from '@material-ui/core';
import type { ScoreHistoryPoint } from '../../api/ComplianceApi';

const useStyles = makeStyles(theme => ({
  root: {
    padding: theme.spacing(2),
  },
  title: {
    color: '#e2e8f0',
    fontWeight: 600,
    marginBottom: theme.spacing(2),
  },
}));

function getScoreColor(score: number): string {
  if (score >= 90) return '#22c55e';
  if (score >= 75) return '#3b82f6';
  if (score >= 60) return '#f59e0b';
  return '#ef4444';
}

interface CustomTooltipProps {
  active?: boolean;
  payload?: any[];
  label?: string;
}

function CustomTooltip({ active, payload, label }: CustomTooltipProps) {
  if (!active || !payload?.length) return null;
  const point = payload[0].payload as TrendPoint;
  const score = point.score;
  return (
    <Box
      style={{
        background: '#1e293b',
        border: '1px solid #334155',
        borderRadius: 8,
        padding: '10px 14px',
        color: '#f1f5f9',
        fontSize: '0.82rem',
      }}
    >
      <div style={{ color: '#94a3b8', marginBottom: 4 }}>
        {label} · {point.date}
      </div>
      {score === null ? (
        <div style={{ color: '#f87171' }}>
          Invalid scan · coverage {point.coverage === null ? '?' : Math.round(point.coverage * 100)}% — not plotted
        </div>
      ) : (
        <div>
          Score:{' '}
          <strong style={{ color: getScoreColor(score), fontSize: '1rem' }}>
            {score.toFixed(1)}
          </strong>
        </div>
      )}
    </Box>
  );
}

interface TrendPoint {
  scan: string;
  score: number | null;
  coverage: number | null;
  date: string;
}

interface CustomDotProps {
  cx?: number;
  cy?: number;
  payload?: TrendPoint;
}

function CustomDot({ cx, cy, payload }: CustomDotProps) {
  if (cx === undefined || cy === undefined || !payload || payload.score === null) return null;
  return (
    <Dot
      cx={cx}
      cy={cy}
      r={5}
      fill={getScoreColor(payload.score)}
      stroke="#0f172a"
      strokeWidth={2}
    />
  );
}

interface Props {
  history: ScoreHistoryPoint[];
}

export function ScoreTrend({ history }: Props) {
  const classes = useStyles();

  // Backend trả history theo thứ tự thời gian (cũ → mới), không cần đảo.
  // Scan không hợp lệ (valid=false, audit 5.2) không phải một điểm trên đường xu hướng:
  // điểm của nó chỉ tính trên miền còn dữ liệu. Vẽ vạch dọc "invalid" tại scan đó
  // (lab 2026-12-07: scan 4 thiếu Kyverno được vẽ như một điểm bình thường).
  // valid = null: bản ghi trước audit 5.2, coi như hợp lệ.
  const data: TrendPoint[] = [...history].slice(-10).map(s => ({
    scan: `#${s.scan_id}`,
    score: s.valid === false || s.overall_score === null ? null : Math.round(s.overall_score * 10) / 10,
    coverage: s.coverage,
    date: new Date(s.scanned_at).toLocaleString(),
  }));
  const validCount = data.filter(d => d.score !== null).length;
  const invalidScans = history
    .slice(-10)
    .filter(s => s.valid === false)
    .map(s => `#${s.scan_id}`);

  if (validCount < 2) {
    return (
      <Box className={classes.root}>
        <Typography variant="subtitle1" className={classes.title}>📈 Score Trend</Typography>
        <Typography variant="body2" style={{ color: '#94a3b8' }}>
          Not enough valid scans (need at least 2).
          {invalidScans.length > 0 && ` Invalid scans not plotted: ${invalidScans.join(', ')}.`}
        </Typography>
      </Box>
    );
  }

  return (
    <Box className={classes.root}>
      <Typography variant="subtitle1" className={classes.title}>
        📈 Score Trend (last {data.length} scans)
      </Typography>
      {invalidScans.length > 0 && (
        <Typography variant="caption" style={{ color: '#f87171' }} data-testid="trend-invalid-scans">
          Invalid scans (missing data, not plotted): {invalidScans.join(', ')}
        </Typography>
      )}
      <ResponsiveContainer width="100%" height={200}>
        <LineChart data={data} margin={{ top: 10, right: 30, left: 0, bottom: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
          <XAxis dataKey="scan" tick={{ fontSize: 11, fill: '#94a3b8' }} tickLine={false} />
          <YAxis
            domain={[0, 100]}
            tick={{ fontSize: 11, fill: '#94a3b8' }}
            tickLine={false}
            width={35}
          />
          <Tooltip content={<CustomTooltip />} />
          <ReferenceLine
            y={90}
            stroke="#22c55e"
            strokeDasharray="4 4"
            label={{ value: 'Excellent', fill: '#22c55e', fontSize: 10, position: 'insideTopRight' }}
          />
          <ReferenceLine
            y={75}
            stroke="#3b82f6"
            strokeDasharray="4 4"
            label={{ value: 'Good', fill: '#3b82f6', fontSize: 10, position: 'insideTopRight' }}
          />
          {invalidScans.map(x => (
            <ReferenceLine
              key={x}
              x={x}
              stroke="#f87171"
              strokeDasharray="2 4"
              label={{ value: 'invalid', fill: '#f87171', fontSize: 10, position: 'insideTop' }}
            />
          ))}
          <Line
            type="monotone"
            connectNulls
            dataKey="score"
            stroke="#6366f1"
            strokeWidth={2.5}
            dot={<CustomDot />}
            activeDot={{ r: 7, fill: '#6366f1', stroke: '#0f172a', strokeWidth: 2 }}
          />
        </LineChart>
      </ResponsiveContainer>
    </Box>
  );
}
