# Mar de Fondo · portal (primera entrega)

Portal web del archivo audiovisual de entrevistas de memoria oral de aAntena.
Construye las vistas **Inicio, Catálogo, Resultados y Entrevista** de la maqueta y es la
última etapa del pipeline (transcripción → segmentación → embeddings → índice →
**consulta y presentación**). Los resultados de **Resultados** vienen de dos orígenes:

- **Búsqueda en directo** (BGE-M3 + FAISS), si están instaladas las dependencias.
- **Búsqueda guardada de demostración** (32 cortes), cuando no lo están o falla. La interfaz
  siempre dice cuál de las dos se está viendo.

Python + FastAPI + plantillas Jinja2, CSS y JavaScript sin dependencias.


## Instrucciones resumidas
```bash
1) Descargar localmente el repositorio
2) Añadir en la raíz del repositorio una carpeta /videos/ y dentro los 6 vídeos .mp4 del Drive descargados localmente
3) Añadir también en la raíz del repositorio un archivo .env con la ruta de acceso a la carpeta /vídeos
4) Instalar dependencias, incluyendo paquetes pesados de >2GB, como FAISS o PyTorch. Esto mediante la ejecución del siguiente script en la terminal:
   .\.venv\Scripts\python.exe -m pip install -e ".[dev,busqueda]"
5) Realizar pruebas y comprobar correcto instalación del programa.
5.1) Ejecutar en terminal powershell script: .\.venv\Scripts\python.exe -m pytest -q
5.1.2) Resultado esperado y correcto: 92 passed, 3 skipped. En caso contrario, posible error de instalación. Contactar al desarrollador del programa.
5.2) Ejecutar en terminal powershell script:
$env:MDF_PRUEBA_MODELO = "1"
.\.venv\Scripts\python.exe -m pytest tests/test_busqueda_modelo.py -s
Remove-Item Env:MDF_PRUEBA_MODELO
5.2.2) Resultado esperado y correcto: 3 passed, no error. Puede haber algún warning por renombre de archivo. No es problema.
6) Arranchar servidor. En powershell ejecutar script: .\.venv\Scripts\python.exe -m uvicorn app.main:app
7) Comprobar funcionamiento. En el navegador abrir: http://127.0.0.1:8000 o http://localhost. Además:
http://127.0.0.1:8000/api/buscador debe decir "disponible": true.
http://127.0.0.1:8000/api/videos debe mostrar las seis entrevistas con "disponible": true.

```

## Instalación

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -e ".[dev]"              # portal + pruebas (incluye FAISS y numpy; las consultas se vectorizan por OpenRouter).
pip install -e ".[busqueda]"         # solo con MDF_EMBEDDINGS=local: BGE-M3 en esta máquina (PyTorch; varios GB). En principio el propio programa instala esto en su debida 
                                     # carpeta gracias a la ruta del intérprete. En caso contrario, .\.venv\Scripts\python.exe -m pip install -e ".[dev,busqueda]"
cp .env.example .env                 # y edita MDF_VIDEOS_DIR

```
## Pruebas preliminares
```bash
.\.venv\Scripts\python.exe -m pytest -q   # Ejecutar pruebas normales en powershell. Debe terminar con 92 passed, 3 skipped

# Ejecutar la prueba de aceptación con el modelo real_
$env:MDF_PRUEBA_MODELO = "1"
.\.venv\Scripts\python.exe -m pytest tests/test_busqueda_modelo.py -s
Remove-Item Env:MDF_PRUEBA_MODELO         
```

## Datos

| Archivo | Para qué |
|---|---|
| `datos/demo/playlist.json` | Búsqueda exportada: 32 cortes (copia del `playlist_20261022T190150790698Z.json`). |
| `datos/demo/video_mapping.json` | Entrevistas y nombre del MP4 de cada una. Sus `video_path` apuntan a Colab y **no se usan como ruta**: solo se toma el nombre del archivo. |
| `datos/demo/temas_preparados.json` | **Capítulos** reales: 70 segmentos de las 6 entrevistas (`id`, `title`, `summary`, `start`/`end`, historias, avisos de calidad, notas). |
| `datos/demo/transcripciones/*.json` | **Transcripción** con marcas temporales, una por entrevista. Hoy solo está la de Pilar Barrientos Conde. |
| `datos/demo/historias_preparadas.json` | **Historias**: 42 relatos con sus cortes (pueden tener varios tramos discontinuos). Corpus que se vectorizó. |
| `datos/demo/indice/` | **Índice FAISS** de temas (70) e historias (42), con sus mapas fila→id y `manifest_indice.json`. |
| `datos/demo/manifest_corpus.json` | Procedencia por entrevista: modelo, versión del procesador y del prompt, fecha, archivo de origen y duración del audio. |
| `datos/demo/busqueda_referencia.json` | La búsqueda guardada completa (consulta, parámetros, candidatos, selección, descartados). Sirve de referencia para validar el buscador. |
| `datos/demo/entrevistas.json` | **Opcional.** Título, lugar y temas; y capítulos/transcripción solo si no hay otra fuente. |
| `MDF_VIDEOS_DIR` | Carpeta local con los MP4 (`Pilar Barrientos Conde.mp4`, `MariaJoseRoa.mp4`…). No se versionan. |

El portal busca en `MDF_VIDEOS_DIR` el nombre de archivo del mapa (tolerando
mayúsculas y acentos descompuestos de macOS) y, si no está, `<interview_id>.mp4`.
Para una excepción puntual: `MDF_VIDEOS_EXTRA='{"MariaJoseRoa": "otro.mp4"}'`.

## Arranque

```bash
uvicorn app.main:app --reload
# http://127.0.0.1:8000
```

Al arrancar, el registro dice qué vídeos encuentra y cuáles faltan:

```
vídeo OK      MariaJoseRoa          /ruta/MariaJoseRoa.mp4
vídeo FALTA   Carmen_Vileda_Rey     espera «Carmen Vileda Rey.mp4» (no se encuentra en la carpeta de vídeos)
```

Los datos JSON se leen al arrancar (reinicia para recargarlos). Los vídeos se
buscan en cada petición: puedes copiarlos con el portal en marcha.

Rutas útiles: `/api/videos` (qué vídeos hay), `/api/busqueda`, `/api/plan`,
`/api/entrevistas`, `/api/docs`.

*Para ejecutar el programa, pegar y ejecutar en la terminal el siguiente script:
.\.venv\Scripts\python.exe -m uvicorn app.main:app

## Prueba manual (criterio de «entrega lista»)

1. Abre `/api/videos`: las 6 entrevistas deben salir con `"disponible": true`.
2. Abre `/resultados`. Debe verse el aviso **Demostración** y «32 cortes de 6 entrevistas».
3. En el **Corte 7**, «A volta ao palillo e a sorpresa de Marina Antelo»
   (María José Roa, 17:54–19:18), pulsa **Ver corte desde 17:54**.
4. El vídeo debe arrancar en **17:54** (míralo en la barra de posición). Si el
   navegador bloquea el inicio automático, pulsa reproducir.
5. Deja que llegue a **19:18**: se detiene solo, la etiqueta pasa a «Corte terminado» y
   aparecen **Seguir viendo la entrevista completa** y **Repetir el corte**.
6. Pulsa **Seguir viendo la entrevista completa**: continúa más allá de 19:18 sin parar.
7. Pulsa **‹ Volver a resultados**: vuelves a `/resultados` situado en ese mismo corte.
8. Salto: en la entrevista, arrastra la barra del vídeo a un punto lejano. Debe responder
   de inmediato, sin descargar el archivo entero (en las herramientas de red del
   navegador, las peticiones de `/videos/...` salen como `206 Partial Content`).
9. En `/resultados` pulsa **Reproducir fragmentos**. Se encadenan los tramos, también
   al cambiar de entrevista. Abre «Ver cómo se encadenan» para ver el plan: por ejemplo,
   los cortes 7 y 8 (misma entrevista, solapados) se reproducen como un único tramo
   16:51–19:31, y el corte 1 de Carmen Vileda Rey se continúa después en 02:09 en vez
   de repetir los 01:40–02:09.
10. Vídeo ausente: renombra un MP4, recarga la entrevista. Debe aparecer «Vídeo no
    disponible» con el nombre de archivo esperado y la variable a configurar; capítulos y
    texto siguen visibles. En «Reproducir fragmentos», esos tramos se omiten con aviso.

## Comprobar que capítulos e intervenciones saltan al instante correcto

Con la entrevista de Pilar (`/entrevista/Pilar_Barrientos_Conde_02_2?depurar=1`). El
parámetro `depurar=1` muestra bajo el vídeo una línea con el instante **pedido** y la
posición **real** del vídeo tras saltar.

1. Pulsa el capítulo **«Como era a escola de palillo»** (03:34, `Pilar_Barrientos_Conde_02_2_seg05`).
   La línea de depuración debe decir `pedido 214.38 s (03:34) · posición real 214.38 s ·
   diferencia 0.00 s ✓` (se admite hasta 0,25 s) y el vídeo debe seguir sin pararse.
2. Pulsa una intervención de la transcripción, por ejemplo la de **00:23**
   («Tamén había escuela para as… Tiñamos a escuela de palillo, que era na Falanxe.»).
   Debe decir `pedido 23.28 s`, y **lo que oyes debe ser esa frase**.
3. Ese segundo paso es la comprobación que importa: el salto puede ser exacto y aun así
   la transcripción estar desplazada si el vídeo no es el mismo material que el audio
   transcrito. Si lo que oyes no coincide con el texto, no es un fallo del portal sino de
   los tiempos o del archivo de vídeo.
4. La duración se comprueba sola: si el MP4 dura más de 2 s de diferencia respecto al audio
   transcrito (7:27), aparece un aviso amarillo bajo el vídeo. El MP4 de Pilar debe durar
   unos 07:27.
5. Con el vídeo en marcha, el capítulo y la intervención actuales se resaltan; la
   transcripción se desplaza sola.
6. Pulsa el capítulo y luego, en «Cortes de esta búsqueda», un corte: el capítulo salta y
   sigue sin límite; el corte se detiene en su final.

## Pruebas automáticas

```bash
pytest                               # 92 pruebas (+3 con el modelo real, omitidas por defecto): datos reales, plan, rutas, rangos, vídeo ausente, buscador
cd tests/js && npm install && npm test   # 17 pruebas del reproductor con un <video> simulado (jsdom)
```

Las pruebas JS simulan el vídeo: comprueban la lógica (parada en `end`, seguir con la
completa, encadenado, cambio de entrevista), **no** el comportamiento de un navegador real.
Por eso existe la prueba manual de arriba.

### Pruebas del umbral de confianza

El archivo `tests/test_umbral.py` contiene 13 pruebas automatizadas que verifican:

- Normalización de valores válidos, inválidos y fuera de rango.
- Filtrado de candidatos por similitud coseno.
- Aceptación de candidatos con puntuación igual al umbral.
- Conservación del comportamiento original con el filtro desactivado.
- Separación de las búsquedas en caché según el umbral utilizado.
- Integración con la API, las plantillas HTML y los enlaces de navegación.
- Gestión de búsquedas sin resultados y del fallo del buscador en directo.

Para ejecutarlas:

```bash
python -m pytest tests/test_umbral.py -v
```

Las pruebas utilizan documentos del corpus y puntuaciones simuladas, por lo
que no requieren descargar BGE-M3 ni realizar consultas a servicios externos.

## Cómo funciona lo que pedía la fase

**Resultados → Entrevista.** Cada corte enlaza a `/entrevista/<interview_id>?clip=<clip_id>`.
El servidor busca el corte en la búsqueda cargada y fija `start`/`end`; así no se
manipulan tiempos en la URL. También acepta `?t=30&fin=45`. El parámetro `volver` solo
admite `/`, `/resultados` y `/catalogo` (con consulta y ancla); cualquier otro valor
cae en `/resultados`.

**Corte frente a entrevista completa.** El corte se detiene en `end` (comprobación cada
40 ms, error máximo de decenas de milisegundos). Al terminar, el portal lo dice y ofrece
seguir con la completa o repetir. Pulsar *play* en los controles nativos al final del
corte equivale a seguir con la completa; saltar fuera del corte con la barra también
lo deja en completa, avisando.

**Reproducir fragmentos.** Un único `<video>` cambia de fuente (así el navegador permite
reanudar al pasar de una entrevista a otra tras la primera pulsación). El plan lo calcula
`app/reproduccion.py`:

1. Cortes **consecutivos** de la misma entrevista que se solapan (o se tocan, ≤ 0,25 s) se
   unen en un tramo continuo y cronológico: no se salta hacia atrás.
2. A cada tramo se le **resta lo ya reproducido** de esa entrevista, aunque proceda de
   cortes no consecutivos. Los restos de menos de 0,5 s se descartan.

Con la lista real: 32 cortes → 30 tramos, de 30 min 52 s a 27 min 03 s (3 min 49 s evitados).
Una prueba comprueba que ningún instante queda sin cubrir ni se repite.

**Vídeo y saltos.** `/videos/<interview_id>` usa `FileResponse` de Starlette: responde
`Accept-Ranges: bytes` y `206`. El identificador se busca en el catálogo; nunca se
construye una ruta con texto de la URL. Tras cargar el metadato, el reproductor
comprueba que el navegador puede saltar y, si no, muestra un aviso. Consejo: los MP4 con
el índice (`moov`) al principio empiezan antes; se consigue con
`ffmpeg -i entrada.mp4 -c copy -movflags +faststart salida.mp4`.

## Buscador en directo

Por defecto (`MDF_EMBEDDINGS=openrouter`) las consultas se vectorizan con `baai/bge-m3` por la API
de OpenRouter: no hay que cargar el modelo (2,5-3 GB) en el servidor, pero hace falta
`MDF_OPENROUTER_CLAVE` en `.env` (la clave del servidor; el buscador es público, así que no es la
de cada usuario; nunca en git ni en logs). **Ojo con la privacidad:** `baai/bge-m3` no se sirve por la
ruta UE de OpenRouter, así que los textos de las consultas y de los capítulos subidos salen de la UE
(decisión de Agus del 06/12). La segmentación en capítulos sigue por la ruta UE.

Con `MDF_EMBEDDINGS=local` se usa el modelo en esta máquina: `pip install -e ".[busqueda]"`, reiniciar
uvicorn, y la **primera consulta descarga BAAI/bge-m3 (~2 GB, una sola vez) y tarda en cargarlo**.
Para que cargue al arrancar: `MDF_BUSCADOR_PRECARGA=true`. Estado: `/api/buscador`.

**Índice de la demo e índice de las subidas.** El índice de la demo (`datos/demo/indice`) no cambia
y se sigue verificando con SHA-256. Cada entrevista subida añade sus vectores a la base de datos
(`vectores`) y se reconstruye el índice de su cuenta, `datos/subidas/indice/u<cuenta>/`
(`temas.faiss`, `historias.faiss` y sus mapas). El buscador consulta el índice de la demo y el de la
cuenta con sesión, y junta los candidatos por puntuación; si el de la cuenta falta, está vacío o no
cuadra con sus documentos, busca solo en la demo (con un aviso en el log).

**Aislamiento entre cuentas.** La demo es pública y compartida. Lo subido solo lo ve su cuenta, en
catálogo, fichas, resultados, vídeos y `/api/*`; la caché de búsqueda distingue la cuenta. El nombre
visible es solo eso: el identificador interno es `u<cuenta>_<nombre>`, así que dos cuentas pueden usar
el mismo nombre. «Borrar» en el panel (`POST /panel/subidas/<id>/borrar`) quita la fila, los vectores,
los ficheros, las entradas de los JSON, el índice de la cuenta y la caché; es idempotente y la cola no
regenera lo borrado.

**Migración de subidas anteriores.** Al arrancar, el portal renombra las subidas con identificador
antiguo (sin `u<cuenta>_`) conservando su cuenta: base de datos (subida, capítulos, historias,
vectores), JSON y ficheros derivados; quita el índice compartido de `datos/subidas/indice/` y
reconstruye el de cada cuenta. Es idempotente. Para hacerlo sin arrancar:
`.venv/bin/python scripts/migrar_subidas.py`.

**Comprobarlo con la clave real** (la hace Agus al desplegar). 1) Con `MDF_OPENROUTER_CLAVE` puesta y
`MDF_EMBEDDINGS=openrouter`, arranca el portal y lanza la consulta de `datos/demo/busqueda_referencia.json`:

```bash
curl -s --get --data-urlencode "q=Que lembran as mulleres das palilladas e das xuntanzas pola noite?" \
  http://127.0.0.1:8000/api/buscar | python -m json.tool | head -40
```

2) Compara los primeros resultados con los de la demo (`candidatos` de `busqueda_referencia.json`: el
primer tema es `Carmen_Vileda_Rey_seg06`). Deben coincidir los primeros y las puntuaciones deben ser
casi iguales (el modelo es el mismo; pequeñas diferencias de coma flotante). Si no salen, mira el log.

**Qué hace una consulta** (adaptación fiel del cuaderno `08_recuperacion_audiovisual`):

1. BGE-M3 codifica el texto, en gallego o castellano y sin traducir; el vector se normaliza.
2. Se consultan por separado el índice de **temas** y el de **historias**: hasta 15
   candidatos de cada uno. Si se activa el umbral de confianza, se descartan los
   candidatos cuya similitud coseno sea inferior al valor seleccionado, antes
   de la ordenación y selección de fragmentos.
3. Se intercalan las posiciones (primero la historia en caso de empate). Se omite todo
   candidato cubierto en un 60 % o más por lo ya incluido de la misma entrevista. Se prefieren
   como mucho **dos fragmentos por persona** al principio; los demás **no se descartan**, pasan
   al final de la lista.
4. Resultados, «Reproducir fragmentos» y Entrevista funcionan igual que con la búsqueda guardada.

**Opciones.** *Buscar en*: temas e historias, solo temas o solo historias. *Palabras que deben
aparecer literalmente*: filtran por texto exacto (sin distinguir mayúsculas ni acentos) en
título, resumen y transcripción, examinando **todo** el índice. Restringen la búsqueda por
significado; no la sustituyen.

**Umbral de confianza.** Filtro opcional de similitud coseno configurable desde
el Explorador, la página de Resultados y la API mediante el parámetro `umbral`.

- Rango de valores: de 0 a 1.
- Incrementos en la interfaz: 0,05.
- Valor por defecto: 0 (filtro desactivado; conserva el comportamiento original).
- Los candidatos con similitud inferior al umbral se descartan antes de la
  selección de fragmentos y la generación de la playlist.
- Los candidatos cuya similitud sea igual al umbral se aceptan.
- El umbral es independiente de la tolerancia semántica (`tol`) y se aplica
  también cuando se utilizan restricciones de coincidencia literal.
- La caché distingue las consultas realizadas con diferentes umbrales.
- El valor seleccionado se conserva durante la navegación entre resultados
  y entrevistas.
- Si el buscador en directo no está disponible y el umbral está activo,
  no se muestran resultados de demostración que no hayan pasado el filtro.

Ejemplo de consulta mediante la API:

`/api/buscar?q=falange&tol=1&umbral=0.45`

**Lo que no hace, a propósito.** No hay LLM ni reranker. El umbral representa
una puntuación mínima de similitud coseno, no una probabilidad de acierto.
Los resultados no garantizan pertinencia y no encontrar nada no demuestra
que nadie hable del asunto. La validación formal de la recuperación sigue
pendiente (`formal_retrieval_evaluation: pending` en el manifiesto del índice).

**Seguridad de los datos.** Al cargar, el buscador verifica con SHA-256 que el corpus y el
índice son exactamente los del manifiesto: no se mezclan embeddings con un corpus distinto. Si
cambias `temas_preparados.json` o `historias_preparadas.json`, hay que regenerar el índice
(cuaderno 07) y el buscador se desactiva con un mensaje claro hasta entonces. Se tolera que Git
convierta los saltos de línea a CRLF en Windows; `.gitattributes` evita además que lo haga.

**Probarlo con el modelo real** (la prueba de aceptación): repite la consulta de la búsqueda
guardada y exige los mismos registros, el mismo orden y las mismas puntuaciones (tolerancia
0,0005, por diferencias de CPU frente a GPU):

```bash
MDF_PRUEBA_MODELO=1 pytest tests/test_busqueda_modelo.py -s     # PowerShell: $env:MDF_PRUEBA_MODELO=1
```

Una prueba manual: en `/resultados` escribe «Que lembran as mulleres das palilladas e das
xuntanzas pola noite?». Deben salir los mismos 32 cortes que en la demostración, y
«Cómo se ha construido esta lista» debe decir «15 temas y 15 historias» y 6 omitidos.

**Validación funcional del umbral de confianza (15/12/2026).**

Se realizó una prueba de recuperación en local con BGE-M3 (`BAAI/bge-m3`),
FAISS y el corpus de demostración de seis entrevistas, manteniendo constante
la consulta «falange» y la tolerancia semántica en 1,0.

| Umbral | Cortes recuperados | Entrevistas |
|---:|---:|---:|
| 0,00 | 28 | 6 |
| 0,45 | 3 | 3 |
| 0,50 | 0 | 0 |
| 0,90 | 0 | 0 |

La prueba confirma que el filtro restringe la recuperación y permite devolver
cero resultados cuando ningún candidato alcanza el umbral establecido.

Estos resultados constituyen una validación funcional, no una evaluación formal
de la pertinencia de los fragmentos. La determinación de un umbral óptimo
mediante métricas de precisión, recall y F1 queda pendiente.

## Capítulos y transcripción reales

**Capítulos** (`temas_preparados.json`). Una lista de segmentos con `id` (el mismo
`record_id` que usa la búsqueda guardada: los 11 cortes de tipo «tema» tienen los mismos
tiempos), `interview_id`, `title`, `summary`, `start`/`end`, `story_ids`,
`quality_flags` y `transcription_notes`. Se muestran con su resumen (en el capítulo activo)
y los tramos de «transcripción casi ininteligible» quedan marcados como poco fiables.
No se usan `from_sentence`/`to_sentence`: no se pueden reproducir desde la transcripción
cargada (otra segmentación en frases), así que todo se apoya en los tiempos, que sí
coinciden con las palabras (comprobado en `tests/test_datos_reales.py`).

**Transcripción** (`datos/demo/transcripciones/`). Admite dos formatos:

1. *Palabra a palabra* (el de `Pilar_Barrientos_Conde_transcripcion_corregida.json`):
   `words` con `text`, `start`, `end`, `type` (`word`/`spacing`/`audio_event`) y, si hay,
   `speaker_id`; más `transcription_id`, `language_code`, `language_probability` y
   `audio_duration_secs`. No trae hablantes ni frases, así que las intervenciones se forman
   aquí: terminan en `.` `?` `!` (no en «...», que ahí marca una duda), tras 2 s de pausa o
   al cambiar de hablante. Los eventos como `[ríe]` se quedan dentro de su frase; los
   que están solos (`[música de fondo]`) son su propia fila. Las pausas de 3 s o más se
   marcan con una línea. Pulsar una intervención salta al `start` real de su primera palabra.
2. *Por turnos* (el de la guía técnica): una lista, o un objeto con `turns`/`turnos`/
   `segments`/`transcripcion`, de `{start, end, speaker, text}`.

En todo lo que lleve tiempos (capítulos, turnos, palabras, cortes) se admiten
`start_time`/`end_time` como alternativa a `start`/`end`.

**Nombre del archivo.** Se busca `<interview_id>.json`, `<interview_id>_transcripcion_corregida.json`
y, si no, un archivo cuyo nombre sea un prefijo del identificador (por eso
`Pilar_Barrientos_Conde_transcripcion_corregida.json` sirve para `Pilar_Barrientos_Conde_02_2`),
siempre que haya uno solo. Si hay varios, no se usa ninguno y se avisa en el registro.
Excepciones: `MDF_TRANSCRIPCIONES_EXTRA='{"MariaJoseRoa": "roa.json"}'`.

**Procedencia.** «Contexto y uso» muestra lo que traen los archivos: del manifiesto del corpus,
el modelo (`claude-opus-5-5`), la versión del procesador, la del prompt, la fecha y el archivo de
origen; de la transcripción, su identificador, el idioma detectado y su probabilidad; y las
notas de transcripción (p. ej. «Muxía aparece transcrito ás veces como “Musía”»). La duración
del audio de **las seis** entrevistas sale del manifiesto y alimenta el aviso si un vídeo no coincide.

Si falta la transcripción de una entrevista, su pantalla muestra los capítulos y usa el
texto de los cortes de la búsqueda, rotulado como «no es la entrevista entera».

## Formato opcional de `entrevistas.json`

Fuente de último recurso para título, lugar, temas y, solo si no hay capítulos ni
transcripción reales, para estos. Todo salvo `interview_id` es opcional; tiempos en
segundos. Un archivo ausente o con otro formato se ignora con un aviso en el registro.

```json
{"entrevistas": [{
  "interview_id": "Carmen_Vileda_Rey",
  "speaker": "Carmen Vileda Rey", "title": "…", "lugar": "…", "temas": ["…"], "duration": 839.0,
  "capitulos": [{"title": "…", "start": 0.0, "end": 95.2}],
  "transcripcion": [{"start": 3.1, "end": 9.8, "text": "…", "speaker": "…"}]
}]}
```

Con `lugar` y `temas` aparecen los filtros de Catálogo y las entradas por tema de Inicio.
Sin ellos no se muestra nada inventado.

## Subidas: cola de proceso

Al subir un vídeo desde el panel, un hilo extrae el audio y lo transcribe con
ElevenLabs Scribe (`scribe_v2`); la entrevista se ve en cuanto hay transcripción.
Para probarlo en local sin gastar créditos: `MDF_TRANSCRIPTOR=falso` (devuelve siempre
`tests/datos/segmentacion/scribe_pilar.json`; solo para la demo local) y los capítulos
salen de la anotación de ejemplo `tests/datos/segmentacion/Pilar_Barrientos_Conde_02_2.json`, sin llamar a OpenRouter.
Con la transcripción en disco, un modelo de OpenRouter (UE, sin retención de datos;
`MDF_MODELO_SEGMENTACION`) divide la entrevista en capítulos e historias en gallego.
Después se vectorizan los capítulos e historias con BGE-M3 (`baai/bge-m3` por OpenRouter, **fuera de
la UE**: decisión de Agus del 06/12; `MDF_URL_EMBEDDINGS`, `MDF_MODELO_EMBEDDINGS`), con la clave de
OpenRouter del usuario, y se reconstruye el índice FAISS de las subidas (se paga una sola vez por
entrevista). Con `MDF_TRANSCRIPTOR=falso` los vectores son falsos y deterministas (derivados del hash del texto).

## Subir entrevistas

Desde `/panel` se sube un vídeo de una entrevista; el portal extrae el audio, lo transcribe
y lo divide en capítulos e historias, que se vectorizan e indexan: **las entrevistas subidas
también salen en el buscador** (junto a las de la demo, que no cambia).

### Requisitos

- **ffmpeg** instalado y en el `PATH` (`ffmpeg -version`).
- Variables en `.env` (ver `.env.example`):
  - `MDF_SECRETO`: una frase larga. Cifra las claves guardadas y firma la sesión; sin ella el
    panel está apagado («El panel no está configurado») y, si se cambia, las claves guardadas dejan de valer.
  - `MDF_SUBIDAS_DIR`: carpeta de vídeos y datos generados (por defecto `datos/subidas`). Necesita
    al menos 5 GB libres para aceptar una subida. Nada de esto se escribe en `datos/demo`.
  - `MDF_MODELO_SEGMENTACION`: modelo de OpenRouter para los capítulos (por defecto `anthropic/claude-sonnet-5.5`).
  - `MDF_COOKIE_SEGURA`: `true` detrás de https (cookie de sesión «Secure»); `false` (por defecto) en local con http.
- Formatos `.mp4`, `.mov` o `.mkv`, como mucho 2 GB. Algunos MKV y MOV pueden no reproducirse en
  Safari o Firefox; MP4 (H.264/AAC) es la opción segura.
- Las subidas solo se procesan (y se retoman al reiniciar) con `MDF_COLA_AUTOMATICA=true` (el valor
  por defecto); con `false` se quedan en «Subido, en cola».

### Crear una cuenta

Necesita un terminal interactivo (pide la contraseña dos veces):

```bash
.venv/bin/python -m app.usuarios crear nombre@ejemplo.org
```
```powershell
.\.venv\Scripts\python.exe -m app.usuarios crear nombre@ejemplo.org
```

### Guardar las claves y subir

1. Entra en `/panel/entrar` con el email y la contraseña.
2. En `/panel/claves` guarda tu clave de **ElevenLabs** y la de **OpenRouter** (se guardan cifradas;
   después solo se ven como `…` y los 4 últimos caracteres). Sin ellas el panel no deja subir.
3. En `/panel` escribe el nombre de la persona, elige el idioma (gallego o castellano) y el vídeo.
4. La página se actualiza sola mientras se procesa.

### Estados de una subida

| Se ve | Qué pasa |
|---|---|
| Subido, en cola | El vídeo está guardado y espera turno. |
| Extrayendo el audio y transcribiendo | ffmpeg saca el audio y ElevenLabs Scribe lo transcribe. |
| Transcrito, categorizando | ElevenLabs Scribe ya devolvió el texto; OpenRouter está creando los capítulos. |
| Listo | Hay transcripción, capítulos e historias; la entrevista aparece en el catálogo. |
| Error | Algo falló; el motivo se ve en la fila (p. ej. «La clave de ElevenLabs no es válida»). |

**Reintentar:** en una subida con error, el botón «Reintentar» la retoma donde se quedó (no
vuelve a pagar la transcripción si ya está guardada). Si el servidor se reinicia, las subidas
pendientes se retoman solas.

### Probar sin gastar

Con `MDF_TRANSCRIPTOR=falso` no se llama a ElevenLabs ni a OpenRouter: se usan una
transcripción y unos capítulos de ejemplo (`tests/datos/segmentacion/`). Solo para la demo local.

```bash
MDF_SECRETO="una frase larga" MDF_TRANSCRIPTOR=falso uvicorn app.main:app
```
```powershell
$env:MDF_SECRETO = "una frase larga"; $env:MDF_TRANSCRIPTOR = "falso"
.\.venv\Scripts\python.exe -m uvicorn app.main:app
```

### Base de datos

Además de los JSON (que leen el catálogo y el reproductor), cada subida deja una copia
consultable en `subidas.db`, dentro de `MDF_SUBIDAS_DIR`. Se escribe en el mismo paso que los JSON
y las tablas se crean solas al abrir una base ya existente.

| Tabla | Qué guarda |
|---|---|
| `usuarios` | Cuentas, contraseña con hash y claves cifradas. |
| `subidas` | Una fila por vídeo: persona, idioma, estado, error y `miniatura` (nombre del fichero en `subidas/miniaturas/`, o vacío). |
| `transcripciones` | Una por subida: idioma, duración, texto completo y la respuesta de Scribe tal cual (`scribe`). |
| `frases` | La transcripción dividida en frases con su inicio y fin en segundos. |
| `capitulos` | Los capítulos: título, resumen, tiempos, texto y el registro entero (`datos`, JSON). |
| `historias` | Las historias: título, resumen y el registro entero (`datos`, JSON). |

```bash
sqlite3 datos/subidas/subidas.db \
  "select s.persona, f.inicio, f.texto from frases f join subidas s on s.id = f.subida_id
   where f.texto like '%palillo%' order by f.subida_id, f.n;"
```

La columna `subidas.miniatura` se añade sola (`ALTER TABLE`) al abrir una base antigua; las
subidas previas quedan sin miniatura y muestran las iniciales.

### Mejoras de interfaz

- **Registro web:** `MDF_REGISTRO_WEB` vale `true` por defecto; pon `false` para cerrarlo.
- **Miniaturas:** se puede elegir al subir el vídeo (campo opcional «Miniatura») o después en
  `/panel/subidas/{id}/miniatura`: subir una imagen (JPEG, PNG o WebP, con vista previa local),
  capturar un fotograma del vídeo (requiere ffmpeg; primero se previsualiza y luego se confirma con
  «Usar este fotograma»), reemplazarla o borrarla. Sin miniatura, las tarjetas muestran las iniciales. Se sirven por `/miniaturas/{id}` solo al propietario; nunca se exponen
  rutas locales.
- **Orden y búsqueda:** Vídeos ordena A-Z por defecto («Ordenar»: A-Z o más recientes); Subidas
  añade «Buscar por nombre» y «Ordenar».
- **Tolerancia semántica:** control 0–1 (parámetro `tol`); 0 exige coincidencia literal y 1 admite
  resultados solo por significado.
- **Umbral de confianza:** control 0–1 (parámetro `umbral`) con incrementos de 0,05.
  Permite establecer la similitud coseno mínima exigida a los candidatos recuperados.
  El valor 0 desactiva el filtro. Ambos deslizadores se muestran agrupados bajo el
  cuadro de búsqueda, en dos columnas en pantallas amplias y en una columna en
  pantallas pequeñas. El nuevo control y sus avisos están disponibles en castellano,
  gallego e inglés.
- **Sugerencias de búsquedas:** al menos tres por proyecto, calculadas a partir de los capítulos,
  guardadas en caché y recalculadas al cambiar el contenido indexado (procesar, borrar, mover,
  copiar y cualquier reconstrucción del índice, también la de la migración). Al pulsarlas rellenan el buscador.
- **Recopilación:** tras buscar se muestra una portada («Fragmentos de vídeos hablando sobre…»,
  nº de fragmentos —cada corte cuenta aunque varios se reproduzcan seguidos en un mismo tramo—,
  nº de vídeos y duración total) y se reproduce la secuencia sola; se puede
  minimizar y restaurar sin cortar el vídeo. Si el navegador bloquea la reproducción automática,
  aparece un botón «Reproducir».
- **Compartir:** al invitar se elige el rol *editor* o *espectador*.

### Formato de la petición a ElevenLabs

La petición a Scribe (modelo `scribe_v2`, tiempos por palabra, `language_code` `glg` o `spa`) se
escribió **a partir de la especificación, sin probarla contra la API real**. Hay que confirmarla en
la primera prueba real (ver abajo) y corregirla si ElevenLabs responde otra cosa.

### Despliegue en el servidor

La subida va por trozos de `MDF_TROZO_BYTES` (64 MB por defecto): el navegador parte el vídeo y el
servidor lo junta, así que cada petición queda por debajo del límite de 100 MB que Cloudflare impone
a los cuerpos de petición (túnel o proxy). Los trozos a medias se guardan en `videos/.trozos/` y se
borran a las 24 h. El formulario sin JavaScript sigue usando `/panel/subir`, solo válido para vídeos
pequeños.

Plantilla: `despliegue/mar-de-fondo.service`. Pasos para quien despliega (no los hace el código):

- [ ] Instalar ffmpeg y el entorno (`python -m venv .venv` + `pip install -e .`) en el servidor.
- [ ] Crear el fichero de entorno fuera del repo con `MDF_SECRETO`, `MDF_SUBIDAS_DIR` (disco con
      espacio, fuera del repo), `MDF_VIDEOS_DIR` y `MDF_COOKIE_SEGURA=true`.
- [ ] Crear `<MDF_SUBIDAS_DIR>/tmp` (la plantilla ya lo hace con `ExecStartPre`) y poner `Environment=TMPDIR=` apuntando ahí en la unidad
      (Starlette guarda las subidas de hasta 2 GB en el directorio temporal del sistema; si es
      un disco pequeño, la subida falla).
- [ ] Copiar y adaptar la unidad de systemd; `systemctl daemon-reload && systemctl enable --now mar-de-fondo`.
      Debe ir con **un solo worker** (la cola vive en el proceso).
- [ ] Publicar tras el proxy o el túnel (https), apuntando a `127.0.0.1:8090`, **limitando el
      cuerpo de la petición a algo más de 2 GB**; en nginx: `client_max_body_size 2100m;`. Si el
      proxy admite menos, las subidas grandes se cortan sin mensaje claro. Comprobar que no tiene
      un tiempo de espera corto para subidas largas.
- [ ] Crear la cuenta: `python -m app.usuarios crear <email>` (en una terminal real, no por un script).
- [ ] Entrar en `/panel` y guardar las claves (ElevenLabs con saldo; OpenRouter con límite de gasto
      y región UE).
- [ ] Hecho cuando la URL responde y `/panel` pide iniciar sesión.

### Primera prueba real

- [ ] Subir una entrevista **corta** de verdad.
- [ ] Anotar el tiempo total (por estado) y el coste en ElevenLabs y en OpenRouter.
- [ ] Confirmar que ElevenLabs acepta la petición (ver «Formato de la petición a ElevenLabs»).
- [ ] Revisar los títulos y los resúmenes de los capítulos (en gallego, aunque la entrevista sea en castellano).

## Pendiente o fuera de esta fase

Respuesta con citas por LLM («lectura asistida», segunda fase) · filtros de Resultados por
tema y lugar (no hay esos datos en la lista) · Historias · interfaz en gallego ·
subtítulos · créditos y condiciones de uso por material · área privada.


## Probar el programa localmente (sin gastos de IA)
1) Activar el entorno virtual del programa, ejecutar en terminal este script: 
py -3.11 -m venv .venv
2) Y luego este:
.\.venv\Scripts\Activate.ps1
3) Actualizar pip:
python -m pip install --upgrade pip
4) Y dependencias de desarrollo:
python -m pip install -e ".[dev]"
5) Copiar archivos de ejemplo:
Copy-Item .env.example .env
6) Añadir líneas de código a .env:
MDF_VIDEOS_DIR=videos
MDF_SUBIDAS_DIR=datos/prueba-subidas
MDF_SECRETO=pon-aqui-una-frase-larga-y-privada
MDF_COOKIE_SEGURA=false
MDF_COLA_AUTOMATICA=false
MDF_TRANSCRIPTOR=falso
7) Arrancar el servidor y abrir la web:
python -m uvicorn app.main:app --reload
8) Abrir el navegador en http://127.0.0.1:8000/
9) Para probar funciones de acceso a cuenta, primero tienes que crear una cuenta local, ejecuta el script:
python crear_cuenta_local.py              *Antes en este mismo archivo puedes escribir el correo o correos de cuenta(s) que quieres registrar
