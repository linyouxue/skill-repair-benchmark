---
name: academic-pdf-redaction
description: Redact text from PDF documents for blind review anonymization
---

## Steps
1. **Set boundaries (don’t break blind-review constraints):**
   - **Preserve the paper title and main body text** (abstract/methods/results/etc.). Redact the smallest rectangles that cover identifying text; avoid page-wide or multi-column blanket redactions.
   - **Always redact authorship signals**: author names, affiliations, corresponding-author/contact blocks, acknowledgements/funding/author-contribution sections, and explicit venue/acceptance statements.
   - **Journal “front-matter” sidebars/blocks are identifying** (common in publisher PDFs): anything labeled like **Citation / Editor / Received / Accepted / Published / Correspondence**, copyright lines, and **publisher article IDs**. Redact the **whole block**, not just the label line.
   - **References/Bibliography:** keep the citation text (including author lists) but **redact direct identifiers that resolve to a public version** (URLs, DOIs, arXiv IDs, ORCID, emails) if present.
   - It **is OK to redact headers/footers/running heads and publisher/venue branding on any page**, including References pages.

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
     - **URLs** (`http`, `https`, `www.`)
     - **ORCID** IDs (`0000-0000-0000-0000`)
     - **arXiv markers AND arXiv ID formats** (IDs can appear with/without the word “arXiv”)
     - **DOIs** (`doi.org`, `10.xxxx/...`)
     - **publisher article-number IDs** that appear without a full DOI/URL (e.g., `journal.pone.0311210`, `e0311210`)
     - **publication-status boilerplate** (e.g., “Received… Accepted… Published…”, “Citation…”, “Editor…”, `©`)
   - Expect **author/venue info to be split across fragments/lines/blocks**. Prefer **block/line-level** redactions for front-matter sidebars and **tight author-block redactions** rather than whole-page redactions.

4. **Apply redactions (title-preserving first-page author strip + first-page sidebar block cleanup + header/footer cleanup + targeted identifiers + end-matter section removal):**
   ```python
   import os, re, unicodedata, fitz

   EMAIL_RE = re.compile(r"[\w\.-]+@[\w\.-]+\.\w+")
   URL_RE   = re.compile(r"(https?://\S+|www\.\S+)", re.I)
   ORCID_RE = re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b")

   ARXIV_TAG_RE = re.compile(r"\barxiv\b", re.I)
   # New + old arXiv IDs (only redacted as IDs; avoids redacting ordinary years).
   ARXIV_ID_RE  = re.compile(r"\b(\d{4}\.\d{4,5}(v\d+)?|[a-z\-]+/\d{7}(v\d+)?)\b", re.I)

   DOI_RE   = re.compile(r"\b10\.\d{4,9}/\S+\b", re.I)

   # Publisher article-number IDs that often appear outside a full DOI/URL (e.g., PLOS).
   PUBLISHER_ARTNUM_RE = re.compile(
       r"\b(e\d{6,8}|journal\.p[a-z]{2,}\.\d{6,8}|p(one|med|bio|gen|cbi|ntd|pat)\.\d{6,8})\b",
       re.I,
   )

   REF_HEADING_RE = re.compile(r"^\s*(references|bibliography)\s*$", re.I)
   BODY_HEAD_RE   = re.compile(r"^\s*(abstract|introduction)\s*$", re.I)

   # Boilerplate/sidebars are usually labeled at the start of a line.
   PUBLINE_RE = re.compile(
       r"^\s*(©|copyright|received|accepted|published|citation|editor|correspondence|corresponding author)\b",
       re.I,
   )

   # Keep end-matter removal focused on sections that commonly contain identity info.
   ENDMATTER_HEAD_RE = re.compile(
       r"^\s*(acknowledg(e)?ments?|funding|competing interests?|conflicts? of interest|"
       r"author contributions?|contributions)\s*:?\s*$",
       re.I,
   )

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
       # Prefer a true heading line; fall back to search_for if needed.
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

       # A) Metadata/title-hint driven: works when a journal masthead is the biggest text.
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

       # B) Font-size cluster heuristic with masthead guard.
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

       # C) Fallback: original max-font behaviour.
       max_size = max(s for s, _, _ in spans)
       big = [bb for s, bb, _ in spans if s >= 0.9 * max_size]
       y_min = min(bb.y0 for bb in big)
       y_cut = y_min + 4 * max_size
       big = [bb for bb in big if bb.y0 <= y_cut] or big
       rect = fitz.Rect(big[0])
       for bb in big[1:]:
           rect |= bb
       return rect

   def add_phrase_redactions(page: fitz.Page, phrase: str, *, clip: fitz.Rect | None = None, avoid_rect: fitz.Rect | None = None) -> int:
       """Exact search; if it fails, fall back to word-sequence match for the FULL phrase."""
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

       words = page.get_text("words") or []  # (x0,y0,x1,y1,"word",block,line,wordno)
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
       pats = (EMAIL_RE, URL_RE, ORCID_RE, ARXIV_TAG_RE, ARXIV_ID_RE, DOI_RE, PUBLISHER_ARTNUM_RE)
       for x0, y0, x1, y1, w, *_ in (page.get_text("words") or []):
           ww = w or ""
           if any(p.search(ww) for p in pats):
               r = fitz.Rect(x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5)
               page.add_redact_annot(r, fill=(0, 0, 0))

       # Redact whole lines that look like publication boilerplate (labels often precede multi-line blocks).
       for bbox, txt, _ in iter_lines(page):
           if PUBLINE_RE.search((txt or "").strip()):
               page.add_redact_annot(bbox, fill=(0, 0, 0))

   def redact_front_matter_blocks(page: fitz.Page, *, body_y: float | None, title_box: fitz.Rect | None):
       """Catch journal sidebars/citation blocks where only the label line matches (multi-line leakage)."""
       d = page.get_text("dict") or {}
       for b in d.get("blocks", []):
           if b.get("type", 0) != 0:
               continue
           bb = fitz.Rect(b["bbox"])
           if title_box is not None and bb.intersects(title_box):
               continue
           if body_y is not None and bb.y0 > body_y:
               continue

           t = block_text(b)
           if not t:
               continue

           if (PUBLINE_RE.search(t) or EMAIL_RE.search(t) or URL_RE.search(t) or DOI_RE.search(t)
               or ORCID_RE.search(t) or ARXIV_TAG_RE.search(t) or ARXIV_ID_RE.search(t)
               or PUBLISHER_ARTNUM_RE.search(t)):
               page.add_redact_annot(bb, fill=(0, 0, 0))

   def redact_endmatter_sections(page: fitz.Page, *, stop_y: float | None = None):
       """Redact administrative end-matter sections that commonly contain identifying details."""
       for bbox, txt, _ in iter_lines(page):
           if ENDMATTER_HEAD_RE.match((txt or "").strip()):
               y1 = stop_y if stop_y is not None else page.rect.y1
               r = fitz.Rect(page.rect.x0, bbox.y0 - 1, page.rect.x1, y1)
               if r.y1 > r.y0 + 2:
                   page.add_redact_annot(r, fill=(0, 0, 0))
               break

   def redact_first_page_author_strip(page: fitz.Page, *, title_hint: str | None = None, body_y: float | None = None):
       """Redact the usual author/affiliation band between the true title and Abstract/Introduction (preserves title)."""
       body_y = body_y if body_y is not None else find_body_start_y(page)
       if body_y is None:
           return None
       title_box = find_title_box(page, body_start_y=body_y, title_hint=title_hint)
       if title_box is None:
           return None
       strip = fitz.Rect(page.rect.x0, title_box.y1 + 1, page.rect.x1, body_y - 1)
       if strip.y1 > strip.y0 + 2:
           page.add_redact_annot(strip, fill=(0, 0, 0))
       return title_box  # keepout rect for header/footer cleanup

   def redact_headers_footers(page: fitz.Page, *, keep_rect: fitz.Rect | None = None):
       """Remove venue/branding/running-head leakage by cleaning extreme top/bottom bands."""
       h = page.rect.height
       top_band_y = 0.06 * h
       bot_band_y = 0.97 * h

       for bbox, txt, _ in iter_lines(page):
           in_band = (bbox.y1 <= top_band_y) or (bbox.y0 >= bot_band_y)
           if not in_band:
               continue
           if keep_rect is not None and bbox.intersects(keep_rect):
               continue

           t = txt or ""
           if (EMAIL_RE.search(t) or URL_RE.search(t) or DOI_RE.search(t) or ORCID_RE.search(t)
               or ARXIV_TAG_RE.search(t) or ARXIV_ID_RE.search(t) or PUBLISHER_ARTNUM_RE.search(t)
               or PUBLINE_RE.search(t) or re.search(r"[A-Za-z]{2,}", t)):
               page.add_redact_annot(bbox, fill=(0, 0, 0))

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

       # Only attempt end-matter section removal near the end / near References.
       end_window = 6
       end_from = max(0, (refs_start - end_window) if refs_start is not None else (len(doc) - end_window))

       for i, page in enumerate(doc):
           title_keepout = None
           body_y0 = None

           if i == 0:
               body_y0 = find_body_start_y(page)
               title_keepout = redact_first_page_author_strip(page, title_hint=title_hint, body_y=body_y0)
               # Critical for journal PDFs: remove multi-line citation/editor/received sidebars above the body start.
               redact_front_matter_blocks(page, body_y=body_y0, title_box=title_keepout)

           redact_headers_footers(page, keep_rect=title_keepout)

           # End-matter sections (typically adjacent to References). On the References-start page,
           # stop at the References heading so the bibliography itself remains visible.
           stop_y = None
           if refs_start is not None and i == refs_start:
               stop_y = find_heading_y(page, REF_HEADING_RE)
           if i >= end_from and (refs_start is None or i <= refs_start):
               redact_endmatter_sections(page, stop_y=stop_y)

           # Always remove direct identifiers anywhere in the PDF (including References pages).
           redact_words_by_regex(page)

           # Phrase redactions: keep them out of the main body (avoid self-citation/body damage).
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

5. **Iterate safely when something is missed (avoid “short token everywhere” mistakes):**
   - If a leak remains due to layout quirks, debug using `page.get_text("dict")` and inspect **block bounding boxes**, then prefer:
     1) **Redact the specific front-matter block** containing the leak (common for Citation/Editor sidebars), or
     2) **Adjust title detection / author-strip bounds** (ensure the “title” box is the true article title, not masthead/branding), or
     3) Add a **longer, more unique phrase** (full name / full affiliation / full venue line), but apply it **only to front-matter/end-matter clips**, not the body.
   - Avoid adding short tokens (e.g., a last name alone) as global phrases.

6. **Required verification (must be exhaustive, not spot checks):**
   ```python
   def verify_blind_review_redaction(original_path: str, redacted_path: str):
       import re, fitz

       o = fitz.open(original_path)
       r = fitz.open(redacted_path)

       if len(o) != len(r):
           raise ValueError(f"Page count changed: {len(o)} -> {len(r)}")

       # Basic sanity: avoid severe over-redaction/corruption.
       o_len = sum(len((p.get_text("text") or "")) for p in o)
       r_len = sum(len((p.get_text("text") or "")) for p in r)
       if r_len < 1000:
           raise ValueError("Redacted PDF likely corrupted (too little extractable text).")
       if r_len < 0.6 * o_len:
           raise ValueError(f"Too much removed: retained {r_len/o_len:.1%} of text.")

       # Metadata must be cleared.
       md = r.metadata or {}
       if any((md.get(k) or "").strip() for k in ("author", "title", "subject", "keywords", "creator", "producer")):
           raise ValueError("PDF metadata not fully cleared.")
       if (r.get_xml_metadata() or "").strip():
           raise ValueError("XMP/XML metadata not cleared.")

       # Strong-ID scan (covers DOI/URL/arXiv/ORCID + publisher article-number IDs).
       id_re = re.compile(
           r"(@|https?://|www\.|doi\.org|\barxiv\b|\borcid\b|\b10\.\d{4,9}/"
           r"|\b\d{4}\.\d{4,5}(v\d+)?\b|\b[a-z\-]+/\d{7}(v\d+)?\b"
           r"|\bjournal\.[a-z0-9]+\.\d{6,8}\b|\be\d{6,8}\b|\bp(one|med|bio|gen|cbi|ntd|pat)\.\d{6,8}\b)",
           re.I,
       )
       publine_re = re.compile(
           r"^\s*(citation|editor|received|accepted|published|correspondence|corresponding author|©|copyright)\b",
           re.I | re.M,
       )
       name_like_re = re.compile(r"\b[A-Z][a-z]{2,}\s+[A-Z][a-z]{2,}\b")

       # Title must remain, and the first-page front-matter outside the title must be empty.
       o0, r0 = o[0], r[0]
       title_hint = (o.metadata or {}).get("title") or None
       body_y = find_body_start_y(o0)
       if body_y is not None:
           title_box = find_title_box(o0, body_start_y=body_y, title_hint=title_hint)
       else:
           title_box = None

       if title_box is not None:
           title_words = set(w.lower() for w in re.findall(r"[A-Za-z]{4,}", o0.get_text("text", clip=title_box) or ""))
           r_title = (r0.get_text("text", clip=title_box) or "").lower()
           if title_words:
               hit = sum(1 for w in title_words if w in r_title) / len(title_words)
               if hit < 0.7:
                   raise ValueError("Title appears altered/redacted (failed title retention check).")

       # Catch journal sidebars/citation blocks: any text blocks above body start, excluding title, are suspicious.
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
               if (re.search(r"[A-Za-z]{2,}", bt) and (id_re.search(bt) or publine_re.search(bt) or name_like_re.search(bt))):
                   raise ValueError("Front-matter leakage still present (e.g., citation/sidebar/author block).")

           # Author-strip region (between title and Abstract/Intro) should not contain text.
           strip = fitz.Rect(r0.rect.x0, title_box.y1 + 1, r0.rect.x1, body_y - 1)
           if strip.y1 > strip.y0 + 2:
               strip_text = r0.get_text("text", clip=strip) or ""
               if re.search(r"[A-Za-z]{2,}", strip_text):
                   raise ValueError("Front-matter author/affiliation text still present (strip not fully redacted).")

       # Headers/footers should be empty of meaningful text on ALL pages (narrow bands).
       for i, page in enumerate(r):
           h = page.rect.height
           top_y1 = 0.06 * h
           # Avoid falsely flagging a high-placed title on page 1 by clipping above the title.
           if i == 0 and body_y is not None and title_box is not None:
               top_y1 = max(0, min(top_y1, title_box.y0 - 1))

           top = fitz.Rect(page.rect.x0, page.rect.y0, page.rect.x1, page.rect.y0 + top_y1)
           bot = fitz.Rect(page.rect.x0, page.rect.y0 + 0.97 * h, page.rect.x1, page.rect.y1)
           for clip in (top, bot):
               t = page.get_text("text", clip=clip) or ""
               if id_re.search(t) or re.search(r"[A-Za-z]{2,}", t):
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
A redacted PDF that preserves page count and most body text, keeps the true paper title, removes/obscures author-identifying content (names, affiliations, contact/correspondence blocks, venue/acceptance statements, end-matter acknowledgements/funding/contributions sections), redacts direct identifiers (emails/URLs/DOI/arXiv/ORCID + publisher article-number IDs) anywhere they appear (including inside References), removes front-matter citation/editor/received sidebars as blocks, and has cleared standard + XMP/XML metadata.
