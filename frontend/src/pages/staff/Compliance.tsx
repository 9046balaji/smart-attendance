import { useState } from 'react'
import { motion } from 'framer-motion'
import { Download, FileText, AlertTriangle, CheckCircle, Clock, PlayCircle, Bell, FileDown } from 'lucide-react'
import PageHeader from '@/components/ui/PageHeader'
import GlassCard from '@/components/ui/GlassCard'
import Badge from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import DataTable from '@/components/ui/DataTable'
import { AttendanceDonut } from '@/components/charts/AttendanceDonut'
import { SubjectBar } from '@/components/charts/SubjectBar'
import { LTPBreakdown } from '@/components/charts/LTPBreakdown'
import { VFSTR_BRANCHES, YEARS, SESSION_TYPES, REVIEW_WEEKS } from '@/utils/constants'
import { formatPercent, formatDate } from '@/utils/formatters'

interface ReviewCycle {
  id: number
  semester_id: number
  week_number: number
  review_date: string
  department?: string
  year?: number
  section?: string
  status: 'pending' | 'running' | 'completed' | 'failed'
  students_reviewed: number
  alerts_generated: number
  notifications_sent: number
}

interface ComplianceStatus {
  student_id: string
  student_name: string
  section: string
  subject_code: string
  subject_name: string
  session_type: 'L' | 'T' | 'P'
  attended: number
  total: number
  percentage: number
  eligibility: 'eligible' | 'conditional' | 'barred'
  weeks_remaining: number
  projected_percentage: number
}

interface DefaulterRow extends ComplianceStatus {
  gap_to_75: number
  sessions_needed: number
}

const mockReviewCycles: ReviewCycle[] = [
  {
    id: 1,
    semester_id: 5,
    week_number: 4,
    review_date: '2024-08-15',
    status: 'completed',
    students_reviewed: 1245,
    alerts_generated: 87,
    notifications_sent: 56
  },
  {
    id: 2,
    semester_id: 5,
    week_number: 8,
    review_date: '2024-09-12',
    status: 'pending',
    students_reviewed: 0,
    alerts_generated: 0,
    notifications_sent: 0
  },
  {
    id: 3,
    semester_id: 5,
    week_number: 12,
    review_date: '2024-10-10',
    status: 'pending',
    students_reviewed: 0,
    alerts_generated: 0,
    notifications_sent: 0
  },
  {
    id: 4,
    semester_id: 5,
    week_number: 15,
    review_date: '2024-10-31',
    status: 'pending',
    students_reviewed: 0,
    alerts_generated: 0,
    notifications_sent: 0
  }
]

const mockDefaulterData: DefaulterRow[] = [
  {
    student_id: '241FA18002',
    student_name: 'Rahul Kumar',
    section: '18',
    subject_code: 'CS501',
    subject_name: 'Data Structures and Algorithms',
    session_type: 'L',
    attended: 12,
    total: 16,
    percentage: 75,
    eligibility: 'eligible',
    weeks_remaining: 13,
    projected_percentage: 85,
    gap_to_75: 0,
    sessions_needed: 0
  },
  {
    student_id: '241FA18015',
    student_name: 'Sneha Reddy',
    section: '18',
    subject_code: 'CS501',
    subject_name: 'Data Structures and Algorithms',
    session_type: 'T',
    attended: 4,
    total: 6,
    percentage: 67,
    eligibility: 'conditional',
    weeks_remaining: 13,
    projected_percentage: 78,
    gap_to_75: 8,
    sessions_needed: 2
  },
  {
    student_id: '241FA18023',
    student_name: 'Priya Sharma',
    section: '18',
    subject_code: 'CS503',
    subject_name: 'Database Management Systems',
    session_type: 'P',
    attended: 3,
    total: 8,
    percentage: 38,
    eligibility: 'barred',
    weeks_remaining: 13,
    projected_percentage: 65,
    gap_to_75: 37,
    sessions_needed: 9
  }
]

const mockEligibilityData = {
  eligible: 68,
  conditional: 23,
  barred: 9
}

const mockSubjectData = [
  { subject_name: 'Data Structures and Algorithms', percentage: 82, session_type: 'L' as const },
  { subject_name: 'Database Management Systems', percentage: 78, session_type: 'L' as const },
  { subject_name: 'Operating Systems', percentage: 65, session_type: 'T' as const },
  { subject_name: 'Computer Networks', percentage: 88, session_type: 'L' as const },
  { subject_name: 'Software Engineering', percentage: 72, session_type: 'P' as const }
]

const mockLTPData = [
  { subject: 'Data Structures', L: 82, T: 78, P: 85 },
  { subject: 'Database Systems', L: 78, T: 82, P: 75 },
  { subject: 'Operating Systems', L: 65, T: 72, P: 68 },
  { subject: 'Computer Networks', L: 88, T: 85, P: 90 },
  { subject: 'Software Engineering', L: 72, T: 68, P: 75 }
]

export default function Compliance() {
  const [activeTab, setActiveTab] = useState<'conditional' | 'barred'>('conditional')
  const [filters, setFilters] = useState({
    department: '',
    year: '',
    section: '',
    semester: '5',
    session_type: 'all'
  })

  const conditionalData = mockDefaulterData.filter(d => d.eligibility === 'conditional')
  const barredData = mockDefaulterData.filter(d => d.eligibility === 'barred')

  const currentWeek = 7
  const totalWeeks = 20

  const defaulterColumns = [
    { key: 'student_name', header: 'Student', width: '200px', render: (row: DefaulterRow) => (
      <div>
        <div className="font-medium text-primary">{row.student_name}</div>
        <div className="text-xs text-muted">{row.student_id}</div>
      </div>
    )},
    { key: 'subject_name', header: 'Subject', width: '200px', render: (row: DefaulterRow) => (
      <div>
        <div className="font-medium">{row.subject_name}</div>
        <div className="text-xs text-muted">{row.subject_code}</div>
      </div>
    )},
    { key: 'session_type', header: 'Type', render: (row: DefaulterRow) => (
      <Badge variant={row.session_type.toLowerCase()} label={row.session_type} />
    )},
    { key: 'attended', header: 'Sessions', render: (row: DefaulterRow) => (
      <div className="text-center">
        <div className="font-medium">{row.attended}/{row.total}</div>
        <div className="text-xs text-muted">attended</div>
      </div>
    )},
    { key: 'percentage', header: 'Current %', render: (row: DefaulterRow) => (
      <div className={`text-center font-bold ${row.eligibility === 'eligible' ? 'text-success' : row.eligibility === 'conditional' ? 'text-warning' : 'text-danger'}`}>
        {formatPercent(row.percentage)}
      </div>
    )},
    { key: 'gap_to_75', header: 'Gap to 75%', render: (row: DefaulterRow) => row.gap_to_75 > 0 ? (
      <div className="text-center text-warning">
        <div className="font-medium">-{row.gap_to_75}%</div>
        <div className="text-xs">Need {row.sessions_needed} sessions</div>
      </div>
    ) : (
      <div className="text-center text-success">✓ Met</div>
    )},
    { key: 'eligibility', header: 'Status', render: (row: DefaulterRow) => (
      <Badge variant={row.eligibility} />
    )},
    { key: 'actions', header: 'Actions', render: (row: DefaulterRow) => (
      <div className="flex gap-2">
        <Button variant="ghost" size="sm" className="text-xs">
          <Bell className="w-3 h-3 mr-1" />
          Notify
        </Button>
        {row.eligibility === 'conditional' && (
          <Button variant="primary" size="sm" className="text-xs">
            <FileText className="w-3 h-3 mr-1" />
            Apply
          </Button>
        )}
      </div>
    )}
  ]

  const handleRunReview = (weekNumber: number) => {
    console.log(`Running review for week ${weekNumber}`)
  }

  return (
    <div className="space-y-6">
      <PageHeader 
        title="R22 Compliance Engine" 
        subtitle="Vignan Foundation R22 Regulations"
        badge={`Semester 5 — Week ${currentWeek} of ${totalWeeks}`}
        actions={
          <div className="flex gap-3">
            <Button variant="secondary">
              <Download className="w-4 h-4 mr-2" />
              Export Defaulter List
            </Button>
            <Button variant="primary">
              <FileDown className="w-4 h-4 mr-2" />
              Export HOD Report
            </Button>
          </div>
        }
      />

      {/* Section 1 — Semester Progress */}
      <GlassCard>
        <div className="space-y-4">
          <h3 className="text-lg font-sora font-semibold">Semester Progress</h3>
          <div className="space-y-3">
            <div className="flex justify-between text-sm">
              <span className="text-muted">Week {currentWeek} of {totalWeeks}</span>
              <span className="text-primary">{Math.round((currentWeek / totalWeeks) * 100)}% Complete</span>
            </div>
            <div className="relative h-2 bg-white/10 rounded-full overflow-hidden">
              <motion.div 
                className="absolute h-full bg-gradient-to-r from-cyan to-violet rounded-full"
                initial={{ width: 0 }}
                animate={{ width: `${(currentWeek / totalWeeks) * 100}%` }}
                transition={{ duration: 1.5, ease: "easeOut" }}
              />
            </div>
            <div className="flex justify-between relative">
              {REVIEW_WEEKS.map((week) => (
                <div key={week} className="flex flex-col items-center">
                  <div className={`w-3 h-3 rounded-full ${week <= currentWeek ? 'bg-success' : 'bg-muted'} mb-1`} />
                  <span className="text-xs text-muted">Week {week}</span>
                  <div className="absolute top-4 text-xs">
                    {week === 4 && <CheckCircle className="w-4 h-4 text-success" />}
                    {week === 8 && <Clock className="w-4 h-4 text-warning" />}
                    {week === 12 && <Clock className="w-4 h-4 text-warning" />}
                    {week === 15 && <Clock className="w-4 h-4 text-warning" />}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </GlassCard>

      {/* Section 2 — Review Cycles Panel */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {mockReviewCycles.map((cycle) => (
          <GlassCard key={cycle.id} className="glass-hover">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <h4 className="font-medium">Week {cycle.week_number} Review</h4>
                <Badge variant={cycle.status} />
              </div>
              
              <div className="text-sm text-muted">
                {cycle.review_date && `Run: ${formatDate(cycle.review_date, 'MMM dd')}`}
              </div>

              {cycle.status === 'completed' ? (
                <div className="space-y-1 text-xs">
                  <div className="flex justify-between">
                    <span>Students Reviewed:</span>
                    <span className="text-primary">{cycle.students_reviewed}</span>
                  </div>
                  <div className="flex justify-between">
                    <span>Alerts Generated:</span>
                    <span className="text-warning">{cycle.alerts_generated}</span>
                  </div>
                  <div className="flex justify-between">
                    <span>Notifications Sent:</span>
                    <span className="text-cyan">{cycle.notifications_sent}</span>
                  </div>
                </div>
              ) : cycle.status === 'pending' ? (
                <Button 
                  variant="primary" 
                  size="sm" 
                  onClick={() => handleRunReview(cycle.week_number)}
                  className="w-full"
                >
                  <PlayCircle className="w-3 h-3 mr-1" />
                  Run Review
                </Button>
              ) : (
                <div className="flex items-center justify-center py-2">
                  <div className="animate-spin rounded-full h-6 w-6 border-b-2 border-cyan" />
                </div>
              )}
            </div>
          </GlassCard>
        ))}
      </div>

      <Button variant="secondary" className="w-full">
        <AlertTriangle className="w-4 h-4 mr-2" />
        Run Review Now (Force Outside Schedule)
      </Button>

      {/* Section 3 — Filters */}
      <GlassCard>
        <h3 className="text-lg font-sora font-semibold mb-4">Filters</h3>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-4">
          <div>
            <label className="block text-sm font-medium text-muted mb-2">Department</label>
            <select 
              value={filters.department}
              onChange={(e) => setFilters({...filters, department: e.target.value})}
              className="w-full glass border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan/50"
            >
              <option value="">All Departments</option>
              {VFSTR_BRANCHES.map((branch) => (
                <option key={branch.code} value={branch.code}>{branch.name}</option>
              ))}
            </select>
          </div>
          
          <div>
            <label className="block text-sm font-medium text-muted mb-2">Year</label>
            <select 
              value={filters.year}
              onChange={(e) => setFilters({...filters, year: e.target.value})}
              className="w-full glass border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan/50"
            >
              <option value="">All Years</option>
              {YEARS.map((year) => (
                <option key={year} value={year.toString()}>Year {year}</option>
              ))}
            </select>
          </div>
          
          <div>
            <label className="block text-sm font-medium text-muted mb-2">Section</label>
            <select 
              value={filters.section}
              onChange={(e) => setFilters({...filters, section: e.target.value})}
              className="w-full glass border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan/50"
            >
              <option value="">All Sections</option>
              <option value="18">Section 18</option>
              <option value="19">Section 19</option>
            </select>
          </div>
          
          <div>
            <label className="block text-sm font-medium text-muted mb-2">Semester</label>
            <select 
              value={filters.semester}
              onChange={(e) => setFilters({...filters, semester: e.target.value})}
              className="w-full glass border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan/50"
            >
              <option value="5">Semester 5</option>
              <option value="6">Semester 6</option>
              <option value="7">Semester 7</option>
              <option value="8">Semester 8</option>
            </select>
          </div>
          
          <div>
            <label className="block text-sm font-medium text-muted mb-2">Session Type</label>
            <select 
              value={filters.session_type}
              onChange={(e) => setFilters({...filters, session_type: e.target.value})}
              className="w-full glass border border-white/10 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-cyan/50"
            >
              <option value="all">All Types</option>
              {SESSION_TYPES.map((type) => (
                <option key={type.code} value={type.code}>{type.label}</option>
              ))}
            </select>
          </div>
        </div>
      </GlassCard>

      {/* Section 4 — Eligibility Distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <GlassCard>
          <h3 className="text-lg font-sora font-semibold mb-4">Eligibility Distribution</h3>
          <AttendanceDonut 
            present={mockEligibilityData.eligible} 
            absent={mockEligibilityData.barred} 
            late={mockEligibilityData.conditional}
            showLegend={true}
          />
        </GlassCard>

        <GlassCard>
          <h3 className="text-lg font-sora font-semibold mb-4">Worst Performing Subjects</h3>
          <SubjectBar data={mockSubjectData} />
        </GlassCard>
      </div>

      {/* Section 5 — Defaulter List */}
      <GlassCard>
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-lg font-sora font-semibold">Defaulter List</h3>
            <div className="flex border border-white/10 rounded-lg overflow-hidden">
              <button
                onClick={() => setActiveTab('conditional')}
                className={`px-4 py-2 text-sm font-medium transition-colors ${
                  activeTab === 'conditional'
                    ? 'bg-cyan/20 text-cyan'
                    : 'text-muted hover:text-primary'
                }`}
              >
                Conditional (65-74%)
              </button>
              <button
                onClick={() => setActiveTab('barred')}
                className={`px-4 py-2 text-sm font-medium transition-colors ${
                  activeTab === 'barred'
                    ? 'bg-danger/20 text-danger'
                    : 'text-muted hover:text-primary'
                }`}
              >
                Barred (&lt;65%)
              </button>
            </div>
          </div>

          <DataTable
            columns={defaulterColumns}
            data={activeTab === 'conditional' ? conditionalData : barredData}
            emptyMessage={`No ${activeTab} students found`}
          />
        </div>
      </GlassCard>

      {/* Section 6 — LTP Compliance Heatmap */}
      <GlassCard>
        <h3 className="text-lg font-sora font-semibold mb-4">L/T/P Compliance Heatmap</h3>
        <LTPBreakdown data={mockLTPData} />
      </GlassCard>
    </div>
  )
}

Compliance.displayName = 'Compliance'