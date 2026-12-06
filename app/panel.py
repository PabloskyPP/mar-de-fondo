"""Panel de subidas: cuentas, claves de API y subida de vídeos."""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, RedirectResponse

from .config import Ajustes
from .proceso.audio import es_video
from .subidas import Subida, Usuario, interview_id_de

log = logging.getLogger("mardefondo.panel")

EXTENSIONES = (".mp4", ".mov", ".mkv")
TROZO = 1024 * 1024
IDIOMAS = ("gl", "es")
# Pausa tras un login fallido, contra la fuerza bruta (las pruebas la ponen a 0).
PAUSA_LOGIN_FALLIDO = 1.0
TEXTO_ESTADO = {
    "subido": "Subido, en cola",
    "audio": "Extrayendo el audio y transcribiendo",
    "transcrito": "Transcrito, categorizando",
    "categorizado": "Listo",
    "error": "Error",
}


def tamano_legible(n: int) -> str:
    for unidad, base in (("GB", 1024**3), ("MB", 1024**2), ("KB", 1024)):
        if n >= base:
            valor = n / base
            return f"{valor:.0f} {unidad}" if valor == int(valor) else f"{valor:.1f} {unidad}"
    return f"{n} bytes"


def _copiar(origen, destino: Path, limite: int) -> bool:
    """Copia por trozos. False si pasa del límite (el fichero parcial lo borra quien llama)."""
    total = 0
    with destino.open("wb") as f:
        while trozo := origen.read(TROZO):
            total += len(trozo)
            if total > limite:
                return False
            f.write(trozo)
    return True


def _json_subida(s: Subida) -> dict:
    return {
        "id": s.id, "interview_id": s.interview_id, "persona": s.persona,
        "estado": s.estado, "estado_texto": TEXTO_ESTADO.get(s.estado, s.estado),
        "error": s.error, "puede_reintentar": s.estado == "error", "actualizado": s.actualizado,
    }


def crear_router(ajustes: Ajustes) -> APIRouter:
    router = APIRouter(prefix="/panel")

    def pagina(request: Request, plantilla: str, contexto: dict | None = None, status: int = 200):
        ctx = {"seccion": "panel", **(contexto or {})}
        return request.app.state.plantillas.TemplateResponse(
            request, plantilla, ctx, status_code=status)

    def usuario_de(request: Request) -> Usuario | None:
        uid = request.session.get("usuario_id")
        return request.app.state.almacen.usuario(uid) if uid else None

    def a_entrar():
        return RedirectResponse("/panel/entrar", status_code=303)

    def pagina_panel(request: Request, u: Usuario, error: str | None = None, status: int = 200,
                     persona: str = "", idioma: str = "gl"):
        almacen = request.app.state.almacen
        return pagina(request, "panel.html", {
            "usuario": u, "subidas": almacen.subidas_de(u.id), "mascaras": almacen.mascaras(u.id),
            "textos_estado": TEXTO_ESTADO, "error": error, "persona": persona, "idioma": idioma,
        }, status)

    def pagina_claves(request: Request, u: Usuario, aviso: str | None = None):
        almacen = request.app.state.almacen
        return pagina(request, "panel_claves.html", {
            "usuario": u, "subidas": [], "mascaras": almacen.mascaras(u.id), "aviso": aviso,
        })

    @router.get("/entrar")
    async def entrar_form(request: Request):
        if not ajustes.secreto:
            return apagado()
        return pagina(request, "panel_entrar.html", {"error": None, "email": ""})

    def apagado():
        raise HTTPException(503, "El panel no está configurado (falta MDF_SECRETO)")

    @router.post("/entrar")
    async def entrar(request: Request):
        if not ajustes.secreto:
            return apagado()
        form = await request.form()
        email = str(form.get("email", "")).strip()
        u = await run_in_threadpool(
            request.app.state.almacen.autenticar, email, str(form.get("contrasena", "")))
        if u is None:
            await asyncio.sleep(PAUSA_LOGIN_FALLIDO)
            return pagina(request, "panel_entrar.html",
                          {"error": "Email o contraseña incorrectos", "email": email})
        request.session.clear()
        request.session["usuario_id"] = u.id
        return RedirectResponse("/panel", status_code=303)

    @router.post("/salir")
    async def salir(request: Request):
        if not ajustes.secreto:
            return apagado()
        request.session.clear()
        return a_entrar()

    @router.get("")
    async def inicio(request: Request):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        return pagina_panel(request, u) if u else a_entrar()

    @router.get("/claves")
    async def claves_form(request: Request, guardado: int = 0):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        return pagina_claves(request, u, "Claves guardadas." if guardado else None)

    @router.post("/claves")
    async def claves_guardar(request: Request):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        form = await request.form()
        request.app.state.almacen.guardar_claves(
            u.id, str(form.get("elevenlabs", "")).strip(), str(form.get("openrouter", "")).strip())
        return RedirectResponse("/panel/claves?guardado=1", status_code=303)

    @router.get("/api/subidas")
    async def api_subidas(request: Request):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        return JSONResponse([_json_subida(s) for s in request.app.state.almacen.subidas_de(u.id)],
                            headers={"Cache-Control": "no-store"})

    @router.post("/subir")
    async def subir(request: Request):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        almacen = request.app.state.almacen
        persona, idioma = "", "gl"

        def rechazo(mensaje: str):
            return pagina_panel(request, u, mensaje, 400, persona, idioma if idioma in IDIOMAS else "gl")

        # Starlette guarda todo el multipart en el directorio temporal antes de que
        # podamos mirar nada: se corta antes por Content-Length (el multipart añade un
        # poco de relleno). En producción hay que poner además un límite de cuerpo en el
        # proxy (nginx: client_max_body_size); el README lo documentará.
        try:
            declarado = int(request.headers.get("content-length", "0"))
        except ValueError:
            declarado = 0
        if declarado > ajustes.max_subida_bytes + TROZO:
            return rechazo(f"El vídeo pasa de {tamano_legible(ajustes.max_subida_bytes)}")

        form = await request.form()
        persona = str(form.get("persona", "")).strip()
        idioma = str(form.get("idioma", "gl"))
        archivo = form.get("video")

        if not u.tiene_claves:
            return rechazo("Guarda antes tus claves de ElevenLabs y OpenRouter")
        interview_id = interview_id_de(persona)
        if not interview_id:
            return rechazo("Escribe el nombre de la persona entrevistada")
        # Los ficheros se buscan sin distinguir mayúsculas: se compara igual aquí.
        clave_id = interview_id.casefold()
        if almacen.existe_interview_id(interview_id) or any(
                e.interview_id.casefold() == clave_id for e in request.app.state.catalogo.todas()):
            return rechazo("Ya existe una entrevista con ese nombre")
        if idioma not in IDIOMAS:
            return rechazo("Elige el idioma de la entrevista")
        if archivo is None or not hasattr(archivo, "filename") or not archivo.filename:
            return rechazo("Elige un vídeo")
        extension = Path(archivo.filename).suffix.lower()
        if extension not in EXTENSIONES:
            return rechazo("Solo se admiten vídeos MP4, MOV o MKV")

        carpeta = ajustes.subidas_ruta / "videos"
        carpeta.mkdir(parents=True, exist_ok=True)
        if any(shutil.disk_usage(d).free < ajustes.min_libre_bytes
               for d in (carpeta, Path(tempfile.gettempdir()))):
            return rechazo("No queda espacio en el servidor")

        destino = carpeta / f"{interview_id}{extension}"
        if destino.exists():
            return rechazo("Ya existe una entrevista con ese nombre")
        # Fichero temporal propio de esta petición: dos subidas a la vez no se mezclan.
        fd, nombre_parcial = tempfile.mkstemp(dir=carpeta, suffix=".parcial")
        os.close(fd)
        parcial = Path(nombre_parcial)
        creado = False
        try:
            cabe = await run_in_threadpool(_copiar, archivo.file, parcial, ajustes.max_subida_bytes)
            if not cabe:
                return rechazo(f"El vídeo pasa de {tamano_legible(ajustes.max_subida_bytes)}")
            if not await run_in_threadpool(es_video, parcial):
                return rechazo("El fichero no es un vídeo")
            try:
                os.link(parcial, destino)  # atómico: falla si otra petición ya lo ocupó
            except FileExistsError:
                return rechazo("Ya existe una entrevista con ese nombre")
            creado = True
            try:
                almacen.crear_subida(u.id, interview_id, persona, idioma, destino.name)
            except Exception as exc:
                destino.unlink(missing_ok=True)
                creado = False
                if not isinstance(exc, ValueError):
                    log.exception("No se pudo registrar la subida")
                    return rechazo("No se ha podido registrar la subida")
                return rechazo("Ya existe una entrevista con ese nombre")
        finally:
            parcial.unlink(missing_ok=True)
        cola = getattr(request.app.state, "cola", None)
        if cola is not None:
            cola.avisar()
        return RedirectResponse("/panel", status_code=303)

    @router.post("/subidas/{subida_id}/reintentar")
    async def reintentar(request: Request, subida_id: int):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        almacen = request.app.state.almacen
        subida = await run_in_threadpool(almacen.subida, subida_id)
        if subida is None or subida.usuario_id != u.id:
            raise HTTPException(404, "No existe esa subida")
        if subida.estado != "error":
            raise HTTPException(400, "Solo se pueden reintentar las subidas con error")
        # Los pasos ya hechos se saltan: sus ficheros siguen en disco.
        await run_in_threadpool(almacen.cambiar_estado, subida.id, "subido", None)
        cola = getattr(request.app.state, "cola", None)
        if cola is not None:
            cola.avisar()
        return RedirectResponse("/panel", status_code=303)

    return router
