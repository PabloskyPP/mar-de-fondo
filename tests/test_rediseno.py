"""Rediseño del frontend: acceso, registro, recuperación, proyectos y borrado de vídeos."""
from __future__ import annotations

import pytest

from tests.conftest import CONTRASENA, EMAIL, cliente_con_cuenta, entrar


@pytest.fixture
def con_registro(tmp_path):
    with cliente_con_cuenta(tmp_path, registro_web=True) as c:
        yield c


def test_pantallas_de_acceso_con_preferencias_y_sin_pie(cliente_panel):
    for ruta in ("/panel/entrar", "/panel/registro", "/panel/recuperar", "/panel/recuperar/codigo"):
        html = cliente_panel.get(ruta).text
        assert 'id="btn-accesible"' in html or "Accesibilidad" in html, ruta
        assert "Idioma" in html, ruta
        assert 'class="pie"' not in html, ruta
    entrar_html = cliente_panel.get("/panel/entrar").text
    assert "/panel/registro" in entrar_html and "/panel/recuperar" in entrar_html


def test_recuperar_no_finge_envio(cliente_panel):
    html = cliente_panel.get("/panel/recuperar/codigo").text
    assert "disabled" in html


def test_registro_activado_por_defecto(cliente_panel):
    from app.config import Ajustes
    assert Ajustes.model_fields["registro_web"].default is True
    r = cliente_panel.post("/panel/registro", data={
        "email": "nueva@ejemplo.org", "contrasena": "x" * 12, "repetir": "x" * 12},
        follow_redirects=False)
    assert r.status_code == 303
    assert cliente_panel.app.state.almacen.autenticar("nueva@ejemplo.org", "x" * 12) is not None


def test_registro_se_puede_cerrar(tmp_path):
    with cliente_con_cuenta(tmp_path, registro_web=False) as c:
        r = c.post("/panel/registro", data={
            "email": "nueva@ejemplo.org", "contrasena": "x" * 12, "repetir": "x" * 12},
            follow_redirects=False)
        assert r.status_code == 403


@pytest.mark.parametrize("datos", [
    {"email": "mal", "contrasena": "x" * 12, "repetir": "x" * 12},
    {"email": "a@b.org", "contrasena": "corta", "repetir": "corta"},
    {"email": "a@b.org", "contrasena": "x" * 12, "repetir": "y" * 12},
    {"email": EMAIL, "contrasena": "x" * 12, "repetir": "x" * 12},
])
def test_registro_valida(con_registro, datos):
    r = con_registro.post("/panel/registro", data=datos, follow_redirects=False)
    assert r.status_code != 303
    assert con_registro.get("/panel/proyectos", follow_redirects=False).status_code == 303


def test_registro_crea_cuenta_y_lleva_a_proyectos(con_registro):
    r = con_registro.post("/panel/registro", data={
        "email": "nueva@ejemplo.org", "contrasena": "x" * 12, "repetir": "x" * 12},
        follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/panel/proyectos"
    html = con_registro.get("/panel/proyectos").text
    assert "nueva@ejemplo.org" in html and "tabla-proyectos" in html


def test_login_lleva_a_proyectos(cliente_panel):
    r = cliente_panel.post("/panel/entrar", data={"email": EMAIL, "contrasena": CONTRASENA},
                           follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/panel/proyectos"
    html = cliente_panel.get("/panel/proyectos").text
    assert "Proyecto inicial" in html and 'class="pie"' not in html


def test_proyectos_requiere_sesion(cliente_panel):
    assert cliente_panel.get("/panel/proyectos", follow_redirects=False).status_code == 303


def test_borrar_videos_sin_sesion_o_en_demo(cliente_panel):
    r = cliente_panel.post("/panel/videos/borrar", data={"proyecto_id": "1", "subida": "1"},
                           follow_redirects=False)
    assert r.status_code == 303 and "/panel/entrar" in r.headers["location"]
    entrar(cliente_panel)
    cliente_panel.post("/panel/proyecto", data={"proyecto": "demo"}, follow_redirects=False)
    r = cliente_panel.post("/panel/videos/borrar", data={"proyecto_id": "1", "subida": "1"},
                           follow_redirects=False)
    assert r.status_code == 403


def test_borrar_videos_aislado(cliente_panel):
    c = cliente_panel
    almacen = c.app.state.almacen
    entrar(c)
    yo = almacen.autenticar(EMAIL, CONTRASENA)
    mio = almacen.proyecto_inicial(yo.id)
    otro_mio = almacen.crear_proyecto(yo.id, "Segundo")
    otra = almacen.crear_usuario("otra@ejemplo.org", "contrasena-otra")
    ajena = almacen.crear_subida(otra.id, "Ajena_1", "Otra", "gl", "ajena.mp4")
    de_otro_proyecto = almacen.crear_subida(yo.id, "Mia_2", "Yo", "gl", "mia.mp4",
                                            proyecto_id=otro_mio.id)

    # El formulario viene de un proyecto que ya no es el activo: no se toca nada.
    r = c.post("/panel/videos/borrar", data={"proyecto_id": str(otro_mio.id),
                                             "subida": str(de_otro_proyecto.id)},
               follow_redirects=False)
    assert r.status_code == 409

    r = c.post("/panel/videos/borrar",
               data={"proyecto_id": str(mio.id), "subida": [str(ajena.id), str(de_otro_proyecto.id)]},
               follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/catalogo?borrados=0&fallidos=2"
    assert almacen.subida(ajena.id) is not None
    assert almacen.subida(de_otro_proyecto.id) is not None

    r = c.post("/panel/videos/borrar", data={"proyecto_id": str(mio.id), "subida": "abc"},
               follow_redirects=False)
    assert r.status_code == 400


def test_borrar_videos_propios_del_proyecto_activo(cliente_panel):
    c = cliente_panel
    almacen = c.app.state.almacen
    entrar(c)
    yo = almacen.autenticar(EMAIL, CONTRASENA)
    mio = almacen.proyecto_inicial(yo.id)
    a = almacen.crear_subida(yo.id, "Mia_A", "Ana", "gl", "a.mp4")
    b = almacen.crear_subida(yo.id, "Mia_B", "Berta", "gl", "b.mp4")
    r = c.post("/panel/videos/borrar",
               data={"proyecto_id": str(mio.id), "subida": [str(a.id), str(b.id)]},
               follow_redirects=False)
    assert r.headers["location"] == "/catalogo?borrados=2&fallidos=0"
    assert almacen.subidas_de(yo.id, mio.id) == []


def _marca(html):
    import re
    m = re.search(r'<span class="marca-nombre">([^<]*)</span>\s*<span class="marca-sub"[^>]*>([^<]*)</span>', html)
    return m.group(1), m.group(2)


def test_proyectos_demo_fija_en_primera_fila_y_menu_compartir(cliente_panel):
    entrar(cliente_panel)
    html = cliente_panel.get("/panel/proyectos").text
    filas = html.split('<tbody>')[1]
    assert filas.index('id="abrir-demo"') < filas.index("Proyecto inicial")
    assert 'name="proyecto" value="demo"' in filas
    assert "Ver la demostración pública" not in html and 'class="ver-demo"' not in html
    # Menú «Compartir con»: «Permisos» antes de los permisos, «Invitar» en azul y sin borrar nada.
    menu = filas.split('class="menu-panel"')[1]
    assert menu.index('proy.permisos') < menu.index('proy.rol_editor') < menu.index('proy.rol_espectador')
    assert menu.count('type="radio"') == 2 and 'proy.perm_' not in menu
    assert 'class="boton-convidar"' in menu and 'type="button"' in menu
    assert "boton-peligro" not in menu and "/borrar" not in menu
    # La fila de la demo abre la demo (el catálogo público) y vuelve a la de la cuenta al elegir otro.
    r = cliente_panel.post("/panel/proyecto", data={"proyecto": "demo", "volver": "/"}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert "fila-demo fila-activa" in cliente_panel.get("/panel/proyectos").text


def test_marca_segun_el_contexto(cliente_panel):
    assert _marca(cliente_panel.get("/").text) == ("Mar de Fondo", "Archivo de memoria oral · aAntena")
    entrar(cliente_panel)
    assert _marca(cliente_panel.get("/panel/proyectos").text) == ("Voces conectadas", "Archivo de memoria oral")
    assert _marca(cliente_panel.get("/").text) == ("Proyecto inicial", "Archivo de memoria oral")
    # El nombre del proyecto no lleva data-i18n: ninguna traducción lo sobrescribe.
    assert 'class="marca-nombre" data-i18n' not in cliente_panel.get("/").text
    cliente_panel.post("/panel/proyecto", data={"proyecto": "demo"}, follow_redirects=False)
    assert _marca(cliente_panel.get("/").text) == ("Mar de Fondo", "Archivo de memoria oral · aAntena")


def test_explorador_sin_voces_ni_enlaces_al_catalogo(cliente_panel):
    demo = cliente_panel.get("/").text
    assert "inicio.sobretitulo" in demo
    entrar(cliente_panel)
    html = cliente_panel.get("/").text
    main = html.split('<main')[1]
    assert "inicio.sobretitulo" not in main and "inicio.voces" not in main
    assert "inicio.ver_todas" not in main and 'href="/catalogo"' not in main and "/entrevista/" not in main
    # La pestaña Vídeos sigue llevando al catálogo.
    assert 'href="/catalogo"' in html
