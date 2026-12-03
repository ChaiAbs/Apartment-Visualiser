import numpy as np
import pytest
from PIL import Image, ImageDraw

from app import checks, floorplan, styleplan
from tests.conftest import make_plan_pdf

SPECS = {"finishes": {"floor": {"hex": "#c8a27a"}},
         "brand": {"primary_colours": [{"name": "Plum", "hex": "#5b2a4e"}, {"name": "Cream", "hex": "#f3ead8"}]}}


@pytest.fixture(scope="module")
def drawn():
    model = floorplan.model_3d(floorplan.read_plan(make_plan_pdf()))
    palette = styleplan.palette_from(SPECS)
    img, masks = styleplan.draw(model, palette)
    return img, masks, palette


def run(drawn, ai: Image.Image) -> dict:
    img, masks, palette = drawn
    aligned, _ = checks.align(ai, masks["walls"])
    return checks.score(aligned, np.asarray(img), masks, palette)


def test_a_faithful_render_passes_even_shifted_and_larger(drawn):
    img = drawn[0]
    moved = Image.new("RGB", img.size, "white")
    moved.paste(img, (6, -4))
    s = run(drawn, moved.resize((img.width * 3, img.height * 3)))
    assert s["passed"] and s["walls_kept"] > 0.97 and s["total"] >= 95


def test_something_added_to_empty_floor_fails(drawn):
    img = drawn[0].copy()
    cx, cy = int(img.width * 0.74), int(img.height * 0.5)
    ImageDraw.Draw(img).rectangle((cx - 30, cy - 18, cx + 30, cy + 18), fill=(40, 35, 30))
    s = run(drawn, img)
    assert not s["passed"] and s["fails"] == ["invented"]


def test_lost_walls_fail(drawn):
    img, masks, palette = drawn
    a = np.asarray(img).copy()
    a[masks["walls"]] = styleplan.rgb(palette["floor"])          # walls painted over
    a[:, :40] = (31, 31, 31)                                     # keep something dark to align to
    assert "walls_kept" in run(drawn, Image.fromarray(a))["fails"]


def test_wrong_floor_finish_fails(drawn):
    img, masks, _ = drawn
    a = np.asarray(img).copy()
    a[masks["indoor"] & ~masks["furniture"]] = (90, 90, 95)      # grey tiles instead of oak
    assert "floor_de" in run(drawn, Image.fromarray(a))["fails"]


def test_brand_colours_washed_out_fail(drawn):
    img, masks, _ = drawn
    a = np.asarray(img).copy()
    a[masks["furniture"]] = (200, 200, 200)                      # every throw and cushion grey
    assert "brand_kept" in run(drawn, Image.fromarray(a))["fails"]


def test_palette_from_specs():
    p = styleplan.palette_from(SPECS)
    assert p["accent"] == "#5b2a4e" and p["fabric"] == "#f3ead8" and p["floor"] == "#c8a27a"
