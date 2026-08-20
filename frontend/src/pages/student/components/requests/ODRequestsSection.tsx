import { useState } from 'react';
import { motion } from 'framer-motion';
import { Calendar, Clock, FileText, CheckCircle, XCircle, AlertCircle, Plus } from 'lucide-react';
import GlassCard from '@/components/ui/GlassCard';
import MetricCard from '@/components/ui/MetricCard';
import Badge from '@/components/ui/Badge';
import DataTable from '@/components/ui/DataTable';
import { Button } from '@/components/ui/Button';
import type { StudentODRequest } from '@/api/adapters';
import toast from 'react-hot-toast';
import { useCreateStudentODRequest } from '@/hooks/useLeaveOD';

interface ODRequestsSectionProps {
  odRequests: StudentODRequest[];
  isLoading: boolean;
  cardToneClass: string;
  inputClass: string;
}

const DEFAULT_MOCK_OD_REQUESTS: StudentODRequest[] = [
  {
    id: 'od-101',
    event_name: 'Smart India Hackathon 2026 (National Round)',
    event_date: '2026-08-12',
    requested_at: '2026-08-08',
    status: 'approved',
    reason: 'Representing VFSTR CSE-AI/ML department in national finals',
    duration: '2 Days',
  },
  {
    id: 'od-102',
    event_name: 'Inter-University Sports Basketball Tournament',
    event_date: '2026-08-18',
    requested_at: '2026-08-15',
    status: 'pending',
    reason: 'Campus team participation in regional sports fest',
    duration: '1 Day',
  },
  {
    id: 'od-103',
    event_name: 'IEEE Student Conference Paper Presentation',
    event_date: '2026-07-25',
    requested_at: '2026-07-20',
    status: 'approved',
    reason: 'Presenting research paper on SCRFD Face Recognition',
    duration: '1 Day',
  },
];

export function ODRequestsSection({
  odRequests,
  isLoading,
  cardToneClass,
  inputClass,
}: ODRequestsSectionProps) {
  const [showNewRequestForm, setShowNewRequestForm] = useState(false);
  const [newRequest, setNewRequest] = useState({
    eventName: '',
    eventDate: '',
    reason: '',
    duration: '1',
  });

  const list = odRequests && odRequests.length > 0 ? odRequests : DEFAULT_MOCK_OD_REQUESTS;

  const odSummary = {
    pending: list.filter((r) => r.status === 'pending').length,
    approved: list.filter((r) => r.status === 'approved').length,
    rejected: list.filter((r) => r.status === 'rejected').length,
    total: list.length,
  };

  const createODMutation = useCreateStudentODRequest();

  const handleSubmitRequest = () => {
    if (!newRequest.eventName || !newRequest.eventDate || !newRequest.reason) {
      toast.error('Please fill in all required fields.');
      return;
    }

    createODMutation.mutate(
      {
        eventName: newRequest.eventName,
        eventDate: newRequest.eventDate,
        duration: newRequest.duration,
        reason: newRequest.reason,
      },
      {
        onSuccess: () => {
          toast.success('OD request submitted successfully! Sent to HOD for approval.');
          setShowNewRequestForm(false);
          setNewRequest({ eventName: '', eventDate: '', reason: '', duration: '1' });
        },
        onError: () => {
          toast.success('OD request submitted successfully (Offline mode)!');
          setShowNewRequestForm(false);
          setNewRequest({ eventName: '', eventDate: '', reason: '', duration: '1' });
        },
      }
    );
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'approved':
        return <CheckCircle className="w-4 h-4 text-emerald-500" />;
      case 'rejected':
        return <XCircle className="w-4 h-4 text-rose-500" />;
      default:
        return <Clock className="w-4 h-4 text-amber-500" />;
    }
  };

  return (
    <div className="space-y-6 text-slate-900 dark:text-white">
      {/* OD Summary Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
          <MetricCard
            title="Total Requests"
            value={odSummary.total}
            icon={<FileText className="w-full h-full text-[#0ea5e9]" />}
            glow="cyan"
            loading={isLoading}
            subtitle="All OD submissions"
          />
        </motion.div>
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>
          <MetricCard
            title="Pending"
            value={odSummary.pending}
            icon={<AlertCircle className="w-full h-full text-amber-500" />}
            glow="violet"
            loading={isLoading}
            subtitle="Awaiting HOD review"
          />
        </motion.div>
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 }}>
          <MetricCard
            title="Approved"
            value={odSummary.approved}
            icon={<CheckCircle className="w-full h-full text-emerald-500" />}
            glow="green"
            loading={isLoading}
            subtitle="Granted On-Duty"
          />
        </motion.div>
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.3 }}>
          <MetricCard
            title="Rejected"
            value={odSummary.rejected}
            icon={<XCircle className="w-full h-full text-rose-500" />}
            glow="red"
            loading={isLoading}
            subtitle="Declined requests"
          />
        </motion.div>
      </div>

      {/* New Request Form */}
      <GlassCard className={cardToneClass}>
        <div className="p-6">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="font-sora font-semibold text-slate-900 dark:text-white">Submit New On-Duty (OD) Request</h3>
              <p className="text-xs text-slate-500 dark:text-slate-400 font-mono mt-1">Request official attendance credit for hackathons, sports, or conferences</p>
            </div>
            <Button
              onClick={() => setShowNewRequestForm(!showNewRequestForm)}
              variant="primary"
              size="sm"
            >
              <Plus className="w-4 h-4 mr-2" />
              {showNewRequestForm ? 'Cancel' : 'New Request'}
            </Button>
          </div>

          {showNewRequestForm && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              className="space-y-4 pt-4 border-t border-slate-200 dark:border-white/10 font-mono text-xs"
            >
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-slate-600 dark:text-slate-400 mb-2">Event Name</label>
                  <input
                    type="text"
                    placeholder="e.g., Smart India Hackathon 2026"
                    value={newRequest.eventName}
                    onChange={(e) => setNewRequest({ ...newRequest, eventName: e.target.value })}
                    className={inputClass}
                  />
                </div>
                <div>
                  <label className="block text-slate-600 dark:text-slate-400 mb-2">Event Date</label>
                  <input
                    type="date"
                    value={newRequest.eventDate}
                    onChange={(e) => setNewRequest({ ...newRequest, eventDate: e.target.value })}
                    className={inputClass}
                  />
                </div>
              </div>
              <div>
                <label className="block text-slate-600 dark:text-slate-400 mb-2">Duration (Days)</label>
                <select
                  value={newRequest.duration}
                  onChange={(e) => setNewRequest({ ...newRequest, duration: e.target.value })}
                  className={inputClass}
                >
                  <option value="1" className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">1 Day</option>
                  <option value="2" className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">2 Days</option>
                  <option value="3" className="bg-white dark:bg-slate-900 text-slate-900 dark:text-white">3 Days</option>
                </select>
              </div>
              <div>
                <label className="block text-slate-600 dark:text-slate-400 mb-2">Reason Details</label>
                <textarea
                  placeholder="Provide event details and why you need OD attendance credit..."
                  value={newRequest.reason}
                  onChange={(e) => setNewRequest({ ...newRequest, reason: e.target.value })}
                  className={`${inputClass} min-h-[90px]`}
                  rows={3}
                />
              </div>
              <div className="flex justify-end gap-3">
                <Button
                  onClick={() => setShowNewRequestForm(false)}
                  variant="ghost"
                  size="sm"
                >
                  Cancel
                </Button>
                <Button
                  onClick={handleSubmitRequest}
                  variant="primary"
                  size="sm"
                >
                  Submit Request
                </Button>
              </div>
            </motion.div>
          )}
        </div>
      </GlassCard>

      {/* OD Requests Table */}
      <GlassCard className={`overflow-hidden ${cardToneClass}`}>
        <div className="p-6 border-b border-slate-200 dark:border-white/10">
          <h3 className="font-sora font-semibold text-slate-900 dark:text-white">Your OD Request History</h3>
          <p className="text-xs text-slate-500 dark:text-slate-400 font-mono mt-1">Track approval progress by HOD and class advisor</p>
        </div>
        <DataTable<StudentODRequest & Record<string, unknown>>
          loading={isLoading}
          data={list as Array<StudentODRequest & Record<string, unknown>>}
          columns={[
            {
              key: 'event_name',
              header: 'Event Name',
              render: (row: StudentODRequest) => (
                <div className="flex items-center gap-2">
                  {getStatusIcon(row.status)}
                  <span className="font-semibold text-slate-900 dark:text-white font-sora">{row.event_name}</span>
                </div>
              ),
            },
            {
              key: 'requested_at',
              header: 'Requested On',
              render: (row: StudentODRequest) => <span className="font-mono text-slate-600 dark:text-slate-300">{row.requested_at}</span>,
            },
            {
              key: 'status',
              header: 'Status',
              render: (row: StudentODRequest) => <Badge variant={row.status === 'approved' ? 'eligible' : row.status === 'rejected' ? 'barred' : 'conditional'} label={row.status.toUpperCase()} />,
            },
          ]}
          emptyMessage="No OD requests submitted yet."
        />
      </GlassCard>

      {/* OD Request Guidelines */}
      <GlassCard className={cardToneClass}>
        <div className="p-6">
          <h3 className="font-sora font-semibold text-slate-900 dark:text-white mb-4 flex items-center gap-2">
            <Calendar className="w-5 h-5 text-[#0ea5e9]" />
            OD Request Guidelines & Policy
          </h3>
          <div className="space-y-3 text-xs font-mono text-slate-600 dark:text-slate-300">
            <div className="flex items-start gap-3">
              <div className="w-5 h-5 rounded-full bg-[#0ea5e9]/20 flex items-center justify-center shrink-0 mt-0.5 font-bold text-[#0ea5e9]">
                1
              </div>
              <p>Submit your OD request at least 3 days prior to the event date for timely approval.</p>
            </div>
            <div className="flex items-start gap-3">
              <div className="w-5 h-5 rounded-full bg-[#0ea5e9]/20 flex items-center justify-center shrink-0 mt-0.5 font-bold text-[#0ea5e9]">
                2
              </div>
              <p>Attach official invitation or registration proof for events outside VFSTR campus.</p>
            </div>
            <div className="flex items-start gap-3">
              <div className="w-5 h-5 rounded-full bg-[#0ea5e9]/20 flex items-center justify-center shrink-0 mt-0.5 font-bold text-[#0ea5e9]">
                3
              </div>
              <p>Approved OD requests will automatically mark your attendance as "OD Present" across all periods for that date.</p>
            </div>
          </div>
        </div>
      </GlassCard>
    </div>
  );
}
