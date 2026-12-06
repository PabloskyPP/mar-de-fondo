"""Divide cada transcripción cruda de Scribe en frases numeradas con tiempos.

Uso: python3 -I 01_frases.py <carpeta_json> <carpeta_salida>
"""
import json, re, sys
from pathlib import Path

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
FIN = re.compile(r'[.?!…]["»”]?$')

for f in sorted(src.glob('*_raw.json')):
    d = json.loads(f.read_text())
    frases, actual = [], []

    def cerrar():
        palabras = [w for w in actual if w['type'] != 'spacing']
        if palabras:
            frases.append({
                'id': len(frases) + 1,
                'start': round(palabras[0]['start'], 2),
                'end': round(palabras[-1]['end'], 2),
                'text': ''.join(w['text'] for w in actual).strip(),
            })
        actual.clear()

    for w in d['words']:
        if w['type'] == 'audio_event' and actual and actual[-1]['type'] == 'spacing':
            cerrar()
        actual.append(w)
        if w['type'] == 'audio_event' or (w['type'] == 'word' and FIN.search(w['text'])):
            cerrar()
    cerrar()

    interview_id = f.name.split('_scribe_v2')[0]
    out = {'interview_id': interview_id, 'source_file': f.name,
           'audio_duration_secs': d['audio_duration_secs'], 'sentences': frases}
    (dst / f'{interview_id}_frases.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    with open(dst / f'{interview_id}_frases.txt', 'w') as t:
        for s in frases:
            t.write(f"[{s['id']}] {int(s['start']//60):02d}:{s['start']%60:05.2f} {s['text']}\n")
    print(interview_id, len(frases))
