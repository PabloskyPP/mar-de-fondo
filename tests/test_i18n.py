from __future__ import annotations


def test_controles_de_preferencias_en_todas_las_paginas(cliente):
    for url in ("/", "/catalogo", "/resultados", "/entrevista/Carmen_Vileda_Rey", "/no-existe"):
        html = cliente.get(url).text
        assert 'id="btn-accesibilidad"' in html and 'aria-pressed="false"' in html, url
        assert 'id="selector-idioma"' in html, url
        assert "/static/js/i18n.js" in html, url
        for etiqueta in ("Castellano", "Galego", "English"):
            assert etiqueta in html, (url, etiqueta)


def test_error_expone_clave_de_traduccion(cliente):
    html = cliente.get("/entrevista/NoExiste").text
    assert 'data-i18n="err.entrevista"' in html


def test_enlace_del_panel_se_traduce(cliente):
    assert 'data-i18n="nav.panel"' in cliente.get("/").text
    js = cliente.get("/static/js/i18n.js").text
    assert js.count('"nav.panel"') == 3  # es, gl, en
