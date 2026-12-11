"""Panel de subidas: cuentas, claves de API y subida de vídeos."""

from __future__ import annotations

import asyncio
import logging
import math
import os
import re
import shutil
import tempfile
import unicodedata
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, RedirectResponse, Response

from .config import Ajustes
from .proceso.audio import es_video
from . import trozos
from . import borrado, miniaturas, proyectos
from .subidas import Proyecto, Subida, Usuario, interview_id_interno
from .usuarios import MIN_CONTRASENA

log = logging.getLogger("mardefondo.panel")

EXTENSIONES = (".mp4", ".mov", ".mkv")
MAX_PERSONA = 120  # un nombre más largo no cabe como nombre de fichero
TROZO = 1024 * 1024
IDIOMAS = ("gl", "es")
# Pausa tras un login fallido, contra la fuerza bruta (las pruebas la ponen a 0).
PAUSA_LOGIN_FALLIDO = 1.0
EMAIL_VALIDO = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TEXTO_ESTADO = {
    "subido": "Subido, en cola",
    "audio": "Extrayendo el audio y transcribiendo",
    "transcrito": "Creando los capítulos y el índice de búsqueda",
    "categorizado": "Listo",
    "indexar": "Rehaciendo el índice de búsqueda",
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


ORDENES = ("az", "recientes")


def _clave_nombre(texto: str) -> str:
    """Orden alfabético sin distinguir mayúsculas ni acentos (Álvaro junto a Alba)."""
    t = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in t if not unicodedata.combining(c))


def filtrar_y_ordenar(subidas: list[Subida], buscar: str = "", orden: str = "az") -> list[Subida]:
    """Las subidas cuyo nombre contiene ``buscar``, en orden A-Z (por defecto) o más recientes primero."""
    aguja = _clave_nombre(buscar.strip())
    elegidas = [s for s in subidas if aguja in _clave_nombre(s.persona)] if aguja else list(subidas)
    if orden == "recientes":
        return sorted(elegidas, key=lambda s: (s.creado, s.id), reverse=True)
    return sorted(elegidas, key=lambda s: (_clave_nombre(s.persona), s.id))


def url_miniatura(s: Subida) -> str | None:
    """URL pública de la miniatura (la versión evita que el navegador enseñe la anterior)."""
    if not s.miniatura:
        return None
    return f"/miniaturas/{quote(s.interview_id)}?v={quote(s.miniatura.split('.')[0][-8:])}"


def _json_subida(s: Subida) -> dict:
    return {
        "id": s.id, "interview_id": s.interview_id, "persona": s.persona, "proyecto_id": s.proyecto_id,
        "estado": s.estado, "estado_texto": TEXTO_ESTADO.get(s.estado, s.estado),
        "error": s.error, "puede_reintentar": s.estado == "error", "puede_borrar": True,
        "actualizado": s.actualizado, "creado": s.creado, "miniatura": url_miniatura(s),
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

    def proyecto_activo(request: Request, u: Usuario) -> Proyecto:
        return proyectos.proyecto_de_sesion(request.session, request.app.state.almacen, u.id)

    def proyecto_pedido(request: Request, u: Usuario, valor) -> Proyecto | None:
        """El proyecto que manda el formulario, si es de la cuenta (nunca se fía del id)."""
        try:
            pid = int(str(valor))
        except (TypeError, ValueError):
            return None
        return request.app.state.almacen.proyecto_de(u.id, pid)

    def pagina_panel(request: Request, u: Usuario, error: str | None = None, status: int = 200,
                     persona: str = "", idioma: str = "gl"):
        almacen = request.app.state.almacen
        actual = proyecto_activo(request, u)
        buscar = request.query_params.get("buscar", "")[:120]
        orden = request.query_params.get("orden", "az")
        orden = orden if orden in ORDENES else "az"
        todas = almacen.subidas_de(u.id, actual.id)
        return pagina(request, "panel.html", {
            "usuario": u, "subidas": filtrar_y_ordenar(todas, buscar, orden), "hay_subidas": bool(todas),
            "buscar": buscar, "orden": orden, "url_miniatura": url_miniatura,
            "mascaras": almacen.mascaras(u.id),
            "proyectos": almacen.proyectos_de(u.id), "proyecto_actual": actual,
            "viendo_demo": proyectos.ve_demo(request.session),
            "textos_estado": TEXTO_ESTADO, "error": error, "persona": persona, "idioma": idioma,
        }, status)

    def pagina_claves(request: Request, u: Usuario, aviso: str | None = None):
        almacen = request.app.state.almacen
        return pagina(request, "panel_claves.html", {
            "seccion": "claves", "usuario": u, "subidas": [], "mascaras": almacen.mascaras(u.id), "aviso": aviso,
        })

    def tamano_videos(subidas: list[Subida]) -> int:
        total = 0
        for s in subidas:
            try:
                total += (ajustes.subidas_ruta / "videos" / s.video).stat().st_size
            except OSError:
                pass
        return total

    def pagina_proyectos(request: Request, u: Usuario, error: str | None = None, status: int = 200):
        almacen = request.app.state.almacen
        filas = []
        for p in almacen.proyectos_de(u.id):
            subidas = almacen.subidas_de(u.id, p.id)
            filas.append({
                "p": p, "n_videos": len(subidas),
                "gb": tamano_videos(subidas) / 1024**3,
                "modificado": max([s.actualizado for s in subidas] + [p.creado]),
            })
        # La demo es un proyecto fijo, común a todas las cuentas: se lee del catálogo público, sin copiarla.
        demo = request.app.state.catalogo.vista(None)
        tamano_demo = 0
        for e in demo.todas():
            ruta = demo.estado_video(e.interview_id).ruta
            try:
                tamano_demo += ruta.stat().st_size if ruta else 0
            except OSError:
                pass
        viendo_demo = proyectos.ve_demo(request.session)
        return pagina(request, "proyectos.html", {
            "seccion": "proyectos", "usuario": u, "filas": filas, "error": error,
            "demo": {"n_videos": len(demo.todas()), "gb": tamano_demo / 1024**3},
            "viendo_demo": viendo_demo,
            "proyecto_actual": None if viendo_demo else proyecto_activo(request, u),
        }, status)

    def validar_datos(request: Request, u: Usuario, proyecto: Proyecto | None, persona: str, idioma: str,
                      nombre_video: str | None) -> tuple[str | None, str, str]:
        """Comprobaciones comunes de las dos subidas. -> (error, interview_id, extensión)."""
        if not u.tiene_claves:
            return "Guarda antes tus claves de ElevenLabs y OpenRouter", "", ""
        if proyecto is None:
            return "No existe ese proyecto", "", ""
        if len(persona) > MAX_PERSONA:
            return "El nombre es demasiado largo", "", ""
        # El nombre es solo lo visible: el identificador interno lleva el proyecto delante.
        interview_id = interview_id_interno(proyecto.id, persona)
        if not interview_id:
            return "Escribe el nombre de la persona entrevistada", "", ""
        # Los ficheros se buscan sin distinguir mayúsculas: se compara igual aquí.
        clave_id = interview_id.casefold()
        if request.app.state.almacen.existe_interview_id(interview_id) or any(
                e.interview_id.casefold() == clave_id for e in request.app.state.catalogo.todas()):
            return "Ya existe una entrevista con ese nombre", "", ""
        if idioma not in IDIOMAS:
            return "Elige el idioma de la entrevista", "", ""
        if not nombre_video:
            return "Elige un vídeo", "", ""
        extension = Path(nombre_video).suffix.lower()
        if extension not in EXTENSIONES:
            return "Solo se admiten vídeos MP4, MOV o MKV", "", ""
        return None, interview_id, extension

    async def terminar_desde_parcial(request: Request, u: Usuario, proyecto_id: int, parcial: Path,
                                     interview_id: str, persona: str, idioma: str, extension: str) -> tuple[Subida | None, str | None]:
        """Comprueba el vídeo, lo coloca en su sitio, lo registra y avisa a la cola.
        -> (subida, None) si todo va bien; (None, texto del error) si no (no queda nada a medias).
        El ``.parcial`` lo borra quien llama."""
        destino = ajustes.subidas_ruta / "videos" / f"{interview_id}{extension}"
        if not await run_in_threadpool(es_video, parcial):
            return None, "El fichero no es un vídeo"
        try:
            os.link(parcial, destino)  # atómico: falla si otra petición ya lo ocupó
        except FileExistsError:
            return None, "Ya existe una entrevista con ese nombre"
        try:
            subida = request.app.state.almacen.crear_subida(u.id, interview_id, persona, idioma, destino.name,
                                                            proyecto_id)
        except Exception as exc:
            destino.unlink(missing_ok=True)
            if not isinstance(exc, ValueError):
                log.exception("No se pudo registrar la subida")
                return None, "No se ha podido registrar la subida"
            if "proyecto" in str(exc):
                return None, "El proyecto ya no existe"
            return None, "Ya existe una entrevista con ese nombre"
        cola = getattr(request.app.state, "cola", None)
        if cola is not None:
            cola.avisar()
        return subida, None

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
        request.session[proyectos.SESION_PROYECTO] = request.app.state.almacen.proyecto_inicial(u.id).id
        return RedirectResponse("/panel/proyectos", status_code=303)

    @router.get("/registro")
    async def registro_form(request: Request):
        if not ajustes.secreto:
            return apagado()
        return pagina(request, "panel_registro.html", {
            "error": None, "email": "", "abierto": ajustes.registro_web, "min_contrasena": MIN_CONTRASENA})

    @router.post("/registro")
    async def registro(request: Request):
        if not ajustes.secreto:
            return apagado()
        if not ajustes.registro_web:
            raise HTTPException(403, "El registro desde la web no está activado")
        form = await request.form()
        email = str(form.get("email", "")).strip()
        contrasena = str(form.get("contrasena", ""))
        error = None
        if not EMAIL_VALIDO.match(email):
            error = "Escribe un correo válido"
        elif len(contrasena) < MIN_CONTRASENA:
            error = f"La contraseña necesita al menos {MIN_CONTRASENA} caracteres"
        elif contrasena != str(form.get("repetir", "")):
            error = "Las contraseñas no coinciden"
        if error is None:
            try:
                u = await run_in_threadpool(request.app.state.almacen.crear_usuario, email, contrasena)
            except ValueError:
                error = "No se ha podido crear la cuenta con ese correo"
        if error:
            return pagina(request, "panel_registro.html", {
                "error": error, "email": email, "abierto": True, "min_contrasena": MIN_CONTRASENA}, 400)
        request.session.clear()
        request.session["usuario_id"] = u.id
        request.session[proyectos.SESION_PROYECTO] = request.app.state.almacen.proyecto_inicial(u.id).id
        return RedirectResponse("/panel/proyectos", status_code=303)

    # La recuperación de contraseña aún no existe en el servidor: solo las pantallas.
    @router.get("/recuperar")
    async def recuperar_form(request: Request):
        if not ajustes.secreto:
            return apagado()
        return pagina(request, "panel_recuperar.html", {})

    @router.get("/recuperar/codigo")
    async def recuperar_codigo(request: Request):
        if not ajustes.secreto:
            return apagado()
        return pagina(request, "panel_recuperar_codigo.html", {})

    @router.get("/proyectos")
    async def lista_proyectos(request: Request):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        return pagina_proyectos(request, u) if u else a_entrar()

    @router.post("/videos/borrar")
    async def borrar_videos(request: Request):
        """Quita del proyecto activo los vídeos marcados en la página de vídeos."""
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        if proyectos.ve_demo(request.session):
            raise HTTPException(403, "Los vídeos de la demostración no se pueden borrar")
        form = await request.form()
        actual = proyecto_activo(request, u)
        # El formulario dice de qué proyecto vienen: si ya no es el activo, no se borra nada.
        if str(form.get("proyecto_id", "")) != str(actual.id):
            raise HTTPException(409, "El proyecto activo ha cambiado; vuelve a cargar la página")
        try:
            ids = {int(str(v)) for v in form.getlist("subida")}
        except ValueError:
            raise HTTPException(400, "Selección no válida")
        almacen = request.app.state.almacen
        borrados = fallidos = 0
        for sid in sorted(ids):
            if await run_in_threadpool(almacen.subida_de, u.id, sid, actual.id) is None:
                fallidos += 1
                continue
            try:
                hecha = await run_in_threadpool(borrado.borrar_entrevista, ajustes, almacen, sid, u.id)
            except Exception:
                log.exception("No se pudo borrar la subida %s", sid)
                hecha = None
            if hecha is None:
                fallidos += 1
            else:
                borrados += 1
        refrescar = getattr(request.app.state, "refrescar", None)
        if refrescar is not None and borrados:
            await run_in_threadpool(refrescar)
        return RedirectResponse(f"/catalogo?borrados={borrados}&fallidos={fallidos}", status_code=303)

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
        # Siempre de un proyecto: el que pide el navegador (si es de la cuenta) o el activo.
        pedido = request.query_params.get("proyecto")
        proyecto = proyecto_pedido(request, u, pedido) if pedido is not None else proyecto_activo(request, u)
        if proyecto is None:
            return JSONResponse({"detail": "No existe ese proyecto"}, status_code=404)
        orden = request.query_params.get("orden", "az")
        subidas = filtrar_y_ordenar(request.app.state.almacen.subidas_de(u.id, proyecto.id),
                                    request.query_params.get("buscar", "")[:120],
                                    orden if orden in ORDENES else "az")
        return JSONResponse([_json_subida(s) for s in subidas], headers={"Cache-Control": "no-store"})

    # --- Miniaturas ------------------------------------------------------

    def subida_propia(request: Request, u: Usuario, subida_id: int) -> Subida:
        """La subida, si es de la cuenta y de un proyecto; si no, 404 (igual que si no existiera)."""
        s = request.app.state.almacen.subida_de(u.id, subida_id)
        if s is None or s.proyecto_id is None:
            raise HTTPException(404, "No existe esa subida")
        return s

    def pagina_miniatura(request: Request, u: Usuario, s: Subida, error: str | None = None,
                         aviso: str | None = None, status: int = 200, previa: float | None = None):
        return pagina(request, "panel_miniatura.html", {
            "usuario": u, "s": s, "miniatura": url_miniatura(s), "error": error, "aviso": aviso,
            "max_mb": miniaturas.MAX_BYTES // (1024 * 1024), "previa": previa,
            "segundo": 5 if previa is None else previa,
        }, status)

    def leer_segundo(valor: object) -> float | None:
        """Segundo del vídeo escrito por la persona (admite coma decimal); None si no es un número."""
        try:
            n = float(str(valor if valor is not None else "0").replace(",", ".") or 0)
        except ValueError:
            return None
        return n if math.isfinite(n) else None

    @router.get("/subidas/{subida_id}/miniatura")
    async def miniatura_form(request: Request, subida_id: int, hecho: str = ""):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        s = subida_propia(request, u, subida_id)
        avisos = {"subida": "Miniatura guardada.", "capturada": "Fotograma guardado como miniatura.",
                  "borrada": "Miniatura eliminada: se muestran las iniciales."}
        if "segundo" in request.query_params:
            # Vista previa del fotograma: se enseña y se pide confirmación antes de guardarlo.
            segundo = leer_segundo(request.query_params["segundo"])
            if segundo is None:
                return pagina_miniatura(request, u, s, "Escribe el segundo con números", status=400)
            return pagina_miniatura(request, u, s, previa=round(segundo, 3))
        return pagina_miniatura(request, u, s, aviso=avisos.get(hecho))

    @router.get("/subidas/{subida_id}/miniatura/fotograma")
    async def miniatura_fotograma(request: Request, subida_id: int):
        """JPEG del fotograma pedido, sin guardarlo (para la vista previa)."""
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        s = subida_propia(request, u, subida_id)
        segundo = leer_segundo(request.query_params.get("segundo"))
        if segundo is None:
            raise HTTPException(400, "Escribe el segundo con números")
        try:
            datos = await run_in_threadpool(miniaturas.extraer_fotograma, ajustes, s, segundo)
        except miniaturas.ErrorMiniatura as exc:
            raise HTTPException(422, str(exc))
        return Response(datos, media_type="image/jpeg",
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})

    @router.post("/subidas/{subida_id}/miniatura")
    async def miniatura_subir(request: Request, subida_id: int):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        s = subida_propia(request, u, subida_id)
        try:
            declarado = int(request.headers.get("content-length", "0"))
        except ValueError:
            declarado = 0
        if declarado > miniaturas.MAX_BYTES + TROZO:
            return pagina_miniatura(request, u, s, f"La imagen pasa de {miniaturas.MAX_BYTES // (1024 * 1024)} MB", status=400)
        form = await request.form()
        archivo = form.get("imagen")
        if archivo is None or isinstance(archivo, str):
            return pagina_miniatura(request, u, s, "Elige una imagen", status=400)
        datos = await archivo.read(miniaturas.MAX_BYTES + 1)
        try:
            await run_in_threadpool(miniaturas.guardar_imagen, ajustes, request.app.state.almacen, s, datos)
        except miniaturas.ErrorMiniatura as exc:
            return pagina_miniatura(request, u, s, str(exc), status=400)
        except LookupError:
            raise HTTPException(404, "No existe esa subida")
        return RedirectResponse(f"/panel/subidas/{s.id}/miniatura?hecho=subida", status_code=303)

    @router.post("/subidas/{subida_id}/miniatura/capturar")
    async def miniatura_capturar(request: Request, subida_id: int):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        s = subida_propia(request, u, subida_id)
        form = await request.form()
        segundo = leer_segundo(form.get("segundo"))
        if segundo is None:
            return pagina_miniatura(request, u, s, "Escribe el segundo con números", status=400)
        try:
            await run_in_threadpool(miniaturas.capturar_fotograma, ajustes, request.app.state.almacen, s, segundo)
        except miniaturas.ErrorMiniatura as exc:
            return pagina_miniatura(request, u, s, str(exc), status=400)
        except LookupError:
            raise HTTPException(404, "No existe esa subida")
        return RedirectResponse(f"/panel/subidas/{s.id}/miniatura?hecho=capturada", status_code=303)

    @router.post("/subidas/{subida_id}/miniatura/borrar")
    async def miniatura_borrar(request: Request, subida_id: int):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        s = subida_propia(request, u, subida_id)
        try:
            await run_in_threadpool(miniaturas.borrar, ajustes, request.app.state.almacen, s)
        except LookupError:
            raise HTTPException(404, "No existe esa subida")
        return RedirectResponse(f"/panel/subidas/{s.id}/miniatura?hecho=borrada", status_code=303)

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
        proyecto = (proyecto_pedido(request, u, form.get("proyecto_id")) if "proyecto_id" in form
                    else proyecto_activo(request, u))

        error, interview_id, extension = validar_datos(
            request, u, proyecto, persona, idioma, getattr(archivo, "filename", None))
        if error:
            return rechazo(error)
        # Miniatura opcional: se valida antes de copiar el vídeo para no dejar nada a medias.
        imagen = form.get("miniatura")
        datos_miniatura = None
        if imagen is not None and not isinstance(imagen, str) and getattr(imagen, "filename", ""):
            datos_miniatura = await imagen.read(miniaturas.MAX_BYTES + 1)
            try:
                miniaturas.validar_imagen(datos_miniatura)
            except miniaturas.ErrorMiniatura as exc:
                return rechazo(f"Miniatura: {exc}")

        carpeta = ajustes.subidas_ruta / "videos"
        carpeta.mkdir(parents=True, exist_ok=True)
        if any(shutil.disk_usage(d).free < ajustes.min_libre_bytes
               for d in (carpeta, Path(tempfile.gettempdir()))):
            return rechazo("No queda espacio en el servidor")

        if (carpeta / f"{interview_id}{extension}").exists():
            return rechazo("Ya existe una entrevista con ese nombre")
        # Fichero temporal propio de esta petición: dos subidas a la vez no se mezclan.
        fd, nombre_parcial = tempfile.mkstemp(dir=carpeta, suffix=".parcial")
        os.close(fd)
        parcial = Path(nombre_parcial)
        try:
            cabe = await run_in_threadpool(_copiar, archivo.file, parcial, ajustes.max_subida_bytes)
            if not cabe:
                return rechazo(f"El vídeo pasa de {tamano_legible(ajustes.max_subida_bytes)}")
            subida, error = await terminar_desde_parcial(
                request, u, proyecto.id, parcial, interview_id, persona, idioma, extension)
            if error:
                return rechazo(error)
            if datos_miniatura:
                try:
                    await run_in_threadpool(miniaturas.guardar_imagen, ajustes, almacen, subida, datos_miniatura)
                except (miniaturas.ErrorMiniatura, LookupError, OSError):
                    log.warning("No se pudo guardar la miniatura de la subida %s", subida.id)
        finally:
            parcial.unlink(missing_ok=True)
        return RedirectResponse("/panel", status_code=303)

    # --- Subida por trozos (el túnel de Cloudflare rechaza cuerpos de más de 100 MB) ---

    def fallo(mensaje: str, status: int = 400):
        return JSONResponse({"error": mensaje}, status_code=status)

    @router.post("/subidas/iniciar")
    async def trozos_iniciar(request: Request):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        try:
            cuerpo = await request.json()
            persona = str(cuerpo.get("persona", "")).strip()
            idioma = str(cuerpo.get("idioma", "gl"))
            nombre = str(cuerpo.get("nombre", ""))
            tamano = cuerpo.get("tamano")
            proyecto = (proyecto_pedido(request, u, cuerpo.get("proyecto_id")) if "proyecto_id" in cuerpo
                        else proyecto_activo(request, u))
            if not isinstance(tamano, int) or isinstance(tamano, bool):
                raise ValueError
        except (ValueError, AttributeError):
            return fallo("Elige un vídeo")
        error, interview_id, extension = validar_datos(request, u, proyecto, persona, idioma, nombre)
        if error:
            return fallo(error)
        if tamano <= 0:
            return fallo("Elige un vídeo")
        if tamano > ajustes.max_subida_bytes:
            return fallo(f"El vídeo pasa de {tamano_legible(ajustes.max_subida_bytes)}")
        carpeta = ajustes.subidas_ruta / "videos"
        carpeta.mkdir(parents=True, exist_ok=True)
        # Primero se libera lo caducado: puede ser lo que ocupa el espacio que falta.
        await run_in_threadpool(trozos.limpiar_caducadas, ajustes)
        await run_in_threadpool(trozos.barrer_huerfanos, ajustes, request.app.state.almacen)
        if shutil.disk_usage(carpeta).free < ajustes.min_libre_bytes + tamano:
            return fallo("No queda espacio en el servidor")
        if (carpeta / f"{interview_id}{extension}").exists():
            return fallo("Ya existe una entrevista con ese nombre")
        token = await run_in_threadpool(
            trozos.iniciar, ajustes, u.id, persona, idioma, interview_id, extension, tamano, proyecto.id)
        return JSONResponse({"token": token, "trozo_bytes": ajustes.trozo_bytes})

    @router.put("/subidas/{token}/trozos/{n}")
    async def trozos_anadir(request: Request, token: str, n: int):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        meta = await run_in_threadpool(trozos.estado, ajustes, token, u.id)
        if meta is None:
            return fallo("No existe esa subida", 404)
        try:
            declarado = int(request.headers.get("content-length", "0"))
        except ValueError:
            declarado = 0
        if declarado > meta.get("trozo", ajustes.trozo_bytes):
            return fallo("El trozo es demasiado grande")
        bucle = asyncio.get_running_loop()
        flujo = request.stream().__aiter__()

        async def siguiente():
            try:
                return await flujo.__anext__()
            except StopAsyncIteration:
                return None

        def partes():
            # Corre en un hilo: pide cada pieza al bucle y la escribe en el fichero.
            while (pieza := asyncio.run_coroutine_threadsafe(siguiente(), bucle).result()) is not None:
                if pieza:
                    yield pieza

        try:
            recibidos = await run_in_threadpool(trozos.anadir_trozo, ajustes, token, u.id, n, partes())
        except KeyError:
            return fallo("No existe esa subida", 404)
        except ValueError as e:
            return fallo(str(e))
        return JSONResponse({"recibidos": recibidos})

    @router.post("/subidas/{token}/terminar")
    async def trozos_terminar(request: Request, token: str):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        meta = await run_in_threadpool(trozos.estado, ajustes, token, u.id)
        if meta is None:
            return fallo("No existe esa subida", 404)
        try:
            parcial = await run_in_threadpool(trozos.terminar, ajustes, token, u.id)
        except ValueError as e:
            return fallo(str(e))
        except KeyError:
            return fallo("No existe esa subida", 404)
        # El proyecto se vuelve a comprobar: pudo borrarse mientras llegaban los trozos.
        proyecto = proyecto_pedido(request, u, meta.get("proyecto_id"))
        if proyecto is None:
            parcial.unlink(missing_ok=True)
            return fallo("El proyecto ya no existe")
        try:
            subida, error = await terminar_desde_parcial(
                request, u, proyecto.id, parcial, meta["interview_id"], meta["persona"], meta["idioma"], meta["ext"])
        finally:
            # El token ya no existe (terminar lo cerró): si algo falla, hay que empezar de nuevo.
            parcial.unlink(missing_ok=True)
        if error:
            return fallo(error)
        return JSONResponse({"id": subida.id, "interview_id": subida.interview_id})

    @router.delete("/subidas/{token}")
    async def trozos_cancelar(request: Request, token: str):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        if await run_in_threadpool(trozos.estado, ajustes, token, u.id) is None:
            return fallo("No existe esa subida", 404)
        await run_in_threadpool(trozos.cancelar, ajustes, token, u.id)
        return JSONResponse({"ok": True})

    @router.post("/subidas/{subida_id}/reintentar")
    async def reintentar(request: Request, subida_id: int):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        almacen = request.app.state.almacen
        subida = await run_in_threadpool(almacen.subida_de, u.id, subida_id)
        if subida is None:
            raise HTTPException(404, "No existe esa subida")
        if subida.estado != "error":
            raise HTTPException(400, "Solo se pueden reintentar las subidas con error")
        # Los pasos ya hechos se saltan: sus ficheros siguen en disco.
        await run_in_threadpool(almacen.cambiar_estado, subida.id, "subido", None)
        cola = getattr(request.app.state, "cola", None)
        if cola is not None:
            cola.avisar()
        return RedirectResponse("/panel", status_code=303)

    @router.post("/subidas/{subida_id}/borrar")
    async def borrar(request: Request, subida_id: int):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        almacen = request.app.state.almacen
        # Solo el dueño: una subida ajena responde igual que una que no existe.
        if await run_in_threadpool(almacen.subida_de, u.id, subida_id) is None:
            raise HTTPException(404, "No existe esa subida")
        await run_in_threadpool(borrado.borrar_entrevista, ajustes, almacen, subida_id, u.id)
        refrescar = getattr(request.app.state, "refrescar", None)
        if refrescar is not None:
            await run_in_threadpool(refrescar)
        return RedirectResponse("/panel", status_code=303)

    # --- Proyectos -------------------------------------------------------

    def volver_a(form, defecto: str = "/panel") -> str:
        destino = str(form.get("volver", "") or "")
        # Solo páginas propias conocidas: nunca se redirige a lo que mande el formulario.
        for ruta in ("/panel/claves", "/panel/proyectos", "/panel", "/resultados", "/catalogo", "/"):
            if destino == ruta:
                return ruta
        return defecto

    @router.post("/proyecto")
    async def elegir_proyecto(request: Request):
        """Cambia el proyecto activo (o pasa a ver la demo con ``proyecto=demo``)."""
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        form = await request.form()
        valor = str(form.get("proyecto", ""))
        if valor == "demo":
            proyectos.elegir(request.session, None)
        else:
            proyecto = proyecto_pedido(request, u, valor)
            if proyecto is None:
                raise HTTPException(404, "No existe ese proyecto")
            proyectos.elegir(request.session, proyecto)
        return RedirectResponse(volver_a(form), status_code=303)

    @router.post("/proyectos")
    async def crear_proyecto(request: Request):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        form = await request.form()
        try:
            proyecto = await run_in_threadpool(
                request.app.state.almacen.crear_proyecto, u.id, str(form.get("nombre", "")))
        except ValueError as exc:
            if volver_a(form) == "/panel/proyectos":
                return pagina_proyectos(request, u, str(exc), 400)
            return pagina_panel(request, u, str(exc), 400)
        proyectos.elegir(request.session, proyecto)
        return RedirectResponse(volver_a(form), status_code=303)

    @router.post("/proyectos/{proyecto_id}/borrar")
    async def borrar_proyecto(request: Request, proyecto_id: int):
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        almacen = request.app.state.almacen
        if almacen.proyecto_de(u.id, proyecto_id) is None:
            raise HTTPException(404, "No existe ese proyecto")
        if len(almacen.proyectos_de(u.id)) <= 1:
            return pagina_panel(request, u, "No se puede borrar el único proyecto", 400)
        if not await run_in_threadpool(almacen.borrar_proyecto, u.id, proyecto_id):
            return pagina_panel(request, u, "Solo se pueden borrar proyectos vacíos", 400)
        shutil.rmtree(ajustes.indice_subidas_ruta / f"p{int(proyecto_id)}", ignore_errors=True)
        if request.session.get(proyectos.SESION_PROYECTO) == proyecto_id:
            request.session.pop(proyectos.SESION_PROYECTO, None)
        return RedirectResponse(volver_a(await request.form()), status_code=303)

    @router.post("/mover")
    async def mover_o_copiar(request: Request):
        """Mueve o copia las entrevistas marcadas a otro proyecto de la cuenta."""
        if not ajustes.secreto:
            return apagado()
        u = usuario_de(request)
        if not u:
            return a_entrar()
        form = await request.form()
        accion = str(form.get("accion", ""))
        if accion not in ("mover", "copiar"):
            return pagina_panel(request, u, "Elige mover o copiar", 400)
        try:
            ids = [int(str(v)) for v in form.getlist("subida")]
            destino = int(str(form.get("destino", "")))
        except ValueError:
            return pagina_panel(request, u, "Elige las entrevistas y el proyecto de destino", 400)
        if not ids:
            return pagina_panel(request, u, "Elige al menos una entrevista", 400)
        almacen = request.app.state.almacen
        hacer = proyectos.mover if accion == "mover" else proyectos.copiar
        try:
            hechas = await run_in_threadpool(hacer, ajustes, almacen, u.id, ids, destino)
        except LookupError:
            raise HTTPException(404, "No existe esa subida o ese proyecto")
        except ValueError as exc:
            return pagina_panel(request, u, str(exc), 400)
        except Exception:
            log.exception("No se pudo %s las entrevistas", accion)
            return pagina_panel(request, u, f"No se ha podido {accion} las entrevistas", 500)
        refrescar = getattr(request.app.state, "refrescar", None)
        if refrescar is not None:
            await run_in_threadpool(refrescar)
        cola = getattr(request.app.state, "cola", None)
        if cola is not None and any(s is not None and s.estado == "indexar" for s in hechas):
            cola.avisar()
        return RedirectResponse("/panel", status_code=303)

    return router
