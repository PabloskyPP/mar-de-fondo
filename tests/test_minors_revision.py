"""Arreglos menores de la revisión final."""
import os
import time

import pytest

from app import trozos
from tests.conftest import cliente_con_cuenta, entrar

CLAVES = {"elevenlabs": "sk_eleven_1234ABCD", "openrouter": "sk-or-v1-abcdWXYZ"}
HORA = 3600


@pytest.fixture
def c(tmp_path):
    with cliente_con_cuenta(tmp_path, trozo_bytes=4096) as cl:
        entrar(cl)
        cl.post("/panel/claves", data=CLAVES)
        yield cl


def _videos(c):
    carpeta = c.app.state.ajustes.subidas_ruta / "videos"
    carpeta.mkdir(parents=True, exist_ok=True)
    return carpeta


def test_persona_demasiado_larga(c):
    larga = "A" * 121
    r = c.post("/panel/subidas/iniciar", json={
        "persona": larga, "idioma": "gl", "nombre": "v.mp4", "tamano": 100})
    assert r.status_code == 400 and r.json() == {"error": "El nombre es demasiado largo"}
    r = c.post("/panel/subir", data={"persona": larga, "idioma": "gl"},
               files={"video": ("v.mp4", b"x", "video/mp4")}, follow_redirects=False)
    assert r.status_code == 400 and "El nombre es demasiado largo" in r.text
    ok = c.post("/panel/subidas/iniciar", json={
        "persona": "A" * 120, "idioma": "gl", "nombre": "v.mp4", "tamano": 100})
    assert ok.status_code == 200


def test_cerrojo_de_una_subida_caducada_se_limpia(c):
    token = c.post("/panel/subidas/iniciar", json={
        "persona": "Ana", "idioma": "gl", "nombre": "v.mp4", "tamano": 100}).json()["token"]
    trozos._cerrojo_de(token)
    assert token in trozos._cerrojos
    carpeta = _videos(c) / ".trozos" / token
    antes = time.time() - 25 * HORA
    for p in (carpeta / "meta.json", carpeta):
        os.utime(p, (antes, antes))
    trozos.limpiar_caducadas(c.app.state.ajustes)
    assert token not in trozos._cerrojos


def test_almacen_no_deja_conexiones_abiertas(tmp_path, monkeypatch):
    import sqlite3
    from app import subidas
    abiertas = []
    real = sqlite3.connect

    class Con(sqlite3.Connection):
        def close(self):
            abiertas.remove(self)
            super().close()

    def conectar(*a, **k):
        con = real(*a, factory=Con, **k)
        abiertas.append(con)
        return con

    monkeypatch.setattr(subidas.sqlite3, "connect", conectar)
    subidas.Almacen(tmp_path / "x.db", "s")
    assert abiertas == []
