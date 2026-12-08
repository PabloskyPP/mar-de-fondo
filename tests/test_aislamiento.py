"""Aislamiento entre cuentas: tres cuentas en la misma instancia y la misma base de datos.

Ninguna cuenta puede listar, ver, reproducir, buscar, reintentar ni borrar lo que subió otra;
la demo es pública (la ve quien no tiene sesión o quien elige verla) y nunca se mezcla con
los proyectos.
"""
from __future__ import annotations

import threading

import pytest

faiss = pytest.importorskip("faiss")
np = pytest.importorskip("numpy")

from fastapi.testclient import TestClient

from app import borrado, busqueda as bq, vectores as vz
from app.config import Ajustes
from app.jsonatomico import leer_json
from app.main import _segmentador_falso, crear_app
from tests.conftest import requiere_ffmpeg, vector_de, Enviar

CONTRASENA = "contrasena-larga"
CLAVES = {"elevenlabs": "sk_eleven_1234ABCD", "openrouter": "sk-or-v1-abcdWXYZ"}
DEMO_ID = "Pilar_Barrientos_Conde_02_2"


def _transcriptor(wav, idioma, clave):
    import json
    from app.config import RAIZ
    return json.loads((RAIZ / "tests/datos/segmentacion/scribe_pilar.json").read_text(encoding="utf-8"))


class Instancia:
    """Una app con tres cuentas, cada una con su propio navegador (cookies), y un visitante."""

    def __init__(self, tmp_path, segmentador=None):
        self.ajustes = Ajustes(_env_file=None, subidas_dir=tmp_path / "subidas", secreto="s",
                               min_libre_bytes=0, cola_automatica=False)
        self.buscador = bq.Buscador(self.ajustes, bq.Corpus.cargar(self.ajustes), vector_de)
        app = crear_app(self.ajustes, buscador=self.buscador, transcriptor=_transcriptor,
                        segmentador=segmentador or _segmentador_falso(self.ajustes),
                        enviar_vectores=Enviar())
        self.principal = TestClient(app)
        self.principal.__enter__()  # arranca el lifespan una vez
        self.app = app
        self.almacen = app.state.almacen
        self.cuentas: dict[str, TestClient] = {}
        self.ids: dict[str, int] = {}
        for nombre in ("ana", "bea", "carla"):
            u = self.almacen.crear_usuario(f"{nombre}@x.org", CONTRASENA)
            c = TestClient(app)
            r = c.post("/panel/entrar", data={"email": f"{nombre}@x.org", "contrasena": CONTRASENA},
                       follow_redirects=False)
            assert r.status_code == 303
            c.post("/panel/claves", data=CLAVES)
            self.cuentas[nombre], self.ids[nombre] = c, u.id
        self.visitante = TestClient(app)

    def cerrar(self):
        self.principal.__exit__(None, None, None)

    def subir(self, cuenta: str, ruta, persona: str):
        with open(ruta, "rb") as f:
            r = self.cuentas[cuenta].post("/panel/subir", data={"persona": persona, "idioma": "gl"},
                                          files={"video": (ruta.name, f, "video/mp4")}, follow_redirects=False)
        assert r.status_code == 303, r.text
        return next(s for s in self.almacen.subidas_de(self.ids[cuenta]) if s.persona == persona)

    def procesar(self):
        self.app.state.cola.procesar_pendientes()


@pytest.fixture
def inst(tmp_path):
    i = Instancia(tmp_path)
    yield i
    i.cerrar()


def _ids_catalogo(c: TestClient) -> set[str]:
    return {e["interview_id"] for e in c.get("/api/entrevistas").json()}


def _texto_de_un_tema(ajustes, interview_id):
    tema = next(t for t in leer_json(ajustes.subidas_ruta / "temas.json", [])
                if t["interview_id"] == interview_id)
    return vz.texto_tema(tema), tema["id"]


def _ids_encontrados(c: TestClient, q: str) -> set[str]:
    r = c.get("/api/buscar", params={"q": q})
    assert r.status_code == 200, r.text
    return {x["interview_id"] for x in r.json()["cortes"]}


@requiere_ffmpeg
def test_mismo_nombre_en_dos_cuentas_no_choca(inst, video_corto):
    a = inst.subir("ana", video_corto, "Ana Pérez")
    b = inst.subir("bea", video_corto, "Ana Pérez")
    assert a.proyecto_id != b.proyecto_id
    assert a.interview_id == f"p{a.proyecto_id}_Ana_Perez"
    assert b.interview_id == f"p{b.proyecto_id}_Ana_Perez"
    inst.procesar()
    assert inst.almacen.subida(a.id).estado == inst.almacen.subida(b.id).estado == "categorizado"
    ids_a = {i for i, _, _ in inst.almacen.vectores(a.proyecto_id)}
    ids_b = {i for i, _, _ in inst.almacen.vectores(b.proyecto_id)}
    assert ids_a and ids_b and not ids_a & ids_b
    videos = sorted(p.name for p in (inst.ajustes.subidas_ruta / "videos").iterdir())
    assert videos == [f"{a.interview_id}.mp4", f"{b.interview_id}.mp4"]


@requiere_ffmpeg
def test_listar_ver_y_reproducir_solo_lo_propio(inst, video_corto):
    a = inst.subir("ana", video_corto, "Ana Pérez")
    inst.procesar()
    iid = a.interview_id

    # En su proyecto, Ana ve lo suyo y no la demo (no se mezclan).
    assert _ids_catalogo(inst.cuentas["ana"]) == {iid}
    assert DEMO_ID in _ids_catalogo(inst.visitante)          # la demo es de todos
    for otro in (inst.cuentas["bea"], inst.cuentas["carla"], inst.visitante):
        assert iid not in _ids_catalogo(otro)
        assert "Ana Pérez" not in otro.get("/catalogo").text
        assert "Ana Pérez" not in otro.get("/").text
        assert otro.get(f"/entrevista/{iid}").status_code == 404
        assert otro.get(f"/videos/{iid}").status_code == 404
        assert otro.head(f"/videos/{iid}").status_code == 404
        assert iid not in {v["interview_id"] for v in otro.get("/api/videos").json()}
    assert inst.visitante.get(f"/entrevista/{DEMO_ID}").status_code == 200

    ana = inst.cuentas["ana"]
    assert "Ana Pérez" in ana.get("/catalogo").text
    assert ana.get(f"/entrevista/{iid}").status_code == 200
    assert ana.get(f"/videos/{iid}").status_code == 200

    # Si elige ver la demo, ve la demo y no lo suyo.
    assert ana.post("/panel/proyecto", data={"proyecto": "demo", "volver": "/catalogo"},
                    follow_redirects=False).status_code == 303
    assert DEMO_ID in _ids_catalogo(ana) and iid not in _ids_catalogo(ana)
    ana.post("/panel/proyecto", data={"proyecto": str(a.proyecto_id)})
    assert _ids_catalogo(ana) == {iid}

    # Al salir, la cookie deja de valer: ya no se ve.
    ana.post("/panel/salir")
    assert ana.get(f"/entrevista/{iid}").status_code == 404


@requiere_ffmpeg
def test_busquedas_identicas_y_cache_no_mezclan_cuentas(inst, video_corto):
    a = inst.subir("ana", video_corto, "Ana Pérez")
    inst.procesar()
    q, _ = _texto_de_un_tema(inst.ajustes, a.interview_id)

    # Primero la dueña (queda en caché), luego las demás con la misma consulta.
    assert a.interview_id in _ids_encontrados(inst.cuentas["ana"], q)
    for otro in (inst.cuentas["bea"], inst.cuentas["carla"], inst.visitante):
        assert a.interview_id not in _ids_encontrados(otro, q)
        assert a.interview_id not in otro.get("/resultados", params={"q": q}).text
    # Y al revés: una consulta en caché de otra cuenta no tapa lo propio.
    assert a.interview_id in _ids_encontrados(inst.cuentas["ana"], q)
    assert {k[0] for k in inst.buscador._cache} == {inst.ids["ana"], inst.ids["bea"], inst.ids["carla"], None}


@requiere_ffmpeg
def test_ids_ajenos_en_reintentar_y_borrar(inst, video_corto):
    a = inst.subir("ana", video_corto, "Ana Pérez")
    inst.almacen.cambiar_estado(a.id, "error", "x")
    for otro in (inst.cuentas["bea"], inst.cuentas["carla"]):
        assert otro.post(f"/panel/subidas/{a.id}/reintentar", follow_redirects=False).status_code == 404
        assert otro.post(f"/panel/subidas/{a.id}/borrar", follow_redirects=False).status_code == 404
        assert otro.post("/panel/subidas/999999/borrar", follow_redirects=False).status_code == 404
        assert all(s.id != a.id for s in inst.almacen.subidas_de(inst.ids["bea"]))
        assert a.id not in {s["id"] for s in otro.get("/panel/api/subidas").json()}
    for ruta in (f"/panel/subidas/{a.id}/reintentar", f"/panel/subidas/{a.id}/borrar"):
        r = inst.visitante.post(ruta, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/panel/entrar"
    s = inst.almacen.subida(a.id)
    assert s is not None and s.estado == "error"
    assert (inst.ajustes.subidas_ruta / "videos" / a.video).is_file()


@requiere_ffmpeg
def test_borrar_quita_todo_es_repetible_y_no_toca_a_otros(inst, video_corto):
    a = inst.subir("ana", video_corto, "Ana Pérez")
    b = inst.subir("bea", video_corto, "Ana Pérez")
    inst.procesar()
    raiz = inst.ajustes.subidas_ruta
    q, _ = _texto_de_un_tema(inst.ajustes, a.interview_id)
    assert a.interview_id in _ids_encontrados(inst.cuentas["ana"], q)   # deja la consulta en caché

    ana = inst.cuentas["ana"]
    assert ana.post(f"/panel/subidas/{a.id}/borrar", follow_redirects=False).status_code == 303
    assert ana.post(f"/panel/subidas/{a.id}/borrar", follow_redirects=False).status_code == 404

    assert inst.almacen.subida(a.id) is None and inst.almacen.vectores(a.proyecto_id) == []
    assert inst.almacen.errores_integridad() == []
    assert not (raiz / "videos" / a.video).exists()
    assert not (raiz / "transcripciones" / f"{a.interview_id}.json").exists()
    assert not list((raiz / "segmentacion").glob(f"{a.interview_id}*"))
    for nombre in ("temas.json", "historias.json"):
        assert not any(x["interview_id"] == a.interview_id for x in leer_json(raiz / nombre, []))
    assert a.interview_id not in leer_json(raiz / "video_mapping.json", {})["interviews"]
    assert a.interview_id not in leer_json(raiz / "manifest_corpus.json", {}).get("input_provenance", {})
    carpeta = vz.carpeta_indice(inst.ajustes, a.proyecto_id)
    assert faiss.read_index(str(carpeta / "temas.faiss")).ntotal == 0
    assert a.interview_id not in _ids_catalogo(ana)
    assert ana.get(f"/entrevista/{a.interview_id}").status_code == 404
    assert a.interview_id not in _ids_encontrados(ana, q)                # la caché no lo resucita

    # Lo de Bea (mismo nombre visible) sigue entero.
    bea = inst.cuentas["bea"]
    assert inst.almacen.subida(b.id).estado == "categorizado"
    assert (raiz / "videos" / b.video).is_file()
    assert bea.get(f"/entrevista/{b.interview_id}").status_code == 200
    qb, _ = _texto_de_un_tema(inst.ajustes, b.interview_id)
    assert b.interview_id in _ids_encontrados(bea, qb)

    # La cola no regenera lo borrado.
    inst.procesar()
    assert not (raiz / "transcripciones" / f"{a.interview_id}.json").exists()
    assert a.interview_id not in _ids_catalogo(ana)


@requiere_ffmpeg
def test_borrados_concurrentes_solo_uno_borra(inst, video_corto):
    a = inst.subir("ana", video_corto, "Ana Pérez")
    inst.procesar()
    resultados = []
    hilos = [threading.Thread(target=lambda: resultados.append(
        borrado.borrar_entrevista(inst.ajustes, inst.almacen, a.id, inst.ids["ana"]))) for _ in range(5)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(10)
    assert sum(r is not None for r in resultados) == 1
    assert inst.almacen.subida(a.id) is None


@requiere_ffmpeg
def test_borrar_mientras_la_cola_procesa_no_deja_restos(tmp_path, video_corto):
    """El panel borra justo cuando la cola está segmentando: lo que la cola escriba después se limpia."""
    estado = {}

    class Segmentador:
        def __init__(self, real):
            self.real = real

        def __call__(self, scribe, subida, clave):
            borrado.borrar_entrevista(estado["inst"].ajustes, estado["inst"].almacen, subida.id, subida.usuario_id)
            return self.real(scribe, subida, clave)    # escribe capítulos de una subida ya borrada

    aj = Ajustes(_env_file=None, subidas_dir=tmp_path / "subidas")
    inst = Instancia(tmp_path, Segmentador(_segmentador_falso(aj)))
    estado["inst"] = inst
    try:
        a = inst.subir("ana", video_corto, "Ana Pérez")
        inst.procesar()
        raiz = inst.ajustes.subidas_ruta
        assert inst.almacen.subida(a.id) is None
        assert not any(x["interview_id"] == a.interview_id for x in leer_json(raiz / "temas.json", []))
        assert not (raiz / "transcripciones" / f"{a.interview_id}.json").exists()
        assert not list((raiz / "segmentacion").glob(f"{a.interview_id}*"))
        assert inst.almacen.vectores() == []
        assert a.interview_id not in _ids_catalogo(inst.cuentas["ana"])
    finally:
        inst.cerrar()


def test_subidas_repetidas_y_huerfanas_no_las_ve_nadie(tmp_path):
    """Ficheros de una entrevista sin fila en la base (restos) no aparecen para nadie."""
    from app.jsonatomico import escribir_json
    inst = Instancia(tmp_path)
    try:
        raiz = inst.ajustes.subidas_ruta
        escribir_json(raiz / "video_mapping.json",
                      {"interviews": {"u9_Fantasma": {"speaker": "Fantasma", "video_path": "u9_Fantasma.mp4"}}})
        inst.app.state.refrescar()
        for c in (*inst.cuentas.values(), inst.visitante):
            assert "u9_Fantasma" not in _ids_catalogo(c)
            assert c.get("/entrevista/u9_Fantasma").status_code == 404
    finally:
        inst.cerrar()


def test_claves_ajenas_y_cuentas_inexistentes(tmp_path):
    inst = Instancia(tmp_path)
    try:
        with pytest.raises(ValueError):
            inst.almacen.crear_subida(999, "u999_X", "X", "gl", "x.mp4")   # FOREIGN KEY activa
        assert inst.almacen.errores_integridad() == []
        # Una sesión de una cuenta que ya no existe no da acceso a nada.
        ana = inst.cuentas["ana"]
        with inst.almacen._conexion() as con:
            con.execute("DELETE FROM proyectos WHERE usuario_id = ?", (inst.ids["ana"],))
            con.execute("DELETE FROM usuarios WHERE id = ?", (inst.ids["ana"],))
        assert ana.get("/panel", follow_redirects=False).status_code == 303
        assert DEMO_ID in _ids_catalogo(ana)
    finally:
        inst.cerrar()


def _a_formato_antiguo(inst, subida, viejo):
    """Deja una subida como antes del aislamiento: id sin prefijo e índice global compartido."""
    import shutil
    from app import migracion
    t = migracion._traductor(subida.interview_id, viejo)
    migracion._migrar_ficheros(inst.ajustes, subida.interview_id, viejo, t)
    migracion._migrar_bd(inst.almacen, subida.id, viejo, t)
    shutil.rmtree(vz.carpeta_indice(inst.ajustes, subida.proyecto_id), ignore_errors=True)
    with inst.almacen._conexion() as con:   # sin proyecto, como antes de los proyectos
        con.execute("UPDATE subidas SET proyecto_id = NULL WHERE id = ?", (subida.id,))


@requiere_ffmpeg
def test_migracion_de_subidas_antiguas(tmp_path, video_corto):
    from app.migracion import migrar_subidas
    inst = Instancia(tmp_path)
    a = inst.subir("ana", video_corto, "Ana Pérez")
    b = inst.subir("bea", video_corto, "Bea Gil")
    inst.procesar()
    vectores_a = sorted(v for _, _, v in inst.almacen.vectores(a.proyecto_id))
    _a_formato_antiguo(inst, a, "Ana_Perez")
    _a_formato_antiguo(inst, b, "Bea_Gil")
    raiz = inst.ajustes.subidas_ruta
    (inst.ajustes.indice_subidas_ruta / "temas.faiss").write_bytes(b"viejo")
    assert inst.almacen.subida(a.id).interview_id == "Ana_Perez"
    assert (raiz / "transcripciones" / "Ana_Perez.json").exists()
    inst.cerrar()

    # Al arrancar se migra: cada subida conserva su dueña, entra en el proyecto inicial de su
    # cuenta y vuelve a verse, buscarse y reproducirse. Los ids antiguos pasan a u<cuenta>_….
    ajustes = Ajustes(_env_file=None, subidas_dir=tmp_path / "subidas", secreto="s",
                      min_libre_bytes=0, cola_automatica=False)
    buscador = bq.Buscador(ajustes, bq.Corpus.cargar(ajustes), vector_de)
    app = crear_app(ajustes, buscador=buscador, transcriptor=_transcriptor,
                    segmentador=_segmentador_falso(ajustes), enviar_vectores=Enviar())
    with TestClient(app):
        almacen = app.state.almacen
        a = almacen.subida(a.id)
        b = almacen.subida(b.id)
        assert a.interview_id == f"u{a.usuario_id}_Ana_Perez" and b.interview_id == f"u{b.usuario_id}_Bea_Gil"
        assert a.usuario_id == inst.ids["ana"]
        assert a.proyecto_id == almacen.proyecto_inicial(a.usuario_id).id
        assert b.proyecto_id == almacen.proyecto_inicial(b.usuario_id).id
        assert sorted(v for _, _, v in almacen.vectores(a.proyecto_id)) == vectores_a
        assert all(i.startswith(f"{a.interview_id}_") for i, _, _ in almacen.vectores(a.proyecto_id))
        assert almacen.errores_integridad() == []
        assert not (raiz / "transcripciones" / "Ana_Perez.json").exists()
        assert (raiz / "transcripciones" / f"{a.interview_id}.json").exists()
        assert not (ajustes.indice_subidas_ruta / "temas.faiss").exists()
        assert faiss.read_index(str(vz.carpeta_indice(ajustes, a.proyecto_id) / "temas.faiss")).ntotal > 0
        temas = leer_json(raiz / "temas.json", [])
        assert {t["interview_id"] for t in temas} == {a.interview_id, b.interview_id}
        assert all(t["id"].startswith(t["interview_id"] + "_seg") for t in temas)

        ana, bea = TestClient(app), TestClient(app)
        for c, n in ((ana, "ana"), (bea, "bea")):
            c.post("/panel/entrar", data={"email": f"{n}@x.org", "contrasena": CONTRASENA})
        assert a.interview_id in _ids_catalogo(ana) and a.interview_id not in _ids_catalogo(bea)
        assert ana.get(f"/entrevista/{a.interview_id}").status_code == 200
        assert ana.get(f"/videos/{a.interview_id}").status_code == 200
        assert bea.get(f"/videos/{a.interview_id}").status_code == 404
        q, _ = _texto_de_un_tema(ajustes, a.interview_id)
        assert a.interview_id in _ids_encontrados(ana, q)
        assert a.interview_id not in _ids_encontrados(bea, q)

        # Repetirla no cambia nada.
        assert migrar_subidas(ajustes, almacen) == []
