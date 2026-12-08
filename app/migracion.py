"""Migra las subidas antiguas: identificadores por cuenta y, después, proyectos.

Antes, una subida «Maria_Prueba» guardaba ese identificador tal cual en la base de datos, en los
JSON de ``subidas_ruta`` y en los nombres de sus ficheros, y todas compartían un índice FAISS en
``indice/``. Esto renombra cada una a ``u<cuenta>_Maria_Prueba`` conservando su propietario
(``subidas.usuario_id``), reescribe sus capítulos, historias, vectores, JSON y ficheros derivados,
y reconstruye el índice de cada cuenta afectada en ``indice/u<cuenta>/``.

Después, cada subida sin proyecto pasa al «Proyecto inicial» de su cuenta, se quitan los índices
por cuenta (``indice/u<cuenta>/``) y se reconstruye el de cada proyecto en ``indice/p<proyecto>/``.
Lo que está en los JSON sin fila en la base de datos no se asigna a nadie (solo se avisa).

Es idempotente: las subidas que ya llevan el prefijo de su cuenta no se tocan, y repetirla no hace
nada. Se ejecuta al arrancar el portal y también a mano con ``scripts/migrar_subidas.py``.
"""

from __future__ import annotations

import json
import logging
import re
from contextlib import closing
from typing import Any, Callable

from .config import Ajustes
from .jsonatomico import escribir_json, leer_json
from .proceso import salida
from .subidas import Almacen, interview_id_de

log = logging.getLogger("mardefondo.migracion")


def _traductor(viejo: str, nuevo: str) -> Callable[[str], str]:
    """Cambia ``viejo``, ``viejo_segNN``, ``viejo_histNN`` y ``viejo.json``; nada más."""
    patron = re.compile(rf"{re.escape(viejo)}(_seg\d+|_hist\d+|\.json)?")

    def traducir(s: str) -> str:
        m = patron.fullmatch(s)
        return nuevo + (m.group(1) or "") if m else s
    return traducir


def _reescribir(valor: Any, traducir: Callable[[str], str]) -> Any:
    if isinstance(valor, str):
        return traducir(valor)
    if isinstance(valor, list):
        return [_reescribir(v, traducir) for v in valor]
    if isinstance(valor, dict):
        return {traducir(k): _reescribir(v, traducir) for k, v in valor.items()}
    return valor


_ID_DE_PROYECTO = re.compile(r"p\d+_.+")


def nuevo_id(usuario_id: int, viejo: str) -> str | None:
    """Identificador migrado, o None si ya lo está (``u<cuenta>_…`` o ``p<proyecto>_…``)."""
    if viejo.startswith(f"u{int(usuario_id)}_") or _ID_DE_PROYECTO.fullmatch(viejo):
        return None
    return f"u{int(usuario_id)}_{interview_id_de(viejo) or viejo}"


def _migrar_bd(almacen: Almacen, subida_id: int, nuevo: str, traducir: Callable[[str], str]) -> None:
    with closing(almacen._conexion()) as con, con:
        con.execute("UPDATE subidas SET interview_id = ? WHERE id = ?", (nuevo, subida_id))
        for tabla in ("capitulos", "historias"):
            for id_, datos in con.execute(
                    f"SELECT id, datos FROM {tabla} WHERE subida_id = ?", (subida_id,)).fetchall():
                datos = json.dumps(_reescribir(json.loads(datos), traducir), ensure_ascii=False)
                con.execute(f"UPDATE {tabla} SET id = ?, datos = ? WHERE id = ?", (traducir(id_), datos, id_))
        for (id_,) in con.execute("SELECT id FROM vectores WHERE subida_id = ?", (subida_id,)).fetchall():
            con.execute("UPDATE vectores SET id = ? WHERE id = ?", (traducir(id_), id_))


def _migrar_ficheros(ajustes: Ajustes, viejo: str, nuevo: str, traducir: Callable[[str], str]) -> None:
    raiz = ajustes.subidas_ruta
    with salida._cerrojo:
        for nombre in ("temas.json", "historias.json", "video_mapping.json", "manifest_corpus.json"):
            ruta = raiz / nombre
            datos = leer_json(ruta, None)
            if datos is not None:
                nuevos = _reescribir(datos, traducir)
                if nuevos != datos:
                    escribir_json(ruta, nuevos)
        for carpeta, sufijo in (("transcripciones", ".json"), ("audio", ".wav"),
                                ("segmentacion", ".anotacion.json"), ("segmentacion", "_frases.json")):
            origen = raiz / carpeta / f"{viejo}{sufijo}"
            if not origen.exists():
                continue
            destino = raiz / carpeta / f"{nuevo}{sufijo}"
            if sufijo.endswith(".json"):
                datos = leer_json(origen, None)
                if datos is not None:
                    escribir_json(destino, _reescribir(datos, traducir))
                    origen.unlink()
                    continue
            origen.replace(destino)


def _borrar_indices_viejos(ajustes: Ajustes) -> bool:
    """Quita el índice compartido de antes y los de cada cuenta (``u<id>/``): mezclan proyectos.

    Los de cada proyecto (``p<id>/``) se reconstruyen desde la base de datos. -> si quitó algo.
    """
    import shutil

    carpeta = ajustes.indice_subidas_ruta
    quitado = False
    if carpeta.is_dir():
        for ruta in carpeta.iterdir():
            if ruta.is_file():
                ruta.unlink(missing_ok=True)
                quitado = True
            elif ruta.is_dir() and re.fullmatch(r"u\d+", ruta.name):
                shutil.rmtree(ruta, ignore_errors=True)
                quitado = True
    return quitado


def _sin_registrar(ajustes: Ajustes, almacen: Almacen) -> set[str]:
    """Entrevistas de los JSON de ``subidas_ruta`` sin fila en la base de datos.

    No se asignan a ningún proyecto (no se sabe de quién son): solo se avisa. Nunca aparecen
    en un proyecto, porque el catálogo y el buscador parten de las filas de la base de datos.
    """
    conocidos = set(almacen.propietarios())
    vistos: set[str] = set()
    raiz = ajustes.subidas_ruta
    for nombre in ("temas.json", "historias.json"):
        datos = leer_json(raiz / nombre, [])
        if isinstance(datos, list):
            vistos |= {d["interview_id"] for d in datos if isinstance(d, dict) and isinstance(d.get("interview_id"), str)}
    mapa = leer_json(raiz / "video_mapping.json", {})
    if isinstance(mapa, dict) and isinstance(mapa.get("interviews"), dict):
        vistos |= set(mapa["interviews"])
    return vistos - conocidos


def asignar_proyectos(ajustes: Ajustes, almacen: Almacen) -> list[int]:
    """Pone cada subida sin proyecto en el proyecto inicial de su cuenta. -> proyectos tocados."""
    tocados: set[int] = set()
    for subida in almacen.sin_proyecto():
        proyecto = almacen.asignar_proyecto_inicial(subida.id)
        if proyecto is None:
            log.error("La subida %d no tiene cuenta válida: no se asigna a ningún proyecto.", subida.id)
            continue
        tocados.add(proyecto)
        log.info("Subida %d (%s) asignada al proyecto %d.", subida.id, subida.interview_id, proyecto)
    return sorted(tocados)


def migrar_subidas(ajustes: Ajustes, almacen: Almacen) -> list[tuple[str, str]]:
    """Migra las subidas con identificador antiguo. Devuelve [(viejo, nuevo)]."""
    cambios: list[tuple[str, str]] = []
    for usuario_id in almacen.usuarios_con_subidas():
        for subida in almacen.subidas_de(usuario_id):
            nuevo = nuevo_id(usuario_id, subida.interview_id)
            if nuevo is None:
                continue
            if almacen.existe_interview_id(nuevo):
                log.error("No se migra %s: ya existe %s.", subida.interview_id, nuevo)
                continue
            traducir = _traductor(subida.interview_id, nuevo)
            # Primero los ficheros: si se corta a medias, la fila conserva el id viejo y se reintenta.
            _migrar_ficheros(ajustes, subida.interview_id, nuevo, traducir)
            _migrar_bd(almacen, subida.id, nuevo, traducir)
            cambios.append((subida.interview_id, nuevo))
            log.info("Subida %d migrada: %s -> %s (cuenta %d).", subida.id, subida.interview_id, nuevo, usuario_id)
    proyectos = set(asignar_proyectos(ajustes, almacen))
    quitados = _borrar_indices_viejos(ajustes)
    if cambios or quitados:
        proyectos |= set(almacen.proyectos_con_subidas())
    for proyecto_id in sorted(proyectos):
        try:
            from .vectores import reconstruir_indice
            reconstruir_indice(ajustes, almacen, proyecto_id)
        except ImportError:
            log.warning("Sin faiss: el índice del proyecto %d se reconstruirá al procesar.", proyecto_id)
    for interview_id in sorted(_sin_registrar(ajustes, almacen)):
        log.warning("%s está en los JSON de las subidas pero no en la base de datos: no se asigna "
                    "a ningún proyecto ni se muestra.", interview_id)
    return cambios
