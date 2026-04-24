import type { ChangeEvent } from 'react';
import GlassCard from '@/components/ui/GlassCard';
import DataTable from '@/components/ui/DataTable';
import type { UploadedCertificate } from '../types';

interface CertificatesSectionProps {
  certificates: UploadedCertificate[];
  setCertificates: React.Dispatch<React.SetStateAction<UploadedCertificate[]>>;
  cardToneClass: string;
  removeActionClass: string;
}

export function CertificatesSection({
  certificates,
  setCertificates,
  cardToneClass,
  removeActionClass,
}: CertificatesSectionProps) {
  const handleCertificateUpload = (event: ChangeEvent<HTMLInputElement>) => {
    const files = event.target.files;
    if (!files?.length) return;

    const next = Array.from(files).map<UploadedCertificate>((file) => ({
      id: `${file.name}-${file.lastModified}`,
      name: file.name,
      type: file.type || 'application/octet-stream',
      sizeKb: Math.round(file.size / 1024),
      uploadedAt: new Date().toISOString(),
    }));

    setCertificates((prev) => {
      const existing = new Set(prev.map((row) => row.id));
      return [...prev, ...next.filter((row) => !existing.has(row.id))];
    });

    event.currentTarget.value = '';
  };

  const handleRemoveCertificate = (id: string) => {
    setCertificates((prev) => prev.filter((row) => row.id !== id));
  };

  return (
    <div className="space-y-4">
      <GlassCard className={`p-4 ${cardToneClass}`}>
        <h3 className="font-sora font-semibold text-primary mb-2">Upload Certificates</h3>
        <p className="text-xs text-muted mb-3">
          Upload participation, internship, or course certificates (PDF/JPG/PNG).
        </p>
        <input
          type="file"
          multiple
          accept=".pdf,.jpg,.jpeg,.png"
          onChange={handleCertificateUpload}
          className="block w-full text-sm text-muted file:mr-4 file:rounded-lg file:border-0 file:bg-cyan/20 file:px-4 file:py-2 file:text-cyan"
        />
      </GlassCard>

      <DataTable<UploadedCertificate & Record<string, unknown>>
        data={certificates as Array<UploadedCertificate & Record<string, unknown>>}
        theme="dark"
        columns={[
          { key: 'name', header: 'File Name' },
          {
            key: 'type',
            header: 'Type',
            render: (row: UploadedCertificate) => row.type.split('/').pop()?.toUpperCase() ?? 'FILE',
          },
          { key: 'sizeKb', header: 'Size (KB)' },
          {
            key: 'uploadedAt',
            header: 'Uploaded At',
            render: (row: UploadedCertificate) => new Date(row.uploadedAt).toLocaleString(),
          },
          {
            key: 'action',
            header: 'Action',
            render: (row: UploadedCertificate) => (
              <button
                type="button"
                onClick={() => handleRemoveCertificate(row.id)}
                className={removeActionClass}
              >
                Remove
              </button>
            ),
          },
        ]}
        emptyMessage="No certificates uploaded yet."
      />
    </div>
  );
}
