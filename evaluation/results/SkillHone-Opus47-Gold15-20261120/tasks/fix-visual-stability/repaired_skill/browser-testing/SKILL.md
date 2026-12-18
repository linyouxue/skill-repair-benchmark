---
name: browser-testing
description: "VERIFY your changes work. Measure CLS, detect theme flicker, test visual stability, check performance. Use BEFORE and AFTER making changes to confirm fixes. Includes ready-to-run scripts: measure-cls.ts, detect-flicker.ts"
---

# Performance Measurement with Playwright CDP

Diagnose performance issues and visual instability by measuring actual load
times, network activity and layout shifts in a real browser.

## Workflow: measure first, measure again

1. **Baseline** — run `measure-cls.ts --scroll` and `detect-flicker.ts` on the
   unmodified app. Record the numbers.
2. **Fix** the root cause identified from the shift `sources` (see below).
3. **Re-measure** and compare. The fix is done when CLS drops and flicker is
   gone — not when the code "looks right".

> **Stop after ~2-3 failed attempts to get a measurement working.** A hung
> script is an environment problem, not a reason to keep grinding. Use the
> fallbacks in [Troubleshooting](#troubleshooting) below, then measure directly
> in the browser console or reason from the code. Do not burn your whole
> iteration budget fighting the harness.

## Run from the app directory

The scripts `require('playwright')` and by default land in `process.cwd()`.
**`cd` into the project root first** (the folder with `node_modules/`) so
Playwright resolves from the app's own dependencies:

```bash
cd /app                      # project root, wherever the app lives
SKILL=/path/to/this/skill    # directory containing this SKILL.md
npx ts-node "$SKILL/measure-cls.ts" http://localhost:3000 --scroll
```

If `playwright` lives somewhere unusual, set the project dir via the current
directory and, if needed, point directly at a browser:

```bash
PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH=/path/to/chrome npx ts-node "$SKILL/measure-cls.ts" ...
```

## Quick Start

A `measure.ts` script is included in this skill's directory. Find it and run:

```bash
# Measure a page (outputs JSON with waterfall data)
cd <project-root>
npx ts-node <path-to-this-skill>/measure.ts http://localhost:3000

# Measure an API endpoint
npx ts-node <path-to-this-skill>/measure.ts http://localhost:3000/api/products
```

The script is in the same directory as this SKILL.md file. Each script also
honors `--timeout=<ms>` (hard exit, default 60-90s) so it can never hang a run
forever.

## Understanding the Output

The script outputs JSON with:

```json
{
  "url": "http://localhost:3000",
  "totalMs": 1523,
  "requests": [
    { "url": "http://localhost:3000/", "ms": 45.2, "startMs": 0, "parallel": false },
    { "url": "http://localhost:3000/api/products", "ms": 512.3, "startMs": 45, "parallel": false },
    { "url": "http://localhost:3000/api/featured", "ms": 301.1, "startMs": 557, "parallel": false }
  ],
  "metrics": {
    "JSHeapUsedSize": 4521984,
    "LayoutCount": 12,
    "ScriptDuration": 0.234
  }
}
```

`parallel` is `true` when a request started while an earlier one was still in
flight. A run of `"parallel": false` is the signature of sequential `await`s.

### Reading the Waterfall

The `requests` array shows network timing. Look for **sequential patterns**:

```
BAD (sequential - each waits for previous):
  /api/products    |████████|                        512ms
  /api/featured             |██████|                 301ms  (starts AFTER products)
  /api/categories                  |████|            201ms  (starts AFTER featured)
  Total: 1014ms

GOOD (parallel - all start together):
  /api/products    |████████|                        512ms
  /api/featured    |██████|                          301ms  (starts SAME TIME)
  /api/categories  |████|                            201ms  (starts SAME TIME)
  Total: 512ms (just the slowest one)
```

### Key Metrics

| Metric | What it means | Red flag |
|--------|---------------|----------|
| `totalMs` | Total page load time | > 1000ms |
| `JSHeapUsedSize` | Memory used by JS | Growing over time |
| `LayoutCount` | Layout recalculations | > 50 per page |
| `ScriptDuration` | Time in JS execution | > 0.5s |

## What to Look For

| Symptom | Likely Cause | Fix |
|---------|--------------|-----|
| Requests in sequence | Sequential `await` statements | Use `Promise.all()` |
| Same URL requested twice | Fetch before cache check | Check cache first |
| Long time before response starts | Blocking operation before sending | Make it async/non-blocking |
| High LayoutCount | Components re-rendering | Add `React.memo`, `useMemo` |

## Measuring API Endpoints Directly

For quick API timing without browser overhead:

```typescript
async function measureAPI(url: string) {
  const start = Date.now();
  const response = await fetch(url);
  const elapsed = Date.now() - start;
  return { url, time_ms: elapsed, status: response.status };
}

// Example
const endpoints = [
  'http://localhost:3000/api/products',
  'http://localhost:3000/api/products?cache=false',
  'http://localhost:3000/api/checkout',
];

for (const endpoint of endpoints) {
  const result = await measureAPI(endpoint);
  console.log(`${endpoint}: ${result.time_ms}ms`);
}
```

## How the Measurement Script Works

The script uses Chrome DevTools Protocol (CDP) to intercept browser internals:

1. **Network.requestWillBeSent** - Event fired when request starts, we record timestamp
2. **Network.responseReceived** - Event fired when response arrives, we calculate duration
3. **Performance.getMetrics** - Returns Chrome's internal counters (memory, layout, script time)

This gives you the same data as Chrome DevTools Network tab, but programmatically.

Requests are keyed by CDP `requestId` (never by URL), so the same endpoint can
appear more than once without one entry overwriting another.

## Visual Stability Measurement

### Measure CLS (Cumulative Layout Shift)

```bash
cd <project-root>
npx ts-node <path-to-this-skill>/measure-cls.ts http://localhost:3000 --scroll
```

Output:
```json
{
  "url": "http://localhost:3000",
  "cls": 0.42,
  "rating": "poor",
  "shiftCount": 4,
  "shifts": [
    { "value": 0.15, "timeMs": 1640, "sources": [{"node": "div[data-testid=promo-banner]", "x": 0, "y": 200, "width": 1280, "height": 0}] }
  ]
}
```

CLS is collected with a `PerformanceObserver` injected before the page runs,
which is the number Chrome reports to real-user metrics. The `sources` tell you
**exactly which element moved** (it prints the tag, id and `data-testid`), so you
can map a shift straight to a component. Prefer this to guessing from a raw
score.

`--settle=<ms>` (default 4000) controls how long to wait for delayed content
before reading the score. Raise it if the page has slow/banner data (a late
network response of ~3s needs `--settle=4500`).

### CLS Thresholds

| CLS Score | Rating | Action |
|-----------|--------|--------|
| < 0.1 | Good | No action needed |
| 0.1 - 0.25 | Needs Improvement | Review shift sources |
| > 0.25 | Poor | Fix immediately |

### Detect Theme Flicker

```bash
cd <project-root>
npx ts-node <path-to-this-skill>/detect-flicker.ts http://localhost:3000 dark
```

Seeds the stored theme (default `localStorage["theme"] = "dark"`) *before*
navigation, samples the rendered background at first paint and again after the
app settles, and reports whether the first paint was already correct. Use
`--key=<storageKey>` / `--value=<value>` when the app stores its theme another
way (e.g. `--key=color-scheme --value=dark`).

No image library is needed: it compares computed background luminance, so it
runs even if `pngjs` is not installed.

### Accurate CLS Measurement

CLS only measures shifts **within the viewport**. Content that loads below the fold doesn't contribute until you scroll. For accurate measurement:

**Recommended testing sequence:**
1. Load page
2. Wait 3 seconds (let late-loading content appear)
3. Scroll to bottom
4. Wait 2 seconds
5. Trigger 1-2 UI actions (theme toggle, filter click, etc.)
6. Wait 2 seconds
7. Read final CLS

```bash
# Basic measurement (may miss shifts from late content)
npx ts-node <path-to-this-skill>/measure-cls.ts http://localhost:3000

# With scrolling (catches more shifts)
npx ts-node <path-to-this-skill>/measure-cls.ts http://localhost:3000 --scroll
```

**Why measurements vary:**
- Production vs development builds have different timing
- Viewport size affects what's "in view" during shifts
- setTimeout delays vary slightly between runs
- Network conditions affect when content loads

The relative difference (before/after fix) matters more than absolute values.

### Common CLS Causes

| Shift Source | Likely Cause | Fix |
|--------------|--------------|-----|
| `<img>` elements | Missing width/height | Add dimensions or use `next/image` |
| Theme wrapper | Hydration flicker | Use inline script before React |
| Skeleton loaders | Size mismatch | Match skeleton to final content size |
| Dynamic banners | No reserved space | Add `min-height` to container |
| Late-loading sidebars | Content appears and pushes main content | Reserve space with CSS or show placeholder |
| Pagination/results bars | UI element appears after data loads | Show immediately with loading state |
| Font loading | Custom fonts cause text reflow | Use `font-display: swap` or preload fonts |

## Troubleshooting

Browsers on these machines are **not guaranteed to match the installed
Playwright version**. Most failures below are environment issues, not app bugs.
The scripts already work around the common ones; the manual steps are here for
when the workaround is not enough.

### `Executable doesn't exist at .../chrome-headless-shell-XXXX/...`

Playwright is pinned to a browser revision that is not downloaded. `sudo` is
often unavailable and the install dir may be read-only, so **do not** try to
`npx playwright install` first — find the browser that *is* there:

```bash
ls /opt/ms-playwright/ ~/.cache/ms-playwright/ 2>/dev/null
find / -name 'headless_shell' -o -name 'chrome-headless-shell' \
  -o -name 'chrome' -path '*chrome-linux*' 2>/dev/null | head
```

The scripts do this automatically (`lib/browser.ts` scans Playwright's cache
dirs and system locations, newest-first, and passes the result to
`chromium.launch({ executablePath })`). If discovery misses, point it manually:

```bash
PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH=/opt/ms-playwright/chromium_headless_shell-1148/chrome-linux/headless_shell \
  npx ts-node "$SKILL/measure-cls.ts" http://localhost:3000
```

### The script hangs / never prints

Almost always `waitUntil: 'networkidle'`. A page that polls, holds a websocket,
or loads a slow third-party image never goes idle, so `goto` blocks forever.
The scripts never use `networkidle`; they wait for `domcontentloaded` (+ a
best-effort `load`) and then a fixed settle time. If you write your own script,
do the same:

```ts
await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 20000 });
await page.waitForTimeout(4000); // explicit settle instead of networkidle
```

Also block external image hosts (the scripts stub `picsum.photos` /
`images.unsplash.com` with a local placeholder) so an offline box does not stall
the load.

### `ts-node` is slow or appears to hang

Type-stripping plus compilation can take a few seconds and the *first* request
to a dev server also compiles the page. Give it headroom (`--timeout=90000`) and
warm the server once with `curl` before measuring. If `ts-node` still stalls,
run a `.mjs` equivalent with plain `node`.

### CLS reads `0` when shifts clearly happen

Two usual causes:
1. You are reading the CDP `Performance.getMetrics` counter `CumulativeLayoutShift`
   — it is unreliable for a single load. Use the `PerformanceObserver`
   (`layout-shift` entries) approach in `measure-cls.ts`.
2. The shifting element was below the fold. Always pass `--scroll`.

### Measurement validates a broken assumption

A `cls: 0` from a page you *know* jumps usually means the external images were
blocked or the late data had not arrived yet — increase `--settle`, or confirm
the API the page calls is actually running (a failed fetch renders nothing and
therefore shifts nothing).
