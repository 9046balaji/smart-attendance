/**
 * Deterministic randomness for the demo dataset.
 *
 * Every generator draws from a seeded stream, so the same seed always produces
 * the same 2,400 students in the same order. That is what makes screenshots
 * reproducible and Playwright assertions stable — `Math.random()` would give a
 * different roster on every reload and every CI run.
 */

/** mulberry32 — small, fast, good enough distribution for fixture data. */
export function createRng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Stable 32-bit hash so each domain can derive its own independent stream. */
export function hashSeed(key: string): number {
  let h = 2166136261 >>> 0;
  for (let i = 0; i < key.length; i += 1) {
    h ^= key.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
}

export class Rand {
  private next: () => number;

  constructor(key: string) {
    this.next = createRng(hashSeed(key));
  }

  /** Float in [0, 1). */
  float(): number {
    return this.next();
  }

  /** Integer in [min, max] inclusive. */
  int(min: number, max: number): number {
    return min + Math.floor(this.next() * (max - min + 1));
  }

  /** Float in [min, max) rounded to `decimals`. */
  num(min: number, max: number, decimals = 2): number {
    const value = min + this.next() * (max - min);
    const factor = 10 ** decimals;
    return Math.round(value * factor) / factor;
  }

  bool(trueProbability = 0.5): boolean {
    return this.next() < trueProbability;
  }

  pick<T>(items: readonly T[]): T {
    if (items.length === 0) throw new Error('Rand.pick called with an empty list');
    return items[Math.floor(this.next() * items.length)] as T;
  }

  /**
   * Picks by relative weight. Used wherever the demo needs a deliberate
   * distribution rather than a uniform one — e.g. attendance statuses that are
   * mostly "present" but carry enough absences to make the charts meaningful.
   */
  weighted<T extends string>(weights: Record<T, number>): T {
    const entries = Object.entries(weights) as Array<[T, number]>;
    const total = entries.reduce((sum, [, w]) => sum + w, 0);
    let roll = this.next() * total;
    for (const [key, weight] of entries) {
      roll -= weight;
      if (roll <= 0) return key;
    }
    return entries[entries.length - 1][0];
  }

  /** Fisher-Yates on a copy — never mutates the input. */
  shuffle<T>(items: readonly T[]): T[] {
    const out = [...items];
    for (let i = out.length - 1; i > 0; i -= 1) {
      const j = Math.floor(this.next() * (i + 1));
      [out[i], out[j]] = [out[j], out[i]];
    }
    return out;
  }

  sample<T>(items: readonly T[], count: number): T[] {
    return this.shuffle(items).slice(0, Math.min(count, items.length));
  }

  /**
   * Normally-distributed value clamped to [min, max]. Attendance percentages,
   * marks and confidence scores all cluster around a mean in reality; uniform
   * random makes every chart look like noise.
   */
  gaussian(mean: number, stdDev: number, min: number, max: number): number {
    const u = Math.max(this.next(), Number.EPSILON);
    const v = this.next();
    const z = Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
    return Math.min(max, Math.max(min, mean + z * stdDev));
  }
}

/** Builds an array of `count` items, passing a per-item index. */
export function times<T>(count: number, build: (index: number) => T): T[] {
  return Array.from({ length: count }, (_, index) => build(index));
}
