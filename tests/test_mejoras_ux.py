"""Mejoras de interfaz del issue #10: tolerancia semántica, orden, búsqueda en Subidas,
miniaturas, sugerencias de búsqueda y presentación de la recopilación."""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest

from app import busqueda as bq
from app import miniaturas, sugerencias as sug
from app.catalogo import ordenar_entrevistas
from app.subidas import Almacen
from tests.conftest import cliente_con_cuenta, entrar, hacer_cliente, requiere_ffmpeg

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 32


# ---------------------------------------------------------------- tolerancia semántica

@pytest.mark.parametrize("valor, esperado", [
    (0, 0.0), (1, 1.0), (0.4, 0.4), ("0.7", 0.7), (-3, 0.0), (5, 1.0),
    ("abc", 1.0), (None, 1.0), (float("nan"), 1.0), (float("inf"), 1.0),
])
def test_normalizar_tolerancia(valor, esperado):
    assert bq.normalizar_tolerancia(valor) == pytest.approx(esperado)


def test_puntuacion_tolerante_mezcla_coseno_y_literal():
    assert bq.puntuacion_tolerante(0.3, 1.0, 1.0) == pytest.approx(0.3)
    assert bq.puntuacion_tolerante(0.3, 1.0, 0.0) == pytest.approx(1.0)
    assert bq.puntuacion_tolerante(0.4, 0.5, 0.5) == pytest.approx(0.45)


def test_palabras_consulta_ignora_las_cortas():
    palabras = [p.casefold() for p in bq.palabras_consulta("la mina de Venezuela")]
    assert palabras == ["mina", "venezuela"]


@pytest.fixture
def buscador():
    faiss = pytest.importorskip("faiss")
    pytest.importorskip("numpy")
    from tests.test_buscador import _ajustes, codificador_para
    vectores = {}
    import json
    from tests.conftest import DEMO
    for nombre in ("temas", "historias"):
        idx = faiss.read_index(str(DEMO / "indice" / f"{nombre}.faiss"))
        mapa = json.loads((DEMO / "indice" / f"{nombre}_mapa.json").read_text(encoding="utf-8"))
        v = idx.reconstruct_n(0, idx.ntotal)
        vectores.update({m["id"]: v[m["faiss_row"]] for m in mapa})
    aj = _ajustes()
    return bq.Buscador(aj, bq.Corpus.cargar(aj), codificador_para(vectores))


def _ids(salidas):
    return {c["id"] for lista in salidas.values() for c in lista}


def test_tolerancia_cero_es_literal(buscador):
    literal = buscador.recuperar_candidatos("carburo", k_por_indice=10_000, tolerancia=0)
    filtro = buscador.recuperar_candidatos("carburo", k_por_indice=10_000, terminos=["carburo"])
    assert _ids(literal), "la demo habla del carburo"
    assert _ids(literal) == _ids(filtro)


def _assert_casi_iguales(a, b):
    """Igualdad exacta salvo floats, que se comparan con tolerancia (FAISS no es bit a bit estable)."""
    if isinstance(a, float) and isinstance(b, float):
        assert a == pytest.approx(b, abs=1e-5)
    elif isinstance(a, dict) and isinstance(b, dict):
        assert list(a) == list(b)
        for k in a:
            _assert_casi_iguales(a[k], b[k])
    elif isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        assert len(a) == len(b)
        for x, y in zip(a, b):
            _assert_casi_iguales(x, y)
    else:
        assert a == b


def test_tolerancia_por_defecto_no_cambia_la_busqueda(buscador):
    q = "como:Carmen_Vileda_Rey_hist02"
    base = buscador.recuperar_candidatos(q)
    _assert_casi_iguales(base, buscador.recuperar_candidatos(q, tolerancia=1.0))
    _assert_casi_iguales(base, buscador.recuperar_candidatos(q, tolerancia=7))
    assert "tolerancia" not in buscador.buscar(q)["parametros"]


def test_tolerancia_intermedia_sube_los_literales(buscador):
    semantica = buscador.recuperar_candidatos("carburo", tipo="temas", tolerancia=1)["tema"]
    mixta = buscador.recuperar_candidatos("carburo", tipo="temas", tolerancia=0.3)["tema"]
    literales = _ids(buscador.recuperar_candidatos("carburo", k_por_indice=10_000, tipo="temas",
                                                   tolerancia=0))
    assert sum(c["id"] in literales for c in mixta) >= sum(c["id"] in literales for c in semantica)
    assert mixta[0]["id"] in literales


def test_resultados_y_api_aceptan_tol(buscador, carpeta_videos):
    with hacer_cliente(buscador=buscador, videos_dir=carpeta_videos) as c:
        html = c.get("/resultados?q=carburo&tol=0").text
        assert 'name="tol"' in html and 'value="0"' in html
        r = c.get("/api/buscar", params={"q": "carburo", "tol": "0"})
        assert r.status_code == 200
        assert c.get("/api/buscar", params={"q": "carburo", "tol": "99"}).status_code == 200
        # los enlaces de vuelta conservan la tolerancia
        assert "tol%3D0" in html or "tol=0" in html


# ---------------------------------------------------------------- portada de la recopilación

def test_resultados_en_directo_traen_la_portada(buscador, carpeta_videos):
    with hacer_cliente(buscador=buscador, videos_dir=carpeta_videos) as c:
        html = c.get("/resultados?q=como:Carmen_Vileda_Rey_hist02").text
    assert 'id="intro-composicion"' in html
    assert "Fragmentos de vídeos hablando sobre" in html
    assert "«como:Carmen_Vileda_Rey_hist02»" in html
    assert re.search(r"\d+ fragmentos de \d+ vídeos · Duración total: \d\d:\d\d:\d\d", html)
    assert 'id="lista-minimizar"' in html


def test_la_demo_no_arranca_sola(cliente):
    html = cliente.get("/resultados").text
    assert 'id="intro-composicion"' not in html
    assert '"composicion"' in html  # el plan la lleva igualmente


# ---------------------------------------------------------------- orden del catálogo

class _E:
    def __init__(self, i, encabezado):
        self.interview_id, self.encabezado = i, encabezado


def test_ordenar_entrevistas_az_y_recientes():
    es = [_E("a", "Óscar"), _E("b", "ana"), _E("c", "Zoe"), _E("d", "Bea")]
    assert [e.encabezado for e in ordenar_entrevistas(es, "az", {})] == ["ana", "Bea", "Óscar", "Zoe"]
    fechas = {"a": "2026-01-01", "c": "2026-05-01", "d": "2025-01-01"}
    assert [e.interview_id for e in ordenar_entrevistas(es, "recientes", fechas)] == ["c", "a", "d", "b"]


def test_catalogo_por_defecto_a_z_y_con_selector(cliente):
    html = cliente.get("/catalogo").text
    assert 'name="orden"' in html and "Más recientes" in html
    titulos = re.findall(r'<h2><a href="/entrevista/[^"]+">([^<]+)</a></h2>', html)
    assert titulos == sorted(titulos, key=lambda t: sug._clave(t))
    # combinable con filtros y valores raros vuelven a A-Z
    assert cliente.get("/catalogo?orden=recientes&persona=a").status_code == 200
    assert cliente.get("/catalogo?orden=xx").status_code == 200


# ---------------------------------------------------------------- Subidas: buscar y ordenar

def _sembrar(c, nombres):
    alm = c.app.state.almacen
    u = alm.autenticar("agus@example.org", "contrasena-larga")
    p = alm.proyecto_inicial(u.id)
    return u, p, [alm.crear_subida(u.id, f"p{p.id}_{i}", n, "gl", f"v{i}.mp4", p.id)
                  for i, n in enumerate(nombres)]


def test_panel_busca_y_ordena(tmp_path):
    with cliente_con_cuenta(tmp_path) as c:
        _u, p, _ = _sembrar(c, ["Zoe", "Álvaro", "Bea"])
        entrar(c)
        html = c.get("/panel").text
        assert 'id="buscar-subidas"' in html and 'id="orden-subidas"' in html
        assert html.index("Álvaro") < html.index("Bea") < html.index("Zoe")
        datos = c.get("/panel/api/subidas", params={"proyecto": p.id, "orden": "recientes"}).json()
        assert [d["persona"] for d in datos] == ["Bea", "Álvaro", "Zoe"]
        datos = c.get("/panel/api/subidas", params={"proyecto": p.id, "buscar": "alva"}).json()
        assert [d["persona"] for d in datos] == ["Álvaro"]
        html = c.get("/panel?buscar=nadie").text
        assert "Ninguna entrevista coincide" in html


# ---------------------------------------------------------------- miniaturas

def test_tipo_imagen_por_firma():
    assert miniaturas.tipo_imagen(PNG) == "png"
    assert miniaturas.tipo_imagen(JPG) == "jpg"
    assert miniaturas.tipo_imagen(WEBP) == "webp"
    assert miniaturas.tipo_imagen(b"<svg></svg>") is None


def test_migracion_anade_la_columna(tmp_path):
    db = tmp_path / "s.db"
    Almacen(db, "s")
    with sqlite3.connect(db) as con:
        columnas = {f[1] for f in con.execute("PRAGMA table_info(subidas)")}
    assert "miniatura" in columnas


def test_subir_sustituir_ver_y_borrar_miniatura(tmp_path):
    with cliente_con_cuenta(tmp_path) as c:
        _u, _p, (s,) = _sembrar(c, ["Ana"])
        entrar(c)
        carpeta = tmp_path / "subidas" / "miniaturas"
        assert c.get(f"/panel/subidas/{s.id}/miniatura").status_code == 200
        assert c.get(f"/miniaturas/{s.interview_id}").status_code == 404

        r = c.post(f"/panel/subidas/{s.id}/miniatura", files={"imagen": ("a.png", PNG, "image/png")},
                   follow_redirects=False)
        assert r.status_code == 303
        primero = c.app.state.almacen.subida(s.id).miniatura
        assert (carpeta / primero).is_file()
        r = c.get(f"/miniaturas/{s.interview_id}")
        assert r.status_code == 200 and r.content == PNG and r.headers["content-type"] == "image/png"
        assert str(tmp_path) not in c.get("/panel").text  # nunca se enseña la ruta local

        c.post(f"/panel/subidas/{s.id}/miniatura", files={"imagen": ("b.jpg", JPG, "image/jpeg")})
        segundo = c.app.state.almacen.subida(s.id).miniatura
        assert segundo != primero and not (carpeta / primero).exists() and (carpeta / segundo).is_file()

        c.post(f"/panel/subidas/{s.id}/miniatura/borrar")
        assert c.app.state.almacen.subida(s.id).miniatura is None
        assert not (carpeta / segundo).exists()
        assert c.get(f"/miniaturas/{s.interview_id}").status_code == 404


@pytest.mark.parametrize("datos, mensaje", [
    (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "JPEG, PNG o WebP"),
    (PNG + b"\x00" * miniaturas.MAX_BYTES, "pasa de"),
    (b"", "Elige una imagen"),
])
def test_miniatura_no_valida(tmp_path, datos, mensaje):
    with cliente_con_cuenta(tmp_path) as c:
        _u, _p, (s,) = _sembrar(c, ["Ana"])
        entrar(c)
        r = c.post(f"/panel/subidas/{s.id}/miniatura", files={"imagen": ("x.png", datos, "image/png")})
        assert r.status_code == 400 and mensaje in r.text
        assert c.app.state.almacen.subida(s.id).miniatura is None


def test_miniatura_ajena_no_se_ve_ni_se_cambia(tmp_path):
    with cliente_con_cuenta(tmp_path) as c:
        _u, _p, (s,) = _sembrar(c, ["Ana"])
        entrar(c)
        c.post(f"/panel/subidas/{s.id}/miniatura", files={"imagen": ("a.png", PNG, "image/png")})
        c.post("/panel/salir")
        c.cookies.clear()
        otro = c.app.state.almacen.crear_usuario("otra@example.org", "otra-contrasena-larga")
        assert otro
        c.post("/panel/entrar", data={"email": "otra@example.org", "contrasena": "otra-contrasena-larga"})
        assert c.get(f"/miniaturas/{s.interview_id}").status_code == 404
        assert c.get(f"/panel/subidas/{s.id}/miniatura").status_code == 404
        r = c.post(f"/panel/subidas/{s.id}/miniatura", files={"imagen": ("a.png", PNG, "image/png")})
        assert r.status_code == 404


def test_capturar_sin_video_da_error_claro(tmp_path):
    with cliente_con_cuenta(tmp_path) as c:
        _u, _p, (s,) = _sembrar(c, ["Ana"])
        entrar(c)
        r = c.post(f"/panel/subidas/{s.id}/miniatura/capturar", data={"segundo": "3"})
        assert r.status_code == 400 and "No se encuentra el vídeo" in r.text
        r = c.post(f"/panel/subidas/{s.id}/miniatura/capturar", data={"segundo": "-1"})
        assert r.status_code == 400


def test_copiar_y_borrar_ficheros(tmp_path):
    with cliente_con_cuenta(tmp_path) as c:
        alm = c.app.state.almacen
        _u, p, (s, otra) = _sembrar(c, ["Ana", "Bea"])
        from app.config import Ajustes
        aj = Ajustes(_env_file=None, subidas_dir=tmp_path / "subidas")
        nombre = miniaturas.guardar_imagen(aj, alm, s, PNG)
        miniaturas.copiar(aj, alm, alm.subida(s.id), otra)
        copia = alm.subida(otra.id).miniatura
        assert copia and copia != nombre
        assert (miniaturas.carpeta(aj) / copia).read_bytes() == PNG
        miniaturas.borrar(aj, alm, alm.subida(s.id))
        assert not (miniaturas.carpeta(aj) / nombre).exists()
        assert (miniaturas.carpeta(aj) / copia).exists()


def test_ruta_rechaza_nombres_extranos(tmp_path):
    from app.config import Ajustes
    aj = Ajustes(_env_file=None, subidas_dir=tmp_path)
    for malo in ("../subidas.db", "s1_zz.png", "s1_0123456789abcdef.svg", "", None):
        assert miniaturas.ruta(aj, malo) is None


# ---------------------------------------------------------------- sugerencias

class _Cap:
    def __init__(self, titulo):
        self.titulo = titulo


class _Ent:
    def __init__(self, temas, capitulos=()):
        self.temas, self.capitulos = temas, [_Cap(t) for t in capitulos]


def test_calcular_sugerencias_por_frecuencia_sin_repetir():
    es = [_Ent(["Pesca", "Emigración"]), _Ent(["pesca", "Mar"]), _Ent([], ["La guerra", "Pesca"])]
    assert sug.calcular(es) == ["Pesca", "Emigración", "Mar", "La guerra"]
    assert sug.calcular([_Ent(["x" * 200])]) == []
    assert len(sug.calcular([_Ent([f"t{i}" for i in range(20)])])) == sug.MAX_SUGERENCIAS


def test_cache_de_sugerencias_se_invalida():
    cache = sug.CacheSugerencias()
    llamadas = []
    calc = lambda: llamadas.append(1) or ["a"]  # noqa: E731
    assert cache.obtener("k", calc) == ["a"] and cache.obtener("k", calc) == ["a"]
    assert len(llamadas) == 1
    cache.invalidar()
    cache.obtener("k", calc)
    assert len(llamadas) == 2


def test_inicio_ensena_sugerencias_de_la_demo(cliente):
    html = cliente.get("/").text
    assert "Sugerencias de búsquedas:" in html
    assert len(re.findall(r'data-sugerencia="', html)) >= sug.MIN_SUGERENCIAS
    assert 'name="tol"' in html and 'type="range"' in html
    assert html.index("Tolerancia semántica") < html.index('name="tol"')
    assert html.index('name="tol"') < html.index("Coincidencia literal") < html.index("Semántica amplia")
    assert "0: solo fragmentos que contienen literalmente tus palabras" not in html


def test_sin_contenido_se_explica(tmp_path):
    with cliente_con_cuenta(tmp_path) as c:
        entrar(c)
        alm = c.app.state.almacen
        u = alm.autenticar("agus@example.org", "contrasena-larga")
        c.post("/panel/proyecto", data={"proyecto": alm.proyecto_inicial(u.id).id, "volver": "/"})
        html = c.get("/").text
        assert 'class="buscador buscador-proyecto"' in html
        assert "Coincidencia literal" in html and "Semántica amplia" in html
        assert "Sugerencias de búsquedas:" in html
        if 'data-sugerencia="' not in html:
            assert "no hay contenido suficiente" in html


# ---------------------------------------------------------------- revisión del PR

def test_composicion_cuenta_cada_corte_de_un_tramo():
    """Varios cortes agrupados en un mismo tramo cuentan como fragmentos distintos."""
    from types import SimpleNamespace

    from app.main import _plan_para_navegador
    from app.reproduccion import Plan, Tramo

    def corte(cid, iid, ini, fin):
        return SimpleNamespace(clip_id=cid, interview_id=iid, inicio=ini, fin=fin, persona=iid, titulo=cid)

    cortes = [corte("a1", "A", 0, 10), corte("a2", "A", 9, 20), corte("a3", "A", 19, 30),
              corte("b1", "B", 5, 15), corte("c1", "C", 0, 4)]
    plan = Plan(tramos=(Tramo("A", 0, 30, ("a1", "a2", "a3")), Tramo("B", 5, 15, ("b1",)),
                        Tramo("C", 0, 4, ("c1",))),
                omitidos=(), duracion_cortes=46, duracion_total=44)
    catalogo = SimpleNamespace(
        todas=lambda: [SimpleNamespace(interview_id=i) for i in "ABC"],
        estado_video=lambda i: SimpleNamespace(disponible=i != "C"))  # C sin vídeo: no se reproduce
    comp = _plan_para_navegador(plan, SimpleNamespace(cortes=cortes), catalogo)["composicion"]
    assert comp == {"n_fragmentos": 4, "n_videos": 2, "duracion": 40}


def test_tarjetas_de_resultados_sin_miniatura_ensenan_iniciales(cliente):
    html = cliente.get("/resultados").text
    assert html.count('class="corte"') == html.count("corte-retrato")
    assert 'class="retrato corte-miniatura corte-retrato" aria-hidden="true">' in html


def test_subir_video_con_miniatura_no_valida_se_rechaza_antes(tmp_path):
    with cliente_con_cuenta(tmp_path) as c:
        entrar(c)
        alm = c.app.state.almacen
        u = alm.autenticar("agus@example.org", "contrasena-larga")
        p = alm.proyecto_inicial(u.id)
        assert 'name="miniatura"' in c.get("/panel").text
        c.post("/panel/claves", data={"elevenlabs": "sk_eleven_1234ABCD", "openrouter": "sk-or-v1-abcdWXYZ"})
        r = c.post("/panel/subir", data={"persona": "Ana", "idioma": "gl", "proyecto_id": str(p.id)},
                   files={"video": ("a.mp4", b"no es video", "video/mp4"),
                          "miniatura": ("x.svg", b"<svg/>", "image/svg+xml")})
        assert r.status_code == 400 and "Miniatura: La imagen debe ser JPEG, PNG o WebP" in r.text
        assert alm.subidas_de(u.id, p.id) == []
        assert not list((tmp_path / "subidas" / "videos").glob("*.mp4"))


@requiere_ffmpeg
def test_subir_video_con_miniatura(tmp_path, video_corto):
    with cliente_con_cuenta(tmp_path) as c:
        entrar(c)
        alm = c.app.state.almacen
        u = alm.autenticar("agus@example.org", "contrasena-larga")
        p = alm.proyecto_inicial(u.id)
        c.post("/panel/claves", data={"elevenlabs": "sk_eleven_1234ABCD", "openrouter": "sk-or-v1-abcdWXYZ"})
        r = c.post("/panel/subir", data={"persona": "Ana", "idioma": "gl", "proyecto_id": str(p.id)},
                   files={"video": ("a.mp4", video_corto.read_bytes(), "video/mp4"),
                          "miniatura": ("a.png", PNG, "image/png")}, follow_redirects=False)
        assert r.status_code == 303
        (s,) = alm.subidas_de(u.id, p.id)
        assert s.miniatura and c.get(f"/miniaturas/{s.interview_id}").content == PNG


def test_fotograma_se_previsualiza_antes_de_guardar(tmp_path):
    with cliente_con_cuenta(tmp_path) as c:
        _u, _p, (s,) = _sembrar(c, ["Ana"])
        entrar(c)
        html = c.get(f"/panel/subidas/{s.id}/miniatura").text
        assert "Previsualizar fotograma" in html and "Usar este fotograma" not in html
        html = c.get(f"/panel/subidas/{s.id}/miniatura", params={"segundo": "3,5"}).text
        assert f'src="/panel/subidas/{s.id}/miniatura/fotograma?segundo=3.5"' in html
        assert "Usar este fotograma" in html and 'name="segundo" value="3.5"' in html
        assert c.app.state.almacen.subida(s.id).miniatura is None  # previsualizar no guarda nada
        assert c.get(f"/panel/subidas/{s.id}/miniatura", params={"segundo": "abc"}).status_code == 400
        r = c.get(f"/panel/subidas/{s.id}/miniatura/fotograma", params={"segundo": "3"})
        assert r.status_code == 422 and "No se encuentra el vídeo" in r.text
        assert c.get(f"/panel/subidas/{s.id}/miniatura/fotograma", params={"segundo": "nan"}).status_code == 400


@requiere_ffmpeg
def test_fotograma_previo_es_jpeg_y_no_se_guarda(tmp_path, video_corto):
    with cliente_con_cuenta(tmp_path) as c:
        _u, _p, (s,) = _sembrar(c, ["Ana"])
        videos = tmp_path / "subidas" / "videos"
        videos.mkdir(parents=True, exist_ok=True)
        (videos / s.video).write_bytes(video_corto.read_bytes())
        entrar(c)
        r = c.get(f"/panel/subidas/{s.id}/miniatura/fotograma", params={"segundo": "1"})
        assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
        assert "no-store" in r.headers["cache-control"]
        assert c.app.state.almacen.subida(s.id).miniatura is None


def test_fotograma_ajeno_da_404(tmp_path):
    with cliente_con_cuenta(tmp_path) as c:
        _u, _p, (s,) = _sembrar(c, ["Ana"])
        c.app.state.almacen.crear_usuario("otra@example.org", "otra-contrasena-larga")
        c.post("/panel/entrar", data={"email": "otra@example.org", "contrasena": "otra-contrasena-larga"})
        assert c.get(f"/panel/subidas/{s.id}/miniatura/fotograma", params={"segundo": "1"}).status_code == 404


def test_reindexar_caduca_las_sugerencias(tmp_path):
    from app import vectores
    from app.config import Ajustes

    cache = sug.CacheSugerencias()
    llamadas = []
    calc = lambda: llamadas.append(1) or ["a"]  # noqa: E731
    cache.obtener("k", calc)
    cache.obtener("k", calc)
    assert len(llamadas) == 1
    ajustes = Ajustes(subidas_dir=tmp_path)
    alm = Almacen(tmp_path / "s.db", "s")
    try:
        vectores.reconstruir_indice(ajustes, alm, 1)
    except ImportError:
        pass  # sin FAISS también caduca
    cache.obtener("k", calc)
    assert len(llamadas) == 2


def test_lo_calculado_durante_una_invalidacion_no_se_guarda():
    cache = sug.CacheSugerencias()
    llamadas = []

    def calc_viejo():
        llamadas.append(1)
        cache.invalidar()  # el contenido cambia mientras se calcula
        return ["viejo"]

    assert cache.obtener("k", calc_viejo) == ["viejo"]
    assert cache.obtener("k", lambda: ["nuevo"]) == ["nuevo"]
