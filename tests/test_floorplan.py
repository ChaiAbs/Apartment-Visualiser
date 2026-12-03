import io

from PIL import Image

from app import floorplan
from tests.conftest import make_plan_pdf


def test_reads_walls_and_rooms_from_vector_pdf():
    plan = floorplan.read_plan(make_plan_pdf())
    assert plan is not None
    names = {r.name for r in plan.rooms}
    assert names == {"Bed 01", "Study"}
    bed = next(r for r in plan.rooms if r.name == "Bed 01")
    assert (bed.width_m, bed.depth_m) == (4.0, 3.0)


def test_logo_in_info_panel_is_not_a_wall():
    plan = floorplan.read_plan(make_plan_pdf())
    assert plan.bbox[2] < 900  # the dark square at x=1000 was dropped


def test_scale_is_calibrated_from_room_labels():
    plan = floorplan.read_plan(make_plan_pdf())
    # drawn at 1:100 on A3: 1 pt = 0.03528 m
    assert abs(plan.metres_per_pt - 1 / 28.35) / (1 / 28.35) < 0.05


def test_scanned_plan_returns_none():
    assert floorplan.read_plan(make_plan_pdf(with_walls=False)) is None


def test_model_has_walls_floor_and_rooms_in_metres():
    model = floorplan.model_3d(floorplan.read_plan(make_plan_pdf()))
    width, depth = model["size"]
    assert 7.0 < width < 8.0 and 3.0 < depth < 4.0
    floor_area = sum(w * h for _, _, w, h in model["floor"])
    assert 18 < floor_area < 24  # 4x3 + 3x3 = 21 m² inside
    assert len(model["walls"]) >= 6
    assert {r["name"] for r in model["rooms"]} == {"Bed 01", "Study"}


def test_clean_image_has_no_furniture_lines():
    plan = floorplan.read_plan(make_plan_pdf())
    img = Image.open(io.BytesIO(floorplan.clean_image(plan))).convert("L")
    # the thin-line "bed" sat 1–2.5 m from the top-left corner; that area must be blank now
    s = 60  # px per metre in clean_image
    m = 40  # margin
    box = (m + int(1.3 * s), m + int(1.3 * s), m + int(1.5 * s), m + int(1.5 * s))
    assert min(img.crop(box).getdata()) > 200


def test_geometry_spec_shape():
    spec = floorplan.geometry_spec(floorplan.read_plan(make_plan_pdf()))
    assert {"name": "Study", "width_m": 3.0, "depth_m": 3.0} in spec["rooms"]


def test_terrace_gets_paving_from_the_drawing_whatever_its_name():
    model = floorplan.model_3d(floorplan.read_plan(make_plan_pdf(terrace=True)))
    paving = sum(w * d for _, _, w, d in model["paving"])
    floor = sum(w * d for _, _, w, d in model["floor"])
    assert 5.0 < paving < 7.0          # the 3 x 2 m terrace
    assert 18 < floor < 24             # the rooms are still timber, untouched


def test_no_terrace_no_paving():
    model = floorplan.model_3d(floorplan.read_plan(make_plan_pdf()))
    assert model["paving"] == []
