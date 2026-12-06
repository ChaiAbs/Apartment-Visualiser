import { describe, expect, it } from "vitest";
import { latestCandidates, stageOf } from "./stage";
import type { Job, Project, Render } from "./types";

const job = (stage: Job["stage"], status: Job["status"] = "running"): Job => ({
  id: 1, project_id: "p", stage, status, progress: 10, message: "", error: null, log: [],
});

const render = (id: number, job_id: number, total: number): Render => ({
  id, job_id, url: "",
  is_best: false, plain_url: null,
  checks: { walls_kept: 1, invented: 0, floor_de: 0, brand_kept: 1, passed: true, fails: [], total },
});

const project = (over: Partial<Project> = {}): Project => ({
  id: "p", name: "Test", status: "ready", version: 1, plan_source: "vector", specs: {},
  picked_render: null, regenerations_left: {}, regenerating: [],
  files: { plan: null, plan_clean: null, model: null, photos: [] },
  renders: [], active_job: null, last_job: null, ...over,
});

describe("stageOf", () => {
  it("follows the flow", () => {
    expect(stageOf(null)).toBe("empty");
    expect(stageOf(project({ status: "preparing", active_job: job("prepare") }))).toBe("preparing");
    expect(stageOf(project())).toBe("ready");
    expect(stageOf(project({ active_job: job("render") }))).toBe("rendering");
    expect(stageOf(project({ renders: [render(1, 2, 18)] }))).toBe("renders_ready");
    expect(stageOf(project({ status: "failed" }))).toBe("prepare_failed");
    expect(stageOf(project({ renders: [render(1, 2, 18)], active_job: job("regenerate") }))).toBe("regenerating");
  });
});

describe("latestCandidates", () => {
  it("returns only the newest render job, best first", () => {
    const p = project({ renders: [render(1, 1, 20), render(2, 5, 12), render(3, 5, 17), render(4, 5, 15)] });
    expect(latestCandidates(p).map((r) => r.id)).toEqual([3, 4, 2]);
  });
});
