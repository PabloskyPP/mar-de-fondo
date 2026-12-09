"""Varios proyectos por cuenta: aislamiento, cambio de proyecto, mover, copiar y fallos."""
from __future__ import annotations

import pytest

faiss = pytest.importorskip("faiss")
pytest.importorskip("numpy")

from app import proyectos, vectores as vz
from app.jsonatomico import leer_json
from tests.conftest import requiere_ffmpeg
from tests.test_aislamiento import (DEMO_ID, Instancia, _ids_catalogo, _ids_encontrados,
                                    _texto_de_un_tema)


@pytest.fixture
def inst(tmp_path):
    i = Instancia(tmp_path)
    yield i
    i.cerrar()


def _elegir(c, pid):
    r = c.post("/panel/proyecto", data={"proyecto": str(pid)}, follow_redirects=False)
    assert r.status_code == 303
    return r


def _nuevo_proyecto(inst, cuenta, nombre):
    c = inst.cuentas[cuenta]
    assert c.post("/panel/proyectos", data={"nombre": nombre}, follow_redirects=False).status_code == 303
    return next(p for p in inst.almacen.proyectos_de(inst.ids[cuenta]) if p.nombre == nombre)


@pytest.fixture
def dos(inst, video_corto):
    """Ana con dos proyectos, una entrevista procesada en cada uno."""
    ana = inst.cuentas["ana"]
    p1 = inst.almacen.proyecto_inicial(inst.ids["ana"])
    a = inst.subir("ana", video_corto, "Ana Pérez")
    p2 = _nuevo_proyecto(inst, "ana", "Segundo")
    b = inst.subir("ana", video_corto, "Berta Gil")
    inst.procesar()
    assert a.proyecto_id == p1.id and b.proyecto_id == p2.id
    _elegir(ana, p1.id)
    return inst, ana, p1, p2, inst.almacen.subida(a.id), inst.almacen.subida(b.id)


@requiere_ffmpeg
def test_catalogo_busqueda_y_cache_aislados_por_proyecto(dos):
    inst, ana, p1, p2, a, b = dos
    qa, _ = _texto_de_un_tema(inst.ajustes, a.interview_id)
    qb, _ = _texto_de_un_tema(inst.ajustes, b.interview_id)

    assert _ids_catalogo(ana) == {a.interview_id}
    assert _ids_encontrados(ana, qa) == {a.interview_id}
    assert b.interview_id not in _ids_encontrados(ana, qb)        # otro proyecto: nunca
    assert ana.get(f"/entrevista/{b.interview_id}").status_code == 404
    assert ana.get(f"/videos/{b.interview_id}").status_code == 404
    assert "Berta Gil" not in ana.get("/resultados", params={"q": qb}).text

    _elegir(ana, p2.id)
    assert _ids_catalogo(ana) == {b.interview_id}
    assert _ids_encontrados(ana, qa) & {a.interview_id} == set()   # la caché de p1 no se cuela
    assert _ids_encontrados(ana, qb) == {b.interview_id}
    assert ana.get(f"/entrevista/{a.interview_id}").status_code == 404
    claves = {k[0] for k in inst.buscador._cache}
    assert {p1.id, p2.id} <= claves

    # Lista del panel: solo el proyecto pedido; uno ajeno o inexistente da 404.
    assert [s["id"] for s in ana.get("/panel/api/subidas", params={"proyecto": p1.id}).json()] == [a.id]
    assert [s["id"] for s in ana.get("/panel/api/subidas").json()] == [b.id]
    otro = inst.almacen.proyecto_inicial(inst.ids["bea"])
    assert ana.get("/panel/api/subidas", params={"proyecto": otro.id}).status_code == 404


@requiere_ffmpeg
def test_proyecto_sin_resultados_no_cae_en_la_demo(dos):
    inst, ana, *_ = dos
    vacio = _nuevo_proyecto(inst, "ana", "Vacío")
    assert _ids_catalogo(ana) == set()
    assert ana.get("/api/buscar", params={"q": "Pilar"}).json()["cortes"] == []
    assert DEMO_ID not in ana.get("/resultados").text
    assert ana.get("/api/plan").json()["tramos"] == []
    assert ana.get("/api/busqueda").json()["n_cortes"] == 0
    # Con el buscador caído tampoco aparece la demo.
    inst.buscador.motivo_no_disponible = lambda: "apagado"
    assert DEMO_ID not in ana.get("/resultados", params={"q": "mar"}).text
    assert vacio.id in {p.id for p in inst.almacen.proyectos_de(inst.ids["ana"])}


@requiere_ffmpeg
def test_ids_ajenos_en_la_sesion_y_en_formularios(dos, video_corto):
    inst, ana, p1, *_ = dos
    ajeno = inst.almacen.proyecto_inicial(inst.ids["bea"])
    assert ana.post("/panel/proyecto", data={"proyecto": str(ajeno.id)}).status_code == 404
    assert ana.post("/panel/proyecto", data={"proyecto": "999"}).status_code == 404
    # Subir a un proyecto ajeno se rechaza y no crea nada.
    with open(video_corto, "rb") as f:
        r = ana.post("/panel/subir", data={"persona": "X", "idioma": "gl", "proyecto_id": str(ajeno.id)},
                     files={"video": ("v.mp4", f, "video/mp4")})
    assert r.status_code == 400
    assert all(s.persona != "X" for s in inst.almacen.subidas_de(inst.ids["ana"]))
    r = ana.post("/panel/subidas/iniciar", json={"persona": "X", "idioma": "gl", "nombre": "v.mp4",
                                                 "tamano": 10, "proyecto_id": ajeno.id})
    assert r.status_code == 400
    # Un id de proyecto falso en la sesión vuelve al proyecto inicial.
    sesion: dict = {proyectos.SESION_PROYECTO: ajeno.id}
    assert proyectos.proyecto_de_sesion(sesion, inst.almacen, inst.ids["ana"]).id == p1.id


@requiere_ffmpeg
def test_mover_entre_proyectos(dos):
    inst, ana, p1, p2, a, b = dos
    qa, _ = _texto_de_un_tema(inst.ajustes, a.interview_id)
    assert a.interview_id in _ids_encontrados(ana, qa)             # deja la consulta en caché
    r = ana.post("/panel/mover", data={"subida": [str(a.id)], "destino": str(p2.id), "accion": "mover"},
                 follow_redirects=False)
    assert r.status_code == 303
    movida = inst.almacen.subida(a.id)
    assert movida.proyecto_id == p2.id and movida.estado == "categorizado"
    assert movida.interview_id == a.interview_id
    assert _ids_catalogo(ana) == set()
    assert a.interview_id not in _ids_encontrados(ana, qa)         # ni resultados viejos
    _elegir(ana, p2.id)
    assert _ids_catalogo(ana) == {a.interview_id, b.interview_id}
    assert a.interview_id in _ids_encontrados(ana, qa)
    # Sin llamadas externas y con los vectores intactos.
    assert {i for i, _, _ in inst.almacen.vectores(p2.id)} >= {
        i for i, _, _ in inst.almacen.vectores(p2.id) if i.startswith(a.interview_id)}
    assert faiss.read_index(str(vz.carpeta_indice(inst.ajustes, p1.id) / "temas.faiss")).ntotal == 0


@requiere_ffmpeg
def test_copiar_crea_una_entrevista_independiente(dos):
    inst, ana, p1, p2, a, b = dos
    llamadas = inst.app.state.cola.enviar_vectores.llamadas if hasattr(
        inst.app.state.cola.enviar_vectores, "llamadas") else None
    r = ana.post("/panel/mover", data={"subida": [str(a.id)], "destino": str(p2.id), "accion": "copiar"},
                 follow_redirects=False)
    assert r.status_code == 303
    copia = next(s for s in inst.almacen.subidas_de(inst.ids["ana"], p2.id) if s.persona == "Ana Pérez")
    assert copia.id != a.id and copia.interview_id != a.interview_id
    assert copia.estado == "categorizado"
    raiz = inst.ajustes.subidas_ruta
    assert (raiz / "videos" / copia.video).is_file()
    assert (raiz / "transcripciones" / f"{copia.interview_id}.json").is_file()
    temas = leer_json(raiz / "temas.json", [])
    assert any(t["interview_id"] == copia.interview_id for t in temas)
    ids_copia = {i for i, _, _ in inst.almacen.vectores(p2.id) if i.startswith(copia.interview_id + "_")}
    ids_origen = {i for i, _, _ in inst.almacen.vectores(p1.id)}
    assert ids_copia and not ids_copia & ids_origen
    if llamadas is not None:
        assert inst.app.state.cola.enviar_vectores.llamadas == llamadas

    # El original sigue en su proyecto; borrar la copia no lo toca.
    assert _ids_catalogo(ana) == {a.interview_id}
    _elegir(ana, p2.id)
    qc, _ = _texto_de_un_tema(inst.ajustes, copia.interview_id)
    assert copia.interview_id in _ids_encontrados(ana, qc)
    assert ana.post(f"/panel/subidas/{copia.id}/borrar", follow_redirects=False).status_code == 303
    assert inst.almacen.subida(a.id) is not None and (raiz / "videos" / a.video).is_file()
    assert (raiz / "transcripciones" / f"{a.interview_id}.json").is_file()
    assert inst.almacen.errores_integridad() == []


@requiere_ffmpeg
def test_mover_y_copiar_rechazan_lo_ajeno_y_lo_que_esta_en_proceso(dos, video_corto):
    inst, ana, p1, p2, a, b = dos
    ajeno = inst.almacen.proyecto_inicial(inst.ids["bea"])
    for accion in ("mover", "copiar"):
        r = ana.post("/panel/mover", data={"subida": [str(a.id)], "destino": str(ajeno.id), "accion": accion})
        assert r.status_code == 404
    bea = inst.cuentas["bea"]
    for accion in ("mover", "copiar"):
        r = bea.post("/panel/mover", data={"subida": [str(a.id)], "destino": str(ajeno.id), "accion": accion})
        assert r.status_code == 404
    assert inst.almacen.subida(a.id).proyecto_id == p1.id
    inst.almacen.cambiar_estado(a.id, "audio")
    for accion in ("mover", "copiar"):
        r = ana.post("/panel/mover", data={"subida": [str(a.id)], "destino": str(p2.id), "accion": accion})
        assert r.status_code == 400
    assert inst.almacen.subida(a.id).proyecto_id == p1.id
    assert len(inst.almacen.subidas_de(inst.ids["ana"])) == 2


@requiere_ffmpeg
def test_fallo_al_reindexar_tras_mover_queda_pendiente_y_la_cola_lo_rehace(dos, monkeypatch):
    inst, ana, p1, p2, a, b = dos
    real = vz.reconstruir_indice

    def falla(*args, **kw):
        raise OSError("disco lleno")

    monkeypatch.setattr(vz, "reconstruir_indice", falla)
    proyectos.mover(inst.ajustes, inst.almacen, inst.ids["ana"], [a.id], p2.id)
    assert inst.almacen.subida(a.id).estado == "indexar"
    assert inst.almacen.subida(a.id).proyecto_id == p2.id
    inst.app.state.buscador.recargar_subidas()
    _elegir(ana, p1.id)
    qa, _ = _texto_de_un_tema(inst.ajustes, a.interview_id)
    assert a.interview_id not in _ids_encontrados(ana, qa)        # el índice desfasado se rechaza
    monkeypatch.setattr(vz, "reconstruir_indice", real)
    inst.procesar()
    assert inst.almacen.subida(a.id).estado == "categorizado"
    _elegir(ana, p2.id)
    assert a.interview_id in _ids_encontrados(ana, qa)


@requiere_ffmpeg
def test_fallo_al_copiar_no_deja_restos(dos, monkeypatch):
    inst, ana, p1, p2, a, b = dos
    raiz = inst.ajustes.subidas_ruta
    antes_videos = sorted(p.name for p in (raiz / "videos").iterdir())
    antes_temas = leer_json(raiz / "temas.json", [])

    def falla(*args, **kw):
        raise RuntimeError("fallo simulado")

    monkeypatch.setattr(inst.almacen, "copiar_subida", falla)
    with pytest.raises(RuntimeError):
        proyectos.copiar(inst.ajustes, inst.almacen, inst.ids["ana"], [a.id], p2.id)
    assert sorted(p.name for p in (raiz / "videos").iterdir()) == antes_videos
    assert leer_json(raiz / "temas.json", []) == antes_temas
    assert len(inst.almacen.subidas_de(inst.ids["ana"])) == 2
    assert inst.almacen.errores_integridad() == []


@requiere_ffmpeg
def test_borrar_proyecto_solo_si_esta_vacio(dos):
    inst, ana, p1, p2, a, b = dos
    assert ana.post(f"/panel/proyectos/{p2.id}/borrar").status_code == 400
    vacio = _nuevo_proyecto(inst, "ana", "Vacío")
    bea = inst.cuentas["bea"]
    assert bea.post(f"/panel/proyectos/{vacio.id}/borrar").status_code == 404
    assert ana.post(f"/panel/proyectos/{vacio.id}/borrar", follow_redirects=False).status_code == 303
    assert inst.almacen.proyecto(vacio.id) is None
    # Tras borrar el activo, la sesión vuelve a un proyecto válido.
    assert ana.get("/panel").status_code == 200


def test_un_proyecto_inicial_por_cuenta(inst):
    for nombre in ("ana", "bea", "carla"):
        ps = inst.almacen.proyectos_de(inst.ids[nombre])
        assert len(ps) == 1
    ids = {inst.almacen.proyecto_inicial(inst.ids[n]).id for n in ("ana", "bea", "carla")}
    assert len(ids) == 3


@requiere_ffmpeg
def test_resultados_usan_el_catalogo_del_proyecto_activo(dos):
    """Regresión: /resultados tomaba el catálogo de la demo y no el del proyecto activo."""
    inst, ana, p1, p2, a, b = dos
    qa, _ = _texto_de_un_tema(inst.ajustes, a.interview_id)
    qb, _ = _texto_de_un_tema(inst.ajustes, b.interview_id)

    html = ana.get("/resultados", params={"q": qa}).text
    assert f"/videos/{a.interview_id}" in html and "Ana Pérez" in html
    assert b.interview_id not in html and "Berta Gil" not in html and DEMO_ID not in html

    _elegir(ana, p2.id)
    html = ana.get("/resultados", params={"q": qb}).text
    assert f"/videos/{b.interview_id}" in html and "Berta Gil" in html
    assert a.interview_id not in html and "Ana Pérez" not in html and DEMO_ID not in html

    # Otra cuenta y la demo no ven nada de Ana.
    for c in (inst.cuentas["bea"], inst.visitante):
        for q in (qa, qb):
            html = c.get("/resultados", params={"q": q}).text
            assert a.interview_id not in html and b.interview_id not in html

    # Un proyecto vacío no cae en la demo, tampoco en el Explorador.
    _nuevo_proyecto(inst, "ana", "Vacío")
    _elegir(ana, next(p for p in inst.almacen.proyectos_de(inst.ids["ana"]) if p.nombre == "Vacío").id)
    for ruta in ("/resultados", "/", "/catalogo"):
        html = ana.get(ruta, params={"q": qa} if ruta == "/resultados" else None).text
        assert DEMO_ID not in html and a.interview_id not in html and b.interview_id not in html, ruta
