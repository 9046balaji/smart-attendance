import PageHeader from '@/components/ui/PageHeader';
import { SubjectBar } from '@/components/charts/SubjectBar';
import { AttendanceDonut } from '@/components/charts/AttendanceDonut';
import MetricCard from '@/components/ui/MetricCard';
import { Users, AlertTriangle, XOctagon, ShieldCheck, RefreshCw } from 'lucide-react';
import { useSummary } from '@/hooks/useSummary';

export const Summary = () => {
  const { data, isLoading, error } = useSummary();

  if (isLoading) {
     return <div className="h-full w-full flex items-center justify-center min-h-[400px]">
       <RefreshCw className="animate-spin text-cyan w-8 h-8" />
     </div>;
  }

  if (error || !data) return <div className="text-danger flex items-center justify-center p-8">Failed to load summary stats.</div>;

  return (
    <div className="space-y-6">
    <PageHeader
      title="Reports & Summary"
      subtitle="R22 Regulation Attendance Analytics & Overview (Review Cycle Week 4, 8, 12, 15)"
    />

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-6">
        <MetricCard
          title="Overall Attendance"
          value={data.overall}
          unit="%"
          icon={<ShieldCheck />}
          trend={data.trends}
          glow="cyan"
          subtitle="All Branches (CS, AI, etc.)"
        />
        <MetricCard
          title="Eligible (≥75%)"
          value={data.eligible}
          icon={<Users />}
          trend={{ value: 5.4, label: 'vs last week', up: true }}
          glow="green"
          subtitle="Exam Eligible"
        />
        <MetricCard
          title="Conditional (65-74%)"
          value={data.conditional}
          icon={<AlertTriangle />}
          glow="violet"
          subtitle="Needs HOD Condonation"
        />
        <MetricCard
          title="Barred (<65%)"
          value={data.barred}
          icon={<XOctagon />}
          trend={{ value: 1.2, label: 'higher', up: false }}
          glow="red"
          subtitle="Ineligible for exams"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2">
          <SubjectBar data={data.subjectBreakdown || []} />
        </div>
        <div>
          <AttendanceDonut present={data.present || 0} absent={data.absent || 0} />
        </div>
      </div>
      
      <div className="glass p-6 group">
        <h3 className="text-lg font-sora font-semibold text-black mb-4 flex items-center gap-2">
           <AlertTriangle className="text-warning h-5 w-5" />
           Upcoming Review Alert
        </h3>
        <p className="text-muted text-sm leading-relaxed mb-4">
          The next R22 compliance review (Week 8) is scheduled on Friday. Students falling below 75% in L/T/P will be automatically marked as conditional or barred. Ensure faculty overrides are completed by Thursday.
        </p>
      </div>
    </div>
  )
}
