"""Small, labeled native evidence contact sheet; never alters source captures."""
import hashlib
import argparse
import json
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[1]
a=argparse.ArgumentParser();a.add_argument('--out',required=True,type=Path);args=a.parse_args()
out=args.out.resolve();out.relative_to(ROOT/'artifacts')
out.mkdir(exist_ok=False);canvas=Image.new('RGB',(1536,1368),'#11151b');draw=ImageDraw.Draw(canvas)
font=ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf',20);sources=[]
for row,case in enumerate(('hc','tr','so')):
    folder=ROOT/f'artifacts/performance-research/vertex-shared-game-{case}-20261113-01/cohort/session'
    m=json.loads((folder/'measurement/report.json').read_text(encoding='utf-8-sig'))
    for col,phase in enumerate(('begin','end')):
        source=folder/'measurement-inputs'/Path(m['measurement'][phase]).name
        with Image.open(source) as im:
            size=im.size;small=im.convert('RGB').resize((768,432),Image.Resampling.LANCZOS)
        canvas.paste(small,(col*768,row*456+24));draw.text((col*768+8,row*456),f'r7 shared | {case.upper()} | {phase} | internal 3840 x 2160 | 1x',font=font,fill='#f1f4f8')
        sources.append(dict(case=case,phase=phase,source=str(source.relative_to(ROOT)),source_size=size,sha256=hashlib.sha256(source.read_bytes()).hexdigest()))
image=out/'shared-gameplay-montage.jpg';canvas.save(image,quality=65,optimize=True)
(out/'sources.json').write_text(json.dumps(sources,indent=2)+'\n',encoding='utf-8')
print(json.dumps(dict(path=str(image),bytes=image.stat().st_size,size=canvas.size)))
