/**
 * Sanitizes numeric input for charting libraries (like Recharts) 
 * which may crash on NaN, Infinity, or non-finite values.
 */
export const toSafeNumber = (val: unknown, fallback = 0): number => {
  const num = typeof val === 'number' ? val : Number(val);
  return Number.isFinite(num) ? num : fallback;
};

/**
 * Returns true if the value is a valid, finite number.
 */
export const isFiniteNumber = (val: unknown): val is number => {
  return typeof val === 'number' && Number.isFinite(val);
};

/**
 * Calculates a percentage safely, avoiding division by zero.
 */
export const safePercent = (numerator: number, denominator: number): number => {
  if (!isFiniteNumber(denominator) || denominator === 0) return 0;
  const res = (numerator / denominator) * 100;
  return toSafeNumber(res);
};

/**
 * Ensures a value is a non-negative finite number, otherwise returns 0.
 */
export const nonNegativeFinite = (val: unknown): number => {
  const n = Number(val);
  return Number.isFinite(n) && n >= 0 ? n : 0;
};
