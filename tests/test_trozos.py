import os
import threading
import time

import pytest

from app import trozos
from tests.conftest import cliente_con_cuenta, entrar, hacer_cliente

CLAVES = {"elevenlabs": "sk_eleven_1234ABCD", "openrouter": "sk-or-v1-abcdWXYZ"}
TROZO = 4096


@pytest.fixture
def c(tmp_path):
    with cliente_con_cuenta(tmp_path, trozo_bytes=TROZO) as cl:
        entrar(cl)
        cl.post("/panel/claves", data=CLAVES)
        yield cl


def _iniciar(c, datos=None, persona="María Prueba", nombre="v.mp4", tamano=10_000, idioma="gl"):
    return c.post("/panel/subidas/iniciar",
                  json={"persona": persona, "idioma": idioma, "nombre": nombre, "tamano": tamano})


def _partir(datos: bytes):
    return [datos[i:i + TROZO] for i in range(0, len(datos), TROZO)]


def _subir_todo(c, datos: bytes, **kw):
    r = _iniciar(c, nombre="entrevista.mp4", tamano=len(datos), **kw)
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    for n, parte in enumerate(_partir(datos)):
        assert c.put(f"/panel/subidas/{token}/trozos/{n}", content=parte).status_code == 200
    return token


def _raiz(c):
    return c.app.state.ajustes.subidas_ruta / "videos"


def _carpetas(c):
    t = _raiz(c) / ".trozos"
    return sorted(t.iterdir()) if t.exists() else []


def test_subir_en_orden_y_terminar(c, video_corto):
    datos = video_corto.read_bytes()
    assert len(datos) > 2 * TROZO
    token = _subir_todo(c, datos)
    r = c.post(f"/panel/subidas/{token}/terminar")
    assert r.status_code == 200, r.text
    assert r.json()["interview_id"] == "u1_Maria_Prueba"
    subidas = c.get("/panel/api/subidas").json()
    assert [s["estado"] for s in subidas] == ["subido"]
    assert (_raiz(c) / "u1_Maria_Prueba.mp4").read_bytes() == datos
    assert _carpetas(c) == []


def test_iniciar_devuelve_tamano_de_trozo(c):
    r = _iniciar(c)
    assert r.status_code == 200 and r.json()["trozo_bytes"] == TROZO and len(r.json()["token"]) == 32


def test_reenviar_trozo_da_el_mismo_fichero(c, video_corto):
    datos = video_corto.read_bytes()
    partes = _partir(datos)
    token = c.post("/panel/subidas/iniciar", json={
        "persona": "Ana", "idioma": "gl", "nombre": "a.mp4", "tamano": len(datos)}).json()["token"]
    for n, p in enumerate(partes):
        c.put(f"/panel/subidas/{token}/trozos/{n}", content=p)
        if n == 1:  # corte de red: el cliente no sabe si llegó y lo manda otra vez
            r = c.put(f"/panel/subidas/{token}/trozos/{n}", content=p)
            assert r.status_code == 200 and r.json()["recibidos"] == (n + 1) * TROZO
    assert c.post(f"/panel/subidas/{token}/terminar").status_code == 200
    assert (_raiz(c) / "u1_Ana.mp4").read_bytes() == datos


def test_trozo_con_hueco(c):
    token = _iniciar(c).json()["token"]
    r = c.put(f"/panel/subidas/{token}/trozos/1", content=b"x" * 10)
    assert r.status_code == 400 and r.json() == {"error": "Falta un trozo anterior"}


def test_trozo_mayor_que_el_maximo(c):
    token = _iniciar(c, tamano=100_000).json()["token"]
    r = c.put(f"/panel/subidas/{token}/trozos/0", content=b"x" * (TROZO + 1))
    assert r.status_code == 400 and "error" in r.json()
    assert trozos.estado(c.app.state.ajustes, token, 1)["recibidos"] == 0


def test_total_mayor_que_el_anunciado(c):
    token = _iniciar(c, tamano=100).json()["token"]
    r = c.put(f"/panel/subidas/{token}/trozos/0", content=b"x" * 101)
    assert r.status_code == 400 and "error" in r.json()
    assert trozos.estado(c.app.state.ajustes, token, 1)["recibidos"] == 0


def test_terminar_incompleto(c):
    token = _iniciar(c, tamano=100).json()["token"]
    c.put(f"/panel/subidas/{token}/trozos/0", content=b"x" * 50)
    r = c.post(f"/panel/subidas/{token}/terminar")
    assert r.status_code == 400 and r.json() == {"error": "La subida está incompleta"}


def test_token_de_otro_usuario_y_token_raro(c, tmp_path):
    token = _iniciar(c).json()["token"]
    c.app.state.almacen.crear_usuario("otra@example.org", "otra-contrasena-larga")
    c.post("/panel/salir")
    c.post("/panel/entrar", data={"email": "otra@example.org", "contrasena": "otra-contrasena-larga"})
    assert c.put(f"/panel/subidas/{token}/trozos/0", content=b"x").status_code == 404
    assert c.post(f"/panel/subidas/{token}/terminar").status_code == 404
    assert c.delete(f"/panel/subidas/{token}").status_code == 404
    assert len(_carpetas(c)) == 1
    for malo in ("..", "%2e%2e", "a" * 31, "a" * 33, "..%2f" + "a" * 28):
        assert c.put(f"/panel/subidas/{malo}/trozos/0", content=b"x").status_code == 404
    assert trozos.estado(c.app.state.ajustes, "../" * 11 + "a", 1) is None


def test_sin_sesion_redirige(c):
    token = _iniciar(c).json()["token"]
    c.post("/panel/salir")
    for r in (c.post("/panel/subidas/iniciar", json={}, follow_redirects=False),
              c.put(f"/panel/subidas/{token}/trozos/0", content=b"x", follow_redirects=False),
              c.post(f"/panel/subidas/{token}/terminar", follow_redirects=False),
              c.delete(f"/panel/subidas/{token}", follow_redirects=False)):
        assert r.status_code == 303 and r.headers["location"] == "/panel/entrar"


def test_cancelar_borra_la_carpeta(c):
    token = _iniciar(c).json()["token"]
    assert len(_carpetas(c)) == 1
    assert c.delete(f"/panel/subidas/{token}").status_code == 200
    assert _carpetas(c) == []


@pytest.mark.parametrize("cuerpo, texto", [
    ({"persona": "Ana", "idioma": "gl", "nombre": "a.avi", "tamano": 10}, "Solo se admiten vídeos MP4, MOV o MKV"),
    ({"persona": "Ana", "idioma": "gl", "nombre": "a.mp4", "tamano": 3 * 1024**3}, "El vídeo pasa de 2 GB"),
    ({"persona": "Ana", "idioma": "gl", "nombre": "a.mp4", "tamano": 0}, "Elige un vídeo"),
    ({"persona": "???", "idioma": "gl", "nombre": "a.mp4", "tamano": 10}, "Escribe el nombre de la persona entrevistada"),
    ({"persona": "Ana", "idioma": "fr", "nombre": "a.mp4", "tamano": 10}, "Elige el idioma de la entrevista"),
])
def test_iniciar_rechaza(c, cuerpo, texto):
    r = c.post("/panel/subidas/iniciar", json=cuerpo)
    assert r.status_code == 400 and r.json() == {"error": texto}
    assert _carpetas(c) == []


def test_iniciar_sin_claves(tmp_path):
    with cliente_con_cuenta(tmp_path) as cl:
        entrar(cl)
        r = _iniciar(cl)
        assert r.status_code == 400
        assert r.json() == {"error": "Guarda antes tus claves de ElevenLabs y OpenRouter"}
        assert not (cl.app.state.ajustes.subidas_ruta / "videos" / ".trozos").exists()


def test_iniciar_sin_espacio(tmp_path):
    with cliente_con_cuenta(tmp_path, min_libre_bytes=10**15) as cl:
        entrar(cl)
        cl.post("/panel/claves", data=CLAVES)
        r = _iniciar(cl)
        assert r.status_code == 400 and r.json() == {"error": "No queda espacio en el servidor"}
        assert not (cl.app.state.ajustes.subidas_ruta / "videos" / ".trozos").exists()


def test_iniciar_persona_repetida_sin_distinguir_mayusculas(c, video_corto):
    token = _subir_todo(c, video_corto.read_bytes(), persona="Ana López")
    assert c.post(f"/panel/subidas/{token}/terminar").status_code == 200
    r = _iniciar(c, persona="ana lopez")
    assert r.status_code == 400 and r.json() == {"error": "Ya existe una entrevista con ese nombre"}
    assert _carpetas(c) == []


def test_mp4_que_no_es_video(c):
    datos = b"%PDF-1.4 " + b"x" * 9000
    token = _subir_todo(c, datos)
    r = c.post(f"/panel/subidas/{token}/terminar")
    assert r.status_code == 400 and r.json() == {"error": "El fichero no es un vídeo"}
    assert _carpetas(c) == []
    assert [p.name for p in _raiz(c).glob("*") if p.name != ".trozos"] == []
    assert c.get("/panel/api/subidas").json() == []


def test_carpetas_viejas_se_borran_al_iniciar(c):
    viejo = _iniciar(c).json()["token"]
    carpeta = _raiz(c) / ".trozos" / viejo
    antes = time.time() - 25 * 3600
    for p in (carpeta / "meta.json", carpeta):
        os.utime(p, (antes, antes))
    nuevo = _iniciar(c, persona="Otra").json()["token"]
    assert [p.name for p in _carpetas(c)] == [nuevo]


def test_limite_del_trozo_en_el_flujo(c):
    ajustes = c.app.state.ajustes
    token = _iniciar(c, tamano=100_000).json()["token"]

    def mucho():
        for _ in range(5):
            yield b"x" * 1500  # 7500 > TROZO, sin que nadie lo haya anunciado

    with pytest.raises(ValueError):
        trozos.anadir_trozo(ajustes, token, 1, 0, mucho())
    assert trozos.estado(ajustes, token, 1)["recibidos"] == 0
    assert (_raiz(c) / ".trozos" / token / "video.parcial").stat().st_size == 0


def test_meta_guarda_el_tamano_de_trozo(c):
    token = _iniciar(c).json()["token"]
    assert trozos.estado(c.app.state.ajustes, token, 1)["trozo"] == TROZO


def test_envios_simultaneos_del_mismo_trozo(c):
    ajustes = c.app.state.ajustes
    origen = bytes(range(256)) * 12  # 3072 bytes, un solo trozo
    token = _iniciar(c, tamano=len(origen)).json()["token"]
    seguir = threading.Event()
    empezado = threading.Event()

    def lento():
        yield origen[:1000]
        empezado.set()
        seguir.wait(5)
        raise ConnectionError("cliente caído")  # la petición vieja muere tarde

    errores = []

    def a():
        try:
            trozos.anadir_trozo(ajustes, token, 1, 0, lento())
        except ConnectionError:
            pass
        except Exception as e:  # pragma: no cover
            errores.append(e)

    def b():
        try:
            trozos.anadir_trozo(ajustes, token, 1, 0, origen)
        except Exception as e:  # pragma: no cover
            errores.append(e)

    ta, tb = threading.Thread(target=a), threading.Thread(target=b)
    ta.start()
    assert empezado.wait(5)
    tb.start()
    time.sleep(0.3)  # B reintenta mientras A sigue vivo
    seguir.set()
    ta.join(5)
    tb.join(5)
    assert errores == []
    assert (_raiz(c) / ".trozos" / token / "video.parcial").read_bytes() == origen
    assert trozos.estado(ajustes, token, 1)["recibidos"] == len(origen)


def test_tras_terminar_el_token_ya_no_toca_el_video(c, video_corto):
    datos = video_corto.read_bytes()
    token = _subir_todo(c, datos)
    assert c.post(f"/panel/subidas/{token}/terminar").status_code == 200
    # PUT tardío o repetido del mismo trozo: el token ya no existe y el vídeo queda intacto.
    assert c.put(f"/panel/subidas/{token}/trozos/0", content=b"x" * 10).status_code == 404
    with pytest.raises(KeyError):
        trozos.anadir_trozo(c.app.state.ajustes, token, 1, 0, b"x")
    assert (_raiz(c) / "u1_Maria_Prueba.mp4").read_bytes() == datos
    assert c.post(f"/panel/subidas/{token}/terminar").status_code == 404
    assert [p.name for p in _raiz(c).glob("*.parcial")] == []


def test_terminar_fallido_no_deja_ficheros(c):
    token = _subir_todo(c, b"%PDF-1.4 " + b"x" * 9000)
    assert c.post(f"/panel/subidas/{token}/terminar").status_code == 400
    assert [p.name for p in _raiz(c).glob("*")] == [".trozos"] and _carpetas(c) == []
