import json
import time

import httpx
import pytest

from app.config import RAIZ
from app.proceso import scribe
from app.proceso.audio import ErrorProceso
from tests.conftest import EMAIL, entrar, requiere_ffmpeg

SCRIBE = json.loads((RAIZ / "tests/datos/segmentacion/scribe_pilar.json").read_text(encoding="utf-8"))
CLAVES = {"elevenlabs": "sk_eleven_1234ABCD", "openrouter": "sk-or-v1-abcdWXYZ"}


class Falso:
    """Transcriptor falso: cuenta las llamadas."""

    def __init__(self, error=None):
        self.llamadas = 0
        self.error = error

    def __call__(self, wav, idioma, clave):
        self.llamadas += 1
        if self.error:
            raise self.error
        return SCRIBE


def _cliente(tmp_path, transcriptor, **kw):
    kw.setdefault("subidas_dir", tmp_path / "subidas")
    kw.setdefault("secreto", "s")
    kw.setdefault("min_libre_bytes", 0)
    kw.setdefault("buscador", "off")
    kw.setdefault("cola_automatica", False)
    from app.config import Ajustes
    from app.main import crear_app
    from fastapi.testclient import TestClient
    c = TestClient(crear_app(Ajustes(_env_file=None, **kw), transcriptor=transcriptor, segmentador=None))
    c.app.state.almacen.crear_usuario(EMAIL, "contrasena-larga")
    return c


def _subir(c, ruta, persona="María Prueba"):
    entrar(c)
    c.post("/panel/claves", data=CLAVES)
    with open(ruta, "rb") as f:
        r = c.post("/panel/subir", data={"persona": persona, "idioma": "gl"},
                   files={"video": (ruta.name, f, "video/mp4")}, follow_redirects=False)
    assert r.status_code == 303, r.text


def _subida(c, interview_id="Maria_Prueba"):
    a = c.app.state.almacen
    return next(s for s in a.subidas_de(1) if s.interview_id == interview_id)


@requiere_ffmpeg
def test_subida_se_transcribe_y_se_ve(tmp_path, video_corto):
    falso = Falso()
    with _cliente(tmp_path, falso) as c:
        _subir(c, video_corto)
        c.app.state.cola.procesar_pendientes()
        s = _subida(c)
        assert s.estado == "transcrito" and s.error is None
        assert falso.llamadas == 1
        r = c.get("/entrevista/Maria_Prueba")
        assert r.status_code == 200 and "escuela de palillo" in r.text
        assert "María Prueba" in c.get("/catalogo").text


@requiere_ffmpeg
def test_video_sin_audio_da_error_legible(tmp_path, video_mudo):
    falso = Falso()
    with _cliente(tmp_path, falso) as c:
        _subir(c, video_mudo)
        c.app.state.cola.procesar_pendientes()
        s = _subida(c)
        assert s.estado == "error" and s.error == "El vídeo no tiene audio"
        assert falso.llamadas == 0


@requiere_ffmpeg
def test_no_paga_dos_veces(tmp_path, video_corto):
    falso = Falso()
    with _cliente(tmp_path, falso) as c:
        _subir(c, video_corto)
        cola = c.app.state.cola
        cola.procesar_pendientes()
        c.app.state.almacen.cambiar_estado(_subida(c).id, "subido")
        cola.procesar_pendientes()
        assert falso.llamadas == 1
        assert _subida(c).estado == "transcrito"


@requiere_ffmpeg
def test_json_a_medias_no_se_da_por_bueno(tmp_path, video_corto):
    """Un JSON corrupto en subidas_ruta acaba en «error», sin tirar la cola."""
    falso = Falso()
    with _cliente(tmp_path, falso) as c:
        _subir(c, video_corto)
        (c.app.state.ajustes.subidas_ruta / "video_mapping.json").write_text("{", encoding="utf-8")
        c.app.state.cola.procesar_pendientes()
        s = _subida(c)
        assert s.estado == "error" and s.error.startswith("Error inesperado")


@requiere_ffmpeg
def test_clave_invalida(tmp_path, video_corto):
    falso = Falso(ErrorProceso("La clave de ElevenLabs no es válida"))
    with _cliente(tmp_path, falso) as c:
        _subir(c, video_corto)
        c.app.state.cola.procesar_pendientes()
        s = _subida(c)
        assert s.estado == "error" and s.error == "La clave de ElevenLabs no es válida"


@requiere_ffmpeg
def test_transcripcion_en_disco_sin_registro_se_registra(tmp_path, video_corto):
    """Si el proceso murió tras guardar el JSON y antes de registrar el vídeo, se completa sin pagar."""
    from app.proceso import salida
    from app.jsonatomico import escribir_json
    falso = Falso()
    with _cliente(tmp_path, falso) as c:
        _subir(c, video_corto)
        escribir_json(salida.ruta_transcripcion(c.app.state.ajustes, "Maria_Prueba"), SCRIBE)
        c.app.state.cola.procesar_pendientes()
        assert falso.llamadas == 0
        assert _subida(c).estado == "transcrito"
        assert "María Prueba" in c.get("/catalogo").text
        assert not (c.app.state.ajustes.subidas_ruta / "audio" / "Maria_Prueba.wav").exists()


@requiere_ffmpeg
def test_cola_automatica_procesa_y_para(tmp_path, video_corto):
    falso = Falso()
    with _cliente(tmp_path, falso, cola_automatica=True) as c:
        _subir(c, video_corto)
        limite = time.time() + 10
        while time.time() < limite and _subida(c).estado != "transcrito":
            time.sleep(0.1)
        assert _subida(c).estado == "transcrito"
        hilo = c.app.state.cola._hilo
        assert hilo.is_alive()
    assert not hilo.is_alive()


class _Respuesta:
    def __init__(self, codigo, texto="", datos=None):
        self.status_code = codigo
        self.text = texto
        self._datos = datos

    def json(self):
        return self._datos


def test_transcribir_scribe_peticion(monkeypatch, tmp_path):
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"RIFF")
    vistas = []

    def post(url, **kw):
        vistas.append((url, kw))
        return _Respuesta(200, datos={"text": "hola"})

    monkeypatch.setattr(httpx, "post", post)
    t = scribe.transcribir_scribe("https://ejemplo/stt")
    assert t(wav, "gl", "clave-x") == {"text": "hola"}
    assert t(wav, "es", "clave-x") == {"text": "hola"}
    url, kw = vistas[0]
    assert url == "https://ejemplo/stt"
    assert kw["headers"] == {"xi-api-key": "clave-x"}
    assert kw["data"]["model_id"] == "scribe_v2"
    assert kw["data"]["language_code"] == "glg"
    assert kw["data"]["timestamps_granularity"] == "word"
    assert vistas[1][1]["data"]["language_code"] == "spa"
    assert kw["files"]["file"][0] == "a.wav"

    monkeypatch.setattr(httpx, "post", lambda url, **kw: _Respuesta(401))
    with pytest.raises(ErrorProceso, match="La clave de ElevenLabs no es válida"):
        t(wav, "gl", "mala")
    monkeypatch.setattr(httpx, "post", lambda url, **kw: _Respuesta(500, "x" * 500))
    with pytest.raises(ErrorProceso, match=r"^ElevenLabs respondió 500: x{200}$"):
        t(wav, "gl", "k")
