"""
The work each job does. Every stage gets a `Job` it uses to report progress and
to check whether the user pressed Stop.

  prepare  read the plan with code, draw the clean plan and 3D model, read brand + finishes with Claude
  render   N NanoBanana renders in parallel, Claude Vision scores them, best one is picked
  video    Happy Horse video of the picked render + a still frame
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import fitz

from app import config, db, floorplan, storage
from app.ai import happyhorse, hosting, judge, nanobanana, specs


class Stopped(Exception):
    pass


@dataclass
class Job:
    id: int
    project_id: str

    def progress(self, pct: int, msg: str | None = None) -> None:
        if db.report(self.id, pct, msg):
            raise Stopped()

    def stop_requested(self) -> bool:
        return db.report(self.id)


# ── prepare ──────────────────────────────────────────────────────────────────

def prepare(job: Job) -> dict:
    pid = job.project_id
    d = storage.project_dir(pid)
    plan_pdf = d / "input" / "plan.pdf"
    brand_pdf = d / "input" / "brand.pdf"
    photos = sorted((d / "input" / "photos").glob("*"))

    job.progress(5, "Reading the floor plan")
    page = fitz.open(plan_pdf)[0]
    (d / "plan.png").write_bytes(page.get_pixmap(matrix=fitz.Matrix(2, 2)).tobytes("png"))

    plan = floorplan.read_plan(plan_pdf.read_bytes())
    if plan:
        source = "vector"
        (d / "plan_clean.png").write_bytes(floorplan.clean_image(plan))
        (d / "model.json").write_text(json.dumps(floorplan.model_3d(plan)))
        geometry = floorplan.geometry_spec(plan)
        job.progress(20, f"Found {len(plan.walls)} wall shapes and {len(plan.rooms)} rooms in the PDF")
    else:
        source = "raster"
        (d / "plan_clean.png").write_bytes(floorplan.crop_info_panel((d / "plan.png").read_bytes()))
        job.progress(15, "No vector walls (scanned plan?) — asking Claude for the room list")
        geometry = specs.geometry_from_image(d / "plan_clean.png")

    job.progress(30, "Claude is reading the brand guide and reference photos")
    with ThreadPoolExecutor(max_workers=2) as pool:
        brand_f = pool.submit(specs.brand_spec, brand_pdf) if brand_pdf.exists() else None
        fin_f = pool.submit(specs.finishes_spec, photos) if photos else None
        brand = brand_f.result() if brand_f else {}
        finishes = fin_f.result() if fin_f else {}

    db.update_project(pid, status="ready", plan_source=source,
                      specs={"geometry": geometry, "brand": brand, "finishes": finishes})
    return {"plan_source": source, "rooms": len(geometry.get("rooms", []))}


# ── render ───────────────────────────────────────────────────────────────────

def render(job: Job) -> dict:
    pid = job.project_id
    project = db.get_project(pid)
    s = project["specs"]
    d = storage.project_dir(pid)
    out = d / "renders"
    out.mkdir(exist_ok=True)

    job.progress(5, "Sharing the clean plan with NanoBanana")
    plan_url = hosting.url_for(pid, d / "plan_clean.png")
    prompt = nanobanana.build_prompt(s["geometry"], s.get("finishes", {}), s.get("brand", {}))

    n = config.RENDER_CANDIDATES
    done = []

    def one(i: int):
        img = nanobanana.render(plan_url, prompt, job.stop_requested)
        path = out / f"job{job.id}_{i}.jpg"
        path.write_bytes(img)
        done.append(i)
        job.progress(10 + int(60 * len(done) / n), f"Render {i} of {n} finished")
        return path

    job.progress(10, f"Running {n} renders in parallel")
    try:
        with ThreadPoolExecutor(max_workers=n) as pool:
            paths = list(pool.map(one, range(1, n + 1)))
    except nanobanana.Stopped:
        raise Stopped()

    job.progress(75, "Claude Vision is checking each render against the plan")
    scores = judge.score_renders(paths, s["geometry"]["rooms"], d / "plan_clean.png")
    best = judge.best_index(scores)

    ids = []
    for i, (path, sc) in enumerate(zip(paths, scores)):
        ids.append(db.add_render(pid, job.id, "image", storage.rel(pid, path),
                                 is_best=int(i == best), **sc))
    db.update_project(pid, picked_render=ids[best])
    job.progress(95, f"Best render: {best + 1} ({scores[best]['total']}/20)")
    return {"renders": ids, "best": ids[best]}


# ── video ────────────────────────────────────────────────────────────────────

def video(job: Job) -> dict:
    pid = job.project_id
    project = db.get_project(pid)
    render_row = db.get_render(project["picked_render"]) if project["picked_render"] else None
    if not render_row:
        raise RuntimeError("Pick a render first")

    d = storage.project_dir(pid)
    src = storage.path_in_project(pid, render_row["path"])
    out = d / "video"
    out.mkdir(exist_ok=True)
    video_path, frame_path = out / f"job{job.id}.mp4", out / f"job{job.id}.png"

    job.progress(10, "Sharing the picked render with Happy Horse")
    url = hosting.url_for(pid, src)
    job.progress(20, "Sent to Happy Horse")
    last = {"msg": ""}

    def update(msg: str):
        if msg != last["msg"]:
            last["msg"] = msg
            job.progress(30 if "generating" in msg else 20, msg)

    happyhorse.make_video(url, video_path, frame_path, on_update=update)
    job.progress(90, "Video ready, still frame saved")

    rid = db.add_render(pid, job.id, "video", storage.rel(pid, video_path),
                        frame_path=storage.rel(pid, frame_path), source_render=render_row["id"])
    return {"video": rid}


STAGES = {"prepare": prepare, "render": render, "video": video}
