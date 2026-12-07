#!/usr/bin/env python3
"""Comprueba que los vectores de OpenRouter coinciden con el índice de la demo.

Vectoriza unos temas de ``temas_preparados.json`` con ``app.vectores.pedir_vectores`` (la misma
ruta que usa el buscador) y compara cada uno, por coseno, con su fila de ``temas.faiss``. El índice
de la demo se construyó en local; si OpenRouter sirve vectores distintos (fp16, otra revisión), la
ordenación de la demo empeoraría sin avisar. Falla (código 1) si algún coseno es menor que 0,99.

Hace falta ``MDF_OPENROUTER_CLAVE`` en el entorno (envía unos textos a OpenRouter, fuera de la UE).
Uso: ``MDF_OPENROUTER_CLAVE=... .venv/bin/python scripts/comprobar_vectores_demo.py [N]``
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

UMBRAL = 0.99


def main(n: int = 4) -> int:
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
    fila_de = {m["id"]: m["faiss_row"] for m in mapa}
    indice = faiss.read_index(str(ajustes.indice_ruta / "temas.faiss"))

    # Repartidos por el corpus, no los n primeros (que son de la misma entrevista).
    elegidos = [temas[i * len(temas) // n] for i in range(n)]
    vectores = pedir_vectores([texto_tema(t) for t in elegidos], ajustes.openrouter_clave, ajustes)
    mal = 0
    for t, v in zip(elegidos, vectores):
        guardado = indice.reconstruct(int(fila_de[t["id"]]))
        coseno = float(np.dot(v, guardado) / (np.linalg.norm(v) * np.linalg.norm(guardado)))
        ok = coseno >= UMBRAL
        mal += not ok
        print(f"{'OK ' if ok else 'MAL'} {coseno:.4f}  {t['id']}")
    print("Todos ≥ %.2f" % UMBRAL if not mal else f"{mal} por debajo de {UMBRAL}: no desplegar con embeddings=openrouter")
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 4))
