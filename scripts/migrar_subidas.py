#!/usr/bin/env python3
"""Migra las subidas antiguas a identificadores ``u<cuenta>_<nombre>`` y reconstruye sus índices.

El portal ya lo hace al arrancar; esto sirve para hacerlo (o comprobarlo) sin arrancarlo.
Idempotente. Uso: ``.venv/bin/python scripts/migrar_subidas.py``
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
    from app.config import obtener_ajustes
    from app.migracion import migrar_subidas
    from app.subidas import Almacen

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ajustes = obtener_ajustes()
    almacen = Almacen(ajustes.subidas_ruta / "subidas.db", ajustes.secreto)
    cambios = migrar_subidas(ajustes, almacen)
    for viejo, nuevo in cambios:
        print(f"{viejo} -> {nuevo}")
    print(f"{len(cambios)} subidas migradas.")
    errores = almacen.errores_integridad()
    if errores:
        print(f"Integridad: {errores}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
