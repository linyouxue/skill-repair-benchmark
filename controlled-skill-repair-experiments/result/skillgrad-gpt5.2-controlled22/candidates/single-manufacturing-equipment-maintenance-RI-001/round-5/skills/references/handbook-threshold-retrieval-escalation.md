# Handbook threshold retrieval escalation (numeric limits)

Use this when a question’s compliance logic depends on a **handbook-derived numeric limit** (°C, °C/s, seconds, margin) and an initial PDF text search did not find an explicit number.

Goal: avoid the failure mode “set limit to null and proceed”, which can silently empty failing/violating-run lists.

## 1) Two-phase retrieval algorithm

### Phase A — initial text extraction (fast path)
1. Extract text per page.
2. Search for the concept term and common unit patterns near it.

Runnable code:

```python
import re
from pathlib import Path
from pypdf import PdfReader

NUM_UNIT = re.compile(r"(?P<val>\d+(?:\.\d+)?)\s*(?P<unit>°?C|C|°C/s|C/s|s|sec|seconds)")

def page_texts(pdf_path: str):
    r = PdfReader(pdf_path)
    for i, p in enumerate(r.pages, start=1):
        yield i, (p.extract_text() or "")

def find_hits(pdf_path: str, patterns):
    hits = []
    for i, txt in page_texts(pdf_path):
        low = txt.lower()
        for pat in patterns:
            if pat in low:
                # collect a small window around the first occurrence
                j = low.find(pat)
                window = txt[max(0, j-200): j+400]
                nums = [m.groupdict() for m in NUM_UNIT.finditer(window)]
                hits.append({"page": i, "term": pat, "window": window, "nums": nums})
    return hits

patterns = ["peak temperature", "peak", "maximum temperature", "ramp", "°c/s", "time above liquidus", "tal", "liquidus"]
# hits = find_hits("/app/data/handbook.pdf", patterns)
# print(hits[:2])
```

Runtime branch (success vs missing):
- If you can quote a sentence containing both the concept and the number, store the number and its page reference in your config and continue.
- If no numeric candidate is found, proceed to Phase B.

### Phase B — escalation search + non-text content checks
Escalate retrieval before allowing `null`:

1. **Broaden synonyms / notations** (search terms list below).
2. **Search by related concepts** that may encode the same constraint (e.g., “margin above liquidus” implies peak requirement).
3. **Scan likely sections**: thermal profile overview, peak guidance, “typical profile”, process window tables, component damage/overheat warnings.
4. If the text layer appears incomplete (few hits, missing figure captions), **render candidate pages to images** and read labeled values from figures/tables.

Runnable code (term expansion + targeted page selection):

```python
def expanded_terms(concept: str):
    concept = concept.lower().strip()
    if concept == "peak":
        return [
            "peak temperature", "tp", "t_p", "max product temperature",
            "maximum product temperature", "max temperature", "overheat",
            "component damage", "reflow temperature", "process window",
            "margin above liquidus", "above liquidus", "peak guidance",
        ]
    if concept == "ramp":
        return ["ramp", "slope", "heating rate", "°c/s", "c/s", "deg c per sec"]
    return [concept]

# Example: terms = expanded_terms("peak")
```

Runtime branch (text layer sufficient?):
- If Phase A returns many pages of coherent text but still no number, focus on **tables** and **“process window”** language.
- If Phase A returns sparse/garbled text, assume important content may be in **figures**; render pages.

Runnable code (PDF page rendering):

```python
from pdf2image import convert_from_path

def render_pages(pdf_path: str, pages, dpi=200, out_dir="/tmp/handbook_pages"):
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    images = convert_from_path(pdf_path, dpi=dpi, first_page=min(pages), last_page=max(pages))
    # pdf2image returns a contiguous range; map them back to page numbers
    for offset, img in enumerate(images):
        page_num = min(pages) + offset
        if page_num in set(pages):
            fp = Path(out_dir) / f"page_{page_num}.png"
            img.save(fp)
            yield str(fp)

# Example usage:
# candidate_pages = [p for p,_ in page_texts("/app/data/handbook.pdf") if p <= 10]  # choose based on Phase A hits
# for img_path in render_pages("/app/data/handbook.pdf", candidate_pages):
#     print("rendered", img_path)
```

## 2) “Stop-or-proceed” gate (prevents silently empty failures)

After Phase B, decide:

Runtime branch:
- **Found numeric limit**: set it in config and proceed with compliance calculations.
- **Still not found**: do **not** compute or emit dependent “violating/failing” lists as if the threshold were absent.
  - Preferred: stop and explicitly report: `"handbook_limit_not_found_after_escalation": true` (or equivalent mechanism permitted by the task).
  - If you must produce schema-only output: keep the missing limit field as `null` and set compliance to conservative failure/unknown per spec, but do not let lists become empty *because* the limit is null.

Runnable gate helper:

```python
def require_limit_or_stop(limit_value, limit_name: str):
    if limit_value is None:
        raise RuntimeError(f"Blocking dependency: {limit_name} not found after escalation")

# Example:
# require_limit_or_stop(cfg["limits"]["required_min_peak_c"], "required_min_peak_c")
```

## 3) Verification (must do) + corrective action

Verification step:
1. For each question/metric, print a one-line summary of extracted numeric limits (name, value, page).
2. Confirm no prompt-implied limit remains `None`.

Corrective action on failure:
- If any required limit is `None`, return to Phase B and broaden terms further, then render a wider page range around the strongest concept hits (e.g., pages where “typical profile” or “process window” appears). Only once you have exhausted these steps may you emit a “not found after escalation” stop.
