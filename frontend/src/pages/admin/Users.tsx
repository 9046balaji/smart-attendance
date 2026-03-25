import { useState } from 'react';
import PageHeader from '@/components/ui/PageHeader';
import { Button } from '@/components/ui/Button';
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
    <div className="space-y-6">
    <PageHeader
      title="User Management"
      subtitle="Superadmin & Admin access: Manage portal access and roles (faculty, admin, viewer)"
      actions={<Button><Plus className="mr-2 h-4 w-4"/> Add User</Button>}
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
                    <div className="font-semibold text-primary">{u.displayName}</div>
                    <div className="text-sm text-muted">{u.email}</div>
                  </td>
                  <td className="p-4">
                    <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold
                       ${u.role === 'admin' ? 'bg-danger/10 text-danger border border-danger/20' : 
                         u.role === 'faculty' ? 'bg-cyan/10 text-cyan border border-cyan/20' : 
                         'bg-muted/10 text-muted border border-muted/20'}
                    `}>
                      {u.role === 'admin' ? <Shield size={12}/> : <UserCog size={12}/>}
                      {u.role.charAt(0).toUpperCase() + u.role.slice(1)}
                    </span>
                  </td>
                  <td className="p-4 text-sm text-muted">{u.department || 'All'}</td>
                  <td className="p-4">
                    <span className={`inline-flex items-center gap-1.5 text-xs font-semibold
                       ${u.is_active ? 'text-success' : 'text-muted'}
                    `}>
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
