"""Vectores BGE-M3 por OpenRouter y el índice FAISS de las entrevistas subidas.

Los textos de los capítulos (y las consultas del buscador) viajan a OpenRouter fuera de la
UE: ``baai/bge-m3`` no se sirve por la ruta UE (decisión de Agus, 06/12). El índice de la
demo no se toca: este vive en ``subidas_ruta/indice/``.
"""

from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import Any, Callable

import numpy as np

from .busqueda import DIMENSION, ErrorBusqueda
from .config import Ajustes
from .jsonatomico import escribir_json
from . import sugerencias
from .proceso.audio import ErrorProceso
from .proceso.openrouter import post_openrouter
from .subidas import Almacen

log = logging.getLogger("mardefondo.vectores")

LOTE = 32
TIMEOUT = 120  # un lote de capítulos
TIMEOUT_CONSULTA = 20  # una consulta del buscador, que es público: no puede colgarse
_cerrojo = threading.Lock()


def texto_tema(t: dict) -> str:
    """Estrategia «C:title+summary+transcript_text» del manifiesto de la demo."""
    return "\n\n".join([t["title"], t["summary"], t["transcript_text"]])


def texto_historia(h: dict) -> str:
    return "\n\n".join([h["title"], h["summary"]])


def _no_validos() -> ErrorProceso:
    return ErrorProceso("OpenRouter devolvió vectores no válidos")


def pedir_vectores(textos: list[str], clave: str, ajustes: Ajustes,
                   enviar: Callable[..., Any] | None = None, timeout: float = TIMEOUT) -> np.ndarray:
    """Un vector BGE-M3 por texto (float32, normalizado L2), en lotes de 32."""
    bloques = []
    for i in range(0, len(textos), LOTE):
        lote = textos[i:i + LOTE]
        r = post_openrouter(ajustes.url_embeddings, clave, {
            "model": ajustes.modelo_embeddings, "input": lote,
            "provider": {"data_collection": "deny"},
        }, timeout=timeout, enviar=enviar)
        try:
            datos = sorted(r.json()["data"], key=lambda d: d["index"])
            if [d["index"] for d in datos] != list(range(len(lote))):
                raise _no_validos()
            v = np.asarray([d["embedding"] for d in datos], dtype=np.float32)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise _no_validos() from exc
        if v.shape != (len(lote), DIMENSION) or not np.isfinite(v).all():
            raise _no_validos()
        normas = np.linalg.norm(v, axis=1, keepdims=True)
        if (normas == 0).any():
            raise _no_validos()
        bloques.append(v / normas)
    if not bloques:
        return np.zeros((0, DIMENSION), dtype=np.float32)
    return np.ascontiguousarray(np.vstack(bloques), dtype=np.float32)


def codificador_openrouter(ajustes: Ajustes) -> Callable[[str], np.ndarray]:
    """Vectoriza una consulta con la clave del servidor (``MDF_OPENROUTER_CLAVE``)."""
    def codificar(texto: str) -> np.ndarray:
        if not ajustes.openrouter_clave:
            raise ErrorBusqueda("Falta MDF_OPENROUTER_CLAVE para buscar")
        try:
            return pedir_vectores([texto], ajustes.openrouter_clave, ajustes, timeout=TIMEOUT_CONSULTA)[0]
        except ErrorProceso as exc:
            raise ErrorBusqueda(str(exc)) from exc
    return codificar


def _escribir_atomico(destino: Path, escribir: Callable[[str], None]) -> None:
    temporal = destino.with_name(destino.name + ".tmp")
    try:
        escribir(str(temporal))
        os.replace(temporal, destino)
    finally:
        temporal.unlink(missing_ok=True)


def carpeta_indice(ajustes: Ajustes, proyecto_id: int) -> Path:
    """Índice FAISS propio de un proyecto: ``subidas_ruta/indice/p<proyecto>/``."""
    return ajustes.indice_subidas_ruta / f"p{int(proyecto_id)}"


def reconstruir_indice(ajustes: Ajustes, almacen: Almacen, proyecto_id: int) -> None:
    """Reescribe el índice del proyecto con sus vectores (y solo los suyos) de la base de datos.

    Cada proyecto tiene su índice y su mapa: una consulta en un proyecto nunca recorre vectores
    de otro, y mover, copiar, borrar o añadir una entrevista solo cambia los proyectos implicados.
    """
    try:
        _reconstruir(ajustes, almacen, proyecto_id)
    finally:
        # Aunque falle (p. ej. sin FAISS), el contenido del proyecto cambió: las sugerencias caducan.
        sugerencias.marcar_cambio()


def _reconstruir(ajustes: Ajustes, almacen: Almacen, proyecto_id: int) -> None:
    import faiss

    carpeta = carpeta_indice(ajustes, proyecto_id)
    with _cerrojo:
        carpeta.mkdir(parents=True, exist_ok=True)
        filas = almacen.vectores(proyecto_id)
        for tipo, nombre in (("tema", "temas"), ("historia", "historias")):
            propios = [(i, v) for i, t, v in filas if t == tipo]
            idx = faiss.IndexFlatIP(DIMENSION)
            if propios:
                matriz = np.frombuffer(b"".join(v for _, v in propios), dtype=np.float32)
                idx.add(np.ascontiguousarray(matriz.reshape(len(propios), DIMENSION)))
            _escribir_atomico(carpeta / f"{nombre}.faiss", lambda ruta, idx=idx: faiss.write_index(idx, ruta))
            escribir_json(carpeta / f"{nombre}_mapa.json",
                          [{"faiss_row": n, "id": i} for n, (i, _) in enumerate(propios)])
