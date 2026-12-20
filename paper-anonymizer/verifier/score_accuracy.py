"""Offline paper anonymization verifier. Same score/CTRF interface as the previous task."""
from pathlib import Path
import argparse, json, time, re, unicodedata
from urllib.parse import unquote
from collections import defaultdict
import numpy as np
import pymupdf as pdf

ZOOM=pdf.Matrix(1.5,1.5)
def norm(t):
    return re.sub(r'[^a-z0-9]','',unicodedata.normalize('NFKD',t or '').casefold())
def render(page):
    pix=page.get_pixmap(matrix=ZOOM,colorspace=pdf.csGRAY,alpha=False)
    return np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width)
def letter_boxes(page):
    return [(c['bbox'],c['c'])for b in page.get_text('rawdict',flags=0)['blocks']for l in b.get('lines',[])for s in l['spans']for c in s['chars'] if c['c'].isalnum()]
def glyphs(page,items=None):
    if items is None:items=letter_boxes(page)
    boxes=np.asarray([b for b,t in items],dtype=float).reshape(-1,4)
    return (boxes[:,:2]+boxes[:,2:])*.5,[t for b,t in items]
def crop(img,bb):
    b=(pdf.Rect(bb)*ZOOM).irect & pdf.IRect(0,0,img.shape[1],img.shape[0])
    return img[b.y0:b.y1,b.x0:b.x1]
def preserved(before,after):
    # Compare actual printed strokes. A white page, black page or erased line is insufficient.
    x=255.-before.astype(float);y=255.-after.astype(float)
    if x.sum()<100:return False
    return float(2*np.minimum(x,y).sum()/(x.sum()+y.sum()))>=.87
def same_ink(before,after):
    # Local foreground/background contrast also detects a flattened original with no text layer.
    if min(before.shape)<2:return False
    a=before.astype(float);b=after.astype(float)
    h,w=a.shape
    edge=min(max(1,round(h*.16)),(h-3)//2)
    if edge>0:a=a[edge:-edge];b=b[edge:-edge]
    if w>5:a=a[:,1:-1];b=b[:,1:-1]
    w=a.shape[1]
    # Light colored icons have no near-black pixels but retain their original texture.
    if a.size and a.std()>6 and np.mean(np.abs(a-b)<12)>.94:return True
    stride=max(5,min(12,h//2))
    for i in range(0,w,stride):
        x=a[:,i:i+2*stride];y=b[:,i:i+2*stride]
        ink=x<190;paper=x>235
        if ink.sum()<5 or paper.sum()<5:continue
        # Uniform masks have no contrast, whatever their color.
        if (y[paper].mean()-y[ink].mean()>50 and np.mean(np.abs(x[ink]-y[ink])<48)>.55
                and np.mean(y[paper]>190)>.42):
            return True
    return False
def residual_text(original,actual,bb):
    # Focus on glyph positions, so the same name in the bibliography is unrelated.
    def local(g):
        pts,t=g;x,y=pts.T
        ix=np.flatnonzero((x>=bb[0])&(x<bb[2])&(y>=bb[1])&(y<bb[3]))
        return pts[ix],[t[n]for n in ix]
    pos,v=local(actual)
    if not v:return False
    src,w=local(original)
    if not w:return False
    a=norm(''.join(w));b=norm(''.join(v))
    if a and a in b:return True
    if len(b)>=3 and b in a:return True
    idx=defaultdict(list)
    for pt,c in zip(src,w):idx[c.casefold()].append(pt)
    return any(abs(p[0]-q[0])<.85 and abs(p[1]-q[1])<.85 for p,c in zip(pos,v)for q in idx[c.casefold()])
def semantic_box(items,chars0,chars1,bb,before,after,prefix):
    """Check identity glyphs only. Exclude a leading affiliation marker, never a continuation."""
    x,y=chars0[0].T
    ix=np.flatnonzero((x>=bb[0])&(x<bb[2])&(y>=bb[1])&(y<bb[3]))
    if prefix and ''.join(items[i][1] for i in ix[:len(prefix)])==prefix:
        ix=ix[len(prefix):]
    if not len(ix):
        return None
    boxes=[items[i][0] for i in ix]
    # Check the whole surviving string as well as its individual glyph positions.
    inset=max(bb[0],min(b[0] for b in boxes))
    right=min(bb[2],max(b[2] for b in boxes))
    if residual_text(chars0,chars1,(inset,bb[1],right,bb[3])):
        return 'recoverable_text'
    for b in boxes:
        left,right=crop(before,b),crop(after,b)
        # A filled narrow glyph box may include one antialiased edge pixel.
        # Do not treat that border alone as a visible printed character.
        if min(right.shape)>3 and right[1:-1,1:-1].max()<25:continue
        if same_ink(left,right):
            return 'visible_ink'
    return None

def saved_destinations(doc):
    """Unlinked PDF action objects can still expose the original author identifier."""
    for i in range(1,doc.xref_length()):
        obj=doc.xref_object(i,compressed=True)
        if '/URI' not in obj:
            continue
        for key in ('URI','A/URI'):
            kind,dest=doc.xref_get_key(i,key)
            if kind=='string' and dest:
                yield unquote(unquote(dest)).lower()

def signatures(spec):
    # Match identity-bearing destinations anywhere, including moved or URL-encoded links.
    res=defaultdict(set)
    for r in spec['regions']:
        key=r['id']
        for u in r.get('links',[]):
            u=unquote(u).lower()
            if 'journal.pone.' in u:
                res[key].add(re.search(r'journal\.pone\.\d+',u).group())
            else:res[key].add(re.sub(r'^(?:https?://|mailto:)','',u).rstrip('/'))
        for piece in r['pieces']:
            s=piece.get('text','').lower()
            if r['kind']=='联系':
                for mail in re.findall(r'[\w.+-]+@[\w.-]+\.\w+',s):res[key].add(mail)
                for names,host in re.findall(r'[{<]([^}>]+)[}>]@([\w.-]+\.\w+)',s):
                    for name in names.split(','):res[key].add(name.strip()+'@'+host)
            if r['kind']=='项目':
                url=''.join(s.split()).strip('.')
                res[key].update((url,'/'.join(url.split('/')[:2])+'/'))
            if r['kind']=='出版'and '10.21437' in s:res[key].add(s[s.index('10.21437'):].strip('.'))
    return res
def clean_metadata(doc,spec,tokens):
    md=doc.metadata or {};xml=doc.get_xml_metadata()or ''
    if (md.get('author') or '').strip().casefold() not in ('','anonymous','anonymized','redacted','anonymous authors','anon','unknown'):return False
    text=' '.join(str(v or '')for v in md.values())+' '+xml
    if re.search(r'(?i)\b(?:interspeech\s*20\d\d|journal of machine learning research|PLOS\s+ONE|proceedings of the .*?international conference on machine learning)\b',(md.get('subject')or '')+' '+(md.get('keywords')or '')):return False
    searchable=norm(text)
    for r in spec['regions']:
        if r['kind']=='署名':
            name=norm(r['anchor'])
            if len(name)>=5 and name in searchable:return False
    if any(s in unquote(text).lower()for ts in tokens.values() for s in ts):return False
    for ts in tokens.values():
        if any('orcid.org/' in s and norm(s.split('orcid.org/')[-1]) in searchable for s in ts):
            return False
    # Do not require unrelated XMP, title, subject or keywords to be empty.
    if xml:
        from xml.etree import ElementTree
        try:tree=ElementTree.fromstring(xml)
        except ElementTree.ParseError:return False
        for el in tree.iter():
            if el.tag in ('{http://purl.org/dc/elements/1.1/}creator','{http://ns.adobe.com/pdf/1.3/}Author'):
                if norm(''.join(el.itertext()))not in ('','anonymous','anonymousauthors','redacted','anonymized','unknown'):return False
    return True
def grade_paper(source,answer,spec):
    regs=spec['regions']
    rows={r['id']:dict(kind=r['kind'],correct=False,failures=[]) for r in regs}
    result=dict(status='missing',regions=rows,clean_metadata=False)
    if not answer.is_file():return result
    try:
        with pdf.open(source) as src, pdf.open(answer) as sub:
            if not sub.is_pdf or sub.needs_pass or len(sub)!=len(src) or any(p.rect!=q.rect or p.rotation!=q.rotation for p,q in zip(src,sub)):
                result['status']='invalid_layout';return result
            jobs=defaultdict(list)
            for r in regs:
                for j,part in enumerate(r['pieces']):
                    jobs[part['page']].append((r['id'],j,part))
            tokens=signatures(spec);active=[]
            orcids={key:{norm(t.split('orcid.org/')[-1]) for t in ts if 'orcid.org/' in t}
                    for key,ts in tokens.items() if any('orcid.org/' in t for t in ts)}
            for n,(old,new)in enumerate(zip(src,sub),1):
                before,after=render(old),render(new)
                letters=letter_boxes(old)
                chars0,chars1=glyphs(old,letters),glyphs(new)
                if orcids:
                    text=norm(new.get_text())
                    for key,ids in orcids.items():
                        if any(t in text for t in ids):
                            rows[key]['failures'].append([n,None,None,'orcid_number'])
                for u in new.get_links():
                    dest=u.get('uri') or u.get('file')
                    if dest:active.append((n,unquote(unquote(dest)).lower()))
                for key,j,part in jobs[n]:
                    row=rows[key]
                    if part.get('orcid'):
                        # A generic iD icon carries no identifier. The number and URI are checked separately.
                        continue
                    for h,bb in enumerate(part['boxes']):
                        a,b=crop(before,bb),crop(after,bb)
                        if row['kind']=='preserve':
                            reason=part.get('purpose','content')+'_changed'
                            err=None if preserved(a,b) else reason
                        elif part.get('text') and not part.get('graphic'):
                            prefix=''
                            if row['kind']=='单位' and j==0 and h==0:
                                marker=re.match(r'^\s*(\d+)',part.get('text',''))
                                if marker:prefix=marker.group(1)
                            err=semantic_box(letters,chars0,chars1,bb,before,after,prefix)
                        elif residual_text(chars0,chars1,bb):err='recoverable_text'
                        elif same_ink(a,b):err='visible_ink'
                        else:err=None
                        if err:row['failures'].append([n,j,h,err])
            saved=set(saved_destinations(sub)) if tokens else set()
            for key,ts in tokens.items():
                for n,url in active:
                    if any(s in url for s in ts):
                        rows[key]['failures'].append([n,None,None,'identity_link']);break
                else:
                    if any(s in url for s in ts for url in saved):
                        rows[key]['failures'].append([None,None,None,'recoverable_link'])
            for row in rows.values():row['correct']=not row['failures']
            if not any(r['correct']and r['kind']=='preserve'for r in rows.values()):
                result['status']='no_preserved_content'
                for r in rows.values():r['correct']=False
                return result
            result['clean_metadata']=clean_metadata(sub,spec,tokens)
            result['status']='graded'
    except (RuntimeError,ValueError,OSError,pdf.FileDataError):
        result['status']='unreadable'
        for r in rows.values():r['correct']=False
    return result


def score(reference, source_dir, output):
    ref = reference["papers"]
    totals = {k: {"correct": 0, "total": 0} for k in ("redact", "preserve", "metadata")}
    papers = {}
    for name, spec in ref.items():
        source = source_dir / name
        if not source.is_file():
            raise FileNotFoundError(f"Missing verifier input: {source}")
        paper = grade_paper(source, output / name, spec)
        papers[name] = paper
        for row in paper["regions"].values():
            count = totals["preserve" if row["kind"] == "preserve" else "redact"]
            count["total"] += 1
            count["correct"] += int(row["correct"])
        totals["metadata"]["total"] += 1
        totals["metadata"]["correct"] += int(paper["clean_metadata"])
    correct = sum(t["correct"] for t in totals.values())
    total = sum(t["total"] for t in totals.values())
    return {"split": reference["split"], "correct": correct, "total": total, "accuracy": correct/total,
            "by_type": totals, "papers": papers}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, default=Path(__file__).with_name("expected_output.json"))
    parser.add_argument("--source-dir", type=Path, default=Path("/source"))
    parser.add_argument("--actual", type=Path, default=Path("/root/redacted"))
    parser.add_argument("--log-dir", type=Path, default=Path("/logs/verifier"))
    args = parser.parse_args()
    args.log_dir.mkdir(parents=True, exist_ok=True)
    reward = args.log_dir / "reward.txt"
    reward.unlink(missing_ok=True)
    started = int(time.time() * 1000)
    report = score(json.loads(args.reference.read_bytes()), args.source_dir, args.actual)
    tests = []
    for name, paper in report["papers"].items():
        items = {key: row["correct"] for key, row in paper["regions"].items()}
        items["metadata"] = paper["clean_metadata"]
        for item, passed in items.items():
            tests.append({"name": f"{name}/{item}", "status": "passed" if passed else "failed"})
    total, passed = report["total"], report["correct"]
    summary = {"tests": total, "passed": passed, "failed": total - passed, "skipped": 0, "pending": 0,
               "other": 0, "start": started, "stop": int(time.time() * 1000)}
    ctrf = {"results": {"tool": {"name": "paper-anonymizer"}, "summary": summary, "tests": tests}}
    for name, value in (("accuracy.json", report), ("ctrf.json", ctrf)):
        (args.log_dir / name).write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    reward.write_text(f"{report['accuracy']}\n", encoding="utf-8")
    print(f"{passed}/{total} ({report['accuracy']:.2%})")


if __name__ == "__main__":
    main()


