# Measurement Troubleshooting

Triage ladder for when the smoke-test invocation of a preloaded measurement
script (`measure-cls.ts`, `detect-flicker.ts`, `measure.ts`) fails or hangs.
Apply steps in order. After each step, re-run the smoke test with `timeout`
and verify JSON output before continuing.

## Trigger

Read this chapter when any of the following is observed during a smoke test:

- The command hangs past the `timeout` wrapper (no JSON produced).
- The command exits non-zero with messages mentioning Playwright, chromium,
  `browserType.launch`, or `ts-node`.
- The browser launches but the page never reaches the wait condition.
- Output is empty or truncated.

Skip this chapter when the smoke-test command returned a well-formed JSON
object — proceed directly to applying the measurement result.

## Step 1: Classify the failure

Run the smoke test once more capturing stderr:

```bash
timeout 30 npx ts-node <path-to-this-skill>/measure-cls.ts <url> 2>&1 | tail -40
```

Match the output against one of the four buckets below. Each bucket has one
runtime branch and a verification step. If none match, continue to Step 5
(skip measurement).

## Step 2: `ts-node` startup failure or binary missing entirely

Symptom A — `ts-node` missing from PATH: pre-flight probe
`which ts-node` returns nothing, and the `npx ts-node …` invocation hangs
until the `timeout` wrapper kills it with no stack trace. Root cause: `npx`
tries to fetch `ts-node` from the npm registry silently; in an offline or
restricted sandbox this never resolves.

Branch — do NOT retry `npx`. Either (a) switch to an already-installed
alternative under the same sandbox (`which tsx node` — `tsx` can run `.ts`
directly if present), or (b) if a pre-compiled `.js` sibling of the script
already exists, invoke `node` against it directly, or (c) go to Step 5
(skip measurement). Do NOT run `npm install -g ts-node` on the fly; a
single install attempt that fails leaves the toolchain in a worse state
than skipping measurement.

```bash
# Alternative runner probe
which tsx && timeout 30 tsx <path-to-this-skill>/measure-cls.ts <url>
# OR pre-compiled JS sibling
[ -f <path-to-this-skill>/measure-cls.js ] && \
  timeout 30 node <path-to-this-skill>/measure-cls.js <url>
```

Symptom B — `ts-node` present but fails at startup: stack trace references
`ts-node`, `TypeScript`, or `tsconfig`.

Branch A — try running with a fresh resolver:

```bash
timeout 30 npx --yes ts-node --transpile-only \
  <path-to-this-skill>/measure-cls.ts <url>
```

Branch B — if `--transpile-only` still fails, convert the invocation to node
directly against a pre-compiled copy only if one already exists; do NOT write
a new JS port of the script.

Verification: re-run the smoke test. If it still fails after both branches,
proceed to Step 5 (do not keep iterating on ts-node).

## Step 3: Playwright library / browser version mismatch

Symptom: error mentions `Executable doesn't exist`, `chromium-<digits>`, or
`browserType.launch: Browser … not installed`.

```bash
# Inspect the installed browser version
ls /opt/ms-playwright 2>/dev/null || ls ~/.cache/ms-playwright 2>/dev/null
```

Branch A — library newer than browser: pin the library to match.

```bash
# Replace <ver> with the version embedded in the directory name
# (e.g. chromium-1148 → playwright@1.40.x; pick the matching line
# from https://playwright.dev/docs/release-notes if unclear).
npm i -D playwright@<ver>
```

Branch B — cannot change the library: set `executablePath` via env and re-run.

```bash
export PLAYWRIGHT_BROWSERS_PATH=/opt/ms-playwright
# Patch the script invocation (one-line edit) to pass executablePath
# pointing to the chrome binary under /opt/ms-playwright/chromium-*/chrome-linux/chrome
```

Verification: re-run the smoke test with `timeout 30`. If JSON appears,
proceed. If not after both branches, go to Step 5.

## Step 4: Page never reaches wait condition

Symptom: browser launches, request log appears, but the command hangs until
`timeout` kills it. Common cause: `waitUntil: 'networkidle'` on pages that
load third-party CDNs (image hosts, analytics, trackers) which keep opening
connections.

Branch A — relax the wait condition. Edit the preloaded script's `page.goto`
call to use `domcontentloaded` or `load` plus a bounded explicit wait:

```typescript
await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 15000 });
await page.waitForTimeout(3000); // let late content paint
```

Branch B — block the slow third-party host at the route level:

```typescript
await page.route('**/*', (route) => {
  const u = route.request().url();
  if (/(slow-cdn-host|analytics|tracker)/.test(u)) return route.abort();
  return route.continue();
});
```

Verification: re-run smoke test. CLS JSON should appear within ~10 seconds.
If the hang persists, proceed to Step 5.

## Step 5: Skip measurement; apply code-reading fixes and declare done

If Steps 1–4 have not yielded a working measurement within ~25% of the total
iteration budget, stop iterating on the toolchain. Switch to the
no-measurement fix path:

```text
1. List causes readable from static code review (missing img dimensions,
   API-gated components without reservations, theme in useEffect,
   missing font-display, etc.).
2. Apply the standard additive fixes for each cause (see react-best-practices
   workflow section).
3. After all fixes land, attempt ONE final measurement (with the best-known
   invocation from Steps 1–4). If it still fails, accept the fix without
   quantitative confirmation; the static reasoning stands on its own.
4. Unconditionally proceed to the react-best-practices "terminal declare
   done" workflow — emit the summary message BEFORE the iteration budget
   runs out, regardless of whether numbers were produced.
```

Verification: confirm every enumerated cause has a corresponding edit in the
diff before terminating, AND that the terminal declare-done summary message
has been emitted. If any cause is unaddressed, apply its standard fix
before the run ends — do not leave half-applied state. If the terminal
summary has not been emitted, emit it now as the very next action.
