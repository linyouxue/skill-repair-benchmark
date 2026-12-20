// Shared launch/navigation helpers for the browser-testing scripts.
//
// Why this file exists: on real machines the Playwright version that sits in
// node_modules often does NOT match the browser builds that are downloaded to
// disk. A launch then throws
//   browserType.launch: Executable doesn't exist at .../chromium_headless_shell-XXXX/...
// and downloading more browsers is frequently blocked (no network / no sudo /
// read-only install dir). These helpers find whatever Chromium/Chrome build is
// already installed and pass it as `executablePath`, so the scripts run without
// any extra setup.
//
// Every helper is synchronous + dependency free so it can be called before the
// first `await`.

import { existsSync, readdirSync } from 'node:fs';
import { createRequire } from 'node:module';
import { homedir } from 'node:os';
import { join, resolve } from 'node:path';

const requireFromHere = createRequire(import.meta.url);

/** First existing path out of `candidates`, or undefined. */
export function firstExisting(candidates: (string | undefined | null)[]): string | undefined {
  for (const c of candidates) {
    if (!c) continue;
    try {
      if (existsSync(c)) return c;
    } catch {
      /* unreadable path: skip */
    }
  }
  return undefined;
}

function versionKey(name: string): number {
  const m = name.match(/(\d+)/);
  return m ? Number(m[1]) : 0;
}

function newestFirst(names: string[]): string[] {
  return [...names].sort((a, b) => versionKey(b) - versionKey(a));
}

/**
 * Directories where Playwright keeps its downloaded browsers.
 * Honours PLAYWRIGHT_BROWSERS_PATH and falls back to the usual defaults.
 */
export function browserCacheDirs(): string[] {
  const dirs: string[] = [];
  const env = process.env.PLAYWRIGHT_BROWSERS_PATH;
  if (env && env !== '0') dirs.push(resolve(env));
  dirs.push(resolve(process.cwd(), 'node_modules', 'playwright-core', '.local-browsers'));
  dirs.push(resolve(process.cwd(), 'node_modules', 'playwright', '.local-browsers'));
  dirs.push('/opt/ms-playwright');
  dirs.push('/ms-playwright');
  dirs.push(join(homedir(), '.cache', 'ms-playwright'));
  dirs.push(join(homedir(), 'Library', 'Caches', 'ms-playwright'));
  dirs.push('.local-browsers');
  // Sibling of the cwd: common when scripts live outside the app root.
  dirs.push(resolve(process.cwd(), '..', 'node_modules', 'playwright-core', '.local-browsers'));
  return dirs.filter((d, i) => dirs.indexOf(d) === i);
}

/**
 * Paths to Chrome/Chromium executables that are already on disk.
 *
 * Start from the environment override, then look INSIDE Playwright's browser
 * directories (both the full `chromium-<rev>` build and the lightweight
 * `chromium_headless_shell-<rev>` build), then common system locations.
 * The first match is returned; it is not guaranteed to be the exact revision
 * the installed Playwright wants, but any recent Chromium is fine for
 * measuring layout shifts.
 */
export function findChromiumExecutable(): string | undefined {
  const candidates: string[] = [];
  const env = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH || process.env.CHROME_PATH;
  if (env) candidates.push(env);

  for (const dir of browserCacheDirs()) {
    let entries: string[] = [];
    try {
      entries = readdirSync(dir);
    } catch {
      continue;
    }
    const shells = newestFirst(entries.filter((e) => /^chromium_headless_shell-\d+$/.test(e)));
    const full = newestFirst(entries.filter((e) => /^chromium-\d+$/.test(e)));
    for (const name of [...shells, ...full]) {
      const base = join(dir, name, 'chrome-linux');
      candidates.push(join(base, 'chrome-headless-shell')); // Playwright >= ~1.49 name
      candidates.push(join(base, 'headless_shell')); // older name
      candidates.push(join(base, 'headless_shell-linux64', 'chrome-headless-shell'));
      if (name.startsWith('chromium-')) {
        candidates.push(join(base, 'chrome'));
        candidates.push(join(base, 'chrome-linux64', 'chrome'));
      }
    }
    // macOS layout: chromium-<rev>/chrome-mac/Chromium.app/...
    for (const name of [...shells, ...full]) {
      candidates.push(join(dir, name, 'chrome-mac', 'Chromium.app', 'Contents', 'MacOS', 'Chromium'));
    }
  }

  candidates.push(
    '/usr/bin/chromium',
    '/usr/bin/chromium-browser',
    '/usr/bin/google-chrome',
    '/usr/bin/google-chrome-stable',
    '/snap/bin/chromium',
    '/usr/local/bin/chromium',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
  );

  return firstExisting(candidates);
}

/**
 * Load Playwright, preferring a copy installed in the project we are measuring
 * (`projectDir/node_modules`) over whatever happens to be resolvable from this
 * script's own directory. Returns `null` when Playwright is not installed.
 */
export function loadPlaywright(projectDir: string = process.cwd()): any {
  const tries: string[] = [];
  if (projectDir) tries.push(resolve(projectDir, 'node_modules', 'playwright'));
  tries.push('playwright');
  for (const spec of tries) {
    try {
      const mod = requireFromHere(spec);
      if (mod && mod.chromium) return mod;
    } catch {
      /* try next */
    }
  }
  return null;
}

export interface LaunchOptions {
  headless?: boolean;
  executablePath?: string;
}

/**
 * Launch Chromium with the browser we found on disk.
 *
 * If the discovered build still fails to launch (missing shared library,
 * unsupported flag, ...) fall back to the default bundled browser, and if that
 * is missing too, throw a message that says exactly what to run.
 */
export async function launchChromium(playwright: any, options: LaunchOptions = {}): Promise<any> {
  const headless = options.headless !== false;
  const executablePath = options.executablePath || findChromiumExecutable();

  const attempts: { label: string; opts: Record<string, unknown> }[] = [];
  if (executablePath) {
    attempts.push({
      label: `explicit executablePath=${executablePath}`,
      opts: { headless, executablePath, args: ['--no-sandbox', '--disable-dev-shm-usage'] },
    });
  }
  // No executablePath: Playwright resolves its own bundled browser.
  attempts.push({ label: 'bundled browser', opts: { headless, args: ['--no-sandbox', '--disable-dev-shm-usage'] } });

  const errors: string[] = [];
  for (const attempt of attempts) {
    try {
      return await playwright.chromium.launch(attempt.opts);
    } catch (err: any) {
      errors.push(`  [${attempt.label}] ${String(err?.message || err).split('\n')[0]}`);
    }
  }

  throw new Error(
    [
      'Could not launch Chromium.',
      ...errors,
      '',
      'No usable browser build was found next to the installed Playwright version.',
      'Try, in order:',
      '  1. PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH=/path/to/chrome node <script> ...',
      '  2. npx playwright install chromium   (may need network + write access)',
      '  3. Point the script at a system build: CHROME_PATH=/usr/bin/chromium',
    ].join('\n'),
  );
}

/**
 * Navigate without depending on `networkidle`.
 *
 * `networkidle` waits for 500ms of silence, which never happens on pages that
 * poll, hold an event stream/websocket open, or request a slow third-party
 * asset — the goto call then hangs until the whole run is killed. We ask only
 * for DOM + load and let the caller wait a shorter, explicit settle time.
 */
export async function gotoPage(page: any, url: string, opts: { timeoutMs?: number; waitForLoad?: boolean } = {}): Promise<void> {
  const timeout = opts.timeoutMs ?? 20000;
  try {
    await page.goto(url, { waitUntil: 'domcontentloaded', timeout });
  } catch (err: any) {
    const msg = String(err?.message || err);
    if (/Timeout/i.test(msg)) {
      // Page is usually still usable after a DOM timeout (server compiling on
      // first request, slow asset). Keep going so we can still measure.
      console.error(`goto warning: ${msg.split('\n')[0]}`);
    } else {
      throw err;
    }
  }
  if (opts.waitForLoad !== false) {
    try {
      await page.waitForLoadState('load', { timeout });
    } catch {
      /* load event can be blocked by slow sub-resources: not fatal */
    }
  }
}

/**
 * Abort requests to third-party image/CDN hosts so the measurement is about the
 * app, not about whether picsum.photos (or similar) answers in time.
 * Returns a plain grey placeholder image of the requested aspect ratio.
 */
export async function stubExternalImages(page: any, hosts: string[] = ['picsum.photos', 'images.unsplash.com']): Promise<void> {
  for (const host of hosts) {
    // One route per host: Playwright's `url` option takes a glob *or* a RegExp,
    // not a brace set, so keep each pattern simple.
    await page.route(`**/${host}/**`, async (route: any) => {
      try {
        await route.fulfill({
          status: 200,
          contentType: 'image/svg+xml',
          body: '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="300"><rect width="100%" height="100%" fill="#cccccc"/></svg>',
        });
      } catch {
        /* page closed */
      }
    });
  }
}

/** None of the measurement scripts should wait forever on a stuck browser. */
export function installGlobalTimeout(label: string, ms: number = 60000): NodeJS.Timeout {
  const timer = setTimeout(() => {
    console.error(`${label} timed out after ${ms}ms.`);
    process.exit(2);
  }, ms);
  timer.unref?.();
  return timer;
}
