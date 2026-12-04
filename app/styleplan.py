"""
The image NanoBanana restyles, drawn by code.

Instead of handing the image model a bare plan (and letting it decide where walls,
rooms and furniture go), we draw a flat top-down picture of the furnished 3D model:
exact walls, floor in the specified finish, and every piece of furniture already
placed, in the brand's colours. The model's only job is to make it look real.

Because we drew it, we also know exactly where everything is. `draw` returns
masks the checks use afterwards:

  walls      wall pixels
  indoor     the indoor floor (walls included)
  furniture  pixels covered by furniture or rugs
  floor      indoor floor that must stay empty floor (no walls, no furniture)

and `overlay` paints the true walls and room names back on top of the AI image.
"""

from __future__ import annotations

import math
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

PX_PER_M = 60
MARGIN = 40
WALL = (31, 31, 31)

DEFAULT_PALETTE = {
    "floor": "#c8a27a",
    "walls": "#f2efe9",
    "fabric": "#d9d4cc",
    "accent": "#8a6f8f",
    "wood": "#a57c52",
    "white": "#f4f2ee",
    "kitchen": "#e6e1da",
}


# ── palette from the project's specs ─────────────────────────────────────────

def _hex(h) -> bool:
    return isinstance(h, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", h) is not None


def _lum(h: str) -> float:
    r, g, b = (int(h[i:i + 2], 16) for i in (1, 3, 5))
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255


def palette_from(specs: dict | None) -> dict:
    """
    The project's colours: floor and wall finishes from the photos, a darker brand
    colour for cushions/throws/rugs, a light one for fabric, timber from joinery.
    Same rules as the browser's 3D view, so the two always match.
    """
    specs = specs or {}
    pal = dict(DEFAULT_PALETTE)
    brand = [c.get("hex") for c in (specs.get("brand") or {}).get("primary_colours", []) if _hex(c.get("hex"))]
    accent = next((h for h in brand if 0.08 < _lum(h) < 0.55), None)
    fabric = next((h for h in brand if _lum(h) > 0.75), None)
    if accent:
        pal["accent"] = accent
    if fabric:
        pal["fabric"] = fabric
    for key, f in (specs.get("finishes") or {}).items():
        if not isinstance(f, dict) or not _hex(f.get("hex")):
            continue
        text = f"{key} {f.get('description', '')}".lower()
        if key == "floor" or ("floor" in key and "terrace" not in text):
            pal["floor"] = f["hex"]
        elif key == "walls":
            pal["walls"] = f["hex"]
        elif re.search(r"kitchen|cabinet|joinery", key):
            pal["kitchen"] = f["hex"]
    pal["brand"] = brand
    return pal


def rgb(h: str) -> tuple[int, int, int]:
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


# ── drawing ──────────────────────────────────────────────────────────────────

class _Piece:
    """Draws shapes in a piece's own frame: u along its width, v front-to-back (back at -d/2)."""

    def __init__(self, draw: ImageDraw.ImageDraw, p: dict, to_px):
        self.draw, self.p, self.to_px = draw, p, to_px
        self.c, self.s = math.cos(p["rot"]), math.sin(p["rot"])

    def _pt(self, u, v):
        # local +u → world (cos, -sin), local +v → world (sin, cos) in (x, z)
        x = self.p["x"] + u * self.c + v * self.s
        z = self.p["z"] - u * self.s + v * self.c
        return self.to_px(x, z)

    def rect(self, u0, v0, u1, v1, fill, outline=None):
        pts = [self._pt(u0, v0), self._pt(u1, v0), self._pt(u1, v1), self._pt(u0, v1)]
        self.draw.polygon(pts, fill=fill, outline=outline)

    def circle(self, u, v, r, fill, outline=None):
        cx, cy = self._pt(u, v)
        rp = r * PX_PER_M
        self.draw.ellipse((cx - rp, cy - rp, cx + rp, cy + rp), fill=fill, outline=outline)


def _shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c)


def _draw_piece(pc: _Piece, pal: dict):
    p = pc.p
    w, d = p["w"], p["d"]
    hw, hd = w / 2, d / 2
    wood, fabric, accent, white = (rgb(pal[k]) for k in ("wood", "fabric", "accent", "white"))
    dark, metal, stone, green = (43, 43, 46), (154, 156, 160), (230, 225, 218), (95, 127, 79)
    t = p["type"]
    if t == "bed":
        pc.rect(-hw, -hd, hw, hd, wood)
        pc.rect(-hw + 0.04, -hd + 0.1, hw - 0.04, hd - 0.04, white)
        for side in (-1, 1):
            pc.rect(side * 0.06, -hd + 0.15, side * (hw - 0.1), -hd + 0.5, _shade(white, 0.96), outline=_shade(white, 0.85))
        pc.rect(-hw + 0.02, -hd + 0.65, hw - 0.02, hd - 0.02, fabric)
        pc.rect(-hw, hd - 0.5, hw, hd - 0.1, accent)
    elif t == "side_table":
        pc.rect(-hw, -hd, hw, hd, wood)
        pc.circle(0, 0, 0.11, white, outline=_shade(white, 0.8))
    elif t == "sofa":
        body = (150, 146, 140)                      # a mid-grey upholstered sofa reads as a sofa, not a bed
        pc.rect(-hw, -hd, hw, hd, _shade(body, 0.85))
        pc.rect(-hw, -hd, hw, -hd + 0.22, _shade(body, 0.75))          # backrest
        for side in (-1, 1):
            pc.rect(side * hw - side * 0.18, -hd, side * hw, hd, _shade(body, 0.75))  # arms
        seats = 3 if w > 1.8 else 2
        sw = (w - 0.36) / seats
        for i in range(seats):
            u0 = -hw + 0.18 + sw * i
            pc.rect(u0 + 0.02, -hd + 0.24, u0 + sw - 0.02, hd - 0.04, body, outline=_shade(body, 0.7))
        for side in (-1, 1):
            pc.rect(side * (hw - 0.55), -hd + 0.24, side * (hw - 0.22), -hd + 0.4, accent)
    elif t == "coffee_table":
        pc.rect(-hw, -hd, hw, hd, wood)
    elif t == "tv_unit":
        pc.rect(-hw, -hd, hw, hd, wood)
        pc.rect(-hw * 0.75, -hd + 0.04, hw * 0.75, -hd + 0.1, dark)
    elif t == "dining_set":
        tw, td = w - 0.9, d - 0.9
        per_side = 3 if p.get("seats", 4) == 6 else 2
        for i in range(per_side):
            u = -tw / 2 + tw / per_side * (i + 0.5)
            for v in (-td / 2 - 0.25, td / 2 + 0.25):
                pc.rect(u - 0.22, v - 0.2, u + 0.22, v + 0.2, _shade(wood, 1.1))
        pc.rect(-tw / 2, -td / 2, tw / 2, td / 2, wood)
    elif t == "kitchen_run":
        pc.rect(-hw, -hd, hw, hd, rgb(pal["kitchen"]))
        pc.rect(-hw, -hd, hw, -hd + 0.05, stone)
        pc.rect(-w * 0.15 - 0.28, -hd + 0.1, -w * 0.15 + 0.28, -hd + 0.5, metal)
        pc.rect(w * 0.2 - 0.3, -hd + 0.06, w * 0.2 + 0.3, hd - 0.06, dark)
        if w > 2.4:
            pc.rect(hw - 0.7, -hd, hw, hd, metal)
    elif t == "shower":
        pc.rect(-hw, -hd, hw, hd, white, outline=(160, 200, 215))
        pc.circle(0, 0, 0.05, metal)
    elif t == "vanity":
        pc.rect(-hw, -hd, hw, hd, wood)
        pc.rect(-hw * 0.6, -hd + 0.08, hw * 0.6, hd - 0.06, white)
    elif t == "toilet":
        pc.rect(-hw * 0.9, -hd, hw * 0.9, -hd + 0.18, white, outline=_shade(white, 0.8))
        pc.circle(0, 0.08, 0.19, white, outline=_shade(white, 0.8))
    elif t == "washer":
        pc.rect(-hw, -hd, hw, hd, white, outline=_shade(white, 0.8))
        pc.circle(0, 0, 0.17, _shade(white, 0.85))
    elif t == "desk":
        pc.rect(-hw, -hd, hw, hd, wood)
    elif t == "chair":
        pc.rect(-hw * 0.9, -hd * 0.9, hw * 0.9, hd * 0.9, _shade(wood, 1.1))
    elif t == "outdoor_set":
        pc.rect(-hw, -0.22, -hw + 0.45, 0.22, _shade(wood, 1.1))
        pc.rect(hw - 0.45, -0.22, hw, 0.22, _shade(wood, 1.1))
        pc.circle(0, 0, 0.4, metal)
    elif t == "plant":
        pc.circle(0, 0, w * 0.5, green, outline=_shade(green, 0.7))
    else:
        pc.rect(-hw, -hd, hw, hd, wood)


def _footprint_extra(p: dict) -> tuple[float, float]:
    """Extra size around a piece that still counts as furniture (rugs, chairs)."""
    if p["type"] == "coffee_table":
        return 1.2, 1.0  # the rug
    return 0.0, 0.0


def draw(model: dict, palette: dict) -> tuple[Image.Image, dict]:
    W, D = model["size"]
    s = PX_PER_M
    size = (int(W * s) + 2 * MARGIN, int(D * s) + 2 * MARGIN)
    to_px = lambda x, z: (MARGIN + x * s, MARGIN + z * s)

    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    masks = {k: Image.new("1", size, 0) for k in ("walls", "indoor", "furniture")}
    md = {k: ImageDraw.Draw(v) for k, v in masks.items()}

    def box(x, z, w, d):
        return (*to_px(x, z), *to_px(x + w, z + d))

    floor = rgb(palette["floor"])
    for x, z, w, d in model["floor"]:
        draw.rectangle(box(x, z, w, d), fill=floor)
        md["indoor"].rectangle(box(x, z, w, d), fill=1)

    stone = (214, 208, 198)
    masks["terrace"] = Image.new("1", size, 0)
    md["terrace"] = ImageDraw.Draw(masks["terrace"])
    for x, z, w, d in model.get("paving", []):          # terraces/balconies, as the plan draws them
        draw.rectangle(box(x, z, w, d), fill=stone)
        md["terrace"].rectangle(box(x, z, w, d), fill=1)

    pieces = model.get("furniture", [])
    accent = rgb(palette["accent"])
    for p in pieces:                       # rugs first, under everything
        ex, ez = _footprint_extra(p)
        if ex:
            rug = tuple(int(a * 0.35 + 255 * 0.65) for a in accent)    # a light tint of the brand colour
            _Piece(draw, {**p}, to_px).rect(-(p["w"] + ex) / 2, -(p["d"] + ez) / 2,
                                           (p["w"] + ex) / 2, (p["d"] + ez) / 2, rug)
    for p in pieces:
        _draw_piece(_Piece(draw, p, to_px), palette)
        ex, ez = _footprint_extra(p)
        # chairs around a dining table stick out of the table; the piece's w/d already include them
        _Piece(md["furniture"], p, to_px).rect(-(p["w"] + ex) / 2, -(p["d"] + ez) / 2,
                                              (p["w"] + ex) / 2, (p["d"] + ez) / 2, 1)

    for x, z, w, d in model["walls"]:
        draw.rectangle(box(x, z, w, d), fill=WALL)
        md["walls"].rectangle(box(x, z, w, d), fill=1)
        md["indoor"].rectangle(box(x, z, w, d), fill=1)

    m = {k: np.array(v, dtype=bool) for k, v in masks.items()}
    near_wall = ndimage.binary_dilation(m["walls"], iterations=4)
    near_furniture = ndimage.binary_dilation(m["furniture"], iterations=6)
    m["floor"] = m["indoor"] & ~near_wall & ~near_furniture & ~ndimage.binary_dilation(m["terrace"], iterations=6)
    m["indoor"] &= ~m["walls"]
    labels = [{"name": r["name"], "x": to_px(r["x"], r["z"])[0], "y": to_px(r["x"], r["z"])[1],
               "size": f"{r['width_m']:g} x {r['depth_m']:g}" if r.get("width_m") else ""}
              for r in model.get("rooms", [])]
    return img, {**m, "labels": labels}


# ── putting the truth back on top ────────────────────────────────────────────

def _font(size: int):
    for name in ("Arial Bold.ttf", "Arial.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf",
                 "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def overlay(ai: Image.Image, masks: dict, wall_colour: tuple = WALL, labels: bool = True) -> Image.Image:
    """
    Paint the exact walls and room names over the AI image (already aligned to our
    drawing and resized to `ai.size`). Whatever the model did to the walls or the
    labels, the final picture shows the real ones.
    """
    out = ai.convert("RGB").copy()
    h0, w0 = masks["walls"].shape
    sx, sy = out.width / w0, out.height / h0
    # outside the apartment is plain white, as in our drawing, whatever the model put there
    # (gardens, trees, ground). A small margin keeps the walls' outer edge and terrace rails intact.
    inside = masks["walls"] | masks["indoor"] | masks["terrace"] | masks["furniture"]
    outside = ~ndimage.binary_dilation(inside, iterations=3)
    out.paste(Image.new("RGB", out.size, (255, 255, 255)), (0, 0),
              Image.fromarray(outside.astype(np.uint8) * 255).resize(out.size, Image.NEAREST))
    wall = Image.fromarray(masks["walls"].astype(np.uint8) * 255).resize(out.size, Image.NEAREST)
    out.paste(Image.new("RGB", out.size, wall_colour), (0, 0), wall)
    if not labels:
        return out

    d = ImageDraw.Draw(out, "RGBA")
    big, small = _font(int(0.2 * PX_PER_M * sx)), _font(int(0.15 * PX_PER_M * sx))
    for lab in masks["labels"]:
        x, y = lab["x"] * sx, lab["y"] * sy
        lines = [(lab["name"].upper(), big)] + ([(lab["size"], small)] if lab["size"] else [])
        widths = [d.textlength(t, font=f) for t, f in lines]
        hgt = sum(f.size for _, f in lines) + 6 * len(lines)
        pad = 8 * sx
        d.rounded_rectangle((x - max(widths) / 2 - pad, y - hgt / 2 - pad / 2, x + max(widths) / 2 + pad, y + hgt / 2 + pad / 2),
                            radius=10 * sx, fill=(255, 255, 255, 200))
        ty = y - hgt / 2
        for (text, f), tw in zip(lines, widths):
            d.text((x - tw / 2, ty), text, font=f, fill=(30, 30, 30, 255))
            ty += f.size + 6
    return out


NAMES = {
    "bed": "bed", "side_table": "bedside table", "sofa": "3-seat sofa", "coffee_table": "coffee table on a rug",
    "tv_unit": "low TV unit", "dining_set": "dining table with chairs", "kitchen_run": "one straight kitchen bench "
    "along the wall (no island)", "shower": "shower", "vanity": "vanity basin", "toilet": "toilet",
    "washer": "washing machine", "desk": "desk", "chair": "chair", "outdoor_set": "small outdoor table with 2 chairs",
    "plant": "potted plant",
}


def inventory(model: dict) -> str:
    """'Living: 3-seat sofa, coffee table on a rug, low TV unit; Bed 01: bed, 2 bedside tables; …'"""
    from collections import Counter, OrderedDict
    rooms: OrderedDict[str, Counter] = OrderedDict()
    for p in model.get("furniture", []):
        rooms.setdefault(p.get("room", "?"), Counter())[NAMES.get(p["type"], p["type"])] += 1
    parts = []
    for room, items in rooms.items():
        things = ", ".join(f"{n} × {name}" if n > 1 else name for name, n in items.items())
        parts.append(f"{room}: {things} only")
    return "; ".join(parts)
