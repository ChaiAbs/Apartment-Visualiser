import type { Job, Model3D, Project, ProjectSummary } from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, { credentials: "same-origin", ...init });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

export const api = {
  listProjects: () => request<ProjectSummary[]>("/api/projects"),
  getProject: (id: string) => request<Project>(`/api/projects/${id}`),
  getModel: (url: string) => request<Model3D>(url),
  getJob: (id: number) => request<Job>(`/api/jobs/${id}`),

  upload(file: File, name = "", styleFrom = "") {
    const form = new FormData();
    form.append("file", file);
    form.append("name", name);
    form.append("style_from", styleFrom);
    return request<{ project_id: string; job_id: number }>("/api/projects", { method: "POST", body: form });
  },
  startJob: (projectId: string, stage: "render") =>
    request<Job>(`/api/projects/${projectId}/jobs`, json({ stage })),
  saveWalkthrough(projectId: string, video: Blob) {
    const form = new FormData();
    const ext = video.type.includes("mp4") ? "mp4" : "webm";
    form.append("file", new File([video], `walkthrough.${ext}`, { type: video.type.split(";")[0] }));
    return request<{ url: string }>(`/api/projects/${projectId}/walkthrough`, { method: "POST", body: form });
  },
  stopJob: (jobId: number) => request<Job>(`/api/jobs/${jobId}/stop`, { method: "POST" }),
  pick: (projectId: string, renderId: number, version: number) =>
    request<{ picked_render: number; version: number }>(
      `/api/projects/${projectId}/pick`,
      json({ render_id: renderId, version }),
    ),
};
