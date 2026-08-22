import { useState, useMemo, useCallback } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useDropzone } from 'react-dropzone'
import { format, parseISO } from 'date-fns'
import {
  BookOpen,
  CheckCircle,
  Clock,
  Award,
  Upload,
  Download,
  FileSpreadsheet,
  X,
  ExternalLink,
  Search,
  TrendingUp,
} from 'lucide-react'
import PageHeader from '@/components/ui/PageHeader'
import GlassCard from '@/components/ui/GlassCard'
import { Button } from '@/components/ui/Button'
import Badge from '@/components/ui/Badge'
import DataTable from '@/components/ui/DataTable'
import { AttendanceDonut } from '@/components/charts/AttendanceDonut'
import { api } from '@/api/client'
import { ENDPOINTS } from '@/api/endpoints'
import { useAuthStore } from '@/store/authStore'
import { cn } from '@/utils/cn'
import toast from 'react-hot-toast'
import { isAxiosError } from 'axios'

// Types
interface MOOCEnrollment extends Record<string, unknown> {
  id: number
  student_id: string
  student_name?: string
  department?: string
  year?: number
  section?: string
  course_name: string
  platform: 'swayam' | 'nptel' | 'coursera' | 'other'
  credits: number
  status: 'enrolled' | 'completed' | 'dropped'
  completion_date?: string
  certificate_url?: string
  enrolled_at: string
}

interface MOOCStats {
  total_enrollments: number
  completed: number
  in_progress: number
  dropped: number
  total_credits_earned: number
  by_platform: Record<string, { enrolled: number; completed: number; credits: number }>
}

interface ImportPreviewRow {
  student_id: string
  course_name: string
  platform: string
  credits: number
  status: string
  completion_date?: string
  certificate_url?: string
  valid: boolean
  errors?: string[]
}

interface ApiErrorPayload {
  detail?: string
  message?: string
}

function getApiErrorMessage(error: unknown, fallback: string): string {
  if (isAxiosError(error)) {
    const data = error.response?.data as ApiErrorPayload | undefined
    if (typeof data?.detail === 'string' && data.detail) return data.detail
    if (typeof data?.message === 'string' && data.message) return data.message
  }
  if (error instanceof Error && error.message) return error.message
  return fallback
}

const EMPTY_MOOC_STATS: MOOCStats = {
  total_enrollments: 0,
  completed: 0,
  in_progress: 0,
  dropped: 0,
  total_credits_earned: 0,
  by_platform: {},
}

// Platform colors and badges
const PLATFORM_CONFIG = {
  swayam: { color: '#f59e0b', bg: 'bg-warning/15', text: 'text-warning', label: 'Swayam' },
  nptel: { color: '#003087', bg: 'bg-[#003087]/30', text: 'text-[#60a5fa]', label: 'NPTEL' },
  coursera: { color: '#00d4ff', bg: 'bg-cyan/15', text: 'text-cyan', label: 'Coursera' },
  other: { color: '#94a3b8', bg: 'bg-white/10', text: 'text-muted', label: 'Other' },
}

const STATUS_CONFIG = {
  enrolled: { variant: 'pending' as const, label: 'Enrolled' },
  completed: { variant: 'eligible' as const, label: 'Completed' },
  dropped: { variant: 'barred' as const, label: 'Dropped' },
}

// API Functions
const fetchMOOCData = async (): Promise<{ enrollments: MOOCEnrollment[]; stats: MOOCStats }> => {
  const response = await api.get(ENDPOINTS.MOOC.LIST)
  return response.data
}

const importMOOCData = async (file: File): Promise<{ success: boolean; imported: number }> => {
  const formData = new FormData()
  formData.append('file', file)
  const response = await api.post(ENDPOINTS.MOOC.IMPORT, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return response.data
}

// Platform Badge Component
const PlatformBadge = ({ platform }: { platform: keyof typeof PLATFORM_CONFIG }) => {
  const config = PLATFORM_CONFIG[platform] || PLATFORM_CONFIG.other
  return (
    <span className={cn('inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium', config.bg, config.text)}>
      <div className="w-1.5 h-1.5 rounded-full" style={{ backgroundColor: config.color }} />
      {config.label}
    </span>
  )
}

// Certificate Link Component
const CertificateLink = ({ url }: { url?: string }) => {
  if (!url) return <span className="text-muted text-sm">—</span>
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 text-cyan hover:text-cyan/80 transition-colors"
      onClick={(e) => e.stopPropagation()}
    >
      <span className="text-lg">📜</span>
      <ExternalLink className="w-3 h-3" />
    </a>
  )
}

// Import Modal Component
const ImportModal = ({ isOpen, onClose }: { isOpen: boolean; onClose: () => void }) => {
  const [file, setFile] = useState<File | null>(null)
  const [previewData, setPreviewData] = useState<ImportPreviewRow[]>([])
  const [isValidating, setIsValidating] = useState(false)
  const queryClient = useQueryClient()

  const importMutation = useMutation({
    mutationFn: importMOOCData,
    onSuccess: (data) => {
      toast.success(`Successfully imported ${data.imported} MOOC enrollments`)
      queryClient.invalidateQueries({ queryKey: ['mooc'] })
      onClose()
    },
    onError: (error: unknown) => {
      toast.error(getApiErrorMessage(error, 'Failed to import MOOC data'))
    },
  })

  const onDrop = useCallback((acceptedFiles: File[]) => {
    if (acceptedFiles.length > 0) {
      const uploadedFile = acceptedFiles[0]
      setFile(uploadedFile)
      validateFile(uploadedFile)
    }
  }, [])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
      'application/vnd.ms-excel': ['.xls'],
    },
    maxFiles: 1,
    maxSize: 5 * 1024 * 1024,
  })

  const validateFile = async (uploadedFile: File) => {
    setIsValidating(true)
    try {
      const text = await uploadedFile.text()
      const lines = text.split(/\r?\n/).filter(Boolean)

      if (lines.length <= 1) {
        setPreviewData([])
        return
      }

      const [, ...rows] = lines
      const parsed = rows.slice(0, 50).map((row) => {
        const [student_id, course_name, platform, credits, status, completion_date, certificate_url] = row.split(',')
        const valid = Boolean(student_id && course_name && platform && credits && status)
        return {
          student_id: student_id?.trim() || '',
          course_name: course_name?.trim() || '',
          platform: platform?.trim() || 'other',
          credits: Number(credits?.trim() || 0),
          status: status?.trim() || 'enrolled',
          completion_date: completion_date?.trim() || undefined,
          certificate_url: certificate_url?.trim() || undefined,
          valid,
          errors: valid ? [] : ['Missing required columns'],
        }
      })

      setPreviewData(parsed)
    } finally {
      setIsValidating(false)
    }
  }

  const handleSubmit = () => {
    if (file) {
      importMutation.mutate(file)
    }
  }

  const downloadTemplate = () => {
    const template = `student_id,course_name,platform,credits,status,completion_date,certificate_url
241FA18002,Machine Learning,coursera,3,completed,2025-03-15,https://coursera.org/cert/abc
231FA04015,Data Structures,nptel,4,enrolled,,`
    const blob = new Blob([template], { type: 'text/csv' })
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'mooc_import_template.csv'
    a.click()
    window.URL.revokeObjectURL(url)
    toast.success('Template downloaded')
  }

  if (!isOpen) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#0a0f1e]/80 backdrop-blur-sm p-4">
      <GlassCard className="w-full max-w-4xl max-h-[90vh] overflow-hidden flex flex-col">
        <div className="flex items-center justify-between p-6 border-b border-white/10">
          <div>
            <h2 className="text-xl font-sora font-semibold text-primary">Import MOOC Completions</h2>
            <p className="text-sm text-muted">Upload Excel file with MOOC enrollment data</p>
          </div>
          <button
            onClick={onClose}
            className="p-2 hover:bg-white/5 rounded-lg transition-colors"
          >
            <X className="w-5 h-5 text-muted" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-6">
          {!file ? (
            <div className="space-y-6">
              <div className="flex items-center justify-between p-4 rounded-xl bg-white/5 border border-white/10">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-lg bg-cyan/15 flex items-center justify-center">
                    <Download className="w-5 h-5 text-cyan" />
                  </div>
                  <div>
                    <p className="text-sm font-medium text-primary">Download Template</p>
                    <p className="text-xs text-muted">Get the standard import format</p>
                  </div>
                </div>
                <Button variant="ghost" size="sm" onClick={downloadTemplate}>
                  Download CSV
                </Button>
              </div>

              <div
                {...getRootProps()}
                className={cn(
                  'border-2 border-dashed rounded-2xl p-12 text-center cursor-pointer transition-all',
                  isDragActive
                    ? 'border-cyan bg-cyan/5'
                    : 'border-white/20 hover:border-white/40'
                )}
              >
                <input {...getInputProps()} />
                <div className="w-16 h-16 mx-auto mb-4 rounded-full bg-white/5 flex items-center justify-center">
                  <Upload className="w-8 h-8 text-muted" />
                </div>
                <p className="text-primary font-medium mb-2">
                  {isDragActive ? 'Drop the file here' : 'Drag & drop Excel file here'}
                </p>
                <p className="text-sm text-muted">or click to browse (.xlsx, .xls)</p>
                <p className="text-xs text-muted mt-2">Max file size: 5MB</p>
              </div>

              <div className="p-4 rounded-xl bg-white/5 border border-white/10">
                <p className="text-sm font-medium text-primary mb-3">Required Columns:</p>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <code className="px-2 py-1 rounded bg-cyan/10 text-cyan">student_id</code>
                  <code className="px-2 py-1 rounded bg-cyan/10 text-cyan">course_name</code>
                  <code className="px-2 py-1 rounded bg-cyan/10 text-cyan">platform</code>
                  <code className="px-2 py-1 rounded bg-cyan/10 text-cyan">credits</code>
                  <code className="px-2 py-1 rounded bg-cyan/10 text-cyan">status</code>
                  <code className="px-2 py-1 rounded bg-white/10 text-muted">completion_date (optional)</code>
                  <code className="px-2 py-1 rounded bg-white/10 text-muted">certificate_url (optional)</code>
                </div>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="flex items-center justify-between p-4 rounded-xl bg-white/5 border border-white/10">
                <div className="flex items-center gap-3">
                  <FileSpreadsheet className="w-8 h-8 text-success" />
                  <div>
                    <p className="text-sm font-medium text-primary">{file.name}</p>
                    <p className="text-xs text-muted">{(file.size / 1024).toFixed(2)} KB</p>
                  </div>
                </div>
                <Button variant="ghost" size="sm" onClick={() => { setFile(null); setPreviewData([]) }}>
                  Remove
                </Button>
              </div>

              {isValidating ? (
                <div className="flex items-center justify-center py-12">
                  <div className="w-8 h-8 border-2 border-cyan border-t-transparent rounded-full animate-spin" />
                  <span className="ml-3 text-muted">Validating data...</span>
                </div>
              ) : previewData.length > 0 ? (
                <div>
                  <p className="text-sm font-medium text-primary mb-3">Preview ({previewData.length} records)</p>
                  <div className="overflow-x-auto rounded-xl border border-white/10">
                    <table className="w-full text-sm">
                      <thead className="bg-white/5">
                        <tr>
                          <th className="px-4 py-3 text-left text-muted">Student ID</th>
                          <th className="px-4 py-3 text-left text-muted">Course</th>
                          <th className="px-4 py-3 text-left text-muted">Platform</th>
                          <th className="px-4 py-3 text-left text-muted">Credits</th>
                          <th className="px-4 py-3 text-left text-muted">Status</th>
                          <th className="px-4 py-3 text-left text-muted">Valid</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-white/5">
                        {previewData.map((row, i) => (
                          <tr key={i} className="hover:bg-white/5">
                            <td className="px-4 py-3 text-primary">{row.student_id}</td>
                            <td className="px-4 py-3 text-primary">{row.course_name}</td>
                            <td className="px-4 py-3">
                              <PlatformBadge platform={row.platform as keyof typeof PLATFORM_CONFIG} />
                            </td>
                            <td className="px-4 py-3 text-primary">{row.credits}</td>
                            <td className="px-4 py-3">
                              <Badge variant={STATUS_CONFIG[row.status as keyof typeof STATUS_CONFIG]?.variant || 'pending'} />
                            </td>
                            <td className="px-4 py-3">
                              {row.valid ? (
                                <CheckCircle className="w-4 h-4 text-success" />
                              ) : (
                                <X className="w-4 h-4 text-danger" />
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ) : null}
            </div>
          )}
        </div>

        {file && previewData.length > 0 && (
          <div className="flex items-center justify-end gap-3 p-6 border-t border-white/10">
            <Button variant="ghost" onClick={() => { setFile(null); setPreviewData([]) }}>
              Cancel
            </Button>
            <Button
              onClick={handleSubmit}
              disabled={importMutation.isPending}
              className="flex items-center gap-2"
            >
              {importMutation.isPending ? (
                <>
                  <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  Importing...
                </>
              ) : (
                <>
                  <Upload className="w-4 h-4" />
                  Import {previewData.length} Records
                </>
              )}
            </Button>
          </div>
        )}
      </GlassCard>
    </div>
  )
}

// Credits by Platform Chart
const CreditsByPlatformChart = ({ data }: { data: MOOCStats['by_platform'] }) => {
  const platforms = Object.keys(data)
  const maxCredits = Math.max(...platforms.map(p => data[p].credits), 1)

  return (
    <GlassCard className="p-5">
      <h3 className="text-sm font-sora font-semibold text-primary mb-4 flex items-center gap-2">
        <TrendingUp className="w-4 h-4 text-cyan" />
        Credits by Platform
      </h3>
      <div className="space-y-3">
        {platforms.map((platform) => {
          const config = PLATFORM_CONFIG[platform as keyof typeof PLATFORM_CONFIG] || PLATFORM_CONFIG.other
          const credits = data[platform]?.credits || 0
          const percentage = (credits / maxCredits) * 100

          return (
            <div key={platform}>
              <div className="flex items-center justify-between mb-1">
                <span className={cn('text-xs font-medium', config.text)}>{config.label}</span>
                <span className="text-xs text-muted">{credits} credits</span>
              </div>
              <div className="h-2 bg-white/10 rounded-full overflow-hidden">
                <div
                  className="h-full rounded-full transition-all duration-500"
                  style={{ width: `${percentage}%`, backgroundColor: config.color }}
                />
              </div>
            </div>
          )
        })}
      </div>
    </GlassCard>
  )
}

// Main Component
export default function MOOC() {
  const [isImportModalOpen, setIsImportModalOpen] = useState(false)
  const [filters, setFilters] = useState({
    platform: '',
    status: '',
    department: '',
    year: '',
    section: '',
    semester: '',
    search: '',
  })

  const { user } = useAuthStore()
  const isAdmin = user?.role === 'superadmin' || user?.role === 'admin'

  const { data, isLoading } = useQuery({
    queryKey: ['mooc'],
    queryFn: fetchMOOCData,
  })

  const enrollments = useMemo(() => data?.enrollments ?? [], [data?.enrollments])
  const stats = useMemo(() => data?.stats ?? EMPTY_MOOC_STATS, [data?.stats])

  // Filtered data
  const filteredData = useMemo(() => {
    return enrollments.filter((item) => {
      if (filters.platform && item.platform !== filters.platform) return false
      if (filters.status && item.status !== filters.status) return false
      if (filters.department && item.department !== filters.department) return false
      if (filters.year && item.year !== parseInt(filters.year)) return false
      if (filters.section && item.section !== filters.section) return false
      if (filters.search) {
        const search = filters.search.toLowerCase()
        return (
          item.student_name?.toLowerCase().includes(search) ||
          item.student_id.toLowerCase().includes(search) ||
          item.course_name.toLowerCase().includes(search)
        )
      }
      return true
    })
  }, [enrollments, filters])

  // Calculate stats
  const completedCount = enrollments.filter(e => e.status === 'completed').length
  const completedPercentage = enrollments.length > 0 ? Math.round((completedCount / enrollments.length) * 100) : 0

  // Table columns
  const columns = [
    {
      key: 'student',
      header: 'Student',
      render: (row: MOOCEnrollment) => (
        <div>
          <p className="font-medium text-primary">{row.student_name || 'Unknown'}</p>
          <p className="text-xs text-muted">{row.student_id}</p>
        </div>
      ),
    },
    {
      key: 'course_name',
      header: 'Course',
      render: (row: MOOCEnrollment) => (
        <p className="font-medium text-primary">{row.course_name}</p>
      ),
    },
    {
      key: 'platform',
      header: 'Platform',
      render: (row: MOOCEnrollment) => <PlatformBadge platform={row.platform} />,
    },
    {
      key: 'credits',
      header: 'Credits',
      render: (row: MOOCEnrollment) => (
        <span className="inline-flex items-center px-2 py-1 rounded bg-white/10 text-xs font-medium text-primary">
          {row.credits}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (row: MOOCEnrollment) => {
        const config = STATUS_CONFIG[row.status]
        return <Badge variant={config.variant} label={config.label} />
      },
    },
    {
      key: 'completion_date',
      header: 'Completion',
      render: (row: MOOCEnrollment) => (
        row.completion_date ? (
          <span className="text-sm text-primary">
            {format(parseISO(row.completion_date), 'MMM d, yyyy')}
          </span>
        ) : (
          <span className="text-sm text-muted">In Progress</span>
        )
      ),
    },
    {
      key: 'certificate_url',
      header: 'Certificate',
      render: (row: MOOCEnrollment) => <CertificateLink url={row.certificate_url} />,
    },
    {
      key: 'enrolled_at',
      header: 'Enrolled',
      render: (row: MOOCEnrollment) => (
        <span className="text-sm text-muted">
          {format(parseISO(row.enrolled_at), 'MMM d, yyyy')}
        </span>
      ),
    },
  ]

  const handleResetFilters = () => {
    setFilters({
      platform: '',
      status: '',
      department: '',
      year: '',
      section: '',
      semester: '',
      search: '',
    })
  }

  return (
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <PageHeader
        title="MOOC & Online Course Credit Governance"
        subtitle="SWAYAM, NPTEL & Coursera institutional credit transfer ledger"
        actions={
          isAdmin && (
            <button
              onClick={() => setIsImportModalOpen(true)}
              className="flex items-center gap-2 rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] px-4 py-2 text-xs font-sora font-semibold text-white shadow-md hover:scale-[1.02] cursor-pointer transition-all"
            >
              <Upload className="w-4 h-4" />
              Import Excel Batch
            </button>
          )
        }
      />

      {/* ── 1. Hero MOOC Banner ── */}
      <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
        <div className="absolute -right-10 -top-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />
        <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-indigo-500 to-cyan-500 p-0.5 shadow-md shadow-indigo-500/20 shrink-0">
              <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-indigo-600 dark:text-white">
                <BookOpen className="w-5 h-5 text-indigo-400" />
              </div>
            </div>

            <div>
              <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-indigo-100 dark:bg-indigo-500/20 text-indigo-700 dark:text-indigo-400 border border-indigo-300 dark:border-indigo-400/30 flex items-center gap-1">
                  <Award className="w-3 h-3 text-indigo-400" />
                  UGC / AICTE Approved Platforms
                </span>
                <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                  Automated Credit Transfer
                </span>
              </div>

              <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                MOOC Credit Equivalency Ledger
              </h1>
              <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                Track external academic coursework, verify e-certificates, and compute department credit waiver balances.
              </p>
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ── 2. Stats Row with Glowing Metric Cards ── */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Total Enrollments</span>
            <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><BookOpen className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{stats.total_enrollments}</p>
        </GlassCard>

        <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Completed Courses</span>
            <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><CheckCircle className="w-4 h-4" /></div>
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">{stats.completed}</span>
            <span className="text-xs font-mono font-bold text-emerald-400">({completedPercentage}%)</span>
          </div>
        </GlassCard>

        <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Credits Earned</span>
            <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><Award className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">{stats.total_credits_earned}</p>
        </GlassCard>

        <GlassCard glow="amber" animate className="p-5 flex flex-col justify-between">
          <div className="flex items-center justify-between mb-2">
            <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">In Progress</span>
            <div className="p-2 rounded-xl bg-amber-500/20 text-amber-400"><Clock className="w-4 h-4" /></div>
          </div>
          <p className="text-xl sm:text-2xl font-bold font-sora text-amber-500">{stats.in_progress}</p>
        </GlassCard>
      </div>

      {/* Filter Bar */}
      <GlassCard className="p-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search student ID, name, or course title..."
              className="w-full pl-9 pr-4 py-2 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl text-xs text-slate-900 dark:text-white placeholder:text-slate-400 focus:outline-none focus:border-cyan-400 transition-colors"
              value={filters.search}
              onChange={(e) => setFilters({ ...filters, search: e.target.value })}
            />
          </div>

          <select
            className="px-3 py-2 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl text-xs text-slate-900 dark:text-white outline-none cursor-pointer"
            value={filters.platform}
            onChange={(e) => setFilters({ ...filters, platform: e.target.value })}
          >
            <option value="" className="bg-white dark:bg-slate-900">All Platforms</option>
            <option value="swayam" className="bg-white dark:bg-slate-900">Swayam</option>
            <option value="nptel" className="bg-white dark:bg-slate-900">NPTEL</option>
            <option value="coursera" className="bg-white dark:bg-slate-900">Coursera</option>
            <option value="other" className="bg-white dark:bg-slate-900">Other</option>
          </select>

          <select
            className="px-3 py-2 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl text-xs text-slate-900 dark:text-white outline-none cursor-pointer"
            value={filters.status}
            onChange={(e) => setFilters({ ...filters, status: e.target.value })}
          >
            <option value="" className="bg-white dark:bg-slate-900">All Status</option>
            <option value="enrolled" className="bg-white dark:bg-slate-900">Enrolled</option>
            <option value="completed" className="bg-white dark:bg-slate-900">Completed</option>
            <option value="dropped" className="bg-white dark:bg-slate-900">Dropped</option>
          </select>

          <select
            className="px-3 py-2 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl text-xs text-slate-900 dark:text-white outline-none cursor-pointer"
            value={filters.department}
            onChange={(e) => setFilters({ ...filters, department: e.target.value })}
          >
            <option value="" className="bg-white dark:bg-slate-900">All Departments</option>
            <option value="CS" className="bg-white dark:bg-slate-900">CS</option>
            <option value="AI" className="bg-white dark:bg-slate-900">AI</option>
            <option value="IT" className="bg-white dark:bg-slate-900">IT</option>
            <option value="EC" className="bg-white dark:bg-slate-900">EC</option>
            <option value="EE" className="bg-white dark:bg-slate-900">EE</option>
            <option value="ME" className="bg-white dark:bg-slate-900">ME</option>
          </select>

          <select
            className="px-3 py-2 bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl text-xs text-slate-900 dark:text-white outline-none cursor-pointer"
            value={filters.year}
            onChange={(e) => setFilters({ ...filters, year: e.target.value })}
          >
            <option value="" className="bg-white dark:bg-slate-900">All Years</option>
            <option value="1" className="bg-white dark:bg-slate-900">Year 1</option>
            <option value="2" className="bg-white dark:bg-slate-900">Year 2</option>
            <option value="3" className="bg-white dark:bg-slate-900">Year 3</option>
            <option value="4" className="bg-white dark:bg-slate-900">Year 4</option>
          </select>

          <Button variant="ghost" size="sm" onClick={handleResetFilters}>
            Reset
          </Button>
        </div>
      </GlassCard>

      {/* Data Table */}
      <DataTable
        columns={columns}
        data={filteredData}
        loading={isLoading}
        emptyMessage="No MOOC enrollments found"
      />

      {/* Stats Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <AttendanceDonut
          present={stats.completed}
          absent={stats.in_progress}
          late={0}
          override={stats.dropped}
          size="md"
          showLegend={true}
        />
        <CreditsByPlatformChart data={stats.by_platform} />
      </div>

      {/* Import Modal */}
      <ImportModal isOpen={isImportModalOpen} onClose={() => setIsImportModalOpen(false)} />
    </div>
  )
}

MOOC.displayName = 'MOOC'
