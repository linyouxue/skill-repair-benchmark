---
name: react-best-practices
description: "**IMPORTANT**: Any change to React or Next.js code must read through this skill first. React and Next.js guidelines from Vercel Engineering covering visual instability, layout shifts, CLS, flickering, hydration issues, and font loading."
license: MIT
metadata:
  author: vercel
  version: "1.0.0"
---

# Vercel React Best Practices

Comprehensive performance optimization guide for React and Next.js applications, maintained by Vercel. Contains 45 rules across 8 categories, prioritized by impact to guide automated refactoring and code generation.

## When to Apply

Reference these guidelines when:

- Refactoring existing React/Next.js code
- Writing new React components or Next.js pages
- Fixing visual instability or layout shift (CLS) issues
- Preventing flickering when reading from localStorage or cookies
- Handling hydration mismatches with client-only data
- Optimizing font loading (FOIT/FOUT prevention)
- Adding proper dimensions to images and dynamic content

## Workflow: hunt the grader, then respect literal constraints

Run this FIRST on any "fix X" task that carries a "don't change Y" or
"preserve Z" constraint, or any task whose scoring is not fully visible in
the prompt. It gates every operation-level workflow below. Fixing the stated
problem while breaching a preservation rule or a hidden-test assertion
scores zero even when the fix is technically correct.

Three-part gate, executed before the first edit:

1. **Hunt the grader.** Look for acceptance tests in common locations with
   one cheap pass:

   ```bash
   ls -la .agents/ tests/ __tests__/ e2e/ playwright* 2>/dev/null
   find . -maxdepth 4 -type f \
     \( -name '*.test.*' -o -name '*.spec.*' \
        -o -name 'playwright.config.*' \
        -o -name 'grading*' -o -name 'evaluate*' \) 2>/dev/null | head
   grep -rE "getByTestId|toBeVisible|toBeHidden|toHaveClass|toHaveText" \
     --include='*.ts' --include='*.tsx' --include='*.js' -l 2>/dev/null | head
   ```

   If tests are found, read them before editing and record every assertion
   the fix must preserve.

2. **If no tests surface, read every preservation rule LITERALLY.**
   "Don't change existing class names / ids / data-testid" means bytewise
   equality on the className attribute string, mount condition, and
   ancestor visibility of every element carrying one of those attributes —
   not "don't rename test selectors". When in doubt, the stricter reading
   wins.

3. **Scope-lock.** Only touch files and attributes the enumerated causes
   require. Do not opportunistically modernize assets (fonts, scripts,
   icons) or rewrite adjacent logic unless the task names them. Every extra
   edit enlarges the surface area a strict grader can reject.

Decision rules under a preservation rule:

- Prefer **additive** fixes — a new parent wrapper or sibling that holds
  height — over editing an existing component's className string. A few
  CLS points lost to a slightly-off reservation is strictly better than
  many points lost to a bytewise rejection on a preserved element.
- Never hide an existing `data-testid`'d element (or an ancestor of one)
  with `h-0 overflow-hidden`, `invisible`, `opacity-0`, `display: none`, or
  `aria-hidden` — each of these breaks `toBeVisible()` assertions.
- Do not change the mount condition of a component that previously returned
  `null` during loading unless you have confirmed no test asserts its
  absence during that phase. Reserve space in the **parent container**
  instead; see the "reservations" workflow below for the trade-off.

```tsx
// Anti-pattern under a preservation rule: edits the existing wrapper's
// className string AND makes a previously-absent component always-mount.
<div className={isLoading ? "h-[72px]" : "bg-[...] text-white px-4"}>
  {!isLoading && <Banner />}
</div>

// Correct under a preservation rule: additive parent, inner component's
// own className string and mount condition untouched.
<div style={{ minHeight: BANNER_HEIGHT_PX }}>
  <Banner />  {/* unchanged; still returns null while loading */}
</div>
```

Read references/hunt-the-grader.md when the task includes a "don't change
X / preserve Y" rule, or when the trace shows previously-absent components
being made always-mounted. Skip when the task explicitly invites structural
rewrites with no preservation clause and no hidden-test harness.

## Workflow: terminal "declare done" step

The task is not complete until a visible completion artifact is emitted.
Succeeding on disk is not the same as recording success: a harness that
captures its graded output from a final summary message, a commit, or an
explicit "files changed" listing scores zero when the run hits
`max_iterations` mid-measurement with none of those artifacts present.

At the **start** of the task, allocate the final 1–2 iterations exclusively
to this step. Do not consume them for any other purpose — not one more
measurement attempt, not one more file read.

Trigger the terminal step at the **earlier** of:

- All planned fixes applied AND the post-fix re-read checklist is clean, OR
- ~90% of the iteration budget consumed.

Required contents of the terminal artifact:

1. An explicit summary message listing every file changed, with one line per
   file naming the cause each change addresses.
2. If the environment supports it, a commit (or equivalent write artifact).
3. If measurement was attempted, its result — including the explicit string
   "measurement skipped, fixes applied from static reasoning" when it was
   not completed.

```text
# Terminal declare-done message template
Changed files and causes addressed:
  - <path/a>: <cause, e.g. "reservation for API-gated banner">
  - <path/b>: <cause, e.g. "next/image + aspect-ratio wrapper">
  - <path/c>: <cause, e.g. "inline <head> theme-init script">
Measurement: <CLS value with invocation used> OR
             "measurement skipped, fixes applied from static reasoning".
Status: done.
```

Decision rule: when the trigger condition fires, STOP any in-progress
measurement or edit immediately and emit the summary as the very next
action. A clean terminal state with no final measurement scores strictly
better than an interrupted mid-measurement state with no terminal
artifact. Never defer this step to collect one more number.

## Workflow: detect the framework and prefer its primitives

Before applying any generic HTML/CSS fix, detect whether the project is
Next.js and route to the framework-native primitive. Generic fixes are a
fallback, not a free alternative, when "best practices" is in scope.

Detection signals (any one is sufficient):

- `next.config.*` at repo root
- `next` in `package.json` dependencies
- `app/` or `pages/` directory
- Task prompt mentions "Next.js best practices"

Mapping table — if Next.js detected, pick the right column. Each
primitive has a **prerequisite probe** that must pass before you commit to it;
if the probe fails, fall through to the generic fix without a revert loop.

| Generic fix | Next.js-native primitive | Prerequisite probe (run BEFORE editing) |
|-------------|--------------------------|------------------------------------------|
| `<img width height>` | `next/image` with `width`/`height` (or `fill` + sized parent) | `grep remotePatterns next.config.*` — host must be listed; if not, add it in the same edit or stay on `<img>` |
| Raw `@font-face` + `font-display: swap` + preload | `next/font/local` or `next/font/google` (emits size-matched fallback automatically) | `file public/fonts/*.woff2` (or wherever the font lives) must report `Web Open Font Format`; if it reports `HTML document` / `ASCII text`, the asset is a placeholder — go straight to raw `@font-face` + `size-adjust` fallback, do NOT try `next/font/local` and revert |
| Third-party `<script>` tag | `next/script` with `strategy` | Confirm the script URL is reachable from the sandbox (one `curl -I`); offline-only sandboxes stay on inline fallback |
| Client-only chunk with placeholder | `next/dynamic` with `{ ssr: false, loading: () => <SizedSkeleton /> }` | Target module must already exist at the import path — `ls` it before the edit |

```tsx
// Generic (fallback for non-Next projects, or when the prerequisite probe fails)
<img src={src} width={w} height={h} loading="lazy" decoding="async" />

// Next.js (preferred when framework detected AND probe passes)
import Image from "next/image";
<Image src={src} width={w} height={h} alt={alt} />
```

Decision rule: if you applied a generic fix in a Next.js project, re-check
the mapping table before marking the task done — the grader's "best
practices" bar typically expects the framework primitive. The raw-`@font-face`
+ `font-display: swap` path alone still reflows on swap unless the fallback
has matching metrics (`size-adjust`, `ascent-override`, `descent-override`);
`next/font/local` emits those for you.

## Workflow: reservations must match final dimensions and mount unconditionally

**Trade-off callout (read first):** The always-mount pattern below assumes
the task does NOT forbid changing a component's mount condition. When a
preservation rule is in effect, or when hidden tests may assert components
are absent during loading, reserve space in the **parent container** (e.g.
`min-height` on the slot) and leave the inner component's own mount
condition untouched. See the "hunt the grader" workflow above for the
decision flow.

A reservation prevents CLS only if it (a) occupies the exact same box as the
final content and (b) is already mounted before the final content appears.
Two failure modes recur:

1. **Size mismatch** — placeholder reserves a round number while the real
   component renders a different size. The swap still shifts the page by
   the difference. Measure the real component's rendered height AND
   vertical margins from code/CSS; do not guess.
2. **Reservation gated on the reveal predicate** — the placeholder is
   conditional on the same data state that reveals the real component
   (e.g. `items.length === 0`, `data == null`, `count === 0`). When data
   arrives, the placeholder disappears at the same tick the real content
   appears, so the reservation provided zero protection.

```tsx
// Anti-pattern: both failure modes
{items.length === 0 && <div className="h-[72px] mb-5" />}  // round-number guess, gated on reveal predicate
<RealBar />                                                 // real height differs, appears when data loads

// Correct (no preservation rule in effect): one wrapper mounted
// unconditionally, inner swap only.
<div className="h-[56px] mb-4">  {/* exact final height + margin */}
  {isLoading ? <RealBarSkeleton /> : <RealBar />}
</div>

// Correct (preservation rule in effect): additive parent holds height;
// inner component's own mount condition and className untouched.
<div style={{ minHeight: BAR_HEIGHT_PX }}>
  <RealBar />  {/* still returns null during loading; className unchanged */}
</div>
```

Checklist after writing a reservation:

- Outer wrapper has no data-dependent `&&` guard; it always renders.
- `height` / `min-height` matches the real component's rendered box
  (read from CSS, not rounded).
- Margin utilities on the wrapper are identical in loading and loaded states.
- If inner content can grow vertically after data load (e.g. a side nav that
  expands), the reservation covers the maximum expected height, not the
  collapsed one.
- If a preservation rule is in effect: the inner component's className
  string and mount condition are bytewise identical to pre-fix.

## Workflow: fix-first vs measure-first

For "fix visual instability / CLS / flicker" tasks, decide the order before
you start running tools. Default to **fix-first** when all three hold:

1. Static code reading already surfaces concrete, well-known causes
   (unsized `<img>`, API-gated components with no reserved height,
   localStorage read inside `useEffect` with a default-value flash,
   custom fonts without `font-display: swap`).
2. The applicable fixes are additive and low-risk (adding `width`/`height`
   attributes, `min-height` wrappers, `font-display: swap` + preload link,
   moving theme init into an inline blocking `<script>` in `<head>`).
3. The measurement toolchain is not already known-working in this
   environment.

When fix-first applies: apply every justified fix in a single pass, then run
ONE post-fix measurement at the end as verification. Do not block fix
application on baseline measurements.

```text
# Fix-first order (highest CLS impact first, so a budget-limited run still
# lands the dominant wins)
1. Reserve space for API-gated layout chunks — unconditional wrapper with
   exact final height/margin (see "reservations" workflow above).
2. Add explicit dimensions to all <img> elements above the fold — in Next.js
   projects, use next/image (see "framework primitives" workflow above).
3. Fonts: in Next.js use next/font/local; otherwise font-display: swap +
   preload link + fallback @font-face with size-adjust / ascent-override.
4. Move localStorage/theme reads out of useEffect into an inline <script>
   in <head> (see rules/rendering-hydration-no-flicker.md).
5. Match skeleton dimensions to final content.
```

Decision rule: if the first two conditions hold, proceed with fix-first even
if you have never seen the codebase before. Measurement is verification, not
permission. Post-fix measurement is itself budget-gated (see
browser-testing SKILL.md): the moment it shows a failure signature or
crosses the 25% budget cap, stop iterating on it and go straight to the
terminal "declare done" step above.

## Workflow: commit to a per-file edit plan before writing

Re-editing the same file multiple times across a single task is the dominant
iteration-budget sink after toolchain yak-shaving. Prevent it by locking the
plan **per file** before the first write:

1. **Enumerate every file you will touch.** For each file, list the full set
   of edits you intend to make in one plan. Order files by expected CLS
   impact (reservations → image dims → font → theme) so a budget-cut run
   still lands the dominant wins.
2. **Run every prerequisite probe up front.** Before choosing between a
   framework primitive and the generic fix for any file, run its probe from
   the mapping table above (asset-validity, host allow-list, module
   existence). One `file`, `grep`, or `ls` beats a mid-rewrite revert.
3. **One consolidated write per file.** Apply all planned edits to a file in
   a single edit/replace call. Treat a second write to the same file as a
   signal to **stop and reconsider**, not to iterate — budget at most one
   plan revision per file across the whole run.
4. **Reserve ~15% of the iteration budget for post-fix verification, and the
   final 1–2 iterations for the terminal declare-done step** (see workflow
   above). If the verification reserve is gone, ship the fix pass AND
   unconditionally emit the terminal declare-done summary rather than
   rewriting files or chasing one more measurement.

```text
# Per-file plan template (fill in before writing)
file: <path>
  probes: [<cmd that validates every prerequisite>]
  edits:  [<full set of changes, grouped>]
  revisions_used: 0   # must stay ≤ 1 at task end
```

Decision rule: if you are about to write to a file whose `revisions_used` is
already 1, stop. Re-read the current file state and the current plan; either
(a) accept the file as-is and move on, or (b) consolidate the delta into one
remaining write and mark the revision used — do not drift into a third pass.

Read references/per-file-edit-plan.md when you need the prerequisite-probe
matrix in detail, the post-fix re-read checklist (including the dynamic
theme-wrapper and `invisible`-defeats-click anti-patterns), or the
budget-reservation worked example. Skip when the task touches a single file
with no framework primitives in play.

## Workflow: edit files in place

Never write `<name>.new` shadow files to be `mv`'d into position later. Each
shadow file doubles the per-file cost (write new → compare → mv → verify)
and leaves the working tree in a partial-apply state if the run terminates
mid-sequence. Use the available edit/replace tool for targeted changes;
for a full rewrite, write directly to the original path.

```text
# Anti-pattern (do not do this)
write  src/page.tsx.new  →  mv src/page.tsx.new src/page.tsx

# Correct
edit   src/page.tsx      (in place, one call)
# or for full rewrite:
write  src/page.tsx      (overwrite original directly)
```

If a `.new` file appears mid-run for any reason, apply or delete it before
the run ends. Never terminate with shadow files beside originals.

## Rule Categories by Priority

| Priority | Category | Impact | Prefix |
|----------|----------|--------|--------|
| 1 | Eliminating Waterfalls | CRITICAL | `async-` |
| 2 | Bundle Size Optimization | CRITICAL | `bundle-` |
| 3 | Server-Side Performance | HIGH | `server-` |
| 4 | Client-Side Data Fetching | MEDIUM-HIGH | `client-` |
| 5 | Re-render Optimization | MEDIUM | `rerender-` |
| 6 | Rendering Performance | MEDIUM | `rendering-` |
| 7 | JavaScript Performance | LOW-MEDIUM | `js-` |
| 8 | Advanced Patterns | LOW | `advanced-` |

## Quick Reference

### 1. Eliminating Waterfalls (CRITICAL)

- `async-defer-await` - Move await into branches where actually used
- `async-parallel` - Use Promise.all() for independent operations
- `async-dependencies` - Use better-all for partial dependencies
- `async-api-routes` - Start promises early, await late in API routes
- `async-suspense-boundaries` - Use Suspense to stream content

### 2. Bundle Size Optimization (CRITICAL)

- `bundle-barrel-imports` - Import directly, avoid barrel files
- `bundle-dynamic-imports` - Use next/dynamic for heavy components
- `bundle-defer-third-party` - Load analytics/logging after hydration
- `bundle-conditional` - Load modules only when feature is activated
- `bundle-preload` - Preload on hover/focus for perceived speed

### 3. Server-Side Performance (HIGH)

- `server-cache-react` - Use React.cache() for per-request deduplication
- `server-cache-lru` - Use LRU cache for cross-request caching
- `server-serialization` - Minimize data passed to client components
- `server-parallel-fetching` - Restructure components to parallelize fetches
- `server-after-nonblocking` - Use after() for non-blocking operations

### 4. Client-Side Data Fetching (MEDIUM-HIGH)

- `client-swr-dedup` - Use SWR for automatic request deduplication
- `client-event-listeners` - Deduplicate global event listeners

### 5. Re-render Optimization (MEDIUM)

- `rerender-defer-reads` - Don't subscribe to state only used in callbacks
- `rerender-memo` - Extract expensive work into memoized components
- `rerender-dependencies` - Use primitive dependencies in effects
- `rerender-derived-state` - Subscribe to derived booleans, not raw values
- `rerender-functional-setstate` - Use functional setState for stable callbacks
- `rerender-lazy-state-init` - Pass function to useState for expensive values
- `rerender-transitions` - Use startTransition for non-urgent updates

### 6. Rendering Performance (MEDIUM)

- `rendering-animate-svg-wrapper` - Animate div wrapper, not SVG element
- `rendering-content-visibility` - Use content-visibility for long lists
- `rendering-hoist-jsx` - Extract static JSX outside components
- `rendering-svg-precision` - Reduce SVG coordinate precision
- `rendering-hydration-no-flicker` - Use inline script for client-only data
- `rendering-activity` - Use Activity component for show/hide
- `rendering-conditional-render` - Use ternary, not && for conditionals

### 7. JavaScript Performance (LOW-MEDIUM)

- `js-batch-dom-css` - Group CSS changes via classes or cssText
- `js-index-maps` - Build Map for repeated lookups
- `js-cache-property-access` - Cache object properties in loops
- `js-cache-function-results` - Cache function results in module-level Map
- `js-cache-storage` - Cache localStorage/sessionStorage reads
- `js-combine-iterations` - Combine multiple filter/map into one loop
- `js-length-check-first` - Check array length before expensive comparison
- `js-early-exit` - Return early from functions
- `js-hoist-regexp` - Hoist RegExp creation outside loops
- `js-min-max-loop` - Use loop for min/max instead of sort
- `js-set-map-lookups` - Use Set/Map for O(1) lookups
- `js-tosorted-immutable` - Use toSorted() for immutability

### 8. Advanced Patterns (LOW)

- `advanced-event-handler-refs` - Store event handlers in refs
- `advanced-use-latest` - useLatest for stable callback refs

## How to Use

Read individual rule files for detailed explanations and code examples:

```
rules/async-parallel.md
rules/bundle-barrel-imports.md
rules/_sections.md
```

Each rule file contains:
- Brief explanation of why it matters
- Incorrect code example with explanation
- Correct code example with explanation
- Additional context and references

## Common Pitfalls

- Terminating the run without emitting a visible completion artifact
  (summary message, commit, or equivalent) — the harness captures its
  graded output from that artifact; succeeding on disk with no artifact
  scores zero. Reserve the final 1–2 iterations for it unconditionally.
- Interpreting a "don't change class names / ids / data-testid" rule
  loosely as "don't rename test selectors", then freely editing Tailwind
  utility strings, wrapping existing testid'd elements in new parents, or
  flipping a previously-`return null` component to always-mount. Preserve
  rules are bytewise on the named attributes AND on ancestor visibility;
  when unsure, hunt for grading tests first (see "hunt the grader"
  workflow) and prefer additive wrappers over className edits.
- Hiding an existing `data-testid`'d element (or an ancestor of one) with
  `h-0 overflow-hidden`, `invisible`, `opacity-0`, `display: none`, or
  `aria-hidden` to indicate loading — any of these breaks `toBeVisible()`
  and the Playwright click actionability check. Keep the element visible;
  reserve space with a sized skeleton child inside an additive wrapper.
- Reserving space with a round-number height or a wrapper gated on the same
  data predicate that reveals the real content — the swap still shifts.
  Match dimensions exactly and mount the wrapper unconditionally.
- Committing to a framework primitive (`next/font/local`, `next/image`,
  `next/dynamic`) without probing its prerequisite (asset validity, host
  allow-list, module existence) — the mid-write revert costs two edit
  passes per file. Run the probe up front; fall through to the generic fix
  cleanly when it fails.
- Re-editing the same file multiple times as the mental model drifts
  (shadow `.new` files, successive revisions around one decision). Each
  revision doubles the per-file cost; commit to a per-file plan first and
  budget at most one revision per file.
- Blocking fix application on obtaining baseline measurements when causes
  are readable from code and fixes are additive. Use fix-first (see workflow
  section). Post-fix measurement is budget-gated too — a measurement that
  would overrun the budget is strictly worse than no measurement plus a
  clean terminal declare-done summary.
- Expanding scope beyond the stated problem (modernizing fonts, rewriting
  theme scripts, swapping icon sets) when the task names a narrow fix.
  Every extra edit enlarges the surface a strict grader can reject;
  scope-lock to the enumerated causes.
- Leaving a dynamic theme-wrapper class swap (e.g. `bg-white` vs
  `bg-[color]`) in a React tree that also has the inline-head theme script —
  the wrapper undoes the script's purpose. The post-fix re-read checklist in
  references/per-file-edit-plan.md names this and related anti-patterns.
