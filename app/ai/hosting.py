"""
The image and video models need a URL they can download our image from.

- Deployed (PUBLIC_BASE_URL set): a signed link to our own file route that expires in minutes.
- Local dev (no public address): upload to fal.ai's storage, the provider we already use.
"""

from __future__ import annotations

from pathlib import Path

import fal_client

from app import config, storage


def url_for(pid: str, path: Path) -> str:
    if config.PUBLIC_BASE_URL:
        return storage.signed_url(pid, storage.rel(pid, path))
    return fal_client.upload_file(str(path))
