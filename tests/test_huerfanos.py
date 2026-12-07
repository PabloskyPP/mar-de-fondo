"""Barrido de ficheros huérfanos de la carpeta de subidas y otros arreglos de la revisión final."""
import logging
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


def _fichero(carpeta, nombre, antiguedad=2 * HORA):
    p = carpeta / nombre
    p.write_bytes(b"x")
    t = time.time() - antiguedad
    os.utime(p, (t, t))
    return p


def _barrer(c):
    return trozos.barrer_huerfanos(c.app.state.ajustes, c.app.state.almacen)


def test_video_sin_fila_se_borra(c, caplog):
    v = _fichero(_videos(c), "Ana_Perez.mp4")
    with caplog.at_level(logging.INFO, logger="mardefondo.trozos"):
        _barrer(c)
    assert not v.exists()
    assert "Ana_Perez.mp4" in caplog.text


def test_video_con_fila_se_conserva(c):
    v = _fichero(_videos(c), "Ana_Perez.mp4")
    c.app.state.almacen.crear_subida(1, "Ana_Perez", "Ana Pérez", "gl", "Ana_Perez.mp4")
    _barrer(c)
    assert v.exists()


def test_huerfano_reciente_se_conserva(c):
    v = _fichero(_videos(c), "Ana_Perez.mp4", antiguedad=60)
    p = _fichero(_videos(c), "tmpabc123.parcial", antiguedad=60)
    _barrer(c)
    assert v.exists() and p.exists()


def test_parcial_de_token_inactivo_se_borra_y_el_activo_se_conserva(c):
    activo = c.post("/panel/subidas/iniciar", json={
        "persona": "Otra", "idioma": "gl", "nombre": "v.mp4", "tamano": 100}).json()["token"]
    carpeta = _videos(c)
    viejo = _fichero(carpeta, "A" * 32 + ".parcial")
    del_activo = _fichero(carpeta, activo + ".parcial")
    _barrer(c)
    assert not viejo.exists()
    assert del_activo.exists()
    assert (carpeta / ".trozos" / activo).is_dir()  # el barrido no toca las sesiones


def test_tmp_parcial_suelto_se_borra(c):
    p = _fichero(_videos(c), "tmpq1w2e3r4.parcial")
    _barrer(c)
    assert not p.exists()


def test_no_toca_otros_ficheros_ni_carpetas(c):
    carpeta = _videos(c)
    otro = _fichero(carpeta, "notas.txt")
    _barrer(c)
    assert otro.exists()


def test_se_barre_al_arrancar(tmp_path):
    from tests.conftest import hacer_cliente
    carpeta = tmp_path / "subidas" / "videos"
    carpeta.mkdir(parents=True)
    v = _fichero(carpeta, "Ana_Perez.mkv")
    with hacer_cliente(subidas_dir=tmp_path / "subidas", secreto="s"):
        pass
    assert not v.exists()
