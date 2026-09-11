import { useMemo } from 'react';
import { Activity, RefreshCcw, Server, WifiOff } from 'lucide-react';
import { formatDistanceToNow } from 'date-fns';
import toast from 'react-hot-toast';
import { useDevices } from '@/hooks/useDevices';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import { FleetView, type FleetNode } from '@/components/three/FleetView';
import { StatStrip, MetricCard } from '@/components/ui';

export default function Devices() {
  const { devices, isLoading, isError, refetch } = useDevices();

  const onlineCount = useMemo(() => devices.filter((device) => device.status === 'online').length, [devices]);
  const offlineCount = useMemo(() => devices.filter((device) => device.status !== 'online').length, [devices]);

  const lastSeenSummary = useMemo(() => {
    const timestamps = devices
      .map((device) => (device.last_seen ? new Date(device.last_seen).getTime() : 0))
      .filter((ts) => ts > 0);
    if (!timestamps.length) return 'No heartbeat yet';
    const newest = new Date(Math.max(...timestamps));
    return `${formatDistanceToNow(newest, { addSuffix: true })}`;
  }, [devices]);

  // The API's device shape is wider than the scene needs; map to exactly the
  // fields the cluster renders so the scene never depends on optional data.
  const fleetNodes = useMemo<FleetNode[]>(
    () =>
      devices.map((device, index) => {
        const raw = device as unknown as Record<string, unknown>;
        // The Device type declares only online|offline, but the API also
        // returns 'degraded' — read the raw value so that third state is not
        // silently collapsed into 'offline'.
        const rawStatus = String(raw.status ?? 'offline');
        const status: FleetNode['status'] =
          rawStatus === 'online' ? 'online' : rawStatus === 'degraded' ? 'degraded' : 'offline';
        return {
          id: String(raw.device_id ?? raw.id ?? `EDGE-${index}`),
          name: String(raw.name ?? raw.room ?? `Node ${index + 1}`),
          status,
          campus_name: String(raw.campus_name ?? 'Main Campus'),
          room: String(raw.room ?? '—'),
          uptime_pct: Number(raw.uptime_pct ?? 0),
          queue_depth: Number(raw.queue_depth ?? 0),
          lat: Number(raw.lat ?? 0),
          lng: Number(raw.lng ?? 0),
        };
      }),
    [devices]
  );

  const handleRefresh = async () => {
    const result = await refetch();
    if (result.error) {
      toast.error('Failed to refresh device status.');
      return;
    }
    toast.success('Device status refreshed.');
  };

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Edge Hardware & Device Telemetry Console"
        subtitle="Live camera edge-nodes health, heartbeat telemetry, and network status"
        actions={[
          <button
            key="refresh"
            onClick={handleRefresh}
            className="inline-flex items-center gap-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 px-4 py-2 text-xs font-sora font-semibold text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 cursor-pointer transition-colors"
          >
            <RefreshCcw className="w-4 h-4 text-cyan-400" /> Refresh Nodes
          </button>
        ]}
      />

      {/* Replaces the decorative hero medallion: the fleet's defining number
          and its live state, in the same footprint. */}
      <StatStrip
        icon={Server}
        headline={{
          label: 'Nodes offline',
          value: offlineCount,
          tone: offlineCount > 0 ? 'critical' : 'ok',
        }}
        stats={[
          { label: 'Online', value: onlineCount, tone: 'ok' },
          { label: 'Fleet size', value: devices.length },
          { label: 'Last heartbeat', value: lastSeenSummary },
        ]}
        status={{ value: 'online', label: 'Telemetry streaming', tone: 'ok', pulse: true }}
        note="Firmware v2.4.1 · SCRFD frame pipeline"
      />

      {/* T6.2 — the fleet as a cluster. 64 nodes across 3 campuses with their
          sync links: a table says 5 are offline, the cluster shows they are all
          in one building. Falls back to a status grid without WebGL. */}
      <FleetView nodes={fleetNodes} height={340} />

      <div className="grid grid-cols-1 gap-s4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Online edge nodes" value={onlineCount} icon={Server} tone="ok" />
        <MetricCard
          label="Offline / degraded"
          value={offlineCount}
          icon={WifiOff}
          tone={offlineCount > 0 ? 'critical' : 'neutral'}
        />
        <MetricCard label="Latest heartbeat" value={lastSeenSummary} icon={Activity} tone="info" />
        <MetricCard
          label="Events today"
          value={devices.reduce((acc, d) => acc + (d.events_today ?? 0), 0)}
          icon={Activity}
        />
      </div>

      {isLoading && (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
          {Array.from({ length: 6 }).map((_, idx) => (
            <GlassCard key={idx} className="p-5 space-y-4 animate-pulse">
              <div className="flex items-center justify-between">
                <div className="space-y-2">
                  <div className="h-3 w-24 rounded bg-slate-300 dark:bg-white/10" />
                  <div className="h-5 w-36 rounded bg-slate-400 dark:bg-white/15" />
                </div>
                <div className="h-6 w-20 rounded bg-slate-300 dark:bg-white/10" />
              </div>
              <div className="space-y-2">
                <div className="h-4 w-full rounded bg-slate-200 dark:bg-white/10" />
                <div className="h-4 w-full rounded bg-slate-200 dark:bg-white/10" />
              </div>
            </GlassCard>
          ))}
        </div>
      )}

      {isError && (
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 flex flex-col md:flex-row md:items-center md:justify-between gap-3 text-rose-500 font-mono text-xs shadow-sm">
          <p className="font-bold">Unable to reach device nodes — connection error</p>
          <button
            onClick={() => void refetch()}
            className="inline-flex items-center rounded-xl border border-rose-500/30 bg-rose-500/20 text-rose-600 dark:text-rose-400 px-4 py-2 font-sora font-semibold hover:bg-rose-500/30 cursor-pointer"
          >
            <RefreshCcw className="w-4 h-4 mr-2" /> Retry Connection
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
        {devices.map((device) => {
          const online = device.status === 'online';
          const seen = device.last_seen
            ? formatDistanceToNow(new Date(device.last_seen), { addSuffix: true })
            : 'never';
          return (
            <GlassCard key={device.id} glow={online ? 'green' : 'red'} className="p-5 space-y-4 hover:-translate-y-1 transition-all">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-[10px] text-slate-500 font-mono uppercase">{device.device_id}</p>
                  <h3 className="text-base font-bold font-sora text-slate-900 dark:text-white">{device.room_name ?? device.room_id}</h3>
                </div>
                <span className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[10px] font-bold font-mono ${online ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896] border border-emerald-500/30 shadow-xs' : 'bg-rose-500/20 text-rose-500 border border-rose-500/30'}`}>
                  {online ? (
                    <>
                      <span className="relative flex h-2 w-2">
                        <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                        <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
                      </span>
                      <span>ONLINE</span>
                    </>
                  ) : (
                    <>
                      <WifiOff className="w-3 h-3 mr-0.5" />
                      <span>OFFLINE</span>
                    </>
                  )}
                </span>
              </div>

              <div className="space-y-2 text-xs font-mono text-slate-600 dark:text-slate-300">
                <div className="flex justify-between">
                  <span className="text-slate-500">Last Seen Heartbeat</span>
                  <span className="font-bold text-slate-900 dark:text-white">{seen}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">IP Address</span>
                  <span className="text-cyan-400 font-bold">{device.ip_address ?? 'N/A'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">OTA Software</span>
                  <span>{device.software_version ?? 'v2.4.1'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Events Dispatched</span>
                  <span className="font-bold text-indigo-400">{device.events_today ?? 0}</span>
                </div>
              </div>
            </GlassCard>
          );
        })}
      </div>

      {!isLoading && !devices.length && !isError && (
        <GlassCard className="p-12 text-center text-slate-500 font-mono text-xs">
          <Server className="size-icon-state mx-auto mb-3 opacity-30" />
          <p>No edge node devices registered in system database.</p>
        </GlassCard>
      )}

      <GlassCard className="p-4 flex items-center gap-3 text-xs font-mono text-slate-500">
        <Activity className="w-4 h-4 text-cyan-400 animate-pulse" />
        Live edge polling interval: 15 seconds. High availability telemetry active.
      </GlassCard>
    </div>
  );
}
