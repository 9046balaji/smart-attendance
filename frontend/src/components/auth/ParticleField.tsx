import { useEffect, useRef } from 'react';
import { cn } from '@/utils/cn';

/**
 * T6.6 — ambient particle atmosphere for the login page.
 *
 * Canvas 2D, NOT WebGL, and that is the whole point.
 *
 * Every other 3D surface in this app sits behind `Scene3D`'s capability gate
 * and is lazy-loaded, so a device that cannot handle it never pays. Login is
 * different: it is the first route an unauthenticated user hits, and pulling
 * the ~206KB `three` chunk *before anyone can sign in* would be the worst
 * possible place to spend it. A drifting point field with proximity links needs
 * none of that — this file is ~2KB and runs on anything with a canvas.
 *
 * Behaviour that keeps it honest rather than merely pretty:
 *
 * - `prefers-reduced-motion` renders a single static frame. The texture stays,
 *   the movement goes — the users who need that setting still get a designed
 *   background rather than a blank panel.
 * - Animation stops when the tab is hidden. An ambient loop running in a
 *   background tab is pure battery cost for something nobody is looking at.
 * - Particle count scales with area and is capped, so a large monitor does not
 *   quietly turn this into an O(n^2) link search on a low-power machine.
 * - Colours come from the design tokens, resolved at mount, so the field
 *   matches whichever theme the page is in.
 */

interface Particle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
}

export interface ParticleFieldProps {
  className?: string;
  /** Particles per 100k CSS pixels of canvas area. */
  density?: number;
  /** Hard cap regardless of viewport size — protects the O(n^2) link pass. */
  maxParticles?: number;
}

export function ParticleField({
  className,
  density = 7,
  maxParticles = 90,
}: ParticleFieldProps): JSX.Element {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    // Resolve tokens once. Reading computed styles per frame would be a layout
    // read inside the animation loop.
    const styles = getComputedStyle(document.documentElement);
    const accent = styles.getPropertyValue('--sc-accent').trim() || '#6C63FF';
    const accent2 = styles.getPropertyValue('--sc-accent-2').trim() || '#00D4FF';

    let particles: Particle[] = [];
    let frame = 0;
    let width = 0;
    let height = 0;
    const LINK_DISTANCE = 130;

    function resize(): void {
      if (!canvas) return;
      const rect = canvas.getBoundingClientRect();
      // Cap DPR at 2: beyond that the cost doubles for no visible gain.
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = rect.width;
      height = rect.height;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx!.setTransform(dpr, 0, 0, dpr, 0, 0);

      const target = Math.min(
        maxParticles,
        Math.round(((width * height) / 100_000) * density),
      );
      particles = Array.from({ length: Math.max(12, target) }, () => ({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.22,
        vy: (Math.random() - 0.5) * 0.22,
        r: Math.random() * 1.6 + 0.7,
      }));
    }

    function draw(): void {
      if (!ctx) return;
      ctx.clearRect(0, 0, width, height);

      // Links first, so points sit on top of the web rather than under it.
      for (let i = 0; i < particles.length; i += 1) {
        for (let j = i + 1; j < particles.length; j += 1) {
          const dx = particles[i].x - particles[j].x;
          const dy = particles[i].y - particles[j].y;
          const dist = Math.hypot(dx, dy);
          if (dist > LINK_DISTANCE) continue;
          ctx.globalAlpha = (1 - dist / LINK_DISTANCE) * 0.18;
          ctx.strokeStyle = accent2;
          ctx.lineWidth = 0.7;
          ctx.beginPath();
          ctx.moveTo(particles[i].x, particles[i].y);
          ctx.lineTo(particles[j].x, particles[j].y);
          ctx.stroke();
        }
      }

      ctx.globalAlpha = 0.55;
      ctx.fillStyle = accent;
      for (const p of particles) {
        ctx.beginPath();
        ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
    }

    function step(): void {
      for (const p of particles) {
        p.x += p.vx;
        p.y += p.vy;
        // Wrap rather than bounce: bouncing makes the edges legible as walls.
        if (p.x < -5) p.x = width + 5;
        if (p.x > width + 5) p.x = -5;
        if (p.y < -5) p.y = height + 5;
        if (p.y > height + 5) p.y = -5;
      }
      draw();
      frame = requestAnimationFrame(step);
    }

    function start(): void {
      if (reduced || document.hidden) return;
      if (frame) cancelAnimationFrame(frame);
      frame = requestAnimationFrame(step);
    }

    function stop(): void {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
    }

    function onVisibility(): void {
      if (document.hidden) stop();
      else start();
    }

    resize();
    draw(); // one frame regardless, so reduced-motion users still see the field
    start();

    const observer = new ResizeObserver(() => {
      resize();
      draw();
    });
    observer.observe(canvas);
    document.addEventListener('visibilitychange', onVisibility);

    return () => {
      stop();
      observer.disconnect();
      document.removeEventListener('visibilitychange', onVisibility);
    };
  }, [density, maxParticles]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className={cn('pointer-events-none absolute inset-0 h-full w-full', className)}
    />
  );
}

ParticleField.displayName = 'ParticleField';
export default ParticleField;
