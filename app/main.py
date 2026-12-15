"""Rutas web, API y acceso a los vídeos de Mar de Fondo.

Arranque local::

    uvicorn app.main:app --reload
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import mimetypes
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlencode, urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.concurrency import run_in_threadpool
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from .busqueda import (DIMENSION, TIPOS, TOLERANCIA_POR_DEFECTO, Buscador, Corpus, ErrorBusqueda,
                       normalizar_tolerancia)
from .catalogo import ORDENES_CATALOGO, Catalogo, Entrevista, cargar_catalogo, ordenar_entrevistas
from . import sugerencias as sug
from .config import RAIZ, Ajustes, obtener_ajustes
from . import trozos
from .migracion import migrar_subidas
from . import proyectos
from .panel import crear_router, url_miniatura
from . import miniaturas
from .proceso.categorizar import segmentador_openrouter
from .proceso.cola import Cola, Segmentador
from .proceso.scribe import Transcriptor, transcribir_scribe
from .subidas import Almacen, Proyecto
from .reproduccion import Plan, construir_plan
from .transcripcion import subtitulos_desde_palabras
from .resultados import (
    Busqueda,
    Corte,
    busqueda_en_directo,
    cargar_busqueda,
    corte_desde_playlist,
    extracto,
    formatear_duracion,
    formatear_fecha,
    formatear_tiempo,
)

log = logging.getLogger("mardefondo")

DIRECTORIO_APP = Path(__file__).resolve().parent
RUTAS_VOLVER_PERMITIDAS = {"/", "/resultados", "/catalogo"}
TRANSCRIPCIONES_DEMO_SUBTITULOS = {
    iid: RAIZ / "tests" / "datos" / "segmentacion" / f"{iid}_scribe_v2_wav_glg_forzado_raw.json"
    for iid in ("Carmen_Vileda_Rey", "Maria_Antelo_Lema", "MariaJesusPensadoPerez",
                "MariaJoseLiresMartinez", "MariaJoseRoa")
}


# ---------------------------------------------------------------------------
# Utilidades de URL
# ---------------------------------------------------------------------------

def iniciales(persona: str) -> str:
    """Hasta dos iniciales del nombre (lo que se ve cuando no hay miniatura)."""
    partes = (persona or "").split()
    return "".join(p[0] for p in partes[:2]).upper() or "?"


def ancla_corte(clip_id: str) -> str:
    return "corte-" + re.sub(r"[^A-Za-z0-9_-]", "-", clip_id)


def tolerancia_de(valor: Any) -> float:
    """Similitud coseno mínima de la URL, recortada a [0, 1]; vacía o inválida = 0.35."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return TOLERANCIA_POR_DEFECTO
    return normalizar_tolerancia(valor)


def url_resultados(q: str = "", ancla: str = "", tipo: str = "", terminos: str = "",
                   tol: float = TOLERANCIA_POR_DEFECTO) -> str:
    params: dict[str, str] = {}
    if q:
        params["q"] = q
        if tipo and tipo != "ambos":
            params["tipo"] = tipo
        if terminos:
            params["terminos"] = terminos
        if tol != TOLERANCIA_POR_DEFECTO:
            params["tol"] = f"{tol:g}"
    url = "/resultados" + (f"?{urlencode(params)}" if params else "")
    return f"{url}#{ancla}" if ancla else url


def terminos_de(texto: str) -> list[str]:
    """Palabras que deben aparecer literalmente: separadas por comas, punto y coma o saltos de línea."""
    vistos: dict[str, None] = {}
    for t in re.split(r"[,;\n]", texto or ""):
        t = t.strip()[:80]
        if t:
            vistos.setdefault(t, None)
    return list(vistos)[:10]


def consulta_de(url: str) -> tuple[str, str, str, float]:
    """(q, tipo, términos, tolerancia) de una URL de resultados, como la que llega en ``volver``."""
    params = parse_qs(urlsplit(url).query)
    q = (params.get("q") or [""])[0].strip()
    tipo = (params.get("tipo") or ["ambos"])[0]
    return (q, tipo if tipo in TIPOS else "ambos", (params.get("terminos") or [""])[0],
            tolerancia_de((params.get("tol") or [""])[0]))


def url_entrevista(
    interview_id: str,
    clip_id: str | None = None,
    volver: str | None = None,
    t: float | None = None,
) -> str:
    params: dict[str, str] = {}
    if clip_id:
        params["clip"] = clip_id
    elif t is not None:
        params["t"] = f"{t:g}"
    if volver:
        params["volver"] = volver
    base = f"/entrevista/{interview_id}"
    return f"{base}?{urlencode(params)}" if params else base


def volver_seguro(valor: str | None, defecto: str = "/resultados") -> str:
    """Admite solo rutas internas conocidas (evita redirecciones abiertas)."""
    if not valor or not valor.startswith("/") or valor.startswith("//"):
        return defecto
    if "\\" in valor or any(ord(c) < 32 for c in valor):
        return defecto
    if urlsplit(valor).path not in RUTAS_VOLVER_PERMITIDAS:
        return defecto
    return valor


def _segundos(valor: str | None) -> float | None:
    if valor is None:
        return None
    try:
        n = float(valor)
    except ValueError:
        return None
    return n if math.isfinite(n) and n >= 0 else None


# ---------------------------------------------------------------------------
# Construcción de datos para las plantillas
# ---------------------------------------------------------------------------

def _plan_para_navegador(
    plan: Plan, busqueda: Busqueda, catalogo: Catalogo
) -> dict[str, Any]:
    cortes = {c.clip_id: c for c in busqueda.cortes}
    disponibles = {
        e.interview_id: catalogo.estado_video(e.interview_id).disponible
        for e in catalogo.todas()
    }
    tramos = []
    for i, t in enumerate(plan.tramos):
        primero = cortes[t.clip_ids[0]]
        tramos.append(
            {
                "i": i,
                "interview_id": t.interview_id,
                "persona": primero.persona,
                "titulo": primero.titulo,
                "mas_cortes": len(t.clip_ids) - 1,
                "clip_ids": list(t.clip_ids),
                "anclas": [ancla_corte(c) for c in t.clip_ids],
                "inicio": round(t.inicio, 2),
                "fin": round(t.fin, 2),
                "url_video": f"/videos/{t.interview_id}" if disponibles.get(t.interview_id) else None,
                "url_subtitulos": f"/api/subtitulos/{t.interview_id}",
                "url_entrevista": url_entrevista(t.interview_id, t.clip_ids[0]),
            }
        )
    reproducibles = [t for t in tramos if t["url_video"]]
    return {
        "tramos": tramos,
        "omitidos": list(plan.omitidos),
        "composicion": {
            # Lo que se reproduce seguido: solo los fragmentos con vídeo disponible.
            # Cada corte cuenta: un tramo puede agrupar varios cortes seguidos (``clip_ids``).
            "n_fragmentos": sum(len(t["clip_ids"]) for t in reproducibles),
            "n_videos": len({t["interview_id"] for t in reproducibles}),
            "duracion": round(sum(max(0.0, t["fin"] - t["inicio"]) for t in reproducibles), 2),
        },
        "resumen": {
            "n_tramos": len(plan.tramos),
            "duracion_total": round(plan.duracion_total, 2),
            "duracion_cortes": round(plan.duracion_cortes, 2),
            "repetido_evitado": round(plan.repetido_evitado, 2),
        },
    }


def _capitulos_y_texto(
    entrevista: Entrevista, cortes: list[Corte]
) -> dict[str, Any]:
    """Capítulos y transcripción de la entrevista.

    Usa los capítulos y la transcripción cargados cuando existen; si no, los
    cortes de la búsqueda (que son solo una parte de la entrevista y se
    etiquetan como tal).
    """
    ordenados = sorted(cortes, key=lambda c: c.inicio)
    dudosos = entrevista.tramos_dudosos

    def motivo_dudoso(inicio: float, fin: float | None) -> str | None:
        fin = inicio if fin is None else fin
        for a, b, motivo in dudosos:
            if inicio < b and (fin > a or a <= inicio <= b):
                return motivo
        return None

    if entrevista.capitulos:
        capitulos = [
            {"id": c.id, "titulo": c.titulo, "inicio": c.inicio, "fin": c.fin,
             "resumen": c.resumen, "historias": list(c.historias),
             "avisos": [a.motivo for a in c.avisos], "clip_id": None}
            for c in entrevista.capitulos
        ]
        origen_cap = "catalogo"
    else:
        capitulos = [
            {"id": "", "titulo": c.titulo, "inicio": c.inicio, "fin": c.fin,
             "resumen": "", "historias": [], "avisos": [], "clip_id": c.clip_id}
            for c in ordenados
        ]
        origen_cap = "busqueda"

    if entrevista.transcripcion:
        turnos = [
            {"inicio": t.inicio, "fin": t.fin, "texto": t.texto, "hablante": t.hablante,
             "tipo": t.tipo, "pausa": t.pausa, "tras_pausa": t.tras_pausa,
             "dudoso": motivo_dudoso(t.inicio, t.fin), "clip_id": None}
            for t in entrevista.transcripcion
        ]
        origen_txt = "catalogo"
    else:
        turnos = [
            {"inicio": c.inicio, "fin": c.fin, "texto": c.texto, "hablante": c.titulo,
             "tipo": "habla", "pausa": 0.0, "tras_pausa": False,
             "dudoso": None, "clip_id": c.clip_id}
            for c in ordenados if c.texto
        ]
        origen_txt = "busqueda"
    return {
        "capitulos": capitulos, "origen_capitulos": origen_cap,
        "turnos": turnos, "origen_transcripcion": origen_txt,
        "procedencia": entrevista.procedencia,
        "notas_transcripcion": entrevista.notas_transcripcion,
        "tramos_dudosos": dudosos,
    }


def _cortes_json(busqueda: Busqueda) -> list[dict[str, Any]]:
    return [
        {
            "clip_id": c.clip_id, "record_id": c.record_id, "tipo": c.tipo,
            "interview_id": c.interview_id, "persona": c.persona,
            "titulo": c.titulo, "inicio": c.inicio, "fin": c.fin,
            "similitud": c.similitud, "texto": c.texto,
            "url_entrevista": url_entrevista(c.interview_id, c.clip_id),
            "url_video": f"/videos/{c.interview_id}",
        }
        for c in busqueda.cortes
    ]


# ---------------------------------------------------------------------------
# Aplicación
# ---------------------------------------------------------------------------

def _transcriptor_falso() -> Transcriptor:
    """Demo local (MDF_TRANSCRIPTOR=falso): devuelve siempre una transcripción de ejemplo."""
    ruta = RAIZ / "tests" / "datos" / "segmentacion" / "scribe_pilar.json"

    def transcribir(wav: Path, idioma: str, clave: str) -> dict:
        return json.loads(ruta.read_text(encoding="utf-8"))

    return transcribir


def _segmentador_falso(ajustes: Ajustes) -> Segmentador:
    """Demo local (MDF_TRANSCRIPTOR=falso): devuelve siempre la anotación de ejemplo, sin llamar a OpenRouter."""
    ruta = RAIZ / "tests" / "datos" / "segmentacion" / "Pilar_Barrientos_Conde_02_2.json"
    texto = ruta.read_text(encoding="utf-8")
    return segmentador_openrouter(ajustes, llamar_factory=lambda clave: lambda mensajes: texto)


def _enviar_vectores_falso() -> Callable[..., Any]:
    """Demo local (MDF_TRANSCRIPTOR=falso): vectores deterministas derivados del hash del texto."""
    import numpy as np

    class _Respuesta:
        status_code, text = 200, ""

        def __init__(self, datos: dict):
            self._datos = datos

        def json(self) -> dict:
            return self._datos

    def enviar(url: str, **kw: Any) -> _Respuesta:
        datos = []
        for i, texto in enumerate(kw["json"]["input"]):
            semilla = int(hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16], 16)
            v = np.random.default_rng(semilla).standard_normal(DIMENSION)
            datos.append({"index": i, "embedding": (v / np.linalg.norm(v)).tolist()})
        return _Respuesta({"data": datos})

    return enviar


_POR_DEFECTO: Any = object()  # distingue «no dado» de «None» (= no categorizar)


def crear_app(
    ajustes: Ajustes | None = None,
    buscador: Buscador | None = None,
    transcriptor: Transcriptor | None = None,
    segmentador: Segmentador | None = _POR_DEFECTO,
    enviar_vectores: Callable[..., Any] | None = None,
) -> FastAPI:
    ajustes = ajustes or obtener_ajustes()
    if enviar_vectores is None and ajustes.transcriptor == "falso":
        enviar_vectores = _enviar_vectores_falso()
    if transcriptor is None:
        transcriptor = (_transcriptor_falso() if ajustes.transcriptor == "falso"
                        else transcribir_scribe(ajustes.elevenlabs_url))

    if segmentador is _POR_DEFECTO:
        segmentador = (_segmentador_falso(ajustes) if ajustes.transcriptor == "falso"
                       else segmentador_openrouter(ajustes))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Antes de cargar nada: las subidas de antes del aislamiento pasan a u<cuenta>_<nombre>.
        await run_in_threadpool(migrar_subidas, ajustes, app.state.almacen)
        busqueda = cargar_busqueda(ajustes)
        catalogo = cargar_catalogo(ajustes, busqueda.cortes)
        app.state.ajustes = ajustes
        app.state.busqueda = busqueda
        app.state.catalogo = catalogo
        app.state.plan = construir_plan(busqueda.cortes)
        app.state.corpus = buscador.corpus if buscador is not None else Corpus.cargar(ajustes)
        app.state.buscador = buscador or Buscador(ajustes, app.state.corpus)
        # Cada proyecto busca solo en sus entrevistas; la demo va aparte.
        if hasattr(app.state.buscador, "fijar_propios"):
            app.state.buscador.fijar_propios(app.state.almacen.interview_ids_de_proyecto)

        if (ajustes.embeddings.strip().lower() != "local" and not ajustes.openrouter_clave.strip()
                and buscador is None):
            log.warning("MDF_EMBEDDINGS=openrouter pero falta MDF_OPENROUTER_CLAVE: el buscador en "
                        "directo queda desactivado y /resultados usa solo la búsqueda guardada. "
                        "Pon la clave del servidor o MDF_EMBEDDINGS=local.")
        motivo = app.state.buscador.motivo_no_disponible()
        if motivo:
            log.warning("Buscador en directo NO disponible: %s. Se usa la búsqueda guardada.", motivo)
        else:
            log.info("Buscador en directo disponible (el modelo %s se carga %s).", ajustes.modelo_consultas,
                     "ahora" if ajustes.buscador_precarga else "en la primera consulta")
            if ajustes.buscador_precarga:
                try:
                    await run_in_threadpool(app.state.buscador.precargar)
                except ErrorBusqueda as exc:
                    log.warning("No se pudo precargar el buscador: %s", exc)

        await run_in_threadpool(trozos.barrer_huerfanos, ajustes, app.state.almacen)

        carpeta = ajustes.videos_ruta
        log.info("Búsqueda guardada: %d cortes, %d entrevistas.",
                 len(busqueda.cortes), busqueda.n_entrevistas)
        log.info("Carpeta de vídeos: %s", carpeta or "(sin definir: MDF_VIDEOS_DIR)")
        for e in catalogo.todas():
            estado = catalogo.estado_video(e.interview_id)
            if estado.disponible:
                log.info("  vídeo OK      %-30s %s", e.interview_id, estado.ruta)
            else:
                log.warning("  vídeo FALTA   %-30s espera «%s» (%s)",
                            e.interview_id, estado.esperado, estado.motivo)

        def al_terminar() -> None:
            app.state.catalogo = cargar_catalogo(ajustes, app.state.busqueda.cortes)
            app.state.sugerencias.invalidar()

        def al_indexar() -> None:
            app.state.buscador.recargar_subidas()
            app.state.sugerencias.invalidar()

        def refrescar() -> None:
            """Tras borrar una entrevista: catálogo e índices de búsqueda al día."""
            al_terminar()
            al_indexar()

        app.state.refrescar = refrescar

        app.state.cola = Cola(ajustes, app.state.almacen, transcriptor, segmentador, al_terminar,
                              al_indexar, enviar_vectores)
        if ajustes.cola_automatica:
            app.state.cola.iniciar()
        try:
            yield
        finally:
            app.state.cola.parar()

    app = FastAPI(title="Mar de Fondo", docs_url="/api/docs", redoc_url=None,
                  openapi_url="/api/openapi.json", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=DIRECTORIO_APP / "static"), name="static")

    if ajustes.secreto:
        app.add_middleware(SessionMiddleware, secret_key=ajustes.secreto, session_cookie="mdf_sesion",
                           https_only=ajustes.cookie_segura, same_site="lax")
    app.state.almacen = Almacen(ajustes.subidas_ruta / "subidas.db", ajustes.secreto)
    app.state.cola = None  # la crea el lifespan
    app.state.sugerencias = sug.CacheSugerencias()

    plantillas = Jinja2Templates(directory=str(DIRECTORIO_APP / "templates"))
    app.state.plantillas = plantillas
    env = plantillas.env
    env.filters["tiempo"] = formatear_tiempo
    env.filters["duracion"] = formatear_duracion
    env.filters["fecha"] = formatear_fecha
    env.filters["extracto"] = extracto
    env.filters["iniciales"] = iniciales
    env.globals.update(
        url_resultados=url_resultados,
        url_entrevista=url_entrevista,
        ancla_corte=ancla_corte,
    )

    def usuario_id_de(request: Request) -> int | None:
        """Cuenta de la sesión, si existe todavía. Sin sesión: visitante (solo la demo)."""
        if "session" not in request.scope:
            return None
        uid = request.session.get("usuario_id")
        if not isinstance(uid, int) or request.app.state.almacen.usuario(uid) is None:
            return None
        return uid

    def proyecto_actual(request: Request) -> Proyecto | None:
        """Proyecto activo de la cuenta (validado contra la base); ``None`` = la demo."""
        uid = usuario_id_de(request)
        if uid is None or proyectos.ve_demo(request.session):
            return None
        return proyectos.proyecto_de_sesion(request.session, request.app.state.almacen, uid)

    def proyecto_id_de(request: Request) -> int | None:
        p = proyecto_actual(request)
        return p.id if p else None

    def catalogo_de(request: Request, pid: int | None = None) -> Catalogo:
        """El catálogo del ámbito: el del proyecto activo o, sin proyecto, solo la demo."""
        s = request.app.state
        return s.catalogo.vista(None if pid is None else s.almacen.interview_ids_de_proyecto(pid))

    def miniaturas_de(request: Request) -> dict[str, str]:
        """{interview_id: URL de su miniatura} del proyecto activo (la demo no tiene)."""
        pid = proyecto_id_de(request)
        if pid is None:
            return {}
        return {s.interview_id: url for s in request.app.state.almacen.subidas_de_proyecto(pid)
                if (url := url_miniatura(s))}

    def sugerencias_de(request: Request) -> list[str]:
        """Sugerencias del ámbito (demo o proyecto activo), en caché hasta que cambie el catálogo."""
        pid = proyecto_id_de(request)
        catalogo = catalogo_de(request, pid)
        clave = (pid, frozenset(e.interview_id for e in catalogo.todas()))
        return request.app.state.sugerencias.obtener(clave, lambda: sug.calcular(catalogo.todas()))

    def estado(request: Request):
        s = request.app.state
        pid = proyecto_id_de(request)
        if pid is None:
            return s.busqueda, catalogo_de(request), s.plan
        # Un proyecto nunca muestra la búsqueda guardada de la demo.
        vacia = Busqueda((), es_demo=False)
        return vacia, catalogo_de(request, pid), construir_plan(())

    async def resolver_busqueda(request: Request, q: str, tipo: str, terminos: str,
                                tol: float = TOLERANCIA_POR_DEFECTO):
        """(búsqueda, plan, aviso): en directo si se puede; si no, la guardada (solo en la
        demo; en un proyecto, nada) y por qué."""
        s = request.app.state
        pid = proyecto_id_de(request)
        if pid is None:
            reserva, plan_reserva = s.busqueda, s.plan
        else:
            reserva, plan_reserva = Busqueda((), es_demo=False, consulta=q), construir_plan(())
        if not q:
            return reserva, plan_reserva, None
        motivo = s.buscador.motivo_no_disponible()
        if motivo:
            return reserva, plan_reserva, f"El buscador en directo no está disponible: {motivo}."
        try:
            resultado = await run_in_threadpool(s.buscador.buscar, q, tipo, terminos_de(terminos),
                                                proyecto_id=pid, tolerancia=tol)
        except ErrorBusqueda as exc:
            return reserva, plan_reserva, f"No se ha podido buscar: {exc}."
        except Exception:  # un fallo inesperado no debe tumbar la página
            log.exception("Error inesperado en la búsqueda en directo")
            return reserva, plan_reserva, "Se produjo un error inesperado al buscar."
        en_directo = busqueda_en_directo(resultado)
        return en_directo, construir_plan(en_directo.cortes), None

    def responder(request: Request, plantilla: str, contexto: dict[str, Any], status: int = 200):
        uid = usuario_id_de(request)
        if uid is not None and "proyectos" not in contexto:
            contexto = {**contexto, "proyectos": request.app.state.almacen.proyectos_de(uid),
                        "proyecto_actual": proyecto_actual(request)}
        if uid is not None and "usuario" not in contexto:
            contexto = {**contexto, "usuario": request.app.state.almacen.usuario(uid)}
        return plantillas.TemplateResponse(request, plantilla, contexto, status_code=status)

    # ---- Vistas ---------------------------------------------------------

    @app.get("/", response_class=HTMLResponse)
    async def inicio(request: Request):
        busqueda, catalogo, _ = estado(request)
        motivo = request.app.state.buscador.motivo_no_disponible()
        return responder(request, "inicio.html", {
            "seccion": "inicio", "busqueda": busqueda, "es_demo": proyecto_id_de(request) is None,
            "temas": catalogo.temas, "sugerencias": sugerencias_de(request),
            "min_sugerencias": sug.MIN_SUGERENCIAS, "tol": TOLERANCIA_POR_DEFECTO,
            "buscador_listo": motivo is None, "motivo_buscador": motivo,
        })

    @app.get("/catalogo", response_class=HTMLResponse)
    async def pagina_catalogo(request: Request, persona: str = "", tema: str = "", lugar: str = "",
                              borrados: int | None = None, fallidos: int = 0, orden: str = "az"):
        busqueda, catalogo, _ = estado(request)
        orden = orden if orden in ORDENES_CATALOGO else "az"
        # Solo en un proyecto propio se pueden marcar vídeos para quitarlos (nunca en la demo).
        proyecto = proyecto_actual(request)
        subidas = (request.app.state.almacen.subidas_de(proyecto.usuario_id, proyecto.id) if proyecto else [])
        subida_de_id = {s.interview_id: s.id for s in subidas}
        fechas = {s.interview_id: s.creado for s in subidas}
        minis = {s.interview_id: url for s in subidas if (url := url_miniatura(s))}
        todas = catalogo.todas()
        filtradas = ordenar_entrevistas(catalogo.filtrar(persona, tema, lugar), orden, fechas)
        filas = []
        for e in filtradas:
            filas.append({
                "e": e,
                "n_cortes": len(busqueda.de_entrevista(e.interview_id)),
                "video": catalogo.estado_video(e.interview_id),
                "subida_id": subida_de_id.get(e.interview_id),
                "miniatura": minis.get(e.interview_id),
            })
        return responder(request, "catalogo.html", {
            "proyecto_borrable": proyecto, "borrados": borrados, "fallidos": max(fallidos, 0),
            "seccion": "catalogo", "filas": filas, "total": len(todas),
            "persona": persona, "tema": tema, "lugar": lugar, "orden": orden,
            "temas": catalogo.temas, "lugares": catalogo.lugares,
            "hay_filtros": bool(persona.strip() or tema or lugar),
        })

    @app.get("/resultados", response_class=HTMLResponse)
    async def pagina_resultados(request: Request, q: str = "", tipo: str = "ambos", terminos: str = "",
                                tol: str = ""):
        catalogo = catalogo_de(request, proyecto_id_de(request))
        q = q.strip()
        tipo = tipo if tipo in TIPOS else "ambos"
        terminos = ", ".join(terminos_de(terminos))
        tol_valor = tolerancia_de(tol)
        busqueda, plan, aviso_buscador = await resolver_busqueda(request, q, tipo, terminos, tol_valor)
        sin_video = [
            e for e in catalogo.todas()
            if busqueda.de_entrevista(e.interview_id)
            and not catalogo.estado_video(e.interview_id).disponible
        ]
        datos_plan = _plan_para_navegador(plan, busqueda, catalogo)
        cortes_por_id = {c.clip_id: c for c in busqueda.cortes}
        tabla = [
            {**t, "cortes": [cortes_por_id[c] for c in t["clip_ids"]]}
            for t in datos_plan["tramos"]
        ]
        motivo = request.app.state.buscador.motivo_no_disponible()
        return responder(request, "resultados.html", {
            "seccion": "resultados", "busqueda": busqueda, "q": q,
            "tipo": tipo, "terminos": terminos, "aviso_buscador": aviso_buscador,
            "buscador_listo": motivo is None, "motivo_buscador": motivo,
            "modelo_cargado": request.app.state.buscador.modelo_cargado,
            "tol": tol_valor, "sugerencias": sugerencias_de(request), "min_sugerencias": sug.MIN_SUGERENCIAS,
            "miniaturas": miniaturas_de(request),
            "volver": url_resultados(q, "", tipo, terminos, tol_valor),
            "plan": datos_plan, "tabla_plan": tabla,
            "sin_video": sin_video,
            "n_reproducibles": sum(1 for t in datos_plan["tramos"] if t["url_video"]),
            "omitidos": [cortes_por_id[c] for c in plan.omitidos],
        })

    @app.get("/entrevista/{interview_id}", response_class=HTMLResponse)
    async def pagina_entrevista(
        request: Request, interview_id: str,
        clip: str | None = None, t: str | None = None,
        fin: str | None = None, volver: str | None = None,
    ):
        demo, catalogo, _ = estado(request)
        entrevista = catalogo.obtener(interview_id)
        if entrevista is None:
            raise StarletteHTTPException(404, f"No existe la entrevista «{interview_id}».")

        # La búsqueda de la que se viene (la consulta va en «volver»): se vuelve a
        # resolver, casi siempre desde la caché, para listar sus cortes de esta entrevista.
        volver_url = volver_seguro(volver, url_resultados())
        q, tipo, terminos, tol = (consulta_de(volver_url) if volver_url.startswith("/resultados")
                                  else ("", "ambos", "", TOLERANCIA_POR_DEFECTO))
        busqueda, _plan, _aviso = await resolver_busqueda(request, q, tipo, terminos, tol)

        avisos: list[str] = []
        seleccion: dict[str, Any] | None = None
        if clip:
            corte = busqueda.por_id(clip) or demo.por_id(clip)
            if corte is None and request.app.state.corpus is not None:
                # Cualquier clip existe en el corpus, aunque no esté en esta búsqueda.
                corte = corte_desde_playlist(request.app.state.corpus.clip(clip))
            if corte is None:
                avisos.append(f"El corte «{clip}» no está en la búsqueda cargada; se abre la entrevista completa.")
            elif corte.interview_id != interview_id:
                avisos.append("Ese corte pertenece a otra entrevista; se abre la entrevista completa.")
            else:
                seleccion = {"clip_id": corte.clip_id, "titulo": corte.titulo,
                             "inicio": corte.inicio, "fin": corte.fin}
        elif (inicio := _segundos(t)) is not None:
            tope = _segundos(fin)
            seleccion = {"clip_id": None, "titulo": "Selección", "inicio": inicio,
                         "fin": tope if tope is not None and tope > inicio else None}

        cortes = busqueda.de_entrevista(interview_id)
        video = catalogo.estado_video(interview_id)
        return responder(request, "entrevista.html", {
            "seccion": "catalogo", "e": entrevista, "video": video,
            "url_video": f"/videos/{interview_id}" if video.disponible else None,
            "url_subtitulos": f"/api/subtitulos/{interview_id}",
            "seleccion": seleccion, "avisos": avisos, "cortes": cortes,
            "volver": volver_url,
            "volver_clave": "volver_resultados" if volver_url.startswith("/resultados")
                            else "volver_catalogo" if volver_url == "/catalogo" else "volver_inicio",
            "volver_etiqueta": "Volver a resultados" if volver_url.startswith("/resultados")
                               else "Volver al catálogo" if volver_url == "/catalogo" else "Volver al inicio",
            **_capitulos_y_texto(entrevista, cortes),
        })

    # ---- Vídeos ---------------------------------------------------------

    @app.get("/miniaturas/{interview_id}")
    async def servir_miniatura(request: Request, interview_id: str):
        """Miniatura de un vídeo propio. Ajena, inexistente o sin miniatura: 404 (el HTML pone las iniciales)."""
        uid = usuario_id_de(request)
        if uid is None:
            raise StarletteHTTPException(404, "No hay miniatura")
        s = next((x for x in request.app.state.almacen.subidas_de(uid) if x.interview_id == interview_id), None)
        fichero = miniaturas.ruta(ajustes, s.miniatura) if s else None
        if fichero is None:
            raise StarletteHTTPException(404, "No hay miniatura")
        return FileResponse(fichero, media_type=miniaturas.TIPOS[fichero.suffix.lstrip(".")],
                            headers={"Cache-Control": "private, max-age=86400",
                                     "X-Content-Type-Options": "nosniff"})

    @app.api_route("/videos/{interview_id}", methods=["GET", "HEAD"])
    async def servir_video(request: Request, interview_id: str):
        _, catalogo, _ = estado(request)
        if catalogo.obtener(interview_id) is None:
            return JSONResponse({"detail": f"No existe la entrevista «{interview_id}»."}, status_code=404)
        video = catalogo.estado_video(interview_id)
        if not video.disponible:
            return JSONResponse(
                {"detail": f"Falta el vídeo de «{interview_id}»: se espera «{video.esperado}» ({video.motivo})."},
                status_code=404,
            )
        tipo = mimetypes.guess_type(video.ruta.name)[0] or "video/mp4"
        # FileResponse atiende «Range» (206) y envía «Accept-Ranges: bytes»,
        # que es lo que permite saltar a cualquier segundo sin descargar todo.
        return FileResponse(video.ruta, media_type=tipo)

    # ---- API ------------------------------------------------------------

    @app.get("/api/subtitulos/{interview_id}")
    async def api_subtitulos(request: Request, interview_id: str, minuto: int = 0):
        _, catalogo, _ = estado(request)
        entrevista = catalogo.obtener(interview_id)
        if entrevista is None:
            raise StarletteHTTPException(404, "No existe la entrevista.")
        if minuto < 0:
            raise StarletteHTTPException(422, "El minuto no puede ser negativo.")

        ruta = TRANSCRIPCIONES_DEMO_SUBTITULOS.get(interview_id) if proyecto_id_de(request) is None else None
        if ruta is not None:
            try:
                with ruta.open(encoding="utf-8") as archivo:
                    datos = json.load(archivo)
                if not isinstance(datos, dict) or not isinstance(datos.get("words"), list):
                    raise ValueError("falta la lista de palabras")
                turnos = subtitulos_desde_palabras(datos["words"])
            except (OSError, ValueError) as exc:
                log.warning("No se pudieron cargar los subtítulos de %s: %s", interview_id, exc)
                raise StarletteHTTPException(500, "No se pudieron cargar los subtítulos.") from exc
        else:
            turnos = entrevista.transcripcion
        inicio, fin = minuto * 60, (minuto + 1) * 60
        return JSONResponse(
            [{"inicio": t.inicio, "fin": t.fin, "texto": t.texto}
             for t in turnos if t.fin is not None and t.inicio < fin and t.fin > inicio],
            headers={"Cache-Control": "private, no-store"},
        )

    @app.get("/api/busqueda")
    async def api_busqueda(request: Request):
        """La búsqueda guardada de demostración."""
        busqueda, _, _ = estado(request)
        return {
            "es_demo": busqueda.es_demo,
            "consulta": busqueda.consulta or None,
            "fecha": busqueda.fecha or None,
            "archivo": busqueda.archivo,
            "n_cortes": len(busqueda.cortes),
            "avisos": list(busqueda.avisos),
            "cortes": _cortes_json(busqueda),
        }

    @app.get("/api/buscar")
    async def api_buscar(request: Request, q: str = "", tipo: str = "ambos", terminos: str = "",
                         tol: str = ""):
        """Búsqueda en directo. Responde 503 si el buscador no está disponible."""
        q = q.strip()
        if not q:
            return JSONResponse({"detail": "Falta el parámetro q."}, status_code=400)
        if tipo not in TIPOS:
            return JSONResponse({"detail": "tipo debe ser ambos, temas o historias."}, status_code=400)
        buscador = request.app.state.buscador
        pid = proyecto_id_de(request)
        motivo = buscador.motivo_no_disponible()
        if motivo:
            return JSONResponse({"detail": f"El buscador en directo no está disponible: {motivo}."}, status_code=503)
        try:
            resultado = await run_in_threadpool(buscador.buscar, q, tipo, terminos_de(terminos),
                                                proyecto_id=pid, tolerancia=tolerancia_de(tol))
        except ErrorBusqueda as exc:
            return JSONResponse({"detail": str(exc)}, status_code=422)
        busqueda = busqueda_en_directo(resultado)
        return {
            "es_demo": False, "proyecto_id": pid, "consulta": resultado["consulta"],
            "terminos_obligatorios": resultado["terminos_obligatorios"],
            "parametros": resultado["parametros"],
            "n_candidatos": {k: len(v) for k, v in resultado["candidatos"].items()},
            "descartados": resultado["descartados"],
            "n_cortes": len(busqueda.cortes), "cortes": _cortes_json(busqueda),
        }

    @app.get("/api/buscador")
    async def api_buscador(request: Request):
        """Estado del buscador: si puede usarse y si el modelo ya está en memoria."""
        buscador = request.app.state.buscador
        motivo = buscador.motivo_no_disponible()
        return {"disponible": motivo is None, "motivo": motivo,
                "modelo": ajustes.modelo_consultas, "modelo_cargado": buscador.modelo_cargado}

    @app.get("/api/plan")
    async def api_plan(request: Request):
        busqueda, catalogo, plan = estado(request)
        return _plan_para_navegador(plan, busqueda, catalogo)

    @app.get("/api/entrevistas")
    async def api_entrevistas(request: Request):
        busqueda, catalogo, _ = estado(request)
        return [
            {
                "interview_id": e.interview_id, "persona": e.persona,
                "titulo": e.titulo, "lugar": e.lugar, "temas": list(e.temas),
                "n_cortes": len(busqueda.de_entrevista(e.interview_id)),
                "tiene_capitulos": bool(e.capitulos),
                "tiene_transcripcion": bool(e.transcripcion),
                "video_disponible": catalogo.estado_video(e.interview_id).disponible,
            }
            for e in catalogo.todas()
        ]

    @app.get("/api/videos")
    async def api_videos(request: Request):
        """Diagnóstico: qué vídeos se encuentran y cuáles faltan."""
        _, catalogo, _ = estado(request)
        salida = []
        for e in catalogo.todas():
            v = catalogo.estado_video(e.interview_id)
            tam = None
            if v.ruta is not None:
                try:
                    tam = v.ruta.stat().st_size
                except OSError:
                    tam = None
            salida.append({
                "interview_id": e.interview_id, "disponible": v.disponible,
                "archivo": v.ruta.name if v.ruta else v.esperado,
                "motivo": v.motivo or None, "bytes": tam,
            })
        return salida

    # ---- Errores --------------------------------------------------------

    @app.exception_handler(StarletteHTTPException)
    async def error_http(request: Request, exc: StarletteHTTPException):
        ruta = request.url.path
        if ruta.startswith(("/api", "/videos", "/static")):
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code,
                                headers=getattr(exc, "headers", None))
        mensaje = exc.detail if exc.status_code != 404 or "entrevista" in str(exc.detail) \
            else "No existe esta página."
        clave, args = None, {}
        if mensaje == "No existe esta página.":
            clave = "err.pagina"
        elif (m := re.fullmatch(r"No existe la entrevista «(.*)»\.", str(mensaje), re.S)):
            clave, args = "err.entrevista", {"id": m.group(1)}
        return responder(request, "error.html", {
            "seccion": "", "codigo": exc.status_code, "mensaje": mensaje,
            "mensaje_clave": clave, "mensaje_args": args,
        }, status=exc.status_code)

    app.include_router(crear_router(ajustes))

    return app


app = crear_app()
