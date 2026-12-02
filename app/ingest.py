"""
Unpack an uploaded zip into the project's folder.

Which PDF is the floor plan? Instead of trusting file names, we look inside:
a page with many dark filled shapes (walls) is a plan; the other PDF is the brand guide.
The file name is only a tie-breaker.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path, PurePosixPath

import fitz

from app import storage

IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")
MAX_FILES = 200


class UploadError(ValueError):
    pass


def _wall_like_shapes(pdf: bytes) -> int:
    try:
        page = fitz.open(stream=pdf, filetype="pdf")[0]
    except Exception:
        return 0
    return sum(1 for d in page.get_drawings()
               if d["type"] in ("f", "fs") and d.get("fill") and max(d["fill"]) < 0.15)


def _plan_name_hint(name: str) -> bool:
    n = name.lower()
    return any(k in n for k in ("plan", "floor", "2d"))


def _walk(z: zipfile.ZipFile, prefix: str = ""):
    for info in z.infolist():
        name = info.filename
        if info.is_dir() or "__MACOSX" in name or PurePosixPath(name).name.startswith("."):
            continue
        data = z.read(info)
        if name.lower().endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(data)) as inner:
                yield from _walk(inner, prefix + name + "/")
        else:
            yield prefix + name, data


def unpack(pid: str, zip_bytes: bytes) -> dict:
    try:
        z = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as e:
        raise UploadError("That file isn't a valid zip") from e

    pdfs, photos = [], []
    for i, (name, data) in enumerate(_walk(z)):
        if i > MAX_FILES:
            raise UploadError("Too many files in the zip")
        lower = name.lower()
        if lower.endswith(".pdf"):
            pdfs.append((name, data))
        elif lower.endswith(IMAGE_EXT):
            photos.append((name, data))

    if not pdfs:
        raise UploadError("No PDF found. The zip needs a floor plan PDF")

    # floor plan = most wall-like PDF (file name breaks ties); brand guide = another PDF
    ranked = sorted(pdfs, key=lambda p: (_wall_like_shapes(p[1]), _plan_name_hint(p[0])), reverse=True)
    plan_name, plan_bytes = ranked[0]
    brand = next(((n, d) for n, d in ranked[1:] if not _plan_name_hint(n)), ranked[1] if len(ranked) > 1 else None)

    d = storage.project_dir(pid)
    inputs = d / "input"
    (inputs / "photos").mkdir(parents=True, exist_ok=True)
    (inputs / "plan.pdf").write_bytes(plan_bytes)
    if brand:
        (inputs / "brand.pdf").write_bytes(brand[1])
    for i, (name, data) in enumerate(sorted(photos), 1):
        ext = Path(name).suffix.lower()
        (inputs / "photos" / f"{i:02d}{ext}").write_bytes(data)

    return {"plan": plan_name, "brand": brand[0] if brand else None, "photos": len(photos)}
