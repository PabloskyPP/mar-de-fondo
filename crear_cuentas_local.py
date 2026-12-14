import sys
from getpass import getpass

from app.config import obtener_ajustes
from app.subidas import Almacen

cuentas = sys.argv[1:]
if not cuentas:
    print("Uso: python crear_cuentas_local.py correo1 [correo2 ...]")
    sys.exit(1)

ajustes = obtener_ajustes()

almacen = Almacen(
    ajustes.subidas_ruta / "subidas.db",
    ajustes.secreto,
)

for email in cuentas:
    print(f"\nCrear cuenta: {email}")

    contrasena = getpass("Contraseña: ")
    confirmar = getpass("Repetir contraseña: ")

    if contrasena != confirmar:
        print("Las contraseñas no coinciden.")
        continue

    try:
        usuario = almacen.crear_usuario(email, contrasena)
        print(f"Cuenta creada. ID: {usuario.id}")

    except ValueError as exc:
        print(f"No se ha creado: {exc}")
