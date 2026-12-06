"""Subidas por trozos: estado en disco y montaje del vídeo, sin FastAPI.

Todo vive en ``<subidas>/videos/.trozos/<token>/`` con ``meta.json`` y ``video.parcial``.
Está en la misma carpeta que los vídeos para poder enlazar (``os.link``) sin copiar.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Iterable

from .config import Ajustes

CADUCIDAD = 24 * 3600
# token_urlsafe(24) da 32 caracteres del alfabeto urlsafe: nada más puede formar una ruta.
_TOKEN = re.compile(r"[A-Za-z0-9_-]{32}")
_cerrojo = threading.Lock()  # meta.json y el diccionario de cerrojos
_cerrojos: dict[str, threading.Lock] = {}  # uno por token: serializa leer-comprobar-escribir


def _cerrojo_de(token: str) -> threading.Lock:
    with _cerrojo:
        return _cerrojos.setdefault(token, threading.Lock())


def _raiz(ajustes: Ajustes) -> Path:
    return ajustes.subidas_ruta / "videos" / ".trozos"


def _carpeta(ajustes: Ajustes, token: str) -> Path | None:
    return _raiz(ajustes) / token if _TOKEN.fullmatch(token or "") else None


def _leer(carpeta: Path) -> dict | None:
    try:
        return json.loads((carpeta / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _guardar(carpeta: Path, meta: dict) -> None:
    tmp = carpeta / "meta.json.tmp"
    tmp.write_text(json.dumps(meta), encoding="utf-8")
    os.replace(tmp, carpeta / "meta.json")


def limpiar_caducadas(ajustes: Ajustes) -> None:
    raiz = _raiz(ajustes)
    if not raiz.is_dir():
        return
    limite = time.time() - CADUCIDAD
    for c in raiz.iterdir():
        try:
            # La última actividad es la última vez que se tocó meta.json.
            ref = (c / "meta.json") if (c / "meta.json").exists() else c
            if c.is_dir() and ref.stat().st_mtime < limite:
                shutil.rmtree(c, ignore_errors=True)
        except OSError:
            continue


def iniciar(ajustes: Ajustes, usuario_id: int, persona: str, idioma: str,
            interview_id: str, ext: str, tamano: int) -> str:
    limpiar_caducadas(ajustes)
    token = secrets.token_urlsafe(24)
    carpeta = _raiz(ajustes) / token
    carpeta.mkdir(parents=True)
    (carpeta / "video.parcial").touch()
    meta = {"usuario_id": usuario_id, "persona": persona, "idioma": idioma,
            "interview_id": interview_id, "ext": ext, "tamano": tamano,
            "trozo": ajustes.trozo_bytes, "recibidos": 0, "creado": time.time()}
    with _cerrojo:
        _guardar(carpeta, meta)
    return token


def estado(ajustes: Ajustes, token: str, usuario_id: int) -> dict | None:
    """None si no existe o es de otro usuario."""
    carpeta = _carpeta(ajustes, token)
    if carpeta is None:
        return None
    with _cerrojo:
        meta = _leer(carpeta)
    if meta is None or meta.get("usuario_id") != usuario_id:
        return None
    return meta


def anadir_trozo(ajustes: Ajustes, token: str, usuario_id: int, n: int,
                 datos: Iterable[bytes] | bytes) -> int:
    with _cerrojo_de(token):
        return _anadir(ajustes, token, usuario_id, n, datos)


def _anadir(ajustes: Ajustes, token: str, usuario_id: int, n: int,
            datos: Iterable[bytes] | bytes) -> int:
    meta = estado(ajustes, token, usuario_id)
    if meta is None:
        raise KeyError(token)
    carpeta = _carpeta(ajustes, token)
    maximo = meta.get("trozo", ajustes.trozo_bytes)
    inicio = n * maximo
    if n < 0 or inicio > meta["recibidos"]:
        raise ValueError("Falta un trozo anterior")
    if isinstance(datos, (bytes, bytearray)):
        datos = [bytes(datos)]
    escritos = 0
    with (carpeta / "video.parcial").open("r+b") as f:
        f.truncate(inicio)  # reenvío tras un corte: se rehace desde aquí
        f.seek(inicio)
        try:
            for parte in datos:
                escritos += len(parte)
                if escritos > maximo:
                    raise ValueError("El trozo es demasiado grande")
                if inicio + escritos > meta["tamano"]:
                    raise ValueError("El vídeo es más grande de lo anunciado")
                f.write(parte)
        except BaseException:
            f.truncate(inicio)
            with _cerrojo:
                meta["recibidos"] = inicio
                _guardar(carpeta, meta)
            raise
    meta["recibidos"] = inicio + escritos
    with _cerrojo:
        _guardar(carpeta, meta)
    return meta["recibidos"]


def terminar(ajustes: Ajustes, token: str, usuario_id: int) -> Path:
    """Cierra la subida y devuelve la ruta del vídeo completo, que ya es de quien llama.

    Bajo el cerrojo del token, el fichero sale de la carpeta del token (a ``videos/<token>.parcial``)
    y la carpeta se borra: un PUT tardío o repetido ya no encuentra el token (KeyError) y no puede
    tocar el vídeo, que luego se enlaza al destino. Quien llama borra el fichero devuelto.
    """
    with _cerrojo_de(token):
        meta = estado(ajustes, token, usuario_id)
        if meta is None:
            raise KeyError(token)
        if meta["recibidos"] != meta["tamano"]:
            raise ValueError("La subida está incompleta")
        carpeta = _carpeta(ajustes, token)
        fuera = carpeta.parent.parent / f"{token}.parcial"
        os.replace(carpeta / "video.parcial", fuera)
        shutil.rmtree(carpeta, ignore_errors=True)
    with _cerrojo:
        _cerrojos.pop(token, None)
    return fuera


def cancelar(ajustes: Ajustes, token: str, usuario_id: int) -> None:
    with _cerrojo_de(token):
        if estado(ajustes, token, usuario_id) is None:
            return
        shutil.rmtree(_carpeta(ajustes, token), ignore_errors=True)
    with _cerrojo:
        _cerrojos.pop(token, None)
