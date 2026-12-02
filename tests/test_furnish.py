import math

import numpy as np

from app import floorplan, furnish
from tests.conftest import make_plan_pdf

CELL = floorplan.CELL_M


def model():
    return floorplan.model_3d(floorplan.read_plan(make_plan_pdf()))


def footprint(p):
    """World-space rectangle (x0, z0, x1, z1) of a piece."""
    sideways = abs(math.sin(p["rot"])) > 0.5
    sx, sz = (p["d"], p["w"]) if sideways else (p["w"], p["d"])
    return p["x"] - sx / 2, p["z"] - sz / 2, p["x"] + sx / 2, p["z"] + sz / 2


def overlap(a, b, eps=0.01):
    return a[0] < b[2] - eps and b[0] < a[2] - eps and a[1] < b[3] - eps and b[1] < a[3] - eps


def test_each_room_gets_its_furniture():
    types = [p["type"] for p in model()["furniture"]]
    assert "bed" in types       # Bed 01
    assert "desk" in types      # Study


def test_pieces_never_overlap_walls_or_each_other():
    m = model()
    pieces = [footprint(p) for p in m["furniture"]]
    walls = [(x, z, x + w, z + d) for x, z, w, d in m["walls"]]
    for i, a in enumerate(pieces):
        assert not any(overlap(a, w) for w in walls), m["furniture"][i]
        assert not any(overlap(a, b) for b in pieces[i + 1:]), m["furniture"][i]


def test_bed_backs_onto_a_solid_wall_and_is_queen_size():
    bed = next(p for p in model()["furniture"] if p["type"] == "bed")
    assert 1.5 <= bed["w"] <= 1.7 and 2.0 <= bed["d"] <= 2.1
    x0, z0, x1, z1 = footprint(bed)
    back = {0.0: (x0, z0 - 0.1, x1, z0), math.pi: (x0, z1, x1, z1 + 0.1)}.get(round(bed["rot"], 4))
    if back is None:  # sideways bed
        back = (x0 - 0.1, z0, x0, z1) if bed["rot"] > 0 else (x1, z0, x1 + 0.1, z1)
    walls = [(x, z, x + w, z + d) for x, z, w, d in model()["walls"]]
    assert any(overlap(back, w, eps=-0.06) for w in walls)


def test_doorway_is_kept_clear():
    # one room, a 0.9 m doorway in the middle of the top wall: nothing may sit in front of it
    n = int(4 / CELL)
    solid = np.zeros((n + 2, n + 2), bool)
    solid[0, :] = solid[-1, :] = solid[:, 0] = solid[:, -1] = True
    door = slice(n // 2 - 9, n // 2 + 9)
    solid[0, door] = False
    solid = np.pad(solid, ((10, 0), (0, 0)))           # a corridor above the door
    indoor = np.ones_like(solid)
    rooms = [{"name": "Bed 01", "row": 10 + n // 2, "col": n // 2, "width_m": 4.0, "depth_m": 4.0}]
    pieces = furnish.furnish(rooms, solid, np.zeros_like(solid), indoor, CELL)
    assert any(p["type"] == "bed" for p in pieces)
    keep = ((n // 2 - 9) * CELL, 11 * CELL, (n // 2 + 9) * CELL, 11 * CELL + furnish.TIGHT_M)
    assert not any(overlap(footprint(p), keep) for p in pieces)


def test_room_names_map_to_kinds():
    assert furnish.room_kind("BED 02") == "bedroom"
    assert furnish.room_kind("Ldr'y") == "laundry"
    assert furnish.room_kind("Ens") == "bathroom"
    assert furnish.room_kind("S.") is None
