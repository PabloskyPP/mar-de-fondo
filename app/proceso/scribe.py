"""Transcripción con ElevenLabs Scribe."""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import httpx

from .audio import ErrorProceso

# (wav, idioma "gl"|"es", clave de ElevenLabs) -> respuesta de Scribe
Transcriptor = Callable[[Path, str, str], dict]

CODIGOS_IDIOMA = {"gl": "glg", "es": "spa"}


def transcribir_scribe(url: str) -> Transcriptor:
    def transcribir(wav: Path, idioma: str, clave: str) -> dict:
        try:
            with open(wav, "rb") as f:
                r = httpx.post(
                    url,
                    headers={"xi-api-key": clave},
                    data={
                        "model_id": "scribe_v2",
                        "language_code": CODIGOS_IDIOMA[idioma],
                        "timestamps_granularity": "word",
                        "tag_audio_events": "true",
                        "diarize": "false",
                    },
                    files={"file": (wav.name, f, "audio/wav")},
                    timeout=900,
                )
        except httpx.HTTPError as exc:
            raise ErrorProceso(f"No se pudo conectar con ElevenLabs ({type(exc).__name__})") from exc
        if r.status_code == 401:
            raise ErrorProceso("La clave de ElevenLabs no es válida")
        if r.status_code != 200:
            raise ErrorProceso(f"ElevenLabs respondió {r.status_code}: {r.text[:200]}")
        try:
            return r.json()
        except ValueError as exc:
            raise ErrorProceso("ElevenLabs devolvió una respuesta que no se entiende") from exc

    return transcribir
