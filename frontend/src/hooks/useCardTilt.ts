import { useCallback, useRef } from 'react';
import { useReducedMotion } from 'framer-motion';

/**
 * T5.7 — pointer-tracked 3D tilt for cards.
 *
 * Pairs with the `.tilt-scene` / `.tilt-card` / `.tilt-layer` classes in
 * index.css. Writes CSS custom properties directly on the node rather than
 * going through React state: a tilt that re-renders on every mousemove would
 * cost far more than the effect is worth.
 *
 *   const tilt = useCardTilt();
 *   <div className="tilt-scene">
 *     <div className="tilt-card" {...tilt}>…</div>
 *   </div>
 */
export function useCardTilt(maxDegrees = 8) {
  const reduced = useReducedMotion() ?? false;
  const frame = useRef<number | undefined>(undefined);

  const onPointerMove = useCallback(
    (event: React.PointerEvent<HTMLElement>) => {
      if (reduced || event.pointerType !== 'mouse') return;

      const node = event.currentTarget;
      const rect = node.getBoundingClientRect();
      // Normalised to [-0.5, 0.5] from the card's centre.
      const px = (event.clientX - rect.left) / rect.width - 0.5;
      const py = (event.clientY - rect.top) / rect.height - 0.5;

      if (frame.current !== undefined) cancelAnimationFrame(frame.current);
      frame.current = requestAnimationFrame(() => {
        // Y-rotation follows horizontal travel; X-rotation is inverted so the
        // card leans toward the pointer rather than away from it.
        node.style.setProperty('--tilt-y', `${(px * maxDegrees).toFixed(2)}deg`);
        node.style.setProperty('--tilt-x', `${(-py * maxDegrees).toFixed(2)}deg`);
      });
    },
    [reduced, maxDegrees]
  );

  const onPointerLeave = useCallback((event: React.PointerEvent<HTMLElement>) => {
    if (frame.current !== undefined) cancelAnimationFrame(frame.current);
    const node = event.currentTarget;
    node.style.setProperty('--tilt-x', '0deg');
    node.style.setProperty('--tilt-y', '0deg');
  }, []);

  return { onPointerMove, onPointerLeave };
}
