"""
Nano Banana 2 straight from Google (Gemini API), as an alternative to NanoBanana's reseller.

Same model and the same prompt; the difference is how the images travel. Google takes them
inside the request (base64), so nothing needs a public link. Docs: Google AI Studio,
"Image generation", Interactions API.
"""

from __future__ import annotations

import base64
import os
import time
from pathlib import Path
from typing import Callable

import httpx
from PIL import Image

from .nanobanana import Stopped

API = "https://generativelanguage.googleapis.com/v1beta/interactions"
TIMEOUT_S = 300
POLL_EVERY_S = 3
# the shapes Google offers; we pick the one closest to the drawing so nothing gets squashed
RATIOS = ["1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9"]


def _key() -> str:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    return key


def _model() -> str:
    return os.environ.get("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image")


def closest_ratio(path: Path) -> str:
    with Image.open(path) as im:
        r = im.width / im.height
    return min(RATIOS, key=lambda s: abs(int(s.split(":")[0]) / int(s.split(":")[1]) - r))


def _image_part(path: Path) -> dict:
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return {"type": "image", "mime_type": mime, "data": base64.b64encode(path.read_bytes()).decode()}


def output_image(body: dict) -> bytes | None:
    """The first image in a reply: steps → model_output → content → image → data."""
    for step in body.get("steps") or []:
        if step.get("type") != "model_output":
            continue
        for block in step.get("content") or []:
            if block.get("type") == "image" and block.get("data"):
                return base64.b64decode(block["data"])
    out = body.get("output_image") or {}
    return base64.b64decode(out["data"]) if out.get("data") else None


def render(images: list[Path], prompt: str, should_stop: Callable[[], bool]) -> bytes:
    """One render: the drawing (and an optional style reference) plus the prompt; returns image bytes."""
    images = [Path(p) for p in images]
    payload = {
        "model": _model(),
        "input": [{"type": "text", "text": prompt}, *(_image_part(p) for p in images)],
        "response_format": {"type": "image", "image_size": "2K", "aspect_ratio": closest_ratio(images[0])},
    }
    headers = {"x-goog-api-key": _key(), "Content-Type": "application/json"}
    with httpx.Client(timeout=TIMEOUT_S) as http:
        r = http.post(API, headers=headers, json=payload)
        if r.status_code >= 400:
            raise RuntimeError(f"Google refused the request ({r.status_code}): {r.text[:300]}")
        body = r.json()
        deadline = time.time() + TIMEOUT_S
        # usually the image comes straight back; if Google says it's still working, wait for it
        while (img := output_image(body)) is None:
            status = body.get("status", "")
            if status in ("failed", "cancelled") or not body.get("id"):
                raise RuntimeError(f"Google returned no image (status {status or 'unknown'})")
            if should_stop():
                raise Stopped()
            if time.time() > deadline:
                raise TimeoutError("Google image timed out")
            time.sleep(POLL_EVERY_S)
            body = http.get(f"{API}/{body['id']}", headers=headers).json()
        return img
