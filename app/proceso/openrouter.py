"""Llamada común a OpenRouter: un único sitio para los textos de error (segmentación y vectores)."""

from __future__ import annotations

import logging
from typing import Any, Callable

import httpx

from .audio import ErrorProceso

log = logging.getLogger("mardefondo.openrouter")

NO_DISPONIBLE = "OpenRouter no está disponible ahora; inténtalo más tarde"


def post_openrouter(url: str, clave: str, cuerpo: dict, timeout: float,
                    enviar: Callable[..., Any] | None = None) -> Any:
    """POST con la clave en «Authorization». Devuelve la respuesta si es 200; si no, ErrorProceso.

    ``enviar`` sustituye a ``httpx.post`` (pruebas) y recibe sus mismos argumentos.
    """
    try:
        r = (enviar or httpx.post)(url, headers={"Authorization": f"Bearer {clave}"},
                                   json=cuerpo, timeout=timeout)
    except httpx.HTTPError as exc:
        log.warning("No se pudo conectar con OpenRouter: %r", exc)
        raise ErrorProceso(NO_DISPONIBLE) from exc
    if r.status_code == 401:
        raise ErrorProceso("La clave de OpenRouter no es válida")
    if r.status_code == 402:
        raise ErrorProceso("La cuenta de OpenRouter no tiene saldo")
    if r.status_code != 200:
        log.warning("OpenRouter respondió %s: %s", r.status_code, r.text[:200])
        if r.status_code == 429:
            raise ErrorProceso("OpenRouter: demasiadas peticiones o sin cuota; espera un rato")
        if 400 <= r.status_code < 500:
            raise ErrorProceso("OpenRouter rechazó la petición; avisa al equipo técnico")
        raise ErrorProceso(NO_DISPONIBLE)
    return r
