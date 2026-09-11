import { useState } from 'react';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import { Plus, Search, Shield, UserCog, UserCheck, MoreVertical, RefreshCw } from 'lucide-react';
import { useUsers } from '@/hooks/useUsers';

export const Users = () => {
  const { data: usersList, isLoading } = useUsers();
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('');

  const filteredUsers = usersList?.filter(u => {
    const matchesSearch = u.displayName.toLowerCase().includes(search.toLowerCase()) || 
                          u.email?.toLowerCase().includes(search.toLowerCase());
    const matchesRole = roleFilter ? u.role === roleFilter : true;
    return matchesSearch && matchesRole;
  }) || [];

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="User & Access Governance Console"
        subtitle="Superadmin & Admin portal access: Manage user accounts, role permissions, and token policies"
        actions={[
          <button
            key="add-user"
            className="px-4 py-2 text-xs font-sora font-semibold rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white hover:scale-[1.02] shadow-md cursor-pointer transition-all flex items-center gap-2"
          >
            <Plus className="w-4 h-4" /> Add System User
          </button>
        ]}
      />

      {/* T7.7 — hero medallion block replaced by PageHeader. The gradient card,
          blurred colour orbs and 40px icon tile carried no information. */}
      <PageHeader
        title="IAM Role & Permission Management"
        subtitle="Manage administrative security privileges, provision departmental faculty logins, and audit active sessions."
      />

      {/* ── 2. Top Metric KPI Summary Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Total Users</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><UserCog className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{usersList?.length ?? 0}</p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Active Accounts</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><UserCheck className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">
            {usersList?.filter(u => u.is_active).length ?? 0}
          </p>
        </GlassCard>

        <GlassCard glow="red" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Administrators</span>
            <div className="p-2 rounded-xl bg-rose-500/20 text-rose-500"><Shield className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-rose-500">
            {usersList?.filter(u => u.role === 'admin' || u.role === 'superadmin').length ?? 0}
          </p>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Faculty Logins</span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><UserCog className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">
            {usersList?.filter(u => u.role === 'faculty').length ?? 0}
          </p>
        </GlassCard>
      </div>
      
      <GlassCard className="p-4">
        <div className="flex gap-4 flex-wrap">
          <div className="relative flex-1 min-w-[240px]">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search users by name or email..."
              value={search}
              onChange={e => setSearch(e.target.value)}
              className="w-full bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl pl-9 pr-4 py-2 text-slate-900 dark:text-white text-xs outline-none focus:border-cyan-400 transition-colors"
            />
          </div>
          <select
            value={roleFilter}
            onChange={e => setRoleFilter(e.target.value)}
            className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl px-4 py-2 text-slate-900 dark:text-white text-xs outline-none cursor-pointer focus:border-cyan-400 transition-colors"
          >
            <option value="" className="bg-white dark:bg-slate-900">All System Roles</option>
            <option value="admin" className="bg-white dark:bg-slate-900">Administrator</option>
            <option value="faculty" className="bg-white dark:bg-slate-900">Faculty</option>
            <option value="viewer" className="bg-white dark:bg-slate-900">Read-only Viewer</option>
          </select>
        </div>
      </GlassCard>

      <GlassCard className="p-0 overflow-hidden relative">
        {isLoading && (
          <div className="absolute inset-0 flex flex-col items-center justify-center bg-slate-950/40 backdrop-blur-xs z-10 min-h-[300px] text-xs font-mono text-slate-300">
            <RefreshCw className="animate-spin text-[#0ea5e9] size-icon-tile mb-3"/>
            <span>Loading user accounts...</span>
          </div>
        )}
        
        <div className="overflow-x-auto min-h-[300px]">
          <table className="w-full text-xs font-mono text-left">
            <thead>
              <tr className="border-b border-slate-200 dark:border-white/10 bg-slate-100 dark:bg-white/5 text-slate-500 uppercase">
                <th className="p-4 font-semibold">User Details</th>
                <th className="p-4 font-semibold">Role</th>
                <th className="p-4 font-semibold">Department</th>
                <th className="p-4 font-semibold">Status</th>
                <th className="p-4 font-semibold text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-white/5">
              {!isLoading && filteredUsers.map((u) => (
                <tr key={u.id} className="hover:bg-slate-100/50 dark:hover:bg-white/5 transition-colors">
                  <td className="p-4">
                    <div className="font-bold font-sora text-slate-900 dark:text-white">{u.displayName}</div>
                    <div className="text-[11px] text-slate-500">{u.email}</div>
                  </td>
                  <td className="p-4">
                    <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase
                       ${u.role === 'admin' ? 'bg-rose-500/20 text-rose-500 border border-rose-500/30' : 
                         u.role === 'faculty' ? 'bg-cyan-500/20 text-cyan-600 dark:text-cyan-400 border border-cyan-500/30' : 
                         'bg-slate-200 dark:bg-white/10 text-slate-600 dark:text-slate-300 border border-slate-300 dark:border-white/10'}
                    `}>
                      {u.role === 'admin' ? <Shield size={12}/> : <UserCog size={12}/>}
                      {u.role.charAt(0).toUpperCase() + u.role.slice(1)}
                    </span>
                  </td>
                  <td className="p-4 text-slate-600 dark:text-slate-300 font-bold">{u.department || 'All Departments'}</td>
                  <td className="p-4">
                    <span className={`inline-flex items-center gap-1.5 text-xs font-bold
                       ${u.is_active ? 'text-emerald-600 dark:text-[#00E896]' : 'text-slate-500'}
                    `}>
                      {u.is_active ? <UserCheck size={14}/> : <UserCog size={14}/>}
                      {u.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                  <td className="p-4 text-right">
                    <button className="text-slate-400 hover:text-slate-900 dark:hover:text-white transition-colors p-2 cursor-pointer">
                      <MoreVertical size={16} />
                    </button>
                  </td>
                </tr>
              ))}
              {!isLoading && filteredUsers.length === 0 && (
                <tr>
                  <td colSpan={5} className="p-12 text-center text-slate-500">
                    No users found matching current filters.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </GlassCard>
    </div>
  )
}
export default Users;
