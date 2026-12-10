"""Configuración del portal.

Todo se puede definir con variables de entorno con prefijo ``MDF_`` o en un
archivo ``.env`` en la raíz del repositorio (ver ``.env.example``).

Las rutas relativas se resuelven respecto a la raíz del repositorio, no
respecto al directorio desde el que se lanza ``uvicorn``.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

RAIZ = Path(__file__).resolve().parent.parent

# Nombre de exportación del cuaderno: playlist_20261022T190150790698Z.json
_PATRON_FECHA_ARCHIVO = re.compile(r"(\d{8})T(\d{6})")


class Ajustes(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MDF_",
        env_file=RAIZ / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Datos versionables de la demo.
    datos_dir: Path = Path("datos/demo")
    playlist_archivo: str = "playlist.json"
    mapa_videos_archivo: str = "video_mapping.json"
    # Capítulos (segmentos temáticos) de todas las entrevistas.
    temas_archivo: str = "temas_preparados.json"
    # Carpeta con una transcripción con marcas temporales por entrevista. Por
    # defecto, «transcripciones» dentro de la carpeta de datos.
    transcripciones_dir: Path | None = None
    # Excepciones: {"interview_id": "archivo.json"} (relativo a la carpeta de
    # transcripciones, o ruta absoluta). En .env va como JSON en una línea.
    transcripciones_extra: dict[str, str] = Field(default_factory=dict)
    # Opcional: metadatos (título, lugar, temas) y, si no hay otra fuente,
    # capítulos y transcripción en el formato propio del portal.
    entrevistas_archivo: str = "entrevistas.json"
    # Procedencia del corpus (modelo, versión, fecha y duración del audio).
    manifest_corpus_archivo: str = "manifest_corpus.json"

    # --- Buscador en directo (BGE-M3 + FAISS) ---------------------------------
    # "auto": se activa si están los archivos y las dependencias; "off": nunca.
    buscador: str = "auto"
    # Corpus de historias (los temas son ``temas_archivo``).
    historias_archivo: str = "historias_preparadas.json"
    # Carpeta con temas.faiss, historias.faiss, los mapas y manifest_indice.json.
    # Por defecto, «indice» dentro de la carpeta de datos.
    indice_dir: Path | None = None
    # Modelo que codifica la CONSULTA. Debe ser el mismo con el que se
    # construyó el índice. Puede ser una ruta local con una copia del modelo.
    modelo_consultas: str = "BAAI/bge-m3"
    modelo_dispositivo: str = ""  # "" = automático (cuda si hay, si no cpu)
    # Cómo se codifican las consultas (y los capítulos subidos): "openrouter" (BGE-M3 por la
    # API de OpenRouter, sin cargar el modelo) o "local" (SentenceTransformer, necesita el extra
    # «busqueda»). OpenRouter no sirve este modelo por su ruta UE: los textos salen de la UE
    # (decisión de Agus, 06/12).
    embeddings: str = "openrouter"
    url_embeddings: str = "https://openrouter.ai/api/v1/embeddings"
    modelo_embeddings: str = "baai/bge-m3"
    # Clave del servidor para vectorizar las consultas del buscador (que es público).
    # Solo en .env: nunca en git ni en los logs.
    openrouter_clave: str = ""
    # Carga el modelo al arrancar en vez de en la primera consulta.
    buscador_precarga: bool = False
    # Búsqueda guardada de referencia: aporta el texto y la fecha de la consulta
    # de la demostración y sirve para validar el buscador.
    busqueda_referencia_archivo: str = "busqueda_referencia.json"

    # Carpeta local con los MP4. Sin ella el portal arranca igualmente, pero
    # cada entrevista mostrará «vídeo no disponible».
    videos_dir: Path | None = None

    # Excepciones por entrevista: {"interview_id": "otro nombre.mp4"} o ruta
    # absoluta. En .env va como JSON en una línea.
    videos_extra: dict[str, str] = Field(default_factory=dict)

    # La lista exportada no incluye el texto de la consulta ni la fecha.
    # Si los conoces, indícalos aquí para mostrarlos en pantalla.
    demo_consulta: str = ""
    demo_fecha: str = ""

    # --- Subidas (vídeo -> transcripción -> capítulos) ------------------------
    # Nada de lo que genera una subida se escribe en datos/demo.
    subidas_dir: Path = Path("datos/subidas")
    # Frase larga con la que se cifran las claves guardadas.
    secreto: str = ""
    # true detrás de https (la cookie de sesión solo viaja por conexión segura).
    cookie_segura: bool = False
    # true (por defecto) deja crear cuentas desde /panel/registro; false las limita a app.usuarios.
    registro_web: bool = True
    modelo_segmentacion: str = "anthropic/claude-sonnet-5.5"
    elevenlabs_url: str = "https://api.elevenlabs.io/v1/speech-to-text"
    openrouter_url: str = "https://eu.openrouter.ai/api/v1"
    max_subida_bytes: int = 2 * 1024**3
    min_libre_bytes: int = 5 * 1024**3
    # Tamaño de cada trozo de la subida (Cloudflare rechaza cuerpos de más de 100 MB).
    trozo_bytes: int = 64 * 1024**2
    # Lanza el procesado al terminar la subida. "scribe" o "falso" (demo local).
    cola_automatica: bool = True
    transcriptor: str = "scribe"

    def _absoluta(self, ruta: Path) -> Path:
        ruta = ruta.expanduser()
        return ruta if ruta.is_absolute() else RAIZ / ruta

    @property
    def datos_ruta(self) -> Path:
        return self._absoluta(self.datos_dir)

    @property
    def indice_ruta(self) -> Path:
        if self.indice_dir is not None:
            return self._absoluta(self.indice_dir)
        return self.datos_ruta / "indice"

    @property
    def indice_subidas_ruta(self) -> Path:
        return self.subidas_ruta / "indice"

    @property
    def transcripciones_ruta(self) -> Path:
        if self.transcripciones_dir is not None:
            return self._absoluta(self.transcripciones_dir)
        return self.datos_ruta / "transcripciones"

    @property
    def subidas_ruta(self) -> Path:
        return self._absoluta(self.subidas_dir)

    @property
    def videos_ruta(self) -> Path | None:
        return self._absoluta(self.videos_dir) if self.videos_dir else None


@lru_cache
def obtener_ajustes() -> Ajustes:
    return Ajustes()


def fecha_desde_nombre(nombre_archivo: str) -> str:
    """Intenta leer la fecha de exportación del nombre original del archivo."""
    m = _PATRON_FECHA_ARCHIVO.search(nombre_archivo)
    if not m:
        return ""
    try:
        dt = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
    except ValueError:
        return ""
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
