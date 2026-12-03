"""
Checking an AI render against what we asked for, with code instead of another AI.

We drew the input ourselves (app/styleplan.py), so we know exactly where every wall,
piece of furniture and empty bit of floor is. After lining the AI image up with our
drawing, four numbers say how faithful it is:

  walls_kept   share of the real wall pixels that are still dark walls in the AI image
  invented     share of the floor that should be empty but now has something on it
               (an extra wall, a wardrobe, a rug we never placed…)
  floor_de     colour difference between the floor and the specified floor finish
               (ΔE: under ~10 looks the same, over ~25 is clearly a different material)
  brand_kept   how much of the distinctive brand colour we put on furniture is still there

A render passes when all four are inside their limits.
"""

from __future__ import annotations

import numpy as np
from PIL import Image
from scipy import ndimage

LIMITS = {"walls_kept": 0.85, "invented": 0.02, "floor_de": 18.0, "brand_kept": 0.5}


# ── colour ───────────────────────────────────────────────────────────────────

def lab(rgb: np.ndarray) -> np.ndarray:
    """sRGB (0–255) → CIE Lab, for colour differences that match what people see."""
    c = rgb.astype(np.float32) / 255          # float32: half the memory, plenty precise for ΔE
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], np.float32)
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883], np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def hex_lab(h: str) -> np.ndarray:
    return lab(np.array([[int(h[i:i + 2], 16) for i in (1, 3, 5)]], dtype=np.uint8))[0]


def _dark(img: np.ndarray) -> np.ndarray:
    return (img @ np.array([0.2126, 0.7152, 0.0722], np.float32)) < 0.35 * 255


# ── lining up ────────────────────────────────────────────────────────────────

def place(ai: Image.Image, w: int, h: int, scale: float, dx: int, dy: int) -> np.ndarray:
    """The AI image resized to w×h, scaled about the centre and shifted by (dx, dy)."""
    sw, sh = int(w * scale), int(h * scale)
    big = np.asarray(ai.convert("RGB").resize((sw, sh), Image.BILINEAR))
    canvas = np.full((h, w, 3), 255, np.uint8)
    ox, oy = (w - sw) // 2 + dx, (h - sh) // 2 + dy
    ys, xs = max(0, oy), max(0, ox)
    ye, xe = min(h, oy + sh), min(w, ox + sw)
    if ye > ys and xe > xs:
        canvas[ys:ye, xs:xe] = big[ys - oy:ye - oy, xs - ox:xe - ox]
    return canvas


def align(ai: Image.Image, walls: np.ndarray, search: int = 14) -> tuple[np.ndarray, tuple[float, int, int]]:
    """
    Resize the AI image to our drawing's size, then try small shifts and scale changes
    and keep the one where its dark walls sit best on ours.
    Returns the aligned RGB array and (scale, dx, dy) to repeat it at any resolution.
    """
    h, w = walls.shape
    best = (-1, (1.0, 0, 0))
    for scale in (0.97, 0.985, 1.0, 1.015, 1.03):
        dark = _dark(place(ai, w, h, scale, 0, 0))
        for dy in range(-search, search + 1, 2):
            for dx in range(-search, search + 1, 2):
                hit = int((np.roll(np.roll(dark, dy, 0), dx, 1) & walls).sum())
                if hit > best[0]:
                    best = (hit, (scale, dx, dy))
    scale, dx, dy = best[1]
    return place(ai, w, h, scale, dx, dy), best[1]


def align_full(ai: Image.Image, shape: tuple[int, int], params: tuple[float, int, int]) -> Image.Image:
    """The same alignment at the AI image's own resolution (for the final picture)."""
    h, w = shape
    k = ai.width / w
    scale, dx, dy = params
    return Image.fromarray(place(ai, int(w * k), int(h * k), scale, round(dx * k), round(dy * k)))


# ── scores ───────────────────────────────────────────────────────────────────

def _brand_share(img_lab: np.ndarray, where: np.ndarray, brand: list[np.ndarray]) -> float:
    if not brand or not where.any():
        return 0.0
    px = img_lab[where]
    near = np.zeros(len(px), bool)
    for b in brand:
        near |= np.linalg.norm(px - b, axis=1) < 20
    return float(near.mean())


def score(aligned: np.ndarray, drawn: np.ndarray, masks: dict, palette: dict,
          drawn_lab: np.ndarray | None = None) -> dict:
    walls, floor, furniture = masks["walls"], masks["floor"], masks["furniture"]
    out_lab = lab(aligned)

    inner_walls = ndimage.binary_erosion(walls, iterations=1)
    walls_kept = float(_dark(aligned)[inner_walls].mean()) if inner_walls.any() else 1.0

    # anything on the empty floor that isn't floor: compare to the floor's own typical colour
    floor_lab = np.median(out_lab[floor], axis=0) if floor.any() else hex_lab(palette["floor"])
    # shadows only darken, so darkening counts for less; anything brighter (a white island,
    # a bench) or a different colour counts in full
    diff = out_lab - floor_lab
    dl = np.where(diff[..., 0] < 0, 0.35, 1.0) * diff[..., 0]
    changed = np.sqrt(dl ** 2 + diff[..., 1] ** 2 + diff[..., 2] ** 2) > 18
    # ignore wood grain, specks and thin highlights: only blobs at least ~15 cm across count.
    # Tuned on 6 real renders: the 4 that invented a kitchen island scored 4–18%, the 2 clean ones 0–1.3%.
    changed = ndimage.binary_opening(changed & floor, np.ones((9, 9)))
    invented = float(changed.sum() / max(1, floor.sum()))

    floor_de = float(np.linalg.norm(floor_lab - hex_lab(palette["floor"])))

    # only distinctive brand colours: near-neutrals (cream, white, grey) match almost anything
    brand = [c for c in (hex_lab(h) for h in palette.get("brand", [])) if np.hypot(c[1], c[2]) > 15]
    asked = _brand_share(drawn_lab if drawn_lab is not None else lab(drawn), furniture, brand)
    got = _brand_share(out_lab, furniture, brand)
    brand_kept = 1.0 if asked == 0 else min(1.0, got / asked)

    result = {"walls_kept": round(walls_kept, 3), "invented": round(invented, 3),
              "floor_de": round(floor_de, 1), "brand_kept": round(brand_kept, 3)}
    fails = [k for k, limit in LIMITS.items()
             if (result[k] < limit if k in ("walls_kept", "brand_kept") else result[k] > limit)]
    total = (40 * walls_kept + 30 * (1 - min(1, invented / 0.1))
             + 15 * (1 - min(1, floor_de / 40)) + 15 * brand_kept)
    return {**result, "passed": not fails, "fails": fails, "total": round(total), "changed_mask": changed}


def describe(s: dict) -> str:
    """One plain sentence for the render card."""
    bits = []
    bits.append(f"walls {'kept' if s['walls_kept'] >= LIMITS['walls_kept'] else 'changed'} ({s['walls_kept']:.0%})")
    bits.append("nothing added to empty floor" if s["invented"] <= LIMITS["invented"]
                else f"{s['invented']:.0%} of empty floor has something added")
    bits.append(f"floor {'matches' if s['floor_de'] <= LIMITS['floor_de'] else 'differs from'} the finish (ΔE {s['floor_de']:.0f})")
    bits.append(f"brand colours {'kept' if s['brand_kept'] >= LIMITS['brand_kept'] else 'faded'} ({s['brand_kept']:.0%})")
    text = "; ".join(bits)
    return text[0].upper() + text[1:] + "."
