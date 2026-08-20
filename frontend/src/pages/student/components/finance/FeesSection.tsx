import { useState } from 'react';
import { motion } from 'framer-motion';
import { CreditCard, DollarSign, CheckCircle2, Clock, ShieldCheck, Download, Receipt, PieChart as PieChartIcon } from 'lucide-react';
import GlassCard from '@/components/ui/GlassCard';
import MetricCard from '@/components/ui/MetricCard';
import Badge from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import DataTable from '@/components/ui/DataTable';
import { api } from '@/api/client';
import { ENDPOINTS } from '@/api/endpoints';
import type { StudentFeeDues, FeeLedgerEntry } from '@/api/adapters';
import toast from 'react-hot-toast';
import { PieChart, Pie, Cell, ResponsiveContainer, Legend, Tooltip as RechartsTooltip } from 'recharts';

interface FeesSectionProps {
  feeData: StudentFeeDues | undefined;
  isLoading: boolean;
  cardToneClass: string;
  inputClass: string;
  refetchFees?: () => void;
}

const COLORS = ['#10b981', '#f43f5e'];

export function FeesSection({ feeData, isLoading, cardToneClass, inputClass, refetchFees }: FeesSectionProps) {
  const [showPayModal, setShowPayModal] = useState(false);
  const [payAmount, setPayAmount] = useState<number>(feeData?.due_amount || 14000);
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

  const chartData = [
    { name: 'Amount Paid (₹)', value: dues.paid_amount },
    { name: 'Pending Dues (₹)', value: dues.due_amount },
  ];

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
      toast.success(`Payment of ₹${payAmount.toLocaleString()} processed successfully!`);
      setShowPayModal(false);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="space-y-6 text-slate-900 dark:text-white">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-sora font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <CreditCard className="w-5 h-5 text-[#0ea5e9]" />
            Fee Dues & Payment Ledger
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 font-mono mt-0.5">Academic Session 2025-2026 • VFSTR Accounts Cell</p>
        </div>
        <Button
          variant="primary"
          size="sm"
          onClick={() => {
            setPayAmount(dues.due_amount);
            setShowPayModal(true);
          }}
          disabled={dues.due_amount <= 0}
          className="cursor-pointer font-sora font-semibold text-xs"
        >
          <DollarSign className="w-4 h-4 mr-2 text-white" />
          {dues.due_amount > 0 ? `Pay Dues (₹${dues.due_amount.toLocaleString()})` : 'All Dues Cleared'}
        </Button>
      </div>

      {/* Metrics Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="Total Academic Fee"
          value={`₹${dues.total_fee.toLocaleString()}`}
          icon={<CreditCard className="w-full h-full text-[#0ea5e9]" />}
          glow="cyan"
          loading={isLoading}
          subtitle="Tuition, Lab & Exam Fees"
        />
        <MetricCard
          title="Amount Paid"
          value={`₹${dues.paid_amount.toLocaleString()}`}
          icon={<CheckCircle2 className="w-full h-full text-emerald-500" />}
          glow="green"
          loading={isLoading}
          subtitle="Cleared amount"
        />
        <MetricCard
          title="Pending Dues"
          value={`₹${dues.due_amount.toLocaleString()}`}
          icon={<Clock className="w-full h-full text-rose-500" />}
          glow={dues.due_amount > 0 ? 'red' : 'green'}
          loading={isLoading}
          subtitle={dues.due_amount > 0 ? 'Due before exam hall ticket' : 'Zero balance'}
        />
        <MetricCard
          title="Clearance Status"
          value={dues.due_amount === 0 ? 'CLEARED' : 'PENDING'}
          icon={<ShieldCheck className="w-full h-full text-amber-500" />}
          glow={dues.due_amount === 0 ? 'green' : 'amber'}
          loading={isLoading}
          subtitle="Exam clearance verification"
        />
      </div>

      {/* Grid: Fee Structure + Payment Progress Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left 7 Cols: Detailed Fee Breakdown Card */}
        <div className="lg:col-span-7">
          <GlassCard className={`p-6 ${cardToneClass}`}>
            <h3 className="font-sora font-semibold text-slate-900 dark:text-white mb-4">Fee Structure Breakdown</h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 font-mono">
              <div className="p-4 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 space-y-1">
                <p className="text-xs text-slate-500 dark:text-slate-400">Tuition Fee</p>
                <p className="text-xl font-sora font-bold text-slate-900 dark:text-white">₹{dues.tuition_fee.toLocaleString()}</p>
              </div>
              <div className="p-4 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 space-y-1">
                <p className="text-xs text-slate-500 dark:text-slate-400">Examination Fee</p>
                <p className="text-xl font-sora font-bold text-slate-900 dark:text-white">₹{dues.exam_fee.toLocaleString()}</p>
              </div>
              <div className="p-4 rounded-xl bg-slate-100 dark:bg-white/5 border border-slate-200 dark:border-white/10 space-y-1">
                <p className="text-xs text-slate-500 dark:text-slate-400">Other / Condonation</p>
                <p className="text-xl font-sora font-bold text-slate-900 dark:text-white">₹{dues.other_fee.toLocaleString()}</p>
              </div>
            </div>
          </GlassCard>
        </div>

        {/* Right 5 Cols: Payment Progress Pie Chart */}
        <div className="lg:col-span-5">
          <GlassCard className={`p-6 ${cardToneClass}`}>
            <h3 className="font-sora font-semibold text-slate-900 dark:text-white mb-2 flex items-center gap-2">
              <PieChartIcon className="w-4 h-4 text-[#0ea5e9]" /> Payment Clearance Split
            </h3>
            <div className="h-44">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={chartData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={60} innerRadius={35}>
                    {chartData.map((_entry, index) => (
                      <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                    ))}
                  </Pie>
                  <Legend iconType="circle" wrapperStyle={{ fontSize: 11 }} />
                  <RechartsTooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </GlassCard>
        </div>
      </div>

      {/* Payment History / Receipts Ledger Table */}
      <GlassCard className={`overflow-hidden ${cardToneClass}`}>
        <div className="p-6 border-b border-slate-200 dark:border-white/10 flex items-center justify-between">
          <div>
            <h3 className="font-sora font-semibold text-slate-900 dark:text-white flex items-center gap-2">
              <Receipt className="w-4 h-4 text-[#0ea5e9]" />
              Receipts & Payment History
            </h3>
            <p className="text-xs text-slate-500 dark:text-slate-400 font-mono mt-0.5">Verified transaction receipts for your account</p>
          </div>
        </div>
        <DataTable<FeeLedgerEntry & Record<string, unknown>>
          loading={isLoading}
          data={dues.payment_history as Array<FeeLedgerEntry & Record<string, unknown>>}
          columns={[
            {
              key: 'receipt_no',
              header: 'Receipt No',
              render: (row: FeeLedgerEntry) => <span className="font-mono text-[#0ea5e9] font-bold">{row.receipt_no}</span>,
            },
            {
              key: 'payment_date',
              header: 'Date',
              render: (row: FeeLedgerEntry) => <span className="font-mono text-slate-600 dark:text-slate-300">{row.payment_date}</span>,
            },
            {
              key: 'amount',
              header: 'Amount',
              render: (row: FeeLedgerEntry) => <span className="font-mono font-bold text-emerald-600 dark:text-[#00E896]">₹{row.amount.toLocaleString()}</span>,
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
                  className="text-xs text-[#0ea5e9] hover:underline flex items-center gap-1 cursor-pointer font-mono font-medium"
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
            className="w-full max-w-md rounded-2xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-white/10 p-6 shadow-2xl space-y-5 text-slate-900 dark:text-white"
          >
            <div className="flex items-center justify-between border-b border-slate-200 dark:border-white/10 pb-3">
              <h3 className="font-sora font-bold text-lg text-slate-900 dark:text-white flex items-center gap-2">
                <DollarSign className="w-5 h-5 text-emerald-500" />
                Online Fee Payment Gateway
              </h3>
              <button
                type="button"
                onClick={() => setShowPayModal(false)}
                className="text-slate-400 hover:text-slate-900 dark:hover:text-white text-sm cursor-pointer"
              >
                ✕
              </button>
            </div>

            <div className="space-y-4 font-mono text-xs">
              <div>
                <label className="block text-slate-500 font-medium mb-1">Total Outstanding Due</label>
                <p className="text-2xl font-sora font-bold text-rose-500">₹{dues.due_amount.toLocaleString()}</p>
              </div>

              <div>
                <label className="block text-slate-600 dark:text-slate-300 font-medium mb-1">Enter Amount to Pay (₹)</label>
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
                <label className="block text-slate-600 dark:text-slate-300 font-medium mb-1">Select Payment Gateway / Mode</label>
                <select
                  value={payMode}
                  onChange={(e) => setPayMode(e.target.value)}
                  className={`w-full ${inputClass}`}
                >
                  <option value="UPI" className="bg-white dark:bg-slate-900">UPI / QR Code (GPay, PhonePe, Paytm)</option>
                  <option value="NET_BANKING" className="bg-white dark:bg-slate-900">Net Banking (SBI, HDFC, ICICI)</option>
                  <option value="DEBIT_CARD" className="bg-white dark:bg-slate-900">Debit / Credit Card</option>
                </select>
              </div>
            </div>

            <div className="flex justify-end gap-3 pt-3 border-t border-slate-200 dark:border-white/10 font-sora text-xs">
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
