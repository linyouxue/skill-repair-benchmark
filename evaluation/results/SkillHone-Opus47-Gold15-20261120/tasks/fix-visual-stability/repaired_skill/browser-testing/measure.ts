// Measure page load + network waterfall (which requests run in parallel).
//
// Usage:
//   npx ts-node <dir-of-this-file>/measure.ts [url] [--settle=ms] [--timeout=ms]
//
// Prints JSON:
//   { url, totalMs, requests: [{ url, ms, startMs, parallel }], metrics: {...} }
//
// `parallel` is true when a request started before an earlier request finished
// — i.e. it was fired without awaiting the one before it. A chain of `false`
// values means sequential awaits that should be a Promise.all().

import { gotoPage, installGlobalTimeout, launchChromium, loadPlaywright } from './lib/browser';

interface RequestTiming {
  id: string;
  url: string;
  start: number;
  end?: number;
}

interface MeasurementResult {
  url: string;
  totalMs: number;
  requests: { url: string; ms: number | null; startMs: number; parallel: boolean }[];
  metrics: Record<string, number>;
}

function readArg(name: string, fallback: number): number {
  const hit = process.argv.find((a) => a.startsWith(`--${name}=`));
  return hit ? Number(hit.split('=')[1]) || fallback : fallback;
}

async function measure(url: string, settleMs: number): Promise<MeasurementResult> {
  const playwright = loadPlaywright(process.cwd());
  if (!playwright) {
    throw new Error('Playwright is not installed in this project. Run from the app root or `npm i -D playwright`.');
  }

  const browser = await launchChromium(playwright);
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await context.newPage();
  const client = await context.newCDPSession(page);

  await client.send('Performance.enable');
  await client.send('Network.enable');

  // Key requests by CDP requestId: matching on URL breaks as soon as the same
  // URL is requested twice (retry, polling, two components fetching alike).
  const requests = new Map<string, RequestTiming>();
  let origin = 0;

  client.on('Network.requestWillBeSent', (event: any) => {
    if (!origin) origin = event.timestamp;
    requests.set(event.requestId, {
      id: event.requestId,
      url: event.request.url,
      start: event.timestamp,
    });
  });

  client.on('Network.responseReceived', (event: any) => {
    const req = requests.get(event.requestId);
    if (req && req.end === undefined) req.end = event.timestamp;
  });

  const started = Date.now();
  await gotoPage(page, url);
  await page.waitForTimeout(settleMs);
  const totalMs = Date.now() - started;

  const perfMetrics = await client.send('Performance.getMetrics');
  await browser.close();

  const list = [...requests.values()].sort((a, b) => a.start - b.start);
  const requestTimings = list.map((r, i) => {
    const startMs = Math.round((r.start - origin) * 1000);
    // Was any earlier request still in flight when this one started?
    const parallel = list.slice(0, i).some((prev) => (prev.end ?? Infinity) > r.start);
    return {
      url: r.url,
      ms: r.end ? Math.round((r.end - r.start) * 1000 * 10) / 10 : null,
      startMs,
      parallel,
    };
  });

  const metrics: Record<string, number> = {};
  for (const m of perfMetrics.metrics) metrics[m.name] = m.value;

  return { url, totalMs, requests: requestTimings, metrics };
}

async function main() {
  installGlobalTimeout('measure', readArg('timeout', 60000));
  const url = process.argv.slice(2).find((a) => !a.startsWith('--')) || 'http://localhost:3000';
  const result = await measure(url, readArg('settle', 1500));
  console.log(JSON.stringify(result, null, 2));
}

main().catch((err) => {
  console.error('Measurement failed:', err?.message || err);
  process.exit(1);
});
