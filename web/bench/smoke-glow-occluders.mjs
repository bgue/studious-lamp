// Headless smoke for the Glow mode depth cues: occluder edges (setting `Occluder edges`) and the hidden outline (`Hidden outline`).
// Loads the Building sample, selects the furniture behind the walls, applies the Glow mode (preset focus-glow) and checks:
//   - the preset sets faint + dashed; the Glow button stays lit;
//   - occluder edges: pixels in the occluder region differ between off and faint, and faint differs from strong;
//   - hidden outline: dashed differs from off, and dim differs from dashed (duct view, the diffuser lies behind a slab);
//   - leaving Glow for Ghost resets both settings to off;
//   - the same on a 390x844 phone viewport; no console errors.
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
  // Furniture inside the walls, seen through the front wall: occluder edges around it.
  furniture: { cls: 'IfcFurniture', off: [7, 2.5, 3] },
  // The duct, seen from the side: the air terminal at its foot lies behind slab ghosts (hidden outline).
  duct: { cls: 'IfcDuctSegment', off: [8, 0.3, 0.2] },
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
    await page.goto(`http://127.0.0.1:${port}/?model=building`, { timeout: 240000 });
    await page.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: 180000 });
    const err = await page.evaluate('window.__xrayError');
    if (err) throw new Error(err);
    await page.waitForFunction('!!window.__xrayPresets && !!window.__cinematic', null, { timeout: 20000 });
    await page.evaluate(async ({ cls, off }) => {
      const app = window.__xray.app;
      const el = app.loaded.model.elements.find((e) => e.ifcClass === cls);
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
  /** Decode PNG bytes in the page into RGBA and return a comparer against another set of bytes. */
  async function diff(page, a, b) {
    return page.evaluate(async ([a64, b64]) => {
      const load = async (s) => {
        const img = new Image();
        img.src = 'data:image/png;base64,' + s;
        await img.decode();
        const cv = document.createElement('canvas');
        cv.width = img.width; cv.height = img.height;
        const g = cv.getContext('2d');
        g.drawImage(img, 0, 0);
        return g.getImageData(0, 0, img.width, img.height).data;
      };
      const A = await load(a64);
      const B = await load(b64);
      let n = 0, sum = 0;
      for (let i = 0; i < A.length; i += 4) {
        const d = Math.abs(A[i] - B[i]) + Math.abs(A[i + 1] - B[i + 1]) + Math.abs(A[i + 2] - B[i + 2]);
        if (d > 12) n++;
        sum += d;
      }
      return { changed: n, mean: sum / (A.length / 4) };
    }, [a.toString('base64'), b.toString('base64')]);
  }

  for (const [tag, viewport] of [['desktop', { width: 1400, height: 900 }], ['phone', { width: 390, height: 844 }]]) {
    // ---- occluder edges, furniture view
    let page = await open(viewport, 'furniture');
    const st = await page.evaluate(() => ({ cfg: { occ: window.__cinematic.cfg.occEdges, hid: window.__cinematic.cfg.hiddenOutline, glow: window.__cinematic.cfg.edgeGlow }, active: window.__xrayPresets.active(), mode: window.__xrayTopBar?.active?.() }));
    check(`${tag}: focus-glow sets faint + dashed`, st.cfg.occ === 'faint' && st.cfg.hid === 'dashed' && st.cfg.glow === true, JSON.stringify(st.cfg));
    check(`${tag}: the Glow button stays lit`, st.active === 'focus-glow' && st.mode === 'glow', `${st.active}/${st.mode}`);
    const off = await pixels(page, 'off', 'off', `${tag}-off`);
    const faint = await pixels(page, 'faint', 'off', `${tag}-faint`);
    const strong = await pixels(page, 'strong', 'off', `${tag}-strong`);
    const dOF = await diff(page, off, faint);
    const dFS = await diff(page, faint, strong);
    check(`${tag}: occluder edges change the picture (off vs faint)`, dOF.changed > 150, `${dOF.changed} px`);
    check(`${tag}: strong differs from faint`, dFS.changed > 50, `${dFS.changed} px`);
    await page.close();

    // ---- hidden outline, duct view
    page = await open(viewport, 'duct');
    const hOff = await pixels(page, 'off', 'off', `${tag}-hid-off`);
    const hDash = await pixels(page, 'off', 'dashed', `${tag}-hid-dashed`);
    const hDim = await pixels(page, 'off', 'dim', `${tag}-hid-dim`);
    const dD = await diff(page, hOff, hDash);
    const dM = await diff(page, hDash, hDim);
    check(`${tag}: the dashed hidden outline differs from off`, dD.changed > 20, `${dD.changed} px`);
    check(`${tag}: dim differs from dashed`, dM.changed > 20, `${dM.changed} px`);

    await page.close();

    // ---- other modes unchanged: Ghost has the cues off (the edge glow is off, so they are inert), and its button lights (pixel parity with main is checked by hand: see the task report)
    page = await open(viewport, 'duct');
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
