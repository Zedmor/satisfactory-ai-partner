// Screenshot of the running viewer with headless Chrome (installed Chrome, no browser download): checks it renders.
// Prints {"pass": true|false, "screenshot", "errors"} (pass: no console or page errors, the viewer reported ready); exit 1 on errors.
// Usage: node shot.mjs <out.png> [--url http://127.0.0.1:8649/] [--view hub|base|me|map] [--query 'tab=prod&item=Motor'] [--click-recipe 'Motor'] [--size 1600x1000]
//        [--hover-at x,y,z]: hover over this point (game metres) and keep its tooltip in the shot
import { chromium } from 'playwright-core';

const argv = process.argv.slice(2);
const opt = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const out = argv[0];
const url = opt('--url', 'http://127.0.0.1:8649/') + (opt('--query', '') ? '?' + opt('--query', '') : opt('--view', '') ? '?view=' + opt('--view', '') : '');
const [w, h] = opt('--size', '1600x1000').split('x').map(Number);
const browser = await chromium.launch({ ...(process.env.CHROME_BIN ? {executablePath:process.env.CHROME_BIN} : {channel:'chrome'}), headless: true, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const page = await browser.newPage({ viewport: { width: w, height: h } });
const errors = [];
page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
page.on('pageerror', (e) => errors.push(String(e)));
await page.goto(url);
await page.waitForFunction(() => window.__viewerReady === true, null, { timeout: 60000 }).catch(() => errors.push('viewer did not report ready'));
await page.waitForTimeout(2500);
const recipe = opt('--click-recipe', null);   // hover then click the first machine with this recipe
if (recipe) {
  const xy = await page.evaluate((r) => window.__viewer.machineScreen(window.__viewer.find(r)), recipe);
  if (!xy) errors.push(`no machine with recipe ${recipe} on screen`);
  else { await page.mouse.move(xy[0], xy[1]); await page.waitForTimeout(400); await page.mouse.click(xy[0], xy[1]); await page.mouse.move(xy[0] + 2, xy[1] + 2); await page.waitForTimeout(800); }
}
const at = opt('--hover-at', null);   // game metres x,y,z: hover there and keep the tooltip in the shot
let hovered = null;
if (at) {
  const xy = await page.evaluate((p) => window.__viewer.screenOf(...p), at.split(',').map(Number));
  await page.mouse.move(xy[0] - 3, xy[1] - 3); await page.waitForTimeout(300); await page.mouse.move(xy[0], xy[1]); await page.waitForTimeout(800);
  const tip = await page.evaluate(() => { const e = document.getElementById('tip'); return e && e.style.display === 'block' ? e.innerText : ''; });
  hovered = { at, screen: xy.map(Math.round), tip };
  if (!tip) errors.push(`no tooltip at ${at}`);
}
await page.screenshot({ path: out });
await browser.close();
console.log(JSON.stringify({ pass: errors.length === 0, screenshot: out, errors, ...(hovered ? { hovered } : {}) }));   // the last line starts with {"pass": true when the page has no errors
if (errors.length) process.exitCode = 1;
