import pytest

from tests.conftest import cliente_con_cuenta, entrar, hacer_cliente, requiere_ffmpeg

EMAIL_X = "agus@example.org"
CLAVES = {"elevenlabs": "sk_eleven_1234ABCD", "openrouter": "sk-or-v1-abcdWXYZ"}


def _subir(c, ruta, persona="María Prueba", idioma="gl", nombre=None):
    with open(ruta, "rb") as f:
        return c.post(
            "/panel/subir",
            data={"persona": persona, "idioma": idioma},
            files={"video": (nombre or ruta.name, f, "video/mp4")},
            follow_redirects=False,
        )


def _ficheros_videos(c):
    carpeta = c.app.state.ajustes.subidas_ruta / "videos"
    return sorted(p.name for p in carpeta.glob("*")) if carpeta.exists() else []


def test_panel_sin_sesion_redirige(cliente_panel):
    r = cliente_panel.get("/panel", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/panel/entrar"
    assert cliente_panel.post("/panel/subir", follow_redirects=False).status_code == 303
    assert cliente_panel.get("/panel/api/subidas", follow_redirects=False).status_code == 303


def test_entrar_con_contrasena_mala(cliente_panel):
    r = cliente_panel.post("/panel/entrar", data={"email": "agus@example.org", "contrasena": "no"})
    assert r.status_code == 200 and "Email o contraseña incorrectos" in r.text


def test_entrar_y_salir(cliente_panel):
    entrar(cliente_panel)
    assert cliente_panel.get("/panel").status_code == 200
    r = cliente_panel.post("/panel/salir", follow_redirects=False)
    assert r.status_code == 303
    assert cliente_panel.get("/panel", follow_redirects=False).status_code == 303


@pytest.mark.parametrize("segura", [True, False])
def test_cookie_de_sesion_segura_configurable(tmp_path, segura):
    with cliente_con_cuenta(tmp_path, cookie_segura=segura) as c:
        r = c.post("/panel/entrar", data={"email": "agus@example.org", "contrasena": "contrasena-larga"},
                   follow_redirects=False)
        cookie = r.headers["set-cookie"]
        assert ("secure" in cookie.lower().split("; ")) is segura


def test_claves_se_ven_enmascaradas(cliente_panel):
    entrar(cliente_panel)
    cliente_panel.post("/panel/claves", data=CLAVES)
    for ruta in ("/panel", "/panel/claves", "/panel/api/subidas"):
        html = cliente_panel.get(ruta).text
        assert "sk_eleven_1234ABCD" not in html and "sk-or-v1-abcdWXYZ" not in html
    assert "…ABCD" in cliente_panel.get("/panel/claves").text


def test_sin_claves_no_deja_subir(cliente_panel, video_corto):
    entrar(cliente_panel)
    r = _subir(cliente_panel, video_corto)
    assert r.status_code == 400
    assert "Guarda antes tus claves de ElevenLabs y OpenRouter" in r.text
    assert _ficheros_videos(cliente_panel) == []


@requiere_ffmpeg
def test_subir_video_aparece_como_subido(cliente_panel, video_corto):
    entrar(cliente_panel)
    cliente_panel.post("/panel/claves", data=CLAVES)
    r = _subir(cliente_panel, video_corto)
    assert r.status_code == 303 and r.headers["location"] == "/panel"
    datos = cliente_panel.get("/panel/api/subidas").json()
    assert len(datos) == 1
    assert datos[0]["interview_id"] == "p1_Maria_Prueba"
    assert datos[0]["estado"] == "subido" and datos[0]["estado_texto"] == "Subido, en cola"
    assert "Maria Prueba" not in str(datos[0]["id"])
    assert _ficheros_videos(cliente_panel) == ["p1_Maria_Prueba.mp4"]
    assert "Subido, en cola" in cliente_panel.get("/panel").text


@requiere_ffmpeg
def test_subir_avisa_a_la_cola(cliente_panel, video_corto):
    class Cola:
        avisos = 0

        def avisar(self):
            Cola.avisos += 1

        def parar(self):
            pass

    cliente_panel.app.state.cola = Cola()
    entrar(cliente_panel)
    cliente_panel.post("/panel/claves", data=CLAVES)
    assert _subir(cliente_panel, video_corto).status_code == 303
    assert Cola.avisos == 1


def _filas(c):
    return c.app.state.almacen.subidas_de(1)


@requiere_ffmpeg
def test_rechazos(cliente_panel, video_corto, tmp_path):
    entrar(cliente_panel)
    cliente_panel.post("/panel/claves", data=CLAVES)

    def rechaza(mensaje, **kw):
        antes = len(_filas(cliente_panel))
        r = _subir(cliente_panel, kw.pop("ruta", video_corto), **kw)
        assert r.status_code == 400, r.text
        assert mensaje in r.text
        assert len(_filas(cliente_panel)) == antes
        return r

    rechaza("Solo se admiten vídeos MP4, MOV o MKV", nombre="entrevista.avi")
    assert _ficheros_videos(cliente_panel) == []

    falso = tmp_path / "falso.mp4"
    falso.write_text("esto no es un vídeo, es texto")
    rechaza("El fichero no es un vídeo", ruta=falso)
    assert _ficheros_videos(cliente_panel) == []

    rechaza("Escribe el nombre de la persona entrevistada", persona="???")

    assert _subir(cliente_panel, video_corto).status_code == 303
    assert _ficheros_videos(cliente_panel) == ["p1_Maria_Prueba.mp4"]
    rechaza("Ya existe una entrevista con ese nombre")
    assert _ficheros_videos(cliente_panel) == ["p1_Maria_Prueba.mp4"]


@requiere_ffmpeg
def test_rechazo_por_tamano(tmp_path, video_corto):
    with cliente_con_cuenta(tmp_path, max_subida_bytes=1000) as c:
        entrar(c)
        c.post("/panel/claves", data=CLAVES)
        r = _subir(c, video_corto)
        assert r.status_code == 400
        assert "El vídeo pasa de 1000 bytes" in r.text
        assert _ficheros_videos(c) == [] and _filas(c) == []


@requiere_ffmpeg
def test_rechazo_por_espacio(tmp_path, video_corto):
    with cliente_con_cuenta(tmp_path, min_libre_bytes=10**18) as c:
        entrar(c)
        c.post("/panel/claves", data=CLAVES)
        r = _subir(c, video_corto)
        assert r.status_code == 400 and "No queda espacio en el servidor" in r.text
        assert _ficheros_videos(c) == [] and _filas(c) == []


def test_panel_apagado_sin_secreto(tmp_path):
    with hacer_cliente(subidas_dir=tmp_path / "subidas") as c:
        for ruta in ("/panel", "/panel/entrar", "/panel/claves"):
            r = c.get(ruta, follow_redirects=False)
            assert r.status_code == 503
            assert "El panel no está configurado (falta MDF_SECRETO)" in r.text
        assert c.get("/catalogo").status_code == 200


@requiere_ffmpeg
def test_fallo_al_registrar_no_deja_fichero_huerfano(cliente_panel, video_corto, monkeypatch):
    entrar(cliente_panel)
    cliente_panel.post("/panel/claves", data=CLAVES)
    almacen = cliente_panel.app.state.almacen

    def falla(*a, **k):
        raise ValueError("duplicado")

    monkeypatch.setattr(almacen, "crear_subida", falla)
    r = _subir(cliente_panel, video_corto)
    assert r.status_code == 400 and "Ya existe una entrevista con ese nombre" in r.text
    assert _ficheros_videos(cliente_panel) == []
    monkeypatch.undo()
    assert _subir(cliente_panel, video_corto).status_code == 303
    assert _ficheros_videos(cliente_panel) == ["p1_Maria_Prueba.mp4"]


def test_content_length_excesivo_se_corta_antes_de_leer(tmp_path, monkeypatch):
    from starlette.requests import Request

    async def no_debe_leerse(self, *a, **k):
        raise AssertionError("se ha leído el formulario")

    with cliente_con_cuenta(tmp_path, max_subida_bytes=1000) as c:
        entrar(c)
        c.post("/panel/claves", data=CLAVES)
        monkeypatch.setattr(Request, "form", no_debe_leerse)
        grande = tmp_path / "grande.mp4"
        grande.write_bytes(b"0" * (1024 * 1024 + 5000))
        r = _subir(c, grande)
        assert r.status_code == 400 and "El vídeo pasa de 1000 bytes" in r.text
        assert _ficheros_videos(c) == []


@requiere_ffmpeg
def test_espacio_tambien_en_el_directorio_temporal(tmp_path, video_corto, monkeypatch):
    import shutil as sh
    import tempfile
    real = sh.disk_usage
    temporal = tempfile.gettempdir()

    def falso(ruta):
        u = real(ruta)
        return type(u)(u.total, u.used, 0) if str(ruta) == temporal else u

    with cliente_con_cuenta(tmp_path, min_libre_bytes=1) as c:
        entrar(c)
        c.post("/panel/claves", data=CLAVES)
        monkeypatch.setattr("app.panel.shutil.disk_usage", falso)
        r = _subir(c, video_corto)
        assert r.status_code == 400 and "No queda espacio en el servidor" in r.text


def test_panel_con_secreto_cambiado_no_da_500(tmp_path):
    with cliente_con_cuenta(tmp_path, secreto="uno") as c:
        entrar(c)
        c.post("/panel/claves", data=CLAVES)
    with hacer_cliente(subidas_dir=tmp_path / "subidas", secreto="dos", min_libre_bytes=0) as c:
        entrar(c)
        assert c.app.state.almacen.claves(1) == (None, None)
        assert c.get("/panel").status_code == 200
        assert c.get("/panel/claves").status_code == 200


@requiere_ffmpeg
def test_nombre_de_la_demo_no_choca_ni_la_sustituye(cliente_panel, video_corto):
    """El nombre es solo lo visible: el identificador interno lleva el proyecto delante."""
    entrar(cliente_panel)
    cliente_panel.post("/panel/claves", data=CLAVES)
    r = _subir(cliente_panel, video_corto, persona="pilar barrientos conde 02 2")
    assert r.status_code == 303
    assert _ficheros_videos(cliente_panel) == ["p1_pilar_barrientos_conde_02_2.mp4"]
    # La demo sigue entera: se ve al elegirla (en el proyecto no se mezcla).
    assert cliente_panel.get("/entrevista/Pilar_Barrientos_Conde_02_2").status_code == 404
    cliente_panel.post("/panel/proyecto", data={"proyecto": "demo"})
    assert cliente_panel.get("/entrevista/Pilar_Barrientos_Conde_02_2").status_code == 200


@requiere_ffmpeg
def test_dos_subidas_con_distinta_capitalizacion(cliente_panel, video_corto):
    entrar(cliente_panel)
    cliente_panel.post("/panel/claves", data=CLAVES)
    assert _subir(cliente_panel, video_corto, persona="Ana Pérez").status_code == 303
    r = _subir(cliente_panel, video_corto, persona="ana pérez")
    assert r.status_code == 400 and "Ya existe una entrevista con ese nombre" in r.text
    assert len(_filas(cliente_panel)) == 1


def test_login_fallido_espera_antes_de_responder(cliente_panel, monkeypatch):
    pausas = []

    async def dormir(s):
        pausas.append(s)

    monkeypatch.setattr("app.panel.PAUSA_LOGIN_FALLIDO", 1.0)
    monkeypatch.setattr("app.panel.asyncio.sleep", dormir)
    cliente_panel.post("/panel/entrar", data={"email": EMAIL_X, "contrasena": "no"})
    assert pausas == [1.0]
    cliente_panel.post("/panel/entrar", data={"email": EMAIL_X, "contrasena": "contrasena-larga"})
    assert pausas == [1.0]
