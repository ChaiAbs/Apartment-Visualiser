"""
HTTP API. It only does quick work: save uploads, create jobs, answer "how is my job?".
Slow work (PDF reading, AI calls, renders) happens in the worker.

Every route is scoped to the visitor's session (an anonymous user id in a cookie),
so two people never see or stop each other's jobs.
"""

from __future__ import annotations

import json
import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app import config, db, floorplan, ingest, storage, worker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
COOKIE = "av_uid"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    stop = threading.Event()
    if config.RUN_WORKER_IN_PROCESS:
        worker.start_threads(config.WORKER_THREADS, stop)
    yield
    stop.set()


app = FastAPI(title="Apartment Visualiser", lifespan=lifespan)


# ── session ──────────────────────────────────────────────────────────────────

def current_user(request: Request, response: Response) -> str:
    uid = db.ensure_user(request.cookies.get(COOKIE))
    if request.cookies.get(COOKIE) != uid:
        response.set_cookie(COOKIE, uid, max_age=60 * 60 * 24 * 365, httponly=True, samesite="lax",
                            secure=bool(config.PUBLIC_BASE_URL.startswith("https")))
    return uid


def own_project(pid: str, uid: str) -> dict:
    p = db.get_project(pid, uid)
    if not p:
        raise HTTPException(404, "Project not found")
    return p


def file_url(pid: str, rel_path: str | None) -> str | None:
    return f"/api/files/{pid}/{rel_path}" if rel_path else None


# ── routes ───────────────────────────────────────────────────────────────────

@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/projects")
def list_projects(uid: str = Depends(current_user)):
    return [{"id": p["id"], "name": p["name"], "status": p["status"], "created_at": p["created_at"]}
            for p in db.list_projects(uid)]


@app.post("/api/projects", status_code=201)
async def create_project(file: UploadFile = File(...), name: str = Form(""), style_from: str = Form(""),
                         uid: str = Depends(current_user)):
    data = await file.read()
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"Zip is larger than {config.MAX_UPLOAD_MB} MB")
    name = name.strip()[:80] or (
        Path(file.filename or "project").stem.replace("_", " ").replace("-", " ").strip() or "Project")
    if style_from and not db.get_project(style_from, uid):
        raise HTTPException(400, "The project to take the style from wasn't found")
    pid = db.create_project(uid, name, style_from or None)
    try:
        found = ingest.unpack(pid, data)
    except ingest.UploadError as e:
        db.update_project(pid, status="failed")
        raise HTTPException(400, str(e))
    job_id = db.create_job(pid, uid, "prepare")
    return {"project_id": pid, "job_id": job_id, "found": found}


def _style_from(p: dict, uid: str) -> dict | None:
    sib = db.get_project(p["style_from"], uid) if p.get("style_from") else None
    return {"id": sib["id"], "name": sib["name"]} if sib else None


@app.get("/api/projects/{pid}")
def get_project(pid: str, uid: str = Depends(current_user)):
    p = own_project(pid, uid)
    d = storage.project_dir(pid)
    jobs = db.project_jobs(pid)
    renders = db.project_renders(pid)
    active = next((j for j in jobs if j["status"] in db.ACTIVE), None)
    photos = sorted((d / "input" / "photos").glob("*"))
    return {
        "id": pid, "name": p["name"], "status": p["status"], "version": p["version"],
        "plan_source": p["plan_source"], "specs": p["specs"] or {},
        "picked_render": p["picked_render"],
        "style_from": _style_from(p, uid),
        "files": {
            "plan": file_url(pid, "plan.png") if (d / "plan.png").exists() else None,
            "plan_clean": file_url(pid, "plan_clean.png") if (d / "plan_clean.png").exists() else None,
            "plan_styled": file_url(pid, "plan_styled.png") if (d / "plan_styled.png").exists() else None,
            "model": f"/api/projects/{pid}/model" if (d / "model.json").exists() else None,
            "photos": [file_url(pid, storage.rel(pid, ph)) for ph in photos],
            "walkthrough": next((file_url(pid, w.name) for w in sorted(d.glob("walkthrough.*"))), None),
        },
        "renders": [{
            "id": r["id"], "job_id": r["job_id"], "kind": r["kind"], "url": file_url(pid, r["path"]),
            "structural": r["structural"], "hallucinations": r["hallucinations"], "total": r["total"],
            "notes": r["notes"], "is_best": bool(r["is_best"]), "checks": r.get("checks"),
            "ai_url": file_url(pid, r.get("ai_path")), "check_url": file_url(pid, r.get("diff_path")),
        } for r in renders if r["kind"] == "image"],
        "active_job": _job_out(active) if active else None,
        "last_job": _job_out(jobs[0]) if jobs else None,
    }


@app.get("/api/projects/{pid}/model")
def get_model(pid: str, uid: str = Depends(current_user)):
    own_project(pid, uid)
    d = storage.project_dir(pid)
    path = d / "model.json"
    if not path.exists():
        raise HTTPException(404, "No 3D model for this plan")
    model = json.loads(path.read_text())
    if "room_boxes" not in model and (d / "input" / "plan.pdf").exists():
        # projects made before furniture existed: rebuild once from the plan
        plan = floorplan.read_plan((d / "input" / "plan.pdf").read_bytes())
        if plan:
            model = floorplan.model_3d(plan)
            path.write_text(json.dumps(model))
    return JSONResponse(model)


WALKTHROUGH_TYPES = {"video/webm": "webm", "video/mp4": "mp4"}


@app.post("/api/projects/{pid}/walkthrough", status_code=201)
async def save_walkthrough(pid: str, file: UploadFile = File(...), uid: str = Depends(current_user)):
    """The browser records the 3D model and sends the clip here, so it's kept with the project."""
    own_project(pid, uid)
    ext = WALKTHROUGH_TYPES.get((file.content_type or "").split(";")[0])
    if not ext:
        raise HTTPException(415, "Walkthrough must be a WebM or MP4 video")
    data = await file.read()
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, "Video is too large")
    d = storage.project_dir(pid)
    for old in d.glob("walkthrough.*"):
        old.unlink()
    (d / f"walkthrough.{ext}").write_bytes(data)
    return {"url": file_url(pid, f"walkthrough.{ext}")}


class NewJob(BaseModel):
    stage: str


@app.post("/api/projects/{pid}/jobs", status_code=201)
def create_job(pid: str, body: NewJob, uid: str = Depends(current_user)):
    p = own_project(pid, uid)
    if body.stage != "render":
        raise HTTPException(400, "stage must be 'render'")
    if p["status"] != "ready":
        raise HTTPException(409, "The project is still being prepared")
    job_id = db.create_job(pid, uid, body.stage)
    if job_id is None:
        raise HTTPException(409, "This project already has a job running")
    return _job_out(db.get_job(job_id))


@app.get("/api/jobs/{job_id}")
def get_job(job_id: int, uid: str = Depends(current_user)):
    j = db.get_job(job_id, uid)
    if not j:
        raise HTTPException(404, "Job not found")
    return _job_out(j)


@app.post("/api/jobs/{job_id}/stop")
def stop_job(job_id: int, uid: str = Depends(current_user)):
    j = db.get_job(job_id, uid)
    if not j:
        raise HTTPException(404, "Job not found")
    db.request_stop(job_id)
    return _job_out(db.get_job(job_id))


class Pick(BaseModel):
    render_id: int
    version: int


@app.post("/api/projects/{pid}/pick")
def pick(pid: str, body: Pick, uid: str = Depends(current_user)):
    own_project(pid, uid)
    r = db.get_render(body.render_id)
    if not r or r["project_id"] != pid or r["kind"] != "image":
        raise HTTPException(404, "Render not found")
    if not db.pick_render(pid, body.render_id, body.version):
        raise HTTPException(409, "This project changed since you loaded it. Reload and try again.")
    return {"picked_render": body.render_id, "version": db.get_project(pid)["version"]}


@app.get("/api/files/{pid}/{rel_path:path}")
def get_file(pid: str, rel_path: str, request: Request, exp: int | None = None, sig: str | None = None):
    """Owner (cookie) or a valid signed link. Never public."""
    if exp is not None and sig is not None:
        if not storage.verify(pid, rel_path, exp, sig):
            raise HTTPException(403, "Link expired or invalid")
    else:
        uid = request.cookies.get(COOKIE)
        if not uid or not db.get_project(pid, uid):
            raise HTTPException(404, "Not found")
    try:
        path = storage.path_in_project(pid, rel_path)
    except ValueError:
        raise HTTPException(404, "Not found")
    if not path.is_file() or path.parent.name == "input" and path.suffix == ".pdf":
        raise HTTPException(404, "Not found")
    return FileResponse(path)


def _job_out(j: dict) -> dict:
    return {k: j[k] for k in ("id", "project_id", "stage", "status", "progress", "message",
                              "error", "result", "attempts", "created_at", "started_at", "finished_at")} | {
        "log": [line for line in (j.get("log") or "").splitlines() if line][-12:]}


# ── frontend ─────────────────────────────────────────────────────────────────

if config.FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=config.FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        candidate = (config.FRONTEND_DIST / path).resolve()
        if path and candidate.is_file() and config.FRONTEND_DIST.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(config.FRONTEND_DIST / "index.html")
