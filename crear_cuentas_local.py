from getpass import getpass

from app.config import obtener_ajustes
from app.subidas import Almacen

ajustes = obtener_ajustes()

almacen = Almacen(
    ajustes.subidas_ruta / "subidas.db",
    ajustes.secreto,
)

cuentas = [
    "agustin.jch@gmail.com",
    "pabloskypradacampello@gmail.com",
]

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