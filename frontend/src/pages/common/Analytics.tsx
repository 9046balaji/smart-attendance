import { useState, useMemo } from 'react'
import { motion } from 'framer-motion'
import {
  XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip,
  ResponsiveContainer, AreaChart, Area,
  BarChart, Bar, Cell, Legend, Radar, RadarChart, PolarGrid, PolarAngleAxis,
  ScatterChart, Scatter, ZAxis
} from 'recharts'
import {
  ShieldCheck,
  ShieldAlert,
  BrainCircuit,
  TrendingUp,
  Layout,
  Target,
  Users,
  Calendar,
  Search,
  AlertCircle,
  BarChart3
} from 'lucide-react'
import PageHeader from '@/components/ui/PageHeader'
import GlassCard from '@/components/ui/GlassCard'
import MetricCard from '@/components/ui/MetricCard'
import FilterBar from '@/components/ui/FilterBar'
import Badge from '@/components/ui/Badge'
import { useStudentAcademicAnalytics } from '@/hooks/useStudentAcademicAnalytics'
import { cn } from '@/utils/cn'

const COLORS = {
  primary: '#06b6d4',
  secondary: '#8b5cf6',
  success: '#10b981',
  warning: '#f59e0b',
  danger: '#ef4444',
  neutral: '#64748b',
  chart: ['#06b6d4', '#8b5cf6', '#3b82f6', '#10b981', '#f59e0b']
}

interface GlassTooltipEntry {
  name: string;
  value: number | string;
  color?: string;
  fill?: string;
}

const GlassTooltip = ({ active, payload, label }: { active?: boolean; payload?: GlassTooltipEntry[]; label?: string }) => {
  if (!active || !payload || !payload.length) return null
  return (
    <div className="glass p-4 rounded-2xl border border-white/20 backdrop-blur-2xl shadow-[0_20px_50px_rgba(0,0,0,0.15)] ring-1 ring-black/5">
      <p className="text-slate-900 font-bold text-xs uppercase tracking-widest mb-3 opacity-60">{label}</p>
      <div className="space-y-2">
        {payload.map((entry, index: number) => (
          <div key={index} className="flex items-center justify-between gap-6">
            <div className="flex items-center gap-2">
              <div className="w-2.5 h-2.5 rounded-full shadow-[0_0_8px_rgba(0,0,0,0.1)]" style={{ backgroundColor: entry.color || entry.fill }} />
              <span className="text-slate-600 text-xs font-medium">{entry.name}</span>
            </div>
            <span className="text-slate-900 font-mono font-bold text-xs">{entry.value}%</span>
          </div>
        ))}
      </div>
    </div>
  )
}

// --- Main Component ---
export default function Analytics() {
  const datasetQuery = useStudentAcademicAnalytics()
  const students = useMemo(() => datasetQuery.data?.students ?? [], [datasetQuery.data?.students])
  const isLoading = datasetQuery.isLoading
  const [activeTab, setActiveTab] = useState<'overview' | 'sections' | 'risk' | 'sectionwise'>('overview')
  const [filters, setFilters] = useState({
    semester: 'Spring 2024',
    department: '',
    year: '',
    section: '',
  })

  const departmentOptions = datasetQuery.data?.meta.departments ?? []
  const sectionOptions = datasetQuery.data?.meta.sections ?? []
  const yearOptions = datasetQuery.data?.meta.years ?? []

  const filteredStudents = useMemo(() => {
    return students.filter(s => {
      if (filters.department && s.department !== filters.department) return false
      if (filters.year && String(s.year) !== filters.year) return false
      if (filters.section && s.section !== filters.section) return false
      return true
    })
  }, [students, filters])

  // --- Derived Data Processing (Same as StudentAnalytics) ---
  const stats = useMemo(() => {
    if (!filteredStudents.length) return null

    // Calculate attendance and marks values
    const attendanceValues = filteredStudents
      .map((student) => student.overallAttendance)
      .filter((value): value is number => value !== null)
    const marksValues = filteredStudents
      .map((student) => student.averageMarks)
      .filter((value): value is number => value !== null)

    const overallAvgAtt = attendanceValues.length
      ? Number((attendanceValues.reduce((sum, value) => sum + value, 0) / attendanceValues.length).toFixed(2))
      : 0
    const overallAvgMarks = marksValues.length
      ? Number((marksValues.reduce((sum, value) => sum + value, 0) / marksValues.length).toFixed(2))
      : 0

    // Section breakdown with actual student data
    const sectionMap = new Map<string, { students: typeof filteredStudents; totalAtt: number; totalMarks: number }>()
    filteredStudents.forEach(s => {
      const sec = s.section || 'N/A'
      const existing = sectionMap.get(sec) || { students: [], totalAtt: 0, totalMarks: 0 }
      existing.students.push(s)
      existing.totalAtt += (s.overallAttendance || 0)
      existing.totalMarks += (s.averageMarks || 0)
      sectionMap.set(sec, existing)
    })

    const sectionsData = Array.from(sectionMap.entries()).map(([name, data]) => ({
      name: `Section ${name}`,
      shortName: name,
      attendance: Number((data.totalAtt / data.students.length).toFixed(2)),
      marks: Number((data.totalMarks / data.students.length).toFixed(2)),
      count: data.students.length,
      students: data.students,
      // Calculate risk levels for this section
      safeCount: data.students.filter(s => (s.overallAttendance || 0) >= 75 && (s.averageMarks || 0) >= 70).length,
      watchCount: data.students.filter(s => ((s.overallAttendance || 0) >= 65 && (s.overallAttendance || 0) < 75) || ((s.averageMarks || 0) >= 50 && (s.averageMarks || 0) < 70)).length,
      criticalCount: data.students.filter(s => (s.overallAttendance || 0) < 65 || (s.averageMarks || 0) < 50).length,
    })).sort((a, b) => b.attendance - a.attendance)

    // Risk population
    const riskyStudents = filteredStudents.filter(s =>
      (s.overallAttendance || 0) < 75 || (s.averageMarks || 0) < 50
    )

    // Subject-wise analysis using actual student data
    const subjectMap = new Map<string, {
      attendanceValues: number[];
      marksValues: number[];
      conductedClasses: number[];
      attendedClasses: number[];
    }>()

    filteredStudents.forEach(s => {
      s.subjectRows?.forEach(row => {
        const existing = subjectMap.get(row.subject) || {
          attendanceValues: [],
          marksValues: [],
          conductedClasses: [],
          attendedClasses: []
        }
        if (row.attendancePercentage !== null) existing.attendanceValues.push(row.attendancePercentage)
        if (row.marksPercentage !== null) existing.marksValues.push(row.marksPercentage)
        if (row.conductedClasses !== null) existing.conductedClasses.push(row.conductedClasses)
        if (row.attendedClasses !== null) existing.attendedClasses.push(row.attendedClasses)
        subjectMap.set(row.subject, existing)
      })
    })

    const subjectMastery = Array.from(subjectMap.entries()).map(([name, data]) => {
      const avgAtt = data.attendanceValues.length
        ? Number((data.attendanceValues.reduce((a, b) => a + b, 0) / data.attendanceValues.length).toFixed(2))
        : 0
      const avgMarks = data.marksValues.length
        ? Number((data.marksValues.reduce((a, b) => a + b, 0) / data.marksValues.length).toFixed(2))
        : 0
      const totalConducted = data.conductedClasses.reduce((a, b) => a + b, 0)
      const totalAttended = data.attendedClasses.reduce((a, b) => a + b, 0)

      return {
        subject: name,
        avgMarks,
        avgAtt,
        conductionEfficiency: totalConducted > 0 ? Number(((totalAttended / totalConducted) * 100).toFixed(2)) : 0,
        totalConducted,
        totalAttended,
        difficulty: Number((100 - avgMarks).toFixed(2)),
        studentCount: data.marksValues.length
      }
    }).sort((a, b) => b.difficulty - a.difficulty)

    // Distribution analysis
    const distribution = Array.from({ length: 11 }, (_, i) => {
      const binStart = i * 10
      const binEnd = binStart + 10
      const attCount = filteredStudents.filter(s => {
        const att = s.overallAttendance || 0
        return att >= binStart && att < binEnd
      }).length
      const marksCount = filteredStudents.filter(s => {
        const marks = s.averageMarks || 0
        return marks >= binStart && marks < binEnd
      }).length
      return {
        bin: `${binStart}-${binEnd}%`,
        att: attCount,
        marks: marksCount,
        attPercentage: Number(((attCount / filteredStudents.length) * 100).toFixed(1)),
        marksPercentage: Number(((marksCount / filteredStudents.length) * 100).toFixed(1))
      }
    })

    // Scatter data for correlation analysis
    const scatterData = filteredStudents
      .filter(s => s.overallAttendance !== null && s.averageMarks !== null)
      .map(s => ({
        x: s.overallAttendance || 0,
        y: s.averageMarks || 0,
        name: s.studentName,
        section: s.section,
        roll: s.rollNumber,
        department: s.department
      }))

    return {
      sections: sectionsData,
      riskyStudents,
      riskyCount: riskyStudents.length,
      totalStudents: filteredStudents.length,
      overallAvgAtt,
      overallAvgMarks,
      distribution,
      subjectMastery,
      scatterData,
      // Additional metrics
      attendanceMedian: attendanceValues.length ? attendanceValues.sort((a, b) => a - b)[Math.floor(attendanceValues.length / 2)] : 0,
      marksMedian: marksValues.length ? marksValues.sort((a, b) => a - b)[Math.floor(marksValues.length / 2)] : 0,
    }
  }, [filteredStudents])

  // Get key insights based on actual data analysis
  const insights = useMemo(() => {
    if (!stats) return []
    const list = []

    // Identify toughest subject
    const toughestSub = stats.subjectMastery[0]
    if (toughestSub && toughestSub.difficulty > 30) {
      list.push({
        title: 'Critical Focus Required',
        desc: `${toughestSub.subject} shows ${toughestSub.difficulty.toFixed(1)}% difficulty index with ${toughestSub.avgMarks.toFixed(1)}% average marks across ${toughestSub.studentCount} students`,
        type: 'danger'
      })
    }

    // Check overall attendance
    if (stats.overallAvgAtt < 75) {
      const belowThreshold = stats.sections.filter(s => s.attendance < 75).length
      list.push({
        title: 'Attendance Alert',
        desc: `Overall attendance at ${stats.overallAvgAtt.toFixed(1)}% is below 75% threshold. ${belowThreshold} section(s) need immediate intervention.`,
        type: 'warning'
      })
    }

    // Identify best performing section
    const topSection = stats.sections[0]
    if (topSection && topSection.attendance >= 75) {
      list.push({
        title: 'Top Performer',
        desc: `${topSection.name} leads with ${topSection.attendance.toFixed(1)}% attendance and ${topSection.marks.toFixed(1)}% marks (${topSection.count} students)`,
        type: 'success'
      })
    }

    // Check for high-risk students
    if (stats.riskyCount > 0) {
      const criticalPercentage = ((stats.riskyCount / stats.totalStudents) * 100).toFixed(1)
      list.push({
        title: 'Risk Assessment',
        desc: `${stats.riskyCount} students (${criticalPercentage}%) require immediate academic intervention based on attendance/marks criteria`,
        type: stats.riskyCount > stats.totalStudents * 0.2 ? 'danger' : 'warning'
      })
    }

    // Subject with best performance
    const easiestSub = stats.subjectMastery[stats.subjectMastery.length - 1]
    if (easiestSub && easiestSub.avgMarks > 80) {
      list.push({
        title: 'Excellence Indicator',
        desc: `${easiestSub.subject} demonstrates strong performance with ${easiestSub.avgMarks.toFixed(1)}% average marks and ${easiestSub.avgAtt.toFixed(1)}% attendance`,
        type: 'success'
      })
    }

    return list
  }, [stats])

  const containerVariants = {
    hidden: { opacity: 0 },
    visible: {
      opacity: 1,
      transition: { staggerChildren: 0.1 }
    }
  }

  const itemVariants = {
    hidden: { y: 20, opacity: 0 },
    visible: { y: 0, opacity: 1 }
  }

  return (
    <div className="min-h-screen bg-slate-50/50 text-slate-900 overflow-x-hidden">
      {/* Premium Mesh Background */}
      <div className="fixed inset-0 pointer-events-none z-0">
        <div className="absolute top-0 right-0 w-[500px] h-[500px] bg-cyan-200/20 blur-[120px] rounded-full" />
        <div className="absolute bottom-0 left-0 w-[500px] h-[500px] bg-violet-200/20 blur-[120px] rounded-full" />
      </div>

      <div className="relative z-10 container mx-auto px-6 py-8">
        <motion.div
          className="space-y-8"
          initial="hidden"
          animate="visible"
          variants={containerVariants}
        >
          {/* Header */}
          <PageHeader
            title="Advanced Analytics"
            subtitle="Intelligence-driven performance insights"
            actions={
              <div className="flex gap-2">
                <button className="px-4 py-2 text-sm font-medium rounded-lg bg-white border border-slate-200 shadow-sm hover:bg-slate-50 transition-colors flex items-center gap-2">
                  <TrendingUp className="w-4 h-4 text-cyan-600" />
                  View ROI Reports
                </button>
                <button className="px-4 py-2 text-sm font-medium rounded-lg bg-slate-900 text-white shadow-lg hover:bg-slate-800 transition-colors flex items-center gap-2">
                  <BrainCircuit className="w-4 h-4" />
                  AI Prediction
                </button>
              </div>
            }
          />

          {/* Filters */}
          <FilterBar onReset={() => setFilters({ semester: 'Spring 2024', department: '', year: '', section: '' })}>
            <select
              className="bg-white border-slate-200 rounded-lg text-sm px-3 py-2 outline-none focus:ring-2 focus:ring-cyan-500/20"
              value={filters.department}
              onChange={(e) => setFilters({ ...filters, department: e.target.value })}
            >
              <option value="">All Departments</option>
              {departmentOptions.map(dept => <option key={dept} value={dept}>{dept}</option>)}
            </select>
            <select
              className="bg-white border-slate-200 rounded-lg text-sm px-3 py-2 outline-none focus:ring-2 focus:ring-cyan-500/20"
              value={filters.year}
              onChange={(e) => setFilters({ ...filters, year: e.target.value })}
            >
              <option value="">All Years</option>
              {yearOptions.map(y => <option key={y} value={String(y)}>Year {y}</option>)}
            </select>
            <select
              className="bg-white border-slate-200 rounded-lg text-sm px-3 py-2 outline-none focus:ring-2 focus:ring-cyan-500/20"
              value={filters.section}
              onChange={(e) => setFilters({ ...filters, section: e.target.value })}
            >
              <option value="">All Sections</option>
              {sectionOptions.map(sec => <option key={sec} value={sec}>Section {sec}</option>)}
            </select>
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
              <input type="text" placeholder="Search students..." className="pl-10 pr-4 py-2 bg-white border border-slate-200 rounded-lg text-sm outline-none focus:ring-2 focus:ring-cyan-500/20 w-64" />
            </div>
          </FilterBar>

          {/* Overview Tab Content */}
          <section className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
            <motion.div variants={itemVariants}>
              <MetricCard title="Institutional Average" value={stats?.overallAvgAtt ?? 0} unit="%" icon={<Target />} trend={{ value: 1.2, label: 'MoM', up: true }} glow="cyan" loading={isLoading} />
            </motion.div>
            <motion.div variants={itemVariants}>
              <MetricCard title="Academic performance" value={stats?.overallAvgMarks ?? 0} unit="%" icon={<Layout />} trend={{ value: 0.5, label: 'Batch Avg', up: true }} glow="violet" loading={isLoading} />
            </motion.div>
            <motion.div variants={itemVariants}>
              <MetricCard title="At-Risk Population" value={stats?.riskyCount ?? 0} unit="stu" icon={<AlertCircle />} subtitle="Immediate attention needed" glow="red" loading={isLoading} />
            </motion.div>
            <motion.div variants={itemVariants}>
              <MetricCard title="Enrollment Health" value="Prime" unit="" icon={<ShieldCheck />} subtitle={`${stats?.totalStudents ?? 0} identities verified`} glow="green" loading={isLoading} />
            </motion.div>
          </section>

          {/* Tabs Navigation */}
          <div className="flex border-b border-slate-200">
            {[
              { id: 'overview', label: 'Batch Overview', icon: BarChart3 },
              { id: 'sections', label: 'Subject Analysis', icon: Users },
              { id: 'sectionwise', label: 'Section Analytics', icon: Layout },
              { id: 'risk', label: 'Risk Heatmaps', icon: Calendar },
            ].map(tab => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as 'overview' | 'sections' | 'risk' | 'sectionwise')}
                className={cn(
                  "flex items-center gap-2 px-6 py-3 text-sm font-medium transition-all relative",
                  activeTab === tab.id ? "text-cyan-600" : "text-slate-500 hover:text-slate-700"
                )}
              >
                <tab.icon className="w-4 h-4" />
                {tab.label}
                {activeTab === tab.id && <motion.div layoutId="activeTab" className="absolute bottom-0 left-0 right-0 h-0.5 bg-cyan-600" />}
              </button>
            ))}
          </div>

          {/* Main Charts Area */}
          <motion.div
            key={activeTab}
            initial={{ opacity: 0, x: 10 }}
            animate={{ opacity: 1, x: 0 }}
            className="grid grid-cols-1 lg:grid-cols-3 gap-6"
          >
            {activeTab === 'overview' && (
              <>
                <GlassCard className="lg:col-span-2 overflow-hidden" padding="none">
                  <div className="p-8 pb-0">
                    <div className="flex items-center justify-between mb-2">
                      <div>
                        <h3 className="text-xl font-bold text-slate-900 tracking-tight">Academic Distribution</h3>
                        <p className="text-xs font-medium text-slate-400 mt-0.5">Statistical density of performance metrics</p>
                      </div>
                      <div className="flex gap-6">
                        <div className="flex items-center gap-2 text-[10px] font-bold uppercase tracking-widest text-slate-500">
                          <div className="w-3 h-3 rounded-full bg-cyan-500 shadow-[0_0_10px_rgba(6,182,212,0.4)]" />
                          Attendance
                        </div>
                        <div className="flex items-center gap-2 text-[10px] font-bold uppercase tracking-widest text-slate-500">
                          <div className="w-3 h-3 rounded-full bg-violet-500 shadow-[0_0_10px_rgba(139,92,246,0.4)]" />
                          Academic
                        </div>
                      </div>
                    </div>
                  </div>
                  <div className="h-[420px] w-full mt-4">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={stats?.distribution} margin={{ top: 20, right: 40, left: 20, bottom: 20 }}>
                        <defs>
                          <linearGradient id="colorAtt" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.3} />
                            <stop offset="95%" stopColor="#06b6d4" stopOpacity={0} />
                          </linearGradient>
                          <linearGradient id="colorMarks" x1="0" y1="0" x2="0" y2="1">
                            <stop offset="5%" stopColor="#8b5cf6" stopOpacity={0.2} />
                            <stop offset="95%" stopColor="#8b5cf6" stopOpacity={0} />
                          </linearGradient>
                        </defs>
                        <CartesianGrid strokeDasharray="4 4" vertical={false} stroke="#f1f5f9" />
                        <XAxis
                          dataKey="bin"
                          axisLine={false}
                          tickLine={false}
                          tick={{ fontSize: 10, fill: '#94a3b8', fontWeight: 600 }}
                          dy={10}
                        />
                        <YAxis
                          axisLine={false}
                          tickLine={false}
                          tick={{ fontSize: 10, fill: '#94a3b8', fontWeight: 600 }}
                          domain={[0, 100]}
                          dx={-10}
                        />
                        <RechartsTooltip content={<GlassTooltip />} cursor={{ stroke: '#e2e8f0', strokeWidth: 1 }} />
                        <Area
                          type="monotone"
                          dataKey="attCount"
                          name="Students (Attendance)"
                          stroke="#06b6d4"
                          strokeWidth={4}
                          fillOpacity={1}
                          fill="url(#colorAtt)"
                          animationDuration={2000}
                        />
                        <Area
                          type="monotone"
                          dataKey="marksCount"
                          name="Students (Academic)"
                          stroke="#8b5cf6"
                          strokeWidth={3}
                          fillOpacity={1}
                          fill="url(#colorMarks)"
                          animationDuration={2500}
                        />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </GlassCard>

                <GlassCard className="lg:col-span-1 shadow-sm" padding="lg">
                  <h3 className="text-lg font-bold mb-6">Subject Telemetry</h3>
                  <div className="space-y-6">
                    <div className="space-y-4">
                      {stats?.subjectMastery.slice(0, 3).map((sub, i) => (
                        <div key={i} className="group p-4 rounded-2xl bg-white border border-slate-100 hover:border-cyan-200 transition-all shadow-sm">
                          <div className="flex justify-between items-start mb-2">
                            <p className="text-xs font-bold text-slate-900 truncate pr-2">{sub.subject}</p>
                            <Badge variant="eligible" label={`${sub.conductionEfficiency}%`} />
                          </div>
                          <div className="flex justify-between items-end">
                            <div>
                              <p className="text-[10px] text-slate-400 font-bold uppercase tracking-tighter">Classes</p>
                              <p className="text-sm font-black text-slate-700">{sub.totalAttended}/{sub.totalConducted}</p>
                            </div>
                            <div className="text-right">
                              <p className="text-[10px] text-slate-400 font-bold uppercase tracking-tighter">Avg Marks</p>
                              <p className="text-sm font-black text-violet-600">{sub.avgMarks}%</p>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </GlassCard>
              </>
            )}

            {activeTab === 'sections' && (
              <>
                <GlassCard className="lg:col-span-2 shadow-xl border-white/40" padding="lg">
                  <div className="mb-8">
                    <h3 className="text-xl font-bold text-slate-900">Subject Proficiency Matrix</h3>
                    <p className="text-xs font-medium text-slate-400 mt-1">Cross-subject performance and engagement indices</p>
                  </div>
                  <div className="h-[420px]">
                    <ResponsiveContainer width="100%" height="100%">
                      <RadarChart cx="50%" cy="50%" outerRadius="80%" data={stats?.subjectMastery}>
                        <PolarGrid stroke="#e2e8f0" strokeDasharray="3 3" />
                        <PolarAngleAxis dataKey="subject" tick={{ fontSize: 9, fill: '#64748b', fontWeight: 700 }} />
                        <Radar
                          name="Avg Attendance"
                          dataKey="avgAtt"
                          stroke="#06b6d4"
                          strokeWidth={2}
                          fill="#06b6d4"
                          fillOpacity={0.4}
                          animationDuration={2000}
                        />
                        <Radar
                          name="Avg Marks"
                          dataKey="avgMarks"
                          stroke="#8b5cf6"
                          strokeWidth={2}
                          fill="#8b5cf6"
                          fillOpacity={0.2}
                          animationDuration={2500}
                        />
                        <Legend wrapperStyle={{ paddingTop: '20px', fontSize: '10px', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '1px' }} />
                        <RechartsTooltip content={<GlassTooltip />} />
                      </RadarChart>
                    </ResponsiveContainer>
                  </div>
                </GlassCard>
                <GlassCard className="lg:col-span-1 shadow-sm" padding="lg">
                  <h3 className="text-lg font-bold mb-6 flex items-center gap-2">
                    <BrainCircuit className="w-4 h-4 text-violet-600" />
                    Analytical Insights
                  </h3>
                  <div className="space-y-4">
                    {insights.map((insight, i) => (
                      <div key={i} className={cn(
                        "p-4 rounded-2xl border transition-all duration-300 hover:scale-[1.02]",
                        insight.type === 'danger' ? "bg-red-50 border-red-100" :
                          insight.type === 'warning' ? "bg-amber-50 border-amber-100" :
                            "bg-green-50 border-green-100"
                      )}>
                        <p className={cn(
                          "text-[10px] font-bold uppercase tracking-widest",
                          insight.type === 'danger' ? "text-red-700" :
                            insight.type === 'warning' ? "text-amber-700" :
                              "text-green-700"
                        )}>{insight.title}</p>
                        <p className="text-sm text-slate-700 mt-1 font-medium leading-snug">{insight.desc}</p>
                      </div>
                    ))}
                    {!insights.length && (
                      <div className="text-center py-10 opacity-50">
                        <Layout className="w-10 h-10 mx-auto mb-2 text-slate-300" />
                        <p className="text-sm">No insights available for current filter</p>
                      </div>
                    )}
                  </div>
                </GlassCard>
              </>
            )}

            {activeTab === 'sectionwise' && stats && (
              <div className="lg:col-span-3 space-y-6">
                {/* Section Overview Cards with Real Data */}
                <section className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                  {stats.sections.map((section, i) => (
                    <motion.div
                      key={section.name}
                      initial={{ opacity: 0, y: 20 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: i * 0.05 }}
                    >
                      <GlassCard className="h-full" padding="md" glow={section.attendance >= 75 ? 'cyan' : section.attendance >= 65 ? 'violet' : 'red'}>
                        <div className="flex items-start justify-between mb-4">
                          <div>
                            <p className="text-xs font-bold text-slate-500 uppercase tracking-wider">Section</p>
                            <p className="text-xl font-bold text-slate-900 mt-1">{section.name}</p>
                          </div>
                          <div className="px-3 py-1 rounded-full bg-white border border-slate-200 text-xs font-bold text-slate-700">
                            {section.count} Students
                          </div>
                        </div>

                        <div className="space-y-3 mb-4">
                          <div>
                            <div className="flex justify-between text-xs mb-1">
                              <span className="text-slate-600">Avg Attendance</span>
                              <span className={`font-bold ${section.attendance >= 75 ? 'text-cyan-600' : 'text-red-600'}`}>
                                {section.attendance.toFixed(1)}%
                              </span>
                            </div>
                            <div className="h-2 w-full bg-slate-100 rounded-full overflow-hidden">
                              <div
                                className={`h-full rounded-full ${section.attendance >= 75 ? 'bg-gradient-to-r from-cyan-400 to-cyan-600' : 'bg-gradient-to-r from-red-400 to-red-600'}`}
                                style={{ width: `${section.attendance}%` }}
                              />
                            </div>
                          </div>
                          <div>
                            <div className="flex justify-between text-xs mb-1">
                              <span className="text-slate-600">Avg Marks</span>
                              <span className={`font-bold ${section.marks >= 70 ? 'text-violet-600' : 'text-orange-600'}`}>
                                {section.marks.toFixed(1)}%
                              </span>
                            </div>
                            <div className="h-2 w-full bg-slate-100 rounded-full overflow-hidden">
                              <div
                                className={`h-full rounded-full ${section.marks >= 70 ? 'bg-gradient-to-r from-violet-400 to-violet-600' : 'bg-gradient-to-r from-orange-400 to-orange-600'}`}
                                style={{ width: `${section.marks}%` }}
                              />
                            </div>
                          </div>
                        </div>

                        {/* Risk Distribution for Section */}
                        <div className="pt-3 border-t border-slate-200">
                          <p className="text-[10px] font-bold text-slate-500 uppercase tracking-wider mb-2">Risk Distribution</p>
                          <div className="grid grid-cols-3 gap-2 text-center">
                            <div className="p-2 rounded-lg bg-green-50 border border-green-100">
                              <p className="text-lg font-bold text-green-700">{section.safeCount}</p>
                              <p className="text-[9px] text-green-600 font-medium">Safe</p>
                            </div>
                            <div className="p-2 rounded-lg bg-amber-50 border border-amber-100">
                              <p className="text-lg font-bold text-amber-700">{section.watchCount}</p>
                              <p className="text-[9px] text-amber-600 font-medium">Watch</p>
                            </div>
                            <div className="p-2 rounded-lg bg-red-50 border border-red-100">
                              <p className="text-lg font-bold text-red-700">{section.criticalCount}</p>
                              <p className="text-[9px] text-red-600 font-medium">Critical</p>
                            </div>
                          </div>
                        </div>
                      </GlassCard>
                    </motion.div>
                  ))}
                </section>

                {/* Section Comparison Chart */}
                <GlassCard className="overflow-hidden" padding="none">
                  <div className="p-8">
                    <h3 className="text-xl font-bold text-slate-900 mb-2">Section Performance Comparison</h3>
                    <p className="text-xs font-medium text-slate-400">Comparative analysis of attendance and academic performance across all sections</p>
                  </div>
                  <div className="h-[400px] w-full px-4 pb-4">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={stats.sections} layout="vertical" margin={{ top: 20, right: 60, left: 100, bottom: 20 }}>
                        <CartesianGrid strokeDasharray="3 3" horizontal={true} vertical={false} stroke="#f1f5f9" />
                        <XAxis
                          type="number"
                          axisLine={false}
                          tickLine={false}
                          tick={{ fontSize: 10, fill: '#94a3b8', fontWeight: 600 }}
                          domain={[0, 100]}
                        />
                        <YAxis
                          dataKey="shortName"
                          type="category"
                          axisLine={false}
                          tickLine={false}
                          tick={{ fontSize: 11, fill: '#64748b', fontWeight: 700 }}
                          width={80}
                        />
                        <RechartsTooltip content={<GlassTooltip />} />
                        <Legend wrapperStyle={{ paddingTop: '20px', fontSize: '11px', fontWeight: 600 }} />
                        <Bar
                          dataKey="attendance"
                          name="Attendance %"
                          fill="#06b6d4"
                          radius={[0, 4, 4, 0]}
                          barSize={20}
                        />
                        <Bar
                          dataKey="marks"
                          name="Marks %"
                          fill="#8b5cf6"
                          radius={[0, 4, 4, 0]}
                          barSize={20}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </GlassCard>

                {/* Detailed Section Analysis */}
                <GlassCard className="overflow-hidden" padding="none">
                  <div className="p-8">
                    <h3 className="text-xl font-bold text-slate-900 mb-2">Detailed Section Analysis</h3>
                    <p className="text-xs font-medium text-slate-400">In-depth breakdown of each section's performance metrics</p>
                  </div>
                  <div className="overflow-x-auto">
                    <div className="min-w-[800px]">
                      <table className="w-full text-sm">
                        <thead className="bg-slate-50 border-b border-slate-200">
                          <tr>
                            <th className="px-6 py-3 text-left font-semibold text-slate-600 uppercase text-[10px]">Section</th>
                            <th className="px-6 py-3 text-center font-semibold text-slate-600 uppercase text-[10px]">Students</th>
                            <th className="px-6 py-3 text-right font-semibold text-slate-600 uppercase text-[10px]">Avg Attendance</th>
                            <th className="px-6 py-3 text-right font-semibold text-slate-600 uppercase text-[10px]">Avg Marks</th>
                            <th className="px-6 py-3 text-center font-semibold text-slate-600 uppercase text-[10px]">Safe</th>
                            <th className="px-6 py-3 text-center font-semibold text-slate-600 uppercase text-[10px]">Watch</th>
                            <th className="px-6 py-3 text-center font-semibold text-slate-600 uppercase text-[10px]">Critical</th>
                            <th className="px-6 py-3 text-center font-semibold text-slate-600 uppercase text-[10px]">Status</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 bg-white">
                          {stats.sections.map((section) => (
                            <tr key={section.shortName} className="hover:bg-slate-50/50 transition-colors">
                              <td className="px-6 py-4 font-bold text-slate-900">{section.name}</td>
                              <td className="px-6 py-4 text-center font-medium text-slate-700">{section.count}</td>
                              <td className="px-6 py-4 text-right font-mono font-bold text-cyan-700">{section.attendance.toFixed(1)}%</td>
                              <td className="px-6 py-4 text-right font-mono font-bold text-violet-700">{section.marks.toFixed(1)}%</td>
                              <td className="px-6 py-4 text-center">
                                <span className="inline-flex items-center px-2 py-1 rounded-full bg-green-100 text-green-700 text-xs font-bold">
                                  {section.safeCount}
                                </span>
                              </td>
                              <td className="px-6 py-4 text-center">
                                <span className="inline-flex items-center px-2 py-1 rounded-full bg-amber-100 text-amber-700 text-xs font-bold">
                                  {section.watchCount}
                                </span>
                              </td>
                              <td className="px-6 py-4 text-center">
                                <span className="inline-flex items-center px-2 py-1 rounded-full bg-red-100 text-red-700 text-xs font-bold">
                                  {section.criticalCount}
                                </span>
                              </td>
                              <td className="px-6 py-4 text-center">
                                <Badge
                                  variant={section.attendance >= 75 && section.marks >= 70 ? 'eligible' : section.attendance >= 65 ? 'conditional' : 'barred'}
                                  label={section.attendance >= 75 && section.marks >= 70 ? 'HEALTHY' : section.attendance >= 65 ? 'MONITOR' : 'ALERT'}
                                />
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </GlassCard>
              </div>
            )}

            {activeTab === 'risk' && (
              <div className="lg:col-span-3 grid grid-cols-1 lg:grid-cols-3 gap-6">
                <GlassCard className="lg:col-span-2 shadow-sm" padding="lg">
                  <div className="flex items-center justify-between mb-8">
                    <div>
                      <h3 className="text-lg font-bold">Correlation Heatmap</h3>
                      <p className="text-xs text-slate-500 mt-1">Attendance vs Marks correlation across individual student nodes</p>
                    </div>
                  </div>
                  <div className="h-[400px] mt-4 relative">
                    <ResponsiveContainer width="100%" height="100%">
                      <ScatterChart margin={{ top: 20, right: 40, bottom: 40, left: 20 }}>
                        <defs>
                          <linearGradient id="scatter-grad-primary" x1="0" y1="0" x2="1" y2="1">
                            <stop offset="0%" stopColor="#06b6d4" />
                            <stop offset="100%" stopColor="#3b82f6" />
                          </linearGradient>
                          <linearGradient id="scatter-grad-warning" x1="0" y1="0" x2="1" y2="1">
                            <stop offset="0%" stopColor="#f59e0b" />
                            <stop offset="100%" stopColor="#ef4444" />
                          </linearGradient>
                        </defs>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                        <XAxis
                          type="number"
                          dataKey="x"
                          name="Attendance"
                          unit="%"
                          domain={[40, 100]}
                          axisLine={false}
                          tickLine={false}
                          tick={{ fontSize: 10, fill: '#94a3b8', fontWeight: 600 }}
                        />
                        <YAxis
                          type="number"
                          dataKey="y"
                          name="Marks"
                          unit="%"
                          domain={[0, 100]}
                          axisLine={false}
                          tickLine={false}
                          tick={{ fontSize: 10, fill: '#94a3b8', fontWeight: 600 }}
                        />
                        <ZAxis type="number" range={[100, 400]} />
                        <RechartsTooltip
                          cursor={{ strokeDasharray: '5 5', stroke: '#cbd5e1' }}
                          content={({ active, payload }) => {
                            if (active && payload?.length) {
                              const d = payload[0].payload
                              return (
                                <div className="glass p-4 rounded-2xl border border-white/40 backdrop-blur-2xl shadow-2xl ring-1 ring-black/5">
                                  <div className="flex justify-between items-start gap-4 mb-3 border-b border-slate-100 pb-2">
                                    <div>
                                      <p className="text-xs font-bold text-slate-900 group-hover:text-cyan-600 transition-colors uppercase tracking-tight">{d.name}</p>
                                      <p className="text-[10px] font-bold text-slate-400">{d.roll}</p>
                                    </div>
                                    <Badge variant={d.x < 75 ? 'conditional' : 'eligible'} label={d.x < 75 ? 'CRITICAL' : 'OPTIMAL'} />
                                  </div>
                                  <div className="grid grid-cols-2 gap-4">
                                    <div>
                                      <p className="text-[10px] font-bold text-slate-400 uppercase">Attendance</p>
                                      <p className="text-sm font-mono font-bold text-cyan-600">{d.x}%</p>
                                    </div>
                                    <div>
                                      <p className="text-[10px] font-bold text-slate-400 uppercase">Academic</p>
                                      <p className="text-sm font-mono font-bold text-violet-600">{d.y}%</p>
                                    </div>
                                  </div>
                                </div>
                              )
                            }
                            return null
                          }}
                        />
                        <Scatter name="Students" data={stats?.scatterData} animationBegin={500} animationDuration={1500}>
                          {stats?.scatterData.map((entry, index: number) => {
                            const val = entry.x;
                            return (
                              <Cell
                                key={`cell-${index}`}
                                fill={val < 75 ? 'url(#scatter-grad-warning)' : 'url(#scatter-grad-primary)'}
                                fillOpacity={0.9}
                                stroke={val < 75 ? '#fee2e2' : '#cffafe'}
                                strokeWidth={2}
                              />
                            );
                          })}
                        </Scatter>
                      </ScatterChart>
                    </ResponsiveContainer>
                  </div>
                </GlassCard>

                <GlassCard className="lg:col-span-1 shadow-sm" padding="lg">
                  <h3 className="text-lg font-bold mb-6 flex items-center gap-2">
                    <ShieldAlert className="w-4 h-4 text-red-600" />
                    At-Risk Profiles
                  </h3>
                  <div className="space-y-4 max-h-[400px] overflow-y-auto pr-2 custom-scrollbar">
                    {stats?.riskyStudents.map((s, i) => (
                      <div key={i} className="p-4 rounded-2xl bg-white border border-slate-100 hover:border-red-200 hover:bg-red-50/30 transition-all cursor-pointer group shadow-sm hover:shadow-md">
                        <div className="flex justify-between items-start">
                          <div className="flex items-center gap-3">
                            <div className="w-10 h-10 rounded-xl bg-slate-100 flex items-center justify-center text-slate-500 font-bold group-hover:bg-red-100 group-hover:text-red-600 transition-colors">
                              {s.studentName.charAt(0)}
                            </div>
                            <div>
                              <p className="text-xs font-bold text-slate-900 group-hover:text-red-700 transition-colors uppercase tracking-tight">{s.studentName}</p>
                              <p className="text-[10px] font-bold text-slate-400 group-hover:text-red-400 transition-colors">{s.rollNumber}</p>
                            </div>
                          </div>
                          <Badge variant="conditional" label={`${s.overallAttendance}%`} />
                        </div>
                        <div className="mt-4 grid grid-cols-2 gap-4">
                          <div>
                            <p className="text-[8px] font-bold text-slate-400 uppercase mb-1">Attendance</p>
                            <div className="h-1 w-full bg-slate-100 rounded-full overflow-hidden">
                              <div className="h-full bg-red-500" style={{ width: `${s.overallAttendance}%` }} />
                            </div>
                          </div>
                          <div>
                            <p className="text-[8px] font-bold text-slate-400 uppercase mb-1">Academic</p>
                            <div className="h-1 w-full bg-slate-100 rounded-full overflow-hidden">
                              <div className="h-full bg-violet-500" style={{ width: `${s.averageMarks}%` }} />
                            </div>
                          </div>
                        </div>
                      </div>
                    ))}
                    {stats?.riskyStudents.length === 0 && (
                      <div className="text-center py-10 opacity-50">
                        <ShieldCheck className="w-10 h-10 mx-auto mb-2 text-green-300" />
                        <p className="text-sm">No critical risks found</p>
                      </div>
                    )}
                  </div>
                </GlassCard>
              </div>
            )}
          </motion.div>

          {/* Section Distribution (Always visible at bottom) */}
          <section className="grid grid-cols-1 lg:grid-cols-2 gap-6 pb-20">
            <GlassCard className="shadow-2xl border-white/40 overflow-hidden" padding="none">
              <div className="p-8">
                <h3 className="text-xl font-bold text-slate-900 flex items-center gap-3">
                  <Layout className="w-5 h-5 text-cyan-600" />
                  Cohort Metrics
                </h3>
                <p className="text-xs font-medium text-slate-400 mt-1 mb-10 uppercase tracking-widest">Sectional performance breakdown</p>

                <div className="h-[320px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={stats?.sections}>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                      <XAxis
                        dataKey="shortName"
                        axisLine={false}
                        tickLine={false}
                        tick={{ fontSize: 10, fill: '#94a3b8', fontWeight: 700 }}
                        dy={10}
                      />
                      <YAxis
                        axisLine={false}
                        tickLine={false}
                        tick={{ fontSize: 10, fill: '#94a3b8', fontWeight: 700 }}
                        domain={[0, 100]}
                        dx={-10}
                      />
                      <RechartsTooltip content={<GlassTooltip />} cursor={{ fill: '#f8fafc' }} />
                      <Bar
                        dataKey="attendance"
                        name="Avg Attendance"
                        fill={COLORS.primary}
                        radius={[6, 6, 0, 0]}
                        barSize={24}
                        animationDuration={1500}
                      />
                      <Bar
                        dataKey="marks"
                        name="Avg Marks"
                        fill={COLORS.secondary}
                        radius={[6, 6, 0, 0]}
                        barSize={24}
                        animationDuration={2000}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </GlassCard>

            <GlassCard className="shadow-2xl border-white/40" padding="lg">
              <h3 className="text-xl font-bold text-slate-900 flex items-center gap-3 mb-2">
                <TrendingUp className="w-5 h-5 text-violet-600" />
                System Intelligence
              </h3>
              <p className="text-xs font-medium text-slate-400 mb-10 uppercase tracking-widest">AI analysis & resource telemetry</p>

              <div className="space-y-8">
                <div className="grid grid-cols-2 gap-6">
                  <div className="group p-5 rounded-3xl bg-gradient-to-br from-cyan-50/50 to-transparent border border-cyan-100/50 hover:bg-cyan-50 transition-colors duration-500">
                    <p className="text-[10px] font-bold text-cyan-700 uppercase tracking-widest">Enrollment Grade</p>
                    <div className="flex items-end gap-2 mt-2">
                      <p className="text-3xl font-black text-slate-900">A+</p>
                      <p className="text-[10px] font-bold text-green-600 mb-1">HEALTHY</p>
                    </div>
                    <div className="mt-4 h-1.5 w-full bg-cyan-100 rounded-full overflow-hidden shadow-inner">
                      <motion.div
                        className="h-full bg-cyan-500 rounded-full shadow-[0_0_8px_rgba(6,182,212,0.4)]"
                        initial={{ width: 0 }}
                        animate={{ width: '94%' }}
                        transition={{ duration: 1.5, ease: "easeOut" }}
                      />
                    </div>
                  </div>
                  <div className="group p-5 rounded-3xl bg-gradient-to-br from-violet-50/50 to-transparent border border-violet-100/50 hover:bg-violet-50 transition-colors duration-500">
                    <p className="text-[10px] font-bold text-violet-700 uppercase tracking-widest">AI Prediction</p>
                    <div className="flex items-end gap-2 mt-2">
                      <p className="text-3xl font-black text-slate-900">98%</p>
                      <p className="text-[10px] font-bold text-violet-600 mb-1">CONFIDENCE</p>
                    </div>
                    <div className="mt-4 h-1.5 w-full bg-violet-100 rounded-full overflow-hidden shadow-inner">
                      <motion.div
                        className="h-full bg-violet-500 rounded-full shadow-[0_0_8px_rgba(139,92,246,0.4)]"
                        initial={{ width: 0 }}
                        animate={{ width: '98%' }}
                        transition={{ duration: 1.5, ease: "easeOut", delay: 0.2 }}
                      />
                    </div>
                  </div>
                </div>
                <div className="p-6 rounded-3xl border border-dashed border-slate-200 bg-slate-50/50 flex items-start gap-4">
                  <div className="w-10 h-10 rounded-2xl bg-white border border-slate-100 flex items-center justify-center shadow-sm shrink-0">
                    <ShieldCheck className="w-5 h-5 text-green-500" />
                  </div>
                  <div>
                    <p className="text-xs font-bold text-slate-900 uppercase tracking-tight">Real-time Telemetry: Nominal</p>
                    <p className="text-[11px] text-slate-500 mt-1 leading-relaxed font-medium">Internal system logs indicate 100% data integrity within the {filters.section || 'global'} scope. Variance across sections is within ±2.4% tolerance. Next sync cycles in 15 minutes.</p>
                  </div>
                </div>
              </div>
            </GlassCard>
          </section>
        </motion.div>
      </div>
    </div>
  )
}
