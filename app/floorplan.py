"""
Floor plan reading, done with code instead of AI.

Architect PDFs usually contain the plan as real vector shapes: walls are solid
dark fills, furniture and tiles are thin lines, and room names are text. This
module uses that to:

  1. find the walls, room labels and the drawing scale,
  2. draw a clean plan (walls + room names only) for the image model, and
  3. build a simple 3D model (wall boxes + floor) for the browser.

If a PDF has no vector walls (a scan), `read_plan` returns None and the caller
falls back to the old raster crop.
"""

from __future__ import annotations

import io
import logging
import math
import re
from dataclasses import dataclass, field
from statistics import median

import fitz  # PyMuPDF
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

from app import furnish

log = logging.getLogger(__name__)

DARK = 0.15            # a fill this dark (0 = black) counts as wall
MIN_WALL_SHAPES = 8    # fewer than this and we treat the PDF as "no vector walls"
CELL_M = 0.05          # 3D grid size in metres
FLOOR_GAP_M = 4.5      # widest opening bridged when finding the indoor floor
DIM_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*x\s*(\d+(?:\.\d+)?)$")


@dataclass
class Room:
    name: str
    x: float                      # label position in PDF points
    y: float
    width_m: float | None = None
    depth_m: float | None = None


@dataclass
class Plan:
    page_size: tuple[float, float]
    bbox: tuple[float, float, float, float]       # walls bounding box, PDF points
    walls: list[list[tuple[float, float]]]        # wall outlines, PDF points
    outlines: list[tuple[list[tuple[float, float]], float]] = field(default_factory=list)
    lines: list[list[tuple[float, float]]] = field(default_factory=list)   # every stroke in the plan
    long_lines: list[tuple[tuple[float, float], tuple[float, float]]] = field(default_factory=list)  # straight, ≥ 0.8 m
    rooms: list[Room] = field(default_factory=list)
    metres_per_pt: float = 0.03528                 # 1:100 on paper until calibrated


# ── reading ──────────────────────────────────────────────────────────────────

def _subpaths(items, min_points: int = 3) -> list[list[tuple[float, float]]]:
    """Turn PyMuPDF path items into closed point lists (curves flattened)."""
    out, cur, last = [], [], None
    for it in items:
        kind = it[0]
        if kind == "re":
            r = it[1]
            out.append([(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)])
            last = None
            continue
        if kind == "qu":
            q = it[1]
            out.append([(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y)])
            last = None
            continue
        start = it[1]
        if last is None or abs(start.x - last.x) > 0.01 or abs(start.y - last.y) > 0.01:
            if len(cur) >= min_points:
                out.append(cur)
            cur = [(start.x, start.y)]
        if kind == "l":
            end = it[2]
            cur.append((end.x, end.y))
        elif kind == "c":
            p0, p1, p2, p3 = it[1], it[2], it[3], it[4]
            for t in (0.25, 0.5, 0.75, 1.0):
                mt = 1 - t
                x = mt**3 * p0.x + 3 * mt**2 * t * p1.x + 3 * mt * t**2 * p2.x + t**3 * p3.x
                y = mt**3 * p0.y + 3 * mt**2 * t * p1.y + 3 * mt * t**2 * p2.y + t**3 * p3.y
                cur.append((x, y))
            end = p3
        last = end
    if len(cur) >= min_points:
        out.append(cur)
    return out


def _largest_cluster(rects: list[fitz.Rect], gap: float = 40) -> fitz.Rect:
    """The biggest group of wall shapes — drops logos and the info panel."""
    groups: list[fitz.Rect] = []
    for r in sorted(rects, key=lambda r: -r.get_area()):
        for i, g in enumerate(groups):
            if fitz.Rect(g.x0 - gap, g.y0 - gap, g.x1 + gap, g.y1 + gap).intersects(r):
                groups[i] = g | r
                break
        else:
            groups.append(fitz.Rect(r))
    # merge groups that grew into each other
    merged = True
    while merged and len(groups) > 1:
        merged = False
        for i in range(len(groups)):
            for j in range(i + 1, len(groups)):
                a, b = groups[i], groups[j]
                if fitz.Rect(a.x0 - gap, a.y0 - gap, a.x1 + gap, a.y1 + gap).intersects(b):
                    groups[i] = a | b
                    groups.pop(j)
                    merged = True
                    break
            if merged:
                break
    return max(groups, key=lambda g: g.get_area())


def _rooms_from_text(page: fitz.Page, bbox: fitz.Rect) -> list[Room]:
    """Room labels: an upper-case name with an optional 'W x D' line just below."""
    words = [w for w in page.get_text("words") if bbox.contains(fitz.Point(w[0], w[1]))]
    lines: dict[tuple[int, int], list] = {}
    for w in words:
        lines.setdefault((w[5], w[6]), []).append(w)
    entries = []
    for ws in lines.values():
        ws.sort(key=lambda w: w[0])
        text = " ".join(w[4] for w in ws)
        x0, y0 = min(w[0] for w in ws), min(w[1] for w in ws)
        x1, y1 = max(w[2] for w in ws), max(w[3] for w in ws)
        entries.append((text, (x0 + x1) / 2, (y0 + y1) / 2))

    names = [e for e in entries if re.search(r"[A-Za-z]{2,}", e[0]) or e[0].endswith(".")]
    dims = [e for e in entries if DIM_RE.match(e[0])]
    rooms, used = [], set()
    for text, cx, cy in names:
        best, best_d = None, 1e9
        for i, (dt, dx, dy) in enumerate(dims):
            d = abs(dx - cx) + abs(dy - cy)
            if i not in used and 0 < dy - cy < 25 and abs(dx - cx) < 30 and d < best_d:
                best, best_d = i, d
        room = Room(name=text.title().replace("'Y", "'y"), x=cx, y=cy)
        if best is not None:
            used.add(best)
            w, d = DIM_RE.match(dims[best][0]).groups()
            room.width_m, room.depth_m = float(w), float(d)
        rooms.append(room)
    return rooms


def read_plan(pdf_bytes: bytes) -> Plan | None:
    """Read walls, rooms and scale from page 1. None if there are no vector walls."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page = doc[0]
    drawings = page.get_drawings()
    fills = [d for d in drawings
             if d["type"] in ("f", "fs") and d.get("fill") and max(d["fill"]) < DARK]
    if len(fills) < MIN_WALL_SHAPES:
        return None

    area = _largest_cluster([d["rect"] for d in fills])
    walls = []
    for d in fills:
        if area.contains(d["rect"]):
            walls.extend(_subpaths(d["items"]))

    # thick dark strokes inside the plan (window frames, outer edges)
    outlines = []
    for d in drawings:
        w = d.get("width") or 0
        r = d["rect"]
        inside = r.x1 >= area.x0 - 5 and r.x0 <= area.x1 + 5 and r.y1 >= area.y0 - 5 and r.y0 <= area.y1 + 5
        if d["type"] == "s" and w >= 1.0 and inside:
            outlines.extend((sp, w) for sp in _subpaths(d["items"], min_points=2))

    pad = 20
    label_area = fitz.Rect(area.x0 - pad, area.y0 - pad, area.x1 + pad, area.y1 + pad)
    plan = Plan(
        page_size=(page.rect.width, page.rect.height),
        bbox=(area.x0, area.y0, area.x1, area.y1),
        walls=walls,
        outlines=outlines,
        rooms=_rooms_from_text(page, label_area),
    )
    plan.metres_per_pt = calibrate_scale(plan)
    _add_surroundings(plan, drawings, area)
    return plan


def _add_surroundings(plan: Plan, drawings: list, area: fitz.Rect, reach_m: float = 4.0) -> None:
    """
    Keep every line drawn within `reach_m` of the walls (terraces and balconies often stick out
    past them), and grow the plan's area to include them. A drawing only counts if it sits fully
    inside that zone, so a page border, title block or info panel can't drag the area out.
    """
    reach = reach_m / plan.metres_per_pt
    zone = fitz.Rect(area.x0 - reach, area.y0 - reach, area.x1 + reach, area.y1 + reach)
    min_len = 0.8 / plan.metres_per_pt
    x0, y0, x1, y1 = plan.bbox
    for d in drawings:
        if d["type"] not in ("s", "fs") or not zone.contains(d["rect"]):
            continue
        plan.lines.extend(_subpaths(d["items"], min_points=2))
        plan.long_lines.extend((tuple(it[1]), tuple(it[2])) for it in d["items"]
                               if it[0] == "l" and math.dist(it[1], it[2]) >= min_len)
        r = d["rect"]
        x0, y0, x1, y1 = min(x0, r.x0), min(y0, r.y0), max(x1, r.x1), max(y1, r.y1)
    plan.bbox = (x0, y0, x1, y1)


# ── scale ────────────────────────────────────────────────────────────────────

def _wall_mask(plan: Plan, px_per_pt: float, with_outlines: bool = False) -> tuple[np.ndarray, float, float]:
    x0, y0, x1, y1 = plan.bbox
    w, h = int((x1 - x0) * px_per_pt) + 4, int((y1 - y0) * px_per_pt) + 4
    img = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(img)
    tx = lambda x, y: ((x - x0) * px_per_pt + 2, (y - y0) * px_per_pt + 2)
    for poly in plan.walls:
        draw.polygon([tx(x, y) for x, y in poly], fill=255)
    if with_outlines:
        for poly, width in plan.outlines:
            draw.line([tx(x, y) for x, y in poly], fill=255, width=max(1, int(width * px_per_pt)))
    return np.array(img) > 0, x0 - 2 / px_per_pt, y0 - 2 / px_per_pt


def calibrate_scale(plan: Plan) -> float:
    """
    Metres per PDF point, from the labelled room sizes.
    From each label, measure to the nearest wall left/right and up/down,
    compare with the written dimensions, and take the median.
    """
    ppp = 2.0
    mask, ox, oy = _wall_mask(plan, ppp)
    h, w = mask.shape
    ratios = []
    for r in plan.rooms:
        if not r.width_m:
            continue
        cx, cy = int((r.x - ox) * ppp), int((r.y - oy) * ppp)
        if not (0 <= cx < w and 0 <= cy < h):
            continue
        row, col = mask[cy, :], mask[:, cx]
        left = next((i for i in range(cx, -1, -1) if row[i]), None)
        right = next((i for i in range(cx, w) if row[i]), None)
        up = next((i for i in range(cy, -1, -1) if col[i]), None)
        down = next((i for i in range(cy, h) if col[i]), None)
        if None in (left, right, up, down):
            continue
        span_x, span_y = (right - left) / ppp, (down - up) / ppp
        # the label may list the sides in either order — use the closer match
        a = (r.width_m / span_x, r.depth_m / span_y)
        b = (r.depth_m / span_x, r.width_m / span_y)
        pair = a if abs(a[0] - a[1]) <= abs(b[0] - b[1]) else b
        if abs(pair[0] - pair[1]) / max(pair) < 0.25:  # both sides agree → trust it
            ratios.extend(pair)
    return round(median(ratios), 5) if len(ratios) >= 2 else plan.metres_per_pt


# ── clean image for the image model ──────────────────────────────────────────

def clean_image(plan: Plan, px_per_m: float = 60) -> bytes:
    """
    A clean plan: walls, window lines and room names only.
    No furniture, tiles, dimensions, logos or info panel.
    """
    s = px_per_m * plan.metres_per_pt          # pixels per PDF point
    x0, y0, x1, y1 = plan.bbox
    margin = 40
    W, H = int((x1 - x0) * s) + 2 * margin, int((y1 - y0) * s) + 2 * margin
    img = Image.new("RGB", (W, H), "white")
    draw = ImageDraw.Draw(img)
    tx = lambda x, y: ((x - x0) * s + margin, (y - y0) * s + margin)

    for poly, width in plan.outlines:
        draw.line([tx(*p) for p in poly], fill=(40, 40, 40), width=max(2, int(width * s * 0.8)))
    for poly in plan.walls:
        draw.polygon([tx(*p) for p in poly], fill="black")

    font = _font(max(14, int(0.28 * px_per_m)))
    for r in plan.rooms:
        label = r.name.upper()
        if r.width_m:
            label += f"\n{r.width_m:g} x {r.depth_m:g}"
        cx, cy = tx(r.x, r.y)
        draw.multiline_text((cx, cy), label, fill=(20, 20, 20), font=font, anchor="mm", align="center")

    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _font(size: int):
    for name in ("Arial.ttf", "DejaVuSans.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


# ── 3D model for the browser ─────────────────────────────────────────────────

def _boxes(mask: np.ndarray) -> list[tuple[int, int, int, int]]:
    """Merge filled grid cells into rectangles: (col, row, width, height)."""
    boxes, open_runs = [], {}
    h, w = mask.shape
    for y in range(h + 1):
        runs = set()
        if y < h:
            row = mask[y]
            x = 0
            while x < w:
                if row[x]:
                    s = x
                    while x < w and row[x]:
                        x += 1
                    runs.add((s, x))
                else:
                    x += 1
        nxt = {}
        for run, y0 in open_runs.items():
            if run in runs:
                nxt[run] = y0
            else:
                boxes.append((run[0], y0, run[1] - run[0], y - y0))
        for run in runs:
            nxt.setdefault(run, y)
        open_runs = nxt
    return boxes


def _paving(plan: Plan, walls: np.ndarray, indoor: np.ndarray, ppp: float, ox: float, oy: float) -> np.ndarray:
    """
    Outdoor floor the plan draws: terraces, balconies, courtyards, whatever they're called.

    1. Everything the drawing encloses (all its lines, small gaps closed) that is outside
       the indoor floor is paving.
    2. Architects draw paving as a grid of long straight lines. Areas dense with those,
       joined onto step 1, are paving too: that takes back the strip of terrace the indoor
       fill spilled into (glass doors are thin lines, not walls). Furniture is drawn with
       short or curved lines, so a sofa beside the glass doesn't count.
    """
    h, w = walls.shape
    tx = lambda x, y: ((x - ox) * ppp, (y - oy) * ppp)
    every, long_ = Image.new("L", (w, h), 0), Image.new("L", (w, h), 0)
    de, dl = ImageDraw.Draw(every), ImageDraw.Draw(long_)
    for sp in plan.lines:
        de.line([tx(*p) for p in sp], fill=255)
    for a, b in plan.long_lines:
        dl.line([tx(*a), tx(*b)], fill=255)
    lines = (np.asarray(every) > 0) & ~walls
    grid = (np.asarray(long_) > 0) & ~walls
    del every, long_, de, dl

    g = int(0.6 / CELL_M)
    closed = ndimage.binary_closing(np.pad(lines | walls, g), np.ones((g, g)))[g:-g, g:-g]
    drawn = ndimage.binary_fill_holes(closed) & ~walls
    outside = drawn & ~indoor
    if not outside.any():
        return outside

    dense = ndimage.uniform_filter(grid.astype(np.float32), size=12) > 0.1
    dense = ndimage.binary_opening(dense, np.ones((6, 6))) & drawn
    lab, _ = ndimage.label(dense | outside)
    touching = np.setdiff1d(np.unique(lab[outside]), [0])
    paving = ndimage.binary_closing(np.isin(lab, touching), iterations=2) & drawn
    # drop hairline slivers along windows: keep the indoor part only where it's a real area
    spill = ndimage.binary_opening(paving & indoor, np.ones((8, 8)))
    paving = (paving & ~indoor) | spill
    # tiny specks (a door swing outside, a logo corner) aren't terraces
    lab, n = ndimage.label(paving)
    if n:
        sizes = ndimage.sum(paving, lab, range(1, n + 1))
        paving = np.isin(lab, [i + 1 for i, s in enumerate(sizes) if s * CELL_M ** 2 >= 1.0])
    return paving


def model_3d(plan: Plan, wall_height_m: float = 2.7) -> dict:
    """
    Walls as boxes and the indoor floor as tiles, in metres, ready for Three.js.
    x runs left→right on the plan, z runs top→bottom, y is up.
    """
    ppp = 1 / (CELL_M / plan.metres_per_pt)     # grid cells per PDF point
    walls, ox, oy = _wall_mask(plan, ppp)

    # indoor floor: bridge openings (doors, glazing) up to FLOOR_GAP_M wide, then fill the enclosed area.
    # Big gaps are needed because glazed walls are thin lines, not solid fills.
    g = int(FLOOR_GAP_M / CELL_M)
    # a square closing, done as max-then-min filters: same cells as binary_closing with a g×g square,
    # but a few MB instead of ~500 MB (which crashed Render's 512 MB free plan)
    padded = np.pad(walls, g).astype(np.uint8)
    closed = ndimage.minimum_filter(ndimage.maximum_filter(padded, size=g, mode="constant", origin=-1),
                                    size=g, mode="constant").astype(bool)
    indoor = ndimage.binary_fill_holes(closed)[g:-g, g:-g] & ~walls
    paving = _paving(plan, walls, indoor, ppp, ox, oy)
    indoor &= ~paving

    def to_m(b):
        c, r, bw, bh = b
        return [round(c * CELL_M, 3), round(r * CELL_M, 3), round(bw * CELL_M, 3), round(bh * CELL_M, 3)]

    h, w = walls.shape
    model = {
        "unit": "m",
        "size": [round(w * CELL_M, 2), round(h * CELL_M, 2)],
        "wall_height": wall_height_m,
        "walls": [to_m(b) for b in _boxes(walls)],
        "floor": [to_m(b) for b in _boxes(indoor)],
        "paving": [to_m(b) for b in _boxes(paving)],
        "rooms": [
            {"name": r.name,
             "x": round((r.x - ox) * ppp * CELL_M, 2),
             "z": round((r.y - oy) * ppp * CELL_M, 2),
             "width_m": r.width_m, "depth_m": r.depth_m}
            for r in plan.rooms
        ],
    }
    try:
        with_lines, _, _ = _wall_mask(plan, ppp, with_outlines=True)
        labels = [{"name": r.name, "row": int((r.y - oy) * ppp), "col": int((r.x - ox) * ppp),
                   "width_m": r.width_m, "depth_m": r.depth_m} for r in plan.rooms]
        model["furniture"], model["room_boxes"] = furnish.furnish_with_rooms(
            labels, walls, with_lines & ~walls, indoor, CELL_M, paving=paving)
    except Exception:  # furniture is a nice-to-have; never lose the model over it
        log.exception("furnishing failed")
        model["furniture"], model["room_boxes"] = [], []
    return _crop(model, walls | indoor | paving)


def _crop(model: dict, content: np.ndarray, margin_m: float = 0.3) -> dict:
    """Trim empty space (dimension lines etc. near the plan widen the area) to walls + floors."""
    rows, cols = np.nonzero(content)
    if not len(rows):
        return model
    m = int(margin_m / CELL_M)
    r0, c0 = max(0, rows.min() - m), max(0, cols.min() - m)
    r1, c1 = min(content.shape[0], rows.max() + 1 + m), min(content.shape[1], cols.max() + 1 + m)
    dx, dz = round(c0 * CELL_M, 3), round(r0 * CELL_M, 3)
    shift = lambda b: [round(b[0] - dx, 3), round(b[1] - dz, 3), b[2], b[3]]
    for key in ("walls", "floor", "paving"):
        model[key] = [shift(b) for b in model[key]]
    for items in (model["rooms"], model.get("furniture", []), model.get("room_boxes", [])):
        for it in items:
            it["x"] = round(it["x"] - dx, 3)
            it["z"] = round(it["z"] - dz, 3)
    model["size"] = [round(float(c1 - c0) * CELL_M, 2), round(float(r1 - r0) * CELL_M, 2)]
    return model


def geometry_spec(plan: Plan) -> dict:
    """The room list in the same shape the AI geometry extractor used to return."""
    return {"rooms": [{"name": r.name, "width_m": r.width_m or 0, "depth_m": r.depth_m or 0}
                      for r in plan.rooms]}


# ── fallback for scans ───────────────────────────────────────────────────────

def crop_info_panel(png_bytes: bytes) -> bytes:
    """Raster fallback: crop off a brand/info panel on the right, found by the white gap before it."""
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    gray = np.asarray(img, dtype=np.float32).mean(axis=2)
    col_std = gray.std(axis=0)
    w = gray.shape[1]
    min_gap, crop_x, in_white, white_start = int(w * 0.05), w, False, w
    for x in range(w - 1, w // 3, -1):
        is_white = col_std[x] < 5.0
        if is_white and not in_white:
            white_start, in_white = x, True
        elif not is_white and in_white:
            if white_start - x >= min_gap:
                crop_x = white_start + 1
                break
            in_white = False
    if crop_x >= w - 10:
        return png_bytes
    buf = io.BytesIO()
    img.crop((0, 0, crop_x, img.height)).save(buf, "PNG")
    return buf.getvalue()
