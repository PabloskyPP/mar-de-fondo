"""Convierte las anotaciones (rangos de frases) en tramos, historias y entidades con tiempos.

Valida: tramos contiguos sin solapes, rangos dentro de la entrevista y que cada
entidad aparezca literalmente en las frases citadas.

Uso: python3 -I 03_resolver.py <carpeta_base> [--resultados <carpeta>] [--modelo ID] [--prompt-version V]

<carpeta_base> debe contener `anotaciones/` y `frases/` (salida de 02_segmentar.py y 01_frases.py).
Los resultados van a `<carpeta_base>/resultados/` salvo que se indique --resultados.
Por defecto marca la salida como producida por 02_segmentar.py (prompt_version segmentacion-api-v1-gl).
Para las anotaciones manuales de la v1 usa: --prompt-version segmentacion-manual-v2-gl
"""
import argparse, json, sys
from datetime import date
from pathlib import Path

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('base')
ap.add_argument('--resultados', default=None)
ap.add_argument('--modelo', default='claude-opus-5-5')
ap.add_argument('--prompt-version', default='segmentacion-api-v1-gl')
args = ap.parse_args()
base = Path(args.base)
out_dir = Path(args.resultados) if args.resultados else base / 'resultados'
out_dir.mkdir(parents=True, exist_ok=True)
VERSION = {'processor_version': 'paquete_segmentacion-1.0', 'model': args.modelo,
           'prompt_version': args.prompt_version, 'language': 'gl', 'created_at': date.today().isoformat()}
errores, resumen = [], []

def mmss(t):
    return f'{int(t // 60):02d}:{int(t % 60):02d}'

for anot in sorted((base / 'anotaciones').glob('*.json')):
    if anot.name.endswith('.invalido.json'):
        continue
    iid = anot.stem
    fr = json.loads((base / 'frases' / f'{iid}_frases.json').read_text())
    S = {s['id']: s for s in fr['sentences']}
    a = json.loads(anot.read_text())

    def rango(i, j, ctx):
        if i not in S or j not in S or i > j:
            errores.append(f'{iid}: rango inválido {i}-{j} en {ctx}')
            return None
        return {'from_sentence': i, 'to_sentence': j,
                'start': S[i]['start'], 'end': S[j]['end'],
                'text': ' '.join(S[k]['text'] for k in range(i, j + 1))}

    segs, prev = [], None
    for n, s in enumerate(a['segments'], 1):
        if prev is not None and s['from'] != prev + 1:
            errores.append(f'{iid}: hueco/solape entre tramo {n-1} (hasta {prev}) y {n} (desde {s["from"]})')
        prev = s['to']
        r = rango(s['from'], s['to'], f'tramo {n}')
        if r:
            segs.append({'segment_id': f'{iid}_seg{n:02d}', 'title': s['title'], 'summary': s['summary'],
                         **{k: r[k] for k in ('start', 'end', 'from_sentence', 'to_sentence')},
                         'transcript_text': r['text']})

    hist = []
    for n, h in enumerate(a['stories'], 1):
        fuentes = [r for i, j in h['sources'] if (r := rango(i, j, f'historia {n}'))]
        hist.append({'story_id': f'{iid}_hist{n:02d}', **{k: v for k, v in h.items() if k != 'sources'},
                     'sources': [{'start': r['start'], 'end': r['end'], 'from_sentence': r['from_sentence'],
                                  'to_sentence': r['to_sentence'], 'transcript_text': r['text']} for r in fuentes]})

    ents = []
    for e in a['entities']:
        menciones = []
        for k in e['sentences']:
            if k not in S or e['name'].lower() not in S[k]['text'].lower():
                errores.append(f'{iid}: entidad «{e["name"]}» no aparece literal en la frase {k}')
                continue
            menciones.append({'sentence': k, 'start': S[k]['start'], 'end': S[k]['end'], 'text': S[k]['text']})
        ents.append({**{k: v for k, v in e.items() if k != 'sentences'}, 'literal': True, 'mentions': menciones})

    out = {'interview_id': iid, 'source_file': fr['source_file'],
           'audio_duration_secs': fr['audio_duration_secs'], **VERSION,
           'transcription_notes': a.get('transcription_notes', []),
           'topic_segments': segs, 'stories': hist, 'entities': ents}
    (out_dir / f'{iid}.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))

    resumen.append(f'## {iid}  ({mmss(fr["audio_duration_secs"])})\n')
    resumen.append('| Inicio | Fin | Tema |\n|---|---|---|')
    resumen += [f'| {mmss(s["start"])} | {mmss(s["end"])} | **{s["title"]}** — {s["summary"]} |' for s in segs]
    resumen.append('\n**Historias:** ' + '; '.join(
        f'{h["title"]} ({", ".join(mmss(f["start"]) for f in h["sources"])})' for h in hist))
    if a.get('transcription_notes'):
        resumen.append('\n**Notas de transcrición:** ' + ' '.join(a['transcription_notes']))
    resumen.append('\n')
    print(f'{iid}: {len(segs)} tramos, {len(hist)} historias, {len(ents)} entidades')

(out_dir / 'RESUMEN.md').write_text('# Segmentación temática — saída de Claude\n\n' + '\n'.join(resumen))
print('\n'.join(errores) or 'Sin errores de validación')
sys.exit(1 if errores else 0)
