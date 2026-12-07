from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Antes de importar app.main (que hace «app = crear_app()» y crea subidas.db): las pruebas no
# deben crear ni leer el datos/subidas del checkout.
_SUBIDAS_PRUEBAS = tempfile.mkdtemp(prefix="mdf-pruebas-subidas-")
os.environ["MDF_SUBIDAS_DIR"] = _SUBIDAS_PRUEBAS

from app.config import RAIZ, Ajustes  # noqa: E402
from app.main import crear_app  # noqa: E402

DEMO = RAIZ / "datos" / "demo"
TAMANO_VIDEO = 300_000


def _contenido(i: int) -> bytes:
    """Bytes reconocibles por posición, para comprobar los rangos."""
    return bytes((j * 7 + i) % 251 for j in range(TAMANO_VIDEO))


@pytest.fixture
def mapa() -> dict:
    return json.loads((DEMO / "video_mapping.json").read_text(encoding="utf-8"))


@pytest.fixture
def carpeta_videos(tmp_path: Path, mapa: dict) -> Path:
    """Un «MP4» por entrevista, con el nombre de archivo del mapa de vídeos."""
    carpeta = tmp_path / "videos"
    carpeta.mkdir()
    for i, datos in enumerate(mapa["interviews"].values()):
        nombre = datos["video_path"].rsplit("/", 1)[-1]
        (carpeta / nombre).write_bytes(_contenido(i))
    return carpeta


@pytest.fixture
def datos_copia(tmp_path: Path) -> Path:
    destino = tmp_path / "datos"
    shutil.copytree(DEMO, destino)
    return destino


# Carpeta de subidas que nunca tiene índice: las pruebas no deben leer el datos/subidas del desarrollador.
SUBIDAS_AUSENTES = Path(tempfile.gettempdir()) / "mdf-pruebas-sin-subidas"


def hacer_cliente(buscador=None, **kw) -> TestClient:
    """Cliente de pruebas. El buscador real queda desactivado (no debe descargar el modelo);
    se puede inyectar uno con un codificador simulado."""
    kw.setdefault("buscador", "off")
    kw.setdefault("cola_automatica", False)
    kw.setdefault("subidas_dir", SUBIDAS_AUSENTES)
    ajustes = Ajustes(_env_file=None, **kw)
    return TestClient(crear_app(ajustes, buscador=buscador))


@pytest.fixture
def cliente(carpeta_videos: Path):
    with hacer_cliente(videos_dir=carpeta_videos) as c:
        yield c


@pytest.fixture
def cliente_sin_videos(tmp_path: Path):
    vacia = tmp_path / "vacia"
    vacia.mkdir()
    with hacer_cliente(videos_dir=vacia) as c:
        yield c


requiere_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="sin ffmpeg")

EMAIL = "agus@example.org"
CONTRASENA = "contrasena-larga"


def _generar_video(destino: Path, con_audio: bool) -> Path:
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=160x120:d=3"]
    if con_audio:
        cmd += ["-f", "lavfi", "-i", "sine=frequency=440:duration=3"]
    cmd += ["-shortest", str(destino)]
    subprocess.run(cmd, check=True)
    return destino


@pytest.fixture
def video_corto(tmp_path: Path) -> Path:
    """3 s de vídeo negro con un tono."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("sin ffmpeg")
    return _generar_video(tmp_path / "corto.mp4", con_audio=True)


@pytest.fixture
def video_mudo(tmp_path: Path) -> Path:
    if shutil.which("ffmpeg") is None:
        pytest.skip("sin ffmpeg")
    return _generar_video(tmp_path / "mudo.mp4", con_audio=False)


def cliente_con_cuenta(tmp_path: Path, **kw) -> TestClient:
    """Cliente con el panel activo y la cuenta de prueba creada. Úsalo con ``with``."""
    kw.setdefault("subidas_dir", tmp_path / "subidas")
    kw.setdefault("secreto", "s")
    kw.setdefault("min_libre_bytes", 0)
    c = hacer_cliente(**kw)
    c.app.state.almacen.crear_usuario(EMAIL, CONTRASENA)
    return c


@pytest.fixture
def cliente_panel(tmp_path: Path):
    with cliente_con_cuenta(tmp_path) as c:
        yield c


def entrar(cliente: TestClient) -> None:
    r = cliente.post("/panel/entrar", data={"email": EMAIL, "contrasena": CONTRASENA},
                     follow_redirects=False)
    assert r.status_code == 303, r.text


@pytest.fixture(autouse=True)
def _sin_pausa_en_login(monkeypatch):
    """La pausa tras un login fallido haría lentas las pruebas."""
    monkeypatch.setattr("app.panel.PAUSA_LOGIN_FALLIDO", 0)


# --- Falsos de OpenRouter (vectores) ------------------------------------------

def vector_de(texto: str, dim: int = 1024):
    import numpy as np
    semilla = int(hashlib.sha256(texto.encode()).hexdigest()[:8], 16)
    v = np.random.default_rng(semilla).standard_normal(dim).astype("float32")
    return v / np.linalg.norm(v)


class Respuesta:
    def __init__(self, codigo=200, datos=None, texto=""):
        self.status_code, self._datos, self.text = codigo, datos, texto

    def json(self):
        return self._datos


class Enviar:
    """Sustituto de httpx.post: guarda las llamadas y devuelve un vector por texto."""

    def __init__(self, dim=1024, codigo=200):
        self.llamadas, self.dim, self.codigo = [], dim, codigo

    def __call__(self, url, **kw):
        self.llamadas.append((url, kw))
        if self.codigo != 200:
            return Respuesta(self.codigo, texto="x")
        textos = kw["json"]["input"]
        # sin ordenar a propósito: la respuesta lleva «index»
        datos = [{"index": i, "embedding": (vector_de(t, self.dim) * 3).tolist()}
                 for i, t in enumerate(textos)]
        return Respuesta(datos={"data": list(reversed(datos))})


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_SUBIDAS_PRUEBAS, ignore_errors=True)
