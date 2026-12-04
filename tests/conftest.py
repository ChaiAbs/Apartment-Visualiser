import io
import zipfile

import fitz
import pytest

from app import config, db

# A made-up plan drawn like an architect's PDF: walls as black filled shapes,
# furniture as thin lines, room names with "W x D" underneath.
# Scale 1:100 on A3 → 1 m = 28.35 pt. Two rooms side by side, 4 x 3 m and 3 x 3 m.
M = 28.35
X0, Y0 = 100, 100
T = 0.2 * M  # wall thickness


def make_plan_pdf(with_walls: bool = True, terrace: bool = False) -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=1190, height=842)
    sh = page.new_shape()
    if with_walls:
        W, H = 7 * M + 3 * T, 3 * M + 2 * T
        walls = [
            fitz.Rect(X0, Y0, X0 + W, Y0 + T),                      # top
            fitz.Rect(X0, Y0 + H - T, X0 + W, Y0 + H),              # bottom
            fitz.Rect(X0, Y0, X0 + T, Y0 + H),                      # left
            fitz.Rect(X0 + W - T, Y0, X0 + W, Y0 + H),              # right
            fitz.Rect(X0 + T + 4 * M, Y0, X0 + 2 * T + 4 * M, Y0 + T + 1 * M),   # middle wall, top part
            fitz.Rect(X0 + T + 4 * M, Y0 + T + 2 * M, X0 + 2 * T + 4 * M, Y0 + H),  # middle wall, below the door
            fitz.Rect(X0 + T + 0.5 * M, Y0 + H - T, X0 + T + 1.0 * M, Y0 + H),  # extra pieces
            fitz.Rect(X0 + T + 5.0 * M, Y0 + H - T, X0 + T + 5.5 * M, Y0 + H),
            fitz.Rect(X0 + W - T, Y0 + 0.5 * M, X0 + W, Y0 + 1.0 * M),
        ]
        for r in walls:
            sh.draw_rect(r)
            sh.finish(color=None, fill=(0, 0, 0))
    if terrace:
        # a 3 x 2 m tiled terrace off the right wall: a thin edge and a 0.4 m tile grid, no label
        W = 7 * M + 3 * T
        tx0, ty0, tx1, ty1 = X0 + W, Y0, X0 + W + 3 * M, Y0 + 2 * M
        sh.draw_rect(fitz.Rect(tx0, ty0, tx1, ty1))
        sh.finish(color=(0, 0, 0), width=0.5)
        for k in range(1, 8):
            sh.draw_line((tx0 + k * 0.4 * M, ty0), (tx0 + k * 0.4 * M, ty1))
        for k in range(1, 5):
            sh.draw_line((tx0, ty0 + k * 0.4 * M), (tx1, ty0 + k * 0.4 * M))
        sh.finish(color=(0.4, 0.4, 0.4), width=0.25)
    # a "bed" made of thin lines (furniture — should be ignored)
    sh.draw_rect(fitz.Rect(X0 + 1 * M, Y0 + 1 * M, X0 + 2.5 * M, Y0 + 2.5 * M))
    sh.finish(color=(0, 0, 0), width=0.29)
    sh.commit()
    page.insert_text((X0 + T + 1.6 * M, Y0 + T + 1.4 * M), "BED 01", fontsize=7)
    page.insert_text((X0 + T + 1.6 * M, Y0 + T + 1.4 * M + 10), "4.0 x 3.0", fontsize=7)
    page.insert_text((X0 + 2 * T + 5.2 * M, Y0 + T + 1.4 * M), "STUDY", fontsize=7)
    page.insert_text((X0 + 2 * T + 5.2 * M, Y0 + T + 1.4 * M + 10), "3.0 x 3.0", fontsize=7)
    # an info panel with a logo-like dark shape far to the right
    sh = page.new_shape()
    sh.draw_rect(fitz.Rect(1000, 100, 1010, 110))
    sh.finish(color=None, fill=(0, 0, 0))
    sh.commit()
    return doc.tobytes()


def make_brand_pdf() -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Brand guide: warm, calm, natural light. Colours: Sand #D8C8B0.")
    return doc.tobytes()


def make_zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


@pytest.fixture(autouse=True)
def temp_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_ROOT", tmp_path / "storage")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "storage" / "app.db")
    monkeypatch.setattr(config, "RUN_WORKER_IN_PROCESS", False)
    monkeypatch.setattr(config, "AUTO_RENDER", False)   # tests start renders themselves, except where noted
    # never reach a real image service from tests, whatever .env says
    monkeypatch.setattr(config, "IMAGE_PROVIDER", "nanobanana")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("NANOBANANA_API_KEY", raising=False)
    monkeypatch.setattr(db, "_initialised", False)
    yield tmp_path
