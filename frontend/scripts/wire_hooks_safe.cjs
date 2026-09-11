const fs = require('fs');

const summaryContent = `import { PageHeader } from '@/components/ui/PageHeader';
import { SubjectBar } from '@/components/charts/SubjectBar';
import { AttendanceDonut } from '@/components/charts/AttendanceDonut';
import MetricCard from '@/components/ui/MetricCard';
import { Users, AlertTriangle, XOctagon, ShieldCheck, RefreshCw } from 'lucide-react';
import { useSummary } from '@/hooks/useSummary';

export const Summary = () => {
  const { data, isLoading, error } = useSummary();

  if (isLoading) {
     return <div className="h-full w-full flex items-center justify-center min-h-[400px]">
       <RefreshCw className="animate-spin text-cyan w-8 h-8" />
     </div>;
  }

  if (error || !data) return <div className="text-danger flex items-center justify-center p-8">Failed to load summary stats.</div>;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports & Summary"
        description="R22 Regulation Attendance Analytics & Overview (Review Cycle Week 4, 8, 12, 15)"
      />

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-6">
        <MetricCard
          title="Overall Attendance"
          value={data.overall}
          unit="%"
          icon={<ShieldCheck />}
          trend={data.trends}
          glow="cyan"
          subtitle="All Branches (CS, AI, etc.)"
        />
        <MetricCard
          title="Eligible (≥75%)"
          value={data.eligible}
          icon={<Users />}
          trend={{ value: 5.4, label: 'vs last week', up: true }}
          glow="green"
          subtitle="Exam Eligible"
        />
        <MetricCard
          title="Conditional (65-74%)"
          value={data.conditional}
          icon={<AlertTriangle />}
          glow="violet"
          subtitle="Needs HOD Condonation"
        />
        <MetricCard
          title="Barred (<65%)"
          value={data.barred}
          icon={<XOctagon />}
          trend={{ value: 1.2, label: 'higher', up: false }}
          glow="red"
          subtitle="Ineligible for exams"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2">
          <SubjectBar />
        </div>
        <div>
          <AttendanceDonut />
        </div>
      </div>
      
      <div className="glass p-6 group">
        <h3 className="text-lg font-sora font-semibold text-white mb-4 flex items-center gap-2">
           <AlertTriangle className="text-warning h-5 w-5" />
           Upcoming Review Alert
        </h3>
        <p className="text-muted text-sm leading-relaxed mb-4">
          The next R22 compliance review (Week 8) is scheduled on Friday. Students falling below 75% in L/T/P will be automatically marked as conditional or barred. Ensure faculty overrides are completed by Thursday.
        </p>
      </div>
    </div>
  )
}
`;

const timetableContent = `import { useState } from 'react';
import { PageHeader } from '@/components/ui/PageHeader';
import { Button } from '@/components/ui/Button';
import { Upload, FileDown, Settings, Clock, RefreshCw } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { useTimetable } from '@/hooks/useTimetable';

export const Timetable = () => {
  const [branch, setBranch] = useState('AI');
  const [year, setYear] = useState('1');
  const [section, setSection] = useState('A');
  
  const { data: scheduleData, isLoading, isFetching } = useTimetable(branch, year, section);

  const branches = ['CS', 'AI', 'CY', 'DS', 'CB', 'IT', 'BM', 'EE', 'EC', 'ME', 'CH', 'CE', 'RA', 'TT', 'BT', 'BI', 'FT', 'AG'];
  const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const hours = ['09:00', '10:00', '11:00', '12:00', '13:00', '14:00', '15:00', '16:00'];

  return (
    <div className="space-y-6">
      <PageHeader 
        title="Class Timetable" 
        description="Manage schedules and automatic session generation (L/T/P)" 
        action={
          <div className="flex gap-3">
             <Button variant="outline"><FileDown className="mr-2 h-4 w-4"/> Export</Button>
             <Button><Upload className="mr-2 h-4 w-4"/> Import Timetable</Button>
          </div>
        }
      />

      <div className="glass p-5 flex flex-wrap gap-4 items-end">
        <div>
          <label className="block text-xs font-medium text-muted uppercase mb-1">Branch</label>
          <select value={branch} onChange={e => setBranch(e.target.value)} className="bg-slate border border-white/10 rounded-md px-3 py-2 text-primary focus:outline-none focus:border-cyan outline-none text-sm min-w-[120px]">
            {branches.map(b => <option key={b} value={b}>{b}</option>)}
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-muted uppercase mb-1">Year</label>
          <select value={year} onChange={e => setYear(e.target.value)} className="bg-slate border border-white/10 rounded-md px-3 py-2 text-primary focus:outline-none focus:border-cyan outline-none text-sm">
            <option value="1">1st Year</option>
            <option value="2">2nd Year</option>
            <option value="3">3rd Year</option>
            <option value="4">4th Year</option>
          </select>
        </div>
        <div>
          <label className="block text-xs font-medium text-muted uppercase mb-1">Section</label>
          <select value={section} onChange={e => setSection(e.target.value)} className="bg-slate border border-white/10 rounded-md px-3 py-2 text-primary focus:outline-none focus:border-cyan outline-none text-sm">
            <option value="A">Section A</option>
            <option value="B">Section B</option>
            <option value="C">Section C</option>
          </select>
        </div>
        <div className="flex-1" />
        {isFetching && <RefreshCw className="animate-spin text-cyan w-5 h-5 mr-4" />}
        <Button variant="outline"><Settings className="mr-2 h-4 w-4" /> Config</Button>
      </div>

      <div className="glass overflow-x-auto relative min-h-[400px]">
        {isLoading ? (
          <div className="absolute inset-0 flex items-center justify-center bg-navy/50 backdrop-blur-sm z-10 rounded-2xl">
             <RefreshCw className="animate-spin text-cyan w-8 h-8" />
          </div>
        ) : null}
        
        <div className="min-w-[800px]">
          <div className="grid grid-cols-9 border-b border-white/10 text-muted uppercase tracking-wider text-xs font-medium bg-white/5">
            <div className="p-4 text-center border-r border-white/10">Day / Time</div>
            {hours.map(h => <div key={h} className="p-4 text-center border-r border-white/10 last:border-0"><Clock className="inline-block w-3 h-3 mr-1"/>{h}</div>)}
          </div>
          {days.map(day => (
            <div key={day} className="grid grid-cols-9 border-b border-white/10 last:border-0">
              <div className="p-4 font-sora font-semibold flex items-center justify-center border-r border-white/10 bg-white/[0.02]">
                {day}
              </div>
              {hours.map(h => {
                const cell = scheduleData?.[day]?.find((c: any) => c.hour === h);
                return (
                  <div key={h} className="p-2 border-r border-white/10 last:border-0 min-h-[80px]">
                     <AnimatePresence>
                     {cell && (
                        <motion.div initial={{opacity:0, scale:0.95}} animate={{opacity:1, scale:1}} exit={{opacity:0, scale:0.95}} className={\`h-full rounded-lg p-2 
                           \${cell.type === 'L' ? 'bg-cyan/10 border border-cyan/20' : 
                             cell.type === 'P' ? 'bg-violet/10 border border-violet/20' : 
                             'bg-success/10 border border-success/20'}
                        \`}>
                           <div className="text-xs font-semibold text-white mb-1">{cell.name}</div>
                           <div className={\`inline-flex items-center justify-center px-1.5 py-0.5 rounded text-[10px] font-bold
                               \${cell.type === 'L' ? 'bg-cyan/20 text-cyan' : 
                                 cell.type === 'P' ? 'bg-violet/20 text-violet' : 
                                 'bg-success/20 text-success'}
                           \`}>
                             {cell.type === 'L' ? 'Lecture' : cell.type === 'P' ? 'Practical' : 'Tutorial'}
                           </div>
                        </motion.div>
                     )}
                     </AnimatePresence>
                  </div>
                )
              })}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
`;

const usersContent = `import { useState } from 'react';
import { PageHeader } from '@/components/ui/PageHeader';
import { Button } from '@/components/ui/Button';
import { Plus, Search, Shield, UserCog, UserCheck, MoreVertical, RefreshCw } from 'lucide-react';
import { useUsers } from '@/hooks/useUsers';

export const Users = () => {
  const { data: usersList, isLoading } = useUsers();
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('');

  const filteredUsers = usersList?.filter(u => {
    const matchesSearch = u.name.toLowerCase().includes(search.toLowerCase()) || 
                          u.email?.toLowerCase().includes(search.toLowerCase());
    const matchesRole = roleFilter ? u.role === roleFilter : true;
    return matchesSearch && matchesRole;
  }) || [];

  return (
    <div className="space-y-6">
      <PageHeader 
        title="User Management" 
        description="Superadmin & Admin access: Manage portal access and roles (faculty, admin, viewer)"
        action={<Button><Plus className="mr-2 h-4 w-4"/> Add User</Button>}
      />
      
      <div className="flex gap-4">
        <div className="relative flex-1 max-w-sm">
           <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted" />
           <input type="text" placeholder="Search users by name or email..." value={search} onChange={e => setSearch(e.target.value)} className="w-full bg-slate border border-white/10 rounded-xl pl-9 pr-4 py-2 text-sm focus:outline-none focus:border-cyan text-white" />
        </div>
        <select value={roleFilter} onChange={e => setRoleFilter(e.target.value)} className="bg-slate border border-white/10 rounded-xl px-4 py-2 text-sm text-white focus:outline-none focus:border-cyan">
           <option value="">All Roles</option>
           <option value="admin">Admin</option>
           <option value="faculty">Faculty</option>
           <option value="viewer">Viewer</option>
        </select>
      </div>

      <div className="glass overflow-hidden relative">
        {isLoading && (
          <div className="absolute inset-0 flex flex-col items-center justify-center bg-navy/50 backdrop-blur-sm z-10 min-h-[300px]">
            <RefreshCw className="animate-spin text-cyan w-8 h-8 mb-4"/>
            <span className="text-muted">Loading users...</span>
          </div>
        )}
        
        <div className="overflow-x-auto min-h-[300px]">
          <table className="w-full text-left border-collapse min-w-[600px]">
            <thead>
              <tr className="border-b border-white/10 bg-white/5 text-xs text-muted uppercase tracking-wider">
                <th className="p-4 font-medium">User Details</th>
                <th className="p-4 font-medium">Role</th>
                <th className="p-4 font-medium">Branch</th>
                <th className="p-4 font-medium">Status</th>
                <th className="p-4 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {!isLoading && filteredUsers.map((u) => (
                <tr key={u.id} className="border-b border-white/5 hover:bg-white/5 transition-colors">
                  <td className="p-4">
                    <div className="font-semibold text-primary">{u.name}</div>
                    <div className="text-sm text-muted">{u.email}</div>
                  </td>
                  <td className="p-4">
                    <span className={\`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold
                       \${u.role === 'admin' ? 'bg-danger/10 text-danger border border-danger/20' : 
                         u.role === 'faculty' ? 'bg-cyan/10 text-cyan border border-cyan/20' : 
                         'bg-muted/10 text-muted border border-muted/20'}
                    \`}>
                      {u.role === 'admin' ? <Shield size={12}/> : <UserCog size={12}/>}
                      {u.role.charAt(0).toUpperCase() + u.role.slice(1)}
                    </span>
                  </td>
                  <td className="p-4 text-sm text-muted">{u.department || 'All'}</td>
                  <td className="p-4">
                    <span className={\`inline-flex items-center gap-1.5 text-xs font-semibold
                       \${u.is_active ? 'text-success' : 'text-muted'}
                    \`}>
                      {u.is_active ? <UserCheck size={14}/> : <UserCog size={14}/>}
                      {u.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                  <td className="p-4 text-right">
                    <button className="text-muted hover:text-white transition-colors p-2"><MoreVertical size={16} /></button>
                  </td>
                </tr>
              ))}
              {!isLoading && filteredUsers.length === 0 && (
                 <tr>
                   <td colSpan={5} className="p-8 text-center text-muted">No users found</td>
                 </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
`;

const auditContent = `import { useState } from 'react';
import { PageHeader } from '@/components/ui/PageHeader';
import { Search, Download, ShieldAlert, Activity, RefreshCw } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { useAudit } from '@/hooks/useAudit';
import { useDebounce } from '@/hooks/useDebounce';

export const Audit = () => {
  const [searchTerm, setSearchTerm] = useState('');
  const debouncedSearch = useDebounce(searchTerm, 500);
  const { data: auditLogs, isLoading, isFetching } = useAudit(debouncedSearch);

  return (
    <div className="space-y-6">
      <PageHeader 
        title="Audit Log" 
        description="System-wide activity ledger. Required for compliance and security reviews." 
        action={<Button variant="outline"><Download className="mr-2 h-4 w-4"/> Export Logs</Button>}
      />

      <div className="flex gap-4 items-center">
        <div className="relative flex-1 max-w-md">
           <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted" />
           <input type="text" placeholder="Search specific actions or users..." value={searchTerm} onChange={e => setSearchTerm(e.target.value)} className="w-full bg-slate border border-white/10 rounded-xl pl-9 pr-4 py-2 text-sm focus:outline-none focus:border-cyan text-white" />
        </div>
        {isFetching && <RefreshCw className="animate-spin text-muted w-4 h-4" />}
      </div>

      <div className="glass overflow-hidden relative">
        {isLoading && (
          <div className="absolute inset-0 flex flex-col items-center justify-center bg-navy/50 backdrop-blur-sm z-10 min-h-[300px]">
            <RefreshCw className="animate-spin text-cyan w-8 h-8 mb-4"/>
          </div>
        )}
        <div className="overflow-x-auto min-h-[300px]">
          <table className="w-full text-left border-collapse min-w-[600px]">
            <thead>
              <tr className="border-b border-white/10 bg-white/5 text-xs text-muted uppercase tracking-wider">
                <th className="p-4 font-medium">Timestamp</th>
                <th className="p-4 font-medium">Action</th>
                <th className="p-4 font-medium">User & Network</th>
                <th className="p-4 font-medium">Details</th>
              </tr>
            </thead>
            <tbody>
              {!isLoading && auditLogs?.map((log) => {
                 const severity = log.action === 'SYSTEM_CONFIG' ? 'danger' : 
                                  log.action.includes('FAIL') || log.action.includes('OVERRIDE') ? 'warning' : 'info';
                 return (
                  <tr key={log.id} className="border-b border-white/5 hover:bg-white/5 transition-colors text-sm">
                    <td className="p-4 text-muted whitespace-nowrap">
                       {new Date(log.timestamp).toLocaleString()}
                    </td>
                    <td className="p-4">
                      <span className={\`inline-flex items-center gap-1.5 px-2.5 py-1 rounded border text-xs font-semibold
                        \${severity === 'danger' ? 'bg-danger/10 text-danger border-danger/20' : 
                          severity === 'warning' ? 'bg-warning/10 text-warning border-warning/20' : 
                          'bg-cyan/10 text-cyan border-cyan/20'}
                      \`}>
                        {severity === 'danger' || severity === 'warning' ? <ShieldAlert size={12}/> : <Activity size={12}/>}
                        {log.action}
                      </span>
                    </td>
                    <td className="p-4">
                      <div className="font-medium text-white">{log.user_name}</div>
                      <div className="text-xs text-muted">{log.ip_address}</div>
                    </td>
                    <td className="p-4 text-muted">{log.details?.note || '-'}</td>
                  </tr>
                )
              })}
              {!isLoading && auditLogs?.length === 0 && (
                <tr>
                  <td colSpan={4} className="p-8 text-center text-muted">No audit logs found</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
`;

fs.writeFileSync('C:/Users/ggvfj/Downloads/All Projects/Smart_attendance/frontend/src/pages/Summary.tsx', summaryContent);
fs.writeFileSync('C:/Users/ggvfj/Downloads/All Projects/Smart_attendance/frontend/src/pages/Timetable.tsx', timetableContent);
fs.writeFileSync('C:/Users/ggvfj/Downloads/All Projects/Smart_attendance/frontend/src/pages/Users.tsx', usersContent);
fs.writeFileSync('C:/Users/ggvfj/Downloads/All Projects/Smart_attendance/frontend/src/pages/Audit.tsx', auditContent);

console.log('Hooks wired successfully!');
