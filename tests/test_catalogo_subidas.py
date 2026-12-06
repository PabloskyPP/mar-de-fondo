"""El catálogo lee la carpeta de subidas sin tocar nunca la demo."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest

from app.catalogo import cargar_catalogo
from app.config import RAIZ, Ajustes
from app.proceso.salida import anadir_capitulos, registrar_video, ruta_transcripcion

ID = "Proba_Subida"
SCRIBE = RAIZ / "tests" / "datos" / "segmentacion" / "scribe_pilar.json"


def _tema(n: str, inicio: float, fin: float) -> dict:
    return {"id": f"{ID}_seg0{n}", "record_type": "topic", "interview_id": ID,
            "speaker": "Proba Subida", "language": "gl", "title": f"Tema {'AB'[int(n) - 1]}",
            "summary": "Resumo.", "start": inicio, "end": fin}


@pytest.fixture
def ajustes(datos_copia: Path, tmp_path: Path) -> Ajustes:
    return Ajustes(_env_file=None, datos_dir=datos_copia, subidas_dir=tmp_path / "subidas",
                   videos_dir=None, buscador="off")


@pytest.fixture
def subida(ajustes: Ajustes) -> Ajustes:
    destino = ruta_transcripcion(ajustes, ID)
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(SCRIBE, destino)
    registrar_video(ajustes, ID, "Proba Subida", f"{ID}.mov")
    anadir_capitulos(ajustes, ID, [_tema("1", 0, 20), _tema("2", 20, 40)], [],
                     {"model": "m", "processor_version": "v1"})
    return ajustes


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_entrevista_subida_sale_en_el_catalogo(subida: Ajustes):
    cat = cargar_catalogo(subida)
    e = cat.obtener(ID)
    assert e.persona == "Proba Subida"
    assert [c.titulo for c in e.capitulos] == ["Tema A", "Tema B"]
    assert len(e.transcripcion) > 10 and e.procedencia.archivo_transcripcion == f"{ID}.json"
    assert e.procedencia.modelo == "m"
    assert len(cat) == 7


def test_video_de_subida_se_encuentra(subida: Ajustes, monkeypatch):
    monkeypatch.delenv("MDF_VIDEOS_DIR", raising=False)
    v = subida.subidas_ruta / "videos" / f"{ID}.mov"
    v.parent.mkdir(parents=True, exist_ok=True)
    v.write_bytes(b"x")
    estado = cargar_catalogo(subida).estado_video(ID)
    assert estado.disponible and estado.ruta.name == f"{ID}.mov"


def test_demo_no_cambia_y_sha_igual(ajustes: Ajustes):
    ficheros = [ajustes.datos_ruta / "temas_preparados.json", ajustes.datos_ruta / "historias_preparadas.json"]
    antes = [_sha(f) for f in ficheros if f.exists()]
    registrar_video(ajustes, ID, "Proba Subida", f"{ID}.mov")
    anadir_capitulos(ajustes, ID, [_tema("1", 0, 20)], [], {"model": "m"})
    assert [_sha(f) for f in ficheros if f.exists()] == antes


def test_anadir_capitulos_dos_veces_no_duplica(subida: Ajustes):
    anadir_capitulos(subida, ID, [_tema("1", 0, 10), _tema("2", 10, 40)], [], {"model": "m2"})
    e = cargar_catalogo(subida).obtener(ID)
    assert len(e.capitulos) == 2 and e.procedencia.modelo == "m2"


def test_la_demo_manda_en_un_conflicto(ajustes: Ajustes):
    demo = cargar_catalogo(ajustes).todas()[0]
    t = _tema("1", 0, 20) | {"interview_id": demo.interview_id, "title": "Intruso"}
    registrar_video(ajustes, demo.interview_id, "Otra", "otro.mov")
    anadir_capitulos(ajustes, demo.interview_id, [t], [], {})
    e = cargar_catalogo(ajustes).obtener(demo.interview_id)
    assert e.persona == demo.persona and "Intruso" not in [c.titulo for c in e.capitulos]


def test_subida_con_prefijo_de_la_demo_usa_su_transcripcion(ajustes: Ajustes):
    from app.catalogo import buscar_transcripcion
    demo = [e.interview_id for e in cargar_catalogo(ajustes).todas() if e.interview_id.startswith("Pilar")][0]
    propia = ruta_transcripcion(ajustes, f"{demo}_Lopez")
    propia.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(SCRIBE, propia)
    assert buscar_transcripcion(ajustes, f"{demo}_Lopez") == propia
    assert buscar_transcripcion(ajustes, demo).parent == ajustes.transcripciones_ruta


def test_registrar_video_desde_dos_hilos_no_pierde_datos(ajustes: Ajustes):
    import json
    import threading

    def trabajo(prefijo: str):
        for i in range(50):
            registrar_video(ajustes, f"{prefijo}{i}", "P", "v.mov")

    hilos = [threading.Thread(target=trabajo, args=(p,)) for p in ("a", "b")]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    ids = json.loads((ajustes.subidas_ruta / "video_mapping.json").read_text())["interviews"]
    assert len(ids) == 100


def test_temas_que_no_son_lista_se_tratan_como_vacios(ajustes: Ajustes):
    from app.jsonatomico import escribir_json
    escribir_json(ajustes.subidas_ruta / "temas.json", {"raro": 1})
    anadir_capitulos(ajustes, ID, [_tema("1", 0, 20)], [], {})
    assert len(cargar_catalogo(ajustes).obtener(ID).capitulos) == 1
