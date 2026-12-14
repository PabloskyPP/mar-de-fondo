import json
import runpy
from pathlib import Path

import faiss
import numpy as np

from app import vectores
from app.config import Ajustes

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "comprobar_vectores_demo.py"


def _correr(monkeypatch, ruido):
    a = Ajustes(_env_file=None, openrouter_clave="x")
    temas = json.loads((a.datos_ruta / a.temas_archivo).read_text(encoding="utf-8"))
    mapa = {m["id"]: m["faiss_row"] for m in json.loads((a.indice_ruta / "temas_mapa.json").read_text())}
    idx = faiss.read_index(str(a.indice_ruta / "temas.faiss"))
    por_texto = {vectores.texto_tema(t): idx.reconstruct(mapa[t["id"]]) for t in temas}
    rng = np.random.default_rng(0)

    def falso(textos, clave, ajustes, **k):
        v = np.array([por_texto[t] for t in textos]) + ruido * rng.standard_normal((len(textos), 1024))
        return (v / np.linalg.norm(v, axis=1, keepdims=True)).astype("float32")

    monkeypatch.setattr(vectores, "pedir_vectores", falso)
    monkeypatch.setenv("MDF_OPENROUTER_CLAVE", "x")
    return runpy.run_path("scripts/comprobar_vectores_demo.py")["main"]()


def test_script_pasa_con_vectores_casi_iguales(monkeypatch, capsys):
    assert _correr(monkeypatch, 0.001) == 0
    assert "OK" in capsys.readouterr().out


def test_script_falla_con_vectores_ajenos(monkeypatch):
    assert _correr(monkeypatch, 1.0) == 1


def test_script_sin_clave(monkeypatch):
    monkeypatch.delenv("MDF_OPENROUTER_CLAVE", raising=False)
    monkeypatch.chdir("/")  # sin .env a la vista
    assert runpy.run_path(str(SCRIPT))["main"]() == 2
