import { useState, useMemo } from 'react'
import { motion } from 'framer-motion'
import {
  XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip,
  ResponsiveContainer, AreaChart, Area,
  Legend, Radar, RadarChart, PolarGrid, PolarAngleAxis
} from 'recharts'
import {
  ShieldCheck,
  BrainCircuit,
  TrendingUp,
  Layout,
  Target,
  Users,
  Calendar,
  AlertCircle,
  BarChart3
} from 'lucide-react'
import PageHeader from '@/components/ui/PageHeader'
import GlassCard from '@/components/ui/GlassCard'
import MetricCard from '@/components/ui/MetricCard'
import FilterBar from '@/components/ui/FilterBar'
import Badge from '@/components/ui/Badge'
import { useStudentAcademicAnalytics } from '@/hooks/useStudentAcademicAnalytics'
import { toSafeNumber } from '@/utils/number'
import { cn } from '@/utils/cn'

interface GlassTooltipEntry {
  name: string;
  value: number | string;
  color?: string;
  fill?: string;
}

const GlassTooltip = ({ active, payload, label }: { active?: boolean; payload?: GlassTooltipEntry[]; label?: string }) => {
  if (!active || !payload || !payload.length) return null
  return (
    <div className="p-4 rounded-2xl border border-slate-200 dark:border-white/10 bg-white/95 dark:bg-slate-900/95 backdrop-blur-xl shadow-2xl font-mono text-xs text-slate-900 dark:text-white">
      <p className="font-bold text-[10px] uppercase tracking-widest mb-3 opacity-60">{label}</p>
      <div className="space-y-2">
        {payload.map((entry, index: number) => (
          <div key={index} className="flex items-center justify-between gap-6">
            <div className="flex items-center gap-2">
              <div className="w-2.5 h-2.5 rounded-full shadow-xs" style={{ backgroundColor: entry.color || entry.fill }} />
              <span className="text-slate-600 dark:text-slate-300 font-medium">{entry.name}</span>
            </div>
            <span className="font-bold">{entry.value}%</span>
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

  // --- Derived Data Processing ---
  const stats = useMemo(() => {
    if (!filteredStudents.length) return null

    // Calculate attendance and marks values
    const attendanceValues = filteredStudents
      .map((student) => toSafeNumber(student.overallAttendance))
      .filter((value): value is number => value > 0)
    const marksValues = filteredStudents
      .map((student) => toSafeNumber(student.averageMarks))
      .filter((value): value is number => value > 0)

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
      existing.totalAtt += toSafeNumber(s.overallAttendance)
      existing.totalMarks += toSafeNumber(s.averageMarks)
      sectionMap.set(sec, existing)
    })

    const sectionsData = Array.from(sectionMap.entries()).map(([name, data]) => ({
      name: `Section ${name}`,
      shortName: name,
      attendance: Number((data.totalAtt / data.students.length).toFixed(2)),
      marks: Number((data.totalMarks / data.students.length).toFixed(2)),
      count: data.students.length,
      students: data.students,
      safeCount: data.students.filter(s => toSafeNumber(s.overallAttendance) >= 75 && toSafeNumber(s.averageMarks) >= 70).length,
      watchCount: data.students.filter(s => (toSafeNumber(s.overallAttendance) >= 65 && toSafeNumber(s.overallAttendance) < 75) || (toSafeNumber(s.averageMarks) >= 50 && toSafeNumber(s.averageMarks) < 70)).length,
      criticalCount: data.students.filter(s => toSafeNumber(s.overallAttendance) < 65 || toSafeNumber(s.averageMarks) < 50).length,
    })).sort((a, b) => b.attendance - a.attendance)

    // Risk population
    const riskyStudents = filteredStudents.filter(s =>
      toSafeNumber(s.overallAttendance) < 75 || toSafeNumber(s.averageMarks) < 50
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
        if (row.attendancePercentage !== null) existing.attendanceValues.push(toSafeNumber(row.attendancePercentage))
        if (row.marksPercentage !== null) existing.marksValues.push(toSafeNumber(row.marksPercentage))
        if (row.conductedClasses !== null) existing.conductedClasses.push(toSafeNumber(row.conductedClasses))
        if (row.attendedClasses !== null) existing.attendedClasses.push(toSafeNumber(row.attendedClasses))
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
        const att = toSafeNumber(s.overallAttendance)
        return att >= binStart && att < binEnd
      }).length
      const marksCount = filteredStudents.filter(s => {
        const marks = toSafeNumber(s.averageMarks)
        return marks >= binStart && marks < binEnd
      }).length
      return {
        bin: `${binStart}-${binEnd}%`,
        attCount,
        marksCount,
        attPercentage: Number(((attCount / filteredStudents.length) * 100).toFixed(1)),
        marksPercentage: Number(((marksCount / filteredStudents.length) * 100).toFixed(1))
      }
    })

    // Scatter data for correlation analysis
    const scatterData = filteredStudents
      .filter(s => s.overallAttendance !== null && s.averageMarks !== null)
      .map(s => ({
        x: toSafeNumber(s.overallAttendance),
        y: toSafeNumber(s.averageMarks),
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
      attendanceMedian: attendanceValues.length ? attendanceValues.sort((a, b) => a - b)[Math.floor(attendanceValues.length / 2)] : 0,
      marksMedian: marksValues.length ? marksValues.sort((a, b) => a - b)[Math.floor(marksValues.length / 2)] : 0,
    }
  }, [filteredStudents])

  // Get key insights based on actual data analysis
  const insights = useMemo(() => {
    if (!stats) return []
    const list = []

    const toughestSub = stats.subjectMastery[0]
    if (toughestSub && (toughestSub.difficulty ?? 0) > 30) {
      list.push({
        title: 'Critical Focus Required',
        desc: `${toughestSub.subject} shows ${(toughestSub.difficulty ?? 0).toFixed(1)}% difficulty index with ${(toughestSub.avgMarks ?? 0).toFixed(1)}% average marks across ${toughestSub.studentCount} students`,
        type: 'danger'
      })
    }

    if ((stats.overallAvgAtt ?? 0) < 75) {
      const belowThreshold = stats.sections.filter(s => s.attendance < 75).length
      list.push({
        title: 'Attendance Alert',
        desc: `Overall attendance at ${(stats.overallAvgAtt ?? 0).toFixed(1)}% is below 75% threshold. ${belowThreshold} section(s) need immediate intervention.`,
        type: 'warning'
      })
    }

    const topSection = stats.sections[0]
    if (topSection && (topSection.attendance ?? 0) >= 75) {
      list.push({
        title: 'Top Performer',
        desc: `${topSection.name} leads with ${(topSection.attendance ?? 0).toFixed(1)}% attendance and ${(topSection.marks ?? 0).toFixed(1)}% marks (${topSection.count} students)`,
        type: 'success'
      })
    }

    if (stats.riskyCount > 0) {
      const criticalPercentage = stats.totalStudents > 0 ? ((stats.riskyCount / stats.totalStudents) * 100).toFixed(1) : '0.0'
      list.push({
        title: 'Risk Assessment',
        desc: `${stats.riskyCount} students (${criticalPercentage}%) require immediate academic intervention based on attendance/marks criteria`,
        type: stats.riskyCount > stats.totalStudents * 0.2 ? 'danger' : 'warning'
      })
    }

    const easiestSub = stats.subjectMastery[stats.subjectMastery.length - 1]
    if (easiestSub && (easiestSub.avgMarks ?? 0) > 80) {
      list.push({
        title: 'Excellence Indicator',
        desc: `${easiestSub.subject} demonstrates strong performance with ${(easiestSub.avgMarks ?? 0).toFixed(1)}% average marks and ${(easiestSub.avgAtt ?? 0).toFixed(1)}% attendance`,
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
    <div className="space-y-6 text-slate-900 dark:text-white font-mono text-xs">
      <motion.div
        className="space-y-6"
        initial="hidden"
        animate="visible"
        variants={containerVariants}
      >
        {/* Header */}
        <PageHeader
          title="Advanced Academic Analytics & Predictive Insights"
          subtitle="Intelligence-driven performance & correlation insights across cohorts"
          actions={
            <div className="flex gap-2 font-sora">
              <button className="px-4 py-2 text-xs font-semibold rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:bg-slate-200 dark:hover:bg-white/10 transition-colors flex items-center gap-2 cursor-pointer">
                <TrendingUp className="w-4 h-4 text-cyan-400" />
                View ROI Reports
              </button>
              <button className="px-4 py-2 text-xs font-semibold rounded-xl bg-gradient-to-r from-[#6366f1] to-[#0ea5e9] text-white shadow-md cursor-pointer flex items-center gap-2 hover:scale-[1.02] transition-all">
                <BrainCircuit className="w-4 h-4" />
                AI Prediction
              </button>
            </div>
          }
        />

        {/* ── 1. Hero AI Analytics Banner ── */}
        <GlassCard className="py-3 px-4 sm:py-3.5 sm:px-5 relative overflow-hidden bg-gradient-to-r from-cyan-500/10 via-indigo-500/5 to-slate-100 dark:from-slate-900/90 dark:via-[#0a0f1e]/95 dark:to-slate-950/90 border border-slate-200 dark:border-white/10 shadow-md dark:shadow-xl">
          <div className="absolute -right-10 -top-10 w-36 h-36 bg-cyan-500/10 rounded-full blur-2xl pointer-events-none" />
          <div className="absolute -left-10 -bottom-10 w-36 h-36 bg-indigo-500/10 rounded-full blur-2xl pointer-events-none" />

          <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 p-0.5 shadow-md shadow-cyan-500/20 shrink-0">
                <div className="w-full h-full bg-white dark:bg-[#0a0f1e] rounded-[10px] flex items-center justify-center font-sora font-extrabold text-base text-cyan-600 dark:text-white">
                  <BrainCircuit className="w-5 h-5 text-cyan-400" />
                </div>
              </div>

              <div>
                <div className="flex flex-wrap items-center gap-1.5 mb-0.5">
                  <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-bold bg-indigo-100 dark:bg-indigo-500/20 text-indigo-700 dark:text-indigo-400 border border-indigo-300 dark:border-indigo-500/30 flex items-center gap-1">
                    <span className="w-1.5 h-1.5 rounded-full bg-indigo-400 animate-pulse" />
                    Neural Correlation Engine Active
                  </span>
                  <span className="px-2 py-0.5 rounded-full text-[9px] sm:text-[10px] font-mono font-medium bg-slate-200/60 dark:bg-white/5 text-slate-700 dark:text-slate-300 border border-slate-300 dark:border-white/10 flex items-center gap-1">
                    R22 Predictive Modeling
                  </span>
                </div>

                <h1 className="text-base sm:text-lg font-bold font-sora text-slate-900 dark:text-white tracking-tight leading-tight">
                  Academic Intelligence & Correlation Console
                </h1>
                <p className="text-[11px] sm:text-xs text-slate-600 dark:text-slate-400 mt-0.5 font-mono">
                  Synthesize attendance velocity with exam grades, identify early warning patterns, and benchmark section performances.
                </p>
              </div>
            </div>
          </div>
        </GlassCard>

        {/* ── 2. Top Metric KPI Summary Cards ── */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
          <GlassCard glow="cyan" animate className="p-5 flex flex-col justify-between">
            <div className="flex items-center justify-between mb-2">
              <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Cohort Population</span>
              <div className="p-2 rounded-xl bg-cyan-500/20 text-cyan-400"><Users className="w-4 h-4" /></div>
            </div>
            <p className="text-xl sm:text-2xl font-bold font-sora text-slate-900 dark:text-white">{stats?.totalStudents ?? 0}</p>
          </GlassCard>

          <GlassCard glow="green" animate className="p-5 flex flex-col justify-between">
            <div className="flex items-center justify-between mb-2">
              <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Mean Attendance</span>
              <div className="p-2 rounded-xl bg-emerald-500/20 text-emerald-400"><ShieldCheck className="w-4 h-4" /></div>
            </div>
            <p className="text-xl sm:text-2xl font-bold font-sora text-emerald-600 dark:text-[#00E896]">{stats?.overallAvgAtt ?? 0}%</p>
          </GlassCard>

          <GlassCard glow="violet" animate className="p-5 flex flex-col justify-between">
            <div className="flex items-center justify-between mb-2">
              <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">Mean Internal Score</span>
              <div className="p-2 rounded-xl bg-indigo-500/20 text-indigo-400"><BarChart3 className="w-4 h-4" /></div>
            </div>
            <p className="text-xl sm:text-2xl font-bold font-sora text-indigo-400">{stats?.overallAvgMarks ?? 0}%</p>
          </GlassCard>

          <GlassCard glow="red" animate className="p-5 flex flex-col justify-between">
            <div className="flex items-center justify-between mb-2">
              <span className="text-[11px] font-mono font-bold uppercase text-slate-500 dark:text-slate-400">At-Risk Interventions</span>
              <div className="p-2 rounded-xl bg-rose-500/20 text-rose-500"><AlertCircle className="w-4 h-4" /></div>
            </div>
            <p className="text-xl sm:text-2xl font-bold font-sora text-rose-500">{stats?.riskyCount ?? 0}</p>
          </GlassCard>
        </div>

        {/* Filters */}
        <FilterBar onReset={() => setFilters({ semester: 'Spring 2024', department: '', year: '', section: '' })}>
          <select
            className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl text-xs px-3 py-2 text-slate-900 dark:text-white outline-none cursor-pointer focus:border-cyan-400 transition-colors"
            value={filters.department}
            onChange={(e) => setFilters({ ...filters, department: e.target.value })}
          >
            <option value="" className="bg-white dark:bg-slate-900">All Departments</option>
            {departmentOptions.map(dept => <option key={dept} value={dept} className="bg-white dark:bg-slate-900">{dept}</option>)}
          </select>
          <select
            className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl text-xs px-3 py-2 text-slate-900 dark:text-white outline-none cursor-pointer"
            value={filters.year}
            onChange={(e) => setFilters({ ...filters, year: e.target.value })}
          >
            <option value="" className="bg-white dark:bg-slate-900">All Academic Years</option>
            {yearOptions.map(y => <option key={y} value={String(y)} className="bg-white dark:bg-slate-900">Year {y}</option>)}
          </select>
          <select
            className="bg-slate-100 dark:bg-white/5 border border-slate-300 dark:border-white/10 rounded-xl text-xs px-3 py-2 text-slate-900 dark:text-white outline-none cursor-pointer"
            value={filters.section}
            onChange={(e) => setFilters({ ...filters, section: e.target.value })}
          >
            <option value="" className="bg-white dark:bg-slate-900">All Sections</option>
            {sectionOptions.map(sec => <option key={sec} value={sec} className="bg-white dark:bg-slate-900">Section {sec}</option>)}
          </select>
        </FilterBar>

        {/* Overview Tab Content */}
        <section className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          <motion.div variants={itemVariants}>
            <MetricCard title="Institutional Avg Attendance" value={stats?.overallAvgAtt ?? 0} unit="%" icon={<Target />} trend={{ value: 1.2, label: 'MoM', up: true }} glow="cyan" loading={isLoading} />
          </motion.div>
          <motion.div variants={itemVariants}>
            <MetricCard title="Academic Performance" value={stats?.overallAvgMarks ?? 0} unit="%" icon={<Layout />} trend={{ value: 0.5, label: 'Batch Avg', up: true }} glow="violet" loading={isLoading} />
          </motion.div>
          <motion.div variants={itemVariants}>
            <MetricCard title="At-Risk Population" value={stats?.riskyCount ?? 0} unit="stu" icon={<AlertCircle />} subtitle="Immediate attention needed" glow="red" loading={isLoading} />
          </motion.div>
          <motion.div variants={itemVariants}>
            <MetricCard title="Enrollment Health" value="Prime" unit="" icon={<ShieldCheck />} subtitle={`${stats?.totalStudents ?? 0} identities verified`} glow="green" loading={isLoading} />
          </motion.div>
        </section>

        {/* Tabs Navigation */}
        <div className="flex border-b border-slate-200 dark:border-white/10">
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
                "flex items-center gap-2 px-6 py-3 text-xs font-mono font-bold transition-all relative cursor-pointer",
                activeTab === tab.id ? "text-[#0ea5e9]" : "text-slate-500 hover:text-slate-900 dark:hover:text-white"
              )}
            >
              <tab.icon className="w-4 h-4" />
              {tab.label}
              {activeTab === tab.id && <motion.div layoutId="activeTab" className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#0ea5e9]" />}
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
              <GlassCard className="lg:col-span-2 overflow-hidden p-6">
                <div className="flex items-center justify-between mb-4">
                  <div>
                    <h3 className="text-base font-sora font-bold text-slate-900 dark:text-white">Academic Performance Distribution</h3>
                    <p className="text-xs text-slate-500 mt-0.5">Statistical density of attendance and marks metrics</p>
                  </div>
                  <div className="flex gap-6">
                    <div className="flex items-center gap-2 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                      <div className="w-3 h-3 rounded-full bg-[#0ea5e9]" />
                      Attendance
                    </div>
                    <div className="flex items-center gap-2 text-[10px] font-bold uppercase tracking-wider text-slate-500">
                      <div className="w-3 h-3 rounded-full bg-[#6366f1]" />
                      Academic
                    </div>
                  </div>
                </div>
                <div className="h-[380px] w-full mt-4">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={stats?.distribution} margin={{ top: 20, right: 20, left: -10, bottom: 20 }}>
                      <defs>
                        <linearGradient id="colorAtt" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#0ea5e9" stopOpacity={0.4} />
                          <stop offset="95%" stopColor="#0ea5e9" stopOpacity={0} />
                        </linearGradient>
                        <linearGradient id="colorMarks" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#6366f1" stopOpacity={0.4} />
                          <stop offset="95%" stopColor="#6366f1" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="rgba(148, 163, 184, 0.2)" />
                      <XAxis dataKey="bin" axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: '#94a3b8' }} dy={10} />
                      <YAxis axisLine={false} tickLine={false} tick={{ fontSize: 10, fill: '#94a3b8' }} domain={[0, 'dataMax + 5']} dx={-10} />
                      <RechartsTooltip content={<GlassTooltip />} cursor={{ stroke: 'rgba(148, 163, 184, 0.3)', strokeWidth: 1 }} />
                      <Area type="monotone" dataKey="attCount" name="Students (Attendance)" stroke="#0ea5e9" strokeWidth={3} fillOpacity={1} fill="url(#colorAtt)" animationDuration={1500} />
                      <Area type="monotone" dataKey="marksCount" name="Students (Academic)" stroke="#6366f1" strokeWidth={3} fillOpacity={1} fill="url(#colorMarks)" animationDuration={2000} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </GlassCard>

              <GlassCard className="lg:col-span-1 p-6 space-y-4">
                <h3 className="text-base font-sora font-bold text-slate-900 dark:text-white">Subject Telemetry Highlights</h3>
                <div className="space-y-3">
                  {stats?.subjectMastery.slice(0, 4).map((sub, i) => (
                    <div key={i} className="p-3.5 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10">
                      <div className="flex justify-between items-start mb-1.5">
                        <p className="text-xs font-bold font-sora text-slate-900 dark:text-white truncate pr-2">{sub.subject}</p>
                        <Badge variant="eligible" label={`${sub.conductionEfficiency}%`} />
                      </div>
                      <div className="flex justify-between items-end text-xs">
                        <div>
                          <p className="text-[10px] text-slate-500 uppercase">Classes</p>
                          <p className="font-bold text-slate-900 dark:text-white">{sub.totalAttended}/{sub.totalConducted}</p>
                        </div>
                        <div className="text-right">
                          <p className="text-[10px] text-slate-500 uppercase">Avg Marks</p>
                          <p className="font-bold text-[#6366f1]">{sub.avgMarks}%</p>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </GlassCard>
            </>
          )}

          {activeTab === 'sections' && (
            <>
              <GlassCard className="lg:col-span-2 p-6">
                <div className="mb-4">
                  <h3 className="text-base font-sora font-bold text-slate-900 dark:text-white">Subject Proficiency Radar Matrix</h3>
                  <p className="text-xs text-slate-500 mt-0.5">Cross-subject performance and engagement indices</p>
                </div>
                <div className="h-[400px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <RadarChart cx="50%" cy="50%" outerRadius="80%" data={stats?.subjectMastery}>
                      <PolarGrid stroke="rgba(148, 163, 184, 0.2)" strokeDasharray="3 3" />
                      <PolarAngleAxis dataKey="subject" tick={{ fontSize: 9, fill: '#94a3b8', fontWeight: 600 }} />
                      <Radar name="Avg Attendance" dataKey="avgAtt" stroke="#0ea5e9" strokeWidth={2} fill="#0ea5e9" fillOpacity={0.4} animationDuration={1500} />
                      <Radar name="Avg Marks" dataKey="avgMarks" stroke="#6366f1" strokeWidth={2} fill="#6366f1" fillOpacity={0.3} animationDuration={2000} />
                      <Legend wrapperStyle={{ paddingTop: '10px', fontSize: '10px' }} formatter={(v) => <span className="text-slate-600 dark:text-slate-300 font-semibold">{v}</span>} />
                      <RechartsTooltip content={<GlassTooltip />} />
                    </RadarChart>
                  </ResponsiveContainer>
                </div>
              </GlassCard>
              <GlassCard className="lg:col-span-1 p-6 space-y-4">
                <h3 className="text-base font-sora font-bold text-slate-900 dark:text-white flex items-center gap-2">
                  <BrainCircuit className="w-4 h-4 text-[#6366f1]" />
                  Analytical Insights
                </h3>
                <div className="space-y-3">
                  {insights.map((insight, i) => (
                    <div key={i} className={cn(
                      "p-3.5 rounded-xl border transition-all text-xs font-mono",
                      insight.type === 'danger' ? "bg-rose-500/10 border-rose-500/30 text-rose-600 dark:text-rose-300" :
                        insight.type === 'warning' ? "bg-amber-500/10 border-amber-500/30 text-amber-600 dark:text-amber-300" :
                          "bg-emerald-500/10 border-emerald-500/30 text-emerald-600 dark:text-[#00E896]"
                    )}>
                      <p className="font-bold font-sora uppercase mb-1">{insight.title}</p>
                      <p className="leading-relaxed opacity-90">{insight.desc}</p>
                    </div>
                  ))}
                </div>
              </GlassCard>
            </>
          )}
        </motion.div>
      </motion.div>
    </div>
  )
}
