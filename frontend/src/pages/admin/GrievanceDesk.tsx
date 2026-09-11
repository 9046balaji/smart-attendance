import { useMemo, useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { CheckCircle2, Loader2, RefreshCw, User, MessageSquareWarning } from 'lucide-react';
import { differenceInDays, formatDistanceToNow, parseISO } from 'date-fns';
import toast from 'react-hot-toast';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import {
  PageShell,
  StatStrip,
  MetricCard,
  StateBlock,
  ErrorState,
  StatusPill,
  DetailPanel,
  DetailPanelAnchor,
} from '@/components/ui';
import { useMotionPresets } from '@/utils/motion';
import { cn } from '@/utils/cn';

/**
 * Pilot migration onto the Phase 3 component library.
 *
 * Before: 325 lines, of which ~130 were a decorative hero medallion, a
 * hand-rolled 4-up KPI grid, a pill tab bar and three inline state blocks —
 * all duplicated across ~30 sibling pages, with `font-mono text-xs` as the page
 * body font and a dozen hardcoded hexes.
 */

interface GrievanceTicket {
  id: string;
  student_id: string;
  student_name: string;
  subject_name?: string;
  category: 'attendance_correction' | 'medical_rejection' | 'biometric_issue' | 'other';
  title: string;
  description: string;
  status: 'open' | 'assigned' | 'resolved' | 'closed';
  created_at: string;
  resolved_at?: string;
  assigned_staff_name?: string;
  resolution_remarks?: string;
  sla_days_deadline: number;
}

function slaDaysLeft(ticket: GrievanceTicket): number {
  const created = parseISO(ticket.created_at);
  const deadline = new Date(created.getTime() + ticket.sla_days_deadline * 86_400_000);
  return differenceInDays(deadline, new Date());
}

const CATEGORY_LABEL: Record<GrievanceTicket['category'], string> = {
  attendance_correction: 'Attendance correction',
  medical_rejection: 'Medical rejection',
  biometric_issue: 'Biometric issue',
  other: 'Other',
};

export default function GrievanceDesk(): JSX.Element {
  const queryClient = useQueryClient();
  const [activeTab, setActiveTab] = useState<'open' | 'resolved'>('open');
  const [selected, setSelected] = useState<GrievanceTicket | null>(null);
  const [remarks, setRemarks] = useState('');
  const { staggerList, rise } = useMotionPresets();

  const { data, isLoading, isFetching, isError, error, refetch } = useQuery<GrievanceTicket[]>({
    queryKey: ['grievances-tickets'],
    queryFn: async () => (await api.get(ENDPOINTS.GRIEVANCES.LIST)).data,
  });

  const resolveMutation = useMutation({
    mutationFn: async (ticketId: string) => {
      await api.patch(ENDPOINTS.GRIEVANCES.RESOLVE(ticketId), { remarks });
    },
    onSuccess: () => {
      toast.success('Grievance resolved');
      setSelected(null);
      setRemarks('');
      queryClient.invalidateQueries({ queryKey: ['grievances-tickets'] });
    },
    onError: () => toast.error('Could not resolve the grievance. Try again.'),
  });

  const tickets = useMemo(() => data ?? [], [data]);

  const { open, resolved, breached, medianDays } = useMemo(() => {
    const openTickets = tickets.filter((t) => t.status === 'open' || t.status === 'assigned');
    const resolvedTickets = tickets.filter((t) => t.status === 'resolved' || t.status === 'closed');
    const breachedTickets = openTickets.filter((t) => slaDaysLeft(t) < 0);

    const durations = resolvedTickets
      .filter((t) => t.resolved_at)
      .map((t) => differenceInDays(parseISO(t.resolved_at!), parseISO(t.created_at)))
      .sort((a, b) => a - b);
    const median = durations.length === 0 ? 0 : durations[Math.floor(durations.length / 2)];

    return {
      open: openTickets,
      resolved: resolvedTickets,
      breached: breachedTickets,
      medianDays: median,
    };
  }, [tickets]);

  const visible = activeTab === 'open' ? open : resolved;

  return (
    <PageShell
      title="Grievance Desk"
      subtitle="Attendance disputes and biometric mismatches, under a 7-day resolution deadline."
      breadcrumb={[{ label: 'Requests' }, { label: 'Grievance Desk' }]}
      actions={
        <button
          type="button"
          onClick={() => refetch()}
          disabled={isFetching}
          className="inline-flex items-center gap-s2 rounded-control border border-line bg-surface px-s3 py-s2 text-sm text-content-2 transition-colors duration-micro ease-out hover:border-line-strong hover:text-content disabled:opacity-50"
        >
          <RefreshCw aria-hidden="true" className={cn('size-icon-control', isFetching && 'animate-spin')} />
          Refresh
        </button>
      }
      summary={
        <StatStrip
          icon={MessageSquareWarning}
          headline={{
            label: 'SLA breaches',
            value: breached.length,
            tone: breached.length > 0 ? 'critical' : 'ok',
          }}
          stats={[
            { label: 'Open', value: open.length, tone: 'attention' },
            { label: 'Resolved', value: resolved.length, tone: 'ok' },
            { label: 'Median resolution', value: `${medianDays}d` },
          ]}
          status={{ value: 'open', label: '7-day SLA clock running', tone: 'info', pulse: true }}
          note="Investigate the edge node capture log before issuing a correction."
        />
      }
    >
      <div className="grid gap-s4 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard label="Total grievances" value={tickets.length} icon={MessageSquareWarning} />
        <MetricCard label="Open / in review" value={open.length} tone="attention" />
        <MetricCard label="Resolved" value={resolved.length} tone="ok" />
        <MetricCard label="SLA breached" value={breached.length} tone={breached.length ? 'critical' : 'neutral'} invertDelta />
      </div>

      {/* Tabs */}
      <div role="tablist" aria-label="Ticket status" className="flex w-fit gap-s1 rounded-control border border-line bg-surface-2 p-s1">
        {(['open', 'resolved'] as const).map((tab) => (
          <button
            key={tab}
            role="tab"
            aria-selected={activeTab === tab}
            onClick={() => {
              setActiveTab(tab);
              setSelected(null);
            }}
            className={cn(
              'rounded-control px-s4 py-s2 text-sm transition-colors duration-micro ease-out',
              activeTab === tab
                ? 'bg-surface font-semibold text-content shadow-e1'
                : 'text-content-3 hover:text-content'
            )}
          >
            {tab === 'open' ? `Open (${open.length})` : `Resolved (${resolved.length})`}
          </button>
        ))}
      </div>

      <div className="grid gap-s6 xl:grid-cols-3">
        {/* Register */}
        <div className="overflow-hidden rounded-card border border-line bg-surface shadow-e1 xl:col-span-2">
          <header className="border-b border-line bg-surface-2 px-s4 py-s3">
            <h2 className="font-display text-sm font-semibold text-content">Grievance register</h2>
          </header>

          {isLoading ? (
            <StateBlock kind="loading" title="Loading grievances…" compact />
          ) : isError ? (
            <ErrorState
              description={error instanceof Error ? error.message : 'The server rejected the request.'}
              onRetry={() => refetch()}
              compact
            />
          ) : visible.length === 0 ? (
            <StateBlock
              kind="empty"
              title={activeTab === 'open' ? 'No open grievances' : 'Nothing resolved yet'}
              description={
                activeTab === 'open'
                  ? 'Every submitted dispute has been dealt with.'
                  : 'Resolved tickets will be archived here.'
              }
              action={
                activeTab === 'open'
                  ? { label: 'View resolved archive', onClick: () => setActiveTab('resolved') }
                  : { label: 'Back to open tickets', onClick: () => setActiveTab('open') }
              }
              compact
            />
          ) : (
            <motion.ul variants={staggerList} initial="hidden" animate="visible" className="divide-y divide-line-soft">
              {visible.map((ticket) => {
                const daysLeft = slaDaysLeft(ticket);
                const isSelected = selected?.id === ticket.id;
                const isOpen = ticket.status === 'open' || ticket.status === 'assigned';

                return (
                  <motion.li key={ticket.id} variants={rise}>
                    <button
                      type="button"
                      onClick={() => setSelected(ticket)}
                      className={cn(
                        'flex w-full items-start justify-between gap-s4 px-s4 py-s3 text-left transition-colors duration-micro ease-out',
                        isSelected ? 'bg-accent-soft' : 'hover:bg-surface-2'
                      )}
                    >
                      <span className="min-w-0">
                        <span className="flex flex-wrap items-center gap-s2">
                          <DetailPanelAnchor layoutId={`grievance-${ticket.id}`}>{ticket.id}</DetailPanelAnchor>
                          <span className="font-display text-sm font-semibold text-content">{ticket.title}</span>
                        </span>
                        <span className="mt-s1 block text-xs text-content-3">
                          {ticket.student_name} · {ticket.student_id} ·{' '}
                          {formatDistanceToNow(parseISO(ticket.created_at), { addSuffix: true })}
                        </span>
                        <span className="mt-s1 block truncate text-sm text-content-2">{ticket.description}</span>
                      </span>

                      <span className="flex shrink-0 flex-col items-end gap-s1">
                        <StatusPill status={ticket.status} />
                        {isOpen && (
                          <StatusPill
                            status={daysLeft < 0 ? 'critical' : 'attention'}
                            label={daysLeft < 0 ? `Overdue ${Math.abs(daysLeft)}d` : `${daysLeft}d left`}
                          />
                        )}
                      </span>
                    </button>
                  </motion.li>
                );
              })}
            </motion.ul>
          )}
        </div>

        {/* Detail */}
        <DetailPanel
          open={selected !== null}
          identifier={selected?.id}
          layoutId={selected ? `grievance-${selected.id}` : undefined}
          title={selected?.title}
          subtitle={selected ? CATEGORY_LABEL[selected.category] : undefined}
          onClose={() => setSelected(null)}
          placeholder={{
            title: 'Select a grievance',
            description: 'Choose a ticket to review its detail and record a resolution.',
          }}
        >
          {selected && (
            <div className="flex flex-col gap-s4">
              <div className="flex items-center gap-s2">
                <User aria-hidden="true" className="size-icon-control shrink-0 text-content-3" />
                <div>
                  <p className="text-sm font-semibold text-content">{selected.student_name}</p>
                  <p className="font-data text-2xs text-content-3">{selected.student_id}</p>
                </div>
              </div>

              <div className="rounded-control border border-line bg-surface-2 p-s3">
                <p className="eyebrow">Description</p>
                <p className="mt-s1 text-sm text-content-2">{selected.description}</p>
              </div>

              {selected.resolution_remarks && (
                <div className="rounded-control border border-ok-line bg-ok-soft p-s3">
                  <p className="eyebrow text-ok">Resolution</p>
                  <p className="mt-s1 text-sm text-content-2">{selected.resolution_remarks}</p>
                  <p className="mt-s2 font-data text-2xs text-content-3">
                    Resolved by {selected.assigned_staff_name}
                  </p>
                </div>
              )}

              {(selected.status === 'open' || selected.status === 'assigned') && (
                <div className="flex flex-col gap-s2 border-t border-line pt-s4">
                  <label htmlFor="remarks" className="eyebrow">
                    Resolution remarks
                  </label>
                  <textarea
                    id="remarks"
                    rows={3}
                    value={remarks}
                    onChange={(e) => setRemarks(e.target.value)}
                    placeholder="What was found, and what was corrected."
                    className="w-full resize-none rounded-control border border-line bg-surface-2 p-s3 text-sm text-content outline-none focus-visible:border-accent"
                  />
                  <button
                    type="button"
                    onClick={() => resolveMutation.mutate(selected.id)}
                    disabled={resolveMutation.isPending || remarks.trim().length === 0}
                    className="inline-flex items-center justify-center gap-s2 rounded-control bg-accent px-s4 py-s2 text-sm font-semibold text-accent-text transition-colors duration-micro ease-out hover:bg-accent-hover disabled:opacity-50"
                  >
                    {resolveMutation.isPending ? (
                      <Loader2 aria-hidden="true" className="size-icon-control animate-spin" />
                    ) : (
                      <CheckCircle2 aria-hidden="true" className="size-icon-control" />
                    )}
                    {resolveMutation.isPending ? 'Resolving…' : 'Resolve grievance'}
                  </button>
                </div>
              )}
            </div>
          )}
        </DetailPanel>
      </div>
    </PageShell>
  );
}
