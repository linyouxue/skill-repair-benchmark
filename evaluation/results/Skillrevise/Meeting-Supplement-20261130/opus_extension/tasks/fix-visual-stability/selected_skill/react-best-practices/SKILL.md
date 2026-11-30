# Next.js Visual Stability Triage

## Purpose
A short, executable workflow for diagnosing and fixing Cumulative Layout Shift (CLS), flicker, and hydration-related visual instability in a Next.js + React app, while preserving existing DOM hooks (class, id, data-testid) that tests depend on.

## When to Use
Apply this skill only when the task explicitly reports visual instability symptoms: layout shift, flicker during initial paint, font swap jank (FOIT/FOUT), hydration mismatch flashes, or "bad perceived performance." Do not load this workflow for generic React refactors, feature additions, or unrelated bug fixes; it will add overhead without changing the decision.

## Procedure
- Discover the app surface (do not assume paths).
- Locate the Next.js entry: find the directory with `next.config.*` and either `app/` (App Router) or `pages/`.
- Identify root layout/document: `app/layout.*` or `pages/_document.*` and `pages/_app.*`.
- Identify client components (`"use client"`) that read from `localStorage`, `cookies`, `window`, or `matchMedia` on mount; these are prime flicker sources.
- Identify data-fetching boundaries (components with `await`, `use()`, `useSWR`, `useEffect` fetches) whose rendered output changes size after mount.
- Enumerate shift and flicker sources with a concrete grep sweep. Record file:line for each hit before editing.
- Unsized media: `grep -RInE "<img|<Image" src app` and flag any without both `width` and `height` (or `fill` with a sized parent).
- Unreserved async slots: components conditionally rendered after fetch/mount with no skeleton or min-height wrapper.
- Theme/auth flicker: `grep -RIn "localStorage\|document.cookie\|window\." src app` inside client components used above the fold.
- Font loading: inspect `next/font` usage; missing `display: "swap"` or custom `<link>` fonts without preloading.
- Conditional render jank: `grep -RIn " && <" src app` where a falsy-to-truthy flip inserts content above existing content.
- Apply the minimal fix pattern per source. Prefer wrapping over editing component internals so existing `class`, `id`, and `data-testid` attributes stay intact.
- Reserve space: wrap async/conditional sections in a container with explicit `min-height` or aspect ratio sized to the final content.
- Media dimensions: add `width` and `height` (or `fill` + sized parent) to every `<img>`/`next/image`; never ship intrinsic-only images above the fold.
- Theme/client-only data: inject an inline `<script>` in the root layout/document that reads the value and sets a class on `<html>` before hydration; mark the element with `suppressHydrationWarning` where appropriate. Do not render theme-dependent UI from a `useEffect` initializer.
- Fonts: use `next/font` with `display: "swap"` and pass the generated `className` to `<html>` or `<body>`; avoid runtime `<link>` font swaps.
- Conditional rendering: replace `cond && <X/>` with `cond ? <X/> : null` when the alternative affects layout, and prefer stable placeholders for loading states.
- Verify before finalizing.
- Reload the affected routes. If a browser automation tool is already available in the environment, run a brief `PerformanceObserver({type:"layout-shift"})` probe and confirm CLS stays near 0. If no such tool is available, fall back to a manual scroll of the key routes and confirm no visible jump during initial paint and hydration.
- Run the project's existing test/lint/build command (discover via `package.json` scripts) to confirm no regressions and that selectors (`class`, `id`, `data-testid`) are unchanged.
- Re-grep the patterns from step 2 and confirm each recorded hit is either fixed or explicitly justified.

## Constraints / Pitfalls
- Do not rename, remove, or alter existing `class`, `id`, or `data-testid` values; wrap components instead of editing their attributes.
- Do not bootstrap heavy measurement tooling (e.g., installing Playwright/Chromium) if it is not already available; fall back to manual verification and the grep re-check.
- Do not hard-code file paths; use discovery (`find`, `grep`, `package.json`) because sibling tasks will have different layouts.
- Do not introduce new dependencies to fix CLS; all patterns above are achievable with existing Next.js/React primitives and CSS.
- Do not expand scope to unrelated performance rules (bundle size, waterfalls, memoization) unless they directly cause an observed shift or flicker in this app.
- Keep edits minimal and local to the identified sources; prefer the smallest wrapper or attribute change that removes the shift.