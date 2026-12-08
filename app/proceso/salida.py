"""Lo que genera una subida, en ``subidas_ruta`` (nunca en ``datos/demo``)."""

from __future__ import annotations

import threading
from pathlib import Path

from ..config import Ajustes
from ..jsonatomico import escribir_json, leer_json

_cerrojo = threading.Lock()


def _raiz(ajustes: Ajustes) -> Path:
    return ajustes.subidas_ruta


def registrar_video(ajustes: Ajustes, interview_id: str, persona: str, video: str) -> None:
    ruta = _raiz(ajustes) / "video_mapping.json"
    with _cerrojo:
        datos = leer_json(ruta, {"description": "Subidas desde el panel", "interviews": {}})
        datos.setdefault("interviews", {})[interview_id] = {"speaker": persona, "video_path": video}
        escribir_json(ruta, datos)


def ruta_transcripcion(ajustes: Ajustes, interview_id: str) -> Path:
    return _raiz(ajustes) / "transcripciones" / f"{interview_id}.json"


def _reemplazar(ruta: Path, interview_id: str, nuevos: list[dict]) -> None:
    previos = leer_json(ruta, [])
    if not isinstance(previos, list):
        previos = []
    restantes = [x for x in previos if not (isinstance(x, dict) and x.get("interview_id") == interview_id)]
    escribir_json(ruta, restantes + list(nuevos))


def anadir_capitulos(ajustes: Ajustes, interview_id: str, temas: list[dict],
                     historias: list[dict], procedencia: dict) -> None:
    """Sustituye los capítulos e historias de la entrevista y guarda su procedencia."""
    raiz = _raiz(ajustes)
    with _cerrojo:
        _reemplazar(raiz / "temas.json", interview_id, temas)
        _reemplazar(raiz / "historias.json", interview_id, historias)
        ruta = raiz / "manifest_corpus.json"
        manifiesto = leer_json(ruta, {})
        manifiesto.setdefault("input_provenance", {})[interview_id] = procedencia
        escribir_json(ruta, manifiesto)
