import { useState } from 'react';
import { motion } from 'framer-motion';
import { CreditCard, DollarSign, CheckCircle2, Clock, ShieldCheck, Download, Receipt } from 'lucide-react';
import GlassCard from '@/components/ui/GlassCard';
import MetricCard from '@/components/ui/MetricCard';
import Badge from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import DataTable from '@/components/ui/DataTable';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import type { StudentFeeDues, FeeLedgerEntry } from '@/api/adapters';
import toast from 'react-hot-toast';

interface FeesSectionProps {
  feeData: StudentFeeDues | undefined;
  isLoading: boolean;
  cardToneClass: string;
  inputClass: string;
  refetchFees?: () => void;
}

export function FeesSection({ feeData, isLoading, cardToneClass, inputClass, refetchFees }: FeesSectionProps) {
  const [showPayModal, setShowPayModal] = useState(false);
  const [payAmount, setPayAmount] = useState<number>(feeData?.due_amount || 0);
  const [payMode, setPayMode] = useState<string>('UPI');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const dues = feeData || {
    tuition_fee: 45000,
    exam_fee: 2500,
    other_fee: 1500,
    total_fee: 49000,
    paid_amount: 35000,
    due_amount: 14000,
    status: 'PARTIAL_DUE',
    payment_history: [
      {
        id: 1,
        receipt_no: 'REC-2026-8801',
        payment_date: '2026-06-15',
        amount: 35000,
        payment_mode: 'UPI',
        status: 'SUCCESS',
      },
    ],
  };

  const handlePayment = async () => {
    if (payAmount <= 0) {
      toast.error('Please enter a valid payment amount');
      return;
    }
    setIsSubmitting(true);
    try {
      await api.post(ENDPOINTS.STUDENT_PORTAL.FEES_PAY, {
        amount: payAmount,
        mode: payMode,
      });
      toast.success(`Payment of ₹${payAmount.toLocaleString()} successful!`);
      setShowPayModal(false);
      if (refetchFees) refetchFees();
    } catch {
      toast.error('Payment processing failed. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-sora font-bold text-primary flex items-center gap-2">
            <CreditCard className="w-5 h-5 text-cyan-400" />
            Fee Dues & Payment Ledger
          </h2>
          <p className="text-xs text-muted mt-0.5">Academic Session 2025-2026</p>
        </div>
        <Button
          variant="primary"
          size="sm"
          onClick={() => {
            setPayAmount(dues.due_amount);
            setShowPayModal(true);
          }}
          disabled={dues.due_amount <= 0}
          className="cursor-pointer"
        >
          <DollarSign className="w-4 h-4 mr-2" />
          {dues.due_amount > 0 ? `Pay Dues (₹${dues.due_amount.toLocaleString()})` : 'All Dues Cleared'}
        </Button>
      </div>

      {/* Metrics Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="Total Academic Fee"
          value={`₹${dues.total_fee.toLocaleString()}`}
          icon={<CreditCard className="w-full h-full" />}
          glow="cyan"
          loading={isLoading}
          subtitle="Tuition, Lab & Exam Fees"
        />
        <MetricCard
          title="Amount Paid"
          value={`₹${dues.paid_amount.toLocaleString()}`}
          icon={<CheckCircle2 className="w-full h-full" />}
          glow="green"
          loading={isLoading}
          subtitle="Cleared amount"
        />
        <MetricCard
          title="Pending Dues"
          value={`₹${dues.due_amount.toLocaleString()}`}
          icon={<Clock className="w-full h-full" />}
          glow={dues.due_amount > 0 ? 'red' : 'green'}
          loading={isLoading}
          subtitle={dues.due_amount > 0 ? 'Due before exam hall ticket' : 'Zero balance'}
        />
        <MetricCard
          title="Clearance Status"
          value={dues.due_amount === 0 ? 'CLEARED' : 'PENDING'}
          icon={<ShieldCheck className="w-full h-full" />}
          glow={dues.due_amount === 0 ? 'green' : 'amber'}
          loading={isLoading}
          subtitle="Exam clearance verification"
        />
      </div>

      {/* Detailed Fee Breakdown Card */}
      <GlassCard className={`p-6 ${cardToneClass}`}>
        <h3 className="font-sora font-semibold text-primary mb-4">Fee Structure Breakdown</h3>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="p-4 rounded-xl bg-white/5 border border-white/5 space-y-1">
            <p className="text-xs text-muted">Tuition Fee</p>
            <p className="text-xl font-sora font-bold text-slate-100">₹{dues.tuition_fee.toLocaleString()}</p>
          </div>
          <div className="p-4 rounded-xl bg-white/5 border border-white/5 space-y-1">
            <p className="text-xs text-muted">Examination Fee</p>
            <p className="text-xl font-sora font-bold text-slate-100">₹{dues.exam_fee.toLocaleString()}</p>
          </div>
          <div className="p-4 rounded-xl bg-white/5 border border-white/5 space-y-1">
            <p className="text-xs text-muted">Other / Condonation Dues</p>
            <p className="text-xl font-sora font-bold text-slate-100">₹{dues.other_fee.toLocaleString()}</p>
          </div>
        </div>
      </GlassCard>

      {/* Payment History / Receipts Ledger Table */}
      <GlassCard className={`overflow-hidden ${cardToneClass}`}>
        <div className="p-6 border-b border-white/10 flex items-center justify-between">
          <div>
            <h3 className="font-sora font-semibold text-primary flex items-center gap-2">
              <Receipt className="w-4 h-4 text-cyan-400" />
              Receipts & Payment History
            </h3>
            <p className="text-xs text-muted mt-0.5">Verified transaction receipts for your account</p>
          </div>
        </div>
        <DataTable<FeeLedgerEntry & Record<string, unknown>>
          loading={isLoading}
          data={dues.payment_history as Array<FeeLedgerEntry & Record<string, unknown>>}
          theme="dark"
          columns={[
            {
              key: 'receipt_no',
              header: 'Receipt No',
              render: (row: FeeLedgerEntry) => <span className="font-mono text-cyan-400 font-bold">{row.receipt_no}</span>,
            },
            {
              key: 'payment_date',
              header: 'Date',
              render: (row: FeeLedgerEntry) => row.payment_date,
            },
            {
              key: 'amount',
              header: 'Amount',
              render: (row: FeeLedgerEntry) => <span className="font-mono font-bold text-emerald-400">₹{row.amount.toLocaleString()}</span>,
            },
            {
              key: 'payment_mode',
              header: 'Mode',
              render: (row: FeeLedgerEntry) => <Badge variant="info" label={row.payment_mode} />,
            },
            {
              key: 'status',
              header: 'Status',
              render: (row: FeeLedgerEntry) => <Badge variant="approved" label={row.status} />,
            },
            {
              key: 'action',
              header: 'Receipt',
              render: (row: FeeLedgerEntry) => (
                <button
                  type="button"
                  onClick={() => toast.success(`Downloading receipt ${row.receipt_no}`)}
                  className="text-xs text-cyan-400 hover:underline flex items-center gap-1 cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5" />
                  PDF
                </button>
              ),
            },
          ]}
          emptyMessage="No payment transaction receipts recorded yet."
        />
      </GlassCard>

      {/* Pay Fee Modal */}
      {showPayModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-md p-4">
          <motion.div
            initial={{ scale: 0.95, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            className="w-full max-w-md rounded-2xl bg-slate-900 border border-white/10 p-6 shadow-2xl space-y-5"
          >
            <div className="flex items-center justify-between border-b border-white/10 pb-3">
              <h3 className="font-sora font-bold text-lg text-slate-100 flex items-center gap-2">
                <DollarSign className="w-5 h-5 text-emerald-400" />
                Online Fee Payment
              </h3>
              <button
                type="button"
                onClick={() => setShowPayModal(false)}
                className="text-slate-400 hover:text-white text-sm cursor-pointer"
              >
                ✕
              </button>
            </div>

            <div className="space-y-4">
              <div>
                <label className="block text-xs text-slate-400 font-medium mb-1">Total Outstanding Due</label>
                <p className="text-2xl font-sora font-bold text-rose-400">₹{dues.due_amount.toLocaleString()}</p>
              </div>

              <div>
                <label className="block text-xs text-slate-300 font-medium mb-1">Enter Amount to Pay (₹)</label>
                <input
                  type="number"
                  min={100}
                  max={dues.due_amount}
                  value={payAmount}
                  onChange={(e) => setPayAmount(Number(e.target.value) || 0)}
                  className={`w-full ${inputClass}`}
                />
              </div>

              <div>
                <label className="block text-xs text-slate-300 font-medium mb-1">Select Payment Gateway / Mode</label>
                <select
                  value={payMode}
                  onChange={(e) => setPayMode(e.target.value)}
                  className={`w-full ${inputClass}`}
                >
                  <option value="UPI">UPI / QR Code (GPay, PhonePe, Paytm)</option>
                  <option value="NET_BANKING">Net Banking (SBI, HDFC, ICICI)</option>
                  <option value="DEBIT_CARD">Debit / Credit Card</option>
                </select>
              </div>
            </div>

            <div className="flex justify-end gap-3 pt-3 border-t border-white/10">
              <Button variant="ghost" size="sm" onClick={() => setShowPayModal(false)} className="cursor-pointer">
                Cancel
              </Button>
              <Button variant="primary" size="sm" onClick={handlePayment} isLoading={isSubmitting} className="cursor-pointer">
                Confirm & Pay ₹{payAmount.toLocaleString()}
              </Button>
            </div>
          </motion.div>
        </div>
      )}
    </div>
  );
}
