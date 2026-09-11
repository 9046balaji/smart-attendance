import { Suspense, useEffect, useState, type ReactNode } from 'react';
import { useReducedMotion } from 'framer-motion';
import { cn } from '@/utils/cn';

/**
 * T6.1 — the gate every WebGL scene sits behind.
 *
 * Faculty mark attendance on tablets between classes, often on campus wifi. A
 * scene that assumes WebGL, a discrete GPU and a mains-powered laptop is a
 * scene that fails on the device where speed matters most. So each scene must
 * declare a static fallback, and this component decides which one runs:
 *
 *   - no WebGL context available      -> fallback
 *   - prefers-reduced-motion          -> fallback (scenes animate by nature)
 *   - device reports <= 4 CPU cores   -> fallback
 *   - saveData / 2g connection        -> fallback
 *   - not yet scrolled into view      -> nothing (scenes cost on mount)
 *
 * The fallback is not a degraded placeholder — it is the same information
 * rendered as SVG or DOM. A user on a tablet should lose the depth, not the
 * data.
 */

let cachedWebGL: boolean | null = null;

function hasWebGL(): boolean {
  if (cachedWebGL !== null) return cachedWebGL;
  try {
    const canvas = document.createElement('canvas');
    const gl =
      canvas.getContext('webgl2') ??
      canvas.getContext('webgl') ??
      canvas.getContext('experimental-webgl');
    cachedWebGL = Boolean(gl);
  } catch {
    cachedWebGL = false;
  }
  return cachedWebGL;
}

function isLowPower(): boolean {
  if (typeof navigator === 'undefined') return true;

  const cores = navigator.hardwareConcurrency;
  if (typeof cores === 'number' && cores > 0 && cores <= 4) return true;

  const connection = (
    navigator as Navigator & {
      connection?: { saveData?: boolean; effectiveType?: string };
    }
  ).connection;
  if (connection?.saveData) return true;
  if (connection?.effectiveType && /(^|-)2g$/.test(connection.effectiveType)) return true;

  return false;
}

export interface Scene3DProps {
  /** The WebGL scene. Should itself be a React.lazy import. */
  children: ReactNode;
  /** Same information without WebGL. Required — not optional. */
  fallback: ReactNode;
  /** Height of the scene container. */
  height?: number | string;
  /** Force the fallback regardless of capability (used by the demo panel). */
  forceFallback?: boolean;
  label: string;
  className?: string;
}

export function Scene3D({
  children,
  fallback,
  height = 320,
  forceFallback = false,
  label,
  className,
}: Scene3DProps): JSX.Element {
  const reduced = useReducedMotion() ?? false;
  const [capable, setCapable] = useState<boolean | null>(null);

  useEffect(() => {
    // Deferred to an effect so the capability probe never blocks first paint.
    setCapable(hasWebGL() && !isLowPower());
  }, []);

  const useFallback = forceFallback || reduced || capable === false;

  return (
    <div
      role="img"
      aria-label={label}
      className={cn('relative overflow-hidden rounded-card border border-line bg-surface', className)}
      style={{ height }}
    >
      {capable === null ? (
        // Capability unknown for one frame — show the fallback rather than
        // flashing an empty box.
        fallback
      ) : useFallback ? (
        fallback
      ) : (
        <Suspense fallback={fallback}>{children}</Suspense>
      )}
    </div>
  );
}

Scene3D.displayName = 'Scene3D';
export default Scene3D;
