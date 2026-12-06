# Subir y categorizar entrevistas · plan de implementación

> **Para agentes:** SUB-SKILL OBLIGATORIA: usa superpowers:subagent-driven-development (recomendada) o superpowers:executing-plans para ejecutar este plan tarea a tarea. Los pasos usan casillas (`- [ ]`).

**Objetivo:** una persona con cuenta sube el vídeo de una entrevista desde `/panel` y, unos minutos después, la entrevista aparece en el Catálogo y en `/entrevista/<id>` con su transcripción y sus capítulos.

**Arquitectura:** todo dentro de la app FastAPI que ya existe. SQLite guarda las cuentas y las subidas. Una cola en un hilo de la propia app procesa un vídeo cada vez: ffmpeg para el audio, ElevenLabs Scribe para la transcripción y OpenRouter (UE) para la segmentación. Escribe JSON con el mismo formato que la demo, pero en una carpeta aparte (`MDF_SUBIDAS_DIR`) que el catálogo lee además de `datos/demo`.

**Tecnología:** Python 3.10+, FastAPI y Jinja2 (como ahora), `sqlite3` de la biblioteca estándar, `httpx`, `cryptography` (Fernet), `itsdangerous` (sesión de Starlette), `python-multipart`, `jsonschema`, y ffmpeg y ffprobe en el sistema. Sin SDK de ElevenLabs ni de OpenAI: se usa httpx a pelo.

**Spec:** `docs/superpowers/specs/2026-12-06-subir-y-categorizar-design.md`. **Tickets:** `docs/superpowers/tickets/2026-12-06-subir-y-categorizar.md`. **Referencia** (código que se porta, no se importa): `docs/superpowers/referencia/paquete_segmentacion/`.

## Restricciones globales

- Nada de lo que genera una subida se escribe en `datos/demo`. Si cambian `temas_preparados.json` o `historias_preparadas.json`, el buscador (`app/busqueda.py:363-374`) compara el sha256 y se apaga.
- El buscador (BGE-M3 + FAISS) no se toca: las entrevistas subidas no se pueden buscar.
- Ni PostgreSQL, ni Docker, ni Celery, ni Redis.
- Estados de una subida, exactamente: `subido`, `audio`, `transcrito`, `categorizado`, `error`.
- Formatos: `.mp4`, `.mov` o `.mkv`; como mucho 2 GB (`2 * 1024**3` bytes); al menos 5 GB libres (`5 * 1024**3`) en el disco de `MDF_SUBIDAS_DIR` antes de guardar.
- Scribe: modelo `scribe_v2`, tiempos por palabra, `language_code` `glg` o `spa` según el idioma elegido.
- Segmentación por OpenRouter UE: `https://eu.openrouter.ai/api/v1`, `provider: {"data_collection": "deny", "zdr": true}`, modelo `MDF_MODELO_SEGMENTACION` (por defecto `anthropic/claude-sonnet-5.5`). Prompt único en gallego (`app/proceso/prompts/segmentacion_gl.md`): los capítulos salen en gallego aunque la entrevista sea en castellano.
- Las claves de API se guardan cifradas con `MDF_SECRETO`. Nunca se enseñan enteras: solo `…` y los 4 últimos caracteres.
- Textos de la interfaz en castellano, claros, sin códigos. Código en inglés o castellano, según lo que ya hay en el fichero (este repo usa castellano: seguir así).
- Las pruebas no llaman nunca a ElevenLabs ni a OpenRouter: se inyectan funciones falsas.
- Las pruebas que ya había siguen en verde: hoy, en local, `61 passed, 4 skipped` con `.venv/bin/python -m pytest -q`.

## Atención en la revisión

1. **Nombre con tildes o raro** («María José Liñares», «  O'Neill  »): el `interview_id` sale sin tildes y con `_` (`Maria_Jose_Linares`, `O_Neill`). Si se queda vacío (persona «???»), se rechaza con un mensaje claro. Prueba en la tarea 2.
2. **Corte o reinicio a mitad de la transcripción:** al arrancar, la subida sigue sin volver a pagar Scribe si el JSON ya está en disco, y un JSON a medias no se da por bueno (escritura atómica). Pruebas en las tareas 5 y 7.
3. **Respuesta del modelo con frases fuera de rango o tramos solapados:** se reintenta una vez con los errores y luego pasa a `error` con un motivo legible. Nunca se escriben capítulos inválidos en `temas.json`. Prueba en la tarea 6.
4. **Subida cortada o fichero que no es vídeo** (un `.mp4` que en realidad es un PDF): se borra lo guardado y no queda ninguna subida a medias en la base. Prueba en la tarea 3.
5. **Clave de ElevenLabs u OpenRouter incorrecta (401):** la subida pasa a `error` con «La clave de ElevenLabs no es válida» o «La clave de OpenRouter no es válida», no con una traza. Pruebas en las tareas 5 y 6.

---

## Estructura de ficheros

| Fichero | Responsabilidad |
|---|---|
| `app/config.py` (modificar) | Ajustes nuevos: `subidas_dir`, `secreto`, `modelo_segmentacion`, URLs y límites. |
| `app/seguridad.py` (crear) | Hash de contraseñas (scrypt), cifrado de claves (Fernet) y máscara. |
| `app/subidas.py` (crear) | SQLite: tablas `usuarios` y `subidas`, y sus operaciones. `interview_id_de()`. |
| `app/usuarios.py` (crear) | Comando `python -m app.usuarios crear <email>`. |
| `app/panel.py` (crear) | Rutas `/panel/*`: sesión, «Mis claves», subir, lista y reintentar. |
| `app/templates/panel_*.html` (crear) | Plantillas del panel, con `base.html`. |
| `app/static/js/panel.js` (crear) | Refresco de la lista cada 5 s. |
| `app/jsonatomico.py` (crear) | `escribir_json()` con fichero temporal y renombrado; `leer_json()`. |
| `app/proceso/audio.py` (crear) | ffprobe (¿es vídeo?, ¿tiene audio?) y extracción a WAV mono de 16 kHz. |
| `app/proceso/scribe.py` (crear) | Llamada HTTP a Scribe. |
| `app/proceso/categorizar.py` (crear) | Frases, llamada a OpenRouter con validación y un reintento, resolución a capítulos e historias. |
| `app/proceso/salida.py` (crear) | Añade una entrevista a los JSON de `MDF_SUBIDAS_DIR`. |
| `app/proceso/cola.py` (crear) | Cola en un hilo: pasos, saltos si ya está hecho, errores y recarga del catálogo. |
| `app/proceso/prompts/` (ya copiado) | `segmentacion_gl.md` y `anotaciones.schema.json`. |
| `app/catalogo.py` (modificar) | Leer también la carpeta de subidas. |
| `app/main.py` (modificar) | Montar el panel, la sesión, el almacén y la cola en `crear_app`. |
| `tests/datos/segmentacion/` (ya copiado) | Respuesta real de Scribe de Pilar (`scribe_pilar.json`), sus frases y su anotación. |

Carpeta de subidas (`MDF_SUBIDAS_DIR`, por defecto `datos/subidas`, que ya ignora `.gitignore`):

```
subidas.db
videos/<interview_id>.<ext>
audio/<interview_id>.wav
transcripciones/<interview_id>.json
segmentacion/<interview_id>_frases.json
segmentacion/<interview_id>.anotacion.json
video_mapping.json  temas.json  historias.json  manifest_corpus.json
```

---

### Task 1 (tarea 1): configuración, dependencias y seguridad

**Ficheros:**
- Modificar: `pyproject.toml`, `app/config.py`, `.env.example`
- Crear: `app/seguridad.py`, `app/jsonatomico.py`
- Prueba: `tests/test_seguridad.py`

**Interfaces que produce:**
- `Ajustes.subidas_dir: Path = Path("datos/subidas")` y la propiedad `Ajustes.subidas_ruta -> Path` (absoluta con `_absoluta`).
- `Ajustes.secreto: str = ""` (`MDF_SECRETO`), `Ajustes.modelo_segmentacion: str = "anthropic/claude-sonnet-5.5"`, `Ajustes.elevenlabs_url: str = "https://api.elevenlabs.io/v1/speech-to-text"`, `Ajustes.openrouter_url: str = "https://eu.openrouter.ai/api/v1"`, `Ajustes.max_subida_bytes: int = 2 * 1024**3`, `Ajustes.min_libre_bytes: int = 5 * 1024**3`, `Ajustes.cola_automatica: bool = True`.
- `seguridad.hash_contrasena(contrasena: str) -> str`, `seguridad.verificar_contrasena(contrasena: str, guardado: str) -> bool`.
- `seguridad.cifrar(texto: str, secreto: str) -> str`, `seguridad.descifrar(cifrado: str, secreto: str) -> str`, `seguridad.mascara(clave: str) -> str`.
- `jsonatomico.escribir_json(ruta: Path, datos: Any) -> None`, `jsonatomico.leer_json(ruta: Path, defecto: Any) -> Any`.

- [ ] **Paso 1: dependencias.** En `pyproject.toml`, añadir a `dependencies`: `"httpx>=0.27"`, `"python-multipart>=0.0.9"`, `"itsdangerous>=2.1"`, `"cryptography>=42"`, `"jsonschema>=4"`. Añadir a `[tool.setuptools.package-data]` `"proceso/prompts/*"` y crear `app/proceso/__init__.py` vacío; añadir `"app.proceso"` a `packages`. Ejecutar `.venv/bin/pip install -e ".[dev]"`.

- [ ] **Paso 2: escribir las pruebas que fallan** en `tests/test_seguridad.py`:

```python
def test_contrasena_se_verifica_y_no_se_guarda_en_claro():
    h = hash_contrasena("palillo-2026")
    assert "palillo-2026" not in h
    assert verificar_contrasena("palillo-2026", h)
    assert not verificar_contrasena("otra", h)
    assert hash_contrasena("palillo-2026") != h  # sal distinta

def test_cifrado_ida_y_vuelta_y_secreto_equivocado():
    c = cifrar("sk_eleven_1234ABCD", "secreto-a")
    assert "1234ABCD" not in c
    assert descifrar(c, "secreto-a") == "sk_eleven_1234ABCD"
    with pytest.raises(ValueError):
        descifrar(c, "secreto-b")

def test_mascara():
    assert mascara("sk-or-v1-abcdWXYZ") == "…WXYZ"
    assert mascara("") == ""

def test_escribir_json_atomico_no_deja_temporales(tmp_path):
    ruta = tmp_path / "a" / "b.json"
    escribir_json(ruta, {"x": "ñ"})
    assert leer_json(ruta, None) == {"x": "ñ"}
    assert [p.name for p in ruta.parent.iterdir()] == ["b.json"]
    assert leer_json(tmp_path / "no.json", []) == []

def test_subidas_ruta_relativa_a_la_raiz():
    a = Ajustes(_env_file=None, subidas_dir="datos/x")
    assert a.subidas_ruta == RAIZ / "datos" / "x"
```

- [ ] **Paso 3: ejecutar** `.venv/bin/python -m pytest tests/test_seguridad.py -q`. Debe fallar con `ImportError`.

- [ ] **Paso 4: implementar.**
  - `hash_contrasena`: `hashlib.scrypt(n=2**14, r=8, p=1)` con una sal de 16 bytes; guardar como `scrypt$<sal hex>$<hash hex>`. Comparar con `hmac.compare_digest`.
  - `cifrar`: Fernet con la clave `base64.urlsafe_b64encode(hashlib.sha256(secreto.encode()).digest())`.
  - `descifrar`: convierte `InvalidToken` en `ValueError`.
  - `escribir_json`: crea las carpetas, escribe en un temporal de la misma carpeta (`tempfile.NamedTemporaryFile(dir=..., delete=False)`) con `ensure_ascii=False, indent=1`, hace `fsync` y luego `os.replace`.
  - `leer_json`: devuelve `defecto` si el fichero no existe.
  - `.env.example`: una sección «Subidas» con `MDF_SUBIDAS_DIR`, `MDF_SECRETO` (con un comentario: «una frase larga; si se cambia, las claves guardadas dejan de valer») y `MDF_MODELO_SEGMENTACION`.

- [ ] **Paso 5: ejecutar** las pruebas nuevas y todas las de antes: `.venv/bin/python -m pytest -q`. Debe salir verde.

- [ ] **Paso 6: commit.** `git add -A && git commit -m "Ajustes de subidas, cifrado de claves y JSON atómico"`

---

### Task 2 (tarea 2): almacén SQLite y comando de cuentas

**Ficheros:**
- Crear: `app/subidas.py`, `app/usuarios.py`
- Prueba: `tests/test_subidas.py`

**Interfaces:**
- Usa: `seguridad.*` de la tarea 1.
- Produce:

```python
ESTADOS = ("subido", "audio", "transcrito", "categorizado", "error")

@dataclass(frozen=True)
class Usuario:
    id: int; email: str; tiene_claves: bool

@dataclass(frozen=True)
class Subida:
    id: int; usuario_id: int; interview_id: str; persona: str; idioma: str  # "gl" | "es"
    video: str  # nombre del fichero en videos/
    estado: str; error: str | None; creado: str; actualizado: str  # ISO 8601 UTC

class Almacen:
    def __init__(self, ruta_db: Path, secreto: str): ...
    def crear_usuario(self, email: str, contrasena: str) -> Usuario: ...   # ValueError si el email ya existe
    def autenticar(self, email: str, contrasena: str) -> Usuario | None: ...
    def usuario(self, usuario_id: int) -> Usuario | None: ...
    def guardar_claves(self, usuario_id: int, elevenlabs: str | None, openrouter: str | None) -> None: ...  # None o "" = no cambia esa clave
    def claves(self, usuario_id: int) -> tuple[str | None, str | None]: ...  # descifradas
    def mascaras(self, usuario_id: int) -> tuple[str, str]: ...
    def crear_subida(self, usuario_id: int, interview_id: str, persona: str, idioma: str, video: str) -> Subida: ...  # ValueError si el interview_id ya existe
    def subida(self, subida_id: int) -> Subida | None: ...
    def subidas_de(self, usuario_id: int) -> list[Subida]: ...  # la más reciente primero
    def pendientes(self) -> list[Subida]: ...  # estado no en ("categorizado", "error"), la más antigua primero
    def cambiar_estado(self, subida_id: int, estado: str, error: str | None = None) -> None: ...
    def existe_interview_id(self, interview_id: str) -> bool: ...
    def borrar_subida(self, subida_id: int) -> None: ...

def interview_id_de(persona: str) -> str: ...  # "" si no queda nada
```

- [ ] **Paso 1: escribir las pruebas que fallan** en `tests/test_subidas.py`, con un `Almacen(tmp_path / "s.db", "secreto")`:

```python
def test_interview_id_de():
    assert interview_id_de("María José Liñares") == "Maria_Jose_Linares"
    assert interview_id_de("  O'Neill  ") == "O_Neill"
    assert interview_id_de("???") == ""

def test_usuario_y_claves_cifradas(tmp_path):
    al = Almacen(tmp_path / "s.db", "secreto")
    u = al.crear_usuario("agus@example.org", "contrasena-larga")
    assert al.autenticar("agus@example.org", "mala") is None
    assert al.autenticar("agus@example.org", "contrasena-larga").id == u.id
    assert not al.usuario(u.id).tiene_claves
    al.guardar_claves(u.id, "sk_eleven_1234ABCD", "sk-or-v1-abcdWXYZ")
    assert al.claves(u.id) == ("sk_eleven_1234ABCD", "sk-or-v1-abcdWXYZ")
    assert al.mascaras(u.id) == ("…ABCD", "…WXYZ")
    assert al.usuario(u.id).tiene_claves
    crudo = (tmp_path / "s.db").read_bytes()
    assert b"1234ABCD" not in crudo and b"abcdWXYZ" not in crudo
    al.guardar_claves(u.id, "", None)  # vacío: no cambia
    assert al.claves(u.id)[0] == "sk_eleven_1234ABCD"

def test_email_repetido(tmp_path): ...       # ValueError
def test_subidas_estados_y_pendientes(tmp_path):
    # crear dos subidas; cambiar_estado(1, "categorizado"); pendientes() == [la 2]
    # cambiar_estado(2, "error", "sin audio") -> subida(2).error == "sin audio"
    # cambiar_estado(2, "raro") -> ValueError
def test_interview_id_repetido(tmp_path): ...  # crear_subida dos veces con el mismo id -> ValueError
def test_comando_crear(tmp_path, monkeypatch, capsys):
    # con MDF_SUBIDAS_DIR=tmp_path y MDF_SECRETO=x, y getpass simulado que devuelve "contrasena-larga" dos veces:
    # app.usuarios.main(["crear", "chris@example.org"]) == 0 y Almacen(...).autenticar(...) funciona
```

- [ ] **Paso 2: ejecutar** `.venv/bin/python -m pytest tests/test_subidas.py -q`. Debe fallar.

- [ ] **Paso 3: implementar `app/subidas.py`.**
  - Una conexión por llamada (`sqlite3.connect(ruta, timeout=10)`) con `PRAGMA journal_mode=WAL`: la usan el hilo de la cola y las peticiones.
  - El esquema se crea en `__init__` con `CREATE TABLE IF NOT EXISTS`: `usuarios(id, email UNIQUE, contrasena, clave_elevenlabs, clave_openrouter, creado)` y `subidas(id, usuario_id, interview_id UNIQUE, persona, idioma, video, estado, error, creado, actualizado)`.
  - `interview_id_de`: NFKD, quitar las marcas combinantes, cambiar cada tramo de caracteres no alfanuméricos ASCII por `_` y recortar los `_` de los extremos.

- [ ] **Paso 4: implementar `app/usuarios.py`.**
  - `main(argv: list[str] | None = None) -> int`, con el subcomando `crear <email>`.
  - Pide la contraseña dos veces con `getpass`. Si no coinciden o tiene menos de 10 caracteres, devuelve 1 y dice por qué.
  - Si `MDF_SECRETO` está vacío, devuelve 1 con «Falta MDF_SECRETO en .env».
  - Almacén en `ajustes.subidas_ruta / "subidas.db"`.
  - Añadir `if __name__ == "__main__": sys.exit(main())`.

- [ ] **Paso 5: ejecutar** `.venv/bin/python -m pytest -q`. Todo verde.

- [ ] **Paso 6: commit.** `git commit -m "Cuentas y subidas en SQLite; comando para crear cuentas"`

---

### Task 3 (tarea 3): panel con sesión, «Mis claves» y subir (cierra T1)

**Ficheros:**
- Crear: `app/panel.py`, `app/proceso/audio.py` (solo `es_video`), `app/templates/panel_entrar.html`, `app/templates/panel.html`, `app/templates/panel_claves.html`, `app/static/js/panel.js`
- Modificar: `app/main.py` (en `crear_app`), `app/templates/base.html` (enlace «Panel» en el menú), `tests/conftest.py`
- Prueba: `tests/test_panel.py`

**Interfaces:**
- Usa: `Almacen`, `interview_id_de` (tarea 2) y `Ajustes` (tarea 1).
- Produce:
  - `audio.es_video(ruta: Path) -> bool`: `ffprobe -v error -select_streams v:0 -show_entries stream=codec_type -of csv=p=0` devuelve `video`.
  - `panel.crear_router(ajustes: Ajustes) -> APIRouter`.
  - `app.state.almacen: Almacen`.
  - `app.state.cola`: en esta tarea, `None` o cualquier objeto con `avisar() -> None`. La tarea 5 pone la cola de verdad; el panel llama a `request.app.state.cola.avisar()` después de crear una subida, si la cola no es `None`.
  - Plantillas que reciben `subidas: list[Subida]` y `mascaras: tuple[str, str]`.
- Rutas:
  - `GET /panel/entrar`
  - `POST /panel/entrar` (formulario `email`, `contrasena`)
  - `POST /panel/salir`
  - `GET /panel`
  - `GET /panel/claves`
  - `POST /panel/claves` (`elevenlabs`, `openrouter`)
  - `POST /panel/subir` (`video`: fichero, `persona`, `idioma` ∈ `gl` | `es`)
  - `GET /panel/api/subidas` (JSON con la lista del usuario: `id`, `interview_id`, `persona`, `estado`, `estado_texto`, `error`, `actualizado`)
- Textos de estado en pantalla: `subido` → «Subido, en cola»; `audio` → «Extrayendo el audio»; `transcrito` → «Transcrito, categorizando»; `categorizado` → «Listo»; `error` → «Error».

- [ ] **Paso 1: preparar `tests/conftest.py`.**
  - Ampliar `hacer_cliente` para que acepte `subidas_dir`, `secreto` y `cola_automatica=False` por defecto.
  - Fixture `video_corto(tmp_path) -> Path`: 3 s de vídeo negro con un tono, generado con `ffmpeg -f lavfi -i color=black:s=160x120:d=3 -f lavfi -i sine=frequency=440:duration=3 -shortest`.
  - Fixture `video_mudo(tmp_path) -> Path`: el mismo vídeo sin `-i sine`.
  - Marca: `requiere_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="sin ffmpeg")`.
  - Fixture `cliente_panel(tmp_path)`: cliente con `subidas_dir=tmp_path / "subidas"`, `secreto="s"`, `min_libre_bytes=0`, y un usuario `agus@example.org` / `contrasena-larga` creado en `app.state.almacen`.
  - Ayudante `entrar(cliente)`.

- [ ] **Paso 2: escribir las pruebas que fallan** en `tests/test_panel.py`:

```python
def test_panel_sin_sesion_redirige(cliente_panel):
    r = cliente_panel.get("/panel", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/panel/entrar"
    assert cliente_panel.post("/panel/subir", follow_redirects=False).status_code == 303

def test_entrar_con_contrasena_mala(cliente_panel): ...  # 200 con «Email o contraseña incorrectos»

def test_claves_se_ven_enmascaradas(cliente_panel):
    entrar(cliente_panel)
    cliente_panel.post("/panel/claves", data={"elevenlabs": "sk_eleven_1234ABCD", "openrouter": "sk-or-v1-abcdWXYZ"})
    for ruta in ("/panel", "/panel/claves", "/panel/api/subidas"):
        html = cliente_panel.get(ruta).text
        assert "sk_eleven_1234ABCD" not in html and "sk-or-v1-abcdWXYZ" not in html
    assert "…ABCD" in cliente_panel.get("/panel/claves").text

def test_sin_claves_no_deja_subir(cliente_panel, video_corto): ...  # 400 «Guarda antes tus claves de ElevenLabs y OpenRouter»

@requiere_ffmpeg
def test_subir_video_aparece_como_subido(cliente_panel, video_corto):
    # con claves guardadas; POST /panel/subir con persona «María Prueba», idioma gl -> 303 a /panel
    # /panel/api/subidas -> [{"interview_id": "Maria_Prueba", "estado": "subido", ...}]
    # existe subidas/videos/Maria_Prueba.mp4

@requiere_ffmpeg
def test_rechazos(cliente_panel, video_corto, tmp_path):
    # cada caso -> 400 con su mensaje, sin fila nueva en la base y sin fichero en videos/:
    # extensión .avi -> «Solo se admiten vídeos MP4, MOV o MKV»
    # un .mp4 con bytes de texto -> «El fichero no es un vídeo»
    # persona repetida, o igual a una entrevista de la demo («Pilar_Barrientos_Conde_02_2») -> «Ya existe una entrevista con ese nombre»
    # persona «???» -> «Escribe el nombre de la persona entrevistada»
    # max_subida_bytes=1000 -> «El vídeo pasa de 2 GB»  (el texto sale del límite configurado)
    # min_libre_bytes=10**18 -> «No queda espacio en el servidor»

def test_panel_apagado_sin_secreto(tmp_path): ...  # sin MDF_SECRETO: /panel -> 503 «El panel no está configurado (falta MDF_SECRETO)»; el resto del portal funciona
```

- [ ] **Paso 3: ejecutar** `.venv/bin/python -m pytest tests/test_panel.py -q`. Debe fallar.

- [ ] **Paso 4: implementar.**
  - `crear_app`: crear `Almacen(ajustes.subidas_ruta / "subidas.db", ajustes.secreto)` y `SessionMiddleware(secret_key=ajustes.secreto, session_cookie="mdf_sesion", https_only=False, same_site="lax")` solo si hay secreto. Hacer `app.include_router(crear_router(ajustes))`.
  - La sesión guarda solo `usuario_id`.
  - `POST /panel/subir`:
    1. Comprueba la sesión, las claves, la persona y el id (`almacen.existe_interview_id` o `catalogo.obtener`), la extensión y el espacio libre (`shutil.disk_usage`).
    2. Copia el `UploadFile` por trozos de 1 MiB a `videos/<id>.<ext>.parcial`. Corta y borra el fichero si pasa de `max_subida_bytes`.
    3. Comprueba `es_video`. Si no lo es, borra el fichero.
    4. Renombra a `videos/<id>.<ext>`, crea la subida y llama a `cola.avisar()`.
  - Los errores se enseñan en la página del panel, con código 400.
  - `panel.html`: el formulario (vídeo, persona, idioma: Gallego / Castellano) y una tabla con persona, estado, error y última actualización. Si el estado es `categorizado`, enlace a `/entrevista/<id>`.
  - `panel.js`: `fetch("/panel/api/subidas")` cada 5 s y repinta la tabla. Sin librerías.
  - Mismo CSS que el portal.

- [ ] **Paso 5: ejecutar** `.venv/bin/python -m pytest -q`. Todo verde.

- [ ] **Paso 6: comprobar a mano.**
  1. `MDF_SECRETO=x MDF_SUBIDAS_DIR=/tmp/mdf .venv/bin/python -m app.usuarios crear yo@example.org`
  2. `MDF_SECRETO=x MDF_SUBIDAS_DIR=/tmp/mdf .venv/bin/uvicorn app.main:app`
  3. Entrar en `/panel`, guardar claves inventadas y subir un vídeo corto. Debe salir «Subido, en cola».

- [ ] **Paso 7: commit.** `git commit -m "Panel con cuentas, claves enmascaradas y subida de vídeos"`

---

### Task 4 (tarea 4): el catálogo lee la carpeta de subidas

**Ficheros:**
- Modificar: `app/catalogo.py`
- Crear: `app/proceso/salida.py`
- Prueba: `tests/test_catalogo_subidas.py`

**Interfaces:**
- Usa: `jsonatomico.escribir_json` y `leer_json` (tarea 1).
- Produce (`app/proceso/salida.py`, todas las rutas bajo `ajustes.subidas_ruta`):
  - `registrar_video(ajustes: Ajustes, interview_id: str, persona: str, video: str) -> None`: añade `{"speaker": persona, "video_path": video}` a `video_mapping.json` (`{"description": "Subidas desde el panel", "interviews": {...}}`).
  - `ruta_transcripcion(ajustes: Ajustes, interview_id: str) -> Path`: `transcripciones/<id>.json`.
  - `anadir_capitulos(ajustes: Ajustes, interview_id: str, temas: list[dict], historias: list[dict], procedencia: dict) -> None`: quita lo que hubiera de ese `interview_id` en `temas.json` e `historias.json` y añade lo nuevo. Pone `procedencia` en `manifest_corpus.json["input_provenance"][interview_id]`.

- [ ] **Paso 1: escribir las pruebas que fallan.** Crear un `Ajustes` con `datos_dir` igual a la copia de la demo (fixture `datos_copia`) y `subidas_dir=tmp_path / "subidas"`. Copiar `tests/datos/segmentacion/scribe_pilar.json` como transcripción de una entrevista inventada `Proba_Subida`, registrar su vídeo y añadir 2 temas escritos a mano con el formato de `datos/demo/temas_preparados.json` (campos `id`, `record_type: "topic"`, `interview_id`, `speaker`, `language`, `title`, `summary`, `start`, `end`). Después:

```python
def test_entrevista_subida_sale_en_el_catalogo(...):
    cat = cargar_catalogo(ajustes)
    e = cat.obtener("Proba_Subida")
    assert e.persona == "Proba Subida"
    assert [c.titulo for c in e.capitulos] == ["Tema A", "Tema B"]
    assert len(e.transcripcion) > 10 and e.procedencia.archivo_transcripcion == "Proba_Subida.json"
    assert len(cat) == 7  # las 6 de la demo + la nueva

def test_video_de_subida_se_encuentra(...):
    # escribir subidas/videos/Proba_Subida.mov; sin MDF_VIDEOS_DIR -> estado_video(...).disponible y ruta.name == "Proba_Subida.mov"

def test_demo_no_cambia_y_sha_igual(...):
    # sha256 de datos_copia/temas_preparados.json e historias_preparadas.json antes y después de anadir_capitulos: iguales

def test_anadir_capitulos_dos_veces_no_duplica(...): ...
```

- [ ] **Paso 2: ejecutar** las pruebas. Deben fallar.

- [ ] **Paso 3: implementar en `app/catalogo.py`.** Son cambios pequeños; la demo sigue mandando cuando hay conflicto.
  - En `cargar_catalogo`, después de leer la demo:
    - Juntar las `interviews` de `subidas_ruta / "video_mapping.json"` con las de la demo, sin pisar ninguna de la demo.
    - Juntar los capítulos de `_leer_temas(subidas_ruta / "temas.json")` con `caps_temas`, `origen_temas` y `personas_temas`, solo para los ids que no estén.
    - Juntar `_leer_manifiesto_corpus(subidas_ruta / "manifest_corpus.json")`.
  - `buscar_transcripcion`: si no encuentra nada en `transcripciones_ruta`, probar `subidas_ruta / "transcripciones" / f"{interview_id}.json"`.
  - `localizar_video`: antes de devolver «no se encuentra» o «MDF_VIDEOS_DIR no está definido», probar `_buscar_en(subidas_ruta / "videos", esperado)`.

- [ ] **Paso 4: ejecutar** `.venv/bin/python -m pytest -q`. Todo verde, incluidas `test_datos_reales.py` y `test_app.py`.

- [ ] **Paso 5: commit.** `git commit -m "El catálogo incluye las entrevistas de la carpeta de subidas"`

---

### Task 5 (tarea 5): audio, Scribe y cola (cierra T2, hito del 9/12)

**Ficheros:**
- Crear: `app/proceso/scribe.py`, `app/proceso/cola.py`
- Modificar: `app/proceso/audio.py`, `app/main.py`, `app/panel.py` (avisar a la cola)
- Prueba: `tests/test_cola.py`

**Interfaces:**
- Usa: `Almacen` y `Subida` (tarea 2); `salida.registrar_video` y `salida.ruta_transcripcion` (tarea 4); `cargar_catalogo` (ya existe).
- Produce:

```python
# audio.py
class ErrorProceso(Exception): """Mensaje para enseñar tal cual en el panel."""
def tiene_audio(ruta: Path) -> bool: ...
def extraer_audio(video: Path, wav: Path) -> None: ...  # ffmpeg -vn -ac 1 -ar 16000 -c:a pcm_s16le; escribe en wav.parcial y renombra; ErrorProceso("El vídeo no tiene audio") si no hay pista

# scribe.py
Transcriptor = Callable[[Path, str, str], dict]  # (wav, idioma "gl"|"es", clave) -> respuesta de Scribe
def transcribir_scribe(url: str) -> Transcriptor: ...
CODIGOS_IDIOMA = {"gl": "glg", "es": "spa"}

# cola.py
Segmentador = Callable[[dict, Subida, str], None]  # (respuesta de Scribe, subida, clave de OpenRouter): escribe capítulos e historias; la implementa la tarea 6
class Cola:
    def __init__(self, ajustes: Ajustes, almacen: Almacen, transcriptor: Transcriptor,
                 segmentador: Segmentador | None, al_terminar: Callable[[], None]): ...
    def procesar(self, subida: Subida) -> None: ...   # hace los pasos que falten; nunca lanza: pasa a "error"
    def procesar_pendientes(self) -> None: ...       # todas las de almacen.pendientes(), una a una
    def avisar(self) -> None: ...                    # despierta al hilo
    def iniciar(self) -> None: ...                   # hilo daemon: procesar_pendientes() al arrancar y cada vez que se le avisa
    def parar(self) -> None: ...
```

- `transcribir_scribe`: `httpx.post(url, headers={"xi-api-key": clave}, data={"model_id": "scribe_v2", "language_code": CODIGOS_IDIOMA[idioma], "timestamps_granularity": "word", "tag_audio_events": "true", "diarize": "false"}, files={"file": (wav.name, f, "audio/wav")}, timeout=900)`.
  - 401 → `ErrorProceso("La clave de ElevenLabs no es válida")`.
  - Otro código distinto de 200 → `ErrorProceso(f"ElevenLabs respondió {código}: {texto[:200]}")`.
  - Comprobar el formato de la petición en la documentación de Scribe antes de cerrar la tarea; la prueba real es la tarea 8.

- Pasos de `Cola.procesar`. Las claves de quien subió salen de `almacen.claves(usuario_id)`.
  1. Si no existe `audio/<id>.wav`, `extraer_audio` y estado `audio`.
  2. Si no existe `ruta_transcripcion(id)`: llamar al transcriptor y `escribir_json` de la respuesta. Después `registrar_video` y estado `transcrito`. En cuanto la transcripción está guardada, llamar a `al_terminar()`: la entrevista ya se ve con transcripción, aunque todavía sin capítulos.
  3. Si `segmentador` es `None`, la subida se queda en `transcrito`. Esto es lo que se despliega el 9/12 si la tarea 6 no está lista.
  4. Si hay segmentador: tarea 6.
  5. `ErrorProceso` → `cambiar_estado(id, "error", str(exc))`. Cualquier otra excepción → se registra con `log.exception` y estado `error` con «Error inesperado: <tipo>». Las dos ramas llaman a `al_terminar()`.

- `crear_app`:
  - `al_terminar` cambia `app.state.catalogo = cargar_catalogo(ajustes, app.state.busqueda.cortes)`.
  - La cola se crea en el `lifespan`. Si `ajustes.cola_automatica` es verdadero, `iniciar()` al arrancar y `parar()` al salir.
  - `crear_app(ajustes, buscador=None, transcriptor=None, segmentador=None)`: si no se pasan, `transcribir_scribe(ajustes.elevenlabs_url)` y el segmentador real de la tarea 6 (mientras no exista, `None`).

- [ ] **Paso 1: escribir las pruebas que fallan** en `tests/test_cola.py`. Usar el cliente del panel con un `transcriptor` falso que devuelve `json.load(scribe_pilar.json)` y cuenta las llamadas.

```python
@requiere_ffmpeg
def test_subida_se_transcribe_y_se_ve(cliente, video_corto, ...):
    # subir; app.state.cola.procesar_pendientes()
    # estado == "transcrito" (sin segmentador); llamadas == 1
    # GET /entrevista/Maria_Prueba -> 200 y contiene un texto de la transcripción («escuela de palillo»)
    # GET /catalogo contiene «María Prueba»

@requiere_ffmpeg
def test_video_sin_audio_da_error_legible(cliente, video_mudo, ...):
    # estado == "error", error == "El vídeo no tiene audio"; el transcriptor no se llamó

@requiere_ffmpeg
def test_no_paga_dos_veces(...):
    # procesar_pendientes(); volver a poner la subida en "subido" (almacen.cambiar_estado); procesar_pendientes()
    # llamadas == 1

def test_clave_invalida(...):
    # un transcriptor falso que lanza ErrorProceso("La clave de ElevenLabs no es válida") -> estado error con ese texto

def test_transcribir_scribe_peticion(monkeypatch, tmp_path):
    # httpx.post simulado: comprueba la cabecera xi-api-key, model_id == "scribe_v2", language_code == "glg" para "gl", y "spa" para "es"
    # respuesta 401 -> ErrorProceso("La clave de ElevenLabs no es válida")
```

- [ ] **Paso 2: ejecutar** `.venv/bin/python -m pytest tests/test_cola.py -q`. Debe fallar.
- [ ] **Paso 3: implementar** `audio.py`, `scribe.py` y `cola.py`, y cambiar `crear_app` y `panel.py`.
- [ ] **Paso 4: ejecutar** `.venv/bin/python -m pytest -q`. Todo verde.
- [ ] **Paso 5: comprobar a mano.** Igual que en la tarea 3, pero con la cola automática y un transcriptor falso. Para eso, en `app/main.py`: si `MDF_TRANSCRIPTOR=falso`, se usa `tests/datos/segmentacion/scribe_pilar.json`. Sirve solo para la demo local y se documenta en el README. Subir un vídeo y ver cómo pasa a «Transcrito» sin recargar la página.
- [ ] **Paso 6: commit.** `git commit -m "Cola de proceso: audio y transcripción con Scribe"`

---

### Task 6 (tarea 6): categorizar con OpenRouter (cierra T3)

**Ficheros:**
- Crear: `app/proceso/categorizar.py`
- Modificar: `app/proceso/cola.py` (paso 4), `app/main.py` (segmentador real por defecto)
- Prueba: `tests/test_categorizar.py`

**Interfaces:**
- Usa: `ErrorProceso` (tarea 5), `salida.anadir_capitulos` (tarea 4), `escribir_json` y `leer_json`, y el prompt y el esquema de `app/proceso/prompts/`.
- Produce:

```python
Llamada = Callable[[list[dict]], str]   # mensajes de chat -> texto de la respuesta (JSON)

def frases_desde_scribe(scribe: dict) -> list[dict]: ...                     # puerto de 01_frases.py: [{"id","start","end","text"}]
def errores_anotacion(anotacion: dict, frases: list[dict]) -> list[str]: ...  # esquema (jsonschema) + local_errors de 02_segmentar.py
def pedir_anotacion(frases: list[dict], interview_id: str, duracion: float, llamar: Llamada) -> dict: ...
    # mensaje de sistema = segmentacion_gl.md; usuario = build_user_message de 02_segmentar.py
    # valida; si hay errores, añade la respuesta y un mensaje con los errores (mismo texto que 02_segmentar.py) y reintenta UNA vez
    # si sigue mal: ErrorProceso(f"El modelo devolvió capítulos no válidos: {primer error}")
def resolver(anotacion: dict, frases: list[dict], interview_id: str, persona: str, idioma: str) -> tuple[list[dict], list[dict]]: ...
    # puerto de 03_resolver.py, pero devuelve registros con el formato de datos/demo/temas_preparados.json e historias_preparadas.json
def llamar_openrouter(url: str, modelo: str, clave: str, esquema: dict) -> Llamada: ...
def segmentador_openrouter(ajustes: Ajustes) -> Segmentador: ...
```

- Formato de un tema que devuelve `resolver`, con las claves del ejemplo de la demo:
  - `id` = `<id>_segNN`, `record_type` = `"topic"`, `interview_id`, `speaker`, `language` = `"gl"`.
  - `title`, `summary`, `transcript_text`, `start`, `end`, `duration_secs` (redondeado a 2 decimales), `from_sentence`, `to_sentence`.
  - `entities`: las entidades con menciones dentro del tramo, con `name`, `type`, `literal: True`, `mentions` y `note` si la hay.
  - `story_ids`: las historias con alguna fuente que se solape con el tramo.
  - `quality_flags: []`, `transcription_notes`, `source_json` = `<id>.json`.
- Formato de una historia:
  - `id` = `<id>_histNN`, `record_type` = `"story"`, `interview_id`, `speaker`, `language`, `title`, `summary`.
  - `themes`, `people`, `places`, `approx_date`, `confidence` (`None` si falta).
  - `sources`: lista de `{start, end, from_sentence, to_sentence, transcript_text}`.
  - `related_topic_ids`, `quality_flags: []`, `transcription_notes`, `source_json`.
- `llamar_openrouter`:
  - `POST {url}/chat/completions` con `Authorization: Bearer <clave>`.
  - Cuerpo: `{"model": modelo, "max_tokens": 32000, "messages": ..., "response_format": {"type": "json_schema", "json_schema": {"name": "anotaciones", "strict": True, "schema": esquema}}, "provider": {"data_collection": "deny", "zdr": True}}`, con `timeout=600`.
  - Devuelve `choices[0].message.content`.
  - 401 → `ErrorProceso("La clave de OpenRouter no es válida")`. 402 → `ErrorProceso("La cuenta de OpenRouter no tiene saldo")`. `finish_reason == "length"` → `ErrorProceso("La respuesta del modelo se cortó")`.
- Paso 4 en `Cola.procesar`:
  1. Si no existe `segmentacion/<id>.anotacion.json`: calcular las frases, guardarlas en `segmentacion/<id>_frases.json`, llamar a `pedir_anotacion` y guardar la anotación.
  2. Después, siempre: `resolver` → `anadir_capitulos`, con la procedencia `{"source_file": "<id>.json", "audio_duration_secs": ..., "language": idioma, "model": modelo, "processor_version": "panel-1.0", "prompt_version": "segmentacion-api-v1-gl", "created_at": fecha UTC}`.
  3. Estado `categorizado` y `al_terminar()`.
- `segmentador_openrouter(ajustes)` devuelve el `Segmentador` de la tarea 5 y hace los pasos 1 y 2 de arriba; la cola hace el 3.

- [ ] **Paso 1: escribir las pruebas que fallan** en `tests/test_categorizar.py`, con los ficheros de `tests/datos/segmentacion/`:

```python
def test_frases_iguales_que_el_paquete():
    assert frases_desde_scribe(scribe_pilar) == frases_pilar["sentences"]   # 80 frases

def test_resolver_reproduce_los_capitulos_de_la_demo():
    temas, historias = resolver(anotacion_pilar, frases, "Pilar_Barrientos_Conde_02_2", "Pilar Barrientos Conde", "gl")
    demo = [t for t in temas_demo if t["interview_id"] == "Pilar_Barrientos_Conde_02_2"]
    assert [(t["id"], t["start"], t["end"], t["title"]) for t in temas] == [(t["id"], t["start"], t["end"], t["title"]) for t in demo]  # 9
    assert len(historias) == 4 and historias[0]["id"] == "Pilar_Barrientos_Conde_02_2_hist01"
    assert temas[0]["story_ids"] == demo[0]["story_ids"]

def test_anotacion_valida_pasa_a_la_primera():
    llamadas = []
    llamar = lambda msgs: (llamadas.append(msgs), json.dumps(anotacion_pilar))[1]
    assert pedir_anotacion(frases, "Pilar_…", 447.04, llamar) == anotacion_pilar and len(llamadas) == 1

def test_anotacion_mala_reintenta_una_vez_y_luego_error():
    mala = {**anotacion_pilar, "segments": [{**anotacion_pilar["segments"][0], "to": 999}]}
    # llamar devuelve siempre la mala -> ErrorProceso que empieza por «El modelo devolvió capítulos no válidos»; 2 llamadas
    # el segundo mensaje de usuario contiene «Tu respuesta no pasa la validación automática»

def test_anotacion_mala_y_luego_buena(): ...  # 2 llamadas, devuelve la buena

def test_llamar_openrouter_peticion(monkeypatch):
    # httpx.post simulado: URL termina en /chat/completions; provider == {"data_collection": "deny", "zdr": True}; Bearer
    # 401 -> «La clave de OpenRouter no es válida»; 402 -> «La cuenta de OpenRouter no tiene saldo»

@requiere_ffmpeg
def test_subida_llega_a_categorizado(...):
    # app con transcriptor falso (scribe_pilar) y segmentador_openrouter con llamar_openrouter simulado que devuelve anotacion_pilar
    # tras procesar_pendientes(): estado "categorizado"; /entrevista/Maria_Prueba contiene «A escola de palillo da Falaxe»
    # sha256 de datos/demo/temas_preparados.json igual que antes
    # volver a procesar no llama otra vez al modelo
```

  Para inyectar la llamada simulada: `segmentador_openrouter(ajustes, llamar_factory=...)` con un parámetro opcional `llamar_factory: Callable[[str], Llamada] | None` que recibe la clave. Por defecto es `lambda clave: llamar_openrouter(ajustes.openrouter_url, ajustes.modelo_segmentacion, clave, esquema)`.

- [ ] **Paso 2: ejecutar** `.venv/bin/python -m pytest tests/test_categorizar.py -q`. Debe fallar.
- [ ] **Paso 3: implementar**, portando de `docs/superpowers/referencia/paquete_segmentacion/` (`01_frases.py`, la validación de `02_segmentar.py` y `03_resolver.py`). No se trae la parte de la API de Anthropic.
- [ ] **Paso 4: ejecutar** `.venv/bin/python -m pytest -q`. Todo verde.
- [ ] **Paso 5: commit.** `git commit -m "Categorización con OpenRouter UE: capítulos e historias de cada subida"`

---

### Task 7 (tarea 7): reinicios, errores y reintentar (cierra T4)

**Ficheros:**
- Modificar: `app/panel.py`, `app/templates/panel.html`, `app/static/js/panel.js`
- Prueba: añadir a `tests/test_cola.py` y `tests/test_panel.py`

**Interfaces:**
- Usa: `Cola` (tareas 5 y 6) y `Almacen.cambiar_estado`.
- Produce: `POST /panel/subidas/{id}/reintentar`. Solo vale para el dueño de la subida y si está en `error`. La pasa a `subido`, sin error, y llama a `cola.avisar()`. Los pasos ya hechos se saltan porque sus ficheros existen.

- [ ] **Paso 1: escribir las pruebas que fallan.**

```python
@requiere_ffmpeg
def test_reinicio_a_mitad_sigue_sin_pagar(...):
    # app 1: transcriptor ok, segmentador que lanza RuntimeError -> estado "error" con «Error inesperado: RuntimeError»
    # reintentar por POST; app 2 (nuevo crear_app sobre la misma carpeta) con segmentador ok -> al arrancar (lifespan) y procesar_pendientes(): "categorizado"
    # el transcriptor se llamó 1 vez en total

def test_estado_intermedio_se_retoma_al_arrancar(...):
    # dejar una subida en "audio" en la base y su wav en disco; nuevo cliente; procesar_pendientes() -> sigue

def test_reintentar_solo_el_dueno_y_solo_en_error(...): ...  # 404 si es de otro usuario; 400 si no está en error

def test_transcripcion_a_medias_no_vale(...):
    # escribir transcripciones/<id>.json con "{" (JSON roto) -> la cola lo trata como no hecho y vuelve a transcribir
```

- [ ] **Paso 2: implementar.**
  - En la cola, «ya hecho» quiere decir que el fichero existe **y** `leer_json` lo lee bien. Si está roto, se borra y se rehace.
  - En el panel, cada subida en `error` muestra el motivo y un botón «Reintentar».
- [ ] **Paso 3: ejecutar** `.venv/bin/python -m pytest -q`. Todo verde.
- [ ] **Paso 4: commit.** `git commit -m "Reintentar subidas con error y retomar tras reinicios"`

---

### Task 8 (tarea 8): README, despliegue y prueba real (T7, T5 y T6)

Las partes HITL las hace Agus; el agente prepara los ficheros y la lista de pasos.

**Ficheros:**
- Modificar: `README.md`, `.env.example`
- Crear: `despliegue/mar-de-fondo.service` (plantilla de systemd)

- [ ] **Paso 1: README.** Añadir una sección «Subir entrevistas» con:
  - Requisitos: ffmpeg y las variables `MDF_SECRETO`, `MDF_SUBIDAS_DIR` y `MDF_MODELO_SEGMENTACION`.
  - Cómo crear una cuenta (`python -m app.usuarios crear`).
  - Cómo guardar las claves y subir.
  - Qué significa cada estado y cómo reintentar.
  - El modo `MDF_TRANSCRIPTOR=falso` para probar sin gastar.
  - Una línea que diga que las entrevistas subidas no entran en el buscador.
  - Comandos en bash y en PowerShell, porque Chris y Pablo usan Windows.
- [ ] **Paso 2: plantilla de systemd.**
  - `ExecStart=<venv>/bin/uvicorn app.main:app --host 127.0.0.1 --port 8090 --workers 1`. Un solo worker, porque la cola vive en el proceso.
  - `EnvironmentFile=` apuntando al `.env`, `Restart=on-failure`.
  - Las carpetas de datos y vídeos, fuera del repo.
- [ ] **Paso 3: commit.** `git commit -m "README y plantilla de despliegue de las subidas"`
- [ ] **Paso 4 (HITL, Agus): desplegar en anceu-vps (T5).** Seguir la regla de despliegue de `memory/ops` (`ops/run`). Si no hay un script para esto, pedirlo como tarea.
  - Pasos: `.env` con `MDF_SECRETO`, la URL pública detrás del túnel de Cloudflare, `python -m app.usuarios crear` para Agus, y guardar sus claves (ElevenLabs con 5 €; OpenRouter con límite de 10 $ y región UE).
  - Hecho cuando: la URL responde y `/panel` pide iniciar sesión.
- [ ] **Paso 5 (HITL, Agus y Chris): prueba real (T6).** Subir una entrevista corta de verdad y apuntar el tiempo total y el coste de ElevenLabs y de OpenRouter en el hilo de correo. Chris revisa los títulos y los resúmenes.

---

### Task 9 (tarea 9): subida por trozos (añadida el 06/12)

**Por qué:** anceu-vps publica por túnel de Cloudflare, que rechaza cuerpos de más de 100 MB. Las entrevistas pesan de 0,5 a 2 GB. El navegador parte el vídeo y el servidor lo junta; cada petición lleva un trozo de como mucho `trozo_bytes`.

**Ficheros:**
- Crear: `app/trozos.py` (estado y montaje de subidas por trozos, sin FastAPI), `tests/test_trozos.py`, `tests/js/panel.test.js`
- Modificar: `app/config.py`, `app/panel.py`, `app/static/js/panel.js`, `app/templates/panel.html`, `README.md`, `.env.example`

**Interfaces:**
- `Ajustes.trozo_bytes: int = 64 * 1024**2` (`MDF_TROZO_BYTES`).
- `app/trozos.py`, todo bajo `subidas_ruta / "videos" / ".trozos" / <token>/` con `meta.json` (`usuario_id`, `persona`, `idioma`, `interview_id`, `ext`, `tamano`, `recibidos` (bytes), `creado`) y `video.parcial`:
  - `iniciar(ajustes, usuario_id, persona, idioma, interview_id, ext, tamano) -> str` (token `secrets.token_urlsafe(24)`). Antes, borra las carpetas de trozos de más de 24 h.
  - `estado(ajustes, token, usuario_id) -> dict | None` (None si no existe o es de otro usuario).
  - `anadir_trozo(ajustes, token, usuario_id, n: int, datos: Iterable[bytes] | bytes) -> int`: el trozo `n` empieza en `n * trozo_bytes`. Si `n * trozo_bytes == recibidos`, lo escribe al final y devuelve los nuevos `recibidos`. Si `n * trozo_bytes < recibidos` (reenvío tras un corte), trunca el fichero a `n * trozo_bytes` y lo escribe de nuevo. Si deja un hueco, `ValueError("Falta un trozo anterior")`. Si el trozo pasa de `trozo_bytes` o el total pasa de `tamano`, `ValueError` y no escribe.
  - `terminar(ajustes, token, usuario_id) -> Path`: comprueba `recibidos == tamano` (si no, `ValueError("La subida está incompleta")`), devuelve la ruta de `video.parcial`; el panel la trata igual que el `.parcial` de `/panel/subir` (es_video, `os.link` al destino, `crear_subida`, `avisar`) y después borra la carpeta del token. Reutilizar el código de `/panel/subir` sacando una función común; no duplicarlo.
  - `cancelar(ajustes, token, usuario_id) -> None`.
  - Un `threading.Lock` por proceso alrededor de leer y escribir `meta.json`.
- Rutas (todas con sesión; 404 si el token no es del usuario):
  - `POST /panel/subidas/iniciar` (JSON `persona`, `idioma`, `nombre`, `tamano`) → mismas validaciones que `/panel/subir` antes de recibir nada (claves, persona e id repetido sin distinguir mayúsculas, extensión, `tamano <= max_subida_bytes`, espacio libre ≥ `min_libre_bytes` + `tamano`) → `{"token", "trozo_bytes"}`; errores 400 `{"error": "<texto>"}` con los mismos textos de `/panel/subir`.
  - `PUT /panel/subidas/{token}/trozos/{n}`: el cuerpo es el trozo en crudo; se lee con `request.stream()` directamente al fichero (sin multipart ni temporal). Responde `{"recibidos"}`. Si `Content-Length` pasa de `trozo_bytes`, 400 antes de leer.
  - `POST /panel/subidas/{token}/terminar` → 200 `{"id", "interview_id"}` o 400 `{"error"}` (incompleta, no es vídeo, nombre ocupado).
  - `DELETE /panel/subidas/{token}`.
- `panel.js`: el formulario de subida usa trozos (`File.slice`). Una función pura `planTrozos(tamano, trozo) -> [{n, inicio, fin}]` exportada para la prueba de node. Cada trozo se reintenta hasta 3 veces con espera creciente; si falla, muestra el error y deja «Reintentar subida», que sigue desde `recibidos`. Barra de progreso (`<progress>`) y texto «Subiendo… 37 %». Al terminar, recarga la lista. El formulario sin JS sigue funcionando con `/panel/subir` para vídeos pequeños.

- [ ] **Paso 1: pruebas que fallan** en `tests/test_trozos.py`, con `trozo_bytes` pequeño (p. ej. 64 KiB) y el `video_corto` de ffmpeg:
  - subir en trozos en orden → `terminar` → la subida aparece como `subido` y el vídeo está en `videos/<id>.mp4`; no queda la carpeta `.trozos/<token>`.
  - reenviar el mismo trozo dos veces (corte de red) → el resultado es idéntico byte a byte al original.
  - trozo con hueco → 400 «Falta un trozo anterior»; trozo mayor que `trozo_bytes` → 400; total mayor que `tamano` → 400.
  - `terminar` incompleto → 400 «La subida está incompleta».
  - token de otro usuario → 404; sin sesión → 303 a `/panel/entrar`.
  - `iniciar` con persona repetida, sin claves, extensión mala, `tamano` > máximo o sin espacio → 400 con los textos de siempre, y no crea carpeta.
  - un `.mp4` que no es vídeo → `terminar` 400 «El fichero no es un vídeo» y no queda nada.
  - carpetas de trozos de más de 24 h se borran al iniciar otra.
  - `tests/js/panel.test.js`: `planTrozos(0, 10)` → `[]`; `planTrozos(25, 10)` → tres trozos con `fin` 10, 20, 25.
- [ ] **Paso 2:** ejecutar y ver que fallan.
- [ ] **Paso 3:** implementar.
- [ ] **Paso 4:** `.venv/bin/python -m pytest -q` y `cd tests/js && npm test` en verde.
- [ ] **Paso 5: comprobación a mano** con uvicorn, `MDF_TRANSCRIPTOR=falso`, `MDF_TROZO_BYTES=1048576` y un vídeo de unos 5 MB generado con ffmpeg: subir desde el navegador no es posible aquí, así que se simula con curl (`iniciar`, varios `PUT`, `terminar`) y se comprueba que llega a «Listo».
- [ ] **Paso 6:** README: la subida va por trozos de `MDF_TROZO_BYTES` (64 MB por defecto, por debajo del límite de 100 MB de Cloudflare). Quitar el aviso de «decisión pendiente» y dejar una línea sobre el límite.
- [ ] **Paso 7: commit.**

---

### Task 10 (tarea 10): transcripción y capítulos también en la base de datos (añadida el 06/12)

Pedido por Agus el 06/12: «guarda la transcript en la db tb, para poder después hacer más cosas con eso». El mentor pide para la reunión: subir un vídeo, que se transcriba con IA y se guarde en la base de datos automáticamente. Los JSON en disco se quedan como están (el catálogo y el reproductor los leen); la base de datos es una copia consultable, escrita en el mismo paso.

**Files:**
- Modify: `app/subidas.py` (esquema y métodos), `app/proceso/cola.py`, `app/proceso/categorizar.py` (y el segmentador falso de `MDF_TRANSCRIPTOR=falso`, donde esté), `README.md`
- Test: `tests/test_subidas.py`, `tests/test_cola.py`, `tests/test_categorizar.py`

**Interfaces:**
- Esquema nuevo en `_ESQUEMA` (con `CREATE TABLE IF NOT EXISTS`, así una `subidas.db` existente se completa sola al abrirla):
  - `transcripciones(subida_id INTEGER PRIMARY KEY REFERENCES subidas(id), idioma TEXT, duracion REAL, texto TEXT NOT NULL, scribe TEXT NOT NULL, creado TEXT NOT NULL)` — `idioma` = `language_code` de Scribe; `duracion` = `audio_duration_secs`; `texto` = el `text` de Scribe o, si no viene, las frases unidas con espacio; `scribe` = el JSON de Scribe tal cual (`json.dumps(..., ensure_ascii=False)`).
  - `frases(subida_id INTEGER NOT NULL REFERENCES subidas(id), n INTEGER NOT NULL, inicio REAL NOT NULL, fin REAL NOT NULL, texto TEXT NOT NULL, PRIMARY KEY (subida_id, n))` — una fila por frase de `frases_desde_scribe` (`n` = su `id`).
  - `capitulos(id TEXT PRIMARY KEY, subida_id INTEGER NOT NULL REFERENCES subidas(id), titulo TEXT NOT NULL, resumen TEXT NOT NULL, inicio REAL NOT NULL, fin REAL NOT NULL, texto TEXT NOT NULL, datos TEXT NOT NULL)` — de cada tema de `resolver`: `id`, `title`, `summary`, `start`, `end`, `transcript_text`, y el dict entero en `datos` (JSON).
  - `historias(id TEXT PRIMARY KEY, subida_id INTEGER NOT NULL REFERENCES subidas(id), titulo TEXT NOT NULL, resumen TEXT NOT NULL, datos TEXT NOT NULL)`.
- `Almacen.guardar_transcripcion(subida_id: int, scribe: dict, frases: list[dict]) -> None`: sustituye (borra y escribe) la fila de `transcripciones` y las `frases` de esa subida en una sola transacción. Idempotente.
- `Almacen.transcripcion(subida_id: int) -> dict | None`: `{"idioma", "duracion", "texto", "frases": [{"n", "inicio", "fin", "texto"}]}` ordenado por `n`.
- `Almacen.guardar_capitulos(subida_id: int, temas: list[dict], historias: list[dict]) -> None`: sustituye los capítulos e historias de esa subida en una transacción.
- `Almacen.capitulos(subida_id: int) -> list[dict]`: `[{"id", "titulo", "resumen", "inicio", "fin", "texto"}]` ordenado por `inicio`.
- `Almacen.borrar_subida` borra también sus filas de las cuatro tablas (misma transacción).
- El segmentador devuelve `(temas, historias)` (hoy devuelve `None`); la cola los guarda con `guardar_capitulos` antes de pasar a `categorizado`. El falso hace lo mismo.
- La cola, justo donde llama a `salida.registrar_video` (paso idempotente que se repite también al reanudar), llama a `almacen.guardar_transcripcion(subida.id, transcripcion, frases_desde_scribe(transcripcion))`. Así una subida que se reanuda con la transcripción ya en disco también queda en la base de datos, sin volver a pagar a Scribe.

- [ ] **Step 1: tests que fallan**
  - `test_subidas.py`: guardar_transcripcion y leerla (texto, idioma, duración, frases en orden); guardarla dos veces deja una sola fila y las frases de la segunda; con un Scribe sin `text`, `texto` son las frases unidas; guardar_capitulos y capitulos ordenados por inicio, y sustituir; borrar_subida deja las cuatro tablas sin filas de esa subida; abrir una `subidas.db` creada con el esquema viejo (solo usuarios y subidas) crea las tablas nuevas sin perder datos.
  - `test_cola.py`: con el transcriptor y segmentador falsos, una subida que acaba en `categorizado` tiene `transcripcion(id)` con frases y `capitulos(id)` no vacío; una subida reanudada con la transcripción ya en disco (transcriptor que falla si se le llama) queda con su transcripción en la base de datos.
  - `test_categorizar.py`: el segmentador devuelve los mismos temas e historias que escribe en `temas.json`/`historias.json`.
- [ ] **Step 2: ver que fallan** — `.venv/bin/python -m pytest tests/test_subidas.py tests/test_cola.py tests/test_categorizar.py -q`
- [ ] **Step 3: implementar** lo de Interfaces.
- [ ] **Step 4: verde** — los tres ficheros y después la suite entera (`.venv/bin/python -m pytest -q`).
- [ ] **Step 5: comprobación a mano** — con `MDF_TRANSCRIPTOR=falso` y una carpeta de subidas temporal, subir un vídeo corto por curl (como en la tarea 9) hasta «Listo» y enseñar en el informe la salida de `sqlite3 <subidas.db> "select subida_id, idioma, length(texto) from transcripciones; select count(*) from frases; select id, titulo from capitulos;"` (o lo mismo con el módulo `sqlite3` de Python si no hay CLI).
- [ ] **Step 6: README** — una sección corta «Base de datos» con las seis tablas, qué guarda cada una y un ejemplo de consulta.
- [ ] **Step 7: commit**

### Task 11 (tarea 11): vectores BGE-M3 por OpenRouter e índice FAISS de subidas (añadida el 06/12)

Pedido por Agus el 06/12 para la reunión del 9: «transcribirlo, segmentación con timestamp por tema e historia, vectorización, almacenamiento en índice FAISS y base de datos». Decisión de Agus: BGE-M3 por OpenRouter aunque no esté en la UE («no pasa nada si no está en UE»), para no cargar el modelo (2,5–3 GB) en anceu-vps. OpenRouter sirve `baai/bge-m3` (1024 dimensiones, el mismo modelo del índice de la demo) en `https://openrouter.ai/api/v1/embeddings` (API compatible con OpenAI; no hay ruta UE para este modelo). El índice de la demo (`datos/demo/indice`) no se toca.

**Files:**
- Create: `app/vectores.py`, `tests/test_vectores.py`
- Modify: `app/config.py`, `app/subidas.py`, `app/proceso/cola.py`, `app/busqueda.py`, `app/main.py`, `README.md`, `.env.example`
- Test: `tests/test_vectores.py`, `tests/test_cola.py`, tests del buscador existentes (`tests/test_busqueda*.py`)

**Interfaces:**
- `Ajustes`: `embeddings: str = "openrouter"` (`MDF_EMBEDDINGS`, `openrouter` o `local`; `local` es el SentenceTransformer de hoy), `url_embeddings: str = "https://openrouter.ai/api/v1/embeddings"`, `modelo_embeddings: str = "baai/bge-m3"`, `openrouter_clave: str = ""` (`MDF_OPENROUTER_CLAVE`: clave del servidor para vectorizar las consultas del buscador, que es público). Secreto: solo en `.env`, nunca en git ni logs.
- `app/vectores.py`:
  - `texto_tema(t: dict) -> str` = `"\n\n".join([title, summary, transcript_text])` (estrategia «C:title+summary+transcript_text» del manifiesto de la demo); `texto_historia(h: dict) -> str` = `"\n\n".join([title, summary])`.
  - `pedir_vectores(textos: list[str], clave: str, ajustes: Ajustes, enviar=None) -> numpy.ndarray` (float32, forma `(len(textos), 1024)`, normalizado L2): un POST con `{"model": ajustes.modelo_embeddings, "input": textos, "provider": {"data_collection": "deny"}}`, `Authorization: Bearer <clave>`, timeout 120 s, lotes de 32 textos. `enviar` inyectable para pruebas (como `llamar_openrouter`). Errores con los mismos textos que la tarea 6 para 401/402/429/4xx/5xx/red (reutiliza su función de mensajes si existe; si no, sácala a un sitio común, sin duplicar). Comprueba dimensión 1024 y valores finitos; si no, `ErrorProceso("OpenRouter devolvió vectores no válidos")`.
  - `codificador_openrouter(ajustes: Ajustes) -> Callable[[str], np.ndarray]`: vectoriza una consulta con `ajustes.openrouter_clave`; si está vacía, `ErrorBusqueda("Falta MDF_OPENROUTER_CLAVE para buscar")`.
  - `reconstruir_indice(ajustes: Ajustes, almacen: Almacen) -> None`: lee todos los vectores de la base de datos y escribe en `subidas_ruta/indice/` `temas.faiss`, `historias.faiss` (`IndexFlatIP`) y `temas_mapa.json`, `historias_mapa.json` (`[{"faiss_row", "id"}]`, mismo formato que la demo), cada uno con escritura atómica (temporal + `os.replace`), bajo un cerrojo de módulo.
- Tabla nueva `vectores(id TEXT PRIMARY KEY, subida_id INTEGER NOT NULL REFERENCES subidas(id), tipo TEXT NOT NULL CHECK (tipo IN ('tema','historia')), modelo TEXT NOT NULL, vector BLOB NOT NULL)` (1024 float32, `tobytes()`). `Almacen.guardar_vectores(subida_id, filas: list[tuple[str, str, bytes]], modelo: str)` sustituye los de la subida; `Almacen.vectores() -> list[tuple[str, str, bytes]]` (id, tipo, vector) ordenado por `subida_id`, `id`; `borrar_subida` también los borra.
- Cola: tras `guardar_capitulos` y antes de `categorizado`, si la subida no tiene vectores en la base de datos, `pedir_vectores` de sus temas e historias con la clave OpenRouter del usuario, `guardar_vectores`, `reconstruir_indice`, y avisa al buscador para que recargue el índice de subidas. Pagar una vez: si ya hay vectores, no se vuelve a llamar (pero sí se reconstruye el índice). Texto de estado en el panel: el de `transcrito` pasa a «Creando los capítulos y el índice de búsqueda».
- Buscador:
  - `Corpus` incluye también los temas e historias de `subidas_ruta/temas.json` e `historias.json` para `clip()` y para los documentos del índice de subidas, pero las comprobaciones del índice de la demo (sha256, tamaños, mapa) siguen usando solo los de la demo.
  - Carga además el índice de subidas si existe (si falta o está vacío, se busca solo en la demo), comprobando que cada `id` del mapa está en los documentos de subidas (si no, se ignora ese índice con un aviso en el log, sin tumbar el buscador). Se recarga cuando la cola avisa (o cuando cambia el mtime de los ficheros).
  - `recuperar_candidatos` busca en los dos índices de cada clase y junta por `score_coseno` antes de cortar en `k_por_indice`; `rank_en_su_indice` se numera tras juntar. Todo lo demás (selección, playlist) igual. La caché de consultas se vacía al recargar el índice de subidas.
  - `_vector`: con `embeddings == "openrouter"` usa `codificador_openrouter` (no se importa `sentence_transformers` ni torch); con `local`, lo de hoy. `motivo_no_disponible` con `openrouter` ya no exige `sentence_transformers`, sí `faiss` y `numpy`, y la clave.
- `pyproject.toml`: `faiss-cpu` y `numpy` pasan a dependencias normales si hoy están solo en el extra `busqueda`; `sentence-transformers`/torch se quedan en el extra (solo para `local`).

- [ ] **Step 1: tests que fallan** (en `tests/test_vectores.py` salvo que se diga):
  - `pedir_vectores` con `enviar` falso: manda modelo, input, `provider.data_collection == "deny"` y el Bearer; devuelve `(n, 1024)` normalizado; 70 textos → 3 llamadas (32+32+6) en orden; dimensión 1023 → `ErrorProceso`; 401 → el mismo texto que la tarea 6.
  - `texto_tema` / `texto_historia` exactos.
  - `guardar_vectores` + `vectores()` (ida y vuelta de bytes) y sustitución; `borrar_subida` los quita.
  - `reconstruir_indice`: con vectores de dos subidas, `ntotal` y mapas alineados; sin vectores, ficheros con 0 filas (o ausentes) y el buscador sigue con la demo.
  - `test_cola.py`: con transcriptor/segmentador falsos y `enviar` falso, la subida acaba en `categorizado`, con filas en `vectores` (una por tema e historia) y `indice/temas.faiss` con ese número de filas; reanudar con vectores ya guardados no vuelve a llamar a la API (`enviar` que falla si se le llama); un 402 deja la subida en `error` con el texto de saldo, y «Reintentar» la completa.
  - Buscador (con codificador inyectado que devuelve el vector de un tema subido): la consulta devuelve ese tema de la subida en `candidatos` mezclado con los de la demo por puntuación, y `clip()` de ese resultado funciona; un mapa de subidas con un id desconocido → se ignora el índice de subidas y la demo sigue funcionando; las pruebas del buscador que ya existen siguen en verde.
- [ ] **Step 2: ver que fallan**.
- [ ] **Step 3: implementar** lo de Interfaces.
- [ ] **Step 4: verde**: los ficheros tocados y la suite entera (`.venv/bin/python -m pytest -q`) y `cd tests/js && npm test` (sin fallos nuevos).
- [ ] **Step 5: comprobación a mano** sin red: `MDF_TRANSCRIPTOR=falso` debe usar también un vectorizador falso determinista (vector derivado del hash del texto, normalizado), para que la demo sin coste llegue a «Listo» con índice de subidas. Subir un vídeo por curl, esperar «Listo» y enseñar en el informe: filas de `vectores`, `ntotal` de `indice/temas.faiss`, y un `GET /api/buscar?...` (la ruta que use la app) con un codificador falso que devuelve la entrevista subida. La prueba con la clave real la hará Agus en el despliegue: dejar en el README los comandos para comprobarlo (consulta de `busqueda_referencia.json` y comparar los primeros resultados con los de la demo).
- [ ] **Step 6: README y `.env.example`**: `MDF_EMBEDDINGS`, `MDF_OPENROUTER_CLAVE`, que los textos de los capítulos y las consultas van a OpenRouter fuera de la UE (decisión de Agus del 06/12) y que el índice de la demo no cambia.
- [ ] **Step 7: commit**

## Orden y el hito del 9/12

Las tareas 1 a 5 bastan para el hito (subir y que se transcriba solo). Con la tarea 5 hecha se puede desplegar (tarea 8, paso 4) sin segmentador: las subidas se quedan en «Transcrito». Las tareas 6 y 7 se suman después sin cambiar el despliegue.
