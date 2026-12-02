"""
Files for each project live in their own folder: storage/projects/<project_id>/.

Nothing is public. The browser reads files through the API (checked against the
user's session), and the image/video models get short-lived signed links.
"""

from __future__ import annotations

import hashlib
import hmac
import time
from pathlib import Path

from app import config


def project_dir(pid: str) -> Path:
    d = config.DATA_ROOT / "projects" / pid
    d.mkdir(parents=True, exist_ok=True)
    return d


def path_in_project(pid: str, rel: str) -> Path:
    """Resolve a relative path inside a project folder, refusing anything that escapes it."""
    base = project_dir(pid).resolve()
    p = (base / rel).resolve()
    if base not in p.parents and p != base:
        raise ValueError("Path outside project")
    return p


def rel(pid: str, path: Path) -> str:
    return str(Path(path).resolve().relative_to(project_dir(pid).resolve()))


def _sign(pid: str, rel_path: str, expires: int) -> str:
    msg = f"{pid}/{rel_path}:{expires}".encode()
    return hmac.new(config.SIGNING_SECRET.encode(), msg, hashlib.sha256).hexdigest()


def signed_url(pid: str, rel_path: str, ttl_s: int | None = None) -> str:
    expires = int(time.time()) + (ttl_s or config.SIGNED_URL_TTL_S)
    sig = _sign(pid, rel_path, expires)
    return f"{config.PUBLIC_BASE_URL}/api/files/{pid}/{rel_path}?exp={expires}&sig={sig}"


def verify(pid: str, rel_path: str, expires: int, sig: str) -> bool:
    if expires < time.time():
        return False
    return hmac.compare_digest(_sign(pid, rel_path, expires), sig)
