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



## 🚨 CLS / Visual Stability Repair Playbook (READ FIRST for layout-shift tasks)

When a task mentions layout shift, CLS, visual instability, jank, or content jumping, follow this ordered checklist. Do NOT batch edits — apply one fix, re-measure CLS, then iterate.

### Step 1 — FIX ALL IMAGES FIRST (highest-impact, most-missed fix)

Audit every `<img>` and `next/image` on the page. Each MUST have explicit `width` and `height` attributes (or an `aspect-ratio` CSS rule on the element itself). Product card images are the #1 offender. Preserve existing `className`, `id`, `data-testid`, `alt`, and `src`.

Before:
```jsx
<img src={product.image} alt={product.name} data-testid="product-image" className="product-img" />
```
After:
```jsx
<img
  src={product.image}
  alt={product.name}
  data-testid="product-image"
  className="product-img"
  width={300}
  height={300}
/>
```
For `next/image`, always pass `width` and `height` (or use `fill` inside a parent with fixed dimensions / `aspect-ratio`). If you cannot modify the tag, add CSS: `[data-testid="product-image"] { aspect-ratio: 1 / 1; width: 100%; height: auto; }`.

Verification: `document.querySelectorAll('[data-testid="product-image"]')` — every image must have both `width` and `height` attributes OR a non-`auto` computed `aspect-ratio`. Target: 15/15, not 0/15.

### Step 2 — Reserve exact space for async / late-mounting components

For any component that mounts, fetches, or appears after initial render (banners, side panes, results bars, skeletons, ads), wrap it in a container with a reserved `min-height` / `min-width` or `aspect-ratio` that matches the loaded size EXACTLY. Do not estimate from `py-*` + line-height — open DevTools, render the loaded component, and read the actual pixel height from the Elements panel box model. Under-reserving causes residual CLS; over-reserving causes blank gaps but still passes.

Render a sized placeholder (skeleton div with the same dimensions) rather than conditional `null ↔ content`. Never `return null` before data arrives if the component occupies layout space.

```jsx
// BAD: null → content causes shift
{data ? <Banner /> : null}

// GOOD: reserved wrapper + skeleton
<div style={{ minHeight: 224 }}>
  {data ? <Banner /> : <div className="skeleton" style={{ height: 224 }} />}
</div>
```

### Step 3 — Mandatory completion checklist (ALL must be true before stopping)

- [ ] Every `<img>` and `next/image` tag has explicit `width` + `height` (or `aspect-ratio` CSS). Verify count equals total.
- [ ] Every async/delayed component is wrapped in a container with correctly-sized reserved space measured from the actual rendered element.
- [ ] No `return null` or `{cond && <X />}` patterns for components that occupy layout space — use sized placeholders.
- [ ] CLS re-measured via `browser-testing`'s `measure-cls.ts` (or equivalent PerformanceObserver script) AFTER the fixes, and the value is **< 0.1**.
- [ ] No `className`, `id`, or `data-testid` was changed.

### Step 4 — Iterate: fix → measure → fix

After each logical fix (e.g., images done, or one banner reserved), re-run the CLS measurement. If CLS is still ≥ 0.1, identify which element shifted (PerformanceObserver entries include `sources[].node`) and fix that specific element next. Do NOT spend the iteration budget writing speculative multi-file rewrites before measuring.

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
