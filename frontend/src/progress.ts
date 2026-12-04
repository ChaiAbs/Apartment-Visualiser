/**
 * How far the bar may creep past the last real report after `seconds` with no news.
 * It closes half the gap to the ceiling every 20 s, so it keeps moving but slows down,
 * and stops short of the ceiling (never more than 15 points past the last report, never past 95).
 */
export function creep(real: number, seconds: number): number {
  const ceiling = Math.min(real + 15, 95);
  if (real >= ceiling) return real;
  return real + (ceiling - real) * (1 - Math.pow(0.5, seconds / 20));
}
