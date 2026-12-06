# Paquete de segmentación de entrevistas (memoria oral, gallego)

Para Chris. Convierte las transcripciones crudas de ElevenLabs Scribe en tramos temáticos, historias y entidades
con tiempos, usando la API de Anthropic para el paso del LLM.

> **Aviso importante.** La v1 de las 6 entrevistas (`output_claude/`) **se hizo a mano en una conversación con Claude Opus 5.5**
> (`prompt_version: segmentacion-manual-v2-gl`); no se guardó el prompt. Este paquete **reconstruye** ese prompt
> (`prompts/segmentacion_gl.md`, `prompt_version: segmentacion-api-v1-gl`) y lo automatiza con la API. No se ha probado contra la API
> todavía: los resultados serán parecidos, no idénticos, a los de la v1. Revisa a ojo las primeras entrevistas.

## Los 3 pasos

| Paso | Script | Qué hace |
|---|---|---|
| 1 | `scripts/01_frases.py` | Parte cada `*_raw.json` de Scribe en frases numeradas con tiempos (sin LLM). |
| 2 | `scripts/02_segmentar.py` | **El LLM** lee las frases y decide en qué frase empieza/acaba cada tema; redacta títulos, resúmenes, historias y entidades (en gallego). No toca tiempos. |
| 3 | `scripts/03_resolver.py` | Traduce los rangos de frases a segundos y valida (tramos contiguos, entidades literales). Genera `resultados/*.json` y `RESUMEN.md`. |

## Instalación

Python 3.10 o superior.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install anthropic jsonschema     # jsonschema es opcional pero recomendable (validación completa)
```

## Credenciales

Una de las dos:

- `ant auth login` (CLI de Anthropic), o
- `export ANTHROPIC_API_KEY=sk-ant-...`

## Comandos

Desde la carpeta que tiene los `*_scribe_v2_wav_glg_forzado_raw.json` (aquí `TRANSCRIPCIONTES/`), con `paquete_segmentacion/` como carpeta de scripts:

```bash
mkdir -p trabajo/frases trabajo/anotaciones trabajo/resultados

# 1. Frases (sin coste)
python3 -I paquete_segmentacion/scripts/01_frases.py . trabajo/frases

# 2. LLM (coste: ver abajo). Probar antes con una entrevista y/o --dry-run
python3 paquete_segmentacion/scripts/02_segmentar.py trabajo/frases trabajo/anotaciones --dry-run
python3 paquete_segmentacion/scripts/02_segmentar.py trabajo/frases trabajo/anotaciones --solo Pilar_Barrientos_Conde_02_2
python3 paquete_segmentacion/scripts/02_segmentar.py trabajo/frases trabajo/anotaciones          # todas

# 3. Resolver (sin coste)
python3 -I paquete_segmentacion/scripts/03_resolver.py trabajo
```

Opciones de `02_segmentar.py`: `--solo ID`, `--modelo claude-opus-5-5` (por defecto), `--sobrescribir` (por defecto se omiten las
entrevistas que ya tienen anotación), `--dry-run`.

- `--dry-run` **no llama a la API**: imprime el tamaño del prompt de cada entrevista y valida contra el esquema y las reglas las anotaciones que ya existan
  en la carpeta de anotaciones. Prueba: `python3 paquete_segmentacion/scripts/02_segmentar.py paquete_segmentacion/ejemplos/frases paquete_segmentacion/ejemplos/anotaciones --dry-run`.
- Tras recibir la respuesta se valida localmente (esquema, rangos, contigüidad, entidades literales, cobertura). Si falla, se reenvían los errores al modelo **una vez**.
  Si sigue fallando se guarda `<id>.invalido.json` (que `03_resolver.py` ignora) y el script avisa y termina con código 1.
- Cada llamada imprime los tokens usados (entrada, salida, caché).
- Para las anotaciones manuales de la v1: `03_resolver.py <carpeta> --prompt-version segmentacion-manual-v2-gl`.

## Coste orientativo

Opus 5.5: 4 USD por millón de tokens de entrada y 20 USD por millón de salida (comprobar precios actuales). Con thinking adaptativo y
esfuerzo `high`, el pensamiento cuenta como salida. Estimación (no medida):

| Entrevista | Entrada aprox. | Coste aprox. |
|---|---|---|
| Pilar (80 frases) | ~4 mil tokens | 0,10–0,30 USD |
| Pensado (256 frases) | ~8 mil | 0,30–0,80 USD |
| Roa (417 frases, la más larga) | ~12 mil | 0,50–1,20 USD |
| Las 6 | ~35 mil | **1,5–4 USD** |

Un reintento por validación fallida duplica aproximadamente el coste de esa entrevista.

## Contenido

- `prompts/segmentacion_gl.md`: prompt de sistema (reconstruido), con un ejemplo real de Pilar.
- `prompts/anotaciones.schema.json`: esquema JSON de la salida (structured outputs: `additionalProperties: false`, todo `required`, opcionales como `null`).
  Al guardar, `02_segmentar.py` quita `confidence` y `note` cuando son `null` para que el formato sea idéntico al de la v1.
- `ejemplos/`: anotaciones y frases de `Pilar_Barrientos_Conde_02_2` como referencia del formato.

## Notas de diseño

- Modelo `claude-opus-5-5`, thinking adaptativo, `effort: high`, streaming, `max_tokens` 64000.
- Con Opus/Fable 5 se usa `client.beta.messages.stream` con `betas=["server-side-fallback-2026-07-01"]` y `fallbacks="default"` (si el clasificador de seguridad
  rechaza la petición, la API la reintenta en otro modelo). Con otros modelos se usa `client.messages.stream` sin fallback.
- Se comprueba `stop_reason` (`refusal`, `max_tokens`) antes de leer el contenido.
- El prompt de sistema lleva `cache_control` efímero (útil si procesas varias entrevistas seguidas en pocos minutos).
