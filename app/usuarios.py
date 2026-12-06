"""Comando para crear cuentas: ``python -m app.usuarios crear <email>``."""

from __future__ import annotations

import argparse
import getpass
import sys

from app.config import obtener_ajustes
from app.subidas import Almacen

MIN_CONTRASENA = 10


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.usuarios")
    sub = parser.add_subparsers(dest="orden", required=True)
    crear = sub.add_parser("crear", help="crea una cuenta")
    crear.add_argument("email")
    args = parser.parse_args(argv)

    ajustes = obtener_ajustes()
    if not ajustes.secreto:
        print("Falta MDF_SECRETO en .env", file=sys.stderr)
        return 1
    contrasena = getpass.getpass("Contraseña: ")
    if len(contrasena) < MIN_CONTRASENA:
        print(f"La contraseña debe tener al menos {MIN_CONTRASENA} caracteres.", file=sys.stderr)
        return 1
    if getpass.getpass("Repite la contraseña: ") != contrasena:
        print("Las contraseñas no coinciden.", file=sys.stderr)
        return 1
    almacen = Almacen(ajustes.subidas_ruta / "subidas.db", ajustes.secreto)
    try:
        almacen.crear_usuario(args.email, contrasena)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 1
    print(f"Cuenta creada: {args.email}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
