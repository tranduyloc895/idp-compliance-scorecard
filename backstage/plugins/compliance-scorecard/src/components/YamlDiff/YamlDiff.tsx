/**
 * YamlDiff — khác biệt giữa bản vá và cấu hình đang chạy của workload.
 *
 * Engine tính sẵn diff (app/recommender/patch_diff.py); component chỉ tô màu. Diff chỉ
 * gồm các trường mà lần quét đã thu thập, nên luôn kèm ghi chú phạm vi.
 */

import { makeStyles } from '@material-ui/core/styles';
import { Typography } from '@material-ui/core';
import type { PatchDiff, PatchDiffStatus } from '../../api/ComplianceApi';

const useStyles = makeStyles(theme => ({
  code: {
    background: '#0f172a',
    border: '1px solid #334155',
    borderRadius: 6,
    margin: 0,
    padding: theme.spacing(1, 0),
    fontFamily: 'monospace',
    fontSize: '0.78rem',
    lineHeight: 1.5,
    color: '#cbd5e1',
    overflow: 'auto',
    maxHeight: 320,
    whiteSpace: 'pre',
  },
  line: { display: 'block', padding: theme.spacing(0, 1.5), minWidth: 'max-content' },
  added: { background: 'rgba(34, 197, 94, 0.18)', color: '#86efac' },
  removed: { background: 'rgba(239, 68, 68, 0.18)', color: '#fca5a5' },
  gap: { color: '#64748b' },
  note: { color: '#94a3b8', fontSize: '0.75rem', marginTop: theme.spacing(0.5) },
}));

const SCOPE_NOTE =
  'Compared with the configuration stored by the scan. env, command, args and exec probes are not collected.';

const NOTES: Record<PatchDiffStatus, string> = {
  changed: SCOPE_NOTE,
  new_resource: 'The patch only creates new resources.',
  unchanged: 'The patch does not change any field collected by the scan.',
  no_context: 'This scan has no stored configuration for the workload.',
  not_comparable: 'Guidance or a node file, not a Kubernetes manifest.',
  withheld: 'The engine withheld this patch. The reason is in the YAML.',
  invalid_yaml: 'The YAML cannot be parsed, so the patch cannot be applied.',
};

interface Props {
  diff: PatchDiff | null;
}

export function YamlDiff({ diff }: Props) {
  const classes = useStyles();
  if (!diff) return null;

  const lineClass = (line: string) => {
    if (line.startsWith('+')) return `${classes.line} ${classes.added}`;
    if (line.startsWith('-')) return `${classes.line} ${classes.removed}`;
    return line.startsWith('@@') ? `${classes.line} ${classes.gap}` : classes.line;
  };

  return (
    <div data-testid="yaml-diff" data-status={diff.status}>
      {diff.text && (
        <pre className={classes.code}>
          {diff.text.split('\n').map((line, i) => (
            // Diff không đổi sau khi render nên dùng chỉ số làm key được.
            // eslint-disable-next-line react/no-array-index-key
            <span key={i} className={lineClass(line)}>
              {line.startsWith('@@') ? '⋯' : line || ' '}
            </span>
          ))}
        </pre>
      )}
      <Typography className={classes.note}>{NOTES[diff.status]}</Typography>
    </div>
  );
}
