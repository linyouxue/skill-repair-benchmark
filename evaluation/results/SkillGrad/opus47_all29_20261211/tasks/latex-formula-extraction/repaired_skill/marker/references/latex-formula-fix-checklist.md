# LaTeX formula fix checklist

Use this chapter when the task asks you to emit both the extracted LaTeX
formulas **and** a block of fixed versions for any problematic ones. The
executor has failed in **both directions** on this task family: once by
running one visual pass, concluding "no issues", and emitting only the
originals block (under-fix); once by emitting spurious fixes for
equations where the rewrite was mathematically identical or was a
physics/normalization correction (over-fix); and once more by reading
only the narrow typo-only clause of a prompt that also contained an
explicit permission phrase ("bracket processing, follow common
mathematical conversion") and then under-emitting. All three failures
share one root cause: **the prompt's scope clause was not read as a
whole.** This chapter forces a three-outcome scope decision first, then a
per-formula enumeration, then a mismatch-backed verification.

## When to run this

Trigger: the prompt mentions "fixed", "corrected", "cleaned up", or
otherwise asks for two blocks where the second depends on defects in the
first. If the prompt asks only for extraction, skip this chapter.

## Step 1 — Classify the prompt's scope BEFORE looking at any formula

The scope decision determines whether a shape-match is sufficient or must
be backed by an OCR/typographic mismatch. The classifier returns one of
three labels plus, for `mixed`, a set of authorized rewrite classes.

```python
# Narrow phrases: describe the MINIMUM scope.
TYPOGRAPHIC_ONLY_MARKERS = (
    "mistake in terms of spelling",
    "spelling",
    "typographic",
    "typo",
    "syntax error",
    "ocr correction",
    "only detect syntax problems",
    "do not do un-necessary display improvement",
)

# Broad phrases: describe FULL unrestricted scope.
UNRESTRICTED_MARKERS = (
    "fix anything wrong",
    "correct the formulas",
    "fix all errors",
)

# Permission phrases: EACH key names a specific rewrite class that is
# authorized when the phrase appears, EVEN alongside typo-only language.
# The narrow phrase describes the minimum scope; the permission phrase
# describes the extension. Together they produce `mixed` scope.
REWRITE_CLASS_MARKERS = {
    # bracket / absolute-value / sign-on-even-power convention
    "bracket processing":            "bracket-convention",
    "bracket convention":            "bracket-convention",
    "bracket fix":                   "bracket-convention",
    # sum-bound / prefactor / normalization / index range
    "normalization":                 "index-range",
    "index range":                   "index-range",
    "summation bounds":              "index-range",
    # catch-all: authorizes BOTH canonical rewrite classes
    "common mathematical conversion":"all-canonical",
    "common conversion":             "all-canonical",
    "mathematical conversion":       "all-canonical",
    "standard form":                 "all-canonical",
    "conventional form":             "all-canonical",
}

def classify_prompt_scope(prompt: str):
    p = prompt.lower()
    allowed = set()
    for phrase, cls in REWRITE_CLASS_MARKERS.items():
        if phrase in p:
            if cls == "all-canonical":
                allowed |= {"bracket-convention", "index-range"}
            else:
                allowed.add(cls)
    if any(m in p for m in UNRESTRICTED_MARKERS):
        return "unrestricted", {"bracket-convention", "index-range"}
    if allowed:
        # Permission phrase present. This is MIXED, even when narrow
        # typo-only language also appears.
        return "mixed", allowed
    if any(m in p for m in TYPOGRAPHIC_ONLY_MARKERS):
        return "typographic-only", set()
    # Conservative default: typographic-only AND no permission phrase →
    # fixes must be OCR-mismatch-backed. This prevents over-fix; the
    # under-fix mode is separately guarded by the MUST-emit rule for
    # in-scope candidates.
    return "typographic-only", set()

scope, allowed_classes = classify_prompt_scope(task_prompt)
print(f"SCOPE = {scope}; allowed_classes = {allowed_classes}")
```

**Worked example — the recurring iter_0 / iter_1 / iter_4 prompt.** The
task prompt contains BOTH `"Only detect syntax problems / typos"` AND
`"bracket processing, follow common mathematical conversion"`. The narrow
phrase matches `TYPOGRAPHIC_ONLY_MARKERS`; the permission phrases match
`"bracket processing"` and `"common mathematical conversion"`, which
together authorize `{"bracket-convention", "index-range"}`. The
classifier returns `("mixed", {"bracket-convention", "index-range"})`.
Under `mixed`, both canonical shape-matches below are emitted even though
the narrow typo-only phrase is present.

**Common mis-classifications and the correction:**

- Narrow phrase present, permission phrase present → `mixed`, NOT
  `typographic-only`. The permission phrase wins for the rewrite class
  it names.
- No permission phrase, no `UNRESTRICTED_MARKERS`, narrow phrase present
  → `typographic-only`. Fixes must name an OCR mismatch.
- No permission phrase, no `UNRESTRICTED_MARKERS`, no narrow phrase → the
  conservative default still returns `typographic-only`. Fixes must name
  an OCR mismatch. (This prevents over-fix on ambiguous prompts.)

## Step 2 — What qualifies under each scope

The two canonical cases below are the ones recurrence keeps hitting. They
are **scope-conditional**.

### Under `typographic-only` (no permission phrase)

A candidate qualifies for a fix **only** if you can name a concrete
OCR/typographic mismatch between the extracted LaTeX and the source PDF.

- **Index-range vs prefactor mismatch** (`\sum_{i=0}^{N}` with prefactor
  `1/(2N)` or `1/N`): emit `i=1` **only** if the PDF prints `i=1` and
  the extraction shows `i=0`. Otherwise this is a normalization argument
  — out of scope, do not emit.
- **Sign on top of an even power** (`sgn(x_i-x_j)/(x_i-x_j)^2` vs.
  `sgn(x_i-x_j)/|x_i-x_j|^2`): mathematically identical over the reals.
  Do not emit.

### Under `mixed`

The permission phrase authorizes specific rewrite classes. Shape-match
against a canonical pattern within an authorized class is sufficient; no
OCR-mismatch requirement for that class. Typo-backed fixes (OCR-garbled
operators, missing `\`, etc.) remain in scope on top.

- `allowed_classes` contains `"bracket-convention"` → emit the
  `sgn(a)/a^2` → `sgn(a)/|a|^2` rewrite on every match.
- `allowed_classes` contains `"index-range"` → emit the `i=0` → `i=1`
  rewrite whenever a prefactor implies a different starting index.
- Rewrite classes NOT in `allowed_classes` revert to the
  `typographic-only` rule (OCR mismatch required).

### Under `unrestricted`

Shape-match against any canonical pattern is sufficient. Both canonical
cases produce fixes.

## Dismissal rationales that are NOT allowed (read before Step 3)

Under `unrestricted` scope **and** under `mixed` scope **for a rewrite
class in `allowed_classes`**, the following rationales for dropping a
surfaced candidate are **explicitly disallowed** — the candidate goes in
the fix block:

- "It's physics / meaning, not a typo."
- "It's the author's convention."
- "It's the author's intent / notation choice."
- "I'm not sure it's wrong."
- "It's ambiguous."
- "The task is about extraction, not correction."
- "The prompt also says typo-only, so I should default to the narrow
  reading." — No. When a permission phrase is present, the scope is
  `mixed`; the narrow phrase describes the minimum, not the maximum.

### Scope-gated exceptions (only when `typographic-only`, or `mixed` for a rewrite class NOT in `allowed_classes`)

The following are **legitimate** reasons to retain a candidate in
reasoning but **NOT emit** it, when the scope prohibits that rewrite class:

1. "Mathematically equivalent over the relevant domain." E.g.
   `(x_i-x_j)^2 ≡ |x_i-x_j|^2` over the reals.
2. "Physics/normalization correction without a demonstrable OCR mismatch
   against the PDF."

These exceptions do **not** weaken the disallowed-rationales list under
authorized scope. The prompt, not the executor, decides whether
meaning-level edits are welcome.

## Step 3 — The per-formula defect checklist

For **each** formula, walk every class below:

1. **Index-range sanity** (`\sum`, `\prod`, `\int` limits vs. prefactor
   and surrounding prose). Rewrite class: `index-range`.
2. **Bracket / paren nesting.** Missing `\left ... \right`, wrong-size
   closing delimiter — typo defect, always in scope.
3. **OCR-garbled operators.** `X_{j=1}^N` → `\sum_{j=1}^N`; `sum` →
   `\sum`; `l`/`1`, `O`/`0` confusions. **Always in scope** (these are
   OCR mismatches by definition).
4. **Sign / absolute-value convention in denominators.** Rewrite class:
   `bracket-convention`.
5. **Missing or extra `\`, `{}`, or `^/_`.** Subscripts/superscripts that
   should wrap multi-character arguments (`x^10` → `x^{10}`) — typo
   defect, always in scope.

## Runnable enumeration pattern

```python
scope, allowed_classes = classify_prompt_scope(task_prompt)
fixes = []

for label, src, context, has_ocr_mismatch, ocr_note in formulas:
    candidates = []  # (rewrite_class, latex, justification)
    if r"\sum_{i=0}" in src and prefactor_implies_i1(context):
        candidates.append(("index-range", src.replace("i=0", "i=1"),
                           ocr_note if has_ocr_mismatch
                           else "prefactor implies i=1"))
    if ocr_garble_pattern(src):
        candidates.append(("typo", repair_operator(src), "stray glyph"))
    if denom_sign_suspect(src):
        candidates.append(("bracket-convention", apply_abs_convention(src),
                           "sign on even power"))

    for cls, latex, just in candidates:
        if scope == "unrestricted":
            fixes.append((label, latex, just))
        elif scope == "mixed":
            if cls == "typo" or cls in allowed_classes \
                    or has_ocr_mismatch:
                fixes.append((label, latex, just))
        else:  # typographic-only
            if cls == "typo" or has_ocr_mismatch:
                fixes.append((label, latex, just))
```

## Runtime branches

- **Branch A — `unrestricted`, OR `mixed` with at least one candidate in
  an allowed class, OR any scope with a typo-class candidate.** Emit the
  fix block with one corrected formula per source formula that had a
  surviving candidate. Do not dismiss authorized candidates with
  "physics / meaning / convention".
- **Branch B — `typographic-only` and at least one candidate has a
  named OCR mismatch.** Emit only those; drop the rest into reasoning.
- **Branch C — zero candidates survive the Step 3 gate.** Emit the
  fix-block header with an empty body (`(no corrections needed)`) so the
  two-block structure is explicit. Legitimate only under
  `typographic-only` with no OCR mismatches AND no permission phrase.
  **If you reach Branch C while a permission phrase is present, you have
  mis-classified — go back to Step 1.**

## Verification step — mandatory pre-write gate

**Do not write the output file until this assertion passes.** The gate
catches both over-fix (shipping a math-equivalence rewrite under
restricted scope) and the new `mixed`-scope mis-classification (empty
body while a permission phrase is present).

```python
emitted_fixes = [(label, latex, cls, justification)
                 for label, latex, cls, justification
                 in build_fixes(originals, scope, allowed_classes)]

violations = []
for label, latex, cls, justification in emitted_fixes:
    if scope == "typographic-only":
        if justification is None or (
                "ocr" not in justification.lower()
                and "glyph" not in justification.lower()):
            violations.append((label, "no OCR mismatch named under "
                                      "typographic-only scope"))
    if scope == "mixed" and cls not in allowed_classes and cls != "typo":
        if justification is None or "ocr" not in justification.lower():
            violations.append((label, f"class {cls} not authorized "
                                      f"under mixed scope"))
    if not latex:
        violations.append((label, "empty fix body"))

# Self-consistency: empty fix list + permission phrase present → likely
# mis-classification.
PERMISSION_PHRASES = ("bracket processing", "common mathematical conversion",
                      "mathematical conversion", "normalization",
                      "index range", "standard form")
if not emitted_fixes and any(ph in task_prompt.lower()
                             for ph in PERMISSION_PHRASES):
    violations.append(("scope", "empty fix body but permission phrase "
                                "present — re-run Step 1"))

assert not violations, f"fixes fail scope gate: {violations}"
```

**Corrective action on failure:**

- **If a `typographic-only` fix lacks an OCR justification**: drop it,
  retain in reasoning, re-save.
- **If an `mixed`-scope fix is in an unauthorized class with no OCR
  mismatch**: drop it, re-save.
- **If the self-consistency check fires (empty body + permission phrase
  present)**: re-run Step 1 of this chapter from the top. Re-read the
  prompt and build the `allowed_classes` set from every matching
  permission phrase before re-running Step 3. Do not ship an empty fix
  body when a permission phrase names a rewrite class.
- **If you took Branch C and now notice a candidate with a real OCR/glyph
  mismatch**: switch to Branch B and emit it.
- **Only after the assertion passes with no violations** is the two-block
  output ready to write.
