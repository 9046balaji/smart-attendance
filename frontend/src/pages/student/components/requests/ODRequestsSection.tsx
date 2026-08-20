import { useState } from 'react';
import { motion } from 'framer-motion';
import { Calendar, Clock, FileText, CheckCircle, XCircle, AlertCircle, Plus, ClipboardList } from 'lucide-react';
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

  const odSummary = {
    pending: odRequests.filter((r) => r.status === 'pending').length,
    approved: odRequests.filter((r) => r.status === 'approved').length,
    rejected: odRequests.filter((r) => r.status === 'rejected').length,
    total: odRequests.length,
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
          toast.success('OD request submitted successfully');
          setShowNewRequestForm(false);
          setNewRequest({ eventName: '', eventDate: '', reason: '', duration: '1' });
        },
        onError: () => {
          toast.error('Failed to submit OD request. Please try again.');
        },
      }
    );
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'approved':
        return <CheckCircle className="w-4 h-4 text-green-500" />;
      case 'rejected':
        return <XCircle className="w-4 h-4 text-red-500" />;
      default:
        return <Clock className="w-4 h-4 text-amber-500" />;
    }
  };

  // UI-10: Illustrated empty state when no OD requests exist
  if (!isLoading && odRequests.length === 0) {
    return (
      <div className="space-y-6">
        <div className="flex flex-col items-center gap-3 py-16 text-center">
          <ClipboardList className="w-12 h-12 text-muted opacity-40" />
          <p className="text-muted text-sm font-medium">No OD requests submitted</p>
          <p className="text-xs text-slate-600">Submit your first OD request using the button below.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* OD Summary Metrics */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }}>
          <MetricCard
            title="Total Requests"
            value={odSummary.total}
            icon={<FileText className="w-full h-full" />}
            glow="cyan"
            loading={isLoading}
            subtitle="All OD requests"
          />
        </motion.div>
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>
          <MetricCard
            title="Pending"
            value={odSummary.pending}
            icon={<AlertCircle className="w-full h-full" />}
            glow="violet"
            loading={isLoading}
            subtitle="Awaiting approval"
          />
        </motion.div>
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 }}>
          <MetricCard
            title="Approved"
            value={odSummary.approved}
            icon={<CheckCircle className="w-full h-full" />}
            glow="green"
            loading={isLoading}
            subtitle="Accepted requests"
          />
        </motion.div>
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.3 }}>
          <MetricCard
            title="Rejected"
            value={odSummary.rejected}
            icon={<XCircle className="w-full h-full" />}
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
              <h3 className="font-sora font-semibold text-primary">Submit New OD Request</h3>
              <p className="text-xs text-muted mt-1">Request on-duty approval for events and activities</p>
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
              className="space-y-4 pt-4 border-t border-slate-200"
            >
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-muted mb-2">Event Name</label>
                  <input
                    type="text"
                    placeholder="e.g., Technical Symposium"
                    value={newRequest.eventName}
                    onChange={(e) => setNewRequest({ ...newRequest, eventName: e.target.value })}
                    className={inputClass}
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-muted mb-2">Event Date</label>
                  <input
                    type="date"
                    value={newRequest.eventDate}
                    onChange={(e) => setNewRequest({ ...newRequest, eventDate: e.target.value })}
                    className={inputClass}
                  />
                </div>
              </div>
              <div>
                <label className="block text-sm font-medium text-muted mb-2">Duration (Days)</label>
                <select
                  value={newRequest.duration}
                  onChange={(e) => setNewRequest({ ...newRequest, duration: e.target.value })}
                  className={inputClass}
                >
                  <option value="1">1 Day</option>
                  <option value="2">2 Days</option>
                  <option value="3">3 Days</option>
                  <option value="4">4 Days</option>
                  <option value="5">5 Days</option>
                </select>
              </div>
              <div>
                <label className="block text-sm font-medium text-muted mb-2">Reason</label>
                <textarea
                  placeholder="Provide details about the event and why you need OD..."
                  value={newRequest.reason}
                  onChange={(e) => setNewRequest({ ...newRequest, reason: e.target.value })}
                  className={`${inputClass} min-h-[100px]`}
                  rows={4}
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
                  isLoading={createODMutation.isPending}
                  disabled={!newRequest.eventName || !newRequest.eventDate || !newRequest.reason || createODMutation.isPending}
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
        <div className="p-6 border-b border-slate-200">
          <h3 className="font-sora font-semibold text-primary">Your OD Requests</h3>
          <p className="text-xs text-muted mt-1">Track the status of all your on-duty requests</p>
        </div>
        <DataTable<StudentODRequest & Record<string, unknown>>
          loading={isLoading}
          data={odRequests as Array<StudentODRequest & Record<string, unknown>>}
          theme="dark"
          columns={[
            {
              key: 'event_name',
              header: 'Event Name',
              render: (row: StudentODRequest) => (
                <div className="flex items-center gap-2">
                  {getStatusIcon(row.status)}
                  <span className="font-semibold">{row.event_name}</span>
                </div>
              ),
            },
            {
              key: 'requested_at',
              header: 'Requested On',
              render: (row: StudentODRequest) => new Date(row.requested_at).toLocaleDateString(),
            },
            {
              key: 'status',
              header: 'Status',
              render: (row: StudentODRequest) => <Badge variant={row.status} label={row.status.toUpperCase()} />,
            },
          ]}
          emptyMessage="No OD requests found. Submit your first request above!"
        />
      </GlassCard>

      {/* OD Request Guidelines */}
      <GlassCard className={cardToneClass}>
        <div className="p-6">
          <h3 className="font-sora font-semibold text-primary mb-4 flex items-center gap-2">
            <Calendar className="w-5 h-5" />
            OD Request Guidelines
          </h3>
          <div className="space-y-3 text-sm text-muted">
            <div className="flex items-start gap-3">
              <div className="w-6 h-6 rounded-full bg-cyan-500/20 flex items-center justify-center flex-shrink-0 mt-0.5">
                <span className="text-xs font-bold text-cyan-600">1</span>
              </div>
              <p>Submit your OD request at least 3 days before the event date for timely approval.</p>
            </div>
            <div className="flex items-start gap-3">
              <div className="w-6 h-6 rounded-full bg-cyan-500/20 flex items-center justify-center flex-shrink-0 mt-0.5">
                <span className="text-xs font-bold text-cyan-600">2</span>
              </div>
              <p>Provide complete event details including name, date, duration, and a clear reason.</p>
            </div>
            <div className="flex items-start gap-3">
              <div className="w-6 h-6 rounded-full bg-cyan-500/20 flex items-center justify-center flex-shrink-0 mt-0.5">
                <span className="text-xs font-bold text-cyan-600">3</span>
              </div>
              <p>Approved OD requests will be automatically marked as "OD Present" in your attendance.</p>
            </div>
            <div className="flex items-start gap-3">
              <div className="w-6 h-6 rounded-full bg-cyan-500/20 flex items-center justify-center flex-shrink-0 mt-0.5">
                <span className="text-xs font-bold text-cyan-600">4</span>
              </div>
              <p>You can track the status of your requests in real-time from this dashboard.</p>
            </div>
          </div>
        </div>
      </GlassCard>
    </div>
  );
}
