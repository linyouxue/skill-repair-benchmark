# Hunt the grader, then respect literal constraints

Use this chapter alongside the L2 "Hunt the grader" workflow. It expands the
three parts the L2 section only names: the reconnaissance command block,
the assertion → safe-fix-shape decision table, and the post-fix diff review.

## Trigger

Read this chapter when any of the following holds:

- The task prompt contains a "don't change X" / "preserve Y" style rule
  (class names, ids, data-testids, DOM structure, mount conditions).
- Scoring is not fully visible in the prompt — e.g. the task says "hidden
  tests will verify" or references a grading suite you cannot see.
- You are about to flip a component that previously returned `null` during
  loading to one that is always mounted (the always-mount pattern from the
  "reservations" workflow is test-observable).

Skip this chapter when the task explicitly invites structural rewrites
with no preservation clause AND you have already read the entire grading
harness in the prompt.

## Step 1: Reconnaissance

Batch-run the recon block before any edit. All three commands are cheap and
tolerant of missing paths.

```bash
# Locate test directories and config files
ls -la .agents/ tests/ __tests__/ e2e/ playwright* 2>/dev/null

# Find test/spec/grader files anywhere in the top 4 levels
find . -maxdepth 4 -type f \
  \( -name '*.test.*' -o -name '*.spec.*' \
     -o -name 'playwright.config.*' \
     -o -name 'grading*' -o -name 'evaluate*' \) 2>/dev/null | head

# Find Playwright-style assertions regardless of file naming
grep -rE "getByTestId|toBeVisible|toBeHidden|toHaveClass|toHaveText|toBeInTheDocument" \
  --include='*.ts' --include='*.tsx' --include='*.js' -l 2>/dev/null | head

# Also check for grading hints in common instruction files
for f in README.md .agents/README.md GRADING.md .grader; do
  [ -e "$f" ] && echo "=== $f ===" && head -50 "$f"
done
```

### Branch on results

- **Tests found** → read every file the recon listed. For each assertion,
  record: (a) the selector (testid / role / text), (b) the assertion kind
  (`toBeVisible`, `toBeHidden`, `toHaveClass`, `toHaveText`, mount
  presence/absence), (c) the wait condition if any. Build the "must
  preserve" list from this evidence, then proceed to Step 2.
- **Only instructions found, no runnable tests** → read the instructions
  literally. If they name specific attributes or classes to preserve,
  treat those as bytewise constraints. Proceed to Step 2 with the "no
  tests, literal reading" branch.
- **Nothing found** → the grader is hidden. Fall back to the strictest
  reasonable reading of the task prompt's preservation clause (bytewise
  on named attributes, ancestor-visibility preserved on every existing
  `data-testid`'d element, mount conditions unchanged). Proceed to
  Step 2.

Verification: if the recon finds nothing but the prompt contains a
preservation clause, record in the plan that you are operating in
"hidden grader, literal reading" mode. Every edit from this point must
pass the Step 3 diff review before being committed.

## Step 2: Map assertion kinds to safe-vs-unsafe fix shapes

When tests were found in Step 1, cross-reference each assertion kind
against this table before choosing a fix shape. When no tests were found,
apply the right-hand column across the board.

| Assertion kind | Example | Safe fix shapes | Unsafe fix shapes |
|----------------|---------|------------------|--------------------|
| `toBeVisible(getByTestId('X'))` | asserts element X is visible at some wait | Keep element rendered, visible, and unchanged. Reserve space with an ADDITIVE parent/sibling that holds height. | Wrap in `h-0 overflow-hidden`, `invisible`, `opacity-0`, `display: none`, `aria-hidden`; mount under a collapsed ancestor; replace element with a skeleton. |
| `toBeHidden(getByTestId('X'))` / `.not.toBeVisible()` | asserts X is hidden during a phase | Leave existing hide mechanism untouched. | Add a reservation that makes X visible; swap `return null` to always-mount. |
| `getByTestId('X')` presence (no visibility) | asserts X exists in DOM at some wait | Keep X in the tree at that wait. Additive wrappers are fine. | Remove X; rename its testid; move it inside a conditional that is false at the asserted wait. |
| `expect(queryByTestId('X')).toBeNull()` | asserts X is ABSENT at some phase | Preserve X's existing mount condition (`return null` / `{cond && <X />}`). Reserve space in the PARENT. | Flip X to always-mount; add X inside an always-rendered wrapper. |
| `toHaveClass('X', 'cls-a cls-b')` | asserts className has specific classes | Add new classes only (additive); never remove or reorder existing classes on element X. | Replace class string; conditionalize an existing class; move a class to a parent. |
| `toHaveText('X', 'literal')` | asserts textContent equality | Preserve exact text node. | Wrap text in a sibling span; add whitespace; interpolate dynamic value. |

Branch on findings:

- **At least one `toBeVisible` on an element you need to reserve space
  around** → fix shape MUST be an additive parent/sibling. Do not edit
  the element itself or its ancestors' visibility.
- **At least one `toBeNull` / absence assertion on an API-gated
  component** → do NOT apply the "always-mount" variant of the
  reservations workflow. Use the parent-container reservation branch
  only; the inner component's `return null` stays.
- **At least one `toHaveClass` on a preserved element** → every className
  edit on that element is forbidden. Use additive wrappers only.

Verification: write the chosen fix shape per element into the per-file
plan BEFORE the first edit. If a fix shape is forbidden by this table
and you cannot find an additive alternative, prefer losing a few CLS
points to breaching the assertion — document the deliberate trade-off
in the terminal declare-done summary.

## Step 3: Post-fix diff review

Before declaring done, read the diff of every modified file once and run
the following three checks. Each has caused a visible regression in prior
runs even after the headline fix was in place.

```python
# Pseudocode for the post-fix diff review
import re

PRESERVED = ["data-testid", "id", "className"]           # name-level preservation
TESTID_RE = re.compile(r'data-testid="([^"]+)"')
HIDE_CLASSES = {"invisible", "opacity-0", "hidden"}
HIDE_UTILITIES = ["h-0", "max-h-0", "overflow-hidden"]   # pair-check: h-0 + overflow-hidden on an ancestor

for path in modified_files:
    before, after = read_pre_fix(path), read_file(path)

    # (A) className byte-equality on preserved elements
    for el in elements_with_any(after, PRESERVED):
        if el.className_before != el.className_after:
            raise PreservationBreach(path, el, "className changed")

    # (B) mount-condition equality for components previously returning null
    for comp in components_that_returned_null_before(before):
        if is_always_mounted_now(comp, after):
            raise MountConditionChanged(path, comp)

    # (C) ancestor visibility on every testid'd element
    for testid in TESTID_RE.findall(after):
        for ancestor in ancestors_of_testid(after, testid):
            if HIDE_CLASSES & set(ancestor.classes):
                raise VisibilityBreach(path, testid, ancestor)
            if all(u in " ".join(ancestor.classes) for u in HIDE_UTILITIES):
                raise VisibilityBreach(path, testid, ancestor)
```

### Branch on findings

- **(A) className changed on a preserved element** → roll back that
  specific edit and replace with an additive wrapper. If the reservation
  truly requires editing the element (no parent exists), accept the
  smaller CLS hit of reserving on a new sibling instead and document in
  the declare-done summary.
- **(B) mount condition flipped from `null` to always-mount** → if Step 2
  found a `toBeNull`/absence assertion on this component, revert to the
  original mount condition and move the reservation to the parent
  container. If Step 2 found no such assertion AND no preservation rule
  is in effect, the flip is allowed.
- **(C) a `data-testid`'d element now has a hiding ancestor** → remove
  the hide utility. Options: (a) replace the hidden-during-loading
  branch with a sized skeleton that is visible, (b) move the reservation
  up one level so no ancestor of the testid'd element carries the hide
  utility.
- **No findings** → the fix pass passes the diff review. Proceed to the
  terminal declare-done step.

Verification: record in the plan which files were diff-reviewed and which
checks ran. Any file not reviewed is a verification gap — do not call the
fix pass done until every modified file has passed all three checks. If a
breach is detected and corrected, consume one plan revision; if the
revision budget for that file is already exhausted, prefer rolling back
the breaching edit entirely over committing a third write.

## Step 4: Scope-lock

A strict grader rejects every byte outside the stated scope. Before the
terminal declare-done step, confirm each modified file traces back to an
enumerated cause from the fix-first order (reservations, image dims,
font, theme, skeleton dims). If a file was edited for any other reason —
font asset swap when the task said "fix CLS", theme-script rewrite when
the existing script was functional, icon modernization, dependency bumps —
revert that file unless it was explicitly called out.

Branch:

- **All modified files trace to an enumerated cause** → proceed.
- **One or more modified files have no enumerated-cause trace** → revert
  those files to their pre-task state. The CLS fix does not require them;
  keeping them in the diff only enlarges the surface the grader can
  reject.

Verification: list each modified file in the declare-done summary with
the enumerated cause it addresses (this doubles as the required contents
of the terminal artifact). If a file cannot be labeled with an
enumerated cause, it does not belong in the final diff.
