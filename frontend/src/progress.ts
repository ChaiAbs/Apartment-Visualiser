/**
 * One bar for the whole run: the 3D model fills the first 40%, the renders the rest.
 * The server reports each step (prepare, render) from 0 to 100; this maps them onto one scale,
 * so moving from the 3D step to the renders step never sends the bar backwards.
 */
export const SPLIT = 40;

export type Stage = "prepare" | "render";

export function overall(stage: Stage, pct: number): number {
  const p = Math.max(0, Math.min(100, pct));
  return stage === "prepare" ? (p * SPLIT) / 100 : SPLIT + (p * (100 - SPLIT)) / 100;
}

/** The furthest the bar may creep in this step: not into the renders section before the 3D is done. */
export function capFor(stage: Stage): number {
  return stage === "prepare" ? SPLIT - 1 : 95;
}

/**
 * How far the bar may creep past the last real report after `seconds` with no news.
 * It closes half the gap to the ceiling every 20 s, so it keeps moving but slows down,
 * and stops short of the ceiling (never more than 10 points past the last report, never past `cap`).
 */
export function creep(real: number, seconds: number, cap = 95): number {
  const ceiling = Math.min(real + 10, cap);
  if (real >= ceiling) return real;
  return real + (ceiling - real) * (1 - Math.pow(0.5, seconds / 20));
}
