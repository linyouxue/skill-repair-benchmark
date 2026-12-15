from pypdf import PdfReader
import re, os, textwrap
pdf='/app/data/handbook.pdf'
reader=PdfReader(pdf)
print('pages',len(reader.pages))
texts=[]
for i,p in enumerate(reader.pages):
    t=p.extract_text() or ''
    texts.append(t)
full='\n\n'.join(texts)
out='/app/data/_handbook.txt'
with open(out,'w',encoding='utf-8',errors='ignore') as f:
    f.write(full)
print('wrote',out,'bytes',os.path.getsize(out))

# helper: show hits with page info by searching per-page
keywords=['preheat','ramp','slope','C/s','TAL','time above liquidus','liquidus','peak','minimum peak','margin','conveyor','speed','dwell','heated length','zone length']
for kw in keywords:
    print('\n===',kw,'===')
    hits=0
    for pi,t in enumerate(texts):
        if re.search(kw, t, flags=re.IGNORECASE):
            hits+=1
            if hits<=4:
                # show small excerpt
                m=re.search(kw, t, flags=re.IGNORECASE)
                s=max(0,m.start()-250); e=min(len(t),m.end()+250)
                excerpt=t[s:e]
                excerpt=re.sub(r'\s+',' ',excerpt)
                print(f'page {pi+1}:',excerpt)
    print('pages_with_hits',hits)
