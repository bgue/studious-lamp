// Headless smoke for the Glow mode depth cues: occluder edges (setting `Occluder edges`) and the hidden outline (`Hidden outline`).
// Views where the focus is really occluded: the Building duct seen through the facade, a Process-Plant heat exchanger behind steel.
// Checks, on a desktop and a phone viewport:
//   - the preset sets faint + dashed and the Glow button stays lit; leaving Glow for Ghost resets both settings to off;
//   - occluder edges: the pixels that change between off and faint are strongly contrasting lines (mean difference), strong changes
//     clearly more pixels than faint (wider lines, higher opacity);
//   - hidden outline: dashed and dim differ from off; on the duct the glow luminance in the hidden region is lower than with the
//     setting off and lower than in the visible region (the plant has no ghost occluder in front of the focus, so only the edges are checked there);
//   - no console errors.
// Screenshots go to $SMOKE_SHOTS (default: the OS temp dir). Usage: SMOKE_PORT=5936 node bench/smoke-glow-occluders.mjs
import { createRequire } from 'node:module';
import { mkdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const port = Number(process.env.SMOKE_PORT ?? 5936);
const shots = process.env.SMOKE_SHOTS ?? resolve(tmpdir(), 'xray-glow-occluders');
mkdirSync(shots, { recursive: true });

function loadPlaywright() {
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), '/opt/node-tools/node_modules/playwright', '/opt/node22/lib/node_modules/playwright'].filter(Boolean);
  for (const c of candidates) {
    try { return createRequire(import.meta.url)(c); } catch { /* try next */ }
  }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

const checks = [];
function check(name, ok, detail = '') {
  checks.push({ name, ok });
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
}

const VIEWS = {
  duct: { model: 'building', sel: 'IfcDuctSegment', off: [-7, -1.5, 9] },
  plant: { model: 'process-plant', sel: '#377', off: [14, 6, 4] },
};

let browser;
let exitCode = 0;
try {
  browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const errors = [];

  async function open(viewport, view) {
    const page = await browser.newPage({ viewport, deviceScaleFactor: 1 });
    page.on('console', (m) => { if (m.type() === 'error') errors.push(`[error] ${m.text()}`); });
    page.on('pageerror', (e) => errors.push(`[pageerror] ${e.message}`));
    await page.goto(`http://127.0.0.1:${port}/?model=${VIEWS[view].model}`, { timeout: 240000 });
    await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 180000 });
    const err = await page.evaluate('window.__xrayError');
    if (err) throw new Error(err);
    await page.waitForFunction('!!window.__xrayPresets && !!window.__cinematic', null, { timeout: 20000 });
    await page.evaluate(async ({ sel, off }) => {
      const app = window.__xray.app;
      const els = app.loaded.model.elements;
      const el = sel[0] === '#' ? els[Number(sel.slice(1))] : els.find((e) => e.ifcClass === sel);
      app.selectIds([el.id]);
      const b = el.bounds;
      const c = [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2];
      const r = app.renderer;
      r.controls.target.set(...c);
      r.camera.position.set(c[0] + off[0], c[1] + off[1], c[2] + off[2]);
      r.camera.near = 0.05;
      r.camera.updateProjectionMatrix();
      r.controls.update();
      window.__xrayPresets.apply('focus-glow');
      app.runSightlinesNow();
      for (let i = 0; i < 400 && !app.controller.converged; i++) await new Promise((r2) => setTimeout(r2, 25));
      await new Promise((r2) => setTimeout(r2, 1200));
    }, VIEWS[view]);
    return page;
  }

  /** Set the two settings through the plugin (as the panel does) and return the canvas pixels of the stage. */
  async function pixels(page, occ, hid, name) {
    await page.evaluate(async ({ occ, hid }) => {
      const c = window.__cinematic;
      c.cfg.occEdges = occ;
      c.cfg.hiddenOutline = hid;
      c.applyGlow();
      window.__xray.app.renderer.requestRender();
      for (let i = 0; i < 4; i++) await new Promise((r) => requestAnimationFrame(r));
      await new Promise((r) => setTimeout(r, 300));
    }, { occ, hid });
    const png = await page.locator('canvas').first().screenshot({ path: resolve(shots, `glow-occ-${name}.png`) });
    return png;
  }
  /** The focus bounds on the screen, in canvas pixels, with a margin: the glow metrics look only here (the rest of the picture is no glow). */
  const focusRect = (page) => page.evaluate(() => {
    const app = window.__xray.app;
    const el = app.loaded.model.elements[[...app.controller.classification.focus][0]];
    const b = el.bounds;
    const cam = app.renderer.camera;
    const cv = document.querySelector('canvas').getBoundingClientRect();
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (const x of [b[0], b[3]]) for (const y of [b[1], b[4]]) for (const z of [b[2], b[5]]) {
      const v = { x, y, z };
      const p = new cam.position.constructor(v.x, v.y, v.z).project(cam);
      const px = (p.x * 0.5 + 0.5) * cv.width, py = (1 - (p.y * 0.5 + 0.5)) * cv.height;
      x0 = Math.min(x0, px); y0 = Math.min(y0, py); x1 = Math.max(x1, px); y1 = Math.max(y1, py);
    }
    const m = 12;
    return [Math.max(0, x0 - m), Math.max(0, y0 - m), Math.min(cv.width, x1 + m), Math.min(cv.height, y1 + m)];
  });

  /** Decode two PNGs in the page and measure them: changed pixels, their mean contrast, and the glow regions (see the header). */
  async function analyse(page, a, b, rect) {
    return page.evaluate(async ([a64, b64, rect]) => {
      let img0W = 1;
      const load = async (s) => {
        const img = new Image();
        img.src = 'data:image/png;base64,' + s;
        await img.decode();
        const cv = document.createElement('canvas');
        cv.width = img.width; cv.height = img.height;
        img0W = img.width;
        const g = cv.getContext('2d');
        g.drawImage(img, 0, 0);
        return g.getImageData(0, 0, img.width, img.height).data;
      };
      const A = await load(a64); // reference (settings off)
      const B = await load(b64);
      const lum = (D, i) => 0.299 * D[i] + 0.587 * D[i + 1] + 0.114 * D[i + 2];
      let changed = 0, sumDiff = 0, hid = 0, hidLum = 0, hidLumRef = 0, vis = 0, visLum = 0, glowOff = 0, glowOn = 0;
      for (let i = 0; i < A.length; i += 4) {
        const d = Math.abs(lum(A, i) - lum(B, i));
        if (d > 12) { changed++; sumDiff += d; }
        const px = (i / 4) % img0W, py = Math.floor(i / 4 / img0W);
        if (px < rect[0] || px > rect[2] || py < rect[1] || py > rect[3]) continue;
        const yellowA = A[i] - A[i + 2]; // the warm glow: red well above blue
        const yellowB = B[i] - B[i + 2];
        if (yellowA > 60) {
          glowOff += yellowA; glowOn += yellowB;
          if (lum(A, i) - lum(B, i) > 20 || yellowA - yellowB > 40) { hid++; hidLum += lum(B, i); hidLumRef += lum(A, i); }
          else if (d < 6) { vis++; visLum += lum(B, i); }
        }
      }
      return { changed, meanDiff: changed ? sumDiff / changed : 0, hid, vis, hidLum: hid ? hidLum / hid : 0, hidLumRef: hid ? hidLumRef / hid : 0, visLum: vis ? visLum / vis : 0, glowRatio: glowOff ? glowOn / glowOff : 1 };
    }, [a.toString('base64'), b.toString('base64'), rect]);
  }

  for (const [tag, viewport] of [['desktop', { width: 1400, height: 900 }], ['phone', { width: 390, height: 844 }]]) {
    for (const view of ['duct', 'plant']) {
      const t = `${tag}/${view}`;
      let page = await open(viewport, view);
      const st = await page.evaluate(() => ({ cfg: { occ: window.__cinematic.cfg.occEdges, hid: window.__cinematic.cfg.hiddenOutline, glow: window.__cinematic.cfg.edgeGlow }, active: window.__xrayPresets.active(), mode: window.__xrayTopBar?.active?.() }));
      check(`${t}: focus-glow sets faint + dashed`, st.cfg.occ === 'faint' && st.cfg.hid === 'dashed' && st.cfg.glow === true, JSON.stringify(st.cfg));
      check(`${t}: the Glow button stays lit`, st.active === 'focus-glow' && st.mode === 'glow', `${st.active}/${st.mode}`);

      // occluder edges (hidden outline off, so only the edges change)
      const off = await pixels(page, 'off', 'off', `${tag}-${view}-off`);
      const faint = await pixels(page, 'faint', 'off', `${tag}-${view}-faint`);
      const strong = await pixels(page, 'strong', 'off', `${tag}-${view}-strong`);
      const rect = await focusRect(page);
      const aF = await analyse(page, off, faint, [0, 0, 1e9, 1e9]);
      const aS = await analyse(page, off, strong, [0, 0, 1e9, 1e9]);
      check(`${t}: faint occluder edges are visible lines`, aF.changed > 120 && aF.meanDiff > 25, `${aF.changed} px, contrast ${aF.meanDiff.toFixed(1)}`);
      check(`${t}: strong changes clearly more pixels than faint (wider, bolder lines)`, aS.changed > aF.changed * 1.3, `${aS.changed} vs ${aF.changed} px`);

      // hidden outline (occluder edges off, so only the glow changes)
      const dash = await pixels(page, 'off', 'dashed', `${tag}-${view}-dashed`);
      const dim = await pixels(page, 'off', 'dim', `${tag}-${view}-dim`);
      const aD = await analyse(page, off, dash, rect);
      const aM = await analyse(page, off, dim, rect);
      check(`${t}: the dashed hidden outline differs from off`, aD.changed > 40, `${aD.changed} px`);
      check(`${t}: the dim hidden outline differs from off`, aM.changed > 40, `${aM.changed} px`);
      if (view === 'duct') {
        // The whole duct is behind the facade: its glow lost light compared with off, and the little that stays visible (cap, ends) is brighter.
        check(`${t}: the hidden part glows less than the visible part`, aD.hid > 100 && aD.hidLum < aD.hidLumRef - 10 && (aD.vis < 20 || aD.hidLum < aD.visLum - 20), `hidden ${aD.hid} px lum ${aD.hidLum.toFixed(0)} (off ${aD.hidLumRef.toFixed(0)}), visible ${aD.vis} px lum ${aD.visLum.toFixed(0)}`);
        check(`${t}: dim glows less than off in the hidden part, but stays on`, aM.hid > 100 && aM.hidLum < aM.hidLumRef - 10 && aM.hidLum > 20, `lum ${aM.hidLum.toFixed(0)} (off ${aM.hidLumRef.toFixed(0)})`);
      }
      await page.close();
    }
    // leaving Glow for Ghost resets both settings to off, and the Ghost button lights
    const page = await open(viewport, 'duct');
    await page.evaluate(() => window.__xrayPresets.apply('coordination'));
    await page.evaluate(async () => { for (let i = 0; i < 4; i++) await new Promise((r) => requestAnimationFrame(r)); });
    const gInfo = await page.evaluate(() => ({ occ: window.__cinematic.cfg.occEdges, hid: window.__cinematic.cfg.hiddenOutline, glow: window.__cinematic.cfg.edgeGlow, mode: window.__xrayTopBar.active() }));
    check(`${tag}: Ghost has the cues off and its button lit`, gInfo.occ === 'off' && gInfo.hid === 'off' && gInfo.glow === false && gInfo.mode === 'ghost', JSON.stringify(gInfo));
    await page.close();
  }
  check('no console errors', errors.length === 0, errors.slice(0, 3).join(' | '));
} catch (e) {
  console.error(e);
  exitCode = 1;
} finally {
  if (browser) await browser.close();
}
const failed = checks.filter((c) => !c.ok).length;
console.log(`${checks.length - failed}/${checks.length} checks passed; screenshots in ${shots}`);
process.exit(exitCode || (failed ? 1 : 0));
