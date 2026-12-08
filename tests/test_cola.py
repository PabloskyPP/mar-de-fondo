import json
import time

import httpx
import pytest

from app.config import RAIZ
from app.proceso import scribe
from app.proceso.audio import ErrorProceso
from tests.conftest import EMAIL, Enviar, entrar, requiere_ffmpeg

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


def _cliente(tmp_path, transcriptor, segmentador=None, enviar_vectores=None, **kw):
    if enviar_vectores is None:
        enviar_vectores = Enviar()  # las pruebas nunca llaman a OpenRouter de verdad
    kw.setdefault("subidas_dir", tmp_path / "subidas")
    kw.setdefault("secreto", "s")
    kw.setdefault("min_libre_bytes", 0)
    kw.setdefault("buscador", "off")
    kw.setdefault("cola_automatica", False)
    from app.config import Ajustes
    from app.main import crear_app
    from fastapi.testclient import TestClient
    c = TestClient(crear_app(Ajustes(_env_file=None, **kw), transcriptor=transcriptor, segmentador=segmentador,
                              enviar_vectores=enviar_vectores))
    if c.app.state.almacen.usuario(1) is None:  # al «reiniciar» sobre la misma carpeta ya existe
        c.app.state.almacen.crear_usuario(EMAIL, "contrasena-larga")
    return c


def _subir(c, ruta, persona="María Prueba"):
    entrar(c)
    c.post("/panel/claves", data=CLAVES)
    with open(ruta, "rb") as f:
        r = c.post("/panel/subir", data={"persona": persona, "idioma": "gl"},
                   files={"video": (ruta.name, f, "video/mp4")}, follow_redirects=False)
    assert r.status_code == 303, r.text


def _subida(c, interview_id="u1_Maria_Prueba"):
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
        r = c.get("/entrevista/u1_Maria_Prueba")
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
        escribir_json(salida.ruta_transcripcion(c.app.state.ajustes, "u1_Maria_Prueba"), SCRIBE)
        c.app.state.cola.procesar_pendientes()
        assert falso.llamadas == 0
        assert _subida(c).estado == "transcrito"
        assert "María Prueba" in c.get("/catalogo").text
        assert not (c.app.state.ajustes.subidas_ruta / "audio" / "u1_Maria_Prueba.wav").exists()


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
    monkeypatch.setattr(httpx, "post", lambda url, **kw: _Respuesta(429))
    with pytest.raises(ErrorProceso, match=r"^ElevenLabs: demasiadas peticiones o sin cuota; espera un rato$"):
        t(wav, "gl", "k")
    monkeypatch.setattr(httpx, "post", lambda url, **kw: _Respuesta(400, "mal"))
    with pytest.raises(ErrorProceso, match=r"^ElevenLabs rechazó la petición; avisa al equipo técnico$"):
        t(wav, "gl", "k")
    monkeypatch.setattr(httpx, "post", lambda url, **kw: _Respuesta(500, "x" * 500))
    with pytest.raises(ErrorProceso, match=r"^ElevenLabs no está disponible ahora; inténtalo más tarde$"):
        t(wav, "gl", "k")

    def caido(url, **kw):
        raise httpx.ConnectError("sin red")

    monkeypatch.setattr(httpx, "post", caido)
    with pytest.raises(ErrorProceso, match=r"^ElevenLabs no está disponible ahora; inténtalo más tarde$"):
        t(wav, "gl", "k")


# --- Reinicios y reintentar ---------------------------------------------------

class _Segmentador:
    def __init__(self, error=None):
        self.llamadas, self.error = 0, error

    def __call__(self, scribe, subida, clave):
        self.llamadas += 1
        if self.error:
            raise self.error
        return [], []


@requiere_ffmpeg
def test_reinicio_a_mitad_sigue_sin_pagar(tmp_path, video_corto):
    falso = Falso()
    with _cliente(tmp_path, falso, _Segmentador(RuntimeError("x"))) as c:
        _subir(c, video_corto)
        c.app.state.cola.procesar_pendientes()
        s = _subida(c)
        assert s.estado == "error" and s.error == "Error inesperado: RuntimeError"
        entrar(c)
        r = c.post(f"/panel/subidas/{s.id}/reintentar", follow_redirects=False)
        assert r.status_code == 303
        assert _subida(c).estado == "subido" and _subida(c).error is None
    # «Reinicio»: otra app sobre la misma carpeta
    bueno = _Segmentador()
    with _cliente(tmp_path, falso, bueno) as c2:
        c2.app.state.cola.procesar_pendientes()
        assert _subida(c2).estado == "categorizado"
    assert falso.llamadas == 1 and bueno.llamadas == 1


@requiere_ffmpeg
def test_estado_intermedio_se_retoma_al_arrancar(tmp_path, video_corto):
    falso = Falso()
    with _cliente(tmp_path, falso) as c:
        _subir(c, video_corto)
        s = _subida(c)
        raiz = c.app.state.ajustes.subidas_ruta
        (raiz / "audio").mkdir(parents=True, exist_ok=True)
        import subprocess
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raiz / "videos" / s.video),
                        str(raiz / "audio" / "u1_Maria_Prueba.wav")], check=True)
        c.app.state.almacen.cambiar_estado(s.id, "audio")
    with _cliente(tmp_path, falso) as c2:
        c2.app.state.cola.procesar_pendientes()
        assert _subida(c2).estado == "transcrito"
        assert falso.llamadas == 1


@requiere_ffmpeg
def test_reintentar_solo_el_dueno_y_solo_en_error(tmp_path, video_corto):
    falso = Falso(ErrorProceso("La clave de ElevenLabs no es válida"))
    with _cliente(tmp_path, falso) as c:
        _subir(c, video_corto)
        s = _subida(c)
        url = f"/panel/subidas/{s.id}/reintentar"
        # sin error todavía -> 400
        assert c.post(url, follow_redirects=False).status_code == 400
        c.app.state.cola.procesar_pendientes()
        assert _subida(c).estado == "error"
        # otro usuario -> 404 y no cambia nada
        c.app.state.almacen.crear_usuario("otra@example.org", "otra-contrasena-larga")
        c.post("/panel/salir")
        c.post("/panel/entrar", data={"email": "otra@example.org", "contrasena": "otra-contrasena-larga"})
        assert c.post(url, follow_redirects=False).status_code == 404
        assert _subida(c).estado == "error"
        # sin sesión -> a entrar
        c.post("/panel/salir")
        assert c.post(url, follow_redirects=False).headers["location"] == "/panel/entrar"
        assert c.post("/panel/subidas/999/reintentar", follow_redirects=False).status_code in (303, 404)
        # el dueño, sí
        entrar(c)
        assert c.post("/panel/subidas/999/reintentar", follow_redirects=False).status_code == 404
        assert c.post(url, follow_redirects=False).status_code == 303
        assert _subida(c).estado == "subido"
        # el botón sale en el JSON de las subidas con error
        assert c.get("/panel/api/subidas").json()[0]["puede_reintentar"] is False


@requiere_ffmpeg
def test_panel_muestra_motivo_y_boton_reintentar(tmp_path, video_corto):
    falso = Falso(ErrorProceso("La clave de ElevenLabs no es válida"))
    with _cliente(tmp_path, falso) as c:
        _subir(c, video_corto)
        c.app.state.cola.procesar_pendientes()
        s = _subida(c)
        html = c.get("/panel").text
        assert "La clave de ElevenLabs no es válida" in html
        assert f'action="/panel/subidas/{s.id}/reintentar"' in html and "Reintentar" in html
        assert c.get("/panel/api/subidas").json()[0]["puede_reintentar"] is True


@requiere_ffmpeg
def test_transcripcion_a_medias_no_vale(tmp_path, video_corto):
    from app.proceso import salida
    falso = Falso()
    with _cliente(tmp_path, falso) as c:
        _subir(c, video_corto)
        ruta = salida.ruta_transcripcion(c.app.state.ajustes, "u1_Maria_Prueba")
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text("{", encoding="utf-8")
        c.app.state.cola.procesar_pendientes()
        assert falso.llamadas == 1
        assert _subida(c).estado == "transcrito"
        assert json.loads(ruta.read_text(encoding="utf-8")) == SCRIBE


@requiere_ffmpeg
def test_estado_audio_durante_extraccion_y_transcripcion(tmp_path, video_corto, monkeypatch):
    vistos = []
    from app.proceso import cola as modulo
    original = modulo.extraer_audio

    def extraer(video, wav):
        vistos.append(("extraer", _subida(c).estado))
        original(video, wav)

    class Espia(Falso):
        def __call__(self, wav, idioma, clave):
            vistos.append(("scribe", _subida(c).estado))
            return super().__call__(wav, idioma, clave)

    monkeypatch.setattr(modulo, "extraer_audio", extraer)
    with _cliente(tmp_path, Espia()) as c:
        _subir(c, video_corto)
        c.app.state.cola.procesar_pendientes()
    assert vistos == [("extraer", "audio"), ("scribe", "audio")]


@requiere_ffmpeg
def test_respuesta_de_scribe_sin_palabras_da_error_y_no_se_guarda(tmp_path, video_corto):
    for n, mala in enumerate(({"text": "hola"}, {"words": "no"}, ["words"], None)):
        sub = tmp_path / str(n)

        class Mala(Falso):
            def __call__(self, wav, idioma, clave, mala=mala):
                self.llamadas += 1
                return mala

        with _cliente(sub, Mala()) as c:
            _subir(c, video_corto)
            c.app.state.cola.procesar_pendientes()
            s = _subida(c)
            assert s.estado == "error"
            assert s.error == "ElevenLabs devolvió una respuesta sin palabras"
            assert not list((c.app.state.ajustes.subidas_ruta).rglob("u1_Maria_Prueba*.json"))


# --- Transcripción y capítulos en la base de datos -----------------------------

class _SegmentadorConTema:
    def __call__(self, scribe, subida, clave):
        tema = {"id": f"{subida.interview_id}_seg01", "title": "Un tema", "summary": "Resumen",
                "start": 0.0, "end": 5.0, "transcript_text": "texto"}
        return [tema], [{"id": f"{subida.interview_id}_hist01", "title": "H", "summary": "S"}]


@requiere_ffmpeg
def test_categorizada_queda_en_la_base_de_datos(tmp_path, video_corto):
    with _cliente(tmp_path, Falso(), _SegmentadorConTema()) as c:
        _subir(c, video_corto)
        c.app.state.cola.procesar_pendientes()
        s = _subida(c)
        assert s.estado == "categorizado"
        t = c.app.state.almacen.transcripcion(s.id)
        assert t["frases"] and t["idioma"] == SCRIBE.get("language_code")
        assert [x["titulo"] for x in c.app.state.almacen.capitulos(s.id)] == ["Un tema"]


@requiere_ffmpeg
def test_reanudada_con_transcripcion_en_disco_queda_en_la_base(tmp_path, video_corto):
    class Prohibido:
        def __call__(self, wav, idioma, clave):
            raise AssertionError("no debe pagar a Scribe")

    with _cliente(tmp_path, Falso()) as c:
        _subir(c, video_corto)
        c.app.state.cola.procesar_pendientes()
        s = _subida(c)
        assert c.app.state.almacen.transcripcion(s.id)["frases"]
    # Misma carpeta, base de datos sin la transcripción (p. ej. subida anterior a esta función)
    import sqlite3
    with sqlite3.connect(c.app.state.almacen.ruta_db) as con:
        con.execute("DELETE FROM frases")
        con.execute("DELETE FROM transcripciones")
        con.execute("UPDATE subidas SET estado = 'subido'")
    with _cliente(tmp_path, Prohibido()) as c2:
        c2.app.state.cola.procesar_pendientes()
        assert c2.app.state.almacen.transcripcion(s.id)["frases"]


# --- Vectores e índice de búsqueda ----------------------------------------------------

class _Prohibido:
    def __call__(self, url, **kw):
        raise AssertionError("no debe pagar otra vez a OpenRouter")


@requiere_ffmpeg
def test_categorizada_tiene_vectores_e_indice(tmp_path, video_corto):
    import faiss
    avisos = []
    env = Enviar()
    with _cliente(tmp_path, Falso(), _SegmentadorConTema(), env) as c:
        c.app.state.cola.al_indexar = lambda: avisos.append(1)
        _subir(c, video_corto)
        c.app.state.cola.procesar_pendientes()
        s = _subida(c)
        assert s.estado == "categorizado" and s.error is None
        vectores = c.app.state.almacen.vectores()
        assert sorted((i, t) for i, t, _ in vectores) == [
            ("u1_Maria_Prueba_hist01", "historia"), ("u1_Maria_Prueba_seg01", "tema")]
        carpeta = c.app.state.ajustes.subidas_ruta / "indice" / "u1"
        assert faiss.read_index(str(carpeta / "temas.faiss")).ntotal == 1
        assert faiss.read_index(str(carpeta / "historias.faiss")).ntotal == 1
        assert avisos == [1]
        textos = [t for _, kw in env.llamadas for t in kw["json"]["input"]]
        assert textos == ["Un tema\n\nResumen\n\ntexto", "H\n\nS"]
        assert env.llamadas[0][1]["headers"]["Authorization"] == "Bearer " + CLAVES["openrouter"]


@requiere_ffmpeg
def test_reanudar_con_vectores_no_vuelve_a_pagar_pero_reconstruye(tmp_path, video_corto):
    import faiss
    with _cliente(tmp_path, Falso(), _SegmentadorConTema()) as c:
        _subir(c, video_corto)
        c.app.state.cola.procesar_pendientes()
        s = _subida(c)
        ruta = c.app.state.ajustes.subidas_ruta / "indice" / "u1" / "temas.faiss"
        ruta.unlink()
        c.app.state.almacen.cambiar_estado(s.id, "subido")
    with _cliente(tmp_path, Falso(), _SegmentadorConTema(), _Prohibido()) as c2:
        c2.app.state.cola.procesar_pendientes()
        assert _subida(c2).estado == "categorizado"
        assert faiss.read_index(str(ruta)).ntotal == 1


@requiere_ffmpeg
def test_sin_saldo_da_error_y_reintentar_lo_completa(tmp_path, video_corto):
    sin_saldo = Enviar(codigo=402)
    with _cliente(tmp_path, Falso(), _SegmentadorConTema(), sin_saldo) as c:
        _subir(c, video_corto)
        c.app.state.cola.procesar_pendientes()
        s = _subida(c)
        assert s.estado == "error" and s.error == "La cuenta de OpenRouter no tiene saldo"
        assert c.app.state.almacen.vectores() == []
    with _cliente(tmp_path, Falso(), _SegmentadorConTema(), Enviar()) as c2:
        entrar(c2)
        assert c2.post(f"/panel/subidas/{s.id}/reintentar", follow_redirects=False).status_code == 303
        c2.app.state.cola.procesar_pendientes()
        assert _subida(c2).estado == "categorizado"
        assert len(c2.app.state.almacen.vectores()) == 2


@requiere_ffmpeg
def test_vectores_de_otros_ids_se_piden_de_nuevo(tmp_path, video_corto):
    with _cliente(tmp_path, Falso(), _SegmentadorConTema()) as c:
        _subir(c, video_corto)
        s = _subida(c)
        a = c.app.state.almacen
        a.guardar_vectores(s.id, [("Viejo_seg01", "tema", b"\0" * 4096)], "m")   # de capítulos anteriores
        c.app.state.cola.procesar_pendientes()
        assert _subida(c).estado == "categorizado"
        assert a.ids_vectores(s.id) == {"u1_Maria_Prueba_seg01", "u1_Maria_Prueba_hist01"}
