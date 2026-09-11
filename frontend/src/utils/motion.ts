import { useReducedMotion } from 'framer-motion';
import type { Transition, Variants } from 'framer-motion';

/**
 * T5.1 — the four motion tiers, mirroring the duration tokens in tokens.css.
 *
 * Framer reads numbers in seconds and cannot resolve a CSS variable, so these
 * are the one place the durations are duplicated. Keep them in step with
 * --sc-dur-* if those change.
 *
 * Tier meanings:
 *   micro      hover, focus, toggle — feedback that something is interactive
 *   transition route change, tab switch, drawer — a thing replacing a thing
 *   entrance   first paint of a list or grid, staggered
 *   ambient    live pulses and scanning loops, the only looping tier
 */
export const DURATION = {
  micro: 0.12,
  transition: 0.22,
  entrance: 0.28,
  ambient: 3,
} as const;

export const EASE = {
  out: [0.16, 1, 0.3, 1],
  inout: [0.65, 0, 0.35, 1],
  spring: [0.32, 0.72, 0, 1],
} as const;

export const STAGGER = 0.03;

export const transitions = {
  micro: { duration: DURATION.micro, ease: EASE.out },
  transition: { duration: DURATION.transition, ease: EASE.spring },
  entrance: { duration: DURATION.entrance, ease: EASE.out },
} satisfies Record<string, Transition>;

/**
 * Motion presets that collapse correctly when the viewer has asked for reduced
 * motion. Nothing in the app should build its own variants — reduced motion was
 * unhandled everywhere before this, and hand-rolled variants are how that
 * happens again.
 *
 * Under reduced motion: no travel, no stagger, opacity only.
 */
export function useMotionPresets() {
  const reduced = useReducedMotion() ?? false;

  const rise: Variants = {
    hidden: { opacity: 0, y: reduced ? 0 : 8 },
    visible: { opacity: 1, y: 0, transition: transitions.entrance },
  };

  const fade: Variants = {
    hidden: { opacity: 0 },
    visible: { opacity: 1, transition: transitions.transition },
  };

  /** Parent of a list; children use `rise`. */
  const staggerList: Variants = {
    hidden: {},
    visible: {
      transition: {
        staggerChildren: reduced ? 0 : STAGGER,
        // Past ~12 items the cascade stops reading as intentional and starts
        // feeling like the page is slow to load.
        staggerDirection: 1,
      },
    },
  };

  const page: Variants = {
    hidden: { opacity: 0, y: reduced ? 0 : 8 },
    visible: { opacity: 1, y: 0, transition: transitions.transition },
    exit: { opacity: 0, transition: { duration: DURATION.micro } },
  };

  return { reduced, rise, fade, staggerList, page, transitions };
}

/** Cap on how many children get a stagger delay before it reads as lag. */
export const MAX_STAGGER_ITEMS = 12;
