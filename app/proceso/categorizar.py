"""Capítulos e historias con un modelo de OpenRouter.

Puerto de ``docs/superpowers/referencia/paquete_segmentacion`` (01_frases, 02_segmentar
y 03_resolver), sin la parte de la API de Anthropic.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import httpx
import jsonschema

from ..config import Ajustes
from ..jsonatomico import escribir_json, leer_json_valido
from ..subidas import Subida
from . import salida
from .audio import ErrorProceso

log = logging.getLogger("mardefondo.categorizar")

PROMPTS = Path(__file__).resolve().parent / "prompts"
PROMPT_VERSION = "segmentacion-api-v1-gl"
PROCESSOR_VERSION = "panel-1.0"

NO_DISPONIBLE = "OpenRouter no está disponible ahora; inténtalo más tarde"

# Mensajes de chat -> texto de la respuesta (JSON).
Llamada = Callable[[list[dict]], str]

_FIN_FRASE = re.compile(r'[.?!…]["»”]?$')
_EVENTO_AUDIO = re.compile(r"\s*\[[^\]]*\]\s*")
# Campos opcionales: el esquema los exige (nullable); al guardar se omiten si son null.
_OPCIONALES = {"stories": "confidence", "entities": "note"}


def _esquema() -> dict:
    return json.loads((PROMPTS / "anotaciones.schema.json").read_text(encoding="utf-8"))


def _prompt() -> str:
    return (PROMPTS / "segmentacion_gl.md").read_text(encoding="utf-8")


# --- Frases ---------------------------------------------------------------------

def frases_desde_scribe(scribe: dict) -> list[dict]:
    """Divide la transcripción de Scribe en frases numeradas: [{id, start, end, text}]."""
    frases: list[dict] = []
    actual: list[dict] = []

    def cerrar() -> None:
        palabras = [w for w in actual if w["type"] != "spacing"]
        if palabras:
            frases.append({
                "id": len(frases) + 1,
                "start": round(palabras[0]["start"], 2),
                "end": round(palabras[-1]["end"], 2),
                "text": "".join(w["text"] for w in actual).strip(),
            })
        actual.clear()

    for w in scribe.get("words", []):
        if w["type"] == "audio_event" and actual and actual[-1]["type"] == "spacing":
            cerrar()
        actual.append(w)
        if w["type"] == "audio_event" or (w["type"] == "word" and _FIN_FRASE.search(w["text"])):
            cerrar()
    cerrar()
    return frases


# --- Validación -----------------------------------------------------------------

def _con_opcionales(a: dict) -> dict:
    """Copia con los opcionales ausentes puestos a null (para validar contra el esquema)."""
    a = json.loads(json.dumps(a))
    for clave, campo in _OPCIONALES.items():
        for item in a.get(clave, []) if isinstance(a, dict) else []:
            if isinstance(item, dict):
                item.setdefault(campo, None)
    return a


def _sin_nulls(a: dict) -> dict:
    for clave, campo in _OPCIONALES.items():
        for item in a.get(clave, []):
            if item.get(campo) is None:
                item.pop(campo, None)
    return a


def _errores_esquema(a: dict) -> list[str]:
    v = jsonschema.Draft202012Validator(_esquema())
    return [f"esquema: {'/'.join(map(str, e.absolute_path)) or '(raíz)'}: {e.message}"
            for e in sorted(v.iter_errors(a), key=lambda e: list(map(str, e.absolute_path)))]


def _errores_locales(a: dict, frases: list[dict]) -> list[str]:
    S = {s["id"]: s for s in frases}
    errs: list[str] = []

    def rango_malo(i, j):
        return i not in S or j not in S or i > j

    prev = None
    for n, s in enumerate(a["segments"], 1):
        if rango_malo(s["from"], s["to"]):
            errs.append(f"tramo {n}: rango inválido {s['from']}-{s['to']} (ids válidos 1-{len(S)}, from <= to)")
        if prev is not None and s["from"] != prev + 1:
            errs.append(f"hueco/solape entre tramo {n-1} (hasta {prev}) y tramo {n} (desde {s['from']}): "
                        f"el tramo {n} debe empezar en {prev + 1}")
        prev = s["to"]
    # Fuera de los tramos solo puede haber eventos de audio.
    if a["segments"]:
        c_from, c_to = a["segments"][0]["from"], a["segments"][-1]["to"]
        for s in frases:
            if (s["id"] < c_from or s["id"] > c_to) and not _EVENTO_AUDIO.fullmatch(s["text"]):
                errs.append(f"la frase hablada {s['id']} queda fuera de los tramos "
                            f"(cubren {c_from}-{c_to}); deben cubrir de la primera a la última frase hablada")
    for n, h in enumerate(a["stories"], 1):
        if not h["sources"]:
            errs.append(f"historia {n}: sin fuentes")
        for r in h["sources"]:
            if len(r) != 2 or rango_malo(r[0], r[1]):
                errs.append(f"historia {n}: fuente inválida {r}")
    for e in a["entities"]:
        for k in e["sentences"]:
            if k not in S:
                errs.append(f"entidad «{e['name']}»: la frase {k} no existe")
            elif e["name"].lower() not in S[k]["text"].lower():
                errs.append(f"entidad «{e['name']}» no aparece literal en la frase {k}: «{S[k]['text']}»")
    return errs


def errores_anotacion(anotacion: dict, frases: list[dict]) -> list[str]:
    """Errores del esquema y de las reglas locales (vacío si todo va bien)."""
    errs = _errores_esquema(_con_opcionales(anotacion))
    return errs or _errores_locales(anotacion, frases)


# --- Petición al modelo ----------------------------------------------------------

def _mensaje_usuario(frases: list[dict], interview_id: str, duracion: float) -> str:
    lineas = [f"[{s['id']}] ({int(s['start'] // 60):02d}:{int(s['start'] % 60):02d}) {s['text']}"
              for s in frases]
    return (f"interview_id: {interview_id}\n"
            f"Duración: {int(duracion // 60)}:{int(duracion % 60):02d}\n"
            f"Frases: {len(frases)}\n\n" + "\n".join(lineas))


def pedir_anotacion(frases: list[dict], interview_id: str, duracion: float, llamar: Llamada) -> dict:
    """Pide la anotación al modelo; si no es válida, reintenta una vez con los errores."""
    mensajes = [{"role": "system", "content": _prompt()},
                {"role": "user", "content": _mensaje_usuario(frases, interview_id, duracion)}]
    errs: list[str] = []
    for intento in (1, 2):
        texto = llamar(mensajes)
        try:
            a = json.loads(texto)
        except json.JSONDecodeError as exc:
            errs = [f"JSON inválido: {exc}"]
        else:
            errs = errores_anotacion(a, frases) if isinstance(a, dict) else ["esquema: la raíz no es un objeto"]
            if not errs:
                return _sin_nulls(a)
        if intento == 1:
            mensajes = mensajes + [
                {"role": "assistant", "content": texto},
                {"role": "user", "content": (
                    "Tu respuesta no pasa la validación automática. Errores:\n"
                    + "\n".join(f"- {e}" for e in errs[:50])
                    + "\n\nDevuelve el JSON completo corregido, con las mismas reglas.")},
            ]
    raise ErrorProceso(f"El modelo devolvió capítulos no válidos: {errs[0]}")


# --- Resolver: rangos de frases -> registros con tiempos ---------------------------

def resolver(anotacion: dict, frases: list[dict], interview_id: str, persona: str,
             idioma: str) -> tuple[list[dict], list[dict]]:
    """Devuelve (temas, historias) con el formato de ``datos/demo``."""
    S = {s["id"]: s for s in frases}
    fuente = f"{interview_id}.json"
    notas = list(anotacion.get("transcription_notes", []))

    def texto(i: int, j: int) -> str:
        return " ".join(S[k]["text"] for k in range(i, j + 1))

    segmentos = [(n, s) for n, s in enumerate(anotacion["segments"], 1)]
    historias_ids = [f"{interview_id}_hist{n:02d}" for n in range(1, len(anotacion["stories"]) + 1)]

    def solapa(fuentes, a, b) -> bool:
        return any(i <= b and j >= a for i, j in fuentes)

    temas = []
    for n, s in segmentos:
        a, b = s["from"], s["to"]
        entidades = []
        for e in anotacion["entities"]:
            menciones = [{"sentence": k, "start": S[k]["start"], "end": S[k]["end"], "text": S[k]["text"]}
                         for k in e["sentences"] if a <= k <= b]
            if menciones:
                entidades.append({"name": e["name"], "type": e["type"], "literal": True,
                                  **({"note": e["note"]} if e.get("note") else {}),
                                  "mentions": menciones})
        temas.append({
            "id": f"{interview_id}_seg{n:02d}",
            "record_type": "topic",
            "interview_id": interview_id,
            "speaker": persona,
            "language": idioma,
            "title": s["title"],
            "summary": s["summary"],
            "transcript_text": texto(a, b),
            "start": S[a]["start"],
            "end": S[b]["end"],
            "duration_secs": round(S[b]["end"] - S[a]["start"], 2),
            "from_sentence": a,
            "to_sentence": b,
            "entities": entidades,
            "story_ids": [hid for hid, h in zip(historias_ids, anotacion["stories"])
                          if solapa(h["sources"], a, b)],
            "quality_flags": [],
            "transcription_notes": notas,
            "source_json": fuente,
        })

    historias = []
    for hid, h in zip(historias_ids, anotacion["stories"]):
        historias.append({
            "id": hid,
            "record_type": "story",
            "interview_id": interview_id,
            "speaker": persona,
            "language": idioma,
            "title": h["title"],
            "summary": h["summary"],
            "themes": h["themes"],
            "people": h["people"],
            "places": h["places"],
            "approx_date": h["approx_date"],
            "confidence": h.get("confidence"),
            "sources": [{"start": S[i]["start"], "end": S[j]["end"], "from_sentence": i,
                         "to_sentence": j, "transcript_text": texto(i, j)} for i, j in h["sources"]],
            "related_topic_ids": [t["id"] for t in temas if hid in t["story_ids"]],
            "quality_flags": [],
            "transcription_notes": notas,
            "source_json": fuente,
        })
    return temas, historias


# --- OpenRouter --------------------------------------------------------------------

def llamar_openrouter(url: str, modelo: str, clave: str, esquema: dict) -> Llamada:
    def llamar(mensajes: list[dict]) -> str:
        try:
            r = httpx.post(
                url.rstrip("/") + "/chat/completions",
                headers={"Authorization": f"Bearer {clave}"},
                json={
                    "model": modelo,
                    "max_tokens": 32000,
                    "messages": mensajes,
                    "response_format": {"type": "json_schema", "json_schema": {
                        "name": "anotaciones", "strict": True, "schema": esquema}},
                    "provider": {"data_collection": "deny", "zdr": True},
                },
                timeout=600,
            )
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
        try:
            eleccion = r.json()["choices"][0]
            if eleccion.get("finish_reason") == "length":
                raise ErrorProceso("La respuesta del modelo se cortó")
            contenido = eleccion["message"]["content"]
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise ErrorProceso("OpenRouter devolvió una respuesta que no se entiende") from exc
        if not isinstance(contenido, str):  # p. ej. null cuando el modelo se niega
            raise ErrorProceso("El modelo no devolvió texto")
        return contenido

    return llamar


def segmentador_openrouter(ajustes: Ajustes, llamar_factory: Callable[[str], Llamada] | None = None):
    """Segmentador de la cola: anotación (si falta) y capítulos e historias de la subida."""
    esquema = _esquema()
    if llamar_factory is None:
        llamar_factory = lambda clave: llamar_openrouter(  # noqa: E731
            ajustes.openrouter_url, ajustes.modelo_segmentacion, clave, esquema)

    def segmentar(scribe: dict, subida: Subida, clave: str) -> tuple[list[dict], list[dict]]:
        iid = subida.interview_id
        carpeta = ajustes.subidas_ruta / "segmentacion"
        ruta_anot = carpeta / f"{iid}.anotacion.json"
        frases = frases_desde_scribe(scribe)
        duracion = scribe.get("audio_duration_secs") or (frases[-1]["end"] if frases else 0)
        anotacion = leer_json_valido(ruta_anot)
        if anotacion is None:
            if not frases:
                raise ErrorProceso("La transcripción no tiene texto")
            escribir_json(carpeta / f"{iid}_frases.json", {
                "interview_id": iid, "source_file": f"{iid}.json",
                "audio_duration_secs": duracion, "sentences": frases})
            anotacion = pedir_anotacion(frases, iid, duracion, llamar_factory(clave))
            escribir_json(ruta_anot, anotacion)
        temas, historias = resolver(anotacion, frases, iid, subida.persona, "gl")
        salida.anadir_capitulos(ajustes, iid, temas, historias, {
            "source_file": f"{iid}.json",
            "audio_duration_secs": duracion,
            "language": "gl",
            "model": ajustes.modelo_segmentacion,
            "processor_version": PROCESSOR_VERSION,
            "prompt_version": PROMPT_VERSION,
            "created_at": datetime.now(timezone.utc).date().isoformat(),
        })
        return temas, historias

    return segmentar
