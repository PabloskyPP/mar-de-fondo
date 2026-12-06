# Tickets: subir y categorizar

Spec: `docs/superpowers/specs/2026-12-06-subir-y-categorizar-design.md`. Cada ticket es un corte vertical que se puede probar entero. AFK: lo hace un agente solo. HITL: necesita a una persona.

## T1. Subir un vídeo y verlo en el panel (AFK)

Bloqueado por: nada.

- Tabla `subidas` en SQLite y su módulo (`app/subidas.py`).
- Tabla `usuarios`, comando `python -m app.usuarios crear <email>`, inicio y cierre de sesión.
- «Mis claves»: guardar las claves de ElevenLabs y OpenRouter, cifradas con `MDF_SECRETO`; solo se enseñan los 4 últimos caracteres.
- `/panel` con sesión: formulario (vídeo, persona, idioma) y lista de las subidas del usuario con su estado.
- `POST /panel/subir`: guarda el vídeo en `MDF_VIDEOS_DIR` y crea la subida en `subido`.

Hecho cuando:
- [ ] Un vídeo de 3 s generado con ffmpeg sube y aparece en la lista como «subido».
- [ ] Las claves no se guardan en claro en la base (prueba que lee el fichero SQLite) y no salen enteras en ninguna página.
- [ ] Se rechaza: sin sesión, usuario sin claves guardadas, fichero que no es vídeo, más de 2 GB, persona repetida, disco con menos de 5 GB libres.
- [ ] Pruebas nuevas y las de antes, en verde (61 pasan y 4 se saltan sin las dependencias del buscador).

## T2. Transcribir solo y ver la transcripción (AFK) — hito del 9/12

Bloqueado por: T1.

- Cola de fondo dentro de la app (un vídeo cada vez).
- Audio con ffmpeg (WAV mono de 16 kHz) → Scribe v2 con la clave de quien subió → `transcripciones/<id>.json` y la entrevista en `video_mapping.json`.
- Recarga del catálogo al terminar.

Hecho cuando:
- [ ] Con Scribe simulado, la subida pasa por `audio` y `transcrito`, y `/entrevista/<id>` enseña la transcripción con las intervenciones clicables.
- [ ] Un vídeo sin audio acaba en `error` con un motivo que se entiende.
- [ ] Si la transcripción ya existe, no se vuelve a llamar a Scribe.

## T3. Categorizar y ver los capítulos (AFK)

Bloqueado por: T2. El paquete de segmentación del 05/12 se copia al repo en el plan (prompt y esquema).

- Pasar el paquete a `app/proceso/categorizar.py` con llamadas a OpenRouter con la clave de quien subió (UE, sin retención; modelo en `MDF_MODELO_SEGMENTACION`).
- Añadir temas, historias y procedencia a los JSON de `MDF_SUBIDAS_DIR`, escribiendo con temporal y renombrado.

Hecho cuando:
- [ ] Con el modelo simulado, la subida llega a `categorizado` y `/entrevista/<id>` enseña los capítulos con su inicio y fin.
- [ ] Una respuesta no válida se reintenta una vez y luego da `error`.
- [ ] Las entrevistas que ya había no cambian (la prueba de datos reales sigue en verde).

## T4. Reinicios y errores (AFK)

Bloqueado por: T3.

Hecho cuando:
- [ ] Si la app se reinicia a mitad, la subida sigue desde el último paso hecho, sin volver a pagar.
- [ ] El panel enseña el motivo del error y un botón para reintentar desde el paso que falló.

## T5. Desplegar en anceu-vps (HITL: Agus)

Bloqueado por: T2 (se puede desplegar antes de T3 para el 9/12).

- Servicio systemd con uvicorn, `.env` con `MDF_SECRETO`, carpetas de vídeos y datos fuera del repo, URL pública.

Hecho cuando:
- [ ] El portal responde en la URL y el panel pide iniciar sesión.
- [ ] Agus crea su cuenta y guarda sus claves de ElevenLabs (5 €) y OpenRouter (límite de 10 $, UE). Crea cuentas para Chris y Pablo si las quieren.

## T6. Prueba real con una entrevista corta (HITL: Agus y Chris)

Bloqueado por: T3 y T5.

Hecho cuando:
- [ ] Una entrevista corta de verdad llega a `categorizado` en el VPS.
- [ ] Apuntados el tiempo total y el coste en ElevenLabs y OpenRouter.
- [ ] Chris revisa los títulos y resúmenes de los capítulos.

## T7. README para el equipo (AFK)

Bloqueado por: T5.

Hecho cuando:
- [ ] El README explica cómo arrancarlo en local sin Docker (`.env`, ffmpeg, dependencias) y cómo subir un vídeo en el VPS.
