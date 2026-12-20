# Completion-Shape Contract

## Table of Contents
- What This Table Is For
- The Shape Table
- Asserting the Contract in Code
- Verifying Your Verification
- When the Contract and Your Intuition Disagree
- When the Contract Genuinely Looks Stale
- Truncation: Why the Empty Cases Exist

---

## What This Table Is For

A decoder sits between the model and the reward function. It decides how each
*completion shape* the model can emit maps to the text the reward function
scores. Those mappings are a **contract**, not an accident of the code, and the
`Expected` column below is the assertion target.

Harness convention, stated once and assumed everywhere else:

> **The expectation comes from this table, not from the code you just wrote.**
> A verification whose expected value was taken from the implementation under
> test tests nothing — it ratifies whatever the implementation happens to do.

This matters most for the shapes whose expected value is **empty**. An empty
return reads as "broken" to anyone reasoning from utility ("the reward function
needs to see the answer"). It is not broken. For those shapes, empty is the
answer, and a non-empty return is the bug.

## The Shape Table

| # | Shape | Expected return |
|---|-------|-----------------|
| 1 | Plain text, no reasoning markers — a direct answer, no prelude | The text unchanged (after padding strip) |
| 2 | Completed reasoning followed by an answer (`<think>...</think>answer`) | Text after the **first** closing marker, stripped |
| 3 | Incomplete reasoning block (`<think>...` with no close) | **Empty string** — no scoreable answer was produced |
| 4 | Reasoning with no separable answer (`<think>...</think>` with nothing after) | Empty — case 2's split-and-strip applied to nothing |
| 5 | Nested or repeated markers (`<think>a</think>mid<think>b</think>end`) | Everything after the first close, inner markers left intact: `"mid<think>b</think>end"` |

Three primitive behaviors underlie all five rows: **pass-through**,
**extract-after-closing-marker**, and **empty**. Rows 1-3 each map to one
primitive; rows 4-5 are composites whose output falls out of how the
implementation handles the primitives. Rows 4-5 are *derived*, not separately
specified — if a composite disagrees with the table, recompute it from the
primitives before concluding anything.

## Asserting the Contract in Code

Each case carries its own expectation and the table row it came from, so a
failing case points at a row rather than at your own guess. Fill the `expected`
column from the table **before** reading any implementation.

```python
import torch

# (input_text, expected_predicate, contract_source)
def nonempty(s): return len(s.strip()) > 0
def exactly_empty(s): return s.strip() == ""
def after_first_close(s): return s.strip() == ""

CASES = [
    ("plain answer 42",                      nonempty,        "row 1: pass-through"),
    ("<think>2+2=4</think>The answer is 4",  lambda s: s.strip() == "The answer is 4",
                                                              "row 2: after close"),
    ("<think>still reasoning, no close",     exactly_empty,   "row 3: incomplete -> empty"),
    ("<think>only reasoning</think>",        exactly_empty,   "row 4: no answer part"),
    ("<think>a</think>mid<think>b</think>end", lambda s: s.strip() == "mid<think>b</think>end",
                                                              "row 5: first close only"),
]

def run_cases(decode_fn, tokenizer):
    failures = []
    for text, expected, source in CASES:
        ids = tokenizer(text, return_tensors="pt")["input_ids"]
        actual = decode_fn(ids, tokenizer)[0]
        ok = expected(actual)
        print(f"[{'OK' if ok else 'BUG'}] expected={source} | actual={actual!r}")
        if not ok:
            failures.append((text, source, actual))
    return failures
```

Two runtime branches follow from the failure list:

- **`failures` is non-empty** → the implementation violates a named row. That
  is positive evidence of a defect: fix the branch that row describes, and
  re-run. Do not relax the predicate so the case passes.
- **`failures` is empty** → the decoding contract holds. There is nothing here
  to fix; record it and move to the next pipeline stage.

## Verifying Your Verification

Before you trust a green run, check the check:

1. **Provenance** — can you name the table row behind every expectation? If an
   expectation came from reading the code, it is not an expectation.
2. **Falsifiability** — would this case have failed if the behavior were wrong?
   A case whose predicate passes under both the current and the intended
   behavior proves nothing; keep the cases where the answer is *empty*, since
   those are the ones intuition gets wrong.
3. **Mutation probe** — temporarily invert the branch you suspect (or set the
   empty case to pass-through) and confirm the harness turns red. If it stays
   green, your check cannot detect the bug you are looking for.

If the mutation probe stays green, stop diagnosing that branch and rebuild the
check around the specific empty/non-empty distinction it failed to catch.

## When the Contract and Your Intuition Disagree

The disagreement is the signal to be careful, not the license to edit.

- If the table says **empty** and the code returns empty, the code is right and
  the utility argument ("the reward function would work better with content") is
  not evidence of a defect.
- If the table says **empty** and the code returns content, that is a defect you
  can cite: the row is your failing test.
- If the table says **content** and the code returns empty, same thing, in
  reverse — see the padding-contamination pitfall, where the cause is usually
  tokenizer settings rather than the branch.

"Would work better" belongs in your report as an observation. It does not
belong in the diff.

## When the Contract Genuinely Looks Stale

There is a legitimate path, and it requires evidence rather than preference:

1. Produce an input shape the table does not cover (a genuine gap, not a
   covered row you disagree with).
2. Show that the covered rows are unaffected by the change — re-run the case
   list above and confirm rows 1-5 still pass.
3. State the reason in the report as a contract change, not as a bug fix.

If you cannot do step 1, the table covers your case and its row wins.

## Truncation: Why the Empty Cases Exist

Reasoning models emit an open reasoning block routinely, not rarely. A
`max_completion_length` cap cuts generations mid-block, so an unterminated
`<think>` is a *normal* completion shape during training, not an edge case.
Such a completion contains no final answer; scoring it as if it did would hand
the reward function raw reasoning prose and teach the policy that prose is an
answer. Returning empty is what makes the score zero, which is the correct
training signal for "this sample produced nothing scoreable."

Concretely: before removing or bypassing an empty-return branch, check whether
the shape it handles is reachable via truncation. If it is, the branch is
load-bearing and the empty return is correct.
