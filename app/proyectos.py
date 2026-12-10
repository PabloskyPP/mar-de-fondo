"""Proyectos de una cuenta: proyecto activo de la sesión y mover o copiar entrevistas entre ellos.

Cuenta -> proyectos -> entrevistas -> datos derivados. Cada proyecto tiene su catálogo, su índice
FAISS (``indice/p<proyecto>/``) y su caché de búsqueda; la demo es aparte y nunca se mezcla.

Mover y copiar reutilizan lo ya calculado (transcripción, capítulos, historias y vectores): no
llaman a ElevenLabs ni a OpenRouter. Si al final falla la reconstrucción de un índice, las
entrevistas quedan en estado «indexar» y la cola lo rehace sin coste; mientras tanto el buscador
rechaza el índice desfasado (no casa con las entrevistas del proyecto) y no da resultados viejos.
"""

from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

from . import borrado, miniaturas, vectores
from .config import Ajustes
from .jsonatomico import escribir_json, leer_json
from .proceso import salida
from .subidas import (ESTADOS_QUIETOS, Almacen, Proyecto, Subida, interview_id_de,
                      reescribir_ids, traductor_ids)

log = logging.getLogger("mardefondo.proyectos")

SESION_PROYECTO = "proyecto_id"
SESION_DEMO = "ver_demo"  # la cuenta ha elegido ver la demo en lugar de un proyecto


# ---------------------------------------------------------------------------
# Proyecto activo de la sesión
# ---------------------------------------------------------------------------

def proyecto_de_sesion(sesion: dict, almacen: Almacen, usuario_id: int) -> Proyecto:
    """El proyecto activo de la cuenta. El id de la sesión se vuelve a comprobar siempre:
    si ya no existe o no es de la cuenta, se pasa al proyecto inicial."""
    pid = sesion.get(SESION_PROYECTO)
    proyecto = almacen.proyecto_de(usuario_id, pid) if isinstance(pid, int) else None
    if proyecto is None:
        proyecto = almacen.proyecto_inicial(usuario_id)
        sesion[SESION_PROYECTO] = proyecto.id
    return proyecto


def elegir(sesion: dict, proyecto: Proyecto | None) -> None:
    """Cambia el proyecto activo; ``None`` = ver la demo."""
    if proyecto is None:
        sesion[SESION_DEMO] = True
    else:
        sesion[SESION_PROYECTO] = proyecto.id
        sesion.pop(SESION_DEMO, None)


def ve_demo(sesion: dict) -> bool:
    return bool(sesion.get(SESION_DEMO))


# ---------------------------------------------------------------------------
# Mover y copiar
# ---------------------------------------------------------------------------

def _reindexar(ajustes: Ajustes, almacen: Almacen, proyectos: set[int], subidas: list[int]) -> bool:
    """Rehace los índices de ``proyectos``. Si falla, marca ``subidas`` para que la cola lo
    rehaga («indexar»). -> True si quedó todo al día."""
    try:
        for pid in sorted(proyectos):
            vectores.reconstruir_indice(ajustes, almacen, pid)
        return True
    except ImportError:  # sin FAISS no hay índice que rehacer
        return True
    except Exception:
        log.exception("No se pudo reconstruir el índice de los proyectos %s; queda pendiente", sorted(proyectos))
        for sid in subidas:
            s = almacen.subida(sid)
            if s is not None and s.estado == "categorizado":
                almacen.cambiar_estado(sid, "indexar")
        return False


def mover(ajustes: Ajustes, almacen: Almacen, usuario_id: int, subida_ids: list[int],
          destino: int) -> list[Subida]:
    """Mueve las entrevistas al proyecto ``destino`` de la misma cuenta (todas o ninguna).

    El identificador interno no cambia (es único en toda la base), así que ficheros, JSON,
    capítulos, historias y vectores siguen siendo válidos: solo cambia el proyecto de la fila y
    se rehacen los índices del origen y del destino. -> las subidas ya movidas.
    Lanza LookupError (no son de la cuenta) o ValueError (hay trabajo de la cola en marcha).
    """
    with borrado._cerrojo:
        previas = almacen.mover_subidas(usuario_id, subida_ids, destino)
        proyectos = {s.proyecto_id for s in previas} | {destino}
        _reindexar(ajustes, almacen, proyectos, [s.id for s in previas])
    return [almacen.subida(s.id) for s in previas]


def _id_libre(almacen: Almacen, carpeta_videos: Path, destino: int, persona: str, base: str) -> str:
    raiz = f"p{int(destino)}_{interview_id_de(persona) or base}"
    en_disco = {p.stem.casefold() for p in carpeta_videos.glob("*")} if carpeta_videos.is_dir() else set()
    candidato, n = raiz, 2
    while almacen.existe_interview_id(candidato) or candidato.casefold() in en_disco:
        candidato, n = f"{raiz}_{n}", n + 1
    return candidato


def _copiar_video(ajustes: Ajustes, origen: Subida, video: str) -> None:
    carpeta = ajustes.subidas_ruta / "videos"
    fuente, destino = carpeta / origen.video, carpeta / video
    if not origen.video or "/" in origen.video or "\\" in origen.video or not fuente.is_file():
        raise FileNotFoundError(f"Falta el vídeo de {origen.interview_id}")
    try:
        os.link(fuente, destino)  # mismo contenido sin ocupar más disco; falla si ya existe
    except FileExistsError:
        raise
    except OSError:
        try:
            with destino.open("xb") as f, fuente.open("rb") as g:
                shutil.copyfileobj(g, f)
        except FileExistsError:
            raise
        except BaseException:
            destino.unlink(missing_ok=True)
            raise


def _copiar_derivados(ajustes: Ajustes, origen: Subida, nuevo: str, video: str) -> None:
    """Copia lo derivado de ``origen`` (JSON propios y entradas de los agregados) como ``nuevo``."""
    raiz = ajustes.subidas_ruta
    traducir = traductor_ids(origen.interview_id, nuevo)
    for carpeta, sufijo in (("transcripciones", ".json"), ("segmentacion", ".anotacion.json"),
                            ("segmentacion", "_frases.json")):
        ruta = raiz / carpeta / f"{origen.interview_id}{sufijo}"
        datos = leer_json(ruta, None)
        if datos is not None:
            escribir_json(raiz / carpeta / f"{nuevo}{sufijo}", reescribir_ids(datos, traducir))

    with salida._cerrojo:
        for nombre in ("temas.json", "historias.json"):
            ruta = raiz / nombre
            datos = leer_json(ruta, None)
            if not isinstance(datos, list):
                continue
            copias = [reescribir_ids(d, traducir) for d in datos
                      if isinstance(d, dict) and d.get("interview_id") == origen.interview_id]
            if copias:
                escribir_json(ruta, datos + copias)
        ruta = raiz / "video_mapping.json"
        mapa = leer_json(ruta, {"description": "Subidas desde el panel", "interviews": {}})
        entradas = mapa.setdefault("interviews", {})
        entrada = dict(entradas.get(origen.interview_id) or {"speaker": origen.persona})
        entrada["video_path"] = video
        entradas[nuevo] = entrada
        escribir_json(ruta, mapa)
        ruta = raiz / "manifest_corpus.json"
        manifiesto = leer_json(ruta, None)
        procedencia = manifiesto.get("input_provenance") if isinstance(manifiesto, dict) else None
        if isinstance(procedencia, dict) and origen.interview_id in procedencia:
            procedencia[nuevo] = reescribir_ids(procedencia[origen.interview_id], traducir)
            escribir_json(ruta, manifiesto)


def _copiar_una(ajustes: Ajustes, almacen: Almacen, origen: Subida, destino: int) -> Subida:
    carpeta = ajustes.subidas_ruta / "videos"
    nuevo = _id_libre(almacen, carpeta, destino, origen.persona, origen.interview_id)
    video = nuevo + Path(origen.video).suffix.lower()
    _copiar_video(ajustes, origen, video)  # si falla, no ha creado nada
    copia: Subida | None = None
    try:
        _copiar_derivados(ajustes, origen, nuevo, video)
        copia = almacen.copiar_subida(origen, destino, nuevo, video, traductor_ids(origen.interview_id, nuevo))
        miniaturas.copiar(ajustes, almacen, origen, copia)
    finally:
        if copia is None:  # nada a medias: ni ficheros sin fila ni entradas en los JSON
            borrado.limpiar_ficheros(ajustes, Subida(0, origen.usuario_id, nuevo, origen.persona,
                                                     origen.idioma, video, "", None, "", "", destino))
    return copia


def copiar(ajustes: Ajustes, almacen: Almacen, usuario_id: int, subida_ids: list[int],
           destino: int) -> list[Subida]:
    """Copia las entrevistas al proyecto ``destino`` de la misma cuenta (todas o ninguna).

    Cada copia es independiente: fila, identificador, vídeo, JSON, capítulos, historias y
    vectores propios (borrar una no toca la otra). -> las copias nuevas.
    Lanza LookupError (no son de la cuenta) o ValueError (hay trabajo de la cola en marcha).
    """
    ids = sorted(set(subida_ids))
    if not ids:
        raise ValueError("Elige al menos una entrevista")
    with borrado._cerrojo:
        if almacen.proyecto_de(usuario_id, destino) is None:
            raise LookupError("No existe el proyecto de destino")
        origenes = []
        for sid in ids:
            s = almacen.subida_de(usuario_id, sid)
            if s is None or s.proyecto_id is None:
                raise LookupError("No existe esa subida")
            if s.estado not in ESTADOS_QUIETOS:
                raise ValueError("Hay entrevistas en proceso: espera a que terminen")
            origenes.append(s)
        nuevas: list[Subida] = []
        try:
            for s in origenes:
                nuevas.append(_copiar_una(ajustes, almacen, s, destino))
        except BaseException:
            for n in nuevas:
                almacen.borrar_subida(n.id)
                borrado.limpiar_ficheros(ajustes, n)
            raise
        _reindexar(ajustes, almacen, {destino}, [n.id for n in nuevas])
    return [almacen.subida(n.id) for n in nuevas]
