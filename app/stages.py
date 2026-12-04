"""
The work each job does. Every stage gets a `Job` it uses to report progress and
to check whether the user pressed Stop.

  prepare  read the plan with code, draw the clean plan and 3D model, read brand + finishes with Claude
  render   NanoBanana restyles a furnished plan drawn by code; code checks each result,
           puts the real walls and room names back on top, and picks the best that passed

Video isn't a job: the browser records a walkthrough of the furnished 3D model.
"""

from __future__ import annotations

import json
import gc
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from dataclasses import dataclass

import fitz
import numpy as np
from PIL import Image

from app import checks, config, db, floorplan, storage, styleplan
from app.ai import gemini_image, hosting, nanobanana, specs

log = logging.getLogger(__name__)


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

    project = db.get_project(pid)
    sibling = db.get_project(project["style_from"]) if project.get("style_from") else None
    if sibling and sibling.get("specs"):
        # same development: reuse its style card so every lot looks like the same project
        job.progress(30, f"Using the style card from “{sibling['name']}” (same development)")
        brand, finishes = sibling["specs"].get("brand", {}), sibling["specs"].get("finishes", {})
    else:
        job.progress(30, "Claude is reading the brand guide and reference photos")
        with ThreadPoolExecutor(max_workers=2) as pool:
            brand_f = pool.submit(specs.brand_spec, brand_pdf) if brand_pdf.exists() else None
            fin_f = pool.submit(specs.finishes_spec, photos) if photos else None
            brand = brand_f.result() if brand_f else {}
            job.progress(60, "Brand guide read; Claude is reading the reference photos")
            finishes = fin_f.result() if fin_f else {}

    all_specs = {"geometry": geometry, "brand": brand, "finishes": finishes}
    if (d / "model.json").exists():
        job.progress(90, "Drawing the furnished plan in the project's colours")
        draw_styled_plan(pid, all_specs)
    db.update_project(pid, status="ready", plan_source=source, specs=all_specs)
    out = {"plan_source": source, "rooms": len(geometry.get("rooms", []))}
    if config.AUTO_RENDER and (d / "model.json").exists():
        out["then"] = "render"     # the worker queues the render job straight after this one
    return out


# ── render ───────────────────────────────────────────────────────────────────

def draw_styled_plan(pid: str, all_specs: dict):
    """The furnished plan, drawn by code in the project's colours: NanoBanana's input."""
    d = storage.project_dir(pid)
    model = json.loads((d / "model.json").read_text())
    palette = styleplan.palette_from(all_specs)
    img, masks = styleplan.draw(model, palette)
    img.save(d / "plan_styled.png")
    return img, masks, palette


def _refresh_model(pid: str) -> None:
    """Models saved before room rectangles existed are rebuilt once from the plan."""
    d = storage.project_dir(pid)
    model = json.loads((d / "model.json").read_text())
    if "paving" not in model and (d / "input" / "plan.pdf").exists():
        plan = floorplan.read_plan((d / "input" / "plan.pdf").read_bytes())
        if plan:
            (d / "model.json").write_text(json.dumps(floorplan.model_3d(plan)))


def _style_reference(project: dict) -> tuple[str, Path] | None:
    """The chosen render of the project this one takes its style from, if any."""
    sib = db.get_project(project["style_from"]) if project.get("style_from") else None
    if not sib or not sib.get("picked_render"):
        return None
    r = db.get_render(sib["picked_render"])
    return (sib["id"], storage.path_in_project(sib["id"], r["path"])) if r else None


def _flags_overlay(aligned: np.ndarray, masks: dict, result: dict, size: tuple[int, int]) -> Image.Image:
    """
    A see-through layer, the same size as the final image, marking what the checks flagged:
    red = something added to empty floor, blue = a wall the AI lost. Shown on top in the app,
    never baked into the image.
    """
    dark = (aligned @ np.array([0.2126, 0.7152, 0.0722], np.float32)) < 0.35 * 255
    layer = np.zeros(aligned.shape[:2] + (4,), np.uint8)
    layer[masks["walls"] & ~dark] = (40, 110, 255, 200)
    layer[result["changed_mask"]] = (235, 30, 30, 170)
    return Image.fromarray(layer, "RGBA").resize(size, Image.NEAREST)


def render(job: Job) -> dict:
    pid = job.project_id
    project = db.get_project(pid)
    s = project["specs"]
    d = storage.project_dir(pid)
    if not (d / "model.json").exists():
        raise RuntimeError("Renders need a floor plan PDF with vector walls (this one looks scanned)")
    out = d / "renders"
    out.mkdir(exist_ok=True)

    job.progress(3, "Drawing the furnished plan in the project's colours")
    _refresh_model(pid)
    drawn_img, masks, palette = draw_styled_plan(pid, s)
    drawn = np.asarray(drawn_img)
    drawn_lab = checks.lab(drawn)
    check_lock = threading.Lock()   # renders arrive in parallel, but are checked one at a time (512 MB servers)

    ref = _style_reference(project)
    inputs = [d / "plan_styled.png"] + ([ref[1]] if ref else [])
    if config.IMAGE_PROVIDER == "google":
        # Google takes the images inside the request
        send = lambda: gemini_image.render(inputs, prompt, job.stop_requested)
    else:
        # NanoBanana's reseller fetches them from links
        urls = [hosting.url_for(pid, inputs[0])] + ([hosting.url_for(*ref)] if ref else [])
        send = lambda: nanobanana.render(urls, prompt, job.stop_requested)
    model = json.loads((d / "model.json").read_text())
    prompt = nanobanana.build_prompt(s.get("finishes", {}), s.get("brand", {}), has_reference=bool(ref),
                                     inventory=styleplan.inventory(model))

    n, rounds = config.RENDER_CANDIDATES, config.RENDER_MAX_ROUNDS
    results = []          # (path, ai_path, (plain_path, flags_path), score)

    errors: list[str] = []

    def ask(tag: str) -> bytes | None:
        """One NanoBanana render, tried up to RENDER_TRIES times. None if every try failed."""
        for attempt in range(1, config.RENDER_TRIES + 1):
            try:
                return send()
            except nanobanana.Stopped:
                raise
            except Exception as e:  # refusals, timeouts, network errors: try again, then give up on this one
                log.warning("render %s try %d failed: %s", tag, attempt, e)
                if attempt == config.RENDER_TRIES:
                    errors.append(str(e))
        return None

    # progress moves as each render comes back, not only when the whole round ends
    state = {"base": 10, "span": 70, "done": 0}
    tick_lock = threading.Lock()

    def tick():
        with tick_lock:
            state["done"] += 1
            pct = state["base"] + state["span"] * state["done"] // n
            job.progress(pct, f"{state['done']} of {n} renders back and checked")

    def one(tag: str):
        try:
            return _one(tag)
        finally:
            tick()

    def _one(tag: str):
        raw = ask(tag)
        if raw is None:
            return None
        ai_path, path, plain_path, flags_path = (
            out / f"job{job.id}_{tag}{suffix}" for suffix in ("_ai.jpg", ".jpg", "_plain.jpg", "_flags.png"))
        ai_path.write_bytes(raw)
        del raw
        with check_lock:
            with Image.open(ai_path) as ai:
                ai.load()
                aligned, params = checks.align(ai, masks["walls"])
                result = checks.score(aligned, drawn, masks, palette, drawn_lab)
                full = checks.align_full(ai, masks["walls"].shape, params)
                _flags_overlay(aligned, masks, result, full.size).save(flags_path, optimize=True)
                del aligned
            styleplan.overlay(full, masks, labels=False).save(plain_path, quality=92)
            styleplan.overlay(full, masks).save(path, quality=92)
            del full
            gc.collect()
        return path, ai_path, (plain_path, flags_path), result

    try:
        for rnd in range(rounds):
            label = "" if rnd == 0 else " (another round: none passed yet)"
            state.update(base=10 + 70 * rnd // rounds, span=70 // rounds, done=0)
            job.progress(state["base"], f"NanoBanana is restyling {n} versions in parallel{label}")
            with ThreadPoolExecutor(max_workers=n) as pool:
                batch = [r for r in pool.map(one, [f"{rnd + 1}_{i}" for i in range(1, n + 1)]) if r]
            results += batch
            passed = [r for r in batch if r[3]["passed"]]
            failed = f", {n - len(batch)} refused by NanoBanana" if len(batch) < n else ""
            job.progress(10 + 70 * (rnd + 1) // rounds,
                         f"Checked round {rnd + 1}: {len(passed)} of {len(batch)} met every check{failed}")
            if passed:
                break
    except nanobanana.Stopped:
        raise Stopped()

    if not results:
        raise RuntimeError(f"NanoBanana didn't return any image ({config.RENDER_TRIES} tries each). "
                           f"Last error: {errors[-1] if errors else 'unknown'}")
    best = max(range(len(results)), key=lambda i: (results[i][3]["passed"], results[i][3]["total"]))
    ids = []
    for i, (path, ai_path, (plain_path, flags_path), sc) in enumerate(results):
        public = {k: v for k, v in sc.items() if k != "changed_mask"}
        ids.append(db.add_render(
            pid, job.id, storage.rel(pid, path),
            ai_path=storage.rel(pid, ai_path), plain_path=storage.rel(pid, plain_path),
            diff_path=storage.rel(pid, flags_path),
            structural=round(sc["walls_kept"] * 100), hallucinations=round(sc["invented"] * 100),
            total=sc["total"], notes=checks.describe(sc), checks=json.dumps(public), is_best=int(i == best)))
    db.update_project(pid, picked_render=ids[best])
    win = results[best][3]
    met = 4 - len(win["fails"])
    job.progress(97, "Best render meets every check" if win["passed"] else f"Best render meets {met} of 4 checks")
    return {"renders": ids, "best": ids[best], "passed": sum(r[3]["passed"] for r in results)}


STAGES = {"prepare": prepare, "render": render}
