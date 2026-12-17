// Interval maths for small counts. All functions are pure.

function logChoose(n, k) {
  let s = 0;
  for (let i = 1; i <= k; i++) s += Math.log(n - k + i) - Math.log(i);
  return s;
}

/** P(X <= k) for X ~ Binomial(n, p). */
export function binomCdf(k, n, p) {
  if (p <= 0) return 1;
  if (p >= 1) return k >= n ? 1 : 0;
  let s = 0;
  for (let i = 0; i <= k; i++) s += Math.exp(logChoose(n, i) + i * Math.log(p) + (n - i) * Math.log1p(-p));
  return Math.min(1, s);
}

/** Exact (Clopper-Pearson) one-sided upper bound: the largest p still consistent with seeing k or fewer. */
export function upperBound(k, n, conf = 0.95) {
  if (n <= 0) return 1;
  if (k >= n) return 1;
  const alpha = 1 - conf;
  if (k === 0) return 1 - Math.pow(alpha, 1 / n);
  let lo = k / n, hi = 1;
  for (let i = 0; i < 80; i++) {
    const mid = (lo + hi) / 2;
    if (binomCdf(k, n, mid) > alpha) lo = mid; else hi = mid;
  }
  return (lo + hi) / 2;
}

/** Exact one-sided lower bound. */
export function lowerBound(k, n, conf = 0.95) {
  if (k <= 0 || n <= 0) return 0;
  return 1 - upperBound(n - k, n, conf);
}

/** Wilson score interval (two-sided). */
export function wilson(k, n, z = 1.959964) {
  if (n <= 0) return [0, 1];
  const p = k / n, d = 1 + z * z / n;
  const c = (p + z * z / (2 * n)) / d;
  const h = (z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / d;
  return [Math.max(0, c - h), Math.min(1, c + h)];
}

/** Recommendations needed, with zero flagged, for the one-sided bound to fall below `target`. */
export function nForBound(target, conf = 0.95) {
  return Math.ceil(Math.log(1 - conf) / Math.log(1 - target));
}
