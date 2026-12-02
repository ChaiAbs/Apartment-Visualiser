"""Happy Horse image-to-video (via fal.ai), then a still frame with ffmpeg."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Callable

import fal_client
import httpx
import imageio_ffmpeg

MODEL = "alibaba/happy-horse/image-to-video"
PROMPT = ("Zoom out and tilt the camera to a 45-degree isometric angle, walls rising into view, "
          "revealing the apartment in three dimensions.")


def make_video(image_url: str, video_path: Path, frame_path: Path, frame_time: float = 3.9,
               on_update: Callable[[str], None] | None = None) -> None:
    def queue_update(status):
        if on_update is None:
            return
        if isinstance(status, fal_client.Queued):
            on_update(f"Waiting in Happy Horse's queue (position {status.position})")
        elif isinstance(status, fal_client.InProgress):
            on_update("Happy Horse is generating the video")

    result = fal_client.subscribe(MODEL, arguments={
        "image_url": image_url, "prompt": PROMPT, "duration": 4, "resolution": "720p",
    }, on_queue_update=queue_update)
    video = result.get("video")
    url = video.get("url") if isinstance(video, dict) else result.get("video_url")
    if not url:
        raise RuntimeError("Happy Horse returned no video")

    with httpx.Client(timeout=180, follow_redirects=True) as http:
        r = http.get(url)
        r.raise_for_status()
        video_path.write_bytes(r.content)

    subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-ss", str(frame_time), "-i", str(video_path),
         "-vframes", "1", "-q:v", "2", str(frame_path)],
        check=True,
    )
