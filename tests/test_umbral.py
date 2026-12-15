"""Pruebas del umbral de similitud coseno configurable."""

import pytest

from app.busqueda import Buscador, Corpus, normalizar_umbral
from app.config import Ajustes
from app.main import consulta_de, url_resultados
from tests.conftest import SUBIDAS_AUSENTES, hacer_cliente


@pytest.mark.parametrize("valor, esperado", [
    ("", 0.0),
    ("abc", 0.0),
    ("nan", 0.0),
    ("inf", 0.0),
    (-1, 0.0),
    (2, 1.0),
    ("0.45", 0.45),
    (0.0, 0.0),
    (1.0, 1.0),
    (None, 0.0),
])
def test_normalizar_umbral(valor, esperado):
    assert normalizar_umbral(valor) == esperado


@pytest.fixture
def buscador_umbral(monkeypatch):
    # Corpus real y puntuaciones simuladas: no requiere descargar el modelo.
    ajustes = Ajustes(_env_file=None, subidas_dir=SUBIDAS_AUSENTES)
    corpus = Corpus.cargar(ajustes)
    b = Buscador(ajustes, corpus, codificador=lambda q: None)

    class Indice:
        ntotal = 3

        def search(self, v, k):
            return [[0.8, 0.5, -0.1][:k]], [[0, 1, 2][:k]]

    indices = {
        "temas": (Indice(), corpus.temas[:3]),
        "historias": (Indice(), corpus.historias[:3])
    }

    monkeypatch.setattr(b, "_indices_de", lambda pid: indices)
    monkeypatch.setattr(b, "_cargar_indices", lambda: indices)
    monkeypatch.setattr(b, "_vector", lambda q: None)
    monkeypatch.setattr(b, "motivo_no_disponible", lambda: None)

    return b


def test_umbral_antes_de_seleccion_y_cache(buscador_umbral):
    b = buscador_umbral

    base = b.buscar("prueba")
    assert all(len(v) == 3 for v in base["candidatos"].values())

    filtrado = b.buscar("prueba", umbral=0.5)
    assert all(len(v) == 2 for v in filtrado["candidatos"].values())
    assert all(c["cosine_similarity"] >= 0.5 for c in filtrado["playlist"])
    assert filtrado["parametros"]["umbral"] == 0.5

    assert b.buscar("prueba", umbral=0.95)["playlist"] == []
    assert b.buscar("prueba", umbral=0) == base


def test_umbral_api_html_y_enlaces(buscador_umbral, carpeta_videos):
    with hacer_cliente(
        buscador=buscador_umbral,
        videos_dir=carpeta_videos
    ) as c:

        r = c.get("/api/buscar", params={
            "q": "prueba",
            "umbral": "0.5"
        })

        assert r.status_code == 200
        assert r.json()["n_candidatos"] == {"tema": 2, "historia": 2}
        assert r.json()["n_cortes"] > 0
        assert all(x["similitud"] >= 0.5 for x in r.json()["cortes"])

        html = c.get("/resultados?q=prueba&umbral=0.5").text

        assert 'name="umbral"' in html
        assert 'value="0.5"' in html
        assert "umbral%3D0.5" in html

        html_vacio = c.get("/resultados?q=prueba&umbral=0.95").text
        assert "Ningún candidato cumple los filtros" in html_vacio

    assert consulta_de(
        url_resultados("prueba", tol=0.7, umbral=0.5)
    ) == ("prueba", "ambos", "", 0.7, 0.5)


def test_umbral_no_muestra_demo_si_falla(cliente):
    html = cliente.get("/resultados?q=prueba&umbral=0.5").text

    assert "No se muestran resultados de demostración" in html
    assert 'class="aviso-demo"' not in html
    assert "data-clip=" not in html
    assert "Ningún candidato cumple los filtros" not in html

    assert 'name="umbral"' in cliente.get("/").text

    html_sin_umbral = cliente.get("/resultados?q=prueba&umbral=0").text
    assert 'class="aviso-demo"' in html_sin_umbral