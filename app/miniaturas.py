"""Miniaturas de los vídeos subidos: imagen propia o fotograma capturado con ffmpeg.

En la base solo se guarda el nombre del fichero (``subidas.miniatura``); los ficheros viven en
``<subidas>/miniaturas`` y nunca se enseña su ruta: el navegador los pide por
``/miniaturas/<interview_id>``. Al sustituir o borrar una miniatura se borra el fichero anterior.
"""

from __future__ import annotations

import logging
import re
import secrets
import shutil
import subprocess
import tempfile
from pathlib import Path

from .config import Ajustes
from .subidas import Almacen, Subida

log = logging.getLogger("mardefondo.miniaturas")

MAX_BYTES = 5 * 1024 * 1024
TIPOS = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
_NOMBRE_VALIDO = re.compile(r"^s\d+_[0-9a-f]{16}\.(jpg|png|webp)$")


class ErrorMiniatura(Exception):
    """Mensaje para enseñar tal cual en el panel."""


def carpeta(ajustes: Ajustes) -> Path:
    return ajustes.subidas_ruta / "miniaturas"


def tipo_imagen(datos: bytes) -> str | None:
    """Extensión según la firma del fichero (no se fía del nombre ni del tipo que manda el navegador)."""
    if datos[:3] == b"\xff\xd8\xff":
        return "jpg"
    if datos[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "webp"
    return None


def ruta(ajustes: Ajustes, nombre: str | None) -> Path | None:
    """Ruta del fichero si el nombre es de los que crea este módulo y existe."""
    if not nombre or not _NOMBRE_VALIDO.match(nombre):
        return None
    r = carpeta(ajustes) / nombre
    return r if r.is_file() else None


def quitar_fichero(ajustes: Ajustes, nombre: str | None) -> None:
    if nombre and _NOMBRE_VALIDO.match(nombre):
        (carpeta(ajustes) / nombre).unlink(missing_ok=True)


def _nombre_nuevo(subida_id: int, ext: str) -> str:
    return f"s{subida_id}_{secrets.token_hex(8)}.{ext}"


def _fijar(ajustes: Ajustes, almacen: Almacen, subida: Subida, nombre: str | None) -> None:
    try:
        anterior = almacen.fijar_miniatura(subida.id, nombre)
    except LookupError:
        quitar_fichero(ajustes, nombre)  # la subida se borró mientras tanto
        raise
    if anterior != nombre:
        quitar_fichero(ajustes, anterior)


def validar_imagen(datos: bytes) -> str:
    """Extensión de una imagen válida (JPEG, PNG o WebP, hasta ``MAX_BYTES``); si no, ErrorMiniatura."""
    if not datos:
        raise ErrorMiniatura("Elige una imagen")
    if len(datos) > MAX_BYTES:
        raise ErrorMiniatura(f"La imagen pasa de {MAX_BYTES // (1024 * 1024)} MB")
    ext = tipo_imagen(datos)
    if ext is None:
        raise ErrorMiniatura("La imagen debe ser JPEG, PNG o WebP")
    return ext


def guardar_imagen(ajustes: Ajustes, almacen: Almacen, subida: Subida, datos: bytes) -> str:
    """Valida la imagen y la pone de miniatura."""
    ext = validar_imagen(datos)
    carpeta(ajustes).mkdir(parents=True, exist_ok=True)
    nombre = _nombre_nuevo(subida.id, ext)
    destino = carpeta(ajustes) / nombre
    temporal = destino.with_suffix(".part")
    temporal.write_bytes(datos)
    temporal.replace(destino)
    _fijar(ajustes, almacen, subida, nombre)
    return nombre


def extraer_fotograma(ajustes: Ajustes, subida: Subida, segundo: float) -> bytes:
    """JPEG del fotograma del segundo indicado (sin guardarlo: sirve de vista previa)."""
    if not (0 <= segundo < 24 * 3600):
        raise ErrorMiniatura("El segundo debe estar entre 0 y 24 horas")
    video = ajustes.subidas_ruta / "videos" / subida.video
    if not subida.video or "/" in subida.video or "\\" in subida.video or not video.is_file():
        raise ErrorMiniatura("No se encuentra el vídeo de esta entrevista")
    with tempfile.TemporaryDirectory(prefix="mdf-miniatura-") as tmp:
        salida = Path(tmp) / "fotograma.jpg"
        try:
            r = subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{segundo:.3f}", "-i", str(video),
                 "-frames:v", "1", "-vf", "scale='min(640,iw)':-2", "-q:v", "3", str(salida)],
                capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ErrorMiniatura("No se pudo ejecutar ffmpeg") from exc
        if r.returncode != 0 or not salida.is_file() or salida.stat().st_size == 0:
            raise ErrorMiniatura("No hay fotograma en ese segundo: prueba con uno anterior")
        return salida.read_bytes()


def capturar_fotograma(ajustes: Ajustes, almacen: Almacen, subida: Subida, segundo: float) -> str:
    """Extrae con ffmpeg el fotograma del segundo indicado y lo pone de miniatura."""
    return guardar_imagen(ajustes, almacen, subida, extraer_fotograma(ajustes, subida, segundo))


def borrar(ajustes: Ajustes, almacen: Almacen, subida: Subida) -> None:
    _fijar(ajustes, almacen, subida, None)


def copiar(ajustes: Ajustes, almacen: Almacen, origen: Subida, copia: Subida | None) -> None:
    """La copia de una entrevista lleva su propia copia de la miniatura (si la hay)."""
    fuente = ruta(ajustes, origen.miniatura)
    if copia is None or fuente is None:
        return
    nombre = _nombre_nuevo(copia.id, fuente.suffix.lstrip("."))
    try:
        shutil.copyfile(fuente, carpeta(ajustes) / nombre)
        almacen.fijar_miniatura(copia.id, nombre)
    except (OSError, LookupError):
        log.warning("No se pudo copiar la miniatura de la subida %s", origen.id)
        quitar_fichero(ajustes, nombre)
