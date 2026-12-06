import type { Project } from "./types";

/**
 * Where the user is in the flow, worked out from the project alone.
 * Every component reads this instead of each button updating the page by hand.
 */
export type Stage =
  | "empty"
  | "preparing"
  | "prepare_failed"
  | "ready"
  | "rendering"
  | "regenerating"
  | "renders_ready";

export function stageOf(p: Project | null): Stage {
  if (!p) return "empty";
  if (p.status === "failed") return "prepare_failed";
  const active = p.active_job?.stage;
  if (p.status === "preparing" || active === "prepare") return "preparing";
  if (active === "render") return "rendering";
  if (active === "regenerate") return "regenerating";
  if (p.renders.length) return "renders_ready";
  return "ready";
}

export const busy = (s: Stage) => s === "preparing" || s === "rendering" || s === "regenerating";

/** The latest batch of render candidates (one render job), best first. */
export function latestCandidates(p: Project) {
  const images = p.renders;
  if (!images.length) return [];
  const lastJob = Math.max(...images.map((r) => r.job_id));
  return images
    .filter((r) => r.job_id === lastJob)
    .sort((a, b) => Number(b.is_best) - Number(a.is_best)
      || (b.checks?.total ?? 0) - (a.checks?.total ?? 0));
}
