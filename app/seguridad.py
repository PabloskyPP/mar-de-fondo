"""Contraseñas y claves de API: hash con scrypt y cifrado con Fernet."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os

from cryptography.fernet import Fernet, InvalidToken

_N, _R, _P = 2**14, 8, 1


def _scrypt(contrasena: str, sal: bytes) -> bytes:
    return hashlib.scrypt(contrasena.encode(), salt=sal, n=_N, r=_R, p=_P)


def hash_contrasena(contrasena: str) -> str:
    sal = os.urandom(16)
    return f"scrypt${sal.hex()}${_scrypt(contrasena, sal).hex()}"


def verificar_contrasena(contrasena: str, guardado: str) -> bool:
    try:
        esquema, sal, esperado = guardado.split("$")
        if esquema != "scrypt":
            return False
        return hmac.compare_digest(_scrypt(contrasena, bytes.fromhex(sal)), bytes.fromhex(esperado))
    except ValueError:
        return False


def _fernet(secreto: str) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secreto.encode()).digest()))


def cifrar(texto: str, secreto: str) -> str:
    return _fernet(secreto).encrypt(texto.encode()).decode()


def descifrar(cifrado: str, secreto: str) -> str:
    try:
        return _fernet(secreto).decrypt(cifrado.encode()).decode()
    except InvalidToken as e:
        raise ValueError("No se puede descifrar: el secreto no coincide o el dato está dañado") from e


def mascara(clave: str) -> str:
    """Nunca se enseña una clave entera: solo «…» y los 4 últimos caracteres."""
    return "…" + clave[-4:] if clave else ""
