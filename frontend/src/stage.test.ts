import { describe, expect, it } from "vitest";
import { latestCandidates, stageOf } from "./stage";
import type { Job, Project, Render } from "./types";

const job = (stage: Job["stage"], status: Job["status"] = "running"): Job => ({
  id: 1, project_id: "p", stage, status, progress: 10, message: "", error: null, log: [],
});

const render = (id: number, job_id: number, total: number, kind: Render["kind"] = "image"): Render => ({
  id, job_id, kind, url: "", frame_url: null, source_render: null,
  structural: total / 2, hallucinations: total / 2, total, notes: null, is_best: false,
});

const project = (over: Partial<Project> = {}): Project => ({
  id: "p", name: "Test", status: "ready", version: 1, plan_source: "vector", specs: {},
  picked_render: null, files: { plan: null, plan_clean: null, model: null, photos: [], walkthrough: null },
  renders: [], active_job: null, last_job: null, ...over,
});

describe("stageOf", () => {
  it("follows the flow", () => {
    expect(stageOf(null)).toBe("empty");
    expect(stageOf(project({ status: "preparing", active_job: job("prepare") }))).toBe("preparing");
    expect(stageOf(project())).toBe("ready");
    expect(stageOf(project({ active_job: job("render") }))).toBe("rendering");
    expect(stageOf(project({ renders: [render(1, 2, 18)] }))).toBe("renders_ready");
    expect(stageOf(project({ renders: [render(1, 2, 18)], active_job: job("video") }))).toBe("making_video");
    expect(stageOf(project({ renders: [render(2, 3, 0, "video"), render(1, 2, 18)] }))).toBe("done");
    expect(stageOf(project({ status: "failed" }))).toBe("prepare_failed");
  });
});

describe("latestCandidates", () => {
  it("returns only the newest render job, best first", () => {
    const p = project({ renders: [render(1, 1, 20), render(2, 5, 12), render(3, 5, 17), render(4, 5, 15)] });
    expect(latestCandidates(p).map((r) => r.id)).toEqual([3, 4, 2]);
  });
});
