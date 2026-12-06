"""Lectura y escritura de JSON sin dejar nunca un fichero a medias."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def escribir_json(ruta: Path, datos: Any) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=ruta.parent, delete=False, suffix=".tmp"
    ) as f:
        try:
            json.dump(datos, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            os.unlink(f.name)
            raise
    os.replace(f.name, ruta)


def leer_json(ruta: Path, defecto: Any) -> Any:
    if not ruta.exists():
        return defecto
    return json.loads(ruta.read_text(encoding="utf-8"))
