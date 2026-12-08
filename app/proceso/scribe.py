"""Transcripción con ElevenLabs Scribe."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

import httpx

from .audio import ErrorProceso

log = logging.getLogger("mardefondo.scribe")
NO_DISPONIBLE = "ElevenLabs no está disponible ahora; inténtalo más tarde"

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
            log.warning("No se pudo conectar con ElevenLabs: %r", exc)
            raise ErrorProceso(NO_DISPONIBLE) from exc
        if r.status_code == 401:
            raise ErrorProceso("La clave de ElevenLabs no es válida")
        if r.status_code != 200:
            log.warning("ElevenLabs respondió %s: %s", r.status_code, r.text[:200])
            if r.status_code == 429:
                raise ErrorProceso("ElevenLabs: demasiadas peticiones o sin cuota; espera un rato")
            if 400 <= r.status_code < 500:
                raise ErrorProceso("ElevenLabs rechazó la petición; avisa al equipo técnico")
            raise ErrorProceso(NO_DISPONIBLE)
        try:
            return r.json()
        except ValueError as exc:
            raise ErrorProceso("ElevenLabs devolvió una respuesta que no se entiende") from exc

    return transcribir
