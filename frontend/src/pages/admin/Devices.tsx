import { useMemo } from 'react';
import { Activity, RefreshCcw, Server, WifiOff } from 'lucide-react';
import { formatDistanceToNow } from 'date-fns';
import toast from 'react-hot-toast';
import { useDevices } from '@/hooks/useDevices';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';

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

      {/* ── 1. Hero Edge Fleet Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-emerald-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-emerald-500 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <Server className="w-5 h-5 text-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  {onlineCount} Nodes Active
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  OTA Firmware v2.4.1
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Edge Camera Hardware Infrastructure
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Real-time Raspberry Pi 5 & NUC node health, SCRFD frame processing latencies, and encrypted Redis event sender pipelines.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Online Edge Nodes</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><Server className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">{onlineCount}</p>
        </GlassCard>

        <GlassCard glow="red" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Offline / Degraded</span>
            <div className="p-2 rounded-xl bg-rose-500/20 text-rose-500"><WifiOff className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-rose-500">{offlineCount}</p>
        </GlassCard>

        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Latest Heartbeat</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><Activity className="w-4 h-4" /></div>
          </div>
          <p className="text-sm sm:text-base font-bold font-sora text-cyan-400 mt-2 truncate">{lastSeenSummary}</p>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Total Events Today</span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><Activity className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">
            {devices.reduce((acc, d) => acc + (d.events_today ?? 0), 0)}
          </p>
        </GlassCard>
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
          <Server className="w-10 h-10 mx-auto mb-3 opacity-30" />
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
