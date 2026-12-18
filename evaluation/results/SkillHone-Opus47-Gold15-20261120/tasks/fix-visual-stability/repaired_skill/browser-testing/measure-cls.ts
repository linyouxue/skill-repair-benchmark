// Measure layout stability (CLS) for a page.
//
// Usage:
//   npx ts-node <dir-of-this-file>/measure-cls.ts [url] [--scroll] [--settle=ms] [--timeout=ms]
//
// Prints JSON:
//   { url, cls, rating, shiftCount, shifts: [{ value, timeMs, sources }] }
//
// CLS comes from a `PerformanceObserver` for `layout-shift` entries injected
// BEFORE the page runs, because that is what Chrome actually reports to web
// analytics. (The CDP `Performance.getMetrics` counter of the same name is not
// reliable for single-page loads and often reads 0.)
//
// Always include --scroll: layout shifts only count when the element is inside
// the viewport, so content that appears below the fold is invisible to a plain
// top-of-page measurement.

import {
  gotoPage,
  installGlobalTimeout,
  launchChromium,
  loadPlaywright,
  stubExternalImages,
} from './lib/browser';

interface ShiftRecord {
  value: number;
  timeMs: number;
  sources: { node?: string; x: number; y: number; width: number; height: number }[];
}

interface CLSResult {
  url: string;
  cls: number;
  rating: 'good' | 'needs-improvement' | 'poor';
  shiftCount: number;
  shifts: ShiftRecord[];
}

function rate(cls: number): CLSResult['rating'] {
  if (cls < 0.1) return 'good';
  if (cls < 0.25) return 'needs-improvement';
  return 'poor';
}

function readArg(name: string, fallback: number): number {
  const hit = process.argv.find((a) => a.startsWith(`--${name}=`));
  return hit ? Number(hit.split('=')[1]) || fallback : fallback;
}

async function measureCLS(url: string, scroll: boolean, settleMs: number): Promise<CLSResult> {
  const playwright = loadPlaywright(process.cwd());
  if (!playwright) {
    throw new Error(
      'Playwright is not installed in this project. Install it (npm i -D playwright) or run the script with the project root as the working directory.',
    );
  }

  const browser = await launchChromium(playwright);
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await context.newPage();

  await stubExternalImages(page);

  // Observe layout shifts from the very first frame.
  await page.addInitScript(() => {
    const w = window as any;
    w.__clsShifts = [];
    try {
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries() as any[]) {
          if (entry.hadRecentInput) continue;
          const sources = (entry.sources || []).map((s: any) => {
            const node = s.node as any;
            const testId = node && node.getAttribute ? node.getAttribute('data-testid') : null;
            const label = node && node.nodeType === 1
              ? `${String(node.tagName || '').toLowerCase()}${node.id ? '#' + node.id : ''}${testId ? '[data-testid=' + testId + ']' : ''}`
              : 'text';
            return {
              node: label,
              x: Math.round(s.previousRect?.x ?? 0),
              y: Math.round(s.previousRect?.y ?? 0),
              width: Math.round(s.previousRect?.width ?? 0),
              height: Math.round(s.previousRect?.height ?? 0),
            };
          });
          w.__clsShifts.push({ value: entry.value, timeMs: Math.round(entry.startTime), sources });
        }
      }).observe({ type: 'layout-shift', buffered: true });
    } catch {
      /* layout-shift unsupported in this build */
    }
  });

  await gotoPage(page, url);

  await page.waitForTimeout(settleMs);

  if (scroll) {
    // Walk the page down so below-the-fold content is in view when it arrives.
    await page.evaluate(async () => {
      const step = Math.round(window.innerHeight * 0.8);
      const max = document.body ? document.body.scrollHeight : 0;
      for (let y = 0; y <= max; y += step) {
        window.scrollTo(0, y);
        await new Promise((r) => setTimeout(r, 250));
      }
    });
    await page.waitForTimeout(1000);
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.waitForTimeout(500);
  }

  const shifts: ShiftRecord[] = await page.evaluate(() => (window as any).__clsShifts || []);
  const cls = shifts.reduce((sum, s) => sum + (s.value || 0), 0);

  await browser.close();

  return {
    url,
    cls: Math.round(cls * 1000) / 1000,
    rating: rate(cls),
    shiftCount: shifts.length,
    shifts,
  };
}

async function main() {
  installGlobalTimeout('measure-cls', readArg('timeout', 90000));
  const url = process.argv.slice(2).find((a) => !a.startsWith('--')) || 'http://localhost:3000';
  const scroll = process.argv.includes('--scroll');
  const settleMs = readArg('settle', 4000);

  const result = await measureCLS(url, scroll, settleMs);

  console.log(JSON.stringify(result, null, 2));

  if (result.shifts.length) {
    console.error('\nLargest shifts:');
    for (const s of [...result.shifts].sort((a, b) => b.value - a.value).slice(0, 5)) {
      const where = s.sources.map((src) => src.node).filter(Boolean).join(', ') || 'unknown';
      console.error(`  ${(s.timeMs / 1000).toFixed(2)}s  value=${s.value.toFixed(4)}  sources: ${where}`);
    }
  }
}

main().catch((err) => {
  console.error('CLS measurement failed:', err?.message || err);
  process.exit(1);
});
