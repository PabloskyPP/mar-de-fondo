"""Borrado coordinado de una entrevista subida: base de datos, ficheros, JSON derivados e índice.

Es idempotente (repetirlo no falla ni deja restos) y lo pueden lanzar a la vez el panel y la
cola: la fila de la base se borra en una transacción y es la que decide quién es el dueño.
"""

from __future__ import annotations

import threading

from . import miniaturas, vectores
from .config import Ajustes
from .proceso import salida
from .subidas import Almacen, Subida

_cerrojo = threading.Lock()


def _reindexar(ajustes: Ajustes, almacen: Almacen, proyecto_id: int | None) -> None:
    if proyecto_id is None:
        return
    try:
        vectores.reconstruir_indice(ajustes, almacen, proyecto_id)
    except ImportError:  # sin FAISS no hay índice que limpiar
        pass


def limpiar_ficheros(ajustes: Ajustes, subida: Subida) -> None:
    """Quita del disco todo lo de la subida (vídeo, audio, transcripción, capítulos...)."""
    carpeta = ajustes.subidas_ruta / "videos"
    if subida.video and "/" not in subida.video and "\\" not in subida.video:
        (carpeta / subida.video).unlink(missing_ok=True)
    salida.quitar_entrevista(ajustes, subida.interview_id)
    miniaturas.quitar_fichero(ajustes, subida.miniatura)


def borrar_entrevista(ajustes: Ajustes, almacen: Almacen, subida_id: int,
                      usuario_id: int | None = None) -> Subida | None:
    """Borra la subida si existe (y, con ``usuario_id``, si es de esa cuenta).

    Devuelve la subida borrada o None. Quien llama refresca el catálogo y el buscador.
    """
    with _cerrojo:
        subida = almacen.borrar_subida(subida_id, usuario_id)
        if subida is None:
            return None
        limpiar_ficheros(ajustes, subida)
        _reindexar(ajustes, almacen, subida.proyecto_id)
    return subida


def limpiar_borrada(ajustes: Ajustes, almacen: Almacen, subida: Subida) -> None:
    """La cola terminó un paso de una subida que ya no existe: deshace lo que escribió."""
    with _cerrojo:
        if almacen.subida(subida.id) is not None:
            return
        limpiar_ficheros(ajustes, subida)
        _reindexar(ajustes, almacen, subida.proyecto_id)
