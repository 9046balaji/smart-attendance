import { useEffect, useMemo, useState, useCallback } from 'react'
import axios from 'axios'
import toast from 'react-hot-toast'
import { useSearchParams } from 'react-router-dom'
import DataTable from '@/components/ui/DataTable'
import GlassCard from '@/components/ui/GlassCard'
import Badge from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import Modal from '@/components/ui/Modal'
import PageHeader from '@/components/ui/PageHeader'
import { useDebounce } from '@/hooks/useDebounce'
import { Radio } from 'lucide-react'
import {
  useNotifications,
  useGuardians,
  useSendNotification,
  useAddGuardian,
  useDeleteGuardian,
} from '@/hooks/useNotifications'
import { useStudents } from '@/hooks/useStudents'
import type { Guardian, NotificationLog } from '@/types/api'

type NotificationTab = 'log' | 'guardians' | 'send'
type NotificationType = 'custom' | 'batch'
type MessageType = 'warning_85' | 'critical_75' | 'review_cycle' | 'custom'
type Channel = 'sms' | 'email' | 'both'

type NotificationRow = NotificationLog & {
  student_name?: string
  guardian_name?: string
  channel?: string
  message_type?: string
  recipient_name?: string
  status?: string
}

const TAB_CONFIG: Array<{ key: NotificationTab; label: string }> = [
  { key: 'log', label: 'Notification Log' },
  { key: 'guardians', label: 'Guardian Management' },
  { key: 'send', label: 'Send Notification' },
]

const INPUT_CLASS =
  'w-full rounded-xl border border-slate-300 dark:border-white/15 bg-slate-100 dark:bg-white/5 px-3.5 py-2.5 text-xs font-mono text-slate-900 dark:text-white placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:border-[#0ea5e9] focus:outline-none transition-all'

function isTab(value: string | null): value is NotificationTab {
  return value === 'log' || value === 'guardians' || value === 'send'
}

function getApiErrorMessage(error: unknown, fallback: string) {
  if (axios.isAxiosError(error)) {
    const payload = error.response?.data as { detail?: unknown; message?: unknown } | undefined
    if (typeof payload?.detail === 'string' && payload.detail) return payload.detail
    if (typeof payload?.message === 'string' && payload.message) return payload.message
  }

  if (error instanceof Error && error.message) return error.message
  return fallback
}

function mapStatusToBadge(status: string) {
  const normalized = status.toLowerCase()
  if (normalized === 'success' || normalized === 'delivered' || normalized === 'sent') return 'approved'
  if (normalized === 'failed' || normalized === 'bounced') return 'rejected'
  return 'pending'
}

export default function Notifications() {
  const [searchParams, setSearchParams] = useSearchParams()

  const tabParam = searchParams.get('tab')
  const activeTab: NotificationTab = isTab(tabParam) ? tabParam : 'log'
  const selectedStudentId = searchParams.get('student_id') ?? ''
  const searchQueryParam = searchParams.get('q') ?? ''

  const updateQueryParams = useCallback((updates: Record<string, string | undefined>) => {
    const next = new URLSearchParams(searchParams)
    let changed = false
    Object.entries(updates).forEach(([key, value]) => {
      const val = value && value.trim().length > 0 ? value.trim() : undefined
      const current = next.get(key) || undefined
      if (val !== current) {
        if (val) {
          next.set(key, val)
        } else {
          next.delete(key)
        }
        changed = true
      }
    })
    if (changed) {
      setSearchParams(next, { replace: true })
    }
  }, [searchParams, setSearchParams])

  const handleTabChange = useCallback((tab: NotificationTab) => {
    updateQueryParams({ tab })
  }, [updateQueryParams])

  const handleStudentChange = useCallback((studentId: string) => {
    updateQueryParams({ student_id: studentId || undefined })
  }, [updateQueryParams])

  const handleSearchParamChange = useCallback((searchTerm?: string) => {
    updateQueryParams({ q: searchTerm || undefined })
  }, [updateQueryParams])

  const activeTabLabel = TAB_CONFIG.find((tab) => tab.key === activeTab)?.label ?? 'Notification Log'

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="Parent Notification & Gateway Desk"
        subtitle="Automated low-attendance alerts, SMS & email guardian dispatches, and delivery logs"
        badge={activeTabLabel}
      />

      {/* ── 1. Hero Gateway Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                <Radio className="w-5 h-5 text-cyan-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-400 border border-emerald-300 dark:border-emerald-500/30 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  SMS & Email Gateway Online
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  DPDP Act 2023 Compliant
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                Guardian Communication Hub
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Automated attendance warnings (85% warning / 75% critical cutoff), custom broadcasts, and verified guardian directories.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Tab Segmented Bar ── */}
      <div className="flex gap-1 bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 p-1 rounded-xl w-fit">
        {TAB_CONFIG.map((tab) => (
          <button
            key={tab.key}
            onClick={() => handleTabChange(tab.key)}
            className={`px-4 py-2 rounded-lg text-xs font-sora font-semibold transition-all cursor-pointer ${
              activeTab === tab.key
                ? 'bg-slate-900 dark:bg-white text-white dark:text-slate-900 shadow-xs'
                : 'text-slate-500 hover:text-slate-900 dark:hover:text-white'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === 'log' && (
        <NotificationLogTab
          selectedStudentId={selectedStudentId}
          setSelectedStudentId={handleStudentChange}
          searchQueryParam={searchQueryParam}
          setSearchQueryParam={handleSearchParamChange}
        />
      )}
      {activeTab === 'guardians' && (
        <GuardianManagementTab
          selectedStudentId={selectedStudentId}
          setSelectedStudentId={handleStudentChange}
        />
      )}
      {activeTab === 'send' && (
        <SendNotificationTab
          selectedStudentId={selectedStudentId}
          setSelectedStudentId={handleStudentChange}
        />
      )}
    </div>
  )
}

const NotificationLogTab = ({
  selectedStudentId,
  setSelectedStudentId,
  searchQueryParam,
  setSearchQueryParam,
}: {
  selectedStudentId: string
  setSelectedStudentId: (studentId: string) => void
  searchQueryParam: string
  setSearchQueryParam: (searchTerm?: string) => void
}) => {
  const [searchInput, setSearchInput] = useState(searchQueryParam)
  const debouncedSearch = useDebounce(searchInput, 400)

  useEffect(() => {
    setSearchInput(searchQueryParam)
  }, [searchQueryParam])

  useEffect(() => {
    const trimmed = debouncedSearch.trim()
    if (trimmed !== searchQueryParam) {
      setSearchQueryParam(trimmed || undefined)
    }
  }, [debouncedSearch, searchQueryParam, setSearchQueryParam])

  const { data: notifications, isLoading } = useNotifications({
    page: 1,
    page_size: 50,
    student_id: selectedStudentId || undefined,
    search: searchQueryParam || undefined,
  })

  const rows: NotificationRow[] = useMemo(
    () => (notifications?.items as NotificationRow[] | undefined) ?? [],
    [notifications?.items]
  )

  const stats = useMemo(() => {
    const delivered = rows.filter((row) => mapStatusToBadge(String(row.status ?? '')) === 'approved').length
    const failed = rows.filter((row) => mapStatusToBadge(String(row.status ?? '')) === 'rejected').length
    const pending = rows.length - delivered - failed
    return {
      total: notifications?.total ?? rows.length,
      delivered,
      failed,
      pending,
    }
  }, [notifications?.total, rows])

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Total Notifications</span>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{stats.total}</p>
        </GlassCard>
        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Delivered</span>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">{stats.delivered}</p>
        </GlassCard>
        <GlassCard glow="red" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Failed Delivery</span>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-rose-500">{stats.failed}</p>
        </GlassCard>
        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Queued / Pending</span>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-amber-500">{stats.pending}</p>
        </GlassCard>
      </div>

      <GlassCard className="p-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
          <div className="md:col-span-3">
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search by student, guardian, channel, or message"
              className={INPUT_CLASS}
            />
          </div>
          <div className="md:col-span-2">
            <StudentSelector
              selectedStudentId={selectedStudentId}
              onChange={setSelectedStudentId}
              placeholder="All students"
            />
          </div>
        </div>
      </GlassCard>

      <GlassCard className="p-0 overflow-hidden">
        <div className="border-b border-white/10 p-4">
          <h3 className="font-sora text-lg font-semibold text-primary">Notification History</h3>
        </div>
        <DataTable
          loading={isLoading}
          data={rows}
          emptyMessage="No notifications found for the selected filters."
          columns={[
            {
              key: 'student_name',
              header: 'Student',
              render: (row) => (
                <div>
                  <div className="text-primary">{row.student_name ?? '-'}</div>
                  <div className="text-xs text-muted">{row.recipient_name ?? row.recipient ?? '-'}</div>
                </div>
              ),
            },
            {
              key: 'guardian_name',
              header: 'Guardian',
              render: (row) => row.guardian_name ?? '-',
            },
            {
              key: 'channel',
              header: 'Channel',
              render: (row) => String(row.channel ?? row.type ?? '-').toUpperCase(),
            },
            {
              key: 'message_type',
              header: 'Message Type',
              render: (row) => row.message_type ?? '-',
            },
            {
              key: 'status',
              header: 'Status',
              render: (row) => {
                const status = String(row.status ?? 'pending')
                return <Badge variant={mapStatusToBadge(status)} label={status} />
              },
            },
            {
              key: 'sent_at',
              header: 'Sent At',
              render: (row) => {
                const value = row.sent_at ? new Date(row.sent_at) : null
                return value && !Number.isNaN(value.getTime()) ? value.toLocaleString() : '-'
              },
            },
          ]}
        />
      </GlassCard>
    </div>
  )
}

const GuardianManagementTab = ({
  selectedStudentId,
  setSelectedStudentId,
}: {
  selectedStudentId: string
  setSelectedStudentId: (studentId: string) => void
}) => {
  const [showAddModal, setShowAddModal] = useState(false)
  const { data: guardians = [], isLoading } = useGuardians(selectedStudentId)
  const deleteGuardian = useDeleteGuardian()

  const handleDeleteGuardian = async (guardianId: string) => {
    if (!selectedStudentId) {
      toast.error('Select a student first.')
      return
    }

    try {
      await deleteGuardian.mutateAsync({ studentId: selectedStudentId, guardianId })
      toast.success('Guardian removed successfully.')
    } catch (error) {
      toast.error(getApiErrorMessage(error, 'Failed to remove guardian.'))
    }
  }

  return (
    <div className="space-y-6">
      <GlassCard className="p-4 space-y-3">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
          <div className="md:col-span-4">
            <StudentSelector
              selectedStudentId={selectedStudentId}
              onChange={setSelectedStudentId}
              placeholder="Select a student to manage guardians"
            />
          </div>
          <Button
            variant="primary"
            className="md:col-span-1"
            disabled={!selectedStudentId}
            onClick={() => setShowAddModal(true)}
          >
            Add Guardian
          </Button>
        </div>
      </GlassCard>

      <GlassCard className="p-0 overflow-hidden">
        <div className="border-b border-white/10 p-4">
          <h3 className="font-sora text-lg font-semibold text-primary">Guardian Contacts</h3>
        </div>

        {!selectedStudentId ? (
          <div className="p-6 text-sm text-muted">Select a student to list guardians.</div>
        ) : (
          <DataTable
            loading={isLoading}
            data={guardians}
            emptyMessage="No guardian contacts found for this student."
            columns={[
              { key: 'name', header: 'Name' },
              { key: 'relation', header: 'Relation', render: (row) => <Badge variant="pending" label={row.relation} /> },
              { key: 'phone', header: 'Phone' },
              { key: 'email', header: 'Email', render: (row) => row.email || '-' },
              {
                key: 'is_primary',
                header: 'Primary',
                render: (row) =>
                  row.is_primary ? <Badge variant="approved" label="Primary" /> : <Badge variant="pending" label="Secondary" />,
              },
              {
                key: 'actions',
                header: 'Actions',
                render: (row) => (
                  <Button
                    variant="danger"
                    size="sm"
                    isLoading={deleteGuardian.isPending}
                    onClick={() => handleDeleteGuardian(row.id)}
                  >
                    Remove
                  </Button>
                ),
              },
            ]}
          />
        )}
      </GlassCard>

      <Modal isOpen={showAddModal} onClose={() => setShowAddModal(false)} title="Add Guardian Contact">
        <AddGuardianForm
          selectedStudentId={selectedStudentId}
          onCancel={() => setShowAddModal(false)}
          onSuccess={() => setShowAddModal(false)}
        />
      </Modal>
    </div>
  )
}

const SendNotificationTab = ({
  selectedStudentId,
  setSelectedStudentId,
}: {
  selectedStudentId: string
  setSelectedStudentId: (studentId: string) => void
}) => {
  const [notificationType, setNotificationType] = useState<NotificationType>('custom')
  const [channel, setChannel] = useState<Channel>('both')
  const [messageType, setMessageType] = useState<MessageType>('custom')
  const [subject, setSubject] = useState('')
  const [message, setMessage] = useState('')
  const [week, setWeek] = useState<4 | 8 | 12 | 15>(4)

  const sendNotification = useSendNotification()

  const resolvedMessage = useMemo(() => {
    if (message.trim()) return message.trim()
    if (messageType === 'warning_85') return 'Attendance warning: your ward is below 85% attendance.'
    if (messageType === 'critical_75') return 'Critical attendance alert: your ward is below 75% attendance.'
    return 'Attendance review cycle update is available.'
  }, [message, messageType])

  const handleSendCustom = async () => {
    if (!selectedStudentId) {
      toast.error('Select a student before sending a notification.')
      return
    }

    if (!resolvedMessage) {
      toast.error('Message body is required.')
      return
    }

    try {
      await sendNotification.mutateAsync({
        student_ids: [selectedStudentId],
        channel,
        message_type: messageType,
        subject: subject.trim() || undefined,
        message: resolvedMessage,
      })
      toast.success('Notification sent successfully.')
      setSubject('')
      setMessage('')
    } catch (error) {
      toast.error(getApiErrorMessage(error, 'Failed to send notification.'))
    }
  }

  const handleSendBatch = async () => {
    try {
      await sendNotification.mutateAsync({
        channel,
        message_type: 'review_cycle',
        message: `Attendance review notification for week ${week}.`,
        week,
      })
      toast.success('Batch review notifications sent.')
    } catch (error) {
      toast.error(getApiErrorMessage(error, 'Failed to send batch notifications.'))
    }
  }

  return (
    <div className="space-y-6">
      <GlassCard className="p-4">
        <div className="flex flex-wrap gap-2">
          <Button
            variant={notificationType === 'custom' ? 'primary' : 'secondary'}
            onClick={() => setNotificationType('custom')}
          >
            Custom Notification
          </Button>
          <Button
            variant={notificationType === 'batch' ? 'primary' : 'secondary'}
            onClick={() => setNotificationType('batch')}
          >
            Batch Review Notification
          </Button>
        </div>
      </GlassCard>

      {notificationType === 'custom' ? (
        <GlassCard className="p-6 space-y-4">
          <h3 className="font-sora text-lg font-semibold text-primary">Send Custom Notification</h3>

          <StudentSelector
            selectedStudentId={selectedStudentId}
            onChange={setSelectedStudentId}
            placeholder="Select student"
          />

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-sm text-muted">Channel</label>
              <select
                className={INPUT_CLASS}
                value={channel}
                onChange={(e) => setChannel(e.target.value as Channel)}
              >
                <option value="sms">SMS</option>
                <option value="email">Email</option>
                <option value="both">SMS + Email</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-sm text-muted">Message Template</label>
              <select
                className={INPUT_CLASS}
                value={messageType}
                onChange={(e) => setMessageType(e.target.value as MessageType)}
              >
                <option value="warning_85">Warning (Below 85%)</option>
                <option value="critical_75">Critical (Below 75%)</option>
                <option value="custom">Custom Message</option>
              </select>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-sm text-muted">Subject (Optional)</label>
            <input
              className={INPUT_CLASS}
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="Attendance update"
            />
          </div>

          <div>
            <label className="mb-1 block text-sm text-muted">Message Body</label>
            <textarea
              className={`${INPUT_CLASS} min-h-32`}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              placeholder="Enter notification message"
              maxLength={500}
            />
            <p className="mt-1 text-xs text-muted">{500 - message.length} characters remaining</p>
          </div>

          <div className="flex justify-end">
            <Button isLoading={sendNotification.isPending} onClick={handleSendCustom}>
              Send Notification
            </Button>
          </div>
        </GlassCard>
      ) : (
        <GlassCard className="p-6 space-y-4">
          <h3 className="font-sora text-lg font-semibold text-primary">Send Batch Review Notifications</h3>

          <div>
            <label className="mb-1 block text-sm text-muted">Review Week</label>
            <select className={INPUT_CLASS} value={week} onChange={(e) => setWeek(Number(e.target.value) as 4 | 8 | 12 | 15)}>
              <option value={4}>Week 4</option>
              <option value={8}>Week 8</option>
              <option value={12}>Week 12</option>
              <option value={15}>Week 15</option>
            </select>
          </div>

          <div>
            <label className="mb-1 block text-sm text-muted">Channel</label>
            <select
              className={INPUT_CLASS}
              value={channel}
              onChange={(e) => setChannel(e.target.value as Channel)}
            >
              <option value="sms">SMS</option>
              <option value="email">Email</option>
              <option value="both">SMS + Email</option>
            </select>
          </div>

          <div className="rounded-lg border border-cyan/25 bg-cyan/10 p-3 text-sm text-cyan">
            Batch review notification for attendance compliance week {week}.
          </div>

          <div className="flex justify-end">
            <Button variant="danger" isLoading={sendNotification.isPending} onClick={handleSendBatch}>
              Send Batch Notifications
            </Button>
          </div>
        </GlassCard>
      )}
    </div>
  )
}

const AddGuardianForm = ({
  selectedStudentId,
  onSuccess,
  onCancel,
}: {
  selectedStudentId: string
  onSuccess: () => void
  onCancel: () => void
}) => {
  const [name, setName] = useState('')
  const [relation, setRelation] = useState<Guardian['relation']>('guardian')
  const [phone, setPhone] = useState('')
  const [email, setEmail] = useState('')
  const [isPrimary, setIsPrimary] = useState(false)

  const addGuardian = useAddGuardian()

  const handleSubmit = async () => {
    if (!selectedStudentId) {
      toast.error('Select a student first.')
      return
    }

    if (!name.trim() || !phone.trim()) {
      toast.error('Name and phone are required.')
      return
    }

    try {
      await addGuardian.mutateAsync({
        studentId: selectedStudentId,
        guardian: {
          name: name.trim(),
          relation,
          phone: phone.trim(),
          email: email.trim() || undefined,
          is_primary: isPrimary,
        },
      })
      toast.success('Guardian added successfully.')
      onSuccess()
      setName('')
      setRelation('guardian')
      setPhone('')
      setEmail('')
      setIsPrimary(false)
    } catch (error) {
      toast.error(getApiErrorMessage(error, 'Failed to add guardian.'))
    }
  }

  return (
    <div className="space-y-4">
      <div>
        <label className="mb-1 block text-sm text-muted">Name</label>
        <input type="text" className={INPUT_CLASS} value={name} onChange={(e) => setName(e.target.value)} />
      </div>

      <div>
        <label className="mb-1 block text-sm text-muted">Relationship</label>
        <select
          className={INPUT_CLASS}
          value={relation}
          onChange={(e) => setRelation(e.target.value as Guardian['relation'])}
        >
          <option value="father">Father</option>
          <option value="mother">Mother</option>
          <option value="guardian">Guardian</option>
        </select>
      </div>

      <div>
        <label className="mb-1 block text-sm text-muted">Phone</label>
        <input
          type="tel"
          className={INPUT_CLASS}
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          placeholder="+91XXXXXXXXXX"
        />
      </div>

      <div>
        <label className="mb-1 block text-sm text-muted">Email</label>
        <input
          type="email"
          className={INPUT_CLASS}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="optional"
        />
      </div>

      <label className="flex items-center gap-2 text-sm text-muted">
        <input
          type="checkbox"
          checked={isPrimary}
          onChange={(e) => setIsPrimary(e.target.checked)}
          className="h-4 w-4 rounded border-white/20 bg-[#0a0f1e]/60"
        />
        Set as primary contact
      </label>

      <div className="flex justify-end gap-2">
        <Button variant="secondary" onClick={onCancel}>
          Cancel
        </Button>
        <Button isLoading={addGuardian.isPending} onClick={handleSubmit}>
          Add Guardian
        </Button>
      </div>
    </div>
  )
}

const StudentSelector = ({
  selectedStudentId,
  onChange,
  placeholder,
}: {
  selectedStudentId: string
  onChange: (studentId: string) => void
  placeholder: string
}) => {
  const [search, setSearch] = useState('')
  const debouncedSearch = useDebounce(search, 300)

  const studentsQuery = useStudents({
    page: 1,
    per_page: 20,
    search: debouncedSearch.trim() || undefined,
  })

  const students = studentsQuery.data?.items ?? []

  return (
    <div className="space-y-2">
      <input
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        placeholder="Search student"
        className={INPUT_CLASS}
      />

      <select
        value={selectedStudentId}
        onChange={(e) => onChange(e.target.value)}
        className={INPUT_CLASS}
      >
        <option value="">{placeholder}</option>
        {students.map((student) => (
          <option key={student.id} value={student.id}>
            {student.name} ({student.id})
          </option>
        ))}
      </select>
    </div>
  )
}
