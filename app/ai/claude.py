"""
Claude calls with structured outputs: the reply is checked against a Pydantic
model, so there is no hand-written JSON repair.
"""

from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import TypeVar

import anthropic
from PIL import Image
from pydantic import BaseModel

from app import config

T = TypeVar("T", bound=BaseModel)

_client: anthropic.Anthropic | None = None


def client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def pdf_block(path: Path) -> dict:
    return {"type": "document",
            "source": {"type": "base64", "media_type": "application/pdf",
                       "data": base64.standard_b64encode(path.read_bytes()).decode()}}


def image_block(path: Path, max_side: int = 1500) -> dict:
    """JPEG, resized so the longest side is at most `max_side` px (keeps requests small)."""
    img = Image.open(path).convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return {"type": "image",
            "source": {"type": "base64", "media_type": "image/jpeg",
                       "data": base64.standard_b64encode(buf.getvalue()).decode()}}


def extract(schema: type[T], content: list[dict], max_tokens: int = 16000) -> T:
    """One Claude call that must return an instance of `schema`."""
    response = client().messages.parse(
        model=config.CLAUDE_MODEL,
        max_tokens=max_tokens,
        messages=[{"role": "user", "content": content}],
        output_format=schema,
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("Claude declined this request")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("Claude's answer was cut off (max_tokens)")
    return response.parsed_output
