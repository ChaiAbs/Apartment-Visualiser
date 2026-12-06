// Shapes returned by the FastAPI backend.

export type JobStatus = "queued" | "running" | "done" | "failed" | "stopped";
export type StageName = "prepare" | "render" | "regenerate";

export interface Job {
  id: number;
  project_id: string;
  stage: StageName;
  status: JobStatus;
  progress: number;
  message: string;
  error: string | null;
  log: string[];
  target_render?: number | null;
}

export interface Colour {
  name: string;
  hex: string;
  usage: string;
}

export interface Room {
  name: string;
  width_m: number;
  depth_m: number;
}

export interface Specs {
  geometry?: { rooms: Room[] };
  brand?: { project?: string; primary_colours?: Colour[]; mood?: string };
  finishes?: Record<string, { material?: string; description?: string; hex?: string } | string>;
}

export interface Checks {
  walls_kept: number;
  invented: number;
  floor_de: number;
  brand_kept: number;
  passed: boolean;
  fails: string[];
  total: number;
}

export interface Render {
  id: number;
  job_id: number;
  url: string;
  is_best: boolean;
  checks: Checks | null;
  plain_url: string | null;
}

export interface Project {
  id: string;
  name: string;
  status: "preparing" | "ready" | "failed";
  version: number;
  plan_source: "vector" | "raster" | null;
  specs: Specs;
  picked_render: number | null;
  regenerations_left: Record<string, number>;      // remakes left, per render id
  regenerating: { render_id: number; status: "queued" | "running" }[];
  files: {
    plan: string | null;
    plan_clean: string | null;
    model: string | null;
    photos: string[];
    brand_guide?: boolean;
  };
  renders: Render[];
  active_job: Job | null;
  last_job: Job | null;
}

export interface ProjectSummary {
  id: string;
  name: string;
  status: string;
  created_at: number;
}

export interface Model3D {
  size: [number, number];
  wall_height: number;
  walls: [number, number, number, number][];
  floor: [number, number, number, number][];
  paving?: [number, number, number, number][];
  rooms: { name: string; x: number; z: number; width_m: number | null; depth_m: number | null }[];
  furniture?: Piece[];
  room_boxes?: { name: string; kind: string; x: number; z: number; w: number; d: number }[];
}

/** One piece of furniture: centre (x, z) in metres, w along its back, d front-to-back,
 *  rot in radians (0 = front faces +z). */
export interface Piece {
  type: string;
  x: number;
  z: number;
  w: number;
  d: number;
  rot: number;
  seats?: number;
}
