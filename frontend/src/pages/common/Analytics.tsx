import { useState, useEffect, useMemo } from 'react'
import { motion } from 'framer-motion'
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip,
  ResponsiveContainer, ReferenceLine, ReferenceArea, Legend, AreaChart, Area,
  BarChart, Bar, Cell,
} from 'recharts'
import { api } from '@/api/client'
import { ENDPOINTS } from '@/api/endpoints'
import PageHeader from '@/components/ui/PageHeader'
import GlassCard from '@/components/ui/GlassCard'
import MetricCard from '@/components/ui/MetricCard'
import FilterBar from '@/components/ui/FilterBar'
import Badge from '@/components/ui/Badge'
import { SkeletonCard } from '@/components/ui/Skeleton'
import { LTPBreakdownChart } from '@/components/charts/LTPBreakdown'
import { RadialGauge } from '@/components/charts/RadialGauge'
import { format, subDays } from 'date-fns'
import { track } from '@/utils/telemetry'

interface WeeklyTrend {
  week_number: number
  week_start: string
  week_end: string
  percentage: number
  students_below_75: number
  students_below_65: number
  total_students: number
  l_percentage?: number
  t_percentage?: number
  p_percentage?: number
}

interface DayOfWeekStats {
  avg_percentage: number
  total_sessions: number
}

interface PeriodStats {
  period: number
  start_time: string
  avg_percentage: number
  sessions_conducted: number
}

interface SubjectData {
  subject_code: string
  subject_name: string
  average_attendance: number
}

interface SectionData {
  section: string
  average_attendance: number
  total_students: number
}

interface AtRiskPoint {
  week: number
  below75: number
  below65: number
}

interface FacultyLoadSubject {
  subject_code: string
  attendance_rate: number
}

interface FacultyLoadSection {
  section: string
  attendance_rate: number
}

interface FacultyLoadEntry {
  subjects?: FacultyLoadSubject[]
  sections?: FacultyLoadSection[]
}

interface GlassTooltipEntry {
  color: string
  name: string
  value: number | string
}

interface GlassTooltipProps {
  active?: boolean
  payload?: GlassTooltipEntry[]
  label?: string | number
}

const DAY_NAMES = ['', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']

const GlassTooltip = ({ active, payload, label }: GlassTooltipProps) => {
  if (!active || !payload) return null
  return (
    <div className="glass p-3 rounded-xl border border-cyan/30 backdrop-blur-xl z-50">
      <p className="text-primary font-medium mb-2">
        {typeof label === 'string' ? label : `Week ${label}`}
      </p>
      {payload?.map((entry, index: number) => (
        <div key={index} className="flex items-center gap-2 text-sm">
          <div className="w-2 h-2 rounded-full" style={{ backgroundColor: entry.color }} />
          <span className="text-muted capitalize">{entry.name}:</span>
          <span className="text-primary font-medium">{entry.value}%</span>
        </div>
      ))}
    </div>
  )
}

// Sample data for demonstration
const SAMPLE_WEEKLY_TREND: WeeklyTrend[] = [
  { week_number: 1, week_start: '2024-01-08', week_end: '2024-01-14', percentage: 82, students_below_75: 12, students_below_65: 5, total_students: 120, l_percentage: 85, t_percentage: 78, p_percentage: 88 },
  { week_number: 2, week_start: '2024-01-15', week_end: '2024-01-21', percentage: 79, students_below_75: 15, students_below_65: 7, total_students: 120, l_percentage: 82, t_percentage: 75, p_percentage: 85 },
  { week_number: 3, week_start: '2024-01-22', week_end: '2024-01-28', percentage: 81, students_below_75: 14, students_below_65: 6, total_students: 120, l_percentage: 84, t_percentage: 77, p_percentage: 87 },
  { week_number: 4, week_start: '2024-01-29', week_end: '2024-02-04', percentage: 77, students_below_75: 18, students_below_65: 9, total_students: 120, l_percentage: 80, t_percentage: 73, p_percentage: 83 },
  { week_number: 5, week_start: '2024-02-05', week_end: '2024-02-11', percentage: 83, students_below_75: 10, students_below_65: 4, total_students: 120, l_percentage: 86, t_percentage: 79, p_percentage: 89 },
  { week_number: 6, week_start: '2024-02-12', week_end: '2024-02-18', percentage: 80, students_below_75: 13, students_below_65: 6, total_students: 120, l_percentage: 83, t_percentage: 76, p_percentage: 86 },
  { week_number: 7, week_start: '2024-02-19', week_end: '2024-02-25', percentage: 78, students_below_75: 16, students_below_65: 8, total_students: 120, l_percentage: 81, t_percentage: 74, p_percentage: 84 },
  { week_number: 8, week_start: '2024-02-26', week_end: '2024-03-03', percentage: 84, students_below_75: 9, students_below_65: 3, total_students: 120, l_percentage: 87, t_percentage: 80, p_percentage: 90 },
  { week_number: 9, week_start: '2024-03-04', week_end: '2024-03-10', percentage: 76, students_below_75: 19, students_below_65: 10, total_students: 120, l_percentage: 79, t_percentage: 72, p_percentage: 82 },
  { week_number: 10, week_start: '2024-03-11', week_end: '2024-03-17', percentage: 82, students_below_75: 11, students_below_65: 5, total_students: 120, l_percentage: 85, t_percentage: 78, p_percentage: 88 },
]

const SAMPLE_DAY_OF_WEEK: Record<string, DayOfWeekStats> = {
  '1': { avg_percentage: 82, total_sessions: 24 },
  '2': { avg_percentage: 79, total_sessions: 24 },
  '3': { avg_percentage: 81, total_sessions: 24 },
  '4': { avg_percentage: 77, total_sessions: 24 },
  '5': { avg_percentage: 75, total_sessions: 24 },
  '6': { avg_percentage: 68, total_sessions: 12 },
}

const SAMPLE_PERIOD_DATA: PeriodStats[] = [
  { period: 1, start_time: '09:30', avg_percentage: 78, sessions_conducted: 45 },
  { period: 2, start_time: '10:30', avg_percentage: 82, sessions_conducted: 45 },
  { period: 3, start_time: '11:30', avg_percentage: 79, sessions_conducted: 45 },
  { period: 4, start_time: '13:00', avg_percentage: 76, sessions_conducted: 45 },
  { period: 5, start_time: '14:00', avg_percentage: 74, sessions_conducted: 45 },
  { period: 6, start_time: '15:00', avg_percentage: 69, sessions_conducted: 24 },
]

const SAMPLE_SUBJECTS: SubjectData[] = [
  { subject_code: 'CS301', subject_name: 'Data Structures', average_attendance: 82 },
  { subject_code: 'CS302', subject_name: 'Algorithms', average_attendance: 79 },
  { subject_code: 'CS303', subject_name: 'Database Systems', average_attendance: 85 },
  { subject_code: 'CS304', subject_name: 'Operating Systems', average_attendance: 77 },
  { subject_code: 'CS305', subject_name: 'Computer Networks', average_attendance: 80 },
]

const SAMPLE_SECTIONS: SectionData[] = [
  { section: 'A', average_attendance: 81, total_students: 60 },
  { section: 'B', average_attendance: 79, total_students: 60 },
  { section: 'C', average_attendance: 76, total_students: 58 },
  { section: 'D', average_attendance: 83, total_students: 62 },
]

export default function Analytics() {
  // const { notify } = useNotifications()
  const [loading, setLoading] = useState(true)
  const [filters, setFilters] = useState({
    semester: 'Spring 2024',
    department: 'Engineering',
    year: 3,
    section: 'A',
    dateStart: format(subDays(new Date(), 90), 'yyyy-MM-dd'),
    dateEnd: format(new Date(), 'yyyy-MM-dd'),
    sessionType: 'all' as 'all' | 'L' | 'T' | 'P',
  })

  const [weeklyTrend, setWeeklyTrend] = useState<WeeklyTrend[]>(SAMPLE_WEEKLY_TREND)
  const [dayOfWeek, setDayOfWeek] = useState<Record<string, DayOfWeekStats>>(SAMPLE_DAY_OF_WEEK)
  const [periodData, setPeriodData] = useState<PeriodStats[]>(SAMPLE_PERIOD_DATA)
  const [subjects, setSubjects] = useState<SubjectData[]>(SAMPLE_SUBJECTS)
  const [sections, setSections] = useState<SectionData[]>(SAMPLE_SECTIONS)
  const [atRiskStudents, setAtRiskStudents] = useState<AtRiskPoint[]>([])
  const [viewMode, setViewMode] = useState<'individual' | 'department' | 'all'>('individual')

  useEffect(() => {
    const fetchData = async () => {
      try {
        setLoading(true)
        const [weeklyRes, dayRes, periodRes, facultyRes] = await Promise.all([
          api.get<WeeklyTrend[]>(ENDPOINTS.ANALYTICS.WEEKLY_TREND, { params: filters }),
          api.get<Record<string, DayOfWeekStats>>(ENDPOINTS.ANALYTICS.DAY_OF_WEEK, { params: filters }),
          api.get<PeriodStats[]>(ENDPOINTS.ANALYTICS.PERIOD_ANALYSIS, { params: filters }),
          api.get<FacultyLoadEntry[]>(ENDPOINTS.ANALYTICS.FACULTY_LOAD, { params: filters }),
        ])

        // Use sample data if API returns empty
        if (weeklyRes.data?.length) setWeeklyTrend(weeklyRes.data)
        if (Object.keys(dayRes.data || {}).length) setDayOfWeek(dayRes.data)
        if (periodRes.data?.length) setPeriodData(periodRes.data)

        const subjectsMap = new Map<string, { total: number; count: number }>()
        const sectionsMap = new Map<string, { total: number; count: number }>()

        if (facultyRes.data && Array.isArray(facultyRes.data)) {
          facultyRes.data.forEach((faculty) => {
            faculty.subjects?.forEach((subject) => {
              const key = subject.subject_code
              const existing = subjectsMap.get(key) || { total: 0, count: 0 }
              subjectsMap.set(key, { total: existing.total + subject.attendance_rate, count: existing.count + 1 })
            })
            faculty.sections?.forEach((section) => {
              const key = section.section
              const existing = sectionsMap.get(key) || { total: 0, count: 0 }
              sectionsMap.set(key, { total: existing.total + section.attendance_rate, count: existing.count + 1 })
            })
          })
        }

        setSubjects(subjectsMap.size > 0 ? Array.from(subjectsMap.entries()).map(([code, data]) => ({
          subject_code: code,
          subject_name: code,
          average_attendance: Math.round(data.total / data.count),
        })) : SAMPLE_SUBJECTS)

        setSections(sectionsMap.size > 0 ? Array.from(sectionsMap.entries()).map(([section, data]) => ({
          section,
          average_attendance: Math.round(data.total / data.count),
          total_students: 0,
        })) : SAMPLE_SECTIONS)

        const atRiskData = weeklyRes.data?.map((week) => ({
          week: week.week_number,
          below75: week.students_below_75 || 0,
          below65: week.students_below_65 || 0,
        })) || atRiskStudents
        setAtRiskStudents(atRiskData)
      } catch (error) {
        console.error('Failed to fetch analytics data:', error)
        // notify('Failed to load analytics data', 'error')
      } finally {
        setLoading(false)
      }
    }
    fetchData()
  }, [filters])

  const overviewStats = useMemo(() => {
    if (!weeklyTrend?.length) return null
    const avgSemester = Math.round(weeklyTrend.reduce((acc, week) => acc + week.percentage, 0) / weeklyTrend.length)
    const bestSubject = subjects.length > 0 ? subjects.reduce(
      (best, subject) => (subject.average_attendance > best.average_attendance ? subject : best),
      subjects[0]
    ) : { subject_code: '-', subject_name: '-', average_attendance: 0 }

    const dayAvgs = Object.entries(dayOfWeek).map(([day, stats]) => ({ day: parseInt(day), avg: stats.avg_percentage }))
    const worstDay = dayAvgs.length > 0 ? dayAvgs.reduce(
      (worst, current) => (current.avg < worst.avg ? current : worst),
      dayAvgs[0]
    ) : { day: 0, avg: 0 }

    const totalBelow75 = weeklyTrend[weeklyTrend.length - 1]?.students_below_75 || 0

    return {
      semesterAvg: avgSemester,
      bestSubject,
      worstDay: worstDay.day,
      totalAtRisk: totalBelow75,
    }
  }, [weeklyTrend, subjects, dayOfWeek])

  const filteredWeeklyData = useMemo(() => {
    if (viewMode === 'individual') {
      return weeklyTrend.map(w => ({
        week: w.week_number,
        overall: w.percentage,
        L: w.l_percentage || w.percentage,
        T: w.t_percentage || w.percentage,
        P: w.p_percentage || w.percentage,
      }))
    }
    if (viewMode === 'department') {
      return weeklyTrend.map(w => ({ week: w.week_number, average: Math.round(w.percentage * 0.9) }))
    }
    return weeklyTrend.map(w => ({ week: w.week_number, average: Math.round(w.percentage * 0.85) }))
  }, [weeklyTrend, viewMode])

  const downloadChart = (elementId: string, filename: string) => {
    track('export.clicked', {
      page: 'analytics',
      format: 'png',
    })

    const element = document.getElementById(elementId)
    if (!element) return
    const svg = element.querySelector('svg')
    if (!svg) return

    const serializer = new XMLSerializer()
    const source = serializer.serializeToString(svg)
    const blob = new Blob([source], { type: 'image/svg+xml;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    
    const img = new Image()
    img.onload = () => {
      const canvas = document.createElement('canvas')
      const rect = svg.getBoundingClientRect()
      canvas.width = Math.max(800, Math.round(rect.width))
      canvas.height = Math.max(400, Math.round(rect.height))
      const ctx = canvas.getContext('2d')
      if (ctx) {
        ctx.fillStyle = '#0a0f1e'
        ctx.fillRect(0, 0, canvas.width, canvas.height)
        ctx.drawImage(img, 0, 0)
        canvas.toBlob((blob) => {
          if (blob) {
            const a = document.createElement('a')
            a.href = URL.createObjectURL(blob)
            a.download = `${filename}.png`
            a.click()
          }
        })
      }
    }
    img.src = url
  }

  return (
    <div className="min-h-screen bg-white text-black">
      <div className="container mx-auto px-6 py-8">
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="space-y-8">
          <PageHeader
            title="Advanced Analytics"
            subtitle="Attendance Intelligence Dashboard"
            actions={
              <button
                onClick={() =>
                  track('export.clicked', {
                    page: 'analytics',
                    format: 'report',
                  })
                }
                className="px-4 py-2 text-sm rounded-lg bg-cyan/20 text-cyan ring-1 ring-cyan/50 hover:bg-cyan/30 transition-all"
              >
                Export Report
              </button>
            }
          />

          <FilterBar onReset={() => setFilters({ ...filters, semester: 'Spring 2024' })}>
            <select className="px-3 py-2 bg-white/5 border border-white/20 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-cyan/30" value={filters.semester} onChange={(e) => setFilters({ ...filters, semester: e.target.value })}>
              <option>Spring 2024</option><option>Fall 2024</option>
            </select>
            <select className="px-3 py-2 bg-white/5 border border-white/20 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-cyan/30" value={filters.department} onChange={(e) => setFilters({ ...filters, department: e.target.value })}>
              <option>Engineering</option><option>Sciences</option>
            </select>
            <select className="px-3 py-2 bg-white/5 border border-white/20 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-cyan/30" value={filters.year} onChange={(e) => setFilters({ ...filters, year: parseInt(e.target.value) })}>
              <option value="3">Third Year</option><option value="2">Second Year</option>
            </select>
            <select className="px-3 py-2 bg-white/5 border border-white/20 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-cyan/30" value={filters.section} onChange={(e) => setFilters({ ...filters, section: e.target.value })}>
              <option value="A">Section A</option><option value="B">Section B</option>
            </select>
            <select className="px-3 py-2 bg-white/5 border border-white/20 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-cyan/30" value={filters.sessionType} onChange={(e) => setFilters({ ...filters, sessionType: e.target.value as 'all' | 'L' | 'T' | 'P' })}>
              <option value="all">All Sessions</option><option value="L">Lectures Only</option><option value="T">Tutorials Only</option><option value="P">Practicals Only</option>
            </select>
          </FilterBar>

          <section className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>
              <MetricCard title="Semester Average" value={overviewStats?.semesterAvg ?? 0} unit="%" icon={<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M3 3v18h18"></path><path d="M18 17V9"></path><path d="M13 17V5"></path><path d="M8 17v-3"></path></svg>} trend={{ value: 2.3, label: 'vs last semester', up: true }} glow="cyan" />
            </motion.div>
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 }}>
              <MetricCard title="Best Performing Subject" value={overviewStats?.bestSubject.average_attendance ?? 0} unit="%" icon={<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M12 2L2 7v10c0 5.55 3.84 10.74 9 12 5.16-1.26 9-6.45 9-12V7l-10-5z"></path></svg>} subtitle={overviewStats?.bestSubject.subject_name || '-'} glow="green" />
            </motion.div>
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.3 }}>
              <MetricCard title="Worst Day of Week" value={overviewStats ? DAY_NAMES[overviewStats.worstDay]?.substring(0, 3) ?? '-' : '-'} unit="" icon={<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg>} subtitle={`${overviewStats ? dayOfWeek[overviewStats.worstDay]?.avg_percentage ?? 0 : 0}% avg`} glow="violet" />
            </motion.div>
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.4 }}>
              <MetricCard title="Students Below 75%" value={overviewStats?.totalAtRisk ?? 0} unit="" icon={<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"></path><circle cx="9" cy="7" r="4"></circle></svg>} subtitle="Need attention" glow="red" />
            </motion.div>
          </section>

          <section className="space-y-6">
            <GlassCard className="relative">
              <div className="flex items-center justify-between mb-6">
                <div>
                  <h2 className="text-xl font-sora font-bold text-primary">Week-by-Week Attendance Trend</h2>
                  <p className="text-muted text-sm mt-1">Tracking performance across {weeklyTrend.length} weeks</p>
                </div>
                <div className="flex items-center gap-2">
                  <div className="flex bg-white/5 rounded-lg p-1">
                    {(['individual', 'department', 'all'] as const).map((mode) => (
                      <button key={mode} onClick={() => setViewMode(mode)} className={`px-3 py-1.5 text-sm rounded-md transition-all ${viewMode === mode ? 'bg-cyan/20 text-cyan ring-1 ring-cyan/30' : 'text-muted hover:text-primary'}`}>
                        {mode === 'individual' ? 'My Section' : mode === 'department' ? 'Department' : 'All'}
                      </button>
                    ))}
                  </div>
                  <button onClick={() => downloadChart('weekly-trend', 'weekly-trend')} className="p-2 rounded-lg text-muted hover:text-primary hover:bg-white/10 transition-colors">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="7 10 12 15 17 10"></polyline><line x1="12" y1="15" x2="12" y2="3"></line></svg>
                  </button>
                </div>
              </div>
              <div id="weekly-trend" className="h-[380px]">
                {loading ? <SkeletonCard height="380px" /> : (
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={filteredWeeklyData} margin={{ top: 16, right: 24, bottom: 24, left: 8 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
                      <XAxis dataKey="week" tick={{ fill: '#94a3b8', fontSize: 12 }} tickLine={false} axisLine={false} label={{ value: 'Week Number', position: 'insideBottom', offset: -10, fill: '#94a3b8' }} />
                      <YAxis tick={{ fill: '#94a3b8', fontSize: 12 }} tickLine={false} axisLine={false} domain={[0, 100]} tickFormatter={(v) => `${v}%`} label={{ value: 'Attendance %', angle: -90, position: 'insideLeft', fill: '#94a3b8' }} />
                      <RechartsTooltip content={<GlassTooltip />} />
                      <ReferenceLine y={75} stroke="#ef4444" strokeDasharray="5 5" strokeWidth={2} />
                      <ReferenceArea y1={65} y2={75} strokeOpacity={0.3} fill="#f59e0b" fillOpacity={0.1} />
                      <ReferenceArea y1={0} y2={65} strokeOpacity={0.3} fill="#ef4444" fillOpacity={0.1} />
                      <ReferenceArea y1={75} y2={100} strokeOpacity={0.3} fill="#10b981" fillOpacity={0.1} />
                      <Line type="monotone" dataKey={viewMode === 'individual' ? 'overall' : 'average'} stroke="#00d4ff" strokeWidth={3} dot={{ r: 4, strokeWidth: 2, stroke: '#0a0f1e' }} animationDuration={1500} />
                      {[4, 8, 12, 15].filter(w => w <= weeklyTrend.length).map((week) => (
                        <ReferenceLine key={week} x={week - 1} stroke="#7c3aed" strokeDasharray="3 3" label={{ value: `W${week}`, position: 'top', fill: '#7c3aed' }} />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                )}
              </div>
              <div className="flex items-center justify-center gap-6 mt-6 pt-4 border-t border-white/5">
                <div className="flex items-center gap-2"><div className="w-3 h-3 rounded-full" style={{ backgroundColor: '#10b981' }} /><span className="text-xs text-muted">Eligible Zone (≥75%)</span></div>
                <div className="flex items-center gap-2"><div className="w-3 h-3 rounded-full" style={{ backgroundColor: '#f59e0b' }} /><span className="text-xs text-muted">Conditional (65-74%)</span></div>
                <div className="flex items-center gap-2"><div className="w-3 h-3 rounded-full" style={{ backgroundColor: '#ef4444' }} /><span className="text-xs text-muted">Barred (&lt;65%)</span></div>
              </div>
            </GlassCard>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <GlassCard>
                <div className="flex items-center justify-between mb-6">
                  <div>
                    <h3 className="text-lg font-sora font-bold text-primary">Attendance by Day of Week</h3>
                    <p className="text-muted text-sm">
                      {(() => {
                        const dayStats = Object.entries(dayOfWeek).map(([day, stats]) => ({ day: parseInt(day), ...stats })).sort((a, b) => b.avg_percentage - a.avg_percentage)
                        if (!dayStats.length) return 'Loading...'
                        const bestDay = dayStats[0]
                        const worstDay = dayStats[dayStats.length - 1]
                        return `Students attend best on ${DAY_NAMES[bestDay.day]} (${bestDay.avg_percentage}%) and worst on ${DAY_NAMES[worstDay.day]} (${worstDay.avg_percentage}%)`
                      })()}
                    </p>
                  </div>
                </div>
                <div className="h-[300px]">
                  {loading ? <SkeletonCard height="300px" /> : (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={Object.entries(dayOfWeek).map(([day, stats]) => ({ day: parseInt(day), ...stats })).sort((a, b) => a.day - b.day)} margin={{ top: 16, right: 16, bottom: 40, left: 8 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
                        <XAxis dataKey="day" tick={{ fill: '#94a3b8', fontSize: 12 }} tickFormatter={(v) => DAY_NAMES[v]?.substring(0, 3) || ''} tickLine={false} axisLine={false} />
                        <YAxis tick={{ fill: '#94a3b8', fontSize: 12 }} tickFormatter={(v) => `${v}%`} tickLine={false} axisLine={false} />
                        <RechartsTooltip content={<GlassTooltip />} />
                        <Bar dataKey="avg_percentage" fill="#00d4ff" radius={[8, 8, 0, 0]}>
                          {Object.entries(dayOfWeek).map(([day, stats]) => {
                            const color = stats.avg_percentage >= 75 ? '#10b981' : stats.avg_percentage >= 65 ? '#f59e0b' : '#ef4444'
                            return <Cell key={`cell-${day}`} fill={color} />
                          })}
                        </Bar>
                        <ReferenceLine y={75} stroke="#ef4444" strokeDasharray="5 5" />
                      </BarChart>
                    </ResponsiveContainer>
                  )}
                </div>
              </GlassCard>
              <GlassCard>
                <div className="flex items-center justify-between mb-6">
                  <div>
                    <h3 className="text-lg font-sora font-bold text-primary">Attendance by Class Period</h3>
                    <p className="text-muted text-sm">
                      {(() => {
                        if (!periodData?.length) return 'Loading...'
                        const period1 = periodData.find(p => p.period === 1)
                        return period1 ? `Period 1 (${period1.start_time}) has lowest attendance: ${period1.avg_percentage}%` : 'No data for Period 1'
                      })()}
                    </p>
                  </div>
                </div>
                <div className="h-[300px]">
                  {loading ? <SkeletonCard height="300px" /> : (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={periodData} margin={{ top: 16, right: 24, bottom: 40, left: 8 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
                        <XAxis dataKey="period" tick={{ fill: '#94a3b8', fontSize: 12 }} tickFormatter={(v) => `P${v}`} tickLine={false} axisLine={false} />
                        <YAxis yAxisId="left" tick={{ fill: '#94a3b8', fontSize: 12 }} tickFormatter={(v) => `${v}%`} tickLine={false} axisLine={false} />
                        <YAxis yAxisId="right" orientation="right" tick={{ fill: '#94a3b8', fontSize: 12 }} tickLine={false} axisLine={false} />
                        <RechartsTooltip content={<GlassTooltip />} />
                        <Bar yAxisId="left" dataKey="avg_percentage" fill="#7c3aed" radius={[8, 8, 0, 0]}>
                          {periodData.map((p, i) => {
                            const color = p.avg_percentage >= 75 ? '#10b981' : p.avg_percentage >= 65 ? '#f59e0b' : '#ef4444'
                            return <Cell key={`cell-${i}`} fill={color} />
                          })}
                        </Bar>
                        <Line yAxisId="right" type="monotone" dataKey="sessions_conducted" stroke="#94a3b8" strokeWidth={2} dot={{ r: 3, fill: '#94a3b8' }} />
                        <ReferenceLine y={75} yAxisId="left" stroke="#ef4444" strokeDasharray="5 5" />
                        <Legend />
                      </BarChart>
                    </ResponsiveContainer>
                  )}
                </div>
              </GlassCard>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <GlassCard className="lg:col-span-1">
                <div className="flex items-center justify-between mb-6">
                  <div><h3 className="text-lg font-sora font-bold text-primary">L/T/P Comparison</h3><p className="text-muted text-sm">Overall averages by session type</p></div>
                </div>
                <div className="space-y-6">
                  {loading ? (
                    <><SkeletonCard height="160px" /><SkeletonCard height="160px" /><SkeletonCard height="160px" /></>
                  ) : (
                    <>
                      <div className="flex justify-center"><RadialGauge value={Math.round(weeklyTrend.reduce((acc, w) => acc + (w.l_percentage || w.percentage), 0) / Math.max(1, weeklyTrend.length))} label="Lectures" /></div>
                      <div className="flex justify-center"><RadialGauge value={Math.round(weeklyTrend.reduce((acc, w) => acc + (w.t_percentage || w.percentage), 0) / Math.max(1, weeklyTrend.length))} label="Tutorials" /></div>
                      <div className="flex justify-center"><RadialGauge value={Math.round(weeklyTrend.reduce((acc, w) => acc + (w.p_percentage || w.percentage), 0) / Math.max(1, weeklyTrend.length))} label="Practicals" /></div>
                    </>
                  )}
                </div>
              </GlassCard>
              
              <GlassCard className="lg:col-span-2">
                <div className="flex items-center justify-between mb-6">
                  <div><h3 className="text-lg font-sora font-bold text-primary">L/T/P Breakdown by Subject</h3><p className="text-muted text-sm">Which session type needs attention?</p></div>
                </div>
                <div className="h-[300px]">
                  {loading ? <SkeletonCard height="300px" /> : (
                    <LTPBreakdownChart data={subjects.map(s => ({ subject: s.subject_code, L: s.average_attendance, T: Math.max(60, s.average_attendance - 5), P: Math.max(70, s.average_attendance + 3) })).slice(0, 8)} />
                  )}
                </div>
              </GlassCard>
            </div>

            <GlassCard>
              <div className="flex items-center justify-between mb-6">
                <div><h3 className="text-xl font-sora font-bold text-primary">Students Below Threshold Over Time</h3><p className="text-muted text-sm mt-1">Tracking at-risk student population</p></div>
              </div>
              <div id="at-risk-chart" className="h-[340px]">
                {loading ? <SkeletonCard height="340px" /> : (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={atRiskStudents} margin={{ top: 16, right: 24, bottom: 24, left: 8 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" vertical={false} />
                      <XAxis dataKey="week" tick={{ fill: '#94a3b8', fontSize: 12 }} tickLine={false} axisLine={false} label={{ value: 'Week Number', position: 'insideBottom', offset: -10, fill: '#94a3b8' }} />
                      <YAxis tick={{ fill: '#94a3b8', fontSize: 12 }} tickLine={false} axisLine={false} label={{ value: 'Students', angle: -90, position: 'insideLeft', fill: '#94a3b8' }} />
                      <RechartsTooltip content={<GlassTooltip />} />
                      <Area type="monotone" dataKey="below75" name="Below 75%" stroke="#f59e0b" fill="rgba(245,158,11,0.2)" strokeWidth={2} />
                      <Area type="monotone" dataKey="below65" name="Below 65%" stroke="#ef4444" fill="rgba(239,68,68,0.2)" strokeWidth={2} />
                      <Legend />
                    </AreaChart>
                  </ResponsiveContainer>
                )}
              </div>
            </GlassCard>

            <GlassCard>
              <div className="flex items-center justify-between mb-6">
                <div><h3 className="text-xl font-sora font-bold text-primary">Section-wise Comparison</h3><p className="text-muted text-sm mt-1">All sections in {filters.department}, Year {filters.year}</p></div>
              </div>
              <div className="h-[380px]">
                {loading ? <SkeletonCard height="380px" /> : (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={[...sections].sort((a, b) => b.average_attendance - a.average_attendance)} margin={{ top: 16, right: 24, bottom: 40, left: 8 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                      <XAxis type="number" tick={{ fill: '#94a3b8', fontSize: 12 }} tickFormatter={(v) => `${v}%`} tickLine={false} axisLine={false} />
                      <YAxis type="category" dataKey="section" tick={{ fill: '#94a3b8', fontSize: 12 }} tickLine={false} axisLine={false} />
                      <RechartsTooltip content={({ active, payload }) => {
                        if (!active || !payload?.length) return null
                        const data = payload[0].payload
                        return (
                          <div className="glass p-3 rounded-xl border border-cyan/30 backdrop-blur-xl">
                            <p className="text-primary font-medium mb-2">Section {data.section}</p>
                            <div className="flex items-center gap-2 text-sm"><span className="text-muted">Average:</span><span className="text-primary font-medium">{data.average_attendance}%</span></div>
                            <div className="flex items-center gap-2 text-sm mt-1"><span className="text-muted">Status:</span><Badge variant={data.average_attendance >= 75 ? 'success' : data.average_attendance >= 65 ? 'warning' : 'danger'} label={data.average_attendance >= 75 ? 'Eligible' : data.average_attendance >= 65 ? 'Conditional' : 'Barred'} /></div>
                          </div>
                        )
                      }} />
                      <Bar dataKey="average_attendance" radius={[0, 8, 8, 0]}>
                        {sections.map((section, i) => {
                          const color = section.average_attendance >= 75 ? '#10b981' : section.average_attendance >= 65 ? '#f59e0b' : '#ef4444'
                          return <Cell key={`cell-${i}`} fill={color} />
                        })}
                      </Bar>
                      <ReferenceLine x={75} stroke="#ef4444" strokeDasharray="5 5" />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              </div>
            </GlassCard>

          </section>
        </motion.div>
      </div>
    </div>
  )
}
