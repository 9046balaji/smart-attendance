import { useEffect, useState } from 'react';
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion';
import { cn } from '@/utils/cn';
import { transitions } from '@/utils/motion';

/**
 * T5.6 — the capture sequence.
 *
 * Face recognition takes ~1s of server time during which the UI previously
 * showed a spinner. That is the product's single most impressive moment and it
 * was rendering as "please wait".
 *
 * Three beats, each carrying real information:
 *   1. sweep      a scanning line crosses the frame — work is happening
 *   2. detect     boxes pop in per face, ring thickness = match confidence
 *   3. settle     boxes fade, counts resolve into the roster
 *
 * Low-confidence matches stay visible longest and pulse: they are the ones a
 * human has to adjudicate, so they should be the last thing to leave the
 * screen.
 */

export interface DetectedFace {
  id: string;
  /** Pixel box in the source frame: [x, y, width, height]. */
  bbox: [number, number, number, number];
  confidence: number;
  student_name?: string;
  roll_no?: string;
}

export type ScanPhase = 'idle' | 'sweeping' | 'detecting' | 'settled';

export interface ScanSequenceProps {
  phase: ScanPhase;
  faces: DetectedFace[];
  /** Natural dimensions of the frame the bboxes were computed against. */
  frameWidth: number;
  frameHeight: number;
  /** Below this, a match needs human review. */
  reviewThreshold?: number;
  className?: string;
}

export function ScanSequence({
  phase,
  faces,
  frameWidth,
  frameHeight,
  reviewThreshold = 0.68,
  className,
}: ScanSequenceProps): JSX.Element {
  const reduced = useReducedMotion() ?? false;
  const [revealed, setRevealed] = useState(0);

  // Boxes appear one at a time rather than all at once — a burst of 40 boxes
  // reads as a glitch, a cascade reads as detection.
  useEffect(() => {
    if (phase !== 'detecting') {
      setRevealed(phase === 'settled' ? faces.length : 0);
      return;
    }
    if (reduced) {
      setRevealed(faces.length);
      return;
    }

    setRevealed(0);
    let index = 0;
    const timer = window.setInterval(() => {
      index += 1;
      setRevealed(index);
      if (index >= faces.length) window.clearInterval(timer);
    }, 45);

    return () => window.clearInterval(timer);
  }, [phase, faces.length, reduced]);

  return (
    <div
      className={cn('pointer-events-none absolute inset-0 overflow-hidden', className)}
      aria-live="polite"
      aria-label={
        phase === 'detecting' || phase === 'settled'
          ? `${faces.length} faces detected`
          : 'Scanning'
      }
    >
      {/* Beat 1 — sweep */}
      <AnimatePresence>
        {phase === 'sweeping' && !reduced && (
          <motion.div
            initial={{ top: '-10%' }}
            animate={{ top: '110%' }}
            exit={{ opacity: 0 }}
            transition={{ duration: 1.1, ease: 'linear', repeat: Infinity }}
            className="absolute inset-x-0 h-24"
            style={{
              background:
                'linear-gradient(to bottom, transparent, var(--sc-accent-soft), var(--sc-accent), var(--sc-accent-soft), transparent)',
              opacity: 0.55,
            }}
          />
        )}
      </AnimatePresence>

      {/* Beat 2 + 3 — detection boxes, positioned as percentages so the overlay
          scales with the rendered video rather than the source resolution. */}
      {faces.slice(0, revealed).map((face, index) => {
        const [x, y, width, height] = face.bbox;
        const needsReview = face.confidence < reviewThreshold;

        return (
          <motion.div
            key={face.id}
            initial={{ opacity: 0, scale: reduced ? 1 : 1.4 }}
            animate={{
              opacity: phase === 'settled' && !needsReview ? 0.25 : 1,
              scale: 1,
            }}
            transition={{ ...transitions.micro, delay: reduced ? 0 : index * 0.01 }}
            className="absolute rounded-control border-2"
            style={{
              left: `${(x / frameWidth) * 100}%`,
              top: `${(y / frameHeight) * 100}%`,
              width: `${(width / frameWidth) * 100}%`,
              height: `${(height / frameHeight) * 100}%`,
              borderColor: needsReview ? 'var(--sc-attention)' : 'var(--sc-ok)',
              // Ring weight encodes confidence — a strong match reads solid.
              boxShadow: `0 0 0 ${Math.round(face.confidence * 3)}px ${
                needsReview ? 'var(--sc-attention-soft)' : 'var(--sc-ok-soft)'
              }`,
            }}
          >
            {needsReview && !reduced && (
              <span className="absolute inset-0 animate-pulse rounded-control ring-2 ring-attention" />
            )}

            {face.student_name && (
              <span
                className="absolute left-0 top-full mt-0.5 whitespace-nowrap rounded-control px-1 py-0.5 font-data text-[10px] font-semibold"
                style={{
                  background: 'var(--sc-surface)',
                  color: needsReview ? 'var(--sc-attention)' : 'var(--sc-ok)',
                  border: `1px solid ${needsReview ? 'var(--sc-attention-line)' : 'var(--sc-ok-line)'}`,
                }}
              >
                {face.student_name}
                {needsReview && ' · review'}
              </span>
            )}
          </motion.div>
        );
      })}

      {/* Running count while detection cascades */}
      {phase === 'detecting' && (
        <div className="absolute bottom-s3 left-s3 rounded-control border border-line bg-surface px-s3 py-s1">
          <span className="font-data text-2xs text-content-2 tabular">
            {revealed} / {faces.length} faces
          </span>
        </div>
      )}
    </div>
  );
}

ScanSequence.displayName = 'ScanSequence';
export default ScanSequence;
