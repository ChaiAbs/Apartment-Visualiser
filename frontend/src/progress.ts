/**
 * One bar for the whole run, in two sections:
 *   3D model (0–40%)   reading the plan (to 15%), then Claude reading the brand guide and photos;
 *                      the 3D view appears when the whole section is done, in its real colours
 *   Renders  (40–100%) the NanoBanana renders and their checks
 * The server reports each job (prepare, render) from 0 to 100 on its own; this puts them on one scale.
 */
export const SECTIONS = [
  { key: "model", label: "3D model", end: 40 },
  { key: "renders", label: "Renders", end: 100 },
] as const;

/** What's happening now, for the title. "plan" and "style" are both inside the 3D model section. */
export type Phase = "plan" | "style" | "renders";

export function sectionOf(phase: Phase): number {
  return phase === "renders" ? 1 : 0;
}
export type Stage = "prepare" | "render" | "regenerate";

const MODEL_DONE_AT = 20;   // the prepare job reports 20 once the plan has been read

export function phaseOf(stage: Stage, modelReady: boolean): Phase {
  if (stage === "render" || stage === "regenerate") return "renders";
  return modelReady ? "style" : "plan";
}

const clamp = (x: number) => Math.max(0, Math.min(1, x));

export function overall(stage: Stage, pct: number, modelReady: boolean): number {
  if (stage === "render" || stage === "regenerate") return 40 + clamp(pct / 100) * 60;
  if (!modelReady) return clamp(pct / MODEL_DONE_AT) * 15;
  return 15 + clamp((pct - MODEL_DONE_AT) / (100 - MODEL_DONE_AT)) * 25;
}

/** The furthest the bar may creep: never into the next section before this one is done. */
export function capFor(phase: Phase): number {
  return phase === "plan" ? 14 : phase === "style" ? 39 : 95;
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
