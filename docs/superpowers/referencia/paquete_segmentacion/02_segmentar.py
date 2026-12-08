"""Paso del LLM: lee frases numeradas y genera anotaciones/<id>.json con la API de Anthropic.

Uso:
    python 02_segmentar.py <carpeta_frases> <carpeta_anotaciones>
        [--solo ID] [--modelo claude-opus-5-5] [--dry-run] [--sobrescribir]

- Entrada: <carpeta_frases>/<id>_frases.json (salida de 01_frases.py).
- Salida: <carpeta_anotaciones>/<id>.json (formato que lee 03_resolver.py).
  Si la respuesta no pasa la validacion local ni tras un reintento, se guarda como
  <id>.invalido.json y se avisa (03_resolver.py ignora esos ficheros).
- --dry-run: no llama a la API. Muestra el tamano del prompt de cada entrevista y valida
  las anotaciones que ya existan en <carpeta_anotaciones> contra el esquema y las reglas locales.
- Credenciales: variable ANTHROPIC_API_KEY (o `ant auth login`).
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROMPT_PATH = HERE.parent / 'prompts' / 'segmentacion_gl.md'
SCHEMA_PATH = HERE.parent / 'prompts' / 'anotaciones.schema.json'
DEFAULT_MODEL = 'claude-opus-5-5'
MAX_TOKENS = 64000
FALLBACK_BETA = 'server-side-fallback-2026-07-01'
# Campos opcionales: el esquema los exige (nullable); al guardar se omiten si son null,
# igual que en las anotaciones manuales de la v1.
OPTIONAL = {'stories': 'confidence', 'entities': 'note'}
AUDIO_EVENT = re.compile(r'\s*\[[^\]]*\]\s*')


# ---------------------------------------------------------------- entrada

def format_sentences(fr):
    lines = []
    for s in fr['sentences']:
        t = s['start']
        lines.append(f"[{s['id']}] ({int(t // 60):02d}:{int(t % 60):02d}) {s['text']}")
    return '\n'.join(lines)


def build_user_message(fr):
    return (f"interview_id: {fr['interview_id']}\n"
            f"Duración: {int(fr['audio_duration_secs'] // 60)}:{int(fr['audio_duration_secs'] % 60):02d}\n"
            f"Frases: {len(fr['sentences'])}\n\n"
            f"{format_sentences(fr)}")


# ---------------------------------------------------------------- validacion

def fill_optionals(a):
    """Rellena con null los opcionales ausentes (para validar contra el esquema)."""
    for key, field in OPTIONAL.items():
        for item in a.get(key, []):
            item.setdefault(field, None)
    return a


def strip_nulls(a):
    """Quita los opcionales null para guardar con el mismo formato que las anotaciones v1."""
    for key, field in OPTIONAL.items():
        for item in a.get(key, []):
            if item.get(field) is None:
                item.pop(field, None)
    return a


def schema_errors(a, schema):
    try:
        import jsonschema
    except ImportError:
        return _manual_schema_errors(a)
    v = jsonschema.Draft202012Validator(schema)
    return [f"esquema: {'/'.join(map(str, e.absolute_path)) or '(raíz)'}: {e.message}"
            for e in sorted(v.iter_errors(a), key=lambda e: list(map(str, e.absolute_path)))]


def _manual_schema_errors(a):
    """Comprobacion minima sin jsonschema: claves y tipos principales."""
    errs = []
    def need(obj, keys, ctx):
        if not isinstance(obj, dict):
            errs.append(f'esquema: {ctx} no es un objeto'); return False
        for k in keys:
            if k not in obj:
                errs.append(f'esquema: falta «{k}» en {ctx}')
        for k in obj:
            if k not in keys:
                errs.append(f'esquema: clave no permitida «{k}» en {ctx}')
        return True
    if not need(a, ['segments', 'stories', 'entities', 'transcription_notes'], 'raíz'):
        return errs
    for n, s in enumerate(a['segments']):
        if need(s, ['from', 'to', 'title', 'summary'], f'segments[{n}]'):
            if not all(isinstance(s.get(k), int) for k in ('from', 'to')):
                errs.append(f'esquema: from/to no enteros en segments[{n}]')
    for n, s in enumerate(a['stories']):
        need(s, ['title', 'summary', 'sources', 'people', 'places', 'approx_date', 'themes', 'confidence'], f'stories[{n}]')
    for n, e in enumerate(a['entities']):
        need(e, ['name', 'type', 'sentences', 'note'], f'entities[{n}]')
    return errs


def local_errors(a, fr):
    """Mismas reglas que 03_resolver.py, mas la cobertura de primera a ultima frase hablada."""
    S = {s['id']: s for s in fr['sentences']}
    errs = []

    def bad_range(i, j):
        return i not in S or j not in S or i > j

    prev = None
    for n, s in enumerate(a['segments'], 1):
        if bad_range(s['from'], s['to']):
            errs.append(f"tramo {n}: rango inválido {s['from']}-{s['to']} (ids válidos 1-{len(S)}, from <= to)")
        if prev is not None and s['from'] != prev + 1:
            errs.append(f"hueco/solape entre tramo {n-1} (hasta {prev}) y tramo {n} (desde {s['from']}): "
                        f"el tramo {n} debe empezar en {prev + 1}")
        prev = s['to']
    # Cobertura: lo que queda fuera de los tramos (antes del primero / despues del ultimo)
    # solo puede ser eventos de audio; toda frase hablada debe estar cubierta.
    if a['segments']:
        c_from, c_to = a['segments'][0]['from'], a['segments'][-1]['to']
        for s in fr['sentences']:
            if (s['id'] < c_from or s['id'] > c_to) and not AUDIO_EVENT.fullmatch(s['text']):
                errs.append(f"la frase hablada {s['id']} queda fuera de los tramos "
                            f"(cubren {c_from}-{c_to}); deben cubrir de la primera a la última frase hablada")
    for n, h in enumerate(a['stories'], 1):
        if not h['sources']:
            errs.append(f'historia {n}: sin fuentes')
        for r in h['sources']:
            if len(r) != 2 or bad_range(r[0], r[1]):
                errs.append(f'historia {n}: fuente inválida {r}')
    for e in a['entities']:
        for k in e['sentences']:
            if k not in S:
                errs.append(f"entidad «{e['name']}»: la frase {k} no existe")
            elif e['name'].lower() not in S[k]['text'].lower():
                errs.append(f"entidad «{e['name']}» no aparece literal en la frase {k}: «{S[k]['text']}»")
    return errs


def all_errors(a, fr, schema):
    errs = schema_errors(fill_optionals(a), schema)
    if errs:
        return errs  # sin estructura valida no tiene sentido seguir
    return local_errors(a, fr)


# ---------------------------------------------------------------- API

def call_model(client, model, system_prompt, schema, messages, use_fallback):
    kwargs = dict(
        model=model,
        max_tokens=MAX_TOKENS,
        system=[{'type': 'text', 'text': system_prompt, 'cache_control': {'type': 'ephemeral'}}],
        messages=messages,
        thinking={'type': 'adaptive'},
        output_config={'effort': 'high', 'format': {'type': 'json_schema', 'schema': schema}},
    )
    if use_fallback:
        # Rechazo server-side: la API reintenta con el modelo de respaldo recomendado (solo en client.beta).
        stream = client.beta.messages.stream(betas=[FALLBACK_BETA], fallbacks='default', **kwargs)
    else:
        stream = client.messages.stream(**kwargs)
    with stream as s:
        msg = s.get_final_message()
    u = msg.usage
    print(f"    tokens: entrada={u.input_tokens} salida={u.output_tokens} "
          f"cache_escritura={getattr(u, 'cache_creation_input_tokens', 0) or 0} "
          f"cache_lectura={getattr(u, 'cache_read_input_tokens', 0) or 0}  (stop_reason={msg.stop_reason})")
    return msg


def response_text(msg):
    """Devuelve el texto JSON o lanza RuntimeError si la respuesta no es utilizable."""
    if msg.stop_reason == 'refusal':
        d = getattr(msg, 'stop_details', None)
        raise RuntimeError(f"el modelo rechazó la petición (refusal): {getattr(d, 'category', None)} "
                           f"{getattr(d, 'explanation', '')}")
    if msg.stop_reason == 'max_tokens':
        raise RuntimeError(f'respuesta cortada por max_tokens ({MAX_TOKENS}); el JSON está incompleto')
    texts = [b.text for b in msg.content if b.type == 'text']
    if not texts:
        raise RuntimeError(f'la respuesta no contiene texto (stop_reason={msg.stop_reason})')
    return ''.join(texts)


def segment_interview(client, model, system_prompt, schema, fr, use_fallback):
    """Devuelve (anotacion_dict_o_None, errores). Un reintento con los errores si falla la validacion."""
    messages = [{'role': 'user', 'content': build_user_message(fr)}]
    errs = []
    for attempt in (1, 2):
        print(f'  intento {attempt}: llamando a {model}...')
        msg = call_model(client, model, system_prompt, schema, messages, use_fallback)
        text = response_text(msg)
        try:
            a = json.loads(text)
        except json.JSONDecodeError as e:
            a, errs = None, [f'JSON inválido: {e}']
        else:
            errs = all_errors(a, fr, schema)
            if not errs:
                return a, []
        print(f'  {len(errs)} error(es) de validación:')
        for e in errs[:20]:
            print(f'    - {e}')
        if attempt == 1:
            # Se devuelve el turno completo tal cual (thinking preservado y bloques fallback incluidos).
            messages.append({'role': 'assistant', 'content': msg.content})
            messages.append({'role': 'user', 'content': (
                'Tu respuesta no pasa la validación automática. Errores:\n'
                + '\n'.join(f'- {e}' for e in errs[:50])
                + '\n\nDevuelve el JSON completo corregido, con las mismas reglas.')})
        else:
            return a, errs
    return None, errs


# ---------------------------------------------------------------- principal

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('frases')
    ap.add_argument('anotaciones')
    ap.add_argument('--solo', help='procesar solo esta entrevista (interview_id)')
    ap.add_argument('--modelo', default=DEFAULT_MODEL)
    ap.add_argument('--dry-run', action='store_true', help='no llama a la API; valida esquema y muestra tamaños')
    ap.add_argument('--sobrescribir', action='store_true', help='regenerar aunque ya exista la anotación')
    args = ap.parse_args()

    frases_dir, anot_dir = Path(args.frases), Path(args.anotaciones)
    system_prompt = PROMPT_PATH.read_text(encoding='utf-8')
    schema = json.loads(SCHEMA_PATH.read_text(encoding='utf-8'))
    files = sorted(frases_dir.glob('*_frases.json'))
    if args.solo:
        files = [f for f in files if f.name == f'{args.solo}_frases.json']
    if not files:
        sys.exit(f'No hay *_frases.json en {frases_dir}' + (f' para {args.solo}' if args.solo else ''))

    if args.dry_run:
        return dry_run(files, anot_dir, system_prompt, schema)

    import anthropic  # import tardío: --dry-run funciona sin el SDK
    client = anthropic.Anthropic()  # lee ANTHROPIC_API_KEY o las credenciales de `ant auth login`
    use_fallback = args.modelo.startswith(('claude-opus-5', 'claude-fable', 'claude-mythos'))
    anot_dir.mkdir(parents=True, exist_ok=True)
    tot_ok = tot_bad = 0
    for f in files:
        fr = json.loads(f.read_text(encoding='utf-8'))
        iid = fr['interview_id']
        out = anot_dir / f'{iid}.json'
        if out.exists() and not args.sobrescribir:
            print(f'{iid}: ya existe {out.name}, se omite (usa --sobrescribir)')
            continue
        print(f'{iid}: {len(fr["sentences"])} frases')
        try:
            a, errs = segment_interview(client, args.modelo, system_prompt, schema, fr, use_fallback)
        except RuntimeError as e:
            print(f'  ERROR: {e}')
            tot_bad += 1
            continue
        except anthropic.APIError as e:
            print(f'  ERROR de API: {e}')
            tot_bad += 1
            continue
        if a is None:
            tot_bad += 1
            continue
        strip_nulls(a)
        if errs:
            bad = anot_dir / f'{iid}.invalido.json'
            bad.write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding='utf-8')
            print(f'  AVISO: sigue sin pasar la validación; guardado en {bad.name} para revisión manual')
            tot_bad += 1
        else:
            out.write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding='utf-8')
            print(f'  guardado {out.name}: {len(a["segments"])} tramos, {len(a["stories"])} historias, '
                  f'{len(a["entities"])} entidades')
            tot_ok += 1
    print(f'Hecho: {tot_ok} correctas, {tot_bad} con problemas')
    sys.exit(1 if tot_bad else 0)


def dry_run(files, anot_dir, system_prompt, schema):
    try:
        import jsonschema  # noqa: F401
        print('Validación de esquema: jsonschema')
    except ImportError:
        print('Validación de esquema: comprobación manual mínima (instala jsonschema para la completa)')
    print(f'Prompt de sistema: {len(system_prompt)} caracteres (~{len(system_prompt) // 3} tokens)')
    fallo = False
    for f in files:
        fr = json.loads(f.read_text(encoding='utf-8'))
        iid = fr['interview_id']
        msg = build_user_message(fr)
        print(f'{iid}: mensaje de usuario {len(msg)} caracteres (~{len(msg) // 3} tokens), {len(fr["sentences"])} frases')
        ann = anot_dir / f'{iid}.json'
        if not ann.exists():
            print('  (sin anotación existente que validar)')
            continue
        a = json.loads(ann.read_text(encoding='utf-8'))
        errs = all_errors(a, fr, schema)
        if errs:
            fallo = True
            print(f'  {ann.name}: {len(errs)} error(es)')
            for e in errs[:20]:
                print(f'    - {e}')
        else:
            print(f'  {ann.name}: OK (esquema + reglas locales)')
    sys.exit(1 if fallo else 0)


if __name__ == '__main__':
    main()
