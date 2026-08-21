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
        title="Edge Devices Monitoring Console"
        subtitle="Live camera edge-nodes health, heartbeat telemetry, and network status"
        actions={[
          <button
            key="refresh"
            onClick={handleRefresh}
            className="inline-flex items-center gap-2 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 px-4 py-2 text-xs font-sora font-semibold text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 cursor-pointer transition-colors"
          >
            <RefreshCcw className="w-4 h-4 text-[#0ea5e9]" /> Refresh Nodes
          </button>
        ]}
      />

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <GlassCard className="p-4 text-center">
          <p className="text-[11px] text-slate-500 uppercase tracking-wider">Online Edge Nodes</p>
          <p className="text-2xl font-sora font-extrabold text-emerald-600 dark:text-[#00E896] mt-1">{onlineCount}</p>
        </GlassCard>
        <GlassCard className="p-4 text-center">
          <p className="text-[11px] text-slate-500 uppercase tracking-wider">Offline Nodes</p>
          <p className="text-2xl font-sora font-extrabold text-rose-500 mt-1">{offlineCount}</p>
        </GlassCard>
        <GlassCard className="p-4 text-center">
          <p className="text-[11px] text-slate-500 uppercase tracking-wider">Latest Node Heartbeat</p>
          <p className="text-sm font-bold font-sora text-[#0ea5e9] mt-2">{lastSeenSummary}</p>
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
        <div className="rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 flex flex-col md:flex-row md:items-center md:justify-between gap-3 text-rose-500 font-mono text-xs">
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
            <GlassCard key={device.id} className="p-5 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <p className="text-[10px] text-slate-500 font-mono">{device.device_id}</p>
                  <h3 className="text-base font-bold font-sora text-slate-900 dark:text-white">{device.room_name ?? device.room_id}</h3>
                </div>
                <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-bold ${online ? 'bg-emerald-500/20 text-emerald-600 dark:text-[#00E896] border border-emerald-500/30' : 'bg-rose-500/20 text-rose-500 border border-rose-500/30'}`}>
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
                  <span className="text-slate-500">Last Seen</span>
                  <span className="font-bold text-slate-900 dark:text-white">{seen}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">IP Address</span>
                  <span className="text-[#0ea5e9]">{device.ip_address ?? 'N/A'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">OTA Software</span>
                  <span>{device.software_version ?? 'v2.4.1'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-500">Events Today</span>
                  <span className="font-bold text-[#6366f1]">{device.events_today ?? 0}</span>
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
        <Activity className="w-4 h-4 text-[#0ea5e9]" />
        Live polling interval: 15 seconds. High availability telemetry active.
      </GlassCard>
    </div>
  );
}
