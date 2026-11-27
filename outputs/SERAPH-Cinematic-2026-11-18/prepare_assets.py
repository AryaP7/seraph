from pathlib import Path
import json,re,shutil
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/'SERAPH-Showcase-2026-10-31-v2'
for d in ('assets','plates','segments','qc','voiceover'):(ROOT/d).mkdir(exist_ok=True)
for name in ('close-up-michael-ramir.mp3','mixkit-license.html','music-license-evidence.txt','fonts.conf'):
    shutil.copy2(OLD/'assets'/name,ROOT/'assets'/name)
shutil.copy2(OLD/'render_vectors.cjs',ROOT/'render_vectors.cjs')
for path in (ROOT/'captures').glob('*-vectors.json'):
    for i,row in enumerate(json.loads(path.read_text(encoding='utf-8'))):
        svg=ET.fromstring(row['html'])
        for el,style in zip(svg.iter(),row['styles']):
            style=dict(style)
            for key in ('fill','stroke'):
                if el.get(key) and 'var(' not in el.get(key):style[key]=el.get(key)
                value=style.get(key,'')
                if re.fullmatch(r'#[0-9a-fA-F]{8}',value):
                    style[key]=value[:7];style[key+'-opacity']=str(int(value[7:],16)/255)
                elif value.startswith('rgba('):
                    parts=value[5:-1].split(',');style[key]='rgb('+','.join(parts[:3])+')';style[key+'-opacity']=parts[3]
            style['font-family']='Segoe UI'
            el.set('style',';'.join(f'{k}:{v}' for k,v in style.items()))
        svg.set('xmlns','http://www.w3.org/2000/svg')
        (ROOT/'assets'/f'{path.stem}-{i}.svg').write_bytes(ET.tostring(svg))
print('Fresh UI vector assets and licensed soundtrack ready.')
