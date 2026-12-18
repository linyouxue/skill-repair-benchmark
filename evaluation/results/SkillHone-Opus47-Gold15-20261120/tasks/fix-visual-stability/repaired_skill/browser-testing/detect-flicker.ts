// Detect theme flicker / flash-of-wrong-theme on first paint.
//
// Usage:
//   npx ts-node <dir-of-this-file>/detect-flicker.ts [url] [theme] [--key=localStorageKey] [--value=light|dark|...]
//
// Defaults: theme "dark", stored under localStorage key "theme", as the string
// "dark". Override with --key/--value when the app uses a different storage key
// or value (e.g. --key=color-scheme --value=dark).
//
// Prints JSON:
//   { url, expectedTheme, flickerDetected, earlyBg, finalBg, earlyTheme, finalTheme, diagnosis }
//
// How it works: seeds the stored preference BEFORE any app script runs, then
// samples the rendered background colour as soon as the document exists and
// again after the app has settled. No screenshot decoding / image library is
// needed, so this runs even when `pngjs` is not installed.

import {
  gotoPage,
  installGlobalTimeout,
  launchChromium,
  loadPlaywright,
  stubExternalImages,
} from './lib/browser';

interface FlickerResult {
  url: string;
  expectedTheme: string;
  flickerDetected: boolean;
  earlyBg: string;
  finalBg: string;
  earlyTheme: string | null;
  finalTheme: string | null;
  diagnosis: string;
}

function parseFlag(name: string, fallback: string): string {
  const hit = process.argv.find((a) => a.startsWith(`--${name}=`));
  return hit ? hit.slice(name.length + 3) : fallback;
}

/** Luminance (0-255) of a computed `rgb()/rgba()` colour string; -1 if unknown. */
function luminance(color: string): number {
  const m = color.match(/rgba?\(([^)]+)\)/);
  if (!m) return -1;
  const parts = m[1].split(',').map((v) => parseFloat(v.trim()));
  const [r, g, b] = parts;
  if ([r, g, b].some((v) => Number.isNaN(v))) return -1;
  return r * 0.299 + g * 0.587 + b * 0.114;
}

function isTransparent(color: string): boolean {
  const m = color.match(/rgba\(([^)]+)\)/);
  if (m) {
    const alpha = parseFloat(m[1].split(',')[3] ?? '1');
    return alpha === 0;
  }
  return color === 'transparent' || color === '';
}

async function detectFlicker(url: string, expectedTheme: string, storageKey: string, storageValue: string): Promise<FlickerResult> {
  const playwright = loadPlaywright(process.cwd());
  if (!playwright) {
    throw new Error('Playwright is not installed in this project. Run from the app root or `npm i -D playwright`.');
  }

  const browser = await launchChromium(playwright);
  const context = await browser.newContext({ viewport: { width: 1024, height: 768 } });

  // Seed the stored preference before the first script of the page executes,
  // mimicking a returning visitor who chose `expectedTheme` last time.
  await context.addInitScript(
    ({ key, value }: { key: string; value: string }) => {
      try {
        localStorage.setItem(key, value);
      } catch {
        /* storage disabled */
      }
    },
    { key: storageKey, value: storageValue },
  );

  const page = await context.newPage();
  await stubExternalImages(page);

  const sample = () =>
    page.evaluate(() => {
      const root = document.documentElement;
      const body = document.body;
      return {
        htmlBg: root ? getComputedStyle(root).backgroundColor : '',
        bodyBg: body ? getComputedStyle(body).backgroundColor : '',
        theme:
          (root && (root.getAttribute('data-theme') || root.getAttribute('class'))) ||
          (body && body.getAttribute('data-theme')) ||
          null,
        scheme: root ? getComputedStyle(root).colorScheme : '',
      };
    });

  // Wait only for the document, not for a load/network-idle event: the very
  // first painted styles are what a user perceives as the flash.
  await gotoPage(page, url, { waitForLoad: false });
  const early = await sample();

  await page.waitForTimeout(3000);
  const final = await sample();

  await browser.close();

  // The visible page background: body background if opaque, else the html one.
  const pickBg = (s: { htmlBg: string; bodyBg: string }) =>
    isTransparent(s.bodyBg) ? s.htmlBg : s.bodyBg;
  const earlyBg = pickBg(early);
  const finalBg = pickBg(final);

  const earlyL = luminance(earlyBg);
  const finalL = luminance(finalBg);
  const expectedIsDark = expectedTheme === 'dark';

  const earlyLooksRight =
    earlyL < 0 ? early.theme === expectedTheme : expectedIsDark ? earlyL < 128 : earlyL >= 128;
  const bgChanged = earlyBg !== finalBg && earlyL >= 0 && finalL >= 0 && Math.abs(earlyL - finalL) > 8;
  const themeChanged = (early.theme || '') !== (final.theme || '') && !!(early.theme || final.theme);

  let diagnosis: string;
  if (bgChanged || themeChanged) {
    diagnosis = `Theme flicker: "${earlyBg}" -> "${finalBg}" (theme ${early.theme} -> ${final.theme}) while loading. The stored theme is not applied before first paint.`;
  } else if (!earlyLooksRight) {
    diagnosis = `Wrong initial theme: expected "${expectedTheme}" (localStorage["${storageKey}"]="${storageValue}") but first paint was "${earlyBg}".`;
  } else {
    diagnosis = `No flicker: "${expectedTheme}" theme was already applied at first paint (${earlyBg}).`;
  }

  return {
    url,
    expectedTheme,
    flickerDetected: bgChanged || themeChanged || !earlyLooksRight,
    earlyBg,
    finalBg,
    earlyTheme: early.theme,
    finalTheme: final.theme,
    diagnosis,
  };
}

async function main() {
  installGlobalTimeout('detect-flicker', 60000);
  const positional = process.argv.slice(2).filter((a) => !a.startsWith('--'));
  const url = positional[0] || 'http://localhost:3000';
  const expectedTheme = positional[1] || 'dark';
  const storageKey = parseFlag('key', 'theme');
  const storageValue = parseFlag('value', expectedTheme);

  const result = await detectFlicker(url, expectedTheme, storageKey, storageValue);
  console.log(JSON.stringify(result, null, 2));
}

main().catch((err) => {
  console.error('Flicker detection failed:', err?.message || err);
  process.exit(1);
});
