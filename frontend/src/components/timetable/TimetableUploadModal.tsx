import { useState, useCallback } from 'react';
import { useDropzone } from 'react-dropzone';
import Modal from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { Upload, FileSpreadsheet, AlertCircle, CheckCircle, X } from 'lucide-react';
import { parseTimetableExcel, convertToApiFormat } from '@/utils/timetableParser';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import toast from 'react-hot-toast';

interface TimetableUploadModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: () => void;
}

export const TimetableUploadModal = ({ isOpen, onClose, onSuccess }: TimetableUploadModalProps) => {
  const [file, setFile] = useState<File | null>(null);
  const [isUploading, setIsUploading] = useState(false);
  const [parseResult, setParseResult] = useState<{
    success: boolean;
    count: number;
    message: string;
  } | null>(null);

  const onDrop = useCallback((acceptedFiles: File[]) => {
    if (acceptedFiles.length > 0) {
      setFile(acceptedFiles[0]);
      setParseResult(null);
    }
  }, []);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: {
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': ['.xlsx'],
      'application/vnd.ms-excel': ['.xls'],
    },
    multiple: false,
  });

  const handleUpload = async () => {
    if (!file) return;

    setIsUploading(true);
    setParseResult(null);

    try {
      // Parse the Excel file
      const parsedSlots = await parseTimetableExcel(file);
      
      if (parsedSlots.length === 0) {
        setParseResult({
          success: false,
          count: 0,
          message: 'No timetable data found in the file. Please check the file format.',
        });
        setIsUploading(false);
        return;
      }

      // Convert to API format
      const apiSlots = convertToApiFormat(parsedSlots);

      // Upload to backend
      await api.post(ENDPOINTS.TIMETABLE.UPLOAD, { slots: apiSlots });

      setParseResult({
        success: true,
        count: apiSlots.length,
        message: `Successfully uploaded ${apiSlots.length} timetable slots!`,
      });

      toast.success(`Timetable uploaded successfully! ${apiSlots.length} slots added.`);
      
      // Call success callback after a short delay
      setTimeout(() => {
        onSuccess?.();
        handleClose();
      }, 2000);
    } catch (error) {
      console.error('Timetable upload error:', error);
      const err = error as { response?: { data?: { message?: string } }; message?: string };
      setParseResult({
        success: false,
        count: 0,
        message: err.response?.data?.message || err.message || 'Failed to upload timetable',
      });
      toast.error('Failed to upload timetable');
    } finally {
      setIsUploading(false);
    }
  };

  const handleClose = () => {
    setFile(null);
    setParseResult(null);
    onClose();
  };

  return (
    <Modal isOpen={isOpen} onClose={handleClose} title="Import Timetable">
      <div className="space-y-6">
        {/* Instructions */}
        <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
          <h4 className="font-semibold text-black mb-2 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-blue-600" />
            File Format Requirements
          </h4>
          <ul className="text-sm text-slate-700 space-y-1 ml-6 list-disc">
            <li>Excel file (.xlsx or .xls)</li>
            <li>Each sheet should be named: BRANCH-YEAR-SECTION (e.g., "CS-1-A", "AI-2-B")</li>
            <li>First row should contain day names (Mon, Tue, Wed, etc.)</li>
            <li>First column should contain period numbers or time slots</li>
            <li>Cells should contain subject codes or names</li>
            <li>Mark lab sessions with "LAB" or "Practical" in the cell</li>
          </ul>
        </div>

        {/* Dropzone */}
        <div
          {...getRootProps()}
          className={`
            border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-all
            ${isDragActive 
              ? 'border-blue-500 bg-blue-50' 
              : 'border-slate-300 hover:border-blue-400 hover:bg-slate-50'
            }
          `}
        >
          <input {...getInputProps()} />
          <div className="flex flex-col items-center gap-3">
            {file ? (
              <>
                <FileSpreadsheet className="w-12 h-12 text-green-600" />
                <div>
                  <p className="font-medium text-black">{file.name}</p>
                  <p className="text-sm text-slate-600">
                    {(file.size / 1024).toFixed(2)} KB
                  </p>
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    setFile(null);
                    setParseResult(null);
                  }}
                  className="text-sm text-red-600 hover:text-red-700 flex items-center gap-1"
                >
                  <X className="w-4 h-4" />
                  Remove file
                </button>
              </>
            ) : (
              <>
                <Upload className="w-12 h-12 text-slate-400" />
                <div>
                  <p className="font-medium text-black">
                    {isDragActive ? 'Drop the file here' : 'Drag & drop your timetable file'}
                  </p>
                  <p className="text-sm text-slate-600 mt-1">
                    or click to browse
                  </p>
                </div>
              </>
            )}
          </div>
        </div>

        {/* Parse Result */}
        {parseResult && (
          <div
            className={`
              rounded-lg p-4 flex items-start gap-3
              ${parseResult.success 
                ? 'bg-green-50 border border-green-200' 
                : 'bg-red-50 border border-red-200'
              }
            `}
          >
            {parseResult.success ? (
              <CheckCircle className="w-5 h-5 text-green-600 shrink-0 mt-0.5" />
            ) : (
              <AlertCircle className="w-5 h-5 text-red-600 shrink-0 mt-0.5" />
            )}
            <div className="flex-1">
              <p className={`font-medium ${parseResult.success ? 'text-green-900' : 'text-red-900'}`}>
                {parseResult.success ? 'Success!' : 'Error'}
              </p>
              <p className={`text-sm mt-1 ${parseResult.success ? 'text-green-700' : 'text-red-700'}`}>
                {parseResult.message}
              </p>
            </div>
          </div>
        )}

        {/* Actions */}
        <div className="flex justify-end gap-3 pt-4 border-t border-slate-200">
          <Button variant="secondary" onClick={handleClose} disabled={isUploading}>
            Cancel
          </Button>
          <Button
            onClick={handleUpload}
            disabled={!file || isUploading}
            className="min-w-[120px]"
          >
            {isUploading ? (
              <>
                <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin mr-2" />
                Uploading...
              </>
            ) : (
              <>
                <Upload className="w-4 h-4 mr-2" />
                Upload
              </>
            )}
          </Button>
        </div>
      </div>
    </Modal>
  );
};
