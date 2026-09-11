import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { ArrowUpRight, ScrollText, ShieldCheck, Users2, Radio } from 'lucide-react';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import { MetricCard } from '@/components/ui/MetricCard';
import { StateBlock } from '@/components/ui/StateBlock';
import { StatusPill } from '@/components/ui/StatusPill';
import { cn } from '@/utils/cn';

/**
 * T7.5 — Superadmin Control Tower.
 *
 * Every role landed on the same Overview, which is an operational view: today's
 * attendance, this section, that session. A superadmin's job is not operational —
 * it is governance. The three surfaces only they can reach (Users, Audit, Campus
 * Config) had no representation on the landing page at all, so the platform-level
 * questions ("who has an account?", "what changed?", "is the fleet reporting?")
 * required knowing which menu item to hunt for.
 *
 * This block answers those questions on landing and links to the page that acts
 * on each. It renders above the normal Overview rather than replacing it: a
 * superadmin still needs the operational picture, just not first.
 *
 * Read-only by construction — it never mutates, so it needs no WriteGuard.
 */

interface UserRow {
  id: number | string;
  username: string;
  role: string;
  is_active: boolean;
}

interface AuditRow {
  id: number | string;
  action: string;
  resource: string;
  created_at: string;
}

interface DeviceRow {
  device_id: string;
  room_id?: string;
  is_active: boolean;
  last_seen?: string | null;
}

/** Absolute clock skew is meaningless here; "how stale" is the question. */
function minutesSince(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return null;
  return Math.max(0, Math.round((Date.now() - then) / 60_000));
}

function relativeTime(iso: string): string {
  const mins = minutesSince(iso);
  if (mins === null) return '—';
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.round(hours / 24)}d ago`;
}

export function ControlTower(): JSX.Element {
  const users = useQuery<UserRow[]>({
    queryKey: ['control-tower', 'users'],
    queryFn: async () => (await api.get(ENDPOINTS.AUTH.USERS)).data,
    staleTime: 60_000,
  });

  const audit = useQuery<AuditRow[]>({
    queryKey: ['control-tower', 'audit'],
    queryFn: async () => (await api.get(ENDPOINTS.AUDIT)).data,
    staleTime: 30_000,
  });

  const devices = useQuery<DeviceRow[]>({
    queryKey: ['control-tower', 'devices'],
    queryFn: async () => (await api.get(ENDPOINTS.DEVICES)).data,
    staleTime: 30_000,
  });

  const stats = useMemo(() => {
    const userRows = Array.isArray(users.data) ? users.data : [];
    const auditRows = Array.isArray(audit.data) ? audit.data : [];
    const deviceRows = Array.isArray(devices.data) ? devices.data : [];

    const byRole = userRows.reduce<Record<string, number>>((acc, u) => {
      acc[u.role] = (acc[u.role] ?? 0) + 1;
      return acc;
    }, {});

    // "Recent" is the last 24h. Anything older is history, not activity.
    const dayAgo = Date.now() - 24 * 60 * 60 * 1000;
    const recentAudit = auditRows.filter((a) => {
      const t = new Date(a.created_at).getTime();
      return !Number.isNaN(t) && t >= dayAgo;
    });

    return {
      totalUsers: userRows.length,
      inactiveUsers: userRows.filter((u) => !u.is_active).length,
      byRole,
      auditTotal: auditRows.length,
      auditRecent: recentAudit.length,
      latestAudit: auditRows.slice(0, 5),
      devicesTotal: deviceRows.length,
      devicesOnline: deviceRows.filter((d) => d.is_active).length,
    };
  }, [users.data, audit.data, devices.data]);

  const isLoading = users.isLoading || audit.isLoading || devices.isLoading;
  // A superadmin who cannot read governance data needs to know that plainly,
  // rather than seeing three tiles quietly showing zero.
  const failed = [users.isError && 'accounts', audit.isError && 'audit trail', devices.isError && 'devices']
    .filter(Boolean)
    .join(', ');

  if (failed && !isLoading) {
    return (
      <StateBlock
        kind="error"
        title="Control Tower could not load"
        description={`Failed to read ${failed}. The rest of this page is unaffected.`}
        action={{ label: 'Retry', onClick: () => { void users.refetch(); void audit.refetch(); void devices.refetch(); } }}
      />
    );
  }

  return (
    <section aria-labelledby="control-tower-heading" className="flex flex-col gap-s4">
      <div className="flex flex-wrap items-baseline justify-between gap-s2">
        <h2 id="control-tower-heading" className="font-display text-lg font-semibold text-content">
          Control Tower
        </h2>
        <span className="font-data text-2xs uppercase tracking-wide text-content-3">
          Platform governance · superadmin
        </span>
      </div>

      <div className="grid grid-cols-1 gap-s3 sm:grid-cols-2 xl:grid-cols-4">
        <MetricCard
          label="Accounts"
          value={stats.totalUsers}
          icon={Users2}
          loading={isLoading}
          deltaLabel={stats.inactiveUsers > 0 ? `${stats.inactiveUsers} deactivated` : 'all active'}
        />
        <MetricCard
          label="Audit events"
          value={stats.auditTotal}
          icon={ScrollText}
          loading={isLoading}
          deltaLabel={`${stats.auditRecent} in the last 24h`}
        />
        <MetricCard
          label="Devices reporting"
          value={stats.devicesOnline}
          icon={Radio}
          loading={isLoading}
          deltaLabel={`of ${stats.devicesTotal} enrolled`}
        />
        <MetricCard
          label="Privileged roles"
          value={(stats.byRole.superadmin ?? 0) + (stats.byRole.admin ?? 0)}
          icon={ShieldCheck}
          loading={isLoading}
          deltaLabel="superadmin + admin"
        />
      </div>

      <div className="grid grid-cols-1 gap-s3 lg:grid-cols-2">
        <GovernancePanel title="Accounts by role" to="/users" linkLabel="Manage users">
          {Object.keys(stats.byRole).length === 0 ? (
            <p className="text-sm text-content-3">No accounts returned.</p>
          ) : (
            <ul className="flex flex-col gap-s2">
              {Object.entries(stats.byRole)
                .sort((a, b) => b[1] - a[1])
                .map(([role, count]) => (
                  <li key={role} className="flex items-center justify-between gap-s2">
                    <StatusPill status={role} />
                    <span className="font-data text-sm tabular-nums text-content-2">{count}</span>
                  </li>
                ))}
            </ul>
          )}
        </GovernancePanel>

        <GovernancePanel title="Latest changes" to="/audit" linkLabel="Open audit trail">
          {stats.latestAudit.length === 0 ? (
            <p className="text-sm text-content-3">Nothing recorded yet.</p>
          ) : (
            <ul className="flex flex-col gap-s2">
              {stats.latestAudit.map((entry) => (
                <li key={entry.id} className="flex items-start justify-between gap-s3">
                  <span className="min-w-0 text-sm text-content-2">
                    <span className="font-medium text-content">{entry.action}</span>
                    {entry.resource && <span className="text-content-3"> · {entry.resource}</span>}
                  </span>
                  <span className="flex-none font-data text-2xs text-content-3">
                    {relativeTime(entry.created_at)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </GovernancePanel>
      </div>
    </section>
  );
}

interface GovernancePanelProps {
  title: string;
  to: string;
  linkLabel: string;
  children: React.ReactNode;
  className?: string;
}

function GovernancePanel({ title, to, linkLabel, children, className }: GovernancePanelProps): JSX.Element {
  return (
    <div className={cn('flex flex-col gap-s3 rounded-card border border-line bg-surface p-s4', className)}>
      <div className="flex items-center justify-between gap-s2">
        <h3 className="font-display text-sm font-semibold text-content">{title}</h3>
        <Link
          to={to}
          className="inline-flex items-center gap-s1 rounded-control font-data text-2xs uppercase tracking-wide text-accent transition-colors duration-micro hover:text-accent-hover"
        >
          {linkLabel}
          <ArrowUpRight aria-hidden="true" className="size-icon-inline" />
        </Link>
      </div>
      {children}
    </div>
  );
}

ControlTower.displayName = 'ControlTower';
export default ControlTower;
