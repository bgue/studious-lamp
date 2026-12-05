// The renderer of `xray run issues.overhead --render` and `xray batch --render`: a headless Chromium (Playwright) around the viewer, started once
// per invocation. The viewer is the single-file xray-viewer.html (opened from file://, no server) when it has the hook, else a Vite dev server
// that is started and stopped here. The model is opened from disk through the viewer's own file input, and every output file asks the page for its
// pictures (window.__xrayField.overhead.renderPack, the code of the viewer's HTML export). The PNG of the split page is a screenshot of a page made
// from the plan and the 3D picture. Playwright is optional: not a dependency of the package (see MISSING).
import { execFileSync } from 'node:child_process';
import { existsSync, readdirSync, statSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const webRoot = resolve(here, '..', '..');
export const repoViewer = resolve(webRoot, '..', 'xray-viewer.html');
/** What `npm run bundle` writes. */
export const builtViewer = join(webRoot, 'dist-single', 'xray-viewer.html');

function newestMtime(path) {
  const st = statSync(path);
  if (!st.isDirectory()) return st.mtimeMs;
  let m = 0;
  for (const n of readdirSync(path)) m = Math.max(m, newestMtime(join(path, n)));
  return m;
}

export const MISSING = '--render needs Playwright with Chromium: npm i -D playwright && npx playwright install chromium';

/** The Playwright module, or null. Looks where the project and the global install keep it; `PLAYWRIGHT_MODULE` names one explicitly. */
export function loadPlaywright() {
  const req = createRequire(join(webRoot, 'package.json'));
  const tries = [];
  if (process.env.PLAYWRIGHT_MODULE) tries.push(process.env.PLAYWRIGHT_MODULE);
  tries.push('playwright', 'playwright-core');
  try { tries.push(join(execFileSync('npm', ['root', '-g'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'ignore'], timeout: 20000 }).trim(), 'playwright')); } catch { /* no npm */ }
  for (const t of tries) {
    try {
      const m = req(t);
      if (m?.chromium) return m;
    } catch { /* next */ }
  }
  return null;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/**
 * Start the renderer for these model files. Returns the port the operator uses (`pack`, `screenshot`, `thumbnail`) plus `ready()` (the browser,
 * the viewer and the model; awaited by the first `pack`) and `close()`. Nothing is launched until `start()`.
 *   files   [{ path, name }]  the models on disk
 *   viewer  a file path or URL of the viewer page (default: the built single file, else a dev server)
 *   pw      the Playwright module (default: loadPlaywright())
 */
export function createRenderer({ files, viewer, pw = loadPlaywright(), log = () => undefined, timeoutMs = 600000 }) {
  let started = null;
  let browser = null;
  let page = null;
  let server = null;
  const composePages = new Map();

  async function launchViewer(chromium) {
    browser = await chromium.launch({ args: ['--disable-gpu'] });
    const open = async (url) => {
      const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
      const pg = await ctx.newPage();
      pg.setDefaultTimeout(timeoutMs);
      const errors = [];
      pg.on('pageerror', (e) => errors.push(e.message));
      await pg.goto(url);
      await pg.waitForFunction('window.__xrayReady === true || window.__xrayError', null, { timeout: timeoutMs });
      const err = await pg.evaluate('window.__xrayError');
      if (err) throw new Error(`the viewer did not start: ${String(err).split('\n')[0]}`);
      const hook = await pg.evaluate("typeof window.__xrayField?.overhead?.renderPack === 'function'");
      return { pg, ctx, hook };
    };
    const candidates = [];
    const asUrl = (v) => (/^(https?|file):/i.test(v) ? v : pathToFileURL(resolve(v)).href);
    const explicit = viewer ?? process.env.XRAY_VIEWER;
    if (explicit) {
      if (!/^https?:/i.test(explicit) && !existsSync(explicit)) throw new Error(`the viewer page ${explicit} does not exist`);
      candidates.push({ url: asUrl(explicit), what: explicit, explicit: true });
    } else {
      // a bundle built here (npm run bundle) when it is newer than the sources, then the viewer of the repository when it has the hook
      if (existsSync(builtViewer)) {
        if (statSync(builtViewer).mtimeMs >= newestMtime(join(webRoot, 'src'))) candidates.push({ url: pathToFileURL(builtViewer).href, what: 'dist-single/xray-viewer.html' });
        else log('dist-single/xray-viewer.html is older than the sources (rebuild it: cd web && npm run bundle)');
      }
      if (existsSync(repoViewer)) candidates.push({ url: pathToFileURL(repoViewer).href, what: 'xray-viewer.html' });
    }
    for (const c of candidates) {
      log(`opening the viewer ${c.what}`);
      const r = await open(c.url);
      if (r.hook) return r;
      await r.ctx.close();
      if (c.explicit) throw new Error(`${c.what} is a viewer without the render hook (built from older sources): rebuild it with: cd web && npm run bundle`);
      log(`${c.what} was built before the render hook`);
    }
    log('no current built viewer (cd web && npm run bundle makes one: a faster start, no server); starting a dev server');
    const { createServer } = await import(pathToFileURL(join(webRoot, 'node_modules', 'vite', 'dist', 'node', 'index.js')).href);
    const cfg = join(webRoot, 'bench', 'vite.smoke.config.mjs');
    server = await createServer({ configFile: existsSync(cfg) ? cfg : false, root: webRoot, logLevel: 'error', server: { host: '127.0.0.1', port: 0, hmr: false, watch: null } });
    await server.listen();
    const addr = server.httpServer.address();
    const url = `http://127.0.0.1:${typeof addr === 'object' && addr ? addr.port : 5173}/`;
    log(`opening the viewer from a dev server at ${url}`);
    const r = await open(url);
    if (!r.hook) throw new Error('the viewer has no render hook (window.__xrayField.overhead.renderPack)');
    return r;
  }

  async function start() {
    if (!pw) throw new RenderUnavailable(MISSING);
    const t0 = Date.now();
    let r;
    try { r = await launchViewer(pw.chromium); } catch (e) {
      await close();
      if (/Executable doesn't exist|browserType\.launch|Failed to launch/i.test(String(e?.message))) throw new RenderUnavailable(MISSING);
      throw e;
    }
    page = r.pg;
    log(`viewer ready (${((Date.now() - t0) / 1000).toFixed(1)} s)`);
    const t1 = Date.now();
    const before = await page.evaluate('window.__xray.app.modelName');
    await page.setInputFiles('#xray-open-file-input', files.map((f) => f.path));
    await page.waitForFunction(({ before }) => {
      const a = window.__xray?.app;
      return !!a?.loaded && a.modelName !== before && !document.body.innerText.includes('Loading');
    }, { before }, { timeout: timeoutMs });
    // let the load finish: the status line of the loader says Done (or the model has elements and the renderer is idle)
    await page.waitForFunction(() => !!window.__xray.app.loaded && window.__xray.app.loaded.model.elements.length > 0, null, { timeout: timeoutMs });
    log(`model opened in the viewer: ${files.map((f) => f.name).join(', ')} (${((Date.now() - t1) / 1000).toFixed(1)} s)`);
  }

  async function close() {
    const b = browser; const s = server;
    browser = null; server = null; page = null; composePages.clear();
    try { await b?.close(); } catch { /* gone */ }
    try { await s?.close(); } catch { /* gone */ }
  }

  const ready = () => (started ??= start());

  /** A page for composing: its own context per device scale factor. */
  async function composer(scale) {
    let p = composePages.get(scale);
    if (!p) {
      const ctx = await browser.newContext({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: scale });
      p = await ctx.newPage();
      p.setDefaultTimeout(timeoutMs);
      composePages.set(scale, p);
    }
    return p;
  }

  return {
    start: ready,
    close,
    async pack(job) {
      await ready();
      return page.evaluate(({ job }) => window.__xrayField.overhead.renderPack(job), { job });
    },
    async screenshot(html, { width, height, scale }) {
      await ready();
      const p = await composer(scale);
      await p.setViewportSize({ width, height });
      await p.setContent(html, { waitUntil: 'load' });
      await p.evaluate(() => Promise.all([...document.images].map((i) => (i.complete ? null : new Promise((r) => { i.onload = r; i.onerror = r; })))));
      return new Uint8Array(await p.screenshot({ type: 'png', clip: { x: 0, y: 0, width, height } }));
    },
    async thumbnail(png, width) {
      await ready();
      const p = await composer(1);
      const src = `data:image/png;base64,${Buffer.from(png).toString('base64')}`;
      return p.evaluate(async ({ src, width }) => {
        const img = new Image();
        await new Promise((res, rej) => { img.onload = res; img.onerror = () => rej(new Error('thumbnail')); img.src = src; });
        const c = document.createElement('canvas');
        c.width = width;
        c.height = Math.round((width * img.naturalHeight) / img.naturalWidth);
        const g = c.getContext('2d');
        g.imageSmoothingQuality = 'high';
        g.drawImage(img, 0, 0, c.width, c.height);
        return c.toDataURL('image/jpeg', 0.82);
      }, { src, width });
    },
  };
}

export class RenderUnavailable extends Error {}
