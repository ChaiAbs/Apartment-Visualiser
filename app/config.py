"""Settings, all from environment variables (see .env.example)."""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_ROOT = Path(os.environ.get("DATA_ROOT", BASE_DIR / "storage"))
DB_PATH = Path(os.environ.get("DB_PATH", DATA_ROOT / "app.db"))
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"

CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")

# Public address of this app (e.g. https://apartment-visualiser.onrender.com).
# When set, NanoBanana fetches our files through short-lived signed links.
# When empty (local dev), files are handed to fal.ai's storage instead.
PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
if PUBLIC_BASE_URL and "://" not in PUBLIC_BASE_URL:
    # "primax-validator.onrender.com" → "https://primax-validator.onrender.com"; without the scheme the
    # signed links aren't valid URLs and NanoBanana can't open the image
    PUBLIC_BASE_URL = "https://" + PUBLIC_BASE_URL
SIGNING_SECRET = os.environ.get("SIGNING_SECRET", "dev-only-change-me")
SIGNED_URL_TTL_S = int(os.environ.get("SIGNED_URL_TTL_S", "900"))

# Workers: run inside the web process (free hosting has no separate worker service),
# or set to 0 and start `python -m app.worker` separately.
RUN_WORKER_IN_PROCESS = os.environ.get("RUN_WORKER_IN_PROCESS", "1") == "1"
WORKER_THREADS = int(os.environ.get("WORKER_THREADS", "2"))
JOB_STALE_AFTER_S = int(os.environ.get("JOB_STALE_AFTER_S", "180"))
JOB_MAX_ATTEMPTS = int(os.environ.get("JOB_MAX_ATTEMPTS", "2"))

RENDER_CANDIDATES = int(os.environ.get("RENDER_CANDIDATES", "3"))   # renders per round
RENDER_MAX_ROUNDS = int(os.environ.get("RENDER_MAX_ROUNDS", "1"))   # >1 adds another round if none passed
REGENERATIONS = int(os.environ.get("REGENERATIONS", "2"))   # times each render may be remade (keeps spend capped)
RENDER_TRIES = int(os.environ.get("RENDER_TRIES", "2"))             # tries per render before giving up on it
AUTO_RENDER = os.environ.get("AUTO_RENDER", "1") == "1"            # start renders as soon as a plan is prepared
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "80"))

# Who makes the photo-real renders: "nanobanana" (the reseller, needs NANOBANANA_API_KEY and public
# links to our files) or "google" (Nano Banana 2 straight from Google, needs GEMINI_API_KEY; images
# go inside the request, so no links needed). Same model and prompt either way.
IMAGE_PROVIDER = os.environ.get("IMAGE_PROVIDER", "nanobanana").strip().lower()
