import pytest
from fastapi.testclient import TestClient

from app import db, stages, storage, worker
from app.main import app
from tests.conftest import make_brand_pdf, make_plan_pdf, make_zip


class FakeNanoBanana:
    """Sends back our own drawing, made larger like a real reply. Every 3rd one gets an
    invented dark wardrobe painted on the empty floor, so it should fail the checks."""

    def __init__(self):
        import threading
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, urls, prompt, stop):
        import io
        from PIL import Image, ImageDraw
        with self.lock:                     # renders run in parallel
            self.calls.append((list(urls), prompt))
            n = len(self.calls)
        img = Image.open(urls[0]).convert("RGB")
        if n % 3 == 1:
            # middle of the Study, which has nothing but a desk against the wall
            cx, cy = int(img.width * 0.74), int(img.height * 0.5)
            ImageDraw.Draw(img).rectangle((cx - 30, cy - 18, cx + 30, cy + 18), fill=(40, 35, 30))
        img = img.resize((img.width * 2, img.height * 2))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=95)
        return buf.getvalue()


@pytest.fixture
def fake_ai(monkeypatch):
    """Replace every AI call so tests are free, fast and offline."""
    from app.ai import hosting, specs

    monkeypatch.setattr(specs, "brand_spec", lambda p: {"project": "Test", "mood": "calm", "primary_colours": [
        {"name": "Plum", "hex": "#5b2a4e", "usage": "accents"}, {"name": "Cream", "hex": "#f3ead8", "usage": "fabric"}]})
    monkeypatch.setattr(specs, "finishes_spec", lambda ps: {"floor": {"description": "oak", "hex": "#c8a27a"}})
    monkeypatch.setattr(hosting, "url_for", lambda pid, path: str(path))
    fake = FakeNanoBanana()
    monkeypatch.setattr(stages.nanobanana, "render", fake)
    return fake


def client():
    return TestClient(app)


def upload(c):
    z = make_zip({"Plan 2D.pdf": make_plan_pdf(), "Brand.pdf": make_brand_pdf(), "renders/1.jpg": b"jpg"})
    return c.post("/api/projects", files={"file": ("Sample_Project.zip", z, "application/zip")},
                  data={"name": "Sample Project"})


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
    images = p["renders"]
    assert len(images) == 3
    best = next(r for r in images if r["is_best"])
    assert best["checks"]["passed"] and best["checks"]["total"] >= 95 and p["picked_render"] == best["id"]
    # the one with the invented wardrobe was caught by the checks
    caught = [r for r in images if not r["checks"]["passed"]]
    assert len(caught) == 1 and "invented" in caught[0]["checks"]["fails"]
    for key in ("url", "plain_url"):                        # with labels and without
        assert c.get(best[key]).status_code == 200

    # the user overrules the pick
    other = next(r for r in images if not r["is_best"])
    ok = c.post(f"/api/projects/{pid}/pick", json={"render_id": other["id"], "version": p["version"]})
    assert ok.status_code == 200
    stale = c.post(f"/api/projects/{pid}/pick", json={"render_id": best["id"], "version": p["version"]})
    assert stale.status_code == 409
    assert c.get(f"/api/projects/{pid}").json()["picked_render"] == other["id"]
    # there is no AI video job any more
    assert c.post(f"/api/projects/{pid}/jobs", json={"stage": "video"}).status_code == 400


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
    r = client().post("/api/projects", files={"file": ("x.zip", b"not a zip", "application/zip")},
                      data={"name": "Bad zip"})
    assert r.status_code == 400


def test_upload_without_a_floor_plan_is_refused():
    # only a brand guide: nothing to build 3D or renders from, so stop before any AI call
    z = make_zip({"Brand.pdf": make_brand_pdf(), "photos/1.jpg": b"jpg"})
    r = client().post("/api/projects", files={"file": ("x.zip", z, "application/zip")}, data={"name": "No plan"})
    assert r.status_code == 400
    assert "couldn't find a floor plan" in r.json()["detail"]
    assert client().get("/api/projects").json() == []    # nothing left behind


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


def test_upload_needs_a_name():
    z = make_zip({"Plan 2D.pdf": make_plan_pdf(), "Brand.pdf": make_brand_pdf()})
    r = client().post("/api/projects", files={"file": ("x.zip", z, "application/zip")}, data={"name": "   "})
    assert r.status_code == 400 and "name" in r.json()["detail"]


def test_renders_start_by_themselves_after_preparing(fake_ai, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "AUTO_RENDER", True)
    c = client()
    pid = upload(c).json()["project_id"]
    run_queue()                                   # runs prepare, which queues render, which runs too
    p = c.get(f"/api/projects/{pid}").json()
    assert len(p["renders"]) == 3 and p["picked_render"]
    assert [j["stage"] for j in db.project_jobs(pid)][::-1] == ["prepare", "render"]


def test_old_model_gets_furniture_added(fake_ai):
    import json
    from app import storage as st
    c = client()
    pid = upload(c).json()["project_id"]
    run_queue()
    path = st.project_dir(pid) / "model.json"
    m = json.loads(path.read_text()); m.pop("furniture"); m.pop("room_boxes"); m.pop("paving"); path.write_text(json.dumps(m))
    assert c.get(f"/api/projects/{pid}/model").json()["furniture"]
    assert "furniture" in json.loads(path.read_text())


def test_no_pass_means_another_round(fake_ai, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "RENDER_CANDIDATES", 1)   # 1 per round: the first is the bad one
    monkeypatch.setattr(config, "RENDER_MAX_ROUNDS", 2)   # off by default; still works when turned on
    c = client()
    pid = upload(c).json()["project_id"]
    run_queue()
    c.post(f"/api/projects/{pid}/jobs", json={"stage": "render"})
    run_queue()
    images = c.get(f"/api/projects/{pid}").json()["renders"]
    assert len(images) == 2 and len(fake_ai.calls) == 2
    best = next(r for r in images if r["is_best"])
    assert best["checks"]["passed"]


def _render_with(c, fake_ai, refuse):
    """Run one render job where NanoBanana refuses the calls `refuse(n)` says (n = 1, 2, …)."""
    real = fake_ai.__class__.__call__

    def flaky(self, urls, prompt, stop):
        with self.lock:
            k = len(self.calls) + 1
        if refuse(k):
            with self.lock:
                self.calls.append((list(urls), prompt))
            raise RuntimeError("NanoBanana failed: Google declined to generate an image for this request.")
        return real(self, urls, prompt, stop)

    fake_ai.__class__ = type("Flaky", (fake_ai.__class__,), {"__call__": flaky})
    pid = upload(c).json()["project_id"]
    run_queue()
    job = c.post(f"/api/projects/{pid}/jobs", json={"stage": "render"}).json()
    run_queue()
    return c.get(f"/api/jobs/{job['id']}").json(), c.get(f"/api/projects/{pid}").json()


def test_a_refused_render_is_retried(fake_ai):
    job, p = _render_with(client(), fake_ai, lambda k: k == 1)   # the very first call is refused
    assert job["status"] == "done" and len(p["renders"]) == 3


def test_one_render_refused_twice_still_keeps_the_others(fake_ai, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "RENDER_CANDIDATES", 3)
    monkeypatch.setattr(config, "RENDER_MAX_ROUNDS", 1)
    job, p = _render_with(client(), fake_ai, lambda k: k <= 2)   # one render's both tries refused
    assert job["status"] == "done"
    assert 2 <= len(p["renders"]) <= 3
    assert "refused by NanoBanana" in " ".join(job["log"]) or len(p["renders"]) == 3


def test_every_render_refused_fails_with_a_clear_message(fake_ai):
    job, p = _render_with(client(), fake_ai, lambda k: True)
    assert job["status"] == "failed" and "didn't return any image" in job["error"]
    assert "Google declined" in job["error"] and p["renders"] == []


def test_site_address_without_https_is_fixed(monkeypatch):
    import importlib
    from app import config
    monkeypatch.setenv("PUBLIC_BASE_URL", "primax-validator.onrender.com/")
    assert importlib.reload(config).PUBLIC_BASE_URL == "https://primax-validator.onrender.com"
    monkeypatch.setenv("PUBLIC_BASE_URL", "")
    importlib.reload(config)


def test_google_provider_gets_the_drawing_itself(fake_ai, monkeypatch):
    """With IMAGE_PROVIDER=google the drawing goes to Google as a file, with no links made."""
    from app import config
    from app.ai import hosting
    monkeypatch.setattr(config, "IMAGE_PROVIDER", "google")
    monkeypatch.setattr(hosting, "url_for", lambda *a: pytest.fail("no links for Google"))
    monkeypatch.setattr(stages.gemini_image, "render", fake_ai)
    c = client()
    pid = upload(c).json()["project_id"]
    run_queue()
    c.post(f"/api/projects/{pid}/jobs", json={"stage": "render"})
    run_queue()
    assert len(c.get(f"/api/projects/{pid}").json()["renders"]) == 3
    sent = fake_ai.calls[0][0]
    assert str(sent[0]).endswith("plan_styled.png")


def test_google_reply_is_read_from_the_model_output_step():
    import base64
    from app.ai import gemini_image
    body = {"steps": [{"type": "user_input"},
                      {"type": "model_output", "content": [{"type": "text", "text": "ok"},
                                                           {"type": "image", "data": base64.b64encode(b"IMG").decode()}]}]}
    assert gemini_image.output_image(body) == b"IMG"
    assert gemini_image.output_image({"steps": []}) is None


def test_regenerate_remakes_only_the_chosen_render(fake_ai):
    c = client()
    pid = upload(c).json()["project_id"]
    run_queue()
    c.post(f"/api/projects/{pid}/jobs", json={"stage": "render"})
    run_queue()
    before = c.get(f"/api/projects/{pid}").json()
    assert set(before["regenerations_left"].values()) == {2}           # 2 remakes for each render
    target = before["renders"][1]
    # a second batch of 3 isn't allowed: only single renders can be remade
    assert c.post(f"/api/projects/{pid}/jobs", json={"stage": "render"}).status_code == 409

    fake_ai.calls.clear()
    for left in (1, 0):
        r = c.post(f"/api/projects/{pid}/jobs", json={"stage": "regenerate", "render_id": target["id"]})
        assert r.status_code == 201
        run_queue()
        assert c.get(f"/api/jobs/{r.json()['id']}").json()["status"] == "done"
        assert c.get(f"/api/projects/{pid}").json()["regenerations_left"][str(target["id"])] == left
    assert len(fake_ai.calls) == 2                                   # one image per regenerate, not three

    after = c.get(f"/api/projects/{pid}").json()
    assert [r["id"] for r in after["renders"]] == [r["id"] for r in before["renders"]]   # same three renders
    new = next(r for r in after["renders"] if r["id"] == target["id"])
    assert new["url"] != target["url"]                               # with a new image
    others = [r["url"] for r in after["renders"] if r["id"] != target["id"]]
    assert others == [r["url"] for r in before["renders"] if r["id"] != target["id"]]  # the others untouched

    r = c.post(f"/api/projects/{pid}/jobs", json={"stage": "regenerate", "render_id": target["id"]})
    assert r.status_code == 409 and "Max attempts" in r.json()["detail"]
    # the other renders still have their own 2
    left = c.get(f"/api/projects/{pid}").json()["regenerations_left"]
    assert sorted(left.values()) == [0, 2, 2]


def test_regenerates_queue_up_and_run_in_turn(fake_ai):
    from app import db
    c = client()
    pid = upload(c).json()["project_id"]
    run_queue()
    c.post(f"/api/projects/{pid}/jobs", json={"stage": "render"})
    run_queue()
    a, b = [r["id"] for r in c.get(f"/api/projects/{pid}").json()["renders"]][:2]

    ja = c.post(f"/api/projects/{pid}/jobs", json={"stage": "regenerate", "render_id": a})
    jb = c.post(f"/api/projects/{pid}/jobs", json={"stage": "regenerate", "render_id": b})
    assert ja.status_code == jb.status_code == 201                    # both queued
    again = c.post(f"/api/projects/{pid}/jobs", json={"stage": "regenerate", "render_id": a})
    assert again.status_code == 409                                    # but not the same render twice
    p = c.get(f"/api/projects/{pid}").json()
    assert {r["render_id"] for r in p["regenerating"]} == {a, b}
    assert p["regenerations_left"][str(a)] == 1                        # queued ones count

    # one at a time per project: while the first runs, the second isn't handed out
    first = db.claim_job("w1")
    assert first["id"] == ja.json()["id"] and db.claim_job("w2") is None
    with db.tx() as conn:                                              # hand it back and let the queue run
        conn.execute("UPDATE jobs SET status='queued' WHERE id=?", (first["id"],))
    run_queue()
    for j in (ja, jb):
        assert c.get(f"/api/jobs/{j.json()['id']}").json()["status"] == "done"
    assert c.get(f"/api/projects/{pid}").json()["regenerating"] == []


def test_real_brand_guide_is_not_taken_for_a_plan(tmp_path, monkeypatch):
    # the sample brand guide has plenty of dark colour blocks, but no rooms
    import io, zipfile
    import pytest
    from pathlib import Path
    from app import ingest, storage
    sample_path = Path(__file__).parent.parent / "sample.zip"
    if not sample_path.exists():
        pytest.skip("sample.zip (the real project files) is only on the developer's machine")
    monkeypatch.setattr(storage, "project_dir", lambda pid: tmp_path / pid)
    sample = zipfile.ZipFile(sample_path)
    brand = next(n for n in sample.namelist() if "Brand" in n)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("brand.pdf", sample.read(brand))
    with pytest.raises(ingest.UploadError):
        ingest.unpack("p1", buf.getvalue())
    found = ingest.unpack("p2", sample_path.read_bytes())
    assert found["plan"] == "2D Plan.pdf" and found["brand"] == brand
