import { useState, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { RefreshCcw, Activity, Shield, Cpu, Wifi, WifiOff, X, Server, Database, CheckCircle } from 'lucide-react';
import { format } from 'date-fns';
import { BarChart, Bar, XAxis, Tooltip as RechartsTooltip, ResponsiveContainer, Cell } from 'recharts';

// Mocks
const useDeviceStatus = () => {
  return {
    data: [
      { id: "NODE-01", room: "LH-201", status: "online", lastSeen: new Date(), ip: "192.168.1.101", firmware: "v2.1.4", eventsToday: 1450 },
      { id: "NODE-02", room: "LH-202", status: "online", lastSeen: new Date(Date.now() - 60000), ip: "192.168.1.102", firmware: "v2.1.4", eventsToday: 890 },
      { id: "NODE-03", room: "LAB-1", status: "offline", lastSeen: new Date(Date.now() - 4500000), ip: "192.168.1.103", firmware: "v2.1.3", eventsToday: 42 },
      { id: "NODE-04", room: "LH-305", status: "online", lastSeen: new Date(Date.now() - 120000), ip: "192.168.1.104", firmware: "v2.1.4", eventsToday: 1120 },
    ],
    health: {
      db: "connected",
      redis: "connected",
      latency: 45,
      edgeNodes: "3 of 4 online"
    },
    isLoading: false,
    refetch: () => {}
  }
};

const MOCK_CHART_DATA = [
  { time: '08:00', events: 120 },
  { time: '09:00', events: 350 },
  { time: '10:00', events: 210 },
  { time: '11:00', events: 400 },
  { time: '12:00', events: 50 },
  { time: '13:00', events: 80 },
  { time: '14:00', events: 290 },
];

export default function Devices() {
  const { data: devices, health, refetch } = useDeviceStatus();
  const [lastRefreshed, setLastRefreshed] = useState(new Date());
  const [selectedDevice, setSelectedDevice] = useState<typeof devices[0] | null>(null);
  
  const onlineCount = devices.filter(d => d.status === 'online').length;
  const totalCount = devices.length;

  useEffect(() => {
    const timer = setInterval(() => {
      refetch();
      setLastRefreshed(new Date());
    }, 30000); // 30s poll
    return () => clearInterval(timer);
  }, [refetch]);

  const handleManualRefresh = () => {
    refetch();
    setLastRefreshed(new Date());
  };

  const getStatusText = (lastSeen: Date) => {
    const diffMins = (Date.now() - lastSeen.getTime()) / 60000;
    if (diffMins < 5) return { text: 'Just now', color: 'text-[#10b981]' };
    if (diffMins < 30) return { text: `${Math.floor(diffMins)} mins ago`, color: 'text-[#f59e0b]' };
    return { text: `> ${Math.floor(diffMins/60)} hrs ago`, color: 'text-[#ef4444]' };
  };

  return (
    <div className="min-h-screen bg-[#0a0f1e] text-slate-200 p-8 pb-32 font-sans overflow-x-hidden">
      <div className="max-w-7xl mx-auto space-y-8">
        
        {/* Header */}
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold font-sora text-white mb-2">Device Monitoring</h1>
            <p className="text-slate-400">Manage and monitor edge nodes in real-time</p>
          </div>
          
          <div className="flex items-center space-x-4 bg-white/5 border border-white/10 backdrop-blur-xl px-4 py-2 rounded-xl">
            <div className="text-right mr-2">
              <p className="text-xs text-slate-400">Last refreshed</p>
              <p className="text-sm font-medium font-sora text-slate-200">{format(lastRefreshed, 'HH:mm:ss a')}</p>
            </div>
            <button 
              onClick={handleManualRefresh}
              className="p-2 rounded-lg bg-[#00d4ff]/10 text-[#00d4ff] hover:bg-[#00d4ff]/20 transition-colors"
              title="Force Refresh"
            >
              <RefreshCcw className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* Status Overview Bar */}
        <div className="flex items-center space-x-6 p-4 rounded-2xl bg-white/5 border border-white/10 backdrop-blur-xl">
          <div className="flex items-center space-x-2">
             <span className="w-3 h-3 rounded-full bg-[#10b981] shadow-[0_0_10px_rgba(16,185,129,0.8)]" />
             <span className="text-slate-300 font-medium">Online: {onlineCount}</span>
          </div>
          <div className="w-px h-6 bg-white/10" />
          <div className="flex items-center space-x-2">
             <span className="w-3 h-3 rounded-full bg-[#ef4444] shadow-[0_0_10px_rgba(239,68,68,0.8)]" />
             <span className="text-slate-300 font-medium">Offline: {totalCount - onlineCount}</span>
          </div>
          <div className="w-px h-6 bg-white/10" />
          <div className="text-slate-400 font-medium">
             Total: {totalCount}
          </div>
        </div>

        {/* Device Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
          {devices.map((device) => {
            const status = getStatusText(device.lastSeen);
            const isOnline = device.status === 'online';
            
            return (
              <motion.div 
                whileHover={{ y: -5 }}
                key={device.id}
                onClick={() => setSelectedDevice(device)}
                className={`relative cursor-pointer p-6 rounded-2xl bg-white/5 border backdrop-blur-xl transition-all duration-300 ${
                  isOnline 
                  ? 'border-white/10 hover:border-[#10b981]/50 border-l-4 border-l-[#10b981]' 
                  : 'border-[#ef4444]/30 bg-[#ef4444]/5 hover:border-[#ef4444]/60 border-l-4 border-l-[#ef4444] shadow-[0_0_20px_rgba(239,68,68,0.1)]'
                }`}
              >
                {!isOnline && (
                  <div className="absolute top-0 right-0 bg-[#ef4444] text-white text-[10px] font-bold px-3 py-1 rounded-bl-lg rounded-tr-xl">
                    OFFLINE
                  </div>
                )}
                
                <div className="flex justify-between items-start mb-4">
                  <div>
                    <h3 className="text-xl font-bold font-sora text-white">{device.room}</h3>
                    <p className="text-xs font-mono text-slate-500 mt-1">{device.id}</p>
                  </div>
                  <div className="relative flex h-4 w-4">
                    {isOnline ? (
                      <>
                        <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-[#10b981] opacity-75"></span>
                        <span className="relative inline-flex rounded-full h-4 w-4 bg-[#10b981]"></span>
                      </>
                    ) : (
                      <span className="relative inline-flex rounded-full h-4 w-4 bg-[#ef4444]"></span>
                    )}
                  </div>
                </div>

                <div className="space-y-3 text-sm">
                  <div className="flex items-center justify-between pb-2 border-b border-white/5">
                    <span className="text-slate-400 flex items-center"><Activity className="w-4 h-4 mr-2" /> Events Today</span>
                    <span className="font-semibold text-white">{device.eventsToday.toLocaleString()}</span>
                  </div>
                  <div className="flex items-center justify-between pb-2 border-b border-white/5">
                    <span className="text-slate-400 flex items-center">{isOnline ? <Wifi className="w-4 h-4 mr-2" /> : <WifiOff className="w-4 h-4 mr-2" />} Last Seen</span>
                    <span className={`font-medium ${status.color}`}>{status.text}</span>
                  </div>
                  <div className="flex justify-between items-center pt-1 text-xs">
                    <span className="text-slate-500">{device.ip}</span>
                    <span className="text-slate-500">FW: {device.firmware}</span>
                  </div>
                </div>
              </motion.div>
            )
          })}
        </div>

      </div>

      {/* Fixed Health Panel */}
      <div className="fixed bottom-6 left-1/2 -translate-x-1/2 w-[90%] max-w-4xl bg-[#111827]/90 border border-white/10 backdrop-blur-2xl px-8 py-4 rounded-2xl flex items-center justify-between shadow-2xl z-40 text-sm">
        <div className="flex items-center space-x-3">
          <Database className="w-5 h-5 text-slate-400" />
          <span className="text-slate-300">Database:</span>
          {health.db === 'connected' ? <span className="text-[#10b981] font-medium flex items-center"><CheckCircle className="w-4 h-4 mr-1"/> OK</span> : <span className="text-[#ef4444] font-medium">Down</span>}
        </div>
        <div className="w-px h-6 bg-white/10" />
        <div className="flex items-center space-x-3">
          <Server className="w-5 h-5 text-slate-400" />
          <span className="text-slate-300">Redis:</span>
          {health.redis === 'connected' ? <span className="text-[#10b981] font-medium flex items-center"><CheckCircle className="w-4 h-4 mr-1"/> OK</span> : <span className="text-[#ef4444] font-medium">Down</span>}
        </div>
        <div className="w-px h-6 bg-white/10" />
        <div className="flex items-center space-x-3">
          <Cpu className="w-5 h-5 text-slate-400" />
          <span className="text-slate-300">Nodes:</span>
          <span className="text-[#00d4ff] font-medium">{health.edgeNodes}</span>
        </div>
        <div className="w-px h-6 bg-white/10" />
        <div className="flex items-center space-x-2">
          <Activity className="w-5 h-5 text-slate-400" />
          <span className="text-slate-300">API: <span className="text-[#10b981] font-mono">{health.latency}ms</span></span>
        </div>
      </div>

      {/* Right Drawer for Detail */}
      <AnimatePresence>
        {selectedDevice && (
          <>
            <motion.div 
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setSelectedDevice(null)}
              className="fixed inset-0 bg-black/60 backdrop-blur-sm z-50"
            />
            <motion.div 
              initial={{ x: '100%' }}
              animate={{ x: 0 }}
              exit={{ x: '100%' }}
              transition={{ type: "spring", damping: 25, stiffness: 200 }}
              className="fixed top-0 right-0 h-full w-full max-w-md bg-[#111827] border-l border-white/10 shadow-2xl z-50 p-6 flex flex-col"
            >
              <div className="flex items-center justify-between mb-8">
                <div>
                  <h2 className="text-2xl font-bold font-sora text-white">{selectedDevice.room}</h2>
                  <p className="text-slate-400 font-mono text-sm">{selectedDevice.id}</p>
                </div>
                <button onClick={() => setSelectedDevice(null)} className="p-2 rounded-full bg-white/5 hover:bg-white/10 text-slate-400 transition-colors">
                  <X className="w-6 h-6" />
                </button>
              </div>

              <div className="flex items-center space-x-4 mb-8 bg-white/5 p-4 rounded-xl border border-white/5">
                <div className={`p-3 rounded-full ${selectedDevice.status === 'online' ? 'bg-[#10b981]/20 text-[#10b981]' : 'bg-[#ef4444]/20 text-[#ef4444]'}`}>
                  {selectedDevice.status === 'online' ? <Shield className="w-6 h-6" /> : <WifiOff className="w-6 h-6" />}
                </div>
                <div>
                  <p className="text-white font-bold capitalize">{selectedDevice.status}</p>
                  <p className="text-xs text-slate-400">IP: {selectedDevice.ip} · FW: {selectedDevice.firmware}</p>
                </div>
              </div>

              <div className="flex-1 overflow-y-auto pr-2 space-y-8 custom-scrollbar">
                
                {/* Chart Section */}
                <div className="space-y-4">
                  <h3 className="text-sm font-bold text-slate-300 uppercase tracking-wider">Event Volume (24h)</h3>
                  <div className="h-48 w-full bg-white/5 border border-white/5 rounded-xl p-4">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={MOCK_CHART_DATA}>
                        <XAxis dataKey="time" stroke="#94a3b8" fontSize={10} tickLine={false} axisLine={false} />
                        <RechartsTooltip 
                          cursor={{ fill: 'rgba(255,255,255,0.05)' }} 
                          contentStyle={{ backgroundColor: '#111827', borderColor: 'rgba(255,255,255,0.1)', borderRadius: '8px' }}
                        />
                        <Bar dataKey="events" radius={[4, 4, 0, 0]}>
                           {MOCK_CHART_DATA.map((entry, index) => (
                              <Cell key={`cell-${index}`} fill={entry.events > 300 ? '#00d4ff' : '#7c3aed'} />
                            ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                {/* Recent Events List */}
                <div className="space-y-4">
                  <h3 className="text-sm font-bold text-slate-300 uppercase tracking-wider">Latest Activity</h3>
                  <div className="space-y-3">
                    {[1, 2, 3, 4, 5].map((i) => (
                      <div key={i} className="flex items-center justify-between p-3 rounded-lg bg-white/5 border border-white/5">
                        <div className="flex items-center space-x-3">
                          <div className="w-8 h-8 rounded-full bg-white/10 flex items-center justify-center">
                            <Activity className="w-4 h-4 text-[#00d4ff]" />
                          </div>
                          <div>
                            <p className="text-sm font-medium text-slate-200">Face Detected</p>
                            <p className="text-xs text-slate-500">Confidence: {(Math.random() * (99 - 85) + 85).toFixed(1)}%</p>
                          </div>
                        </div>
                        <span className="text-xs text-slate-400">{i * 2} mins ago</span>
                      </div>
                    ))}
                  </div>
                </div>

              </div>

              <div className="pt-6 mt-auto border-t border-white/10">
                 <button className="w-full py-3 rounded-xl border border-white/10 text-white font-medium hover:bg-white/5 transition-colors">
                   View Full Logs
                 </button>
              </div>
            </motion.div>
          </>
        )}
      </AnimatePresence>

    </div>
  );
}
