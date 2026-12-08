# Spec: subir y categorizar entrevistas

Fecha: 06/12/2026. Estado: propuesta de Agus, pendiente del visto bueno de Chris y Pablo. Revisada el 06/12 (carpeta de subidas aparte, capítulos en gallego, Sonnet 5.5).

## Problema

Para meter una entrevista en el portal hoy hay que pasar a mano por los cuadernos de Jupyter (audio, Scribe, segmentación, ficheros JSON). La guía del mentor pide que para el 9/12 un vídeo subido desde el panel se transcriba solo. El intento de la fase 10 (ChatGPT) no funciona de punta a punta y es demasiado grande para un prototipo.

## Qué se resuelve

Una persona del equipo sube el vídeo de una entrevista desde el portal y, al cabo de unos minutos, la entrevista aparece en el Catálogo y en su página de Entrevista con la transcripción y los capítulos (temas e historias), sin tocar cuadernos ni ficheros.

## Historias de usuario

1. Como usuario con cuenta, guardo mis claves de ElevenLabs y OpenRouter, para que el gasto de mis vídeos vaya a mi cuenta.
2. Como usuario con cuenta, subo un MP4 con el nombre de la persona entrevistada y el idioma, para no tener que pasar por los cuadernos.
3. Como miembro del equipo, veo en qué paso va cada vídeo (subido, audio, transcrito, categorizado, error) y por qué falló si falla.
4. Como visitante del portal, abro la entrevista nueva y navego por su transcripción y sus capítulos como en las que ya hay.
5. Como responsable del gasto, sé que un vídeo no se transcribe ni se categoriza dos veces por error.

## Fuera de alcance

- Añadir las entrevistas nuevas al buscador (BGE-M3 + FAISS). El buscador sigue con el índice actual.
- Separar el Catálogo por entidad: todas las entrevistas salen en el mismo Catálogo.
- Registro abierto: las cuentas las crea Agus.
- PostgreSQL (se deja para después si da tiempo), Docker en los portátiles, Celery o Redis.
- Editar a mano los capítulos desde el portal.
- El código de las fases 1 a 10 de ChatGPT.

## Decisiones

- **Formato de salida y carpeta de subidas:** todo lo que genera una subida va a `MDF_SUBIDAS_DIR` (por defecto `datos/subidas`, fuera de git), nunca a `datos/demo`: el buscador comprueba el sha256 de `temas_preparados.json` e `historias_preparadas.json` y se apagaría si cambian. Dentro: `subidas.db`, `videos/<interview_id>.<ext>`, `audio/`, `transcripciones/<interview_id>.json` (respuesta de Scribe palabra a palabra), `segmentacion/`, y `video_mapping.json`, `temas.json`, `historias.json` y `manifest_corpus.json` con el mismo formato que los de la demo. El catálogo lee la demo y, además, esta carpeta. Las escrituras se hacen con un fichero temporal y un renombrado, para no dejar un JSON a medias.
- **Estado:** SQLite (`<MDF_SUBIDAS_DIR>/subidas.db`), tabla `subidas` con `id`, `interview_id`, `persona`, `idioma`, `estado`, `error`, `creado` y `actualizado`. Estados: `subido` → `audio` → `transcrito` → `categorizado`; cualquiera puede pasar a `error`.
- **Trabajo de fondo:** una cola dentro del propio proceso de FastAPI, que procesa un vídeo cada vez. Al arrancar retoma las subidas que no están en `categorizado` ni en `error`, empezando por el último paso terminado.
- **Pagar una sola vez:** si la transcripción de un `interview_id` ya existe en disco, no se llama a Scribe. Si la anotación del modelo de ese `interview_id` ya está en `segmentacion/`, no se llama al modelo.
- **Cuentas y claves por usuario:** tabla `usuarios` (`email`, contraseña con hash, `clave_elevenlabs` y `clave_openrouter` cifradas con `MDF_SECRETO`). Las cuentas se crean con un comando (`python -m app.usuarios crear <email>`). Cada usuario guarda sus claves en «Mis claves» del panel; después nunca se enseñan enteras (solo los 4 últimos caracteres). Una subida usa las claves de quien la sube; sin claves, no deja subir. La tabla `subidas` guarda el `usuario_id`.
- **Transcripción:** ElevenLabs Scribe v2, con el tiempo de cada palabra, `language_code` según el idioma elegido (`glg` o `spa`), con la clave de quien sube (la primera cuenta es la de Agus, con 5 €).
- **Categorización:** el paquete de segmentación de Agus del 05/12 (frases → segmentar → resolver tiempos), cambiado para llamar a OpenRouter (API compatible con OpenAI), región UE y sin retención. Modelo en `MDF_MODELO_SEGMENTACION`, por defecto `anthropic/claude-sonnet-5.5`. Los títulos y resúmenes salen siempre en gallego, aunque la entrevista esté en castellano (mismo prompt para todas). Con la clave de OpenRouter de quien sube (la de Agus, con un límite de 10 $). La respuesta del modelo se valida; si no es válida, se reintenta una vez y luego pasa a `error`.
- **Identificador:** `interview_id` se saca del nombre de la persona (sin tildes, con guiones bajos). Si ya existe, se rechaza la subida.
- **Panel:** `/panel`, con inicio de sesión por email y contraseña (cookie de sesión firmada). Cada usuario ve sus subidas. HTML, CSS y JS sin librerías, con el mismo estilo del portal. La lista se refresca cada 5 s.
- **Límites:** solo MP4, MOV o MKV, como mucho 2 GB. Antes de guardar, se comprueba que queden al menos 5 GB libres en el disco.
- **Recarga:** al terminar una subida, la app vuelve a cargar el catálogo sin reiniciarse.
- **Despliegue:** anceu-vps, servicio systemd con uvicorn y una URL pública. Los vídeos y los datos van fuera del repo, en el VPS.

## Pruebas

- Pruebas automáticas con pytest. ElevenLabs y OpenRouter se simulan con respuestas grabadas; los vídeos de prueba se generan con ffmpeg (unos segundos de vídeo negro con tono, y otro sin audio).
- Una prueba real a mano con una entrevista corta (tiempo y coste medidos), antes de subir las 5 que faltan.

## Datos personales

Son entrevistas a personas reales: OpenRouter solo en la UE y sin retención, el panel con cuenta, las claves de API cifradas, los vídeos y transcripciones fuera de git y las claves en `.env`.
