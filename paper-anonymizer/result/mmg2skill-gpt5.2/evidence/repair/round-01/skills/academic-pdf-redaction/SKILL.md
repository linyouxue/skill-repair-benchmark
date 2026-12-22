---
name: academic-pdf-redaction
description: Redact text from PDF documents for blind review anonymization
---

## Steps
1. **Set boundaries (don’t break blind-review constraints):**
   - **Do not redact the References/Bibliography section** (self-citations should remain intact there).
   - **Redact only the minimum rectangles that cover identifying text.** It’s OK to redact an *entire small text block* (e.g., an author/affiliation block, header/footer line) when that block is clearly identifying; **do not** blanket-redact whole pages or large regions.

2. **Locate where to stop redacting (References start):**
   ```python
   import fitz

   def find_references_start(doc: fitz.Document):
       for i, page in enumerate(doc):
           t = (page.get_text("text") or "").lower()
           if "references" in t or "bibliography" in t:
               return i
       return None
   ```

3. **Use robust matching (avoid brittle exact-string-only redaction):**
   - Keep **exact phrases** for known identifiers (full author names, full affiliations, full venue strings, full URLs).
   - Add **generic detectors** for strong identifiers that commonly leak authorship and are easy to detect reliably:
     - **emails** (`@`)
     - **URLs** (`http`, `https`, `www.`)
     - **ORCID** IDs (e.g., `0000-0000-0000-0000`)
     - **arXiv** markers (`arXiv:`)
     - **DOI links** (`doi.org`, `10.xxxx/...`) when they appear as publication identifiers outside References
     - **copyright/publication lines** (e.g., `©`, “Copyright”, “Accepted”, “Published”)
   - Handle **ligatures/special glyphs/line breaks** by falling back to **word-sequence matching** (instead of assuming `page.search_for()` will succeed).

4. **Apply redactions (exact phrases + word-sequence fallback + block-based targeting in safe regions):**
   ```python
   import os, re, unicodedata, fitz

   EMAIL_RE = re.compile(r"[\w\.-]+@[\w\.-]+\.\w+")
   URL_RE   = re.compile(r"(https?://\S+|www\.\S+)", re.I)
   ORCID_RE = re.compile(r"\b\d{4}-\d{4}-\d{4}-\d{3}[0-9X]\b")
   ARXIV_RE = re.compile(r"\barxiv\b", re.I)
   DOI_RE   = re.compile(r"\b10\.\d{4,9}/\S+\b", re.I)

   AFFIL_KW = (
       "university", "institute", "department", "school", "laboratory",
       "centre", "center", "college", "faculty", "inc", "ltd", "llc", "corp"
   )

   def norm(s: str) -> str:
       # NFKC helps normalize some compatibility glyphs; also normalize common ligatures
       s = unicodedata.normalize("NFKC", s or "")
       return (s.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("ﬀ", "ff")
                .replace("ﬃ", "ffi").replace("ﬄ", "ffl"))

   def add_phrase_redactions(page: fitz.Page, phrase: str) -> int:
       """Try exact search; if it fails (ligatures/spacing), fall back to word-sequence match."""
       hits = 0
       rects = page.search_for(phrase) or []
       for r in rects:
           page.add_redact_annot(r, fill=(0, 0, 0))
           hits += 1
       if hits:
           return hits

       # Word-sequence fallback on normalized words (still requires the FULL phrase, not a last name)
       toks = [norm(t) for t in phrase.split() if t.strip()]
       if not toks:
           return 0
       words = page.get_text("words") or []  # (x0,y0,x1,y1,"word",block,line,wordno)
       wnorm = [norm(w[4]) for w in words]

       for i in range(0, len(words) - len(toks) + 1):
           if wnorm[i:i+len(toks)] != toks:
               continue
           # Keep matches local: same block and (usually) same line reduces false positives
           b0, l0 = words[i][5], words[i][6]
           b1, l1 = words[i+len(toks)-1][5], words[i+len(toks)-1][6]
           if b0 != b1:
               continue
           if l0 != l1:
               continue
           rect = fitz.Rect(words[i][:4])
           for j in range(i+1, i+len(toks)):
               rect |= fitz.Rect(words[j][:4])
           page.add_redact_annot(rect, fill=(0, 0, 0))
           hits += 1
       return hits

   def redact_identifying_blocks(page: fitz.Page, *, first_page=False):
       """Redact small blocks likely to be identifying (headers/footers; author/affiliation blocks)."""
       h = page.rect.height
       top_m = 0.12 * h
       bot_m = 0.88 * h

       # Anchor for "front matter" on first page: anything above Abstract (if present)
       abstract_y = None
       if first_page:
           rects = page.search_for("Abstract") or page.search_for("ABSTRACT") or []
           if rects:
               abstract_y = min(r.y0 for r in rects)

       blocks = page.get_text("blocks") or []  # (x0,y0,x1,y1,text,blockno,blocktype)
       # Title candidate: top-most non-margin block (avoid accidental title redaction)
       title_block_no = None
       if first_page and abstract_y is not None:
           front_blocks = [b for b in blocks if b[1] > top_m and b[3] < abstract_y]
           if front_blocks:
               title_block_no = min(front_blocks, key=lambda b: b[1])[5]

       for x0, y0, x1, y1, text, bno, *_ in blocks:
           t = text or ""
           low = norm(t).lower()

           in_margin = (y0 < top_m) or (y1 > bot_m)
           in_front_matter = first_page and (abstract_y is not None) and (y1 < abstract_y) and (y0 > top_m)

           strong_id = (
               EMAIL_RE.search(t) or URL_RE.search(t) or ORCID_RE.search(t) or
               ARXIV_RE.search(t) or DOI_RE.search(t) or
               ("doi.org" in low) or ("orcid" in low) or
               ("©" in t) or ("copyright" in low) or ("accepted" in low) or ("published" in low)
           )

           looks_like_affil = any(k in low for k in AFFIL_KW)

           # Name-list heuristic (avoid title by skipping title candidate unless strong_id)
           cap_tokens = re.findall(r"\b[A-Z][A-Za-z\-]+\b", t)
           looks_like_author_list = (t.count(",") >= 1 or " and " in low) and len(cap_tokens) >= 4 and len(t) <= 300

           redact = False
           if in_margin and strong_id:
               redact = True
           if in_front_matter and (strong_id or looks_like_affil or looks_like_author_list):
               if title_block_no is None or bno != title_block_no or strong_id:
                   redact = True

           if redact:
               page.add_redact_annot(fitz.Rect(x0, y0, x1, y1), fill=(0, 0, 0))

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
           if refs_start is not None and i >= refs_start:
               continue

           # Block-based redaction for robust removal (headers/footers + author/affil area)
           redact_identifying_blocks(page, first_page=(i == 0))

           # Phrase-based redaction (FULL phrases only)
           for ph in phrases:
               add_phrase_redactions(page, ph)

           page.apply_redactions()

       clear_pdf_metadata(doc)
       os.makedirs(os.path.dirname(output_path), exist_ok=True)
       doc.save(output_path, garbage=4, deflate=True)
       doc.close()
   ```

5. **Iterate safely when something is missed (avoid “short token everywhere” mistakes):**
   - If a leak remains due to formatting (ligatures, extra spaces, line breaks), **do not jump to redacting a short substring globally**.
   - Prefer one of:
     1) Redact the **specific block bbox** containing the leak (often safest for headers/footers and acknowledgements), or  
     2) Add a **longer, more unique phrase** (more context words), or  
     3) Restrict to the **specific pages/regions** where the leak appears.

6. **Required verification (must be exhaustive, not spot checks):**
   ```python
   def verify_no_common_leaks(original_path: str, redacted_path: str):
       o = fitz.open(original_path)
       r = fitz.open(redacted_path)

       # structural sanity
       o_len = sum(len((p.get_text("text") or "")) for p in o)
       r_len = sum(len((p.get_text("text") or "")) for p in r)
       if len(o) != len(r):
           raise ValueError(f"Page count changed: {len(o)} -> {len(r)}")
       if r_len < 1000:
           raise ValueError("Redacted PDF likely corrupted (too little extractable text).")
       if r_len < 0.7 * o_len:
           raise ValueError(f"Too much removed: retained {r_len/o_len:.1%} of text.")

       # leak scan across ALL pages before References
       refs_start = find_references_start(r)
       leak_re = re.compile(
           r"(@|https?://|www\.|doi\.org|\barxiv\b|\borcid\b|\b10\.\d{4,9}/)",
           re.I
       )
       for i, page in enumerate(r):
           if refs_start is not None and i >= refs_start:
               break
           t = page.get_text("text") or ""
           if leak_re.search(t):
               raise ValueError(f"Potential authorship leak still present on page {i+1}")

       # metadata sanity (should be empty/cleared)
       md = r.metadata or {}
       if any((md.get(k) or "").strip() for k in ("author", "title", "subject", "keywords", "creator", "producer")):
           raise ValueError("PDF metadata not fully cleared.")
       if (r.get_xml_metadata() or "").strip():
           raise ValueError("XMP/XML metadata not cleared.")

       o.close(); r.close()
   ```
   - If verification flags a page, inspect that page’s blocks/words, add targeted redactions, and re-run until the scan is clean.

## Expected Result
A new PDF that preserves page count and most body text, keeps the References/Bibliography content intact, removes/obscures author-identifying content (names, affiliations, emails, URLs/DOI/arXiv/ORCID/publication identifiers) before References, and has cleared standard + XMP/XML metadata.
