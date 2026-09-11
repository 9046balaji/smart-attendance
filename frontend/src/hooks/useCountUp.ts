import { useEffect, useRef, useState } from 'react';
import { useReducedMotion } from 'framer-motion';

/**
 * T5.4 — animates a KPI number toward its target.
 *
 * Two behaviours, both deliberate:
 *   - first paint counts up from zero, which draws the eye to the number
 *   - a refetch tweens *from the previous value*, so a changed figure reads as
 *     a change rather than a silent swap
 *
 * Under reduced motion it returns the target immediately.
 */
export function useCountUp(target: number, durationMs = 700): number {
  const reduced = useReducedMotion() ?? false;
  const [value, setValue] = useState(reduced ? target : 0);
  const fromRef = useRef(reduced ? target : 0);
  const latestRef = useRef(reduced ? target : 0);
  const frameRef = useRef<number | undefined>(undefined);

  useEffect(() => {
    if (reduced || !Number.isFinite(target)) {
      setValue(target);
      fromRef.current = target;
      latestRef.current = target;
      return;
    }

    const from = fromRef.current;
    const delta = target - from;
    if (delta === 0) return;

    const start = performance.now();

    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / durationMs);
      // easeOutCubic — fast start, soft landing on the final digit.
      const eased = 1 - (1 - t) ** 3;
      const next = from + delta * eased;

      latestRef.current = next;
      setValue(next);

      if (t < 1) {
        frameRef.current = requestAnimationFrame(tick);
      } else {
        fromRef.current = target;
        latestRef.current = target;
        setValue(target);
      }
    };

    frameRef.current = requestAnimationFrame(tick);

    return () => {
      if (frameRef.current !== undefined) cancelAnimationFrame(frameRef.current);
      // Leaving mid-tween would make the next change animate from a stale
      // origin, so record where we actually stopped. Read from a ref, not from
      // `value` — depending on `value` would restart the tween every frame.
      fromRef.current = latestRef.current;
    };
  }, [target, durationMs, reduced]);

  return value;
}
