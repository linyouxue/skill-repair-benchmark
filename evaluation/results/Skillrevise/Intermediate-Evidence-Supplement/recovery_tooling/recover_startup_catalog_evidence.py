"""Manual-SOP fallback using saved startup text, not helper classification guesses."""
import hashlib,json,re
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');out=D/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
srcs=read(D/'.cache/delivery-review/sources.private.json');doc=read(out/'delivery_index.json');rows=[]
for r in doc['runs']:
 if r['block']=='Archive':continue
 src=Path(srcs[r['source_key']]);text='';line=None
 f=src/'trajectory/acp_trajectory.jsonl'
 if not f.exists():f=src/'agent/acp_trajectory.jsonl'
 with f.open() as stream:
  for n,l in enumerate(stream,1):
   d=json.loads(l)
   if d.get('type')=='agent_thought' and d.get('text','').startswith('System Prompt:'):
    text=d['text'];line=n;break
   if n>30:break
 names=re.findall(r'<skill>.*?<name>(.*?)</name>.*?</skill>',text,re.S|re.I)
 names=[n.strip() for n in names]
 injections={p.strip():body for p,body in re.findall(r'<SKILL_FILE\s+path=[\"\']([^\"\']+)[\"\']\s*>(.*?)</SKILL_FILE>',text,re.S)}
 expected=[]
 for p in (src/'inputs/skills').glob('*/SKILL.md'):
  m=re.search(r'(?m)^name:\s*[\"\']?([^\n\r]+)',p.read_text(errors='replace'))
  aliases={p.parent.name}
  if m:aliases.add(m[1].strip().strip('\"\''))
  rel=p.relative_to(src/'inputs/skills').as_posix();body=injections.get(rel)
  exact=body is not None and p.read_text().strip()==body.strip()
  expected.append(dict(path=p.relative_to(src).as_posix(),names=sorted(aliases),catalog_match=bool(set(names)&aliases),direct_injection_exact_text=exact,match=bool(set(names)&aliases) or exact))
 report=dict(run=r['run'],source=str(f),line=line,source_sha256=sha(f.read_bytes()),startup_text_sha256=sha(text.encode()) if text else None,harness_evidence='OpenHands startup system text' if 'You are OpenHands' in text else 'not inferred',skills=names,skill_count=len(names),direct_injection_paths=list(injections),expected=expected,expected_complete=all(e['match'] for e in expected) if expected else None,scope='Catalog availability OR exact saved-input text injected by SKILL_FILE. No proof of semantic use. Missing expected input bytes remain unknown.')
 folder=out/r['block']/r['condition']/r['run'];(folder/'startup_catalog_evidence.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 rows.append({k:report[k] for k in ['run','skill_count','expected_complete','line']})
(out/'startup_catalog_summary.json').write_text(json.dumps(rows,indent=2)+'\n')
from collections import Counter
print(Counter((r['expected_complete'],bool(r['skill_count'])) for r in rows))
