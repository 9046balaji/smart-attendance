import { useMemo } from 'react';
import { Activity, RefreshCcw, Server, Wifi, WifiOff } from 'lucide-react';
import { formatDistanceToNow } from 'date-fns';
import toast from 'react-hot-toast';
import { useDevices } from '@/hooks/useDevices';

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
    <div className="min-h-screen bg-[#0a0f1e] text-slate-200 p-8 pb-20 font-sans">
      <div className="max-w-7xl mx-auto space-y-8">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold font-sora text-white mb-2">Device Monitoring</h1>
            <p className="text-slate-400">Live edge-node health from backend API polling.</p>
          </div>
          <button
            onClick={handleRefresh}
            className="inline-flex items-center rounded-lg bg-cyan-500/15 border border-cyan-500/30 text-cyan-300 px-4 py-2"
          >
            <RefreshCcw className="w-4 h-4 mr-2" /> Refresh
          </button>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="rounded-xl border border-white/10 bg-white/5 p-4">
            <p className="text-sm text-slate-400">Online Nodes</p>
            <p className="text-2xl font-bold text-emerald-400 mt-1">{onlineCount}</p>
          </div>
          <div className="rounded-xl border border-white/10 bg-white/5 p-4">
            <p className="text-sm text-slate-400">Offline Nodes</p>
            <p className="text-2xl font-bold text-red-400 mt-1">{offlineCount}</p>
          </div>
          <div className="rounded-xl border border-white/10 bg-white/5 p-4">
            <p className="text-sm text-slate-400">Latest Heartbeat</p>
            <p className="text-sm font-semibold text-slate-200 mt-2">{lastSeenSummary}</p>
          </div>
        </div>

        {isLoading && (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
            {Array.from({ length: 6 }).map((_, idx) => (
              <div key={idx} className="rounded-2xl border border-white/10 bg-white/5 p-5 space-y-4 animate-pulse">
                <div className="flex items-center justify-between">
                  <div className="space-y-2">
                    <div className="h-3 w-24 rounded bg-white/10" />
                    <div className="h-5 w-36 rounded bg-white/15" />
                  </div>
                  <div className="h-6 w-20 rounded bg-white/10" />
                </div>
                <div className="space-y-3">
                  <div className="h-4 w-full rounded bg-white/10" />
                  <div className="h-4 w-full rounded bg-white/10" />
                  <div className="h-4 w-full rounded bg-white/10" />
                  <div className="h-4 w-full rounded bg-white/10" />
                </div>
              </div>
            ))}
          </div>
        )}

        {isError && (
          <div className="rounded-xl border border-red-500/40 bg-red-500/15 p-4 flex flex-col md:flex-row md:items-center md:justify-between gap-3">
            <p className="text-red-200 font-medium">Unable to reach device nodes — data may be stale</p>
            <button
              onClick={() => {
                void refetch();
              }}
              className="inline-flex items-center rounded-lg border border-red-300/40 bg-red-500/10 text-red-200 px-4 py-2 text-sm font-medium hover:bg-red-500/20"
            >
              <RefreshCcw className="w-4 h-4 mr-2" /> Retry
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
              <div key={device.id} className="rounded-2xl border border-white/10 bg-white/5 p-5 space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <p className="text-xs text-slate-500">{device.device_id}</p>
                    <h3 className="text-lg font-semibold text-white">{device.room_name ?? device.room_id}</h3>
                  </div>
                  <span className={`inline-flex items-center px-2 py-1 rounded text-xs ${online ? 'bg-emerald-500/20 text-emerald-300' : 'bg-red-500/20 text-red-300'}`}>
                    {online ? <Wifi className="w-3 h-3 mr-1" /> : <WifiOff className="w-3 h-3 mr-1" />}
                    {online ? 'online' : 'offline'}
                  </span>
                </div>

                <div className="space-y-2 text-sm text-slate-300">
                  <div className="flex justify-between">
                    <span className="text-slate-400">Last Seen</span>
                    <span>{seen}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">IP</span>
                    <span>{device.ip_address ?? 'N/A'}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Version</span>
                    <span>{device.software_version ?? 'N/A'}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-400">Events Today</span>
                    <span>{device.events_today ?? 0}</span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {!isLoading && !devices.length && !isError && (
          <div className="rounded-xl border border-white/10 bg-white/5 p-10 text-center text-slate-400">
            <Server className="w-8 h-8 mx-auto mb-3" />
            No device records available.
          </div>
        )}

        <div className="rounded-xl border border-white/10 bg-white/5 p-4 flex items-center gap-3 text-sm text-slate-400">
          <Activity className="w-4 h-4" />
          Polling interval: 15s. If this panel shows errors, node health is unavailable rather than mocked.
        </div>
      </div>
    </div>
  );
}
