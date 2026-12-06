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


class ErrorProceso(Exception):
    """Mensaje para enseñar tal cual en el panel."""


def tiene_audio(ruta: Path) -> bool:
    """True si ffprobe encuentra al menos una pista de audio."""
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "a:0",
             "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(ruta)],
            capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 0 and r.stdout.strip() == "audio"


def extraer_audio(video: Path, wav: Path) -> None:
    """Saca el audio en WAV mono a 16 kHz. Escribe en ``wav.parcial`` y renombra al final."""
    if not tiene_audio(video):
        raise ErrorProceso("El vídeo no tiene audio")
    wav.parent.mkdir(parents=True, exist_ok=True)
    parcial = wav.with_name(wav.name + ".parcial")
    try:
        r = subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-vn", "-ac", "1",
             "-ar", "16000", "-c:a", "pcm_s16le", "-f", "wav", str(parcial)],
            capture_output=True, text=True, timeout=3600,
        )
        if r.returncode != 0:
            raise ErrorProceso("No se pudo extraer el audio del vídeo")
        parcial.replace(wav)
    except subprocess.TimeoutExpired as exc:
        raise ErrorProceso("La extracción del audio tardó demasiado") from exc
    finally:
        parcial.unlink(missing_ok=True)
