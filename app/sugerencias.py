"""Sugerencias de búsqueda de cada proyecto, sacadas de su contenido real.

Se toman los temas de las entrevistas (los más repetidos primero) y, si no bastan, los títulos de
sus capítulos. Se guardan en memoria por ámbito (demo o proyecto) y se invalidan cuando cambia el
contenido indexado: al terminar de procesar, al borrar, mover o copiar entrevistas y en cualquier
reconstrucción de un índice (``vectores.reconstruir_indice`` llama a ``marcar_cambio``), venga de la
cola, del panel o de la migración.
"""

from __future__ import annotations

import threading
import unicodedata
from collections import Counter
from typing import Callable, Iterable

from .catalogo import Entrevista

MIN_SUGERENCIAS = 3
MAX_SUGERENCIAS = 6
MAX_CARACTERES = 60


def _clave(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.casefold().strip())
    return "".join(c for c in t if not unicodedata.combining(c))


def calcular(entrevistas: Iterable[Entrevista], maximo: int = MAX_SUGERENCIAS) -> list[str]:
    """Hasta ``maximo`` sugerencias distintas: temas por frecuencia y luego títulos de capítulos."""
    entrevistas = list(entrevistas)
    vistas: dict[str, str] = {}

    def candidatos(textos: Iterable[str]) -> list[str]:
        cuenta: Counter = Counter()
        forma: dict[str, str] = {}
        for t in textos:
            t = " ".join((t or "").split())
            if not t or len(t) > MAX_CARACTERES:
                continue
            k = _clave(t)
            cuenta[k] += 1
            forma.setdefault(k, t)
        return [forma[k] for k, _n in sorted(cuenta.items(), key=lambda kv: (-kv[1], kv[0]))]

    temas = candidatos(t for e in entrevistas for t in e.temas)
    capitulos = candidatos(c.titulo for e in entrevistas for c in e.capitulos)
    for t in temas + capitulos:
        if len(vistas) >= maximo:
            break
        vistas.setdefault(_clave(t), t)
    return list(vistas.values())


_version = 0
_cerrojo_version = threading.Lock()


def marcar_cambio() -> None:
    """El contenido indexado cambió (en cualquier proceso del servidor): las cachés caducan."""
    global _version
    with _cerrojo_version:
        _version += 1


def version() -> int:
    with _cerrojo_version:
        return _version


class CacheSugerencias:
    def __init__(self) -> None:
        self._datos: dict[object, list[str]] = {}
        self._cerrojo = threading.Lock()
        self._generacion = 0

    def obtener(self, clave: object, calcular_fn: Callable[[], list[str]]) -> list[str]:
        clave = (version(), clave)
        with self._cerrojo:
            if clave in self._datos:
                return self._datos[clave]
            generacion = self._generacion
        valor = calcular_fn()
        with self._cerrojo:
            # Si se invalidó mientras se calculaba, el resultado puede ser viejo: no se guarda.
            if generacion == self._generacion and clave[0] == version():
                self._datos[clave] = valor
        return valor

    def invalidar(self) -> None:
        with self._cerrojo:
            self._generacion += 1
            self._datos.clear()
