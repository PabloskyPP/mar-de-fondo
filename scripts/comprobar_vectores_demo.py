#!/usr/bin/env python3
"""Comprueba que los vectores de OpenRouter conservan el orden del índice de la demo.

Vectoriza TODOS los temas de ``temas_preparados.json`` con ``app.vectores.pedir_vectores`` (la
misma ruta que usa el buscador), busca cada uno en ``temas.faiss`` (k=5) y exige que su propia
fila sea el vecino más cercano y que el coseno mínimo con ella sea >= 0,95. El índice de la demo
se construyó en local, y OpenRouter da vectores algo distintos (coseno típico 0,98-0,99), así que
lo que importa es que el orden se conserve. Código 1 si falla.

Hace falta ``MDF_OPENROUTER_CLAVE`` en el entorno (envía los textos a OpenRouter, fuera de la UE).
Uso: ``MDF_OPENROUTER_CLAVE=... .venv/bin/python scripts/comprobar_vectores_demo.py``
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

UMBRAL = 0.95
K = 5


def main() -> int:
    import faiss
    import numpy as np

    from app.config import Ajustes
    from app.vectores import pedir_vectores, texto_tema

    ajustes = Ajustes()
    if not ajustes.openrouter_clave.strip():
        print("Falta MDF_OPENROUTER_CLAVE en el entorno.", file=sys.stderr)
        return 2
    temas = json.loads((ajustes.datos_ruta / ajustes.temas_archivo).read_text(encoding="utf-8"))
    mapa = json.loads((ajustes.indice_ruta / "temas_mapa.json").read_text(encoding="utf-8"))
    fila_de = {m["id"]: int(m["faiss_row"]) for m in mapa}
    indice = faiss.read_index(str(ajustes.indice_ruta / "temas.faiss"))

    vectores = pedir_vectores([texto_tema(t) for t in temas], ajustes.openrouter_clave, ajustes)
    _, vecinos = indice.search(np.ascontiguousarray(vectores, dtype=np.float32), K)
    cosenos, primeros = [], 0
    for t, v, fila in zip(temas, vectores, vecinos):
        propia = fila_de[t["id"]]
        guardado = indice.reconstruct(propia)
        cosenos.append(float(np.dot(v, guardado) / (np.linalg.norm(v) * np.linalg.norm(guardado))))
        primeros += int(fila[0]) == propia
    minimo, media = min(cosenos), sum(cosenos) / len(cosenos)
    print(f"{len(temas)} temas: coseno mínimo {minimo:.4f}, medio {media:.4f}; "
          f"propia fila en primer lugar {primeros}/{len(temas)}")
    if primeros == len(temas) and minimo >= UMBRAL:
        print("OK: el orden se conserva.")
        return 0
    print(f"MAL: hace falta 100 % en primer lugar y coseno mínimo >= {UMBRAL}: no desplegar con embeddings=openrouter")
    return 1


if __name__ == "__main__":
    sys.exit(main())
