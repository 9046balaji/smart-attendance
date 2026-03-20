import { useState, useRef, useEffect, useCallback } from 'react';
import { useQuery } from '@tanstack/react-query';
import { format } from 'date-fns';
import { useDropzone } from 'react-dropzone';
import {
  Users, CheckCircle, AlertCircle, ShieldCheck,
  Search, Camera, UploadCloud, X, FileSpreadsheet,
  RefreshCw, Check
} from 'lucide-react';

// --- TYPES ---
interface Student {
  id: string;
  name: string;
  rollNumber: string;
  department: string;
  year: number;
  section: string;
  faceEnrolled: boolean;
  consentGiven: boolean;
  enrolledAt: string | null;
}

interface StudentStats {
  total: number;
  enrolled: number;
  pending: number;
  consentGiven: number;
}

// --- MOCK API ---
const fetchStudents = async (): Promise<Student[]> => {
  return [
    { id: '1', name: 'Rahul Sharma', rollNumber: '241FA18002', department: 'AI', year: 1, section: 'A', faceEnrolled: true, consentGiven: true, enrolledAt: '2025-08-12T10:00:00Z' },
    { id: '2', name: 'Priya Patel', rollNumber: '231FA04015', department: 'CS', year: 2, section: 'B', faceEnrolled: false, consentGiven: true, enrolledAt: null },
    { id: '3', name: 'Amit Kumar', rollNumber: '221FA05120', department: 'IT', year: 3, section: 'C', faceEnrolled: false, consentGiven: false, enrolledAt: null },
  ];
};

const fetchStats = async (): Promise<StudentStats> => {
  return { total: 4500, enrolled: 3200, pending: 1300, consentGiven: 4100 };
};

// --- COMPONENTS ---

// 1. Face Enrollment Modal
const FaceEnrollmentModal = ({ student, onClose }: { student: Student, onClose: () => void }) => {
  const [tab, setTab] = useState<'camera' | 'upload'>('camera');
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [error, setError] = useState<string>('');
  const [capturedImage, setCapturedImage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [success, setSuccess] = useState(false);

  // Upload state
  const onDrop = useCallback((acceptedFiles: File[]) => {
    if (acceptedFiles.length > 0) {
      const file = acceptedFiles[0];
      const previewUrl = URL.createObjectURL(file);
      setCapturedImage(previewUrl);
    }
  }, []);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({ 
    onDrop, 
    accept: { 'image/jpeg': [], 'image/png': [], 'image/webp': [] }, 
    maxFiles: 1,
    maxSize: 5 * 1024 * 1024 
  });

  const startCamera = async () => {
    try {
      const mediaStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user' } });
      setStream(mediaStream);
      if (videoRef.current) {
        videoRef.current.srcObject = mediaStream;
      }
      setError('');
    } catch (err) {
      setError('Camera access denied or unavailable. Please check permissions.');
    }
  };

  const stopCamera = () => {
    if (stream) {
      stream.getTracks().forEach(track => track.stop());
      setStream(null);
    }
  };

  useEffect(() => {
    if (tab === 'camera' && !capturedImage) {
      startCamera();
    } else {
      stopCamera();
    }
    return () => stopCamera();
  }, [tab, capturedImage]);

  const captureFrame = () => {
    if (videoRef.current && canvasRef.current) {
      const video = videoRef.current;
      const canvas = canvasRef.current;
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      const ctx = canvas.getContext('2d');
      if (ctx) {
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
        setCapturedImage(canvas.toDataURL('image/jpeg'));
        stopCamera();
      }
    }
  };

  const submitFace = async () => {
    setIsSubmitting(true);
    // Mock API Call: const blob = await (await fetch(capturedImage!)).blob(); formData ...
    setTimeout(() => {
      setIsSubmitting(false);
      setSuccess(true);
      setTimeout(() => onClose(), 2000);
    }, 1500);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#0a0f1e]/80 backdrop-blur-sm p-4">
      <div className="bg-[#0d1530] w-full max-w-xl rounded-2xl border border-[rgba(255,255,255,0.08)] shadow-2xl overflow-hidden flex flex-col">
        <div className="flex justify-between items-center p-6 border-b border-[rgba(255,255,255,0.08)]">
          <div>
            <h2 className="text-xl font-['Sora'] font-semibold text-white">Enroll Face</h2>
            <p className="text-sm text-[#94a3b8]">{student.name} ({student.rollNumber})</p>
          </div>
          <button onClick={onClose} className="text-[#94a3b8] hover:text-white transition-colors"><X /></button>
        </div>

        {success ? (
          <div className="p-12 flex flex-col items-center justify-center text-center">
            <div className="w-20 h-20 bg-[#10b981]/20 rounded-full flex items-center justify-center text-[#10b981] mb-4">
              <Check size={40} />
            </div>
            <h3 className="text-xl font-['Sora'] font-semibold text-[#10b981]">Face Enrolled Successfully</h3>
          </div>
        ) : (
          <>
            <div className="flex px-6 pt-4 gap-6 border-b border-[rgba(255,255,255,0.08)]">
              <button onClick={() => { setTab('camera'); setCapturedImage(null); }} className={`pb-3 font-medium transition-colors ${tab === 'camera' ? 'text-[#00d4ff] border-b-2 border-[#00d4ff]' : 'text-[#94a3b8] hover:text-white'}`}>Camera Capture</button>
              <button onClick={() => { setTab('upload'); setCapturedImage(null); }} className={`pb-3 font-medium transition-colors ${tab === 'upload' ? 'text-[#00d4ff] border-b-2 border-[#00d4ff]' : 'text-[#94a3b8] hover:text-white'}`}>Upload Photo</button>
            </div>

            <div className="p-6 flex-1 flex flex-col items-center">
              {tab === 'camera' && (
                <div className="w-full flex flex-col items-center">
                  <div className="relative w-[300px] h-[300px] rounded-full overflow-hidden bg-[#111827] border-4 border-[rgba(255,255,255,0.08)] flex items-center justify-center mb-6">
                    {error ? (
                      <div className="text-[#ef4444] text-center p-4"><AlertCircle className="mx-auto mb-2" /> {error}</div>
                    ) : capturedImage ? (
                      <img src={capturedImage} alt="Captured" className="w-full h-full object-cover" />
                    ) : (
                      <video ref={videoRef} autoPlay playsInline muted className="w-full h-full object-cover transform -scale-x-100" />
                    )}
                    <canvas ref={canvasRef} className="hidden" />
                    {isSubmitting && <div className="absolute inset-0 bg-[#0a0f1e]/60 flex items-center justify-center"><RefreshCw className="animate-spin text-[#00d4ff]" size={32} /></div>}
                  </div>
                  
                  {!capturedImage && !error && (
                    <button onClick={captureFrame} className="flex items-center gap-2 bg-[#00d4ff] text-[#0a0f1e] px-6 py-2.5 rounded-full font-medium hover:bg-[#00b3d8]">
                      <Camera size={18} /> Capture Photo
                    </button>
                  )}
                  {capturedImage && (
                    <div className="flex gap-4">
                      <button onClick={() => { setCapturedImage(null); startCamera(); }} disabled={isSubmitting} className="px-6 py-2.5 rounded-full bg-[#111827] text-white hover:bg-[rgba(255,255,255,0.08)] border border-[rgba(255,255,255,0.08)]">Retake</button>
                      <button onClick={submitFace} disabled={isSubmitting} className="px-6 py-2.5 rounded-full bg-[#10b981] text-white hover:bg-[#0d9468] flex items-center gap-2">
                        {isSubmitting ? 'Saving...' : 'Confirm'}
                      </button>
                    </div>
                  )}
                </div>
              )}

              {tab === 'upload' && (
                <div className="w-full flex flex-col items-center">
                  {capturedImage ? (
                    <div className="flex flex-col items-center">
                       <div className="w-[300px] h-[300px] rounded-full overflow-hidden bg-[#111827] border-4 border-[#00d4ff]/30 mb-6">
                         <img src={capturedImage} alt="Preview" className="w-full h-full object-cover" />
                       </div>
                       <div className="flex gap-4">
                        <button onClick={() => setCapturedImage(null)} disabled={isSubmitting} className="px-6 py-2.5 rounded-full bg-[#111827] text-white hover:bg-[rgba(255,255,255,0.08)]">Clear</button>
                        <button onClick={submitFace} disabled={isSubmitting} className="px-6 py-2.5 rounded-full bg-[#10b981] text-white hover:bg-[#0d9468]">
                          {isSubmitting ? 'Uploading...' : 'Confirm Upload'}
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div {...getRootProps()} className={`w-full h-[300px] border-2 border-dashed rounded-2xl flex flex-col items-center justify-center cursor-pointer transition-colors ${isDragActive ? 'border-[#00d4ff] bg-[#00d4ff]/5' : 'border-[rgba(255,255,255,0.15)] bg-[#111827] hover:border-[rgba(255,255,255,0.3)]'}`}>
                      <input {...getInputProps()} />
                      <UploadCloud size={48} className="text-[#94a3b8] mb-4" />
                      <p className="text-white font-medium mb-2">Drag image here or click to browse</p>
                      <p className="text-sm text-[#94a3b8]">Supports JPG, PNG, WEBP (Max 5MB)</p>
                    </div>
                  )}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
};

// 2. Student List Tab
const StudentListTab = ({ onEnrollFace }: { onEnrollFace: (s: Student) => void }) => {
  const { data: stats } = useQuery({ queryKey: ['studentStats'], queryFn: fetchStats });
  const { data: students = [] } = useQuery({ queryKey: ['students'], queryFn: fetchStudents });
  
  const [searchTerm, setSearchTerm] = useState('');

  return (
    <div className="space-y-6">
      {/* Stats Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: 'Total Students', value: stats?.total || 0, icon: <Users size={24} className="text-[#00d4ff]" />, bg: 'rgba(0, 212, 255, 0.1)' },
          { label: 'Face Enrolled', value: `${stats?.enrolled || 0} (${Math.round(((stats?.enrolled||0)/(stats?.total||1))*100)}%)`, icon: <CheckCircle size={24} className="text-[#10b981]" />, bg: 'rgba(16, 185, 129, 0.1)' },
          { label: 'Pending Face', value: stats?.pending || 0, icon: <Camera size={24} className="text-[#f59e0b]" />, bg: 'rgba(245, 158, 11, 0.1)' },
          { label: 'Consent Given', value: stats?.consentGiven || 0, icon: <ShieldCheck size={24} className="text-[#7c3aed]" />, bg: 'rgba(124, 58, 237, 0.1)' },
        ].map((stat, i) => (
          <div key={i} className="p-5 rounded-2xl flex items-center justify-between" style={{ background: 'rgba(255,255,255,0.04)', border: '1px solid rgba(255,255,255,0.08)', backdropFilter: 'blur(20px)' }}>
            <div>
              <p className="text-[#94a3b8] text-sm mb-1">{stat.label}</p>
              <h3 className="text-2xl font-['Sora'] font-semibold text-white">{stat.value}</h3>
            </div>
            <div className="w-12 h-12 rounded-xl flex items-center justify-center" style={{ backgroundColor: stat.bg }}>
              {stat.icon}
            </div>
          </div>
        ))}
      </div>

      {/* Filter Bar */}
      <div className="p-4 rounded-2xl flex flex-wrap gap-4 items-center justify-between" style={{ background: 'rgba(255,255,255,0.04)', border: '1px solid rgba(255,255,255,0.08)' }}>
        <div className="flex gap-4 items-center flex-wrap">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-[#94a3b8]" size={16} />
            <input type="text" placeholder="Search ID or Name" className="pl-9 pr-4 py-2 bg-[#111827] border border-[rgba(255,255,255,0.08)] rounded-md focus:border-[#00d4ff] outline-none text-white text-sm" value={searchTerm} onChange={(e) => setSearchTerm(e.target.value)} />
          </div>
          <select className="bg-[#111827] border border-[rgba(255,255,255,0.08)] rounded-md px-3 py-2 text-white text-sm outline-none">
            <option>All Departments</option>
            <option>Computer Science (CS)</option>
            <option>Artificial Intelligence (AI)</option>
          </select>
          <select className="bg-[#111827] border border-[rgba(255,255,255,0.08)] rounded-md px-3 py-2 text-white text-sm outline-none">
            <option>All Years</option>
            <option>Year 1</option>
            <option>Year 2</option>
          </select>
        </div>
      </div>

      {/* Data Table */}
      <div className="overflow-x-auto rounded-2xl" style={{ background: 'rgba(255,255,255,0.04)', border: '1px solid rgba(255,255,255,0.08)' }}>
        <table className="w-full text-left border-collapse min-w-[800px]">
          <thead>
            <tr className="border-b border-[rgba(255,255,255,0.08)] text-[#94a3b8] text-sm">
              <th className="p-4 font-medium font-['Sora']">Student</th>
              <th className="p-4 font-medium font-['Sora']">Dept / Batch</th>
              <th className="p-4 font-medium font-['Sora']">Face Status</th>
              <th className="p-4 font-medium font-['Sora']">Consent</th>
              <th className="p-4 font-medium font-['Sora']">Enrolled At</th>
              <th className="p-4 font-medium font-['Sora'] text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {students.map(student => (
              <tr key={student.id} className="border-b border-[rgba(255,255,255,0.04)] hover:bg-[rgba(255,255,255,0.02)] transition-colors">
                <td className="p-4 flex items-center gap-3">
                  <div className={`w-10 h-10 rounded-full flex items-center justify-center text-sm font-semibold border-2 ${student.faceEnrolled ? 'border-[#10b981] bg-[#10b981]/10 text-[#10b981]' : 'border-[rgba(255,255,255,0.1)] bg-[#111827] text-[#94a3b8]'}`}>
                    {student.faceEnrolled ? student.name.substring(0,2).toUpperCase() : '?'}
                  </div>
                  <div>
                    <div className="font-medium text-white">{student.name}</div>
                    <div className="text-xs text-[#94a3b8]">{student.rollNumber}</div>
                  </div>
                </td>
                <td className="p-4 text-sm text-[#e2e8f0]">
                  {student.department} • Y{student.year} • Sec {student.section}
                </td>
                <td className="p-4">
                  <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium ${student.faceEnrolled ? 'bg-[#10b981]/10 text-[#10b981]' : 'bg-[#f59e0b]/10 text-[#f59e0b]'}`}>
                    {student.faceEnrolled ? <><Camera size={12} /> Enrolled</> : 'Pending'}
                  </span>
                </td>
                <td className="p-4">
                  <span className={`inline-flex px-2 py-1 rounded text-xs ${student.consentGiven ? 'bg-[#7c3aed]/20 text-[#7c3aed]' : 'bg-[rgba(255,255,255,0.1)] text-[#94a3b8]'}`}>
                    {student.consentGiven ? 'Given' : 'Pending'}
                  </span>
                </td>
                <td className="p-4 text-sm text-[#94a3b8]">
                  {student.enrolledAt ? format(new Date(student.enrolledAt), 'MMM dd, yyyy') : '—'}
                </td>
                <td className="p-4 text-right">
                  <button onClick={() => onEnrollFace(student)} className="px-3 py-1.5 rounded-lg text-sm font-medium text-[#00d4ff] hover:bg-[#00d4ff]/10 transition-colors border border-transparent hover:border-[#00d4ff]/30">
                    {student.faceEnrolled ? 'Re-enroll Face' : 'Enroll Face'}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

// 3. Import Students Tab
const ImportStudentsTab = () => {
  const [file, setFile] = useState<File | null>(null);
  
  const onDrop = useCallback((acceptedFiles: File[]) => {
    if (acceptedFiles.length > 0) setFile(acceptedFiles[0]);
  }, []);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: { 'text/csv': ['.csv'], 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'] },
    maxSize: 10 * 1024 * 1024
  });

  return (
    <div className="space-y-6">
      {!file ? (
        <div {...getRootProps()} className={`w-full py-20 border-2 border-dashed rounded-3xl flex flex-col items-center justify-center cursor-pointer transition-all ${isDragActive ? 'border-[#00d4ff] bg-[#00d4ff]/5' : 'border-[#00d4ff]/30 bg-[#111827] hover:border-[#00d4ff]/50 hover:bg-[#111827]/80'}`}>
          <input {...getInputProps()} />
          <div className="w-20 h-20 bg-[#00d4ff]/10 rounded-full flex items-center justify-center mb-6 shadow-[0_0_30px_rgba(0,212,255,0.1)]">
            <FileSpreadsheet size={40} className="text-[#00d4ff]" />
          </div>
          <h3 className="text-2xl font-['Sora'] font-semibold text-white mb-2">Upload Roster</h3>
          <p className="text-[#94a3b8] mb-6">Drag & drop your Excel or CSV file here</p>
          <div className="bg-[rgba(255,255,255,0.04)] px-4 py-3 rounded-lg border border-[rgba(255,255,255,0.08)] max-w-lg text-center text-sm text-[#e2e8f0]">
            <span className="text-[#f59e0b] font-medium">VFSTR AIML Format required:</span> <br/> 
            Columns must include <code className="text-[#00d4ff] bg-[#00d4ff]/10 px-1 rounded">Reg.No</code>, <code className="text-[#00d4ff] bg-[#00d4ff]/10 px-1 rounded">Name</code>, <code className="text-[#00d4ff] bg-[#00d4ff]/10 px-1 rounded">Dept</code>, <code className="text-[#00d4ff] bg-[#00d4ff]/10 px-1 rounded">Year</code>, <code className="text-[#00d4ff] bg-[#00d4ff]/10 px-1 rounded">Section</code>
          </div>
        </div>
      ) : (
        <div className="bg-[#111827] rounded-2xl border border-[rgba(255,255,255,0.08)] p-6">
          <div className="flex justify-between items-center mb-6 pb-6 border-b border-[rgba(255,255,255,0.08)]">
            <div>
              <h3 className="text-xl font-['Sora'] font-semibold text-white mb-1">Previewing: {file.name}</h3>
              <p className="text-sm text-[#94a3b8]">{(file.size / 1024).toFixed(2)} KB • 120 rows detected</p>
            </div>
            <button onClick={() => setFile(null)} className="text-sm text-[#ef4444] px-4 py-2 bg-[#ef4444]/10 rounded-lg hover:bg-[#ef4444]/20 transition-colors">Discard Draft</button>
          </div>
          
          <div className="overflow-x-auto mb-6">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="text-[#94a3b8] border-b border-[rgba(255,255,255,0.08)]">
                  <th className="pb-3 p-2">Column 1 <span className="block mt-1 text-xs text-[#10b981]">Mapped: Reg.No</span></th>
                  <th className="pb-3 p-2">Column 2 <span className="block mt-1 text-xs text-[#10b981]">Mapped: Name</span></th>
                  <th className="pb-3 p-2">Column 3 <span className="block mt-1 text-xs text-[#10b981]">Mapped: Dept</span></th>
                </tr>
              </thead>
              <tbody className="text-[#e2e8f0]">
                <tr><td className="py-3 p-2 border-b border-[rgba(255,255,255,0.04)]">241FA18002</td><td className="py-3 p-2 border-b border-[rgba(255,255,255,0.04)]">Rahul Sharma</td><td className="py-3 p-2 border-b border-[rgba(255,255,255,0.04)]">AI</td></tr>
                <tr><td className="py-3 p-2 border-b border-[rgba(255,255,255,0.04)]">231FA04015</td><td className="py-3 p-2 border-b border-[rgba(255,255,255,0.04)]">Priya Patel</td><td className="py-3 p-2 border-b border-[rgba(255,255,255,0.04)]">CS</td></tr>
              </tbody>
            </table>
          </div>

          <div className="flex justify-end gap-4">
             <button className="bg-[#7c3aed] hover:bg-[#6d28d9] text-white px-6 py-2.5 rounded-lg font-medium shadow-[0_0_15px_rgba(124,58,237,0.3)] transition-all">
               Import 120 Students
             </button>
          </div>
        </div>
      )}
    </div>
  );
};

// 4. Enrollment Status Tab
const FaceEnrollmentStatusTab = () => {
  return (
    <div className="space-y-8">
      {/* Progress Bar overall */}
      <div className="p-6 rounded-2xl" style={{ background: 'rgba(255,255,255,0.04)', border: '1px solid rgba(255,255,255,0.08)' }}>
        <h3 className="text-lg font-['Sora'] font-semibold text-white mb-2">Overall Enrollment Progress</h3>
        <div className="flex justify-between text-sm text-[#94a3b8] mb-3">
          <span>3,200 Enrolled</span>
          <span>4,500 Total (71%)</span>
        </div>
        <div className="w-full h-3 bg-[#111827] rounded-full overflow-hidden border border-[rgba(255,255,255,0.05)]">
          <div className="h-full bg-gradient-to-r from-[#00d4ff] to-[#7c3aed]" style={{ width: '71%' }}></div>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
        {/* Left: Enrolled */}
        <div>
          <h3 className="text-xl font-['Sora'] font-semibold text-[#10b981] mb-4 flex items-center gap-2">
            <CheckCircle size={20} /> Enrolled (Recent)
          </h3>
          <div className="space-y-3">
            {[1,2,3].map(i => (
               <div key={`enrolled-${i}`} className="p-4 rounded-xl flex justify-between items-center bg-[#111827] border border-[rgba(255,255,255,0.04)]">
                 <div>
                   <p className="text-white font-medium">Rahul Sharma <span className="text-xs text-[#94a3b8] ml-2">241FA1800{i}</span></p>
                   <p className="text-xs text-[#94a3b8] mt-0.5">Aug {10+i}, 2025 • Dept: AI</p>
                 </div>
                 <div className="w-10 h-10 rounded-full border-2 border-[#10b981] overflow-hidden bg-[#10b981]/10 flex items-center justify-center text-[#10b981] font-medium text-sm">
                   RS
                 </div>
               </div>
            ))}
          </div>
        </div>

        {/* Right: Pending */}
        <div>
           <h3 className="text-xl font-['Sora'] font-semibold text-[#f59e0b] mb-4 flex items-center gap-2">
             <AlertCircle size={20} /> Pending Action
           </h3>
           <div className="space-y-3">
            {[1,2,3,4].map(i => (
               <div key={`pending-${i}`} className="p-4 rounded-xl flex justify-between items-center bg-[#111827] border border-dashed border-[#f59e0b]/30 relative overflow-hidden">
                 <div className="absolute left-0 top-0 bottom-0 w-1 bg-[#f59e0b]"></div>
                 <div className="pl-2">
                   <p className="text-white font-medium">Student Name <span className="text-xs text-[#94a3b8] ml-2">231FA0401{i}</span></p>
                   <p className="text-xs text-[#f59e0b] mt-0.5">Missing biometric data</p>
                 </div>
                 <button className="text-xs bg-[#f59e0b]/10 text-[#f59e0b] px-3 py-1.5 rounded-lg hover:bg-[#f59e0b]/20 font-medium">Alert Dept</button>
               </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};

// --- MAIN PAGE COMPONENT ---
export default function Students() {
  const [activeTab, setActiveTab] = useState<'list' | 'import' | 'status'>('list');
  const [enrollingStudent, setEnrollingStudent] = useState<Student | null>(null);

  const tabs = [
    { id: 'list', label: 'Student List', icon: <Users size={18} /> },
    { id: 'import', label: 'Import Students', icon: <UploadCloud size={18} /> },
    { id: 'status', label: 'Face Enrollment Status', icon: <Camera size={18} /> },
  ] as const;

  return (
    <div className="min-h-screen bg-[#0a0f1e] text-white font-['DM_Sans'] p-6">
      <div className="mb-8">
        <h1 className="text-3xl font-['Sora'] font-semibold mb-6">Student Management</h1>
        
        {/* Tab Navigation */}
        <div className="flex gap-2 border-b border-[rgba(255,255,255,0.08)]">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-2 px-6 py-3 font-medium text-sm transition-all relative ${
                activeTab === tab.id ? 'text-[#00d4ff]' : 'text-[#94a3b8] hover:text-[#e2e8f0] hover:bg-[rgba(255,255,255,0.02)]'
              }`}
            >
              {tab.icon}
              {tab.label}
              {activeTab === tab.id && (
                <span className="absolute bottom-0 left-0 right-0 h-0.5 bg-[#00d4ff] shadow-[0_-2px_10px_rgba(0,212,255,0.5)]"></span>
              )}
            </button>
          ))}
        </div>
      </div>

      <div className="mt-6">
        {activeTab === 'list' && <StudentListTab onEnrollFace={setEnrollingStudent} />}
        {activeTab === 'import' && <ImportStudentsTab />}
        {activeTab === 'status' && <FaceEnrollmentStatusTab />}
      </div>

      {enrollingStudent && (
        <FaceEnrollmentModal student={enrollingStudent} onClose={() => setEnrollingStudent(null)} />
      )}
    </div>
  );
}
