import os, re, shutil, tempfile
import fitz
from pypdf import PdfReader, PdfWriter

IN_PATHS=[f'/root/paper{i}.pdf' for i in (1,2,3)]
OUT_DIR='/root/redacted'
os.makedirs(OUT_DIR, exist_ok=True)

EMAIL_RE=re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
URL_RE=re.compile(r"(?:https?://|www\.)\S+", re.I)
ARXIV_RE=re.compile(r"\barXiv:?\s*\d{4}\.\d{4,5}(?:v\d+)?\b|\barxiv\.org/\S+", re.I)
ARXIV_DOI_RE=re.compile(r"(?:https?://doi\.org/)?10\.48550/arXiv\.\d{4}\.\d{4,5}(?:v\d+)?", re.I)
VENUE_RE=re.compile(r"\b(Proceedings of|Accepted (to|at)|to appear in|camera[- ]ready|ICML\s*20\d{2}|NeurIPS\s*20\d{2}|ICLR\s*20\d{2}|ACL\s*20\d{2}|EMNLP\s*20\d{2}|CVPR\s*20\d{2}|ECCV\s*20\d{2}|AAAI\s*20\d{2}|KDD\s*20\d{2})\b", re.I)
ACK_RE=re.compile(r"^Acknowledg(e)?ments?$", re.I)
REF_RE=re.compile(r"^(References|Bibliography)$", re.I)


def lines_from_words(words):
    lines={}
    for x0,y0,x1,y1,w,b,l,wn in words:
        key=(b,l)
        rect=fitz.Rect(x0,y0,x1,y1)
        if key not in lines:
            lines[key]={'rect':rect, 'words':[w]}
        else:
            lines[key]['rect'] |= rect
            lines[key]['words'].append(w)
    out=[]
    for key,info in lines.items():
        txt=' '.join(info['words'])
        out.append((info['rect'], txt, key))
    out.sort(key=lambda t:(t[0].y0, t[0].x0))
    return out


def add_redaction(page, rect):
    r=fitz.Rect(rect)
    r.x0=max(0, r.x0-0.8)
    r.y0=max(0, r.y0-0.8)
    r.x1=min(page.rect.x1, r.x1+0.8)
    r.y1=min(page.rect.y1, r.y1+0.8)
    page.add_redact_annot(r, fill=(0,0,0))


def find_heading_y(lines, heading_re):
    for rect,txt,_ in lines:
        if heading_re.match(txt.strip()):
            return rect.y0
    return None


def redact_author_block_first_page(doc):
    if doc.page_count == 0:
        return
    page=doc[0]
    lines=lines_from_words(page.get_text('words'))

    abstract_y=None
    for rect,txt,_ in lines:
        if txt.strip().lower() == 'abstract':
            abstract_y=rect.y0
            break

    d=page.get_text('dict')
    max_size=0
    for b in d.get('blocks',[]):
        for ln in b.get('lines',[]):
            for sp in ln.get('spans',[]):
                max_size=max(max_size, sp.get('size',0) or 0)

    title_rect=None
    for b in d.get('blocks',[]):
        if b.get('type') != 0:
            continue
        for ln in b.get('lines',[]):
            for sp in ln.get('spans',[]):
                size=sp.get('size',0) or 0
                if max_size and size >= max_size-0.5:
                    r=fitz.Rect(sp['bbox'])
                    title_rect = r if title_rect is None else (title_rect | r)

    for b in d.get('blocks',[]):
        if b.get('type') != 0:
            continue
        r=fitz.Rect(b['bbox'])
        if abstract_y is not None and r.y0 >= abstract_y:
            continue
        if abstract_y is None and r.y0 >= page.rect.y1*0.35:
            continue
        if title_rect is not None and (r & title_rect).get_area() > 0:
            continue
        if r.get_area() < 200:
            continue
        add_redaction(page, r)


def redact_acknowledgements(doc):
    in_ack=False
    ack_start_y=None
    for i in range(doc.page_count):
        page=doc[i]
        lines=lines_from_words(page.get_text('words'))
        ack_y=find_heading_y(lines, ACK_RE)
        ref_y=find_heading_y(lines, REF_RE)

        if not in_ack and ack_y is not None:
            in_ack=True
            ack_start_y=ack_y

        if not in_ack:
            continue

        if ack_y is not None:
            ack_start_y=ack_y

        if ref_y is not None and (ack_start_y is None or ref_y > ack_start_y):
            start=ack_start_y or 0
            add_redaction(page, fitz.Rect(page.rect.x0, start, page.rect.x1, ref_y))
            in_ack=False
            ack_start_y=None
            continue

        start=ack_start_y or 0
        add_redaction(page, fitz.Rect(page.rect.x0, start, page.rect.x1, page.rect.y1))
        ack_start_y=0


def redact_pattern_lines(doc):
    for i in range(doc.page_count):
        page=doc[i]
        h=page.rect.y1
        lines=lines_from_words(page.get_text('words'))
        for rect,txt,_ in lines:
            t=txt.strip()
            if not t:
                continue

            if EMAIL_RE.search(t) or URL_RE.search(t) or ARXIV_RE.search(t) or ARXIV_DOI_RE.search(t):
                add_redaction(page, rect)
                continue

            if VENUE_RE.search(t):
                if rect.y0 < 80 or rect.y1 > h-80 or (i == 0 and rect.y1 < h*0.35):
                    add_redaction(page, rect)


def scrub_metadata_with_pypdf(path):
    r=PdfReader(path)
    w=PdfWriter()
    for p in r.pages:
        w.add_page(p)

    # Clear document info metadata
    w.add_metadata({
        '/Title':'', '/Author':'', '/Subject':'', '/Keywords':'',
        '/Creator':'', '/Producer':'',
    })

    # Remove XMP metadata stream if present
    try:
        w._root_object.pop('/Metadata', None)
    except Exception:
        pass

    # Don't copy outlines / named destinations, etc.
    tmp_fd,tmp_path=tempfile.mkstemp(suffix='.pdf', dir=os.path.dirname(path))
    os.close(tmp_fd)
    with open(tmp_path,'wb') as f:
        w.write(f)
    os.replace(tmp_path, path)


def leak_scan_text_and_metadata(path):
    hits_by_page={}
    doc=fitz.open(path)
    for i in range(doc.page_count):
        t=doc[i].get_text('text') or ''
        hits=[]
        for name,rx in [
            ('email', EMAIL_RE),
            ('url', URL_RE),
            ('arxiv', ARXIV_RE),
            ('arxiv_doi', ARXIV_DOI_RE),
            ('venue', VENUE_RE),
        ]:
            for m in rx.finditer(t):
                snippet=t[max(0,m.start()-30):min(len(t), m.end()+30)].replace('\n',' ')
                hits.append((name, m.group(0), snippet))
        if hits:
            hits_by_page[i+1]=hits
    doc.close()

    # Metadata scan
    meta_hits=[]
    meta=PdfReader(path).metadata or {}
    for k,v in meta.items():
        sv=str(v)
        if any(rx.search(sv) for rx in (EMAIL_RE, URL_RE, ARXIV_RE, ARXIV_DOI_RE, VENUE_RE)):
            meta_hits.append((k, sv))
        # also flag if author-like fields non-empty
        if k in ['/Author','/Creator','/Producer','/Title','/Subject','/Keywords'] and sv.strip():
            meta_hits.append((k, sv))
    return hits_by_page, meta_hits


for in_path in IN_PATHS:
    base=os.path.basename(in_path)
    out_path=os.path.join(OUT_DIR, base)

    print('\n==============================')
    print('INPUT', in_path)
    pre_hits, pre_meta = leak_scan_text_and_metadata(in_path)
    print('PRE-SCAN (per-page hits)')
    if not pre_hits:
        print('  (none)')
    else:
        for p,hits in sorted(pre_hits.items()):
            print(f'  page {p}:')
            for name,val,snip in hits[:20]:
                print('   ',name,repr(val),'-',snip)
    print('PRE-SCAN (metadata hits)')
    if not pre_meta:
        print('  (none)')
    else:
        for k,v in pre_meta[:50]:
            print('  ',k,':',v[:200])

    doc=fitz.open(in_path)
    redact_author_block_first_page(doc)
    redact_acknowledgements(doc)
    redact_pattern_lines(doc)

    for i in range(doc.page_count):
        page=doc[i]
        if page.first_annot:
            page.apply_redactions(images=fitz.PDF_REDACT_IMAGE_REMOVE)

    try:
        doc.set_metadata({'title':'','author':'','subject':'','keywords':'','creator':'','producer':''})
    except Exception:
        pass
    try:
        doc.set_toc([])
    except Exception:
        pass
    try:
        doc.set_xml_metadata('')
    except Exception:
        pass

    doc.save(out_path, deflate=True, garbage=4, clean=True)
    doc.close()

    scrub_metadata_with_pypdf(out_path)

    post_hits, post_meta = leak_scan_text_and_metadata(out_path)
    print('POST-SCAN (per-page hits)')
    if not post_hits:
        print('  (none)')
    else:
        for p,hits in sorted(post_hits.items()):
            print(f'  page {p}:')
            for name,val,snip in hits[:50]:
                print('   ',name,repr(val),'-',snip)

    print('POST-SCAN (metadata hits)')
    if not post_meta:
        print('  (none)')
    else:
        for k,v in post_meta[:50]:
            print('  ',k,':',v[:200])

    if not post_hits and not post_meta:
        print('LEAK_SCAN_PASS')

print('\nOutputs written under', OUT_DIR)
