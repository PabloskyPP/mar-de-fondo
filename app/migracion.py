"""Migra las subidas anteriores al aislamiento por cuenta a los identificadores ``u<cuenta>_<nombre>``.

Antes, una subida «Maria_Prueba» guardaba ese identificador tal cual en la base de datos, en los
JSON de ``subidas_ruta`` y en los nombres de sus ficheros, y todas compartían un índice FAISS en
``indice/``. Esto renombra cada una a ``u<cuenta>_Maria_Prueba`` conservando su propietario
(``subidas.usuario_id``), reescribe sus capítulos, historias, vectores, JSON y ficheros derivados,
y reconstruye el índice de cada cuenta afectada en ``indice/u<cuenta>/``.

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


def nuevo_id(usuario_id: int, viejo: str) -> str | None:
    """Identificador migrado, o None si ya lo está."""
    if viejo.startswith(f"u{int(usuario_id)}_"):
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


def _borrar_indice_global(ajustes: Ajustes) -> None:
    """El índice compartido de antes mezcla cuentas: se quita (los de cada cuenta están en u<id>/)."""
    carpeta = ajustes.indice_subidas_ruta
    if carpeta.is_dir():
        for ruta in carpeta.iterdir():
            if ruta.is_file():
                ruta.unlink(missing_ok=True)


def migrar_subidas(ajustes: Ajustes, almacen: Almacen) -> list[tuple[str, str]]:
    """Migra las subidas con identificador antiguo. Devuelve [(viejo, nuevo)]."""
    cambios: list[tuple[str, str]] = []
    cuentas: set[int] = set()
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
            cuentas.add(usuario_id)
            log.info("Subida %d migrada: %s -> %s (cuenta %d).", subida.id, subida.interview_id, nuevo, usuario_id)
    if cambios:
        _borrar_indice_global(ajustes)
    for usuario_id in sorted(cuentas):
        try:
            from .vectores import reconstruir_indice
            reconstruir_indice(ajustes, almacen, usuario_id)
        except ImportError:
            log.warning("Sin faiss: el índice de la cuenta %d se reconstruirá al procesar.", usuario_id)
    return cambios
