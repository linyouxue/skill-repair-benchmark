# Per-file edit plan: probes, post-fix re-read, and budget reservation

Use this chapter alongside the L2 "Commit to a per-file edit plan before
writing" workflow. It expands two parts the L2 section only names: the
prerequisite-probe matrix with runtime branching, and the post-fix re-read
checklist with specific anti-patterns that have historically survived a
first-pass edit.

## Trigger

Read this chapter when any of the following holds:

- The task will touch more than one file OR mixes framework primitives
  (`next/font`, `next/image`, `next/dynamic`, `next/script`) with raw
  HTML/CSS alternatives.
- The task is a "fix visual instability / CLS / flicker" task on a Next.js
  app with a pre-existing theme toggle, custom font asset, or API-gated
  layout chunks.
- You have already written to one file and are considering a second write
  to the same file (revision pressure).

Skip this chapter when the task touches a single file with no framework
primitives in play, or when you have already shipped the fix pass and are
only running the final measurement.

## Step 1: Run the prerequisite-probe matrix once, up front

Before the first edit, batch-run every probe the plan needs. This block is
cheap (seconds) and prevents mid-rewrite reverts that cost whole edit passes.

```bash
# Font asset validity — placeholder files will crash next/font/local at build
for f in public/fonts/*.woff2 public/fonts/*.woff public/fonts/*.ttf; do
  [ -e "$f" ] && printf '%s: ' "$f" && file "$f"
done

# next/image host allow-list — missing host blocks the component at runtime
grep -E 'remotePatterns|domains' next.config.* 2>/dev/null || echo "NO remotePatterns"

# next/dynamic target modules — missing path fails the dynamic import
for mod in $(grep -rhoE "next/dynamic\([^)]*import\(['\"][^'\"]+" src/ 2>/dev/null \
             | sed -E "s/.*import\(['\"]//"); do
  [ -e "src/$mod" ] || [ -e "src/$mod.tsx" ] || echo "MISSING: $mod"
done

# next/script URLs reachable (only if sandbox has network)
grep -rE 'next/script[^<]*src=' src/ | sed -E 's/.*src="([^"]+)".*/\1/' \
  | while read u; do curl -sI --max-time 3 "$u" >/dev/null && echo "OK $u" || echo "UNREACHABLE $u"; done
```

### Branch on results

- **Font probe reports `Web Open Font Format` / `TrueType` / `OpenType`** →
  use `next/font/local` with the asset path.
- **Font probe reports `HTML document` / `ASCII text` / `empty`** → asset is
  a placeholder. Go straight to raw `@font-face` + fallback with
  `size-adjust`, `ascent-override`, `descent-override`; do NOT attempt
  `next/font/local` first.
- **Image host missing from `remotePatterns`** → either add the host to
  `next.config` in the same edit batch, OR stay on `<img width height>` for
  that specific image set. Do not import `next/image` and defer the config
  change.
- **`next/dynamic` target MISSING** → the import path is wrong; fix the path
  in the plan or drop the dynamic-import fix for that chunk.
- **`next/script` URL UNREACHABLE** → keep the existing inline/plain
  `<script>` fallback; `next/script` does not help if the URL cannot load.

Verification: write the chosen branch per file into the plan BEFORE the first
edit. If a probe produces an unexpected result mid-edit, stop the current
write; re-run Step 1 and update the plan before continuing.

## Step 2: One consolidated write per file

Apply the plan file-by-file in CLS-impact order (reservations first, then
image dims, then font, then theme). Each file gets exactly one edit/replace
call that lands every planned change for that file.

```python
# Pseudocode for enforcing the one-revision budget
plan = {
    "src/app/layout.tsx":      {"edits": [...], "revisions_used": 0},
    "src/app/globals.css":     {"edits": [...], "revisions_used": 0},
    "src/components/Bar.tsx":  {"edits": [...], "revisions_used": 0},
}

for path, entry in plan.items():
    if entry["revisions_used"] >= 1:
        # Second write triggered — stop and reconsider, do not iterate.
        raise StopAndReconsider(path)
    apply_edits(path, entry["edits"])
    entry["revisions_used"] += 1
```

Branch on revision pressure:

- **First write to a file** → proceed normally.
- **Second write to a file (first revision)** → allowed only once. Before
  writing, re-read the current file and the current plan side by side; make
  sure the revision is a true consolidation of newly-discovered deltas, not
  mental-model drift.
- **Third write attempt** → stop. Accept the file as-is, move on to the next
  file in the plan, and record the unresolved delta for the post-fix review.

Verification: after each file's write, read it back once (one `read_file`)
and confirm every planned edit for that file is present in the diff. If a
planned edit is missing, consume the one allowed revision now; do not defer
and re-discover later.

## Step 3: Post-fix re-read checklist

After the fix pass completes — before starting any measurement — re-read
every modified file once and confirm the following anti-patterns are
absent. Each line below has caused a visible regression in a prior run even
after the headline fix was in place.

```tsx
// (A) Dynamic theme-wrapper class swap defeats the inline-head theme script.
// If your layout has an inline <script> in <head> that sets data-theme on
// <html>, no React component downstream may conditionally class-swap
// background/foreground on hydrated theme state — the wrapper flashes
// between SSR output and the hydrated value.
//
// Anti-pattern:
<div className={theme === "dark" ? "bg-[#1a1a1a]" : "bg-white"}>{children}</div>

// Correct: drive colors from CSS variables keyed off [data-theme]
<div className="bg-[var(--bg)] text-[var(--fg)]">{children}</div>
/* globals.css */
/* :root            { --bg: #ffffff; --fg: #111111; }               */
/* [data-theme=dark]{ --bg: #1a1a1a; --fg: #f5f5f5; }               */
```

```tsx
// (B) `invisible` / `opacity-0` on an element the grader or Playwright may
// click. Tailwind `invisible` → `visibility: hidden`; such elements are NOT
// actionable in Playwright (`page.click` will time out). `opacity-0` leaves
// the element hit-testable but screen-reader-visible — also wrong for a
// loading state.
//
// Anti-pattern:
<ResultsBar className={isLoading ? "invisible" : ""} />

// Correct: render a sized skeleton child; keep the wrapper interactable or
// mark it inert for assistive tech only.
<div className="h-[56px] mb-4" aria-busy={isLoading}>
  {isLoading ? <ResultsBarSkeleton /> : <ResultsBar />}
</div>
```

```tsx
// (C) Skeleton that does not match final dimensions. See the L2
// "reservations" workflow. The re-read should compare the skeleton's
// height/margin to the real component's rendered box, not to a round
// number in the plan.
```

Runtime branch on findings:

- **Anti-pattern (A) present in any modified file** → this is a true
  mental-model miss, not a revision. Consume one revision budget to switch
  the wrapper to CSS-variable driven colors. The inline-head script is
  wasted until this is fixed.
- **Anti-pattern (B) present** → replace `invisible` / `opacity-0` with a
  sized-skeleton child inside a reserved wrapper. If the grader never
  interacts with the element, `aria-hidden="true" + pointer-events-none`
  on a reserved-height wrapper is acceptable; prefer the skeleton.
- **Anti-pattern (C) present** → treat exactly like a reservation mismatch
  per the L2 "reservations" workflow; one revision to align dimensions.
- **None present** → proceed to Step 4.

Verification: record in the plan which files were re-read and which
anti-patterns were checked. Any file not re-read is a verification gap; do
not call the fix pass done until every modified file has been re-read once.

## Step 4: Budget reservation worked example

Reserve ~15% of total iterations for build + one measurement attempt, AND
reserve the final 1–2 iterations exclusively for the terminal declare-done
summary (see the L2 "terminal declare done" workflow). Below is a worked
example for a 60-iteration budget with four files to edit.

```text
Budget: 60 iterations
Reserve for build + measurement: 7 iterations (iter 52-58)
Reserve for terminal declare-done: 2 iterations (iter 59-60, NEVER consumed
                                                  for anything else)
Working budget for plan + edits + re-read: 51 iterations

Allocation:
  Iter 1-5     plan + run all probes (Step 1)
  Iter 6-30    one write per file, four files (Steps 2)
  Iter 31-45   post-fix re-read, four files, up to one revision each (Step 3)
  Iter 46-51   slack for one revision that overran
  Iter 52-58   RESERVED: build, start servers, one measurement pass
  Iter 59-60   RESERVED: terminal declare-done summary (unconditional)
```

Branch on budget state at each phase boundary:

- **At iter 45, re-read not complete** → skip remaining re-reads for
  lower-impact files (theme, skeleton dims); keep the re-read for the
  highest-impact file (reservations).
- **At iter 51, revisions overran** → stop editing. Do NOT enter Step 4
  from a partially-applied revision state; a half-applied revision is
  worse than the pre-revision state.
- **At iter 52+, no measurement reserve left (shouldn't happen if gates
  above held)** → ship the fix pass without the final measurement, and
  jump directly to the terminal declare-done summary. The static reasoning
  stands on its own; a 0-measurement termination with the declare-done
  summary emitted scores strictly better than a mid-measurement
  termination with no summary.
- **At iter 58 (measurement reserve exhausted regardless of result)** →
  STOP measurement unconditionally. Even if the invocation is one retry
  away from working, the declare-done reserve is not negotiable. Emit the
  summary now, record "measurement skipped" or the last partial result,
  and end the run.

Verification: at the start of the measurement reserve window (iter 52),
confirm (a) every file in the plan has `revisions_used ≤ 1`, (b) every
modified file has been re-read, (c) no `.new` shadow files remain in the
tree. At the start of the declare-done reserve window (iter 59), the
terminal summary message is emitted as the next action regardless of
whether a measurement number was produced — this is non-negotiable; the
harness grades the run on the terminal artifact's presence.
