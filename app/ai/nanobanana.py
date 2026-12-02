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


def build_prompt(geometry: dict, finishes: dict, brand: dict) -> str:
    rooms = geometry.get("rooms", [])
    counts = ", ".join(f"{n}x {name}" for name, n in Counter(r["name"] for r in rooms).items())
    f = lambda k, default: (finishes.get(k) or {}).get("description") or default
    colours = ", ".join(f"{c['name']} {c['hex']}" for c in brand.get("primary_colours", []))
    return (
        "STRICT RULES: (1) Do not add, remove, merge, split or resize any room, wall or partition. "
        "(2) Keep the exact overhead top-down view. "
        f"The plan contains exactly these rooms and no others: {counts}. "
        "Only three things may change: furniture inside rooms, surface finishes, and brand colours on soft furnishings. "
        f"Finishes: floor {f('floor', 'timber')}; terraces use light stone or porcelain tile, not timber; "
        f"walls {f('walls', 'white')}; kitchen {f('kitchen_cabinets', 'timber cabinetry')}; "
        f"window frames {f('window_frames', 'aluminium')}. "
        f"Brand colours: {colours}. Mood: {brand.get('mood', '')}. "
        "Photorealistic top-down furnished floor plan, 4K."
    )


def _headers() -> dict:
    key = os.environ.get("NANOBANANA_API_KEY")
    if not key:
        raise RuntimeError("NANOBANANA_API_KEY is not set")
    return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def _image_url(data: dict) -> str | None:
    nested = data.get("response") or {}
    return (nested.get("resultImageUrl") or data.get("resultImageUrl") or data.get("imageUrl")
            or (data.get("images") or [None])[0])


def render(image_url: str, prompt: str, should_stop: Callable[[], bool]) -> bytes:
    """Submit one render, wait for it, return the image bytes."""
    with httpx.Client(timeout=60) as http:
        r = http.post(f"{API}/generate-2", headers=_headers(), json={
            "prompt": prompt, "imageUrls": [image_url],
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
