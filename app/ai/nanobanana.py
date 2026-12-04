"""NanoBanana image-to-image: furnishes the clean floor plan as a top-down render."""

from __future__ import annotations

import os
import time
from collections import Counter
from typing import Callable

import httpx

API = "https://api.nanobananaapi.ai/api/v1/nanobanana"
POLL_EVERY_S = 3
TIMEOUT_S = 600


class Stopped(Exception):
    pass


def build_prompt(finishes: dict, brand: dict, has_reference: bool, inventory: str = "") -> str:
    """
    The input is a flat drawing with every wall and piece of furniture already placed,
    so the model is only asked to change how things look, never where they are.
    """
    f = lambda k, default: (finishes.get(k) or {}).get("description") or default
    colours = ", ".join(f"{c['name']} {c['hex']}" for c in brand.get("primary_colours", []))
    prompt = (
        "The first image is a flat top-down drawing of an apartment. Turn it into a photorealistic "
        "top-down render of the SAME drawing. "
        "STRICT RULES: keep the exact framing and top-down view. Every wall, opening, room and piece of "
        "furniture must stay exactly where it is, at exactly the same size. Do not add, remove, move or "
        "resize anything: no new walls, wardrobes, rugs, plants or furniture. Empty floor stays empty floor. "
        "Everything outside the apartment stays plain white: no garden, trees, ground, paving or shadows. "
        "Do not add any text, labels, dimensions or logos. Keep walls as solid dark charcoal. "
        "Only change materials, textures, lighting and shadows. "
        + (f"The furniture in each room is exactly this and nothing more: {inventory}. " if inventory else "")
        + 
        f"Floor: {f('floor', 'timber')}. Kitchen joinery: {f('kitchen_cabinets', 'timber cabinetry')}. "
        "Terraces: light stone or porcelain tile. "
        f"Soft furnishings keep the colours drawn, which are the brand palette: {colours}. "
        f"Mood: {brand.get('mood', '')}."
    )
    if has_reference:
        prompt += (" The second image is an approved render of another apartment in the same development: "
                   "match its materials, colours, lighting and styling exactly, but take every shape and "
                   "position from the first image only.")
    return prompt


def _headers() -> dict:
    key = os.environ.get("NANOBANANA_API_KEY")
    if not key:
        raise RuntimeError("NANOBANANA_API_KEY is not set")
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _image_url(data: dict) -> str | None:
    nested = data.get("response") or {}
    return (nested.get("resultImageUrl") or data.get("resultImageUrl") or data.get("imageUrl")
            or (data.get("images") or [None])[0])


def render(image_urls: list[str], prompt: str, should_stop: Callable[[], bool]) -> bytes:
    """Submit one render, wait for it, return the image bytes."""
    with httpx.Client(timeout=60) as http:
        r = http.post(f"{API}/generate-2", headers=_headers(), json={
            "prompt": prompt, "imageUrls": image_urls,
            "aspectRatio": "auto", "resolution": "2K", "outputFormat": "jpg",
        })
        r.raise_for_status()
        body = r.json()
        if body.get("code") != 200:
            raise RuntimeError(f"NanoBanana refused the request: {body.get('msg')}")
        data = body.get("data") or {}
        url = _image_url(data)

        deadline = time.time() + TIMEOUT_S
        while not url:
            if should_stop():
                raise Stopped()
            if time.time() > deadline:
                raise RuntimeError("NanoBanana timed out")
            time.sleep(POLL_EVERY_S)
            p = http.get(f"{API}/record-info", headers=_headers(), params={"taskId": data["taskId"]})
            p.raise_for_status()
            info = p.json().get("data") or {}
            flag = info.get("successFlag", info.get("status"))
            if flag in (2, 3):
                raise RuntimeError(f"NanoBanana failed: {info.get('errorMessage') or flag}")
            if flag == 1:
                url = _image_url(info)

        img = http.get(url, timeout=120)
        img.raise_for_status()
        return img.content
