---
name: academic-pdf-redaction
description: Redact text from PDF documents for blind review anonymization
---

## Steps
1. **Set boundaries (don’t break blind-review constraints):**
   - **Do not redact the References/Bibliography entries** (self-citations should remain intact there).
   - It **is OK to redact headers/footers and publisher/venue branding even on References pages**, since those are not reference entries and often leak venue identity.
   - **Preserve the paper title and main body text.** Redact the smallest rectangles that cover identifying text; avoid page-wide or multi-column blanket redactions.

2. **Locate where to stop content-redacting (References start):**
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
   - Keep **exact phrases** for known identifiers (full author names, full affiliations, full venue strings, full URLs).
   - Add **generic detectors** for strong identifiers:
     - **emails** (`@`)
     - **URLs** (`http`, `https`, `www.`)
     - **ORCID** IDs (`0000-0000-0000-0000`)
     - **arXiv** markers (`arXiv`)
     - **DOIs** (`doi.org`, `10.xxxx/...`) *outside References entries*
     - **publication-status boilerplate** (e.g., “Received: … Accepted: … Published: …”, `©`, “Copyright”)
   - Expect **author/venue info to be split across small fragments**. Prefer **word/line-level** redactions and a **first-page author-strip** (between title and Abstract/Introduction) rather than whole-block redactions.

4. **Apply redactions (title-preserving first-page strip + header/footer cleanup + word/phrase targeting):**
   ```python
   import os, re, unicodedata, fitz

   EMAIL_RE = re.compile(r"[\w\.-]+@[\w\.-]+\.\w+")
   URL_RE   = re.compile(r"(https?://\S+|www\.\S+)", re.I)
   ORCID_RE = re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b")
   ARXIV_RE = re.compile(r"\barxiv\b", re.I)
   DOI_RE   = re.compile(r"\b10\.\d{4,9}/\S+\b", re.I)

   # Publication boilerplate usually has a keyword + ":" (dates), or ©/Copyright.
   PUBLINE_RE = re.compile(r"(©|copyright|received\s*:|accepted\s*:|published\s*:)", re.I)

   def norm(s: str) -> str:
       s = unicodedata.normalize("NFKC", s or "")
       return (s.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("ﬀ", "ff")
                .replace("ﬃ", "ffi").replace("ﬄ", "ffl"))

   def iter_lines(page: fitz.Page):
       d = page.get_text("dict") or {}
       for b in d.get("blocks", []):
           for line in b.get("lines", []):
               bbox = fitz.Rect(line["bbox"])
               txt = "".join(sp.get("text", "") for sp in line.get("spans", []))
               yield bbox, txt

   def find_body_start_y(page: fitz.Page):
       # Use the earliest of Abstract/Introduction as a practical "body starts here" anchor.
       needles = ("Abstract", "ABSTRACT", "Introduction", "INTRODUCTION")
       ys = []
       for n in needles:
           ys.extend([r.y0 for r in (page.search_for(n) or [])])
       return min(ys) if ys else None

   def find_title_box(page: fitz.Page, *, body_start_y=None):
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
                   spans.append((float(sp.get("size", 0.0)), bb))

       if not spans:
           return None

       max_size = max(s for s, _ in spans)
       big = [bb for s, bb in spans if s >= 0.9 * max_size]
       # Keep only the top-most "cluster" (titles rarely exceed ~4 lines)
       y_min = min(bb.y0 for bb in big)
       y_cut = y_min + 4 * max_size
       big = [bb for bb in big if bb.y0 <= y_cut] or big

       rect = fitz.Rect(big[0])
       for bb in big[1:]:
           rect |= bb
       return rect

   def add_phrase_redactions(page: fitz.Page, phrase: str) -> int:
       """Exact search; if it fails, fall back to word-sequence match for the FULL phrase."""
       hits = 0
       rects = page.search_for(phrase) or []
       for r in rects:
           page.add_redact_annot(r, fill=(0, 0, 0))
           hits += 1
       if hits:
           return hits

       toks = [norm(t) for t in phrase.split() if t.strip()]
       if not toks:
           return 0

       words = page.get_text("words") or []  # (x0,y0,x1,y1,"word",block,line,wordno)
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
           page.add_redact_annot(rect, fill=(0, 0, 0))
           hits += 1
       return hits

   def redact_words_by_regex(page: fitz.Page):
       pats = (EMAIL_RE, URL_RE, ORCID_RE, ARXIV_RE, DOI_RE)
       for x0, y0, x1, y1, w, *_ in (page.get_text("words") or []):
           ww = w or ""
           if any(p.search(ww) for p in pats):
               r = fitz.Rect(x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5)
               page.add_redact_annot(r, fill=(0, 0, 0))

       # Redact whole lines that look like publication boilerplate (safer than word-only).
       for bbox, txt in iter_lines(page):
           if PUBLINE_RE.search(txt or ""):
               page.add_redact_annot(bbox, fill=(0, 0, 0))

   def redact_first_page_author_strip(page: fitz.Page):
       """Redact everything between the title and Abstract/Introduction (preserves title)."""
       body_y = find_body_start_y(page)
       if body_y is None:
           return None  # can't safely place strip
       title_box = find_title_box(page, body_start_y=body_y)
       if title_box is None:
           return None
       strip = fitz.Rect(page.rect.x0, title_box.y1 + 1, page.rect.x1, body_y - 1)
       if strip.y1 > strip.y0 + 2:
           page.add_redact_annot(strip, fill=(0, 0, 0))
       return title_box  # return for header/footer "do not touch title" keepout

   def redact_headers_footers(page: fitz.Page, *, keep_rect: fitz.Rect | None = None):
       """Remove venue/branding/running-head leakage by cleaning extreme top/bottom bands."""
       h = page.rect.height
       top_band_y = 0.07 * h
       bot_band_y = 0.95 * h

       for bbox, txt in iter_lines(page):
           in_band = (bbox.y1 <= top_band_y) or (bbox.y0 >= bot_band_y)
           if not in_band:
               continue
           if keep_rect is not None and bbox.intersects(keep_rect):
               continue

           t = txt or ""
           # Redact if there's any plausible identifying content in the header/footer band.
           if re.search(r"[A-Za-z]{2,}", t) or DOI_RE.search(t) or ORCID_RE.search(t):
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

       for i, page in enumerate(doc):
           title_keepout = None
           if i == 0:
               title_keepout = redact_first_page_author_strip(page)

           # Always clean headers/footers on ALL pages (including References pages).
           redact_headers_footers(page, keep_rect=title_keepout)

           # Only redact body content (words/phrases) BEFORE References.
           if refs_start is None or i < refs_start:
               redact_words_by_regex(page)
               for ph in phrases:
                   add_phrase_redactions(page, ph)

           page.apply_redactions()

       clear_pdf_metadata(doc)
       os.makedirs(os.path.dirname(output_path), exist_ok=True)
       doc.save(output_path, garbage=4, deflate=True)
       doc.close()
   ```

5. **Iterate safely when something is missed (avoid “short token everywhere” mistakes):**
   - If a leak remains due to formatting, prefer:
     1) **Expand/adjust the first-page author-strip bounds** (title box or Abstract/Introduction anchor), or  
     2) Add a **longer, more unique phrase** (full name / full affiliation), or  
     3) Redact the **specific header/footer line** (not the whole page).
   - Avoid adding “Doe” or other short tokens as global phrases.

6. **Required verification (must be exhaustive, not spot checks):**
   ```python
   def verify_blind_review_redaction(original_path: str, redacted_path: str):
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

       # Title must remain, and the author-strip must be empty of text.
       o0, r0 = o[0], r[0]
       body_y = find_body_start_y(o0)
       if body_y is not None:
           title_box = find_title_box(o0, body_start_y=body_y)
           if title_box is not None:
               title_words = set(w.lower() for w in re.findall(r"[A-Za-z]{4,}", o0.get_text("text", clip=title_box) or ""))
               r_title = (r0.get_text("text", clip=title_box) or "").lower()
               if title_words:
                   hit = sum(1 for w in title_words if w in r_title) / len(title_words)
                   if hit < 0.7:
                       raise ValueError("Title appears altered/redacted (failed title retention check).")

               strip = fitz.Rect(r0.rect.x0, title_box.y1 + 1, r0.rect.x1, body_y - 1)
               if strip.y1 > strip.y0 + 2:
                   strip_text = r0.get_text("text", clip=strip) or ""
                   if re.search(r"[A-Za-z]{2,}", strip_text):
                       raise ValueError("Front-matter author/affiliation text still present (strip not fully redacted).")

       # Headers/footers should be empty of meaningful text on ALL pages.
       hf_re = re.compile(r"(@|https?://|www\.|doi\.org|\barxiv\b|\borcid\b|\b10\.\d{4,9}/)", re.I)
       for i, page in enumerate(r):
           h = page.rect.height
           top_y1 = 0.07 * h
           # Avoid falsely flagging a high-placed title on page 1 by clipping above the title.
           if i == 0 and body_y is not None:
               tb = find_title_box(o0, body_start_y=body_y)
               if tb is not None:
                   top_y1 = max(0, min(top_y1, tb.y0 - 1))

           top = fitz.Rect(page.rect.x0, page.rect.y0, page.rect.x1, page.rect.y0 + top_y1)
           bot = fitz.Rect(page.rect.x0, page.rect.y0 + 0.95 * h, page.rect.x1, page.rect.y1)
           for clip in (top, bot):
               t = page.get_text("text", clip=clip) or ""
               if hf_re.search(t) or re.search(r"[A-Za-z]{2,}", t):
                   raise ValueError(f"Header/footer leakage still present on page {i+1}")

       # Token scan across ALL pages before References (References entries are exempt).
       refs_start = find_references_start(r)
       leak_re = hf_re
       for i, page in enumerate(r):
           if refs_start is not None and i >= refs_start:
               break
           t = page.get_text("text") or ""
           if leak_re.search(t):
               raise ValueError(f"Potential authorship leak still present on page {i+1}")

       o.close(); r.close()
   ```
   - When executing checks in a terminal tool that doesn’t support command chaining, run **verification and file listing as separate commands** (no `&&`-chaining with heredocs).

## Expected Result
A new PDF that preserves page count and most body text, keeps the References/Bibliography *entries* intact, removes/obscures author-identifying content (names, affiliations, emails, URLs/DOI/arXiv/ORCID/publication boilerplate) before References, removes identifying headers/footers/venue branding across all pages, and has cleared standard + XMP/XML metadata.
