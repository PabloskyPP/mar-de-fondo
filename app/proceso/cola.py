"""Cola de proceso: audio, transcripción, capítulos y vectores de búsqueda. Un hilo, una subida cada vez."""

from __future__ import annotations

import logging
import threading
from typing import Callable

from ..config import Ajustes
from ..jsonatomico import escribir_json, leer_json_valido
from ..subidas import Almacen, Subida
from .. import borrado, vectores
from . import salida
from .audio import ErrorProceso, extraer_audio
from .categorizar import frases_desde_scribe
from .scribe import Transcriptor

log = logging.getLogger("mardefondo.cola")

# (respuesta de Scribe, subida, clave de OpenRouter): escribe capítulos e historias y los devuelve.
Segmentador = Callable[[dict, Subida, str], tuple[list[dict], list[dict]]]


class Cola:
    def __init__(self, ajustes: Ajustes, almacen: Almacen, transcriptor: Transcriptor,
                 segmentador: Segmentador | None, al_terminar: Callable[[], None],
                 al_indexar: Callable[[], None] | None = None, enviar_vectores: Callable | None = None):
        self.ajustes = ajustes
        self.almacen = almacen
        self.transcriptor = transcriptor
        self.segmentador = segmentador
        self.al_terminar = al_terminar
        # Avisa al buscador de que el índice de las subidas ha cambiado.
        self.al_indexar = al_indexar
        # Sustituye a httpx.post al pedir los vectores (pruebas, demo sin coste).
        self.enviar_vectores = enviar_vectores
        self._despertar = threading.Event()
        self._parar = threading.Event()
        self._hilo: threading.Thread | None = None

    def _terminar(self) -> None:
        try:
            self.al_terminar()
        except Exception:
            log.exception("No se pudo recargar el catálogo")

    def procesar(self, subida: Subida) -> None:
        """Hace los pasos que faltan. Nunca lanza: cualquier fallo deja la subida en «error»."""
        try:
            self._pasos(subida)
        except ErrorProceso as exc:
            if not self._borrada(subida):
                self._fallar(subida, str(exc))
        except Exception as exc:
            if not self._borrada(subida):
                log.exception("Error inesperado procesando %s", subida.interview_id)
                self._fallar(subida, f"Error inesperado: {type(exc).__name__}")
        else:
            self._borrada(subida)

    def _borrada(self, subida: Subida) -> bool:
        """Si la borraron mientras se procesaba, quita lo que se haya escrito después."""
        try:
            if self.almacen.subida(subida.id) is not None:
                return False
            borrado.limpiar_borrada(self.ajustes, self.almacen, subida)
            log.info("La subida %s se borró durante el proceso; se limpian sus restos", subida.interview_id)
            if self.al_indexar:
                self.al_indexar()
        except Exception:
            log.exception("No se pudieron limpiar los restos de %s", subida.interview_id)
        self._terminar()
        return True

    def _fallar(self, subida: Subida, motivo: str) -> None:
        try:
            self.almacen.cambiar_estado(subida.id, "error", motivo)
        except Exception:
            log.exception("No se pudo guardar el error de %s", subida.interview_id)
        self._terminar()

    def _pasos(self, subida: Subida) -> None:
        if subida.estado == "indexar":
            # Tras mover o copiar: los datos ya están; solo faltan los índices (el del origen y el
            # del destino: se rehacen los de todos los proyectos de la cuenta). Sin llamadas externas.
            for proyecto in self.almacen.proyectos_de(subida.usuario_id):
                vectores.reconstruir_indice(self.ajustes, self.almacen, proyecto.id)
            self._avisar_indice()
            self.almacen.cambiar_estado(subida.id, "categorizado")
            self._terminar()
            return
        raiz = self.ajustes.subidas_ruta
        clave_eleven, clave_openrouter = self.almacen.claves(subida.usuario_id)

        ruta = salida.ruta_transcripcion(self.ajustes, subida.interview_id)
        # «Hecho» = el fichero existe y se lee bien; uno a medias se borra y se rehace.
        transcripcion = leer_json_valido(ruta)
        if transcripcion is None:
            wav = raiz / "audio" / f"{subida.interview_id}.wav"
            # «audio» cubre la extracción y la llamada a Scribe (el panel lo dice así).
            self.almacen.cambiar_estado(subida.id, "audio")
            if not wav.exists():
                extraer_audio(raiz / "videos" / subida.video, wav)
            if not clave_eleven:
                raise ErrorProceso("Falta la clave de ElevenLabs")
            transcripcion = self.transcriptor(wav, subida.idioma, clave_eleven)
            if not isinstance(transcripcion, dict) or not isinstance(transcripcion.get("words"), list):
                raise ErrorProceso("ElevenLabs devolvió una respuesta sin palabras")
            escribir_json(ruta, transcripcion)
            wav.unlink(missing_ok=True)  # el WAV es solo un paso intermedio

        # Con la transcripción en disco, el registro se repite siempre (es idempotente):
        # si el proceso murió justo después de guardarla, aquí se completa.
        salida.registrar_video(self.ajustes, subida.interview_id, subida.persona, subida.video)
        self.almacen.guardar_transcripcion(subida.id, transcripcion, frases_desde_scribe(transcripcion))
        if self.almacen.subida(subida.id).estado in ("subido", "audio"):
            self.almacen.cambiar_estado(subida.id, "transcrito")
        self._terminar()

        if self.segmentador is None:
            return

        # Tarea 6: segmentar con OpenRouter.
        if not clave_openrouter:
            raise ErrorProceso("Falta la clave de OpenRouter")
        temas, historias = self.segmentador(transcripcion, subida, clave_openrouter)
        self.almacen.guardar_capitulos(subida.id, temas, historias)
        self._indexar(subida, temas, historias, clave_openrouter)
        self.almacen.cambiar_estado(subida.id, "categorizado")
        self._terminar()

    def _indexar(self, subida: Subida, temas: list[dict], historias: list[dict], clave: str) -> None:
        """Vectores de los capítulos (se pagan una vez) e índice de búsqueda de las subidas."""
        # Si lo guardado no es exactamente lo de ahora (p. ej. capítulos rehechos), se pide de nuevo.
        ids = [t["id"] for t in temas] + [h["id"] for h in historias]
        if self.almacen.ids_vectores(subida.id) != set(ids):
            matriz = vectores.pedir_vectores(
                [vectores.texto_tema(t) for t in temas] + [vectores.texto_historia(h) for h in historias],
                clave, self.ajustes, enviar=self.enviar_vectores)
            tipos = ["tema"] * len(temas) + ["historia"] * len(historias)
            self.almacen.guardar_vectores(
                subida.id, [(i, tipo, matriz[n].tobytes()) for n, (i, tipo) in enumerate(zip(ids, tipos))],
                self.ajustes.modelo_embeddings)
        self._reconstruir(subida)

    def _reconstruir(self, subida: Subida) -> None:
        # El proyecto se lee de la base de datos: la subida pudo cambiar de proyecto en la cola.
        actual = self.almacen.subida(subida.id)
        if actual is None or actual.proyecto_id is None:
            return
        vectores.reconstruir_indice(self.ajustes, self.almacen, actual.proyecto_id)
        self._avisar_indice()

    def _avisar_indice(self) -> None:
        if self.al_indexar:
            try:
                self.al_indexar()
            except Exception:
                log.exception("No se pudo recargar el índice de búsqueda")

    def procesar_pendientes(self) -> None:
        for subida in self.almacen.pendientes():
            self.procesar(subida)

    # --- Hilo ------------------------------------------------------------

    def avisar(self) -> None:
        self._despertar.set()

    def iniciar(self) -> None:
        if self._hilo and self._hilo.is_alive():
            return
        self._parar.clear()
        self._hilo = threading.Thread(target=self._bucle, name="cola-mdf", daemon=True)
        self._hilo.start()

    def _bucle(self) -> None:
        while not self._parar.is_set():
            self._despertar.clear()  # antes de mirar: un aviso durante el proceso no se pierde
            try:
                self.procesar_pendientes()
            except Exception:
                log.exception("Fallo en la cola; sigue en marcha")
            self._despertar.wait()

    def parar(self) -> None:
        self._parar.set()
        self._despertar.set()
        if self._hilo:
            self._hilo.join(timeout=5)
            self._hilo = None
