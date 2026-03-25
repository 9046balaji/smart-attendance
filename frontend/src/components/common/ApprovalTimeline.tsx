import { CheckCircle2, Clock3, XCircle } from 'lucide-react'
import GlassCard from '@/components/ui/GlassCard'

export type ApprovalStepState = 'pending' | 'complete' | 'rejected'

export interface ApprovalTimelineStep {
  id: string
  title: string
  roleLabel: string
  state: ApprovalStepState
  actor?: string
  timestamp?: string | null
  comment?: string | null
}

interface ApprovalTimelineProps {
  title?: string
  subtitle?: string
  steps: ApprovalTimelineStep[]
  emptyMessage?: string
}

function StepIcon({ state }: { state: ApprovalStepState }) {
  if (state === 'complete') {
    return <CheckCircle2 className="h-5 w-5 text-success" />
  }

  if (state === 'rejected') {
    return <XCircle className="h-5 w-5 text-danger" />
  }

  return <Clock3 className="h-5 w-5 text-warning" />
}

function formatTimestamp(value?: string | null) {
  if (!value) return 'Timestamp unavailable'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Timestamp unavailable'
  return date.toLocaleString()
}

export default function ApprovalTimeline({
  title = 'Decision Timeline',
  subtitle,
  steps,
  emptyMessage = 'Select a request to inspect its status transitions.',
}: ApprovalTimelineProps) {
  if (!steps.length) {
    return (
      <GlassCard className="h-full">
        <h3 className="font-sora text-base font-semibold text-primary">{title}</h3>
        {subtitle ? <p className="mt-1 text-sm text-muted">{subtitle}</p> : null}
        <p className="mt-6 text-sm text-muted">{emptyMessage}</p>
      </GlassCard>
    )
  }

  return (
    <GlassCard className="h-full">
      <h3 className="font-sora text-base font-semibold text-primary">{title}</h3>
      {subtitle ? <p className="mt-1 text-sm text-muted">{subtitle}</p> : null}

      <div className="mt-5 space-y-4">
        {steps.map((step, index) => {
          const isLast = index === steps.length - 1

          return (
            <div key={step.id} className="relative flex gap-3">
              <div className="flex w-6 flex-col items-center">
                <StepIcon state={step.state} />
                {!isLast ? <span className="mt-1 h-full w-px bg-white/15" /> : null}
              </div>

              <div className="flex-1 pb-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-semibold text-primary">{step.title}</p>
                  <span className="text-xs text-muted">{formatTimestamp(step.timestamp)}</span>
                </div>

                <p className="mt-1 text-xs text-muted">{step.roleLabel}</p>

                {step.actor ? <p className="mt-1 text-xs text-slate-300">By: {step.actor}</p> : null}

                {step.comment ? (
                  <div className="mt-2 rounded-md border border-white/10 bg-white/5 px-2 py-1.5 text-xs text-slate-300">
                    {step.comment}
                  </div>
                ) : null}
              </div>
            </div>
          )
        })}
      </div>
    </GlassCard>
  )
}

ApprovalTimeline.displayName = 'ApprovalTimeline'
