---
name: academic-pdf-redaction
description: Redact text from PDF documents for blind review anonymization
---

## Steps
1. **Set boundaries (don’t break blind-review constraints):**
   - **Preserve the paper title and main body text** (abstract/methods/results/etc.). Redact the smallest rectangles that cover identifying text; avoid page-wide or multi-column blanket redactions.
   - **Always redact authorship signals**: author names, affiliations, corresponding-author/contact blocks, acknowledgements/funding/author-contribution/author-information sections, and explicit venue/acceptance statements.
   - **Journal “front-matter” sidebars/blocks are identifying** (common in publisher PDFs): anything labeled like **Citation / (Academic|Handling) Editor / Received / Accepted / Published / Correspondence**, copyright lines, and **publisher article IDs**. Redact the **whole multi-line block**, not just the label line.
   - **References/Bibliography:** keep the citation text (including author lists) but **redact direct identifiers that resolve to a public version** (URLs, DOIs, arXiv IDs, ORCID, emails) if present.
   - **Headers/footers/running heads:** target actual running-head/branding/author-name lines (often **repeated across many pages** or containing strong ID patterns). Do **not** redact nearby body text just because it sits close to a page edge (captions/footnotes can be near margins).

2. **Locate References start (used to “de-escalate” aggressive redactions like exact-name phrases):**
   ```python
   import re, fitz

   def find_references_start(doc: fitz.Document):
       heading_re = re.compile(r"^\s*(references|bibliography)\s*$", re.I)
       for i, page in enumerate(doc):
           t = page.get_text("text") or ""
           for line in t.splitlines():
               if heading_re.match(line):
                   return i
       return None
   ```

3. **Use robust matching (avoid brittle exact-string-only redaction):**
   - Keep **exact phrases** for known identifiers (full names, full affiliations, full venue strings), but **scope phrase redaction to front-matter/end-matter** so you don’t wipe self-citations or body text.
   - Add **generic detectors** for strong identifiers:
     - **emails** (`@`)
     - **URLs** (catch both full URLs and split tokens like `http://` + `example.com`)
     - **ORCID** IDs (`0000-0000-0000-0000`)
     - **arXiv markers AND arXiv ID formats** (IDs can appear with/without the word “arXiv”)
     - **DOIs**, including split tokens like `10.1109/`
     - **publisher article-number IDs** that appear outside a full DOI/URL (e.g., `journal.pone.0311210`, `e0311210`)
     - **publication/venue boilerplate** (e.g., “Received… Accepted… Published…”, “Citation…”, “Academic Editor…”, `©`)
   - Expect **author/venue info to be split across fragments/lines/blocks**. Prefer **block-level** redactions for front-matter sidebars and **tight author-block redactions** rather than redacting entire lines just because they contain “doi/url”.

4. **Apply redactions (title-preserving first-page author strip + multi-line front-matter block cleanup + safe header/footer cleanup + targeted identifiers + end-matter section removal):**
   - Preflight (fast failure): confirm inputs exist and PyMuPDF imports (`python -c "import fitz; print(fitz.__doc__)"`).
   ```python
   import os, re, unicodedata, fitz
   from collections import Counter

   EMAIL_RE  = re.compile(r"[\w\.-]+@[\w\.-]+\.\w+")
   # Allow empty tail so split tokens like "http://" are caught.
   URL_RE    = re.compile(r"(https?://\S*|www\.\S+)", re.I)
   # Catch bare domains when URL schemes are split off (e.g., "http://" + "example.com/path").
   DOMAIN_RE = re.compile(r"\b(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?:/\S*)?\b", re.I)

   ORCID_RE  = re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b")
   ARXIV_TAG_RE = re.compile(r"\barxiv\b", re.I)
   ARXIV_ID_RE  = re.compile(r"\b(\d{4}\.\d{4,5}(v\d+)?|[a-z\-]+/\d{7}(v\d+)?)\b", re.I)

   # Allow empty tail so split tokens like "10.1109/" are caught.
   DOI_RE = re.compile(r"\b10\.\d{4,9}/\S*\b", re.I)

   PUBLISHER_ARTNUM_RE = re.compile(
       r"\b(e\d{6,8}|journal\.p[a-z]{2,}\.\d{6,8}|p(one|med|bio|gen|cbi|ntd|pat)\.\d{6,8})\b",
       re.I,
   )

   REF_HEADING_RE = re.compile(r"^\s*(references|bibliography)\s*$", re.I)
   BODY_HEAD_RE   = re.compile(r"^\s*(abstract|introduction)\s*$", re.I)

   # Multiline: labels can appear mid-block in publisher sidebars.
   PUBLINE_RE = re.compile(
       r"^\s*(©|copyright|received|accepted|published|citation|correspondence|corresponding author|"
       r"(academic|handling|guest)?\s*editor|preprint|submitted)\b",
       re.I | re.M,
   )
   VENUE_RE = re.compile(
       r"\b(proceedings|conference|workshop|symposium|transactions|journal|preprint|camera[- ]?ready|accepted)\b",
       re.I,
   )

   ENDMATTER_HEAD_RE = re.compile(
       r"^\s*(acknowledg(e)?ments?|funding|competing interests?|conflicts? of interest|"
       r"author contributions?|contributions|author information|about the authors?|biograph(ies|y))\s*:?\s*$",
       re.I,
   )

   NAME_LIKE_RE = re.compile(r"\b[A-Z][a-z]{2,}\s+[A-Z][a-z]{2,}\b")
   ETAL_RE      = re.compile(r"\bet\s+al\.?\b", re.I)
   AFFIL_KW_RE  = re.compile(r"\b(university|institute|laborator(y|ies)|department|school|college|hospital|centre|center)\b", re.I)

   CAPTION_START_RE = re.compile(r"^\s*(figure|table|algorithm|appendix)\b", re.I)

   def norm(s: str) -> str:
       s = unicodedata.normalize("NFKC", s or "")
       return (s.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("ﬀ", "ff")
                .replace("ﬃ", "ffi").replace("ﬄ", "ffl"))

   def iter_lines(page: fitz.Page):
       d = page.get_text("dict") or {}
       for b in d.get("blocks", []):
           for line in b.get("lines", []):
               bbox = fitz.Rect(line["bbox"])
               spans = line.get("spans", []) or []
               txt = "".join(sp.get("text", "") for sp in spans)
               max_size = max((float(sp.get("size", 0.0)) for sp in spans), default=0.0)
               yield bbox, txt, max_size

   def block_text(block) -> str:
       parts = []
       for line in block.get("lines", []) or []:
           spans = line.get("spans", []) or []
           parts.append("".join(sp.get("text", "") for sp in spans))
       return "\n".join(parts)

   def find_heading_y(page: fitz.Page, heading_re: re.Pattern):
       for bbox, txt, _ in iter_lines(page):
           if heading_re.match((txt or "").strip()):
               return bbox.y0
       return None

   def find_body_start_y(page: fitz.Page):
       for bbox, txt, _ in iter_lines(page):
           if BODY_HEAD_RE.match((txt or "").strip()):
               return bbox.y0
       ys = []
       for n in ("Abstract", "ABSTRACT", "Introduction", "INTRODUCTION"):
           ys.extend([r.y0 for r in (page.search_for(n) or [])])
       return min(ys) if ys else None

   def find_title_box(page: fitz.Page, *, body_start_y=None, title_hint: str | None = None):
       d = page.get_text("dict") or {}
       spans = []
       for b in d.get("blocks", []):
           for line in b.get("lines", []):
               for sp in line.get("spans", []):
                   txt = sp.get("text", "")
                   if not re.search(r"[A-Za-z]", txt):
                       continue
                   bb = fitz.Rect(sp["bbox"])
                   if body_start_y is not None and bb.y0 >= body_start_y:
                       continue
                   spans.append((float(sp.get("size", 0.0)), bb, txt))

       if not spans:
           return None

       if title_hint:
           toks = [norm(t).lower() for t in re.findall(r"[A-Za-z][A-Za-z0-9'’-]{2,}", title_hint)]
           toks = [t for t in toks if len(t) >= 4]
           tokset = set(toks)
           if tokset:
               hits = []
               for x0, y0, x1, y1, w, *_ in (page.get_text("words") or []):
                   ww = norm(w).lower()
                   if ww in tokset and (body_start_y is None or y1 <= body_start_y):
                       hits.append(fitz.Rect(x0, y0, x1, y1))
               if len(hits) >= max(3, min(8, len(tokset) // 3)):
                   y_min = min(r.y0 for r in hits)
                   y_max = y_min + 0.18 * page.rect.height
                   hits = [r for r in hits if r.y0 <= y_max]
                   rect = fitz.Rect(hits[0])
                   for r in hits[1:]:
                       rect |= r
                   return rect

       sizes = sorted({s for s, _, _ in spans}, reverse=True)
       for sz in sizes[:6]:
           cand = [bb for s, bb, _ in spans if s >= 0.98 * sz]
           if not cand:
               continue
           y_min = min(bb.y0 for bb in cand)
           y_cut = y_min + 4 * sz
           cand = [bb for bb in cand if bb.y0 <= y_cut] or cand

           rect = fitz.Rect(cand[0])
           for bb in cand[1:]:
               rect |= bb

           txt = (page.get_text("text", clip=rect) or "").strip()
           words = re.findall(r"[A-Za-z]{2,}", txt)
           has_lower = any(c.islower() for c in txt)
           if len(words) <= 3 and not has_lower:
               continue
           if len(words) >= 3 or len(re.findall(r"[A-Za-z]", txt)) >= 20:
               return rect

       max_size = max(s for s, _, _ in spans)
       big = [bb for s, bb, _ in spans if s >= 0.9 * max_size]
       y_min = min(bb.y0 for bb in big)
       y_cut = y_min + 4 * max_size
       big = [bb for bb in big if bb.y0 <= y_cut] or big
       rect = fitz.Rect(big[0])
       for bb in big[1:]:
           rect |= bb
       return rect

   def hf_key_variants(txt: str):
       t = re.sub(r"\s+", " ", norm(txt)).strip().lower()
       if not re.search(r"[a-z]{3,}", t):
           return None, None
       base = t
       # Optional variant that ignores trailing page numbers, but avoid collapsing captions like "Figure 1".
       alt = None
       if len(base) <= 70 and not CAPTION_START_RE.match(base):
           alt = re.sub(r"\s*[-–—]?\s*\d+\s*$", "", base).strip()
           if not alt or alt == base:
               alt = None
       return base, alt

   def collect_margin_line_counts(doc: fitz.Document):
       counts = Counter()
       for page in doc:
           h = page.rect.height
           top_band = fitz.Rect(page.rect.x0, page.rect.y0, page.rect.x1, page.rect.y0 + 0.05 * h)
           bot_band = fitz.Rect(page.rect.x0, page.rect.y0 + 0.95 * h, page.rect.x1, page.rect.y1)
           for bbox, txt, _ in iter_lines(page):
               if not (bbox.intersects(top_band) or bbox.intersects(bot_band)):
                   continue
               base, alt = hf_key_variants(txt or "")
               if base:
                   counts[base] += 1
               if alt:
                   counts[alt] += 1
       return counts

   def add_phrase_redactions(page: fitz.Page, phrase: str, *, clip: fitz.Rect | None = None, avoid_rect: fitz.Rect | None = None) -> int:
       hits = 0
       rects = page.search_for(phrase, clip=clip) or []
       for r in rects:
           if avoid_rect is not None and r.intersects(avoid_rect):
               continue
           page.add_redact_annot(r, fill=(0, 0, 0))
           hits += 1
       if hits:
           return hits

       toks = [norm(t) for t in phrase.split() if t.strip()]
       if not toks:
           return 0

       words = page.get_text("words") or []
       if clip is not None:
           words = [w for w in words if fitz.Rect(w[:4]).intersects(clip)]

       wnorm = [norm(w[4]) for w in words]
       for i in range(0, len(words) - len(toks) + 1):
           if wnorm[i:i+len(toks)] != toks:
               continue
           b0, l0 = words[i][5], words[i][6]
           b1, l1 = words[i+len(toks)-1][5], words[i+len(toks)-1][6]
           if b0 != b1 or l0 != l1:
               continue
           rect = fitz.Rect(words[i][:4])
           for j in range(i+1, i+len(toks)):
               rect |= fitz.Rect(words[j][:4])
           if avoid_rect is not None and rect.intersects(avoid_rect):
               continue
           page.add_redact_annot(rect, fill=(0, 0, 0))
           hits += 1
       return hits

   def redact_words_by_regex(page: fitz.Page):
       pats = (EMAIL_RE, URL_RE, DOMAIN_RE, ORCID_RE, ARXIV_TAG_RE, ARXIV_ID_RE, DOI_RE, PUBLISHER_ARTNUM_RE)
       for x0, y0, x1, y1, w, *_ in (page.get_text("words") or []):
           ww = w or ""
           if any(p.search(ww) for p in pats):
               r = fitz.Rect(x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5)
               page.add_redact_annot(r, fill=(0, 0, 0))

   def redact_front_matter_blocks(page: fitz.Page, *, body_y: float | None, title_box: fitz.Rect | None):
       """Catch multi-line citation/editor/received sidebars (often split across lines)."""
       d = page.get_text("dict") or {}
       pw = page.rect.width
       for b in d.get("blocks", []):
           if b.get("type", 0) != 0:
               continue
           bb = fitz.Rect(b["bbox"])
           if title_box is not None and bb.intersects(title_box):
               continue

           is_above_body = (body_y is None) or (bb.y0 <= body_y)
           is_margin = (bb.width < 0.55 * pw) and (bb.x0 < 0.25 * pw or bb.x1 > 0.75 * pw)
           if not (is_above_body or is_margin):
               continue

           t = block_text(b)
           if not t:
               continue

           if (PUBLINE_RE.search(t) or VENUE_RE.search(t)
               or EMAIL_RE.search(t) or URL_RE.search(t) or DOMAIN_RE.search(t) or DOI_RE.search(t)
               or ORCID_RE.search(t) or ARXIV_TAG_RE.search(t) or ARXIV_ID_RE.search(t)
               or PUBLISHER_ARTNUM_RE.search(t) or NAME_LIKE_RE.search(t) or ETAL_RE.search(t)
               or AFFIL_KW_RE.search(t)):
               page.add_redact_annot(bb, fill=(0, 0, 0))

   def redact_endmatter_sections(page: fitz.Page, *, stop_y: float | None = None):
       for bbox, txt, _ in iter_lines(page):
           if ENDMATTER_HEAD_RE.match((txt or "").strip()):
               y1 = stop_y if stop_y is not None else page.rect.y1
               r = fitz.Rect(page.rect.x0, bbox.y0 - 1, page.rect.x1, y1)
               if r.y1 > r.y0 + 2:
                   page.add_redact_annot(r, fill=(0, 0, 0))
               break

   def redact_first_page_author_strip(page: fitz.Page, *, title_hint: str | None = None, body_y: float | None = None):
       body_y = body_y if body_y is not None else find_body_start_y(page)
       if body_y is None:
           return None
       title_box = find_title_box(page, body_start_y=body_y, title_hint=title_hint)
       if title_box is None:
           return None
       strip = fitz.Rect(page.rect.x0, title_box.y1 + 1, page.rect.x1, body_y - 1)
       if strip.y1 > strip.y0 + 2:
           page.add_redact_annot(strip, fill=(0, 0, 0))
       return title_box

   def redact_headers_footers(page: fitz.Page, *, keep_rect: fitz.Rect | None = None,
                             hf_counts: Counter | None = None, min_repeat: int = 0):
       """Remove running-head/branding/author-name leakage without wiping edge-adjacent body text."""
       h = page.rect.height
       top_band = fitz.Rect(page.rect.x0, page.rect.y0, page.rect.x1, page.rect.y0 + 0.05 * h)
       bot_band = fitz.Rect(page.rect.x0, page.rect.y0 + 0.95 * h, page.rect.x1, page.rect.y1)

       for bbox, txt, _ in iter_lines(page):
           if keep_rect is not None and bbox.intersects(keep_rect):
               continue
           if not (bbox.intersects(top_band) or bbox.intersects(bot_band)):
               continue

           t = txt or ""
           base, alt = hf_key_variants(t)
           repeated = False
           if hf_counts is not None and base:
               repeated = (hf_counts.get(base, 0) >= min_repeat) or (alt and hf_counts.get(alt, 0) >= min_repeat)

           if (repeated or PUBLINE_RE.search(t) or VENUE_RE.search(t)
               or EMAIL_RE.search(t) or URL_RE.search(t) or DOMAIN_RE.search(t) or DOI_RE.search(t)
               or ORCID_RE.search(t) or ARXIV_TAG_RE.search(t) or ARXIV_ID_RE.search(t)
               or PUBLISHER_ARTNUM_RE.search(t) or NAME_LIKE_RE.search(t) or ETAL_RE.search(t)):
               page.add_redact_annot(bbox, fill=(0, 0, 0))

   def remove_uri_links(page: fitz.Page):
       # Remove link annotations/URI actions so hidden URLs don't remain.
       for l in (page.get_links() or []):
           try:
               page.delete_link(l)
           except Exception:
               pass

   def clear_pdf_metadata(doc: fitz.Document):
       meta = dict(doc.metadata or {})
       for k in list(meta.keys()):
           meta[k] = ""
       doc.set_metadata(meta)
       doc.set_xml_metadata("")

   def redact_pdf_for_blind_review(input_path: str, output_path: str, phrases: list[str]):
       doc = fitz.open(input_path)
       refs_start = find_references_start(doc)
       title_hint = (doc.metadata or {}).get("title") or None

       hf_counts = collect_margin_line_counts(doc)
       min_repeat = max(3, int(0.35 * len(doc)))

       end_window = 6
       end_from = max(0, (refs_start - end_window) if refs_start is not None else (len(doc) - end_window))

       for i, page in enumerate(doc):
           remove_uri_links(page)

           title_keepout = None
           body_y0 = None

           if i == 0:
               body_y0 = find_body_start_y(page)
               title_keepout = redact_first_page_author_strip(page, title_hint=title_hint, body_y=body_y0)
               redact_front_matter_blocks(page, body_y=body_y0, title_box=title_keepout)

           redact_headers_footers(page, keep_rect=title_keepout, hf_counts=hf_counts, min_repeat=min_repeat)

           stop_y = None
           if refs_start is not None and i == refs_start:
               stop_y = find_heading_y(page, REF_HEADING_RE)
           if i >= end_from and (refs_start is None or i <= refs_start):
               redact_endmatter_sections(page, stop_y=stop_y)

           redact_words_by_regex(page)

           if phrases:
               if i == 0:
                   if body_y0 is not None:
                       clip = fitz.Rect(page.rect.x0, page.rect.y0, page.rect.x1, body_y0 - 1)
                   else:
                       clip = fitz.Rect(page.rect.x0, page.rect.y0, page.rect.x1, page.rect.y0 + 0.35 * page.rect.height)
                   for ph in phrases:
                       add_phrase_redactions(page, ph, clip=clip, avoid_rect=title_keepout)
               elif i >= end_from and (refs_start is None or i <= refs_start):
                   for ph in phrases:
                       add_phrase_redactions(page, ph)

           page.apply_redactions()

       clear_pdf_metadata(doc)
       os.makedirs(os.path.dirname(output_path), exist_ok=True)
       doc.save(output_path, garbage=4, deflate=True)
       doc.close()
   ```

5. **Iterate safely when something is missed (reduce false confidence, don’t over-redact):**
   - If a leak remains, **locate it by page** using extracted text (don’t guess):
     ```python
     import re, fitz
     pat = re.compile(r"https?://|doi\.org|\b10\.\d{4,9}/|@|\barxiv\b|\borcid\b", re.I)
     doc = fitz.open("redacted.pdf")
     for i, p in enumerate(doc):
         t = p.get_text("text") or ""
         if pat.search(t):
             print("possible leak on page", i+1)
     ```
   - Then prefer (in order):
     1) **Redact the specific front-matter sidebar block** containing the leak (often Citation/Editor/Received/Accepted multi-line blocks),
     2) **Fix title detection / author-strip bounds** (ensure the “title” box is the true title, not masthead/branding),
     3) Add a **longer, unique phrase** (full name / full affiliation / full venue line) but apply it **only to front-matter/end-matter clips**, not the body.
   - Avoid adding short tokens (e.g., a last name alone) as global phrases.

6. **Required verification (must be exhaustive, not spot checks):**
   ```python
   def verify_blind_review_redaction(original_path: str, redacted_path: str):
       import re, fitz
       from collections import Counter

       o = fitz.open(original_path)
       r = fitz.open(redacted_path)

       if len(o) != len(r):
           raise ValueError(f"Page count changed: {len(o)} -> {len(r)}")

       o_len = sum(len((p.get_text("text") or "")) for p in o)
       r_len = sum(len((p.get_text("text") or "")) for p in r)
       if r_len < 1000:
           raise ValueError("Redacted PDF likely corrupted (too little extractable text).")
       if r_len < 0.6 * o_len:
           raise ValueError(f"Too much removed: retained {r_len/o_len:.1%} of text.")

       md = r.metadata or {}
       if any((md.get(k) or "").strip() for k in ("author", "title", "subject", "keywords", "creator", "producer")):
           raise ValueError("PDF metadata not fully cleared.")
       if (r.get_xml_metadata() or "").strip():
           raise ValueError("XMP/XML metadata not cleared.")

       id_re = re.compile(
           r"(@|https?://|www\.|doi\.org|\b10\.\d{4,9}/|\barxiv\b|\borcid\b|"
           r"\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b|\b\d{4}\.\d{4,5}(v\d+)?\b|\b[a-z\-]+/\d{7}(v\d+)?\b|"
           r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?\b|"
           r"\bjournal\.[a-z0-9]+\.\d{6,8}\b|\be\d{6,8}\b|\bp(one|med|bio|gen|cbi|ntd|pat)\.\d{6,8}\b)",
           re.I,
       )
       publine_re = re.compile(
           r"^\s*(citation|received|accepted|published|correspondence|corresponding author|"
           r"(academic|handling|guest)?\s*editor|©|copyright|proceedings|conference|workshop|symposium|transactions|journal|preprint|submitted)\b",
           re.I | re.M,
       )
       name_like_re = re.compile(r"\b[A-Z][a-z]{2,}\s+[A-Z][a-z]{2,}\b")
       etal_re = re.compile(r"\bet\s+al\.?\b", re.I)

       # Title must remain, and first-page front-matter (excluding the title) should be empty.
       o0, r0 = o[0], r[0]
       title_hint = (o.metadata or {}).get("title") or None
       body_y = find_body_start_y(o0)
       if body_y is None:
           body_y = o0.rect.y0 + 0.35 * o0.rect.height
       title_box = find_title_box(o0, body_start_y=body_y, title_hint=title_hint)

       if title_box is not None:
           title_words = set(w.lower() for w in re.findall(r"[A-Za-z]{4,}", o0.get_text("text", clip=title_box) or ""))
           r_title = (r0.get_text("text", clip=title_box) or "").lower()
           if title_words:
               hit = sum(1 for w in title_words if w in r_title) / len(title_words)
               if hit < 0.7:
                   raise ValueError("Title appears altered/redacted (failed title retention check).")

       if body_y is not None and title_box is not None:
           d = r0.get_text("dict") or {}
           for b in d.get("blocks", []):
               if b.get("type", 0) != 0:
                   continue
               bb = fitz.Rect(b["bbox"])
               if bb.y0 >= body_y:
                   continue
               if bb.intersects(title_box):
                   continue
               bt = []
               for line in b.get("lines", []) or []:
                   bt.append("".join(sp.get("text", "") for sp in (line.get("spans", []) or [])))
               bt = "\n".join(bt)
               if re.search(r"[A-Za-z]{2,}", bt):
                   raise ValueError("Front-matter text still present above Abstract/Intro (sidebar/author block not fully removed).")

           strip = fitz.Rect(r0.rect.x0, title_box.y1 + 1, r0.rect.x1, body_y - 1)
           if strip.y1 > strip.y0 + 2:
               strip_text = r0.get_text("text", clip=strip) or ""
               if re.search(r"[A-Za-z]{2,}", strip_text):
                   raise ValueError("Front-matter author/affiliation text still present (strip not fully redacted).")

       # Links should not contain URIs (hidden URL leakage).
       for i, page in enumerate(r):
           for link in (page.get_links() or []):
               uri = (link.get("uri") or "")
               if uri and id_re.search(uri):
                   raise ValueError(f"Link/URI leakage still present on page {i+1}")

       # Header/footer bands: only flag strong identifiers / venue boilerplate / author-like strings (avoid false positives on captions).
       for i, page in enumerate(r):
           h = page.rect.height
           top = fitz.Rect(page.rect.x0, page.rect.y0, page.rect.x1, page.rect.y0 + 0.05 * h)
           bot = fitz.Rect(page.rect.x0, page.rect.y0 + 0.95 * h, page.rect.x1, page.rect.y1)
           for clip in (top, bot):
               t = page.get_text("text", clip=clip) or ""
               if id_re.search(t) or publine_re.search(t) or name_like_re.search(t) or etal_re.search(t):
                   raise ValueError(f"Header/footer leakage still present on page {i+1}")

       # Identifier scan across ALL pages (including References).
       for i, page in enumerate(r):
           t = page.get_text("text") or ""
           if id_re.search(t):
               raise ValueError(f"Potential authorship identifier still present on page {i+1}")

       o.close(); r.close()
   ```
   - **Terminal runner constraint:** if the terminal tool only accepts **one shell command per call**, run each command in its own call (or chain with `&&` in a *single* command string). Do not paste multiple separate commands separated by newlines into one call.

## Expected Result
A redacted PDF that preserves page count and most body text, keeps the true paper title, removes/obscures author-identifying content (names, affiliations, contact/correspondence blocks, venue/acceptance statements, end-matter acknowledgements/funding/contributions/biographies/author-info sections), redacts direct identifiers (emails/URLs/DOI/arXiv/ORCID + publisher article-number IDs) anywhere they appear (including inside References), removes multi-line front-matter citation/editor/received sidebars as blocks, removes URI links, and has cleared standard + XMP/XML metadata.
