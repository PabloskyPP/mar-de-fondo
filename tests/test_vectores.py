"""Vectores BGE-M3 por OpenRouter, su guardado en la base y el índice FAISS de las subidas."""
from __future__ import annotations

import hashlib
import json

import pytest

faiss = pytest.importorskip("faiss")
np = pytest.importorskip("numpy")

from app import vectores as vz
from app.busqueda import ErrorBusqueda
from app.config import Ajustes
from app.proceso.audio import ErrorProceso
from app.subidas import Almacen
from tests.conftest import Enviar, Respuesta, vector_de


def _ajustes(tmp_path, **kw):
    return Ajustes(_env_file=None, subidas_dir=tmp_path / "subidas", secreto="s", **kw)


def test_textos_de_tema_y_de_historia():
    t = {"title": "T", "summary": "S", "transcript_text": "X", "id": "a"}
    assert vz.texto_tema(t) == "T\n\nS\n\nX"
    assert vz.texto_historia(t) == "T\n\nS"


def test_pedir_vectores_peticion_y_resultado(tmp_path):
    aj, env = _ajustes(tmp_path), Enviar()
    v = vz.pedir_vectores(["uno", "dos"], "sk-or-clave", aj, enviar=env)
    assert v.dtype == np.float32 and v.shape == (2, 1024)
    assert np.allclose(np.linalg.norm(v, axis=1), 1.0, atol=1e-5)
    assert np.allclose(v[0], vector_de("uno"), atol=1e-5)  # respeta el «index»
    url, kw = env.llamadas[0]
    assert url == "https://openrouter.ai/api/v1/embeddings"
    assert kw["headers"] == {"Authorization": "Bearer sk-or-clave"}
    assert kw["json"] == {"model": "baai/bge-m3", "input": ["uno", "dos"],
                          "provider": {"data_collection": "deny"}}
    assert kw["timeout"] == 120


def test_pedir_vectores_en_lotes_de_32(tmp_path):
    env = Enviar()
    textos = [f"texto {i}" for i in range(70)]
    v = vz.pedir_vectores(textos, "k", _ajustes(tmp_path), enviar=env)
    assert [len(kw["json"]["input"]) for _, kw in env.llamadas] == [32, 32, 6]
    assert [t for _, kw in env.llamadas for t in kw["json"]["input"]] == textos
    assert v.shape == (70, 1024)
    assert np.allclose(v[40], vector_de("texto 40"), atol=1e-5)


def test_pedir_vectores_sin_textos(tmp_path):
    env = Enviar()
    assert vz.pedir_vectores([], "k", _ajustes(tmp_path), enviar=env).shape == (0, 1024)
    assert env.llamadas == []


def test_dimension_distinta_es_error(tmp_path):
    with pytest.raises(ErrorProceso, match="^OpenRouter devolvió vectores no válidos$"):
        vz.pedir_vectores(["a"], "k", _ajustes(tmp_path), enviar=Enviar(dim=1023))


def test_indices_repetidos_o_incompletos_son_error(tmp_path):
    def duplicados(url, **kw):
        v = vector_de("a").tolist()
        return Respuesta(datos={"data": [{"index": 0, "embedding": v}, {"index": 0, "embedding": v}]})

    def salteados(url, **kw):
        v = vector_de("a").tolist()
        return Respuesta(datos={"data": [{"index": 1, "embedding": v}, {"index": 2, "embedding": v}]})

    for enviar in (duplicados, salteados):
        with pytest.raises(ErrorProceso, match="^OpenRouter devolvió vectores no válidos$"):
            vz.pedir_vectores(["a", "b"], "k", _ajustes(tmp_path), enviar=enviar)


def test_vectores_no_finitos_o_respuesta_rara_es_error(tmp_path):
    def con_nan(url, **kw):
        return Respuesta(datos={"data": [{"index": 0, "embedding": [float("nan")] * 1024}]})

    def sin_data(url, **kw):
        return Respuesta(datos={"error": "x"})

    def pocos(url, **kw):
        return Respuesta(datos={"data": []})

    for enviar in (con_nan, sin_data, pocos):
        with pytest.raises(ErrorProceso, match="^OpenRouter devolvió vectores no válidos$"):
            vz.pedir_vectores(["a"], "k", _ajustes(tmp_path), enviar=enviar)


@pytest.mark.parametrize("codigo,texto", [
    (401, "La clave de OpenRouter no es válida"),
    (402, "La cuenta de OpenRouter no tiene saldo"),
    (429, "OpenRouter: demasiadas peticiones o sin cuota; espera un rato"),
    (400, "OpenRouter rechazó la petición; avisa al equipo técnico"),
    (500, "OpenRouter no está disponible ahora; inténtalo más tarde"),
])
def test_errores_http_con_los_textos_de_la_tarea_6(tmp_path, codigo, texto):
    with pytest.raises(ErrorProceso) as exc:
        vz.pedir_vectores(["a"], "k", _ajustes(tmp_path), enviar=Enviar(codigo=codigo))
    assert str(exc.value) == texto


def test_error_de_red(tmp_path):
    import httpx

    def caido(url, **kw):
        raise httpx.ConnectError("sin red")

    with pytest.raises(ErrorProceso, match="^OpenRouter no está disponible ahora; inténtalo más tarde$"):
        vz.pedir_vectores(["a"], "k", _ajustes(tmp_path), enviar=caido)


def test_codificador_openrouter(tmp_path, monkeypatch):
    env = Enviar()
    monkeypatch.setattr("httpx.post", env)
    cod = vz.codificador_openrouter(_ajustes(tmp_path, openrouter_clave="sk-or-servidor"))
    v = cod("consulta")
    assert v.shape == (1024,) and np.allclose(v, vector_de("consulta"), atol=1e-5)
    assert env.llamadas[0][1]["headers"]["Authorization"] == "Bearer sk-or-servidor"
    assert env.llamadas[0][1]["timeout"] == 20  # una consulta no espera lo que un lote


def test_codificador_sin_clave(tmp_path):
    with pytest.raises(ErrorBusqueda, match="Falta MDF_OPENROUTER_CLAVE para buscar"):
        vz.codificador_openrouter(_ajustes(tmp_path))("consulta")


def test_codificador_convierte_errores_en_errores_de_busqueda(tmp_path, monkeypatch):
    monkeypatch.setattr("httpx.post", Enviar(codigo=402))
    cod = vz.codificador_openrouter(_ajustes(tmp_path, openrouter_clave="k"))
    with pytest.raises(ErrorBusqueda, match="no tiene saldo"):
        cod("consulta")


# --- Base de datos ---------------------------------------------------------------------

def _almacen(tmp_path):
    a = Almacen(tmp_path / "subidas" / "subidas.db", "s")
    u = a.crear_usuario("a@b.c", "contrasena-larga")
    s1 = a.crear_subida(u.id, "Ana", "Ana", "gl", "Ana.mp4")
    s2 = a.crear_subida(u.id, "Bea", "Bea", "gl", "Bea.mp4")
    return a, s1, s2


def _filas(prefijo, n, tipo):
    return [(f"{prefijo}_{tipo}{i}", tipo, vector_de(f"{prefijo}{tipo}{i}").tobytes()) for i in range(n)]


def test_guardar_y_leer_vectores_y_sustituir(tmp_path):
    a, s1, s2 = _almacen(tmp_path)
    filas = _filas("Ana", 2, "tema") + _filas("Ana", 1, "historia")
    a.guardar_vectores(s1.id, filas, "baai/bge-m3")
    a.guardar_vectores(s2.id, _filas("Bea", 1, "tema"), "baai/bge-m3")
    todos = a.vectores()
    assert [f[0] for f in todos] == ["Ana_historia0", "Ana_tema0", "Ana_tema1", "Bea_tema0"]
    assert dict((f[0], f[2]) for f in todos)["Ana_tema1"] == filas[1][2]
    assert a.n_vectores(s1.id) == 3 and a.n_vectores(s2.id) == 1
    a.guardar_vectores(s1.id, _filas("Ana", 1, "tema"), "baai/bge-m3")
    assert a.n_vectores(s1.id) == 1 and len(a.vectores()) == 2


def test_borrar_subida_borra_sus_vectores(tmp_path):
    a, s1, s2 = _almacen(tmp_path)
    a.guardar_vectores(s1.id, _filas("Ana", 2, "tema"), "m")
    a.guardar_vectores(s2.id, _filas("Bea", 1, "tema"), "m")
    a.borrar_subida(s1.id)
    assert [f[0] for f in a.vectores()] == ["Bea_tema0"]


# --- Índice ------------------------------------------------------------------------------

def test_reconstruir_indice_con_dos_subidas(tmp_path):
    a, s1, s2 = _almacen(tmp_path)
    a.guardar_vectores(s1.id, _filas("Ana", 2, "tema") + _filas("Ana", 1, "historia"), "m")
    a.guardar_vectores(s2.id, _filas("Bea", 1, "tema") + _filas("Bea", 2, "historia"), "m")
    aj = _ajustes(tmp_path)
    vz.reconstruir_indice(aj, a, 1)
    carpeta = aj.subidas_ruta / "indice" / "p1"
    for nombre, ids in (("temas", ["Ana_tema0", "Ana_tema1", "Bea_tema0"]),
                        ("historias", ["Ana_historia0", "Bea_historia0", "Bea_historia1"])):
        idx = faiss.read_index(str(carpeta / f"{nombre}.faiss"))
        mapa = json.loads((carpeta / f"{nombre}_mapa.json").read_text(encoding="utf-8"))
        assert isinstance(idx, faiss.IndexFlatIP) and idx.d == 1024 and idx.ntotal == 3
        assert mapa == [{"faiss_row": i, "id": x} for i, x in enumerate(ids)]
        assert np.allclose(idx.reconstruct(2), vector_de(
            {"Bea_tema0": "Beatema0", "Bea_historia1": "Beahistoria1"}[ids[2]]), atol=1e-6)
    assert not list(carpeta.glob("*.tmp"))


def test_reconstruir_indice_sin_vectores(tmp_path):
    a, *_ = _almacen(tmp_path)
    aj = _ajustes(tmp_path)
    vz.reconstruir_indice(aj, a, 1)
    carpeta = aj.subidas_ruta / "indice" / "p1"
    assert faiss.read_index(str(carpeta / "temas.faiss")).ntotal == 0
    assert json.loads((carpeta / "historias_mapa.json").read_text(encoding="utf-8")) == []


def test_cada_proyecto_tiene_su_indice_y_sus_vectores(tmp_path):
    a, s1, _ = _almacen(tmp_path)
    otra = a.crear_usuario("otra@b.c", "contrasena-larga")
    s3 = a.crear_subida(otra.id, "Ana_otra", "Ana", "gl", "Ana2.mp4")
    a.guardar_vectores(s1.id, _filas("Ana", 1, "tema"), "m")
    a.guardar_vectores(s3.id, _filas("Otra", 2, "tema"), "m")
    assert [f[0] for f in a.vectores(s1.proyecto_id)] == ["Ana_tema0"]
    assert [f[0] for f in a.vectores(s3.proyecto_id)] == ["Otra_tema0", "Otra_tema1"]
    aj = _ajustes(tmp_path)
    vz.reconstruir_indice(aj, a, s3.proyecto_id)
    carpeta = aj.subidas_ruta / "indice" / f"p{s3.proyecto_id}"
    mapa = json.loads((carpeta / "temas_mapa.json").read_text(encoding="utf-8"))
    assert [m["id"] for m in mapa] == ["Otra_tema0", "Otra_tema1"]
    assert not (aj.subidas_ruta / "indice" / f"p{s1.proyecto_id}").exists()
