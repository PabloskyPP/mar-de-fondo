"""Almacén SQLite de cuentas y subidas.

Una conexión por llamada: lo usan a la vez el hilo de la cola y las peticiones.
"""

from __future__ import annotations

import json
import logging
import re
import sqlite3
import unicodedata
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app import seguridad

log = logging.getLogger("mardefondo.subidas")

# «indexar»: los datos están completos pero hay que rehacer el índice de búsqueda de su proyecto
# (p. ej. tras mover o copiar si falló la reconstrucción). La cola lo hace sin llamar a servicios externos.
ESTADOS = ("subido", "audio", "transcrito", "categorizado", "indexar", "error")
# Estados en los que la cola no tiene nada en marcha: solo entonces se puede mover o copiar.
ESTADOS_QUIETOS = ("categorizado", "error")
NOMBRE_PROYECTO_INICIAL = "Proyecto inicial"
MAX_NOMBRE_PROYECTO = 80


@dataclass(frozen=True)
class Usuario:
    id: int
    email: str
    tiene_claves: bool


@dataclass(frozen=True)
class Subida:
    id: int
    usuario_id: int
    interview_id: str
    persona: str
    idioma: str  # "gl" | "es"
    video: str  # nombre del fichero en videos/
    estado: str
    error: str | None
    creado: str  # ISO 8601 UTC
    actualizado: str
    proyecto_id: int | None = None  # None: subida antigua sin proyecto asignado (no la ve nadie)
    miniatura: str | None = None  # nombre del fichero en miniaturas/ (None: se usa el marcador)


@dataclass(frozen=True)
class Proyecto:
    id: int
    usuario_id: int
    nombre: str
    creado: str


def _ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def interview_id_de(persona: str) -> str:
    """«María José Liñares» -> «Maria_Jose_Linares». Vacío si no queda nada."""
    sin_marcas = "".join(
        c for c in unicodedata.normalize("NFKD", persona) if not unicodedata.combining(c)
    )
    return re.sub(r"[^A-Za-z0-9]+", "_", sin_marcas).strip("_")


def interview_id_interno(proyecto_id: int, persona: str) -> str:
    """Identificador interno de una entrevista subida: «p<proyecto>_<nombre>».

    El nombre visible es ``persona``; el identificador lleva el proyecto delante para que dos
    proyectos (de la misma cuenta o de otras) puedan tener entrevistas con el mismo nombre sin que
    choquen sus ficheros, capítulos (``…_seg01``), historias (``…_hist01``) ni vectores. El
    identificador es único en toda la base y no cambia al mover la entrevista a otro proyecto.
    Vacío si el nombre no deja nada.
    """
    base = interview_id_de(persona)
    return f"p{int(proyecto_id)}_{base}" if base else ""


_ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    contrasena TEXT NOT NULL,
    clave_elevenlabs TEXT,
    clave_openrouter TEXT,
    creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS proyectos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
    nombre TEXT NOT NULL,
    creado TEXT NOT NULL,
    UNIQUE (usuario_id, nombre)
);
CREATE TABLE IF NOT EXISTS subidas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
    interview_id TEXT NOT NULL UNIQUE,
    persona TEXT NOT NULL,
    idioma TEXT NOT NULL,
    video TEXT NOT NULL,
    estado TEXT NOT NULL,
    error TEXT,
    creado TEXT NOT NULL,
    actualizado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS transcripciones (
    subida_id INTEGER PRIMARY KEY REFERENCES subidas(id),
    idioma TEXT,
    duracion REAL,
    texto TEXT NOT NULL,
    scribe TEXT NOT NULL,
    creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS frases (
    subida_id INTEGER NOT NULL REFERENCES subidas(id),
    n INTEGER NOT NULL,
    inicio REAL NOT NULL,
    fin REAL NOT NULL,
    texto TEXT NOT NULL,
    PRIMARY KEY (subida_id, n)
);
CREATE TABLE IF NOT EXISTS capitulos (
    id TEXT PRIMARY KEY,
    subida_id INTEGER NOT NULL REFERENCES subidas(id),
    titulo TEXT NOT NULL,
    resumen TEXT NOT NULL,
    inicio REAL NOT NULL,
    fin REAL NOT NULL,
    texto TEXT NOT NULL,
    datos TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS historias (
    id TEXT PRIMARY KEY,
    subida_id INTEGER NOT NULL REFERENCES subidas(id),
    titulo TEXT NOT NULL,
    resumen TEXT NOT NULL,
    datos TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS vectores (
    id TEXT PRIMARY KEY,
    subida_id INTEGER NOT NULL REFERENCES subidas(id),
    tipo TEXT NOT NULL CHECK (tipo IN ('tema', 'historia')),
    modelo TEXT NOT NULL,
    vector BLOB NOT NULL
);
"""

_COLUMNAS_SUBIDA = ("id, usuario_id, interview_id, persona, idioma, video, estado, error, creado, actualizado, "
                    "proyecto_id, miniatura")


def _subida(fila) -> Subida | None:
    return Subida(*fila) if fila else None


class Almacen:
    def __init__(self, ruta_db: Path, secreto: str):
        self.ruta_db = Path(ruta_db)
        self.secreto = secreto
        self.ruta_db.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conexion()) as con, con:
            con.executescript(_ESQUEMA)
            columnas = {c[1] for c in con.execute("PRAGMA table_info(subidas)")}
            if "proyecto_id" not in columnas:
                # Bases anteriores a los proyectos: la columna queda vacía hasta que
                # ``app.migracion`` asigne cada subida al proyecto inicial de su cuenta.
                con.execute("ALTER TABLE subidas ADD COLUMN proyecto_id INTEGER REFERENCES proyectos(id)")
            if "miniatura" not in columnas:
                # Miniatura opcional de cada vídeo (solo el nombre del fichero, nunca una ruta).
                con.execute("ALTER TABLE subidas ADD COLUMN miniatura TEXT")
            con.execute("CREATE INDEX IF NOT EXISTS subidas_proyecto ON subidas (proyecto_id)")

    def _conexion(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.ruta_db, timeout=10)
        con.execute("PRAGMA journal_mode=WAL")
        # SQLite no aplica las claves foráneas si no se pide en cada conexión.
        con.execute("PRAGMA foreign_keys = ON")
        return con

    def errores_integridad(self) -> list[tuple]:
        """Filas que incumplen una clave foránea (``PRAGMA foreign_key_check``). Vacío si todo cuadra."""
        with closing(self._conexion()) as con:
            return con.execute("PRAGMA foreign_key_check").fetchall()

    def _exigir_secreto(self) -> None:
        if not self.secreto:
            raise ValueError("Falta MDF_SECRETO")

    # --- Cuentas -----------------------------------------------------------

    def crear_usuario(self, email: str, contrasena: str) -> Usuario:
        email = email.strip().lower()
        try:
            with closing(self._conexion()) as con, con:
                cur = con.execute(
                    "INSERT INTO usuarios (email, contrasena, creado) VALUES (?, ?, ?)",
                    (email, seguridad.hash_contrasena(contrasena), _ahora()),
                )
        except sqlite3.IntegrityError as e:
            raise ValueError(f"Ya existe una cuenta con {email}") from e
        return Usuario(cur.lastrowid, email, False)

    def autenticar(self, email: str, contrasena: str) -> Usuario | None:
        email = email.strip().lower()
        with closing(self._conexion()) as con:
            fila = con.execute(
                "SELECT id, email, contrasena, clave_elevenlabs, clave_openrouter "
                "FROM usuarios WHERE email = ?",
                (email,),
            ).fetchone()
        if not fila or not seguridad.verificar_contrasena(contrasena, fila[2]):
            return None
        return Usuario(fila[0], fila[1], bool(fila[3] and fila[4]))

    def usuario(self, usuario_id: int) -> Usuario | None:
        with closing(self._conexion()) as con:
            fila = con.execute(
                "SELECT id, email, clave_elevenlabs, clave_openrouter FROM usuarios WHERE id = ?",
                (usuario_id,),
            ).fetchone()
        return Usuario(fila[0], fila[1], bool(fila[2] and fila[3])) if fila else None

    def guardar_claves(self, usuario_id: int, elevenlabs: str | None, openrouter: str | None) -> None:
        """None o cadena vacía = no cambia esa clave."""
        self._exigir_secreto()
        with closing(self._conexion()) as con, con:
            for columna, valor in (("clave_elevenlabs", elevenlabs), ("clave_openrouter", openrouter)):
                if valor:
                    con.execute(
                        f"UPDATE usuarios SET {columna} = ? WHERE id = ?",
                        (seguridad.cifrar(valor, self.secreto), usuario_id),
                    )

    def claves(self, usuario_id: int) -> tuple[str | None, str | None]:
        self._exigir_secreto()
        with closing(self._conexion()) as con:
            fila = con.execute(
                "SELECT clave_elevenlabs, clave_openrouter FROM usuarios WHERE id = ?",
                (usuario_id,),
            ).fetchone()
        if not fila:
            return None, None
        return tuple(self._descifrar(usuario_id, c) for c in fila)

    def _descifrar(self, usuario_id: int, cifrado: str | None) -> str | None:
        """Una clave que no se puede descifrar (secreto cambiado) cuenta como no guardada."""
        if not cifrado:
            return None
        try:
            return seguridad.descifrar(cifrado, self.secreto)
        except ValueError:
            log.warning("No se puede descifrar una clave del usuario %s: ¿ha cambiado MDF_SECRETO?",
                        usuario_id)
            return None

    def mascaras(self, usuario_id: int) -> tuple[str, str]:
        eleven, openr = self.claves(usuario_id)
        return seguridad.mascara(eleven or ""), seguridad.mascara(openr or "")

    # --- Subidas -----------------------------------------------------------
    #
    # Los métodos que reciben solo ``subida_id`` son internos (cola de proceso, servicios de
    # confianza). Las rutas de usuario usan los que exigen ``usuario_id``, que comprueban la
    # propiedad en la propia consulta.

    # --- Proyectos -----------------------------------------------------------
    #
    # Cuenta -> proyectos -> subidas -> datos derivados. Los métodos que reciben ``usuario_id``
    # comprueban la titularidad del proyecto en la propia consulta.

    def crear_proyecto(self, usuario_id: int, nombre: str) -> Proyecto:
        nombre = " ".join((nombre or "").split())
        if not nombre:
            raise ValueError("Escribe el nombre del proyecto")
        if len(nombre) > MAX_NOMBRE_PROYECTO:
            raise ValueError("El nombre del proyecto es demasiado largo")
        try:
            with closing(self._conexion()) as con, con:
                cur = con.execute("INSERT INTO proyectos (usuario_id, nombre, creado) VALUES (?, ?, ?)",
                                  (usuario_id, nombre, _ahora()))
        except sqlite3.IntegrityError as e:
            if "FOREIGN KEY" in str(e).upper():
                raise ValueError(f"No existe la cuenta {usuario_id}") from e
            raise ValueError("Ya tienes un proyecto con ese nombre") from e
        return self.proyecto(cur.lastrowid)

    def proyecto(self, proyecto_id: int) -> Proyecto | None:
        with closing(self._conexion()) as con:
            fila = con.execute("SELECT id, usuario_id, nombre, creado FROM proyectos WHERE id = ?",
                               (proyecto_id,)).fetchone()
        return Proyecto(*fila) if fila else None

    def proyecto_de(self, usuario_id: int, proyecto_id: int) -> Proyecto | None:
        """El proyecto solo si es de ``usuario_id`` (None si no existe o es de otra cuenta)."""
        if not isinstance(proyecto_id, int) or isinstance(proyecto_id, bool):
            return None
        with closing(self._conexion()) as con:
            fila = con.execute(
                "SELECT id, usuario_id, nombre, creado FROM proyectos WHERE id = ? AND usuario_id = ?",
                (proyecto_id, usuario_id)).fetchone()
        return Proyecto(*fila) if fila else None

    def proyectos_de(self, usuario_id: int) -> list[Proyecto]:
        with closing(self._conexion()) as con:
            filas = con.execute("SELECT id, usuario_id, nombre, creado FROM proyectos "
                                "WHERE usuario_id = ? ORDER BY id", (usuario_id,)).fetchall()
        return [Proyecto(*f) for f in filas]

    def proyecto_inicial(self, usuario_id: int) -> Proyecto:
        """El primer proyecto de la cuenta; si no tiene ninguno, crea el «Proyecto inicial»."""
        with closing(self._conexion()) as con, con:
            con.execute("BEGIN IMMEDIATE")  # dos peticiones a la vez no crean dos
            fila = con.execute("SELECT id FROM proyectos WHERE usuario_id = ? ORDER BY id LIMIT 1",
                               (usuario_id,)).fetchone()
            if fila is None:
                nombre = NOMBRE_PROYECTO_INICIAL
                n = 2
                while con.execute("SELECT 1 FROM proyectos WHERE usuario_id = ? AND nombre = ?",
                                  (usuario_id, nombre)).fetchone():
                    nombre, n = f"{NOMBRE_PROYECTO_INICIAL} {n}", n + 1
                fila = (con.execute("INSERT INTO proyectos (usuario_id, nombre, creado) VALUES (?, ?, ?)",
                                    (usuario_id, nombre, _ahora())).lastrowid,)
        return self.proyecto(fila[0])

    def borrar_proyecto(self, usuario_id: int, proyecto_id: int) -> bool:
        """Borra un proyecto vacío de la cuenta. False si no es suyo o aún tiene entrevistas."""
        with closing(self._conexion()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            if con.execute("SELECT 1 FROM proyectos WHERE id = ? AND usuario_id = ?",
                           (proyecto_id, usuario_id)).fetchone() is None:
                return False
            if con.execute("SELECT 1 FROM subidas WHERE proyecto_id = ?", (proyecto_id,)).fetchone():
                return False
            con.execute("DELETE FROM proyectos WHERE id = ?", (proyecto_id,))
        return True

    # --- Subidas -----------------------------------------------------------
    #
    # Los métodos que reciben solo ``subida_id`` son internos (cola de proceso, servicios de
    # confianza). Las rutas de usuario usan los que exigen ``usuario_id``, que comprueban la
    # propiedad en la propia consulta.

    def crear_subida(
        self, usuario_id: int, interview_id: str, persona: str, idioma: str, video: str,
        proyecto_id: int | None = None,
    ) -> Subida:
        """Registra la subida en ``proyecto_id`` (por defecto, el proyecto inicial de la cuenta).

        El proyecto tiene que ser de la cuenta: se comprueba en la misma transacción.
        """
        if proyecto_id is None:
            if self.usuario(usuario_id) is None:
                raise ValueError(f"No existe la cuenta {usuario_id}")
            proyecto_id = self.proyecto_inicial(usuario_id).id
        ahora = _ahora()
        try:
            with closing(self._conexion()) as con, con:
                if con.execute("SELECT 1 FROM proyectos WHERE id = ? AND usuario_id = ?",
                               (proyecto_id, usuario_id)).fetchone() is None:
                    raise ValueError(f"No existe el proyecto {proyecto_id} en la cuenta {usuario_id}")
                cur = con.execute(
                    "INSERT INTO subidas (usuario_id, interview_id, persona, idioma, video, "
                    "estado, creado, actualizado, proyecto_id) VALUES (?, ?, ?, ?, ?, 'subido', ?, ?, ?)",
                    (usuario_id, interview_id, persona, idioma, video, ahora, ahora, proyecto_id),
                )
        except sqlite3.IntegrityError as e:
            if "FOREIGN KEY" in str(e).upper():
                raise ValueError(f"No existe la cuenta {usuario_id}") from e
            raise ValueError(f"Ya existe una entrevista con el identificador {interview_id}") from e
        return self.subida(cur.lastrowid)

    def subida(self, subida_id: int) -> Subida | None:
        with closing(self._conexion()) as con:
            return _subida(
                con.execute(
                    f"SELECT {_COLUMNAS_SUBIDA} FROM subidas WHERE id = ?", (subida_id,)
                ).fetchone()
            )

    def subida_de(self, usuario_id: int, subida_id: int, proyecto_id: int | None = None) -> Subida | None:
        """La subida solo si es de ``usuario_id`` (y, con ``proyecto_id``, de ese proyecto)."""
        consulta = f"SELECT {_COLUMNAS_SUBIDA} FROM subidas WHERE id = ? AND usuario_id = ?"
        parametros: tuple = (subida_id, usuario_id)
        if proyecto_id is not None:
            consulta += " AND proyecto_id = ?"
            parametros += (proyecto_id,)
        with closing(self._conexion()) as con:
            return _subida(con.execute(consulta, parametros).fetchone())

    def propietarios(self) -> dict[str, int]:
        """interview_id -> usuario_id de todas las subidas registradas."""
        with closing(self._conexion()) as con:
            return dict(con.execute("SELECT interview_id, usuario_id FROM subidas").fetchall())

    def interview_ids_de(self, usuario_id: int) -> set[str]:
        with closing(self._conexion()) as con:
            return {i for (i,) in con.execute(
                "SELECT interview_id FROM subidas WHERE usuario_id = ?", (usuario_id,))}

    def interview_ids_de_proyecto(self, proyecto_id: int) -> set[str]:
        with closing(self._conexion()) as con:
            return {i for (i,) in con.execute(
                "SELECT interview_id FROM subidas WHERE proyecto_id = ?", (proyecto_id,))}

    def subidas_de(self, usuario_id: int, proyecto_id: int | None = None) -> list[Subida]:
        """Las subidas de la cuenta; con ``proyecto_id``, solo las de ese proyecto."""
        consulta = f"SELECT {_COLUMNAS_SUBIDA} FROM subidas WHERE usuario_id = ?"
        parametros: tuple = (usuario_id,)
        if proyecto_id is not None:
            consulta += " AND proyecto_id = ?"
            parametros += (proyecto_id,)
        with closing(self._conexion()) as con:
            filas = con.execute(consulta + " ORDER BY id DESC", parametros).fetchall()
        return [Subida(*f) for f in filas]

    def pendientes(self) -> list[Subida]:
        with closing(self._conexion()) as con:
            filas = con.execute(
                f"SELECT {_COLUMNAS_SUBIDA} FROM subidas "
                "WHERE estado NOT IN ('categorizado', 'error') AND proyecto_id IS NOT NULL ORDER BY id ASC"
            ).fetchall()
        return [Subida(*f) for f in filas]

    def cambiar_estado(self, subida_id: int, estado: str, error: str | None = None) -> None:
        if estado not in ESTADOS:
            raise ValueError(f"Estado desconocido: {estado}")
        with closing(self._conexion()) as con, con:
            con.execute(
                "UPDATE subidas SET estado = ?, error = ?, actualizado = ? WHERE id = ?",
                (estado, error, _ahora(), subida_id),
            )

    def videos_registrados(self) -> set[str]:
        with closing(self._conexion()) as con:
            return {f[0] for f in con.execute("SELECT video FROM subidas")}

    def existe_interview_id(self, interview_id: str) -> bool:
        with closing(self._conexion()) as con:
            return con.execute(
                "SELECT 1 FROM subidas WHERE lower(interview_id) = lower(?)", (interview_id,)
            ).fetchone() is not None

    def borrar_subida(self, subida_id: int, usuario_id: int | None = None) -> Subida | None:
        """Borra la subida y todas sus filas derivadas en una transacción.

        Con ``usuario_id`` solo borra si la subida es de esa cuenta. Devuelve la subida borrada
        (None si no existía o no era suya): repetirlo es inocuo. Los ficheros los quita
        ``app.borrado``.
        """
        with closing(self._conexion()) as con, con:
            consulta = f"SELECT {_COLUMNAS_SUBIDA} FROM subidas WHERE id = ?"
            parametros: tuple = (subida_id,)
            if usuario_id is not None:
                consulta += " AND usuario_id = ?"
                parametros += (usuario_id,)
            subida = _subida(con.execute(consulta, parametros).fetchone())
            if subida is None:
                return None
            for tabla in ("frases", "transcripciones", "capitulos", "historias", "vectores"):
                con.execute(f"DELETE FROM {tabla} WHERE subida_id = ?", (subida.id,))
            con.execute("DELETE FROM subidas WHERE id = ?", (subida.id,))
        return subida

    def fijar_miniatura(self, subida_id: int, nombre: str | None) -> str | None:
        """Guarda (o quita, con None) la miniatura de la subida. -> el nombre anterior."""
        with closing(self._conexion()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            fila = con.execute("SELECT miniatura FROM subidas WHERE id = ?", (subida_id,)).fetchone()
            if fila is None:
                raise LookupError("No existe esa subida")
            con.execute("UPDATE subidas SET miniatura = ?, actualizado = ? WHERE id = ?",
                        (nombre, _ahora(), subida_id))
        return fila[0]

    def subidas_de_proyecto(self, proyecto_id: int) -> list[Subida]:
        """Todas las subidas del proyecto, de quien sean (para fechas y miniaturas del catálogo)."""
        with closing(self._conexion()) as con:
            filas = con.execute(f"SELECT {_COLUMNAS_SUBIDA} FROM subidas WHERE proyecto_id = ? ORDER BY id DESC",
                                (proyecto_id,)).fetchall()
        return [Subida(*f) for f in filas]

    # --- Transcripción y capítulos (copia consultable de los JSON) ----------

    def guardar_transcripcion(self, subida_id: int, scribe: dict, frases: list[dict]) -> None:
        """Sustituye la transcripción y las frases de la subida, en una transacción."""
        texto = scribe.get("text") or " ".join(f["text"] for f in frases)
        with closing(self._conexion()) as con, con:
            con.execute("DELETE FROM frases WHERE subida_id = ?", (subida_id,))
            con.execute("DELETE FROM transcripciones WHERE subida_id = ?", (subida_id,))
            con.execute(
                "INSERT INTO transcripciones (subida_id, idioma, duracion, texto, scribe, creado) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (subida_id, scribe.get("language_code"), scribe.get("audio_duration_secs"), texto,
                 json.dumps(scribe, ensure_ascii=False), _ahora()),
            )
            con.executemany(
                "INSERT INTO frases (subida_id, n, inicio, fin, texto) VALUES (?, ?, ?, ?, ?)",
                [(subida_id, f["id"], f["start"], f["end"], f["text"]) for f in frases],
            )

    def transcripcion(self, subida_id: int) -> dict | None:
        with closing(self._conexion()) as con:
            fila = con.execute(
                "SELECT idioma, duracion, texto FROM transcripciones WHERE subida_id = ?", (subida_id,)
            ).fetchone()
            if not fila:
                return None
            frases = con.execute(
                "SELECT n, inicio, fin, texto FROM frases WHERE subida_id = ? ORDER BY n", (subida_id,)
            ).fetchall()
        return {"idioma": fila[0], "duracion": fila[1], "texto": fila[2],
                "frases": [{"n": n, "inicio": i, "fin": f, "texto": t} for n, i, f, t in frases]}

    def guardar_capitulos(self, subida_id: int, temas: list[dict], historias: list[dict]) -> None:
        """Sustituye los capítulos e historias de la subida, en una transacción."""
        def datos(d: dict) -> str:
            return json.dumps(d, ensure_ascii=False)

        with closing(self._conexion()) as con, con:
            con.execute("DELETE FROM capitulos WHERE subida_id = ?", (subida_id,))
            con.execute("DELETE FROM historias WHERE subida_id = ?", (subida_id,))
            con.executemany(
                "INSERT INTO capitulos (id, subida_id, titulo, resumen, inicio, fin, texto, datos) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [(t["id"], subida_id, t["title"], t["summary"], t["start"], t["end"],
                  t["transcript_text"], datos(t)) for t in temas],
            )
            con.executemany(
                "INSERT INTO historias (id, subida_id, titulo, resumen, datos) VALUES (?, ?, ?, ?, ?)",
                [(h["id"], subida_id, h["title"], h["summary"], datos(h)) for h in historias],
            )

    def capitulos(self, subida_id: int) -> list[dict]:
        with closing(self._conexion()) as con:
            filas = con.execute(
                "SELECT id, titulo, resumen, inicio, fin, texto FROM capitulos "
                "WHERE subida_id = ? ORDER BY inicio", (subida_id,)
            ).fetchall()
        return [dict(zip(("id", "titulo", "resumen", "inicio", "fin", "texto"), f)) for f in filas]

    def guardar_vectores(self, subida_id: int, filas: list[tuple[str, str, bytes]], modelo: str) -> None:
        """Sustituye los vectores de la subida. ``filas``: (id, tipo, 1024 float32 en bytes)."""
        with closing(self._conexion()) as con, con:
            con.execute("DELETE FROM vectores WHERE subida_id = ?", (subida_id,))
            con.executemany(
                "INSERT INTO vectores (id, subida_id, tipo, modelo, vector) VALUES (?, ?, ?, ?, ?)",
                [(i, subida_id, tipo, modelo, v) for i, tipo, v in filas],
            )

    def n_vectores(self, subida_id: int) -> int:
        with closing(self._conexion()) as con:
            return con.execute(
                "SELECT COUNT(*) FROM vectores WHERE subida_id = ?", (subida_id,)).fetchone()[0]

    def ids_vectores(self, subida_id: int) -> set[str]:
        with closing(self._conexion()) as con:
            return {i for (i,) in con.execute("SELECT id FROM vectores WHERE subida_id = ?", (subida_id,))}

    def vectores(self, proyecto_id: int | None = None) -> list[tuple[str, str, bytes]]:
        """(id, tipo, vector), ordenados por subida e id: los de un proyecto o, sin él, todos."""
        consulta = "SELECT v.id, v.tipo, v.vector FROM vectores v JOIN subidas s ON s.id = v.subida_id"
        parametros: tuple = ()
        if proyecto_id is not None:
            consulta += " WHERE s.proyecto_id = ?"
            parametros = (proyecto_id,)
        with closing(self._conexion()) as con:
            return [(i, t, bytes(v)) for i, t, v in con.execute(
                consulta + " ORDER BY v.subida_id, v.id", parametros).fetchall()]

    def usuarios_con_subidas(self) -> list[int]:
        with closing(self._conexion()) as con:
            return [u for (u,) in con.execute("SELECT DISTINCT usuario_id FROM subidas ORDER BY usuario_id")]

    def proyectos_con_subidas(self) -> list[int]:
        with closing(self._conexion()) as con:
            return [p for (p,) in con.execute(
                "SELECT DISTINCT proyecto_id FROM subidas WHERE proyecto_id IS NOT NULL ORDER BY proyecto_id")]

    def sin_proyecto(self) -> list[Subida]:
        with closing(self._conexion()) as con:
            filas = con.execute(f"SELECT {_COLUMNAS_SUBIDA} FROM subidas WHERE proyecto_id IS NULL "
                                "ORDER BY id").fetchall()
        return [Subida(*f) for f in filas]

    def asignar_proyecto_inicial(self, subida_id: int) -> int | None:
        """Pone una subida sin proyecto en el proyecto inicial de su cuenta. -> proyecto o None."""
        subida = self.subida(subida_id)
        if subida is None or subida.proyecto_id is not None or self.usuario(subida.usuario_id) is None:
            return None
        proyecto = self.proyecto_inicial(subida.usuario_id)
        with closing(self._conexion()) as con, con:
            con.execute("UPDATE subidas SET proyecto_id = ? WHERE id = ? AND proyecto_id IS NULL",
                        (proyecto.id, subida_id))
        return proyecto.id

    # --- Mover y copiar entre proyectos ------------------------------------------------

    def mover_subidas(self, usuario_id: int, subida_ids: list[int], destino: int) -> list[Subida]:
        """Pasa las subidas al proyecto ``destino``, todas o ninguna, en una transacción.

        Exige que las subidas y el destino sean de la cuenta y que ninguna tenga trabajo de la
        cola en marcha (``ESTADOS_QUIETOS``). Devuelve las subidas tal y como estaban antes.
        Los datos derivados cuelgan de ``subida_id``: se mueven con la fila sin tocarlos.
        """
        ids = sorted(set(subida_ids))
        if not ids:
            raise ValueError("Elige al menos una entrevista")
        with closing(self._conexion()) as con, con:
            con.execute("BEGIN IMMEDIATE")
            if con.execute("SELECT 1 FROM proyectos WHERE id = ? AND usuario_id = ?",
                           (destino, usuario_id)).fetchone() is None:
                raise LookupError("No existe el proyecto de destino")
            marcas = ",".join("?" * len(ids))
            filas = [Subida(*f) for f in con.execute(
                f"SELECT {_COLUMNAS_SUBIDA} FROM subidas WHERE usuario_id = ? AND id IN ({marcas})",
                (usuario_id, *ids)).fetchall()]
            if len(filas) != len(ids) or any(s.proyecto_id is None for s in filas):
                raise LookupError("No existe esa subida")
            if any(s.estado not in ESTADOS_QUIETOS for s in filas):
                raise ValueError("Hay entrevistas en proceso: espera a que terminen")
            con.execute(
                f"UPDATE subidas SET proyecto_id = ?, actualizado = ? WHERE usuario_id = ? AND id IN ({marcas})",
                (destino, _ahora(), usuario_id, *ids))
        return filas

    def copiar_subida(self, origen: Subida, destino: int, interview_id: str, video: str,
                      traducir) -> Subida:
        """Fila nueva en ``destino`` con copias propias de la transcripción, frases, capítulos,
        historias y vectores de ``origen`` (ids traducidos con ``traducir``). Una transacción."""
        ahora = _ahora()
        try:
            with closing(self._conexion()) as con, con:
                con.execute("BEGIN IMMEDIATE")
                actual = _subida(con.execute(f"SELECT {_COLUMNAS_SUBIDA} FROM subidas WHERE id = ?",
                                             (origen.id,)).fetchone())
                if actual is None or actual.usuario_id != origen.usuario_id:
                    raise LookupError("No existe esa subida")
                if actual.estado not in ESTADOS_QUIETOS:
                    raise ValueError("Hay entrevistas en proceso: espera a que terminen")
                if con.execute("SELECT 1 FROM proyectos WHERE id = ? AND usuario_id = ?",
                               (destino, origen.usuario_id)).fetchone() is None:
                    raise LookupError("No existe el proyecto de destino")
                nuevo_id = con.execute(
                    "INSERT INTO subidas (usuario_id, interview_id, persona, idioma, video, estado, error, "
                    "creado, actualizado, proyecto_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (actual.usuario_id, interview_id, actual.persona, actual.idioma, video, actual.estado,
                     actual.error, ahora, ahora, destino)).lastrowid
                con.execute(
                    "INSERT INTO transcripciones (subida_id, idioma, duracion, texto, scribe, creado) "
                    "SELECT ?, idioma, duracion, texto, scribe, creado FROM transcripciones WHERE subida_id = ?",
                    (nuevo_id, actual.id))
                con.execute("INSERT INTO frases (subida_id, n, inicio, fin, texto) "
                            "SELECT ?, n, inicio, fin, texto FROM frases WHERE subida_id = ?",
                            (nuevo_id, actual.id))
                for f in con.execute("SELECT id, titulo, resumen, inicio, fin, texto, datos FROM capitulos "
                                     "WHERE subida_id = ?", (actual.id,)).fetchall():
                    con.execute("INSERT INTO capitulos (id, subida_id, titulo, resumen, inicio, fin, texto, datos) "
                                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                                (traducir(f[0]), nuevo_id, *f[1:6], _traducir_json(f[6], traducir)))
                for f in con.execute("SELECT id, titulo, resumen, datos FROM historias WHERE subida_id = ?",
                                     (actual.id,)).fetchall():
                    con.execute("INSERT INTO historias (id, subida_id, titulo, resumen, datos) VALUES (?, ?, ?, ?, ?)",
                                (traducir(f[0]), nuevo_id, f[1], f[2], _traducir_json(f[3], traducir)))
                for f in con.execute("SELECT id, tipo, modelo, vector FROM vectores WHERE subida_id = ?",
                                     (actual.id,)).fetchall():
                    con.execute("INSERT INTO vectores (id, subida_id, tipo, modelo, vector) VALUES (?, ?, ?, ?, ?)",
                                (traducir(f[0]), nuevo_id, *f[1:]))
        except sqlite3.IntegrityError as e:
            raise ValueError(f"Ya existe una entrevista con el identificador {interview_id}") from e
        return self.subida(nuevo_id)


def reescribir_ids(valor, traducir):
    """Aplica ``traducir`` a todas las cadenas (y claves) de un JSON."""
    if isinstance(valor, str):
        return traducir(valor)
    if isinstance(valor, list):
        return [reescribir_ids(v, traducir) for v in valor]
    if isinstance(valor, dict):
        return {traducir(k): reescribir_ids(v, traducir) for k, v in valor.items()}
    return valor


def _traducir_json(texto: str, traducir) -> str:
    return json.dumps(reescribir_ids(json.loads(texto), traducir), ensure_ascii=False)


def traductor_ids(viejo: str, nuevo: str):
    """Cambia ``viejo``, ``viejo_segNN``, ``viejo_histNN`` y ``viejo.json``; nada más."""
    patron = re.compile(rf"{re.escape(viejo)}(_seg\d+|_hist\d+|\.json)?")

    def traducir(s: str) -> str:
        m = patron.fullmatch(s)
        return nuevo + (m.group(1) or "") if m else s
    return traducir
