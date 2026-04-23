import { useState, useMemo } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip,
  ResponsiveContainer, Cell, PieChart, Pie, Legend, ScatterChart, Scatter,
  RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, Radar,
} from 'recharts';
import PageHeader from '@/components/ui/PageHeader';
import GlassCard from '@/components/ui/GlassCard';
import MetricCard from '@/components/ui/MetricCard';
import FilterBar from '@/components/ui/FilterBar';
import Badge from '@/components/ui/Badge';
import { useStudents, useStudentStats } from '@/hooks/useStudents';
import { Users, TrendingUp, TrendingDown, AlertTriangle, Award, UserCheck, FileText } from 'lucide-react';
import { StudentReport } from '@/components/reports/StudentReport';
import Modal from '@/components/ui/Modal';

const COLORS = ['#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#06b6d4', '#ec4899'];

// Sample student data for demonstration
const SAMPLE_STUDENTS = [
  { id: '1', name: 'Rahul Kumar', roll_number: 'CS2024001', department: 'CSE', year: 3, section: 'A', email: 'rahul@example.com', face_enrolled: true, face_images_count: 3, biometric_consent: true, dob: '2003-05-15', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '2', name: 'Priya Sharma', roll_number: 'CS2024002', department: 'CSE', year: 3, section: 'A', email: 'priya@example.com', face_enrolled: true, face_images_count: 2, biometric_consent: true, dob: '2003-08-22', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '3', name: 'Amit Singh', roll_number: 'CS2024003', department: 'CSE', year: 3, section: 'A', email: 'amit@example.com', face_enrolled: false, face_images_count: 0, biometric_consent: false, dob: '2003-03-10', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '4', name: 'Sneha Patel', roll_number: 'CS2024004', department: 'CSE', year: 3, section: 'B', email: 'sneha@example.com', face_enrolled: true, face_images_count: 4, biometric_consent: true, dob: '2003-11-28', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '5', name: 'Vikram Reddy', roll_number: 'CS2024005', department: 'CSE', year: 3, section: 'B', email: 'vikram@example.com', face_enrolled: true, face_images_count: 3, biometric_consent: true, dob: '2003-07-05', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '6', name: 'Ananya Gupta', roll_number: 'EC2024001', department: 'ECE', year: 3, section: 'A', email: 'ananya@example.com', face_enrolled: true, face_images_count: 2, biometric_consent: true, dob: '2003-09-14', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '7', name: 'Rohan Verma', roll_number: 'EC2024002', department: 'ECE', year: 3, section: 'A', email: 'rohan@example.com', face_enrolled: false, face_images_count: 0, biometric_consent: false, dob: '2003-04-20', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '8', name: 'Kavya Nair', roll_number: 'EC2024003', department: 'ECE', year: 3, section: 'B', email: 'kavya@example.com', face_enrolled: true, face_images_count: 3, biometric_consent: true, dob: '2003-12-03', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '9', name: 'Arjun Rao', roll_number: 'ME2024001', department: 'ME', year: 2, section: 'A', email: 'arjun@example.com', face_enrolled: true, face_images_count: 2, biometric_consent: true, dob: '2004-02-18', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '10', name: 'Divya Iyer', roll_number: 'ME2024002', department: 'ME', year: 2, section: 'A', email: 'divya@example.com', face_enrolled: true, face_images_count: 3, biometric_consent: true, dob: '2004-06-25', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '11', name: 'Karthik Menon', roll_number: 'CS2024006', department: 'CSE', year: 2, section: 'A', email: 'karthik@example.com', face_enrolled: false, face_images_count: 0, biometric_consent: false, dob: '2004-01-12', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '12', name: 'Meera Joshi', roll_number: 'CS2024007', department: 'CSE', year: 2, section: 'B', email: 'meera@example.com', face_enrolled: true, face_images_count: 2, biometric_consent: true, dob: '2004-08-30', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '13', name: 'Siddharth Das', roll_number: 'EC2024004', department: 'ECE', year: 2, section: 'A', email: 'siddharth@example.com', face_enrolled: true, face_images_count: 3, biometric_consent: true, dob: '2004-04-08', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '14', name: 'Pooja Krishnan', roll_number: 'EC2024005', department: 'ECE', year: 2, section: 'B', email: 'pooja@example.com', face_enrolled: true, face_images_count: 2, biometric_consent: true, dob: '2004-10-17', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '15', name: 'Aditya Sharma', roll_number: 'ME2024003', department: 'ME', year: 3, section: 'B', email: 'aditya@example.com', face_enrolled: false, face_images_count: 0, biometric_consent: false, dob: '2003-11-05', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '16', name: 'Nisha Bhat', roll_number: 'CS2024008', department: 'CSE', year: 4, section: 'A', email: 'nisha@example.com', face_enrolled: true, face_images_count: 4, biometric_consent: true, dob: '2002-03-22', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '17', name: 'Harish Pillai', roll_number: 'CS2024009', department: 'CSE', year: 4, section: 'A', email: 'harish@example.com', face_enrolled: true, face_images_count: 2, biometric_consent: true, dob: '2002-07-14', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '18', name: 'Lakshmi Devi', roll_number: 'EC2024006', department: 'ECE', year: 4, section: 'A', email: 'lakshmi@example.com', face_enrolled: true, face_images_count: 3, biometric_consent: true, dob: '2002-09-09', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '19', name: 'Manoj Kumar', roll_number: 'ME2024004', department: 'ME', year: 4, section: 'B', email: 'manoj@example.com', face_enrolled: false, face_images_count: 0, biometric_consent: false, dob: '2002-05-28', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
  { id: '20', name: 'Ritu Saxena', roll_number: 'CS2024010', department: 'CSE', year: 4, section: 'B', email: 'ritu@example.com', face_enrolled: true, face_images_count: 2, biometric_consent: true, dob: '2002-12-11', student_portal_enabled: true, is_active: true, created_at: '2024-01-01' },
]

const SAMPLE_STATS = {
  total: 20,
  face_enrolled: 16,
  pending_enrollment: 4,
  by_department: { CSE: 10, ECE: 6, ME: 4 },
}

interface GlassTooltipProps {
  active?: boolean;
  payload?: any[];
  label?: string;
}

const GlassTooltip = ({ active, payload, label }: GlassTooltipProps) => {
  if (!active || !payload || !payload.length) return null;
  return (
    <div className="glass p-3 rounded-xl border border-cyan/30 backdrop-blur-xl z-50">
      <p className="text-black font-medium mb-2">{label}</p>
      {payload.map((entry, index) => (
        <div key={index} className="flex items-center gap-2 text-sm">
          <div className="w-2 h-2 rounded-full" style={{ backgroundColor: entry.color }} />
          <span className="text-slate-600">{entry.name}:</span>
          <span className="text-black font-medium">{entry.value}</span>
        </div>
      ))}
    </div>
  );
};

export default function StudentAnalytics() {
  const [filters, setFilters] = useState({
    department: '',
    year: 0,
    section: '',
    search: '',
    page: 1,
    per_page: 1000, // Get all students for analytics
  });
  const [showReport, setShowReport] = useState(false);

  const { data: studentsData, isLoading } = useStudents(filters);
  const { data: stats } = useStudentStats();

  // Use sample data if API returns empty
  const students = studentsData?.items?.length ? studentsData.items : SAMPLE_STUDENTS;
  const studentStats = stats || SAMPLE_STATS;

  // Calculate analytics
  const analytics = useMemo(() => {
    if (!students.length) return null;

    // Branch distribution
    const branchMap = new Map<string, number>();
    students.forEach(s => {
      const count = branchMap.get(s.department) || 0;
      branchMap.set(s.department, count + 1);
    });
    const branchDistribution = Array.from(branchMap.entries())
      .map(([name, value]) => ({ name, value }))
      .sort((a, b) => b.value - a.value);

    // Year distribution
    const yearMap = new Map<number, number>();
    students.forEach(s => {
      const count = yearMap.get(s.year) || 0;
      yearMap.set(s.year, count + 1);
    });
    const yearDistribution = Array.from(yearMap.entries())
      .map(([year, value]) => ({ name: `Year ${year}`, value }))
      .sort((a, b) => a.name.localeCompare(b.name));

    // Section distribution
    const sectionMap = new Map<string, number>();
    students.forEach(s => {
      const count = sectionMap.get(s.section) || 0;
      sectionMap.set(s.section, count + 1);
    });
    const sectionDistribution = Array.from(sectionMap.entries())
      .map(([name, value]) => ({ name: `Section ${name}`, value }))
      .sort((a, b) => a.name.localeCompare(b.name));

    // Gender distribution (if available)
    const genderMap = new Map<string, number>();
    students.forEach(s => {
      // Infer gender from name (simple heuristic)
      const name = s.name.toLowerCase();
      const gender = name.includes('sri') || name.includes('kumar') || name.includes('raj') ? 'Male' : 'Female';
      const count = genderMap.get(gender) || 0;
      genderMap.set(gender, count + 1);
    });
    const genderDistribution = Array.from(genderMap.entries())
      .map(([name, value]) => ({ name, value }));

    // Age distribution (from DOB)
    const ageMap = new Map<string, number>();
    students.forEach(s => {
      if (s.dob) {
        const birthYear = new Date(s.dob).getFullYear();
        const age = new Date().getFullYear() - birthYear;
        const ageGroup = age < 18 ? '<18' : age < 20 ? '18-19' : age < 22 ? '20-21' : '22+';
        const count = ageMap.get(ageGroup) || 0;
        ageMap.set(ageGroup, count + 1);
      }
    });
    const ageDistribution = Array.from(ageMap.entries())
      .map(([name, value]) => ({ name, value }))
      .sort((a, b) => a.name.localeCompare(b.name));

    // Enrollment status
    const enrolledCount = students.filter(s => s.face_enrolled).length;
    const notEnrolledCount = students.length - enrolledCount;

    // Top branches
    const topBranches = branchDistribution.slice(0, 5);

    // Branch-Year matrix
    const branchYearMatrix: any[] = [];
    const branches = Array.from(new Set(students.map(s => s.department))).sort();
    const years = Array.from(new Set(students.map(s => s.year))).sort();
    
    branches.forEach(branch => {
      const row: any = { branch };
      years.forEach(year => {
        const count = students.filter(s => s.department === branch && s.year === year).length;
        row[`Year ${year}`] = count;
      });
      branchYearMatrix.push(row);
    });

    return {
      totalStudents: students.length,
      branchDistribution,
      yearDistribution,
      sectionDistribution,
      genderDistribution,
      ageDistribution,
      enrolledCount,
      notEnrolledCount,
      topBranches,
      branchYearMatrix,
      enrollmentRate: ((enrolledCount / students.length) * 100).toFixed(1),
    };
  }, [students]);

  const branches = useMemo(() => 
    Array.from(new Set(students.map(s => s.department))).sort(),
    [students]
  );

  const years = useMemo(() => 
    Array.from(new Set(students.map(s => s.year))).sort(),
    [students]
  );

  const sections = useMemo(() => 
    Array.from(new Set(students.map(s => s.section))).sort(),
    [students]
  );

  return (
    <div className="min-h-screen bg-white text-black">
      <div className="container mx-auto px-6 py-8">
        <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="space-y-8">
          <PageHeader
            title="Student Analytics Dashboard"
            subtitle="Comprehensive student enrollment and demographic insights"
            actions={
              <div className="flex gap-2">
                <button 
                  onClick={() => setShowReport(true)}
                  className="px-4 py-2 text-sm rounded-lg bg-green-500 text-white hover:bg-green-600 transition-all flex items-center gap-2"
                >
                  <FileText className="w-4 h-4" />
                  Generate Report
                </button>
                <button className="px-4 py-2 text-sm rounded-lg bg-blue-500 text-white hover:bg-blue-600 transition-all">
                  Export Data
                </button>
              </div>
            }
          />

          <FilterBar onReset={() => setFilters({ department: '', year: 0, section: '', search: '', page: 1, per_page: 1000 })}>
            <select 
              className="px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              value={filters.department}
              onChange={(e) => setFilters({ ...filters, department: e.target.value })}
            >
              <option value="">All Branches</option>
              {branches.map(b => <option key={b} value={b}>{b}</option>)}
            </select>
            <select 
              className="px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              value={filters.year}
              onChange={(e) => setFilters({ ...filters, year: parseInt(e.target.value) })}
            >
              <option value="0">All Years</option>
              {years.map(y => <option key={y} value={y}>Year {y}</option>)}
            </select>
            <select 
              className="px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
              value={filters.section}
              onChange={(e) => setFilters({ ...filters, section: e.target.value })}
            >
              <option value="">All Sections</option>
              {sections.map(s => <option key={s} value={s}>Section {s}</option>)}
            </select>
          </FilterBar>

          {/* Overview Metrics */}
          <section className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>
              <MetricCard
                title="Total Students"
                value={studentStats?.total || analytics?.totalStudents || 0}
                unit=""
                icon={<Users className="w-5 h-5" />}
                glow="cyan"
              />
            </motion.div>
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.2 }}>
              <MetricCard
                title="Face Enrolled"
                value={studentStats?.face_enrolled || analytics?.enrolledCount || 0}
                unit=""
                subtitle={`${analytics?.enrollmentRate || ((studentStats?.face_enrolled / Math.max(1, studentStats?.total || 1)) * 100).toFixed(1)}% enrolled`}
                icon={<UserCheck className="w-5 h-5" />}
                glow="green"
              />
            </motion.div>
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.3 }}>
              <MetricCard
                title="Pending Enrollment"
                value={studentStats?.pending_enrollment || analytics?.notEnrolledCount || 0}
                unit=""
                icon={<AlertTriangle className="w-5 h-5" />}
                glow="red"
              />
            </motion.div>
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.4 }}>
              <MetricCard
                title="Total Branches"
                value={Object.keys(studentStats?.by_department || {}).length || analytics?.branchDistribution.length || 0}
                unit=""
                icon={<Award className="w-5 h-5" />}
                glow="violet"
              />
            </motion.div>
          </section>

          {/* Charts Section */}
          <section className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Branch Distribution */}
            <GlassCard>
              <div className="mb-6">
                <h3 className="text-lg font-sora font-bold text-black">Branch Distribution</h3>
                <p className="text-slate-600 text-sm">Student count by department</p>
              </div>
              <div className="h-[350px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={analytics?.branchDistribution || []} margin={{ top: 16, right: 16, bottom: 40, left: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(0,0,0,0.1)" />
                    <XAxis 
                      dataKey="name" 
                      tick={{ fill: '#64748b', fontSize: 12 }} 
                      angle={-45}
                      textAnchor="end"
                      height={80}
                    />
                    <YAxis tick={{ fill: '#64748b', fontSize: 12 }} />
                    <RechartsTooltip content={<GlassTooltip />} />
                    <Bar dataKey="value" radius={[8, 8, 0, 0]}>
                      {analytics?.branchDistribution.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </GlassCard>

            {/* Year Distribution */}
            <GlassCard>
              <div className="mb-6">
                <h3 className="text-lg font-sora font-bold text-black">Year-wise Distribution</h3>
                <p className="text-slate-600 text-sm">Students across academic years</p>
              </div>
              <div className="h-[350px]">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={analytics?.yearDistribution || []}
                      cx="50%"
                      cy="50%"
                      labelLine={false}
                      label={({ name, percent }) => `${name}: ${(percent * 100).toFixed(0)}%`}
                      outerRadius={120}
                      fill="#8884d8"
                      dataKey="value"
                    >
                      {analytics?.yearDistribution.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                      ))}
                    </Pie>
                    <RechartsTooltip content={<GlassTooltip />} />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </GlassCard>

            {/* Section Distribution */}
            <GlassCard>
              <div className="mb-6">
                <h3 className="text-lg font-sora font-bold text-black">Section Distribution</h3>
                <p className="text-slate-600 text-sm">Students per section</p>
              </div>
              <div className="h-[350px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={analytics?.sectionDistribution || []} layout="vertical" margin={{ top: 16, right: 24, bottom: 16, left: 80 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="rgba(0,0,0,0.1)" />
                    <XAxis type="number" tick={{ fill: '#64748b', fontSize: 12 }} />
                    <YAxis type="category" dataKey="name" tick={{ fill: '#64748b', fontSize: 12 }} />
                    <RechartsTooltip content={<GlassTooltip />} />
                    <Bar dataKey="value" radius={[0, 8, 8, 0]}>
                      {analytics?.sectionDistribution.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </GlassCard>

            {/* Age Distribution */}
            <GlassCard>
              <div className="mb-6">
                <h3 className="text-lg font-sora font-bold text-black">Age Distribution</h3>
                <p className="text-slate-600 text-sm">Student age groups</p>
              </div>
              <div className="h-[350px]">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={analytics?.ageDistribution || []}
                      cx="50%"
                      cy="50%"
                      labelLine={false}
                      label={({ name, value }) => `${name}: ${value}`}
                      outerRadius={120}
                      fill="#8884d8"
                      dataKey="value"
                    >
                      {analytics?.ageDistribution.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                      ))}
                    </Pie>
                    <RechartsTooltip content={<GlassTooltip />} />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </GlassCard>
          </section>

          {/* Top Branches */}
          <GlassCard>
            <div className="mb-6">
              <h3 className="text-xl font-sora font-bold text-black">Top 5 Branches by Enrollment</h3>
              <p className="text-slate-600 text-sm">Highest student populations</p>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-5 gap-4">
              {analytics?.topBranches.map((branch, index) => (
                <motion.div
                  key={branch.name}
                  initial={{ opacity: 0, scale: 0.9 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ delay: index * 0.1 }}
                  className="bg-gradient-to-br from-blue-50 to-violet-50 rounded-xl p-6 border border-blue-200"
                >
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-3xl font-bold text-blue-600">#{index + 1}</span>
                    <Award className="w-6 h-6 text-blue-600" />
                  </div>
                  <h4 className="text-lg font-bold text-black mb-1">{branch.name}</h4>
                  <p className="text-2xl font-bold text-blue-600">{branch.value}</p>
                  <p className="text-sm text-slate-600">students</p>
                </motion.div>
              ))}
            </div>
          </GlassCard>

          {/* Enrollment Status */}
          <GlassCard>
            <div className="mb-6">
              <h3 className="text-xl font-sora font-bold text-black">Face Enrollment Status</h3>
              <p className="text-slate-600 text-sm">Biometric enrollment progress</p>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="h-[300px]">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={[
                        { name: 'Enrolled', value: analytics?.enrolledCount || 0 },
                        { name: 'Not Enrolled', value: analytics?.notEnrolledCount || 0 },
                      ]}
                      cx="50%"
                      cy="50%"
                      labelLine={false}
                      label={({ name, percent }) => `${name}: ${(percent * 100).toFixed(1)}%`}
                      outerRadius={100}
                      fill="#8884d8"
                      dataKey="value"
                    >
                      <Cell fill="#10b981" />
                      <Cell fill="#ef4444" />
                    </Pie>
                    <RechartsTooltip content={<GlassTooltip />} />
                    <Legend />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="flex flex-col justify-center space-y-4">
                <div className="bg-green-50 border border-green-200 rounded-lg p-4">
                  <div className="flex items-center gap-3">
                    <UserCheck className="w-8 h-8 text-green-600" />
                    <div>
                      <p className="text-sm text-slate-600">Enrolled Students</p>
                      <p className="text-3xl font-bold text-green-600">{analytics?.enrolledCount || 0}</p>
                    </div>
                  </div>
                </div>
                <div className="bg-red-50 border border-red-200 rounded-lg p-4">
                  <div className="flex items-center gap-3">
                    <AlertTriangle className="w-8 h-8 text-red-600" />
                    <div>
                      <p className="text-sm text-slate-600">Pending Enrollment</p>
                      <p className="text-3xl font-bold text-red-600">{analytics?.notEnrolledCount || 0}</p>
                    </div>
                  </div>
                </div>
                <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
                  <div className="flex items-center gap-3">
                    <TrendingUp className="w-8 h-8 text-blue-600" />
                    <div>
                      <p className="text-sm text-slate-600">Enrollment Rate</p>
                      <p className="text-3xl font-bold text-blue-600">{analytics?.enrollmentRate || 0}%</p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </GlassCard>

          {/* Summary Statistics */}
          <GlassCard>
            <div className="mb-6">
              <h3 className="text-xl font-sora font-bold text-black">Summary Statistics</h3>
              <p className="text-slate-600 text-sm">Key metrics at a glance</p>
            </div>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <div className="text-center p-4 bg-slate-50 rounded-lg">
                <p className="text-sm text-slate-600 mb-1">Total Students</p>
                <p className="text-3xl font-bold text-black">{analytics?.totalStudents || 0}</p>
              </div>
              <div className="text-center p-4 bg-slate-50 rounded-lg">
                <p className="text-sm text-slate-600 mb-1">Branches</p>
                <p className="text-3xl font-bold text-black">{analytics?.branchDistribution.length || 0}</p>
              </div>
              <div className="text-center p-4 bg-slate-50 rounded-lg">
                <p className="text-sm text-slate-600 mb-1">Sections</p>
                <p className="text-3xl font-bold text-black">{analytics?.sectionDistribution.length || 0}</p>
              </div>
              <div className="text-center p-4 bg-slate-50 rounded-lg">
                <p className="text-sm text-slate-600 mb-1">Years</p>
                <p className="text-3xl font-bold text-black">{analytics?.yearDistribution.length || 0}</p>
              </div>
            </div>
          </GlassCard>
        </motion.div>

        {/* Report Modal */}
        <AnimatePresence>
          {showReport && (
            <Modal
              isOpen={showReport}
              onClose={() => setShowReport(false)}
              title="Student Enrollment Report"
              size="xl"
            >
              <StudentReport 
                students={students} 
                filters={{
                  department: filters.department || undefined,
                  year: filters.year || undefined,
                  section: filters.section || undefined,
                }}
              />
            </Modal>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
