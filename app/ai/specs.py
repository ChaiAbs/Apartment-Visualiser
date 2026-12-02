"""Reading the brand guide, reference photos and (for scanned plans only) the floor plan."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel

from app.ai.claude import extract, image_block, pdf_block


# ── brand ────────────────────────────────────────────────────────────────────

class Colour(BaseModel):
    name: str   # short, e.g. "Deep Plum"
    hex: str
    usage: str


class BrandSpec(BaseModel):
    project: str
    primary_colours: list[Colour]
    tone_of_voice: str
    mood: str
    lighting: str
    staging_approach: str
    key_descriptors: list[str]


def brand_spec(brand_pdf: Path) -> dict:
    return extract(BrandSpec, [
        pdf_block(brand_pdf),
        {"type": "text", "text": (
            "This is a residential project's brand guide. Extract its visual identity: "
            "the project name, the main brand colours (a short name like 'Deep Plum', the hex code, and where it's used), tone of voice, "
            "and how interiors should be presented (mood, lighting, staging approach, key descriptors). "
            "Use only what the guide shows or clearly implies."
        )},
    ]).model_dump()


# ── finishes ─────────────────────────────────────────────────────────────────

class Finish(BaseModel):
    material: str
    description: str
    hex: str


class FinishesSpec(BaseModel):
    floor: Finish
    walls: Finish
    ceiling: Finish
    kitchen_cabinets: Finish
    kitchen_benchtop: Finish
    window_frames: Finish
    skirting: Finish
    confidence_notes: str


def finishes_spec(photos: list[Path]) -> dict:
    content: list[dict] = []
    for i, p in enumerate(photos[:10], 1):
        content += [image_block(p, 1200), {"type": "text", "text": f"Photo {i}"}]
    content.append({"type": "text", "text": (
        "These are reference photos of an apartment's display suite. Extract only the PERMANENT finishes "
        "that every apartment shares: floor, walls, ceiling, kitchen cabinets, benchtop, window frames, skirting. "
        "Ignore furniture, art, plants, rugs and anything movable. Give the dominant colour of each as a hex code. "
        "Say in confidence_notes what you were unsure about."
    )})
    return extract(FinishesSpec, content).model_dump()


# ── geometry (fallback for scanned plans) ────────────────────────────────────

class RoomSpec(BaseModel):
    name: str
    width_m: float
    depth_m: float


class GeometrySpec(BaseModel):
    rooms: list[RoomSpec]


def geometry_from_image(plan_png: Path) -> dict:
    """Only used when the PDF has no vector walls; normally code reads the rooms from the PDF text."""
    return extract(GeometrySpec, [
        image_block(plan_png, 2000),
        {"type": "text", "text": (
            "This is a 2D apartment floor plan. List every labelled room or space (bedrooms, bathrooms, "
            "store, laundry, terraces...), using the exact label and its written dimensions in metres. "
            "Use 0 when a room has no written dimensions."
        )},
    ]).model_dump()
