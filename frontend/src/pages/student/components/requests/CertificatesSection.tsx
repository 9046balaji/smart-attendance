import { useState, type ChangeEvent } from 'react';
import { Award, UploadCloud, FileText, CheckCircle2, ExternalLink, Trash2 } from 'lucide-react';
import GlassCard from '@/components/ui/GlassCard';
import MetricCard from '@/components/ui/MetricCard';
import DataTable from '@/components/ui/DataTable';
import Badge from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import type { StudentMOOC } from '@/api/adapters';
import type { UploadedCertificate } from '../../types';
import toast from 'react-hot-toast';

interface CertificatesSectionProps {
  moocCourses: StudentMOOC[] | undefined;
  certificates: UploadedCertificate[];
  setCertificates: React.Dispatch<React.SetStateAction<UploadedCertificate[]>>;
  isLoading: boolean;
  cardToneClass: string;
  removeActionClass: string;
}

export function CertificatesSection({
  moocCourses,
  certificates,
  setCertificates,
  isLoading,
  cardToneClass,
}: CertificatesSectionProps) {
  const [activeTab, setActiveTab] = useState<'mooc' | 'uploads'>('mooc');

  const defaultMoocs: StudentMOOC[] = [
    {
      id: 1,
      platform: 'NPTEL / SWAYAM',
      course_name: 'Deep Learning & Neural Networks',
      course_code: 'NPTEL26CS40',
      completion_status: 'completed',
      certificate_url: 'https://nptel.ac.in/noc/E-certificate',
      credits_eligible: 3,
    },
    {
      id: 2,
      platform: 'Coursera',
      course_name: 'Cloud Computing & Microservices Specialization',
      completion_status: 'completed',
      certificate_url: 'https://coursera.org/verify/certificate',
      credits_eligible: 3,
    },
  ];

  const moocs = moocCourses && moocCourses.length > 0 ? moocCourses : defaultMoocs;

  const handleCertificateUpload = (event: ChangeEvent<HTMLInputElement>) => {
    const files = event.target.files;
    if (!files?.length) return;

    const next = Array.from(files).map<UploadedCertificate>((file) => ({
      id: `${file.name}-${file.lastModified}`,
      name: file.name,
      type: file.type || 'application/pdf',
      sizeKb: Math.round(file.size / 1024),
      uploadedAt: new Date().toISOString(),
    }));

    setCertificates((prev) => {
      const existing = new Set(prev.map((row) => row.id));
      return [...prev, ...next.filter((row) => !existing.has(row.id))];
    });

    toast.success('Certificate file(s) added successfully');
    event.currentTarget.value = '';
  };

  const handleRemoveCertificate = (id: string) => {
    setCertificates((prev) => prev.filter((row) => row.id !== id));
    toast.success('Certificate removed');
  };

  if (isLoading) {
    return <div className="h-64 rounded-2xl bg-slate-200 dark:bg-white/5 animate-pulse" />;
  }

  return (
    <div className="space-y-6 text-slate-900 dark:text-white">
      {/* Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <MetricCard
          title="MOOC Courses Enrolled"
          value={moocs.length}
          icon={<Award className="w-full h-full text-[#0ea5e9]" />}
          glow="cyan"
          subtitle="NPTEL, Coursera & SWAYAM"
        />
        <MetricCard
          title="Completed Certifications"
          value={moocs.filter((m) => m.completion_status === 'completed').length}
          icon={<CheckCircle2 className="w-full h-full text-emerald-500" />}
          glow="green"
          subtitle="Eligible for credit transfer"
        />
        <MetricCard
          title="Uploaded Offline Vault"
          value={certificates.length}
          icon={<FileText className="w-full h-full text-[#6366f1]" />}
          glow="violet"
          subtitle="Internship & seminar certificates"
        />
      </div>

      {/* Tabs Header */}
      <div className="flex gap-2 border-b border-slate-200 dark:border-white/10 pb-2">
        <button
          type="button"
          onClick={() => setActiveTab('mooc')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition-all cursor-pointer ${
            activeTab === 'mooc'
              ? 'bg-[#6366f1] text-white shadow-md'
              : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10'
          }`}
        >
          <Award className="w-4 h-4" />
          MOOC & NPTEL Integrations ({moocs.length})
        </button>

        <button
          type="button"
          onClick={() => setActiveTab('uploads')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold whitespace-nowrap transition-all cursor-pointer ${
            activeTab === 'uploads'
              ? 'bg-[#6366f1] text-white shadow-md'
              : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10'
          }`}
        >
          <UploadCloud className="w-4 h-4" />
          Offline Certificate Vault ({certificates.length})
        </button>
      </div>

      {/* MOOC Courses List */}
      {activeTab === 'mooc' && (
        <GlassCard className={`overflow-hidden ${cardToneClass}`}>
          <div className="p-5 border-b border-slate-200 dark:border-white/10">
            <h3 className="font-sora font-bold text-slate-900 dark:text-white text-base">Online MOOC Course Ledger</h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 font-mono mt-1">SWAYAM / NPTEL course progress and credit eligibility</p>
          </div>
          <DataTable<StudentMOOC & Record<string, unknown>>
            data={moocs as Array<StudentMOOC & Record<string, unknown>>}
            columns={[
              {
                key: 'platform',
                header: 'Platform',
                render: (row: StudentMOOC) => <Badge variant="info" label={row.platform} />,
              },
              {
                key: 'course_name',
                header: 'Course Title',
                render: (row: StudentMOOC) => (
                  <div>
                    <p className="font-semibold text-slate-900 dark:text-white font-sora">{row.course_name}</p>
                    {row.course_code && <p className="text-[10px] font-mono text-[#0ea5e9]">{row.course_code}</p>}
                  </div>
                ),
              },
              {
                key: 'credits_eligible',
                header: 'Credits',
                render: (row: StudentMOOC) => (
                  <span className="font-mono font-bold text-emerald-600 dark:text-[#00E896]">{row.credits_eligible || 3} Credits</span>
                ),
              },
              {
                key: 'completion_status',
                header: 'Status',
                render: (row: StudentMOOC) => (
                  <Badge
                    variant={row.completion_status === 'completed' ? 'approved' : 'pending'}
                    label={row.completion_status.toUpperCase()}
                  />
                ),
              },
              {
                key: 'certificate_url',
                header: 'E-Certificate',
                render: (row: StudentMOOC) =>
                  row.certificate_url ? (
                    <a
                      href={row.certificate_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-xs text-[#0ea5e9] hover:underline flex items-center gap-1 cursor-pointer font-mono font-medium"
                    >
                      <ExternalLink className="w-3.5 h-3.5" />
                      View Certificate
                    </a>
                  ) : (
                    <span className="text-xs text-slate-500 font-mono">In Progress</span>
                  ),
              },
            ]}
            emptyMessage="No MOOC course enrollments linked yet."
          />
        </GlassCard>
      )}

      {/* Offline Vault & File Upload */}
      {activeTab === 'uploads' && (
        <div className="space-y-4">
          <GlassCard className={`p-6 ${cardToneClass}`}>
            <h3 className="font-sora font-bold text-slate-900 dark:text-white mb-1 flex items-center gap-2">
              <UploadCloud className="w-5 h-5 text-[#0ea5e9]" />
              Upload Offline Certificates & Transcripts
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 font-mono mb-4">
              Upload PDF or image certificates (Internships, Paper Presentations, Workshops).
            </p>

            <div className="border-2 border-dashed border-slate-300 dark:border-white/10 rounded-xl p-6 text-center hover:border-[#0ea5e9] transition-colors bg-slate-100 dark:bg-white/5 font-mono">
              <UploadCloud className="size-icon-state mx-auto text-[#0ea5e9] mb-2 opacity-70" />
              <p className="text-xs text-slate-700 dark:text-slate-300 font-medium mb-1">Drag & drop files or click to browse</p>
              <p className="text-[11px] text-slate-500 mb-3">Supports PDF, PNG, JPG (Max 10MB per file)</p>
              <input
                type="file"
                multiple
                accept=".pdf,.jpg,.jpeg,.png"
                onChange={handleCertificateUpload}
                className="hidden"
                id="cert-upload-input"
              />
              <label htmlFor="cert-upload-input">
                <Button variant="secondary" size="sm" type="button" className="cursor-pointer" onClick={() => document.getElementById('cert-upload-input')?.click()}>
                  Browse Files
                </Button>
              </label>
            </div>
          </GlassCard>

          <GlassCard className={`overflow-hidden ${cardToneClass}`}>
            <DataTable<UploadedCertificate & Record<string, unknown>>
              data={certificates as Array<UploadedCertificate & Record<string, unknown>>}
              columns={[
                { key: 'name', header: 'File Name', render: (row: UploadedCertificate) => <span className="font-medium text-slate-900 dark:text-white font-mono">{row.name}</span> },
                { key: 'sizeKb', header: 'Size', render: (row: UploadedCertificate) => <span className="font-mono text-slate-600 dark:text-slate-300">{row.sizeKb} KB</span> },
                { key: 'uploadedAt', header: 'Uploaded', render: (row: UploadedCertificate) => <span className="font-mono text-slate-600 dark:text-slate-300">{new Date(row.uploadedAt).toLocaleDateString()}</span> },
                {
                  key: 'action',
                  header: 'Action',
                  render: (row: UploadedCertificate) => (
                    <button
                      type="button"
                      onClick={() => handleRemoveCertificate(row.id)}
                      className="text-xs text-rose-500 hover:underline flex items-center gap-1 cursor-pointer font-mono"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      Remove
                    </button>
                  ),
                },
              ]}
              emptyMessage="No offline certificate files uploaded to vault yet."
            />
          </GlassCard>
        </div>
      )}
    </div>
  );
}
