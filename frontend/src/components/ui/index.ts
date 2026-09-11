/**
 * The Phase 3 component library.
 *
 * Anything a page needs for layout, state or data display should come from
 * here. If a page is hand-rolling a header, a KPI tile, an empty state or a
 * status chip, it has not been migrated yet.
 */

export { PageShell, type PageShellProps, type Crumb } from './PageShell';
export { StatStrip, type StatStripProps, type StatStripStat } from './StatStrip';
export { MetricCard, type MetricCardProps } from './MetricCard';
export {
  StateBlock,
  LoadingState,
  ErrorState,
  DeniedState,
  type StateBlockProps,
  type StateKind,
} from './StateBlock';
export { StatusPill, type StatusPillProps } from './StatusPill';
export { toneForStatus, humanizeStatus, type Tone } from '@/utils/statusTone';
export { DetailPanel, DetailPanelAnchor, type DetailPanelProps } from './DetailPanel';
export { CommandPalette } from './CommandPalette';
export { Sparkline, type SparklineProps } from './Sparkline';
export { default as DataTable, type DataTableProps, type LegacyColumn } from './DataTable';
// T7.6 read-only skin. WriteGuard is a component, useReadOnly is the hook —
// exported from their own modules so Fast Refresh is not broken here.
export { ReadOnlyNotice, WriteGuard, type ReadOnlyNoticeProps, type WriteGuardProps } from './ReadOnlyNotice';
