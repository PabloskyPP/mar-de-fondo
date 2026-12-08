import copy
import hashlib
import json

import httpx
import pytest

from app.config import RAIZ, Ajustes
from app.proceso import categorizar
from app.proceso.audio import ErrorProceso
from app.proceso.categorizar import (
    errores_anotacion,
    frases_desde_scribe,
    llamar_openrouter,
    pedir_anotacion,
    resolver,
    segmentador_openrouter,
)
from tests.conftest import EMAIL, Enviar, entrar, requiere_ffmpeg

DATOS = RAIZ / "tests" / "datos" / "segmentacion"
ID = "Pilar_Barrientos_Conde_02_2"
SCRIBE = json.loads((DATOS / "scribe_pilar.json").read_text(encoding="utf-8"))
FRASES_PAQUETE = json.loads((DATOS / f"{ID}_frases.json").read_text(encoding="utf-8"))
FRASES = FRASES_PAQUETE["sentences"]
ANOTACION = json.loads((DATOS / f"{ID}.json").read_text(encoding="utf-8"))
DEMO = RAIZ / "datos" / "demo"
TEMAS_DEMO = json.loads((DEMO / "temas_preparados.json").read_text(encoding="utf-8"))
HISTORIAS_DEMO = json.loads((DEMO / "historias_preparadas.json").read_text(encoding="utf-8"))
DURACION = 447.04


def test_frases_iguales_que_el_paquete():
    frases = frases_desde_scribe(SCRIBE)
    assert len(frases) == 80
    assert frases == FRASES


def test_resolver_reproduce_los_capitulos_de_la_demo():
    temas, historias = resolver(ANOTACION, FRASES, ID, "Pilar Barrientos Conde", "gl")
    demo = [t for t in TEMAS_DEMO if t["interview_id"] == ID]
    clave = lambda t: (t["id"], t["start"], t["end"], t["title"])
    assert [clave(t) for t in temas] == [clave(t) for t in demo]
    assert len(temas) == 9
    assert len(historias) == 4 and historias[0]["id"] == f"{ID}_hist01"
    assert temas[0]["story_ids"] == demo[0]["story_ids"]


def test_resolver_mismo_formato_que_la_demo():
    temas, historias = resolver(ANOTACION, FRASES, ID, "Pilar Barrientos Conde", "gl")
    demo_t = [t for t in TEMAS_DEMO if t["interview_id"] == ID]
    demo_h = [h for h in HISTORIAS_DEMO if h["interview_id"] == ID]
    for t, d in zip(temas, demo_t):
        for k in ("record_type", "speaker", "language", "summary", "transcript_text", "duration_secs",
                  "from_sentence", "to_sentence", "entities", "story_ids", "quality_flags",
                  "transcription_notes", "source_json"):
            assert t[k] == d[k], (t["id"], k)
    for h, d in zip(historias, demo_h):
        for k in ("id", "record_type", "speaker", "language", "title", "summary", "themes", "people",
                  "places", "approx_date", "confidence", "sources", "related_topic_ids",
                  "quality_flags", "transcription_notes", "source_json"):
            assert h[k] == d[k], (h["id"], k)


def test_anotacion_valida_pasa_a_la_primera():
    llamadas = []

    def llamar(msgs):
        llamadas.append(msgs)
        return json.dumps(ANOTACION)

    assert pedir_anotacion(FRASES, ID, DURACION, llamar) == ANOTACION
    assert len(llamadas) == 1
    assert llamadas[0][0]["role"] == "system"
    assert llamadas[0][1]["role"] == "user" and f"interview_id: {ID}" in llamadas[0][1]["content"]
    assert errores_anotacion(ANOTACION, FRASES) == []


def _mala():
    mala = copy.deepcopy(ANOTACION)
    mala["segments"][0]["to"] = 999
    return mala


def test_anotacion_mala_reintenta_una_vez_y_luego_error():
    llamadas = []

    def llamar(msgs):
        llamadas.append(copy.deepcopy(msgs))
        return json.dumps(_mala())

    with pytest.raises(ErrorProceso, match="^El modelo devolvió capítulos no válidos"):
        pedir_anotacion(FRASES, ID, DURACION, llamar)
    assert len(llamadas) == 2
    ultimo = llamadas[1][-1]
    assert ultimo["role"] == "user" and "Tu respuesta no pasa la validación automática" in ultimo["content"]
    assert llamadas[1][-2]["role"] == "assistant"


def test_anotacion_mala_y_luego_buena():
    respuestas = [json.dumps(_mala()), json.dumps(ANOTACION)]
    llamadas = []

    def llamar(msgs):
        llamadas.append(msgs)
        return respuestas.pop(0)

    assert pedir_anotacion(FRASES, ID, DURACION, llamar) == ANOTACION
    assert len(llamadas) == 2


def test_json_roto_tambien_se_reintenta():
    respuestas = ["esto no es json", json.dumps(ANOTACION)]
    assert pedir_anotacion(FRASES, ID, DURACION, lambda m: respuestas.pop(0)) == ANOTACION


def test_anotacion_con_nulls_se_limpia():
    con_nulls = copy.deepcopy(ANOTACION)
    for h in con_nulls["stories"]:
        h["confidence"] = None
    for e in con_nulls["entities"]:
        e["note"] = None
    r = pedir_anotacion(FRASES, ID, DURACION, lambda m: json.dumps(con_nulls))
    assert all("confidence" not in h for h in r["stories"])
    assert all("note" not in e for e in r["entities"])


def test_errores_de_cobertura_y_solape():
    a = copy.deepcopy(ANOTACION)
    a["segments"][1]["from"] += 1
    errs = errores_anotacion(a, FRASES)
    assert any("hueco/solape" in e for e in errs)


class _Resp:
    def __init__(self, codigo, datos=None, texto=""):
        self.status_code, self._d, self.text = codigo, datos, texto

    def json(self):
        return self._d


def test_llamar_openrouter_peticion(monkeypatch):
    vistas = []

    def post(url, **kw):
        vistas.append((url, kw))
        return _Resp(200, {"choices": [{"message": {"content": "{}"}, "finish_reason": "stop"}]})

    monkeypatch.setattr(httpx, "post", post)
    esquema = {"type": "object"}
    llamar = llamar_openrouter("https://eu.ejemplo/api/v1", "m/modelo", "sk-or-x", esquema)
    assert llamar([{"role": "user", "content": "hola"}]) == "{}"
    url, kw = vistas[0]
    assert url.endswith("/chat/completions") and url.startswith("https://eu.ejemplo/api/v1")
    assert kw["headers"]["Authorization"] == "Bearer sk-or-x"
    assert kw["timeout"] == 600
    cuerpo = kw["json"]
    assert cuerpo["model"] == "m/modelo" and cuerpo["max_tokens"] == 32000
    assert cuerpo["provider"] == {"data_collection": "deny", "zdr": True}
    assert cuerpo["response_format"] == {"type": "json_schema", "json_schema": {
        "name": "anotaciones", "strict": True, "schema": esquema}}
    assert cuerpo["messages"] == [{"role": "user", "content": "hola"}]

    monkeypatch.setattr(httpx, "post", lambda url, **kw: _Resp(401))
    with pytest.raises(ErrorProceso, match="La clave de OpenRouter no es válida"):
        llamar([])
    monkeypatch.setattr(httpx, "post", lambda url, **kw: _Resp(402))
    with pytest.raises(ErrorProceso, match="La cuenta de OpenRouter no tiene saldo"):
        llamar([])
    monkeypatch.setattr(httpx, "post", lambda url, **kw: _Resp(
        200, {"choices": [{"message": {"content": "{"}, "finish_reason": "length"}]}))
    with pytest.raises(ErrorProceso, match="La respuesta del modelo se cortó"):
        llamar([])
    monkeypatch.setattr(httpx, "post", lambda url, **kw: _Resp(429))
    with pytest.raises(ErrorProceso, match=r"^OpenRouter: demasiadas peticiones o sin cuota; espera un rato$"):
        llamar([])
    monkeypatch.setattr(httpx, "post", lambda url, **kw: _Resp(400, texto="mal"))
    with pytest.raises(ErrorProceso, match=r"^OpenRouter rechazó la petición; avisa al equipo técnico$"):
        llamar([])
    monkeypatch.setattr(httpx, "post", lambda url, **kw: _Resp(500, texto="x" * 500))
    with pytest.raises(ErrorProceso, match=r"^OpenRouter no está disponible ahora; inténtalo más tarde$"):
        llamar([])
    monkeypatch.setattr(httpx, "post", lambda url, **kw: _Resp(
        200, {"choices": [{"message": {"content": None}, "finish_reason": "stop"}]}))
    with pytest.raises(ErrorProceso, match="^El modelo no devolvió texto$"):
        llamar([])

    def caido(url, **kw):
        raise httpx.ConnectError("sin red")

    monkeypatch.setattr(httpx, "post", caido)
    with pytest.raises(ErrorProceso, match=r"^OpenRouter no está disponible ahora; inténtalo más tarde$"):
        llamar([])


# --- Integración con la cola --------------------------------------------------

class _Modelo:
    def __init__(self, respuesta):
        self.respuesta, self.llamadas, self.claves = respuesta, 0, []

    def factory(self, clave):
        self.claves.append(clave)

        def llamar(msgs):
            self.llamadas += 1
            return json.dumps(self.respuesta)

        return llamar


def _cliente(tmp_path, modelo):
    from fastapi.testclient import TestClient
    from app.main import crear_app
    ajustes = Ajustes(_env_file=None, subidas_dir=tmp_path / "subidas", secreto="s", min_libre_bytes=0,
                      buscador="off", cola_automatica=False)
    app = crear_app(ajustes, transcriptor=lambda wav, idioma, clave: SCRIBE,
                    segmentador=segmentador_openrouter(ajustes, llamar_factory=modelo.factory),
                    enviar_vectores=Enviar())
    c = TestClient(app)
    c.app.state.almacen.crear_usuario(EMAIL, "contrasena-larga")
    return c


def _subir(c, ruta, persona="María Prueba"):
    entrar(c)
    c.post("/panel/claves", data={"elevenlabs": "sk_eleven_1234ABCD", "openrouter": "sk-or-v1-abcdWXYZ"})
    with open(ruta, "rb") as f:
        r = c.post("/panel/subir", data={"persona": persona, "idioma": "gl"},
                   files={"video": (ruta.name, f, "video/mp4")}, follow_redirects=False)
    assert r.status_code == 303, r.text


def _subida(c):
    return next(s for s in c.app.state.almacen.subidas_de(1) if s.interview_id == "u1_Maria_Prueba")


@requiere_ffmpeg
def test_subida_llega_a_categorizado(tmp_path, video_corto):
    sha = lambda: hashlib.sha256((DEMO / "temas_preparados.json").read_bytes()).hexdigest()
    antes = sha()
    modelo = _Modelo(ANOTACION)
    with _cliente(tmp_path, modelo) as c:
        _subir(c, video_corto)
        c.app.state.cola.procesar_pendientes()
        s = _subida(c)
        assert s.estado == "categorizado" and s.error is None
        assert modelo.claves == ["sk-or-v1-abcdWXYZ"] and modelo.llamadas == 1
        # Lo que escribe en disco es lo mismo que guarda en la base de datos
        raiz0 = c.app.state.ajustes.subidas_ruta
        en_disco = [t for t in json.loads((raiz0 / "temas.json").read_text()) if t["interview_id"] == "u1_Maria_Prueba"]
        bd = c.app.state.almacen.capitulos(s.id)
        assert [(x["id"], x["titulo"], x["inicio"], x["fin"]) for x in bd] == \
            [(t["id"], t["title"], t["start"], t["end"]) for t in sorted(en_disco, key=lambda t: t["start"])]
        assert len(bd) == 9
        r = c.get("/entrevista/u1_Maria_Prueba")
        assert r.status_code == 200 and "A escola de palillo da Falaxe" in r.text
        raiz = c.app.state.ajustes.subidas_ruta
        assert (raiz / "segmentacion" / "u1_Maria_Prueba.anotacion.json").exists()
        assert len(json.loads((raiz / "segmentacion" / "u1_Maria_Prueba_frases.json").read_text())["sentences"]) == 80
        prov = json.loads((raiz / "manifest_corpus.json").read_text())["input_provenance"]["u1_Maria_Prueba"]
        assert prov["prompt_version"] == "segmentacion-api-v1-gl" and prov["processor_version"] == "panel-1.0"
        assert prov["model"] == "anthropic/claude-sonnet-5.5" and prov["language"] == "gl"
        assert prov["audio_duration_secs"] == DURACION and prov["source_file"] == "u1_Maria_Prueba.json"
        # Volver a procesar no vuelve a llamar al modelo
        c.app.state.almacen.cambiar_estado(s.id, "transcrito")
        c.app.state.cola.procesar(_subida(c))
        assert modelo.llamadas == 1 and _subida(c).estado == "categorizado"
    assert sha() == antes


@requiere_ffmpeg
def test_anotacion_invalida_deja_error_y_no_escribe_capitulos(tmp_path, video_corto):
    modelo = _Modelo(_mala())
    with _cliente(tmp_path, modelo) as c:
        _subir(c, video_corto)
        c.app.state.cola.procesar_pendientes()
        s = _subida(c)
        assert s.estado == "error" and s.error.startswith("El modelo devolvió capítulos no válidos")
        assert modelo.llamadas == 2
        raiz = c.app.state.ajustes.subidas_ruta
        assert not (raiz / "temas.json").exists()
        assert not (raiz / "segmentacion" / "u1_Maria_Prueba.anotacion.json").exists()


@requiere_ffmpeg
def test_demo_falsa_no_llama_a_openrouter(tmp_path, video_corto, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import crear_app

    def prohibido(*a, **kw):
        raise AssertionError("la demo local no debe tocar la red")

    monkeypatch.setattr(httpx, "post", prohibido)
    ajustes = Ajustes(_env_file=None, subidas_dir=tmp_path / "subidas", secreto="s", min_libre_bytes=0,
                      buscador="off", cola_automatica=False, transcriptor="falso")
    with TestClient(crear_app(ajustes)) as c:
        c.app.state.almacen.crear_usuario(EMAIL, "contrasena-larga")
        _subir(c, video_corto)
        c.app.state.cola.procesar_pendientes()
        assert _subida(c).estado == "categorizado"
        assert "A escola de palillo da Falaxe" in c.get("/entrevista/u1_Maria_Prueba").text


@requiere_ffmpeg
def test_clave_mala_da_error_y_reintentar_no_vuelve_a_transcribir(tmp_path, video_corto):
    from fastapi.testclient import TestClient
    from app.main import crear_app

    llamadas = {"scribe": 0}

    def transcriptor(wav, idioma, clave):
        llamadas["scribe"] += 1
        return SCRIBE

    def factory_mala(clave):
        def llamar(msgs):
            raise ErrorProceso("La clave de OpenRouter no es válida")
        return llamar

    def app_con(factory):
        ajustes = Ajustes(_env_file=None, subidas_dir=tmp_path / "subidas", secreto="s",
                          min_libre_bytes=0, buscador="off", cola_automatica=False)
        return TestClient(crear_app(ajustes, transcriptor=transcriptor,
                                    segmentador=segmentador_openrouter(ajustes, llamar_factory=factory),
                                    enviar_vectores=Enviar()))

    with app_con(factory_mala) as c:
        c.app.state.almacen.crear_usuario(EMAIL, "contrasena-larga")
        _subir(c, video_corto)
        c.app.state.cola.procesar_pendientes()
        s = _subida(c)
        assert s.estado == "error" and s.error == "La clave de OpenRouter no es válida"
        assert c.post(f"/panel/subidas/{s.id}/reintentar", follow_redirects=False).status_code == 303
    modelo = _Modelo(ANOTACION)
    with app_con(modelo.factory) as c2:
        c2.app.state.cola.procesar_pendientes()
        assert _subida(c2).estado == "categorizado" and _subida(c2).error is None
    assert llamadas["scribe"] == 1 and modelo.llamadas == 1


@requiere_ffmpeg
def test_anotacion_a_medias_no_vale(tmp_path, video_corto):
    modelo = _Modelo(ANOTACION)
    with _cliente(tmp_path, modelo) as c:
        _subir(c, video_corto)
        carpeta = c.app.state.ajustes.subidas_ruta / "segmentacion"
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / "u1_Maria_Prueba.anotacion.json").write_text("{", encoding="utf-8")
        c.app.state.cola.procesar_pendientes()
        assert _subida(c).estado == "categorizado" and modelo.llamadas == 1


def test_segmentador_devuelve_temas_e_historias_que_escribe(tmp_path):
    ajustes = Ajustes(_env_file=None, subidas_dir=tmp_path / "subidas", secreto="s", min_libre_bytes=0,
                      buscador="off", cola_automatica=False)
    from types import SimpleNamespace
    subida = SimpleNamespace(interview_id="u1_Maria_Prueba", persona="María Prueba")
    texto = json.dumps(ANOTACION)
    segmentar = segmentador_openrouter(ajustes, llamar_factory=lambda clave: lambda msgs: texto)
    temas, historias = segmentar(SCRIBE, subida, "k")
    raiz = ajustes.subidas_ruta
    assert temas == json.loads((raiz / "temas.json").read_text(encoding="utf-8"))
    assert historias == json.loads((raiz / "historias.json").read_text(encoding="utf-8"))
    assert len(temas) == 9 and len(historias) == 4
    # Con la anotación ya en disco (reanudación) devuelve lo mismo
    temas2, historias2 = segmentar(SCRIBE, subida, "k")
    assert (temas2, historias2) == (temas, historias)
