import pytest
from fastapi.testclient import TestClient

from app import db, stages, storage, worker
from app.main import app
from tests.conftest import make_brand_pdf, make_plan_pdf, make_zip


@pytest.fixture
def fake_ai(monkeypatch):
    """Replace every AI call so tests are free, fast and offline."""
    from app.ai import hosting, judge, specs

    monkeypatch.setattr(specs, "brand_spec", lambda p: {"project": "Test", "primary_colours": [], "mood": "calm"})
    monkeypatch.setattr(specs, "finishes_spec", lambda ps: {"floor": {"description": "oak", "hex": "#c8a27a"}})
    monkeypatch.setattr(hosting, "url_for", lambda pid, path: "https://example.test/x.png")
    monkeypatch.setattr(stages.nanobanana, "render", lambda url, prompt, stop: b"\xff\xd8fake")
    monkeypatch.setattr(judge, "score_renders", lambda paths, rooms, plan=None: [
        {"structural": 6 + i, "hallucinations": 10, "total": 16 + i, "notes": "ok"} for i in range(len(paths))])

    def fake_video(url, video_path, frame_path, frame_time=3.9, on_update=None):
        if on_update:
            on_update("Waiting in Happy Horse's queue (position 2)")
        video_path.write_bytes(b"mp4")
        frame_path.write_bytes(b"png")
    monkeypatch.setattr(stages.happyhorse, "make_video", fake_video)


def client():
    return TestClient(app)


def upload(c):
    z = make_zip({"Plan 2D.pdf": make_plan_pdf(), "Brand.pdf": make_brand_pdf(), "renders/1.jpg": b"jpg"})
    return c.post("/api/projects", files={"file": ("Sample_Project.zip", z, "application/zip")})


def run_queue():
    while worker.run_one("test-worker"):
        pass


def test_full_flow(fake_ai):
    c = client()
    r = upload(c)
    assert r.status_code == 201, r.text
    pid = r.json()["project_id"]
    assert r.json()["found"]["photos"] == 1

    run_queue()
    p = c.get(f"/api/projects/{pid}").json()
    assert p["status"] == "ready" and p["plan_source"] == "vector"
    assert {r["name"] for r in p["specs"]["geometry"]["rooms"]} == {"Bed 01", "Study"}
    assert c.get(p["files"]["model"]).status_code == 200
    assert c.get(p["files"]["plan_clean"]).status_code == 200

    job = c.post(f"/api/projects/{pid}/jobs", json={"stage": "render"}).json()
    run_queue()
    assert c.get(f"/api/jobs/{job['id']}").json()["status"] == "done"
    p = c.get(f"/api/projects/{pid}").json()
    images = [r for r in p["renders"] if r["kind"] == "image"]
    assert len(images) == 3
    best = next(r for r in images if r["is_best"])
    assert best["total"] == 18 and p["picked_render"] == best["id"]

    # the user overrules the judge
    other = next(r for r in images if not r["is_best"])
    ok = c.post(f"/api/projects/{pid}/pick", json={"render_id": other["id"], "version": p["version"]})
    assert ok.status_code == 200
    stale = c.post(f"/api/projects/{pid}/pick", json={"render_id": best["id"], "version": p["version"]})
    assert stale.status_code == 409

    c.post(f"/api/projects/{pid}/jobs", json={"stage": "video"})
    run_queue()
    p = c.get(f"/api/projects/{pid}").json()
    video = next(r for r in p["renders"] if r["kind"] == "video")
    assert video["source_render"] == other["id"]


def test_users_cannot_see_each_others_projects(fake_ai):
    alice, bob = client(), client()
    pid = upload(alice).json()["project_id"]
    run_queue()
    assert alice.get(f"/api/projects/{pid}").status_code == 200
    assert bob.get(f"/api/projects/{pid}").status_code == 404
    assert bob.get(f"/api/files/{pid}/plan.png").status_code == 404
    assert bob.post(f"/api/projects/{pid}/jobs", json={"stage": "render"}).status_code == 404


def test_second_job_on_same_project_is_rejected(fake_ai):
    c = client()
    pid = upload(c).json()["project_id"]
    run_queue()
    assert c.post(f"/api/projects/{pid}/jobs", json={"stage": "render"}).status_code == 201
    assert c.post(f"/api/projects/{pid}/jobs", json={"stage": "render"}).status_code == 409


def test_bad_upload():
    r = client().post("/api/projects", files={"file": ("x.zip", b"not a zip", "application/zip")})
    assert r.status_code == 400


def test_signed_links(fake_ai, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "PUBLIC_BASE_URL", "https://app.test")
    c = client()
    pid = upload(c).json()["project_id"]
    run_queue()
    url = storage.signed_url(pid, "plan_clean.png").replace("https://app.test", "")
    assert TestClient(app).get(url).status_code == 200           # no cookie, valid signature
    assert TestClient(app).get(url.replace("sig=", "sig=0")).status_code == 403
    assert TestClient(app).get(f"/api/files/{pid}/..%2F..%2Fapp.db").status_code == 404


def test_failed_stage_marks_job_failed(fake_ai, monkeypatch):
    c = client()
    pid = upload(c).json()["project_id"]
    run_queue()

    def boom(*a, **k):
        raise RuntimeError("NanoBanana timed out")
    monkeypatch.setattr(stages.nanobanana, "render", boom)
    job = c.post(f"/api/projects/{pid}/jobs", json={"stage": "render"}).json()
    run_queue()
    j = c.get(f"/api/jobs/{job['id']}").json()
    assert j["status"] == "failed" and "timed out" in j["error"]


def test_upload_uses_the_given_name():
    c = client()
    z = make_zip({"Plan 2D.pdf": make_plan_pdf(), "Brand.pdf": make_brand_pdf()})
    r = c.post("/api/projects", files={"file": ("x.zip", z, "application/zip")}, data={"name": "  Ascent Level 3  "})
    pid = r.json()["project_id"]
    assert c.get(f"/api/projects/{pid}").json()["name"] == "Ascent Level 3"
    assert [p["name"] for p in c.get("/api/projects").json()] == ["Ascent Level 3"]
