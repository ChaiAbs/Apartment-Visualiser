"""
Furniture for the 3D model, placed by rules instead of AI.

The plan already tells us each room's name, size and walls. From that:

  1. find each room's rectangle by growing outwards from its label until walls stop it,
  2. sort the edges of that rectangle into solid wall, window and opening (doorway / open plan),
  3. place furniture by room type: beds and sofas back onto solid walls, nothing goes
     in front of an opening, and nothing overlaps a wall or another piece.

The output is a list of pieces in the same metre coordinates as the 3D walls.
Each piece has a centre (x, z), a size (w along its back, d front-to-back) and a
rotation `rot` in radians: 0 means its front faces +z (down the plan).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import numpy as np
from scipy import ndimage

CLEAR_M = 0.75   # keep this much space in front of every doorway…
TIGHT_M = 0.4    # …or at least this much when a room is too tight for the full amount

SIDES = ("top", "bottom", "left", "right")
# rotation that makes a piece backed onto this side face into the room
ROT = {"top": 0.0, "bottom": math.pi, "left": math.pi / 2, "right": -math.pi / 2}


@dataclass
class RoomBox:
    name: str
    r0: int          # rows (z) [r0, r1), cols (x) [c0, c1) in grid cells
    r1: int
    c0: int
    c1: int
    edges: dict      # side -> per-cell kind along that side: "wall" | "window" | "open"


def room_kind(name: str) -> str | None:
    n = name.lower()
    rules = [
        (r"\bbed|master", "bedroom"), (r"living|lounge", "living"), (r"dining", "dining"),
        (r"kitchen", "kitchen"), (r"\bens\b|ensuite|bath", "bathroom"), (r"ldr|laundry", "laundry"),
        (r"terrace|balcony|patio|courtyard", "terrace"), (r"study", "study"),
    ]
    return next((k for pat, k in rules if re.search(pat, n)), None)


# ── 1. room rectangles ───────────────────────────────────────────────────────

def room_box(name, row, col, width_m, depth_m, blocked, cell_m) -> RoomBox | None:
    """Grow a rectangle from the label until every side touches a wall (or the labelled size)."""
    h, w = blocked.shape
    if not (0 <= row < h and 0 <= col < w) or blocked[row, col]:
        return None
    r0, r1, c0, c1 = row, row + 1, col, col + 1
    grew = True
    while grew:
        grew = False
        if r0 > 0 and not blocked[r0 - 1, c0:c1].any():
            r0 -= 1; grew = True
        if r1 < h and not blocked[r1, c0:c1].any():
            r1 += 1; grew = True
        if c0 > 0 and not blocked[r0:r1, c0 - 1].any():
            c0 -= 1; grew = True
        if c1 < w and not blocked[r0:r1, c1].any():
            c1 += 1; grew = True

    # open-plan rooms run into each other: trim to the labelled size, around the label
    if width_m and depth_m:
        ext_x, ext_z = (c1 - c0) * cell_m, (r1 - r0) * cell_m
        a, b = (width_m, depth_m), (depth_m, width_m)
        err = lambda p: abs(min(ext_x, p[0]) - p[0]) + abs(min(ext_z, p[1]) - p[1])
        want_x, want_z = min((a, b), key=err)
        c0, c1 = _trim(c0, c1, col, want_x / cell_m * 1.05)
        r0, r1 = _trim(r0, r1, row, want_z / cell_m * 1.05)
    else:
        cap = int(4.0 / cell_m)
        c0, c1 = _trim(c0, c1, col, cap)
        r0, r1 = _trim(r0, r1, row, cap)
    return RoomBox(name, r0, r1, c0, c1, {})


def _trim(lo: int, hi: int, centre: int, want: float) -> tuple[int, int]:
    want = int(round(want))
    if hi - lo <= want:
        return lo, hi
    lo2 = max(lo, min(centre - want // 2, hi - want))
    return lo2, lo2 + want


def split_overlaps(boxes: list[RoomBox], labels: dict[str, tuple[int, int]]) -> None:
    """Open-plan rooms overlap: cut each overlapping pair halfway between their labels."""
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if a.r0 >= b.r1 or b.r0 >= a.r1 or a.c0 >= b.c1 or b.c0 >= a.c1:
                continue
            (ra, ca), (rb, cb) = labels[a.name], labels[b.name]
            if abs(ca - cb) >= abs(ra - rb):
                mid = (ca + cb) // 2
                left, right = (a, b) if ca < cb else (b, a)
                left.c1, right.c0 = min(left.c1, mid), max(right.c0, mid)
            else:
                mid = (ra + rb) // 2
                upper, lower = (a, b) if ra < rb else (b, a)
                upper.r1, lower.r0 = min(upper.r1, mid), max(lower.r0, mid)


def classify_edges(box: RoomBox, solid: np.ndarray, glass: np.ndarray, indoor: np.ndarray, cell_m: float) -> None:
    """
    Sort every cell along each side into:
      wall   - a wall within 40 cm (also covers thin gaps behind fittings)
      window - glazing, or the outside within 60 cm (exterior openings are windows/glass doors)
      open   - a doorway or open-plan join into another indoor space
    Openings narrower than 50 cm count as wall.
    """
    h, w = solid.shape
    near, far = int(0.4 / cell_m), int(0.6 / cell_m)

    def kind(r, c, dr, dc):
        for k in range(1, far + 1):
            rr, cc = r + dr * k, c + dc * k
            if not (0 <= rr < h and 0 <= cc < w):
                return "window"
            if k <= near and solid[rr, cc]:
                return "wall"
            if glass[rr, cc] or not (indoor[rr, cc] or solid[rr, cc]):
                return "window"
        return "open"

    edges = {
        "top": [kind(box.r0, c, -1, 0) for c in range(box.c0, box.c1)],
        "bottom": [kind(box.r1 - 1, c, 1, 0) for c in range(box.c0, box.c1)],
        "left": [kind(r, box.c0, 0, -1) for r in range(box.r0, box.r1)],
        "right": [kind(r, box.c1 - 1, 0, 1) for r in range(box.r0, box.r1)],
    }
    min_open = int(0.5 / cell_m)
    for kinds in edges.values():
        for i, j in _runs(kinds, "open"):
            if j - i < min_open:
                kinds[i:j] = ["wall"] * (j - i)
    box.edges = edges


# ── 2. placing pieces ────────────────────────────────────────────────────────

class Layout:
    def __init__(self, blocked: np.ndarray, cell_m: float):
        self.taken = blocked.copy()                       # walls and placed pieces
        self.clear = np.zeros_like(blocked)               # full space in front of doorways
        self.clear_tight = np.zeros_like(blocked)         # the minimum space
        self.cell = cell_m
        self.pieces: list[dict] = []

    def cells(self, m: float) -> int:
        return max(1, int(round(m / self.cell)))

    def keep_clear(self, box: RoomBox) -> None:
        """Mark the space in front of every doorway so nothing is placed there.
        Long open-plan joins (wider than 1.4 m) are left alone: they're open floor, not doors."""
        widest = self.cells(1.4)
        for mask, depth in ((self.clear, CLEAR_M), (self.clear_tight, TIGHT_M)):
            n = self.cells(depth)
            for side, kinds in box.edges.items():
                for i, j in _runs(kinds, "open"):
                    if j - i > widest:
                        continue
                    if side == "top":
                        mask[box.r0:box.r0 + n, box.c0 + i:box.c0 + j] = True
                    elif side == "bottom":
                        mask[box.r1 - n:box.r1, box.c0 + i:box.c0 + j] = True
                    elif side == "left":
                        mask[box.r0 + i:box.r0 + j, box.c0:box.c0 + n] = True
                    else:
                        mask[box.r0 + i:box.r0 + j, box.c1 - n:box.c1] = True

    def footprint(self, box: RoomBox, side: str, start: int, w: int, d: int, gap: int = 0):
        """Cell rectangle (r0, r1, c0, c1) of a piece backed onto `side`, `start` cells along it."""
        if side == "top":
            return box.r0 + gap, box.r0 + gap + d, box.c0 + start, box.c0 + start + w
        if side == "bottom":
            return box.r1 - gap - d, box.r1 - gap, box.c0 + start, box.c0 + start + w
        if side == "left":
            return box.r0 + start, box.r0 + start + w, box.c0 + gap, box.c0 + gap + d
        return box.r0 + start, box.r0 + start + w, box.c1 - gap - d, box.c1 - gap

    def fits(self, box: RoomBox, fp, tight: bool = False) -> bool:
        r0, r1, c0, c1 = fp
        inside = box.r0 <= r0 and r1 <= box.r1 and box.c0 <= c0 and c1 <= box.c1
        clear = self.clear_tight if tight else self.clear
        return inside and not (self.taken[r0:r1, c0:c1].any() or clear[r0:r1, c0:c1].any())

    def put(self, kind: str, fp, rot: float, extra: dict | None = None) -> dict:
        r0, r1, c0, c1 = fp
        self.taken[r0:r1, c0:c1] = True
        c = self.cell
        sideways = abs(math.sin(rot)) > 0.5
        span_x, span_z = (c1 - c0) * c, (r1 - r0) * c
        piece = {
            "type": kind,
            "x": round((c0 + c1) / 2 * c, 3), "z": round((r0 + r1) / 2 * c, 3),
            "w": round(span_z if sideways else span_x, 3), "d": round(span_x if sideways else span_z, 3),
            "rot": round(rot, 4), **(extra or {}),
        }
        self.pieces.append(piece)
        return piece

    def against_wall(self, box: RoomBox, kind: str, w_m: float, d_m: float,
                     allow=("wall",), prefer: str | None = None, sides=SIDES, extra=None,
                     corner: bool = False, pack: bool = False):
        """Back a piece onto a side whose cells behind it are all in `allow`. Centred if possible."""
        w, d = self.cells(w_m), self.cells(d_m)
        order = sorted(sides, key=lambda s: (s != prefer, -_solid_run(box.edges[s], allow)))
        for tight in (False, True):
            for side in order:
                kinds = box.edges[side]
                n = len(kinds)
                if n < w:
                    continue
                centre = (n - w) // 2
                near_end = lambda s: min(s, n - w - s)
                key = (lambda s: s) if pack else near_end if corner else (lambda s: abs(s - centre))
                for start in sorted(range(n - w + 1), key=key):
                    if all(k in allow for k in kinds[start:start + w]):
                        fp = self.footprint(box, side, start, w, d)
                        if self.fits(box, fp, tight):
                            return self.put(kind, fp, ROT[side], extra) | {"_side": side, "_start": start}
        return None

    def centred(self, box: RoomBox, kind: str, w_m: float, d_m: float, rot: float = 0.0, extra=None):
        w, d = self.cells(w_m), self.cells(d_m)
        if abs(math.sin(rot)) > 0.5:
            w, d = d, w
        rc, cc = (box.r0 + box.r1) // 2, (box.c0 + box.c1) // 2
        for dr, dc in sorted(((dr, dc) for dr in range(-24, 25) for dc in range(-24, 25)),
                             key=lambda p: abs(p[0]) + abs(p[1])):
            fp = (rc + dr - d // 2, rc + dr - d // 2 + d, cc + dc - w // 2, cc + dc - w // 2 + w)
            if self.fits(box, fp, tight=True):
                return self.put(kind, fp, rot, extra)
        return None


def _runs(kinds: list[str], want: str) -> list[tuple[int, int]]:
    out, i = [], 0
    while i < len(kinds):
        if kinds[i] == want:
            j = i
            while j < len(kinds) and kinds[j] == want:
                j += 1
            out.append((i, j))
            i = j
        else:
            i += 1
    return out


def _solid_run(kinds: list[str], allow) -> int:
    best = run = 0
    for k in kinds:
        run = run + 1 if k in allow else 0
        best = max(best, run)
    return best


def _beside(lay: Layout, box: RoomBox, anchor: dict, kind: str, w_m: float, d_m: float):
    """Put a piece either side of `anchor` along the same wall (bedside tables)."""
    side, start = anchor["_side"], anchor["_start"]
    aw = lay.cells(anchor["w"])
    w, d = lay.cells(w_m), lay.cells(d_m)
    for s in (start - w - 1, start + aw + 1):
        if s < 0:
            continue
        fp = lay.footprint(box, side, s, w, d)
        if lay.fits(box, fp, tight=True):
            lay.put(kind, fp, ROT[side])


def _in_front(lay: Layout, box: RoomBox, anchor: dict, kind: str, w_m: float, d_m: float, gap_m: float):
    """Put a piece in front of `anchor`, centred on it (coffee table in front of the sofa)."""
    side, start = anchor["_side"], anchor["_start"]
    aw, ad = lay.cells(anchor["w"]), lay.cells(anchor["d"])
    w, d = lay.cells(w_m), lay.cells(d_m)
    fp = lay.footprint(box, side, start + (aw - w) // 2, w, d, gap=ad + lay.cells(gap_m))
    if lay.fits(box, fp, tight=True):
        return lay.put(kind, fp, ROT[side])
    return None


OPPOSITE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}


def furnish_room(lay: Layout, box: RoomBox, kind: str, first_bedroom: bool) -> None:
    W, D = (box.c1 - box.c0) * lay.cell, (box.r1 - box.r0) * lay.cell
    short = min(W, D)
    if kind == "bedroom":
        bw, bd = (1.53, 2.03) if first_bedroom else ((1.38, 1.88) if short >= 2.7 else (0.92, 1.88))
        bed = (lay.against_wall(box, "bed", bw + 0.1, bd)
               or lay.against_wall(box, "bed", bw + 0.1, bd, allow=("wall", "window")))
        if bed:
            _beside(lay, box, bed, "side_table", 0.45, 0.4)
    elif kind == "living":
        sofa = (lay.against_wall(box, "sofa", min(2.2, short - 0.4), 0.9)
                or lay.against_wall(box, "sofa", min(2.2, short - 0.4), 0.9, allow=("wall", "window")))
        if sofa:
            _in_front(lay, box, sofa, "coffee_table", 1.0, 0.55, 0.45)
            lay.against_wall(box, "tv_unit", 1.6, 0.4, sides=(OPPOSITE[sofa["_side"]],),
                             allow=("wall", "window"))
    elif kind == "dining":
        seats = 6 if max(W, D) >= 3.4 else 4
        tw, td = (1.8, 0.9) if seats == 6 else (1.2, 0.8)
        rot = 0.0 if W >= D else math.pi / 2
        lay.centred(box, "dining_set", tw + 0.9, td + 0.9, rot=rot, extra={"seats": seats})
    elif kind == "kitchen":
        side_len = {s: _solid_run(box.edges[s], ("wall",)) * lay.cell for s in SIDES}
        best = max(side_len, key=side_len.get)
        length = min(side_len[best] - 0.05, 3.6)
        if length >= 1.2:
            lay.against_wall(box, "kitchen_run", length, 0.62, sides=(best,))
    elif kind == "bathroom":
        # in a row from one end: shower, toilet, vanity
        lay.against_wall(box, "shower", 0.9, 0.9, pack=True)
        lay.against_wall(box, "toilet", 0.45, 0.7, pack=True)
        lay.against_wall(box, "vanity", 0.9, 0.5, pack=True) or lay.against_wall(box, "vanity", 0.6, 0.45, pack=True)
    elif kind == "laundry":
        lay.against_wall(box, "washer", 0.62, 0.62)
    elif kind == "study":
        desk = lay.against_wall(box, "desk", 1.2, 0.6, allow=("wall", "window"))
        if desk:
            _in_front(lay, box, desk, "chair", 0.5, 0.5, 0.05)
    elif kind == "terrace":
        lay.centred(box, "outdoor_set", 1.5, 1.1)
        for _ in range(2):
            lay.against_wall(box, "plant", 0.45, 0.45, allow=("wall", "window", "open"), corner=True)


def furnish(rooms: list[dict], solid: np.ndarray, glass: np.ndarray, indoor: np.ndarray,
            cell_m: float) -> list[dict]:
    return furnish_with_rooms(rooms, solid, glass, indoor, cell_m)[0]


def furnish_with_rooms(rooms: list[dict], solid: np.ndarray, glass: np.ndarray, indoor: np.ndarray,
                       cell_m: float, paving: np.ndarray | None = None) -> tuple[list[dict], list[dict]]:
    """
    Returns (pieces, room rectangles). Each piece says which room it's in; each rectangle
    is {"name", "kind", "x", "z", "w", "d"} in metres.

    rooms: [{"name", "row", "col", "width_m", "depth_m"}] with the label position in grid cells.
    solid: wall cells. glass: thin window/outline cells. indoor: the indoor floor. All on one grid.
    """
    blocked = solid | glass
    boxes, labels = [], {}
    for i, r in enumerate(rooms):
        kind = room_kind(r["name"])
        if not kind:
            continue
        row, col = r["row"], r["col"]
        if not (0 <= row < solid.shape[0] and 0 <= col < solid.shape[1]):
            continue
        # rooms don't cross between inside and outside (glass between them isn't a drawn wall)
        outside = blocked | (indoor if not indoor[row, col] else ~indoor)
        if paving is not None and not indoor[row, col]:
            # an outdoor room stays on the paving the plan draws for it
            near = ndimage.binary_dilation(paving, iterations=3)
            if near[row, col]:
                outside |= ~paving
                if not paving[row, col]:      # label sits on the edge line: start from the nearest paved cell
                    rr, cc = np.nonzero(paving)
                    k = int(np.argmin((rr - row) ** 2 + (cc - col) ** 2))
                    row, col = int(rr[k]), int(cc[k])
        name = f"{r['name']}#{i}"
        box = room_box(name, row, col, r.get("width_m"), r.get("depth_m"), outside, cell_m)
        if box:
            boxes.append((box, kind))
            labels[name] = (row, col)

    split_overlaps([b for b, _ in boxes], labels)
    for box, _ in boxes:
        classify_edges(box, solid, glass, indoor, cell_m)

    lay = Layout(blocked, cell_m)
    for box, kind in boxes:
        if kind != "terrace":
            lay.keep_clear(box)

    # the main bedroom (Bed 01 / Master, else the biggest) gets the big bed
    beds = [b for b, k in boxes if k == "bedroom"]
    main_bed = min(beds, key=lambda b: (not re.search(r"01|\b1\b|master", b.name.lower()),
                                        -(b.r1 - b.r0) * (b.c1 - b.c0)), default=None)
    for box, kind in boxes:
        before = len(lay.pieces)
        furnish_room(lay, box, kind, box is main_bed)
        for p in lay.pieces[before:]:
            p["room"] = box.name.split("#")[0]
    rects = [{"name": b.name.split("#")[0], "kind": k,
              "x": round(b.c0 * cell_m, 3), "z": round(b.r0 * cell_m, 3),
              "w": round((b.c1 - b.c0) * cell_m, 3), "d": round((b.r1 - b.r0) * cell_m, 3)} for b, k in boxes]
    return lay.pieces, rects
