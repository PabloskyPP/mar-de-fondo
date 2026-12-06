"""Utilidades con ffmpeg/ffprobe."""

from __future__ import annotations

import subprocess
from pathlib import Path


def es_video(ruta: Path) -> bool:
    """True si el fichero tiene al menos una pista de vídeo que ffprobe reconoce."""
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(ruta)],
            capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and r.stdout.strip() == "video"
