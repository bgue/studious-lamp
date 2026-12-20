// Smoke test of `xray run issues.overhead --render` (headless 3D pictures and PNG files from the command line), with the real Chromium:
//   1. the process plant, open High and Critical issues of the sample punch list, splitBy=level, look=glow, format=html: per level an HTML with the 3D
//      area picture, <name>-3d.png (1600 x 1000, dark, pins burned in) and <name>-split.png (plan and 3D side by side, pins in both) and an index
//      with a thumbnail for each; the files hold no http(s) reference;
//   2. the FZK-Haus, look=ghost, shots=true on a near= subset (small): the HTML has the pictures per issue and <name>-shots/<n>.png exist, 960 x 600.
// The CLI starts the viewer itself (dist-single/xray-viewer.html when it is current, else a dev server it starts and stops). Needs Playwright with
// Chromium (global is found), and the models of the xray-ref models folder.
// Usage: node bench/smoke-cli-render.mjs     (XRAY_REF_MODELS=/dir  CLI_RENDER_OUT=/dir to keep the files  CLI_RENDER_VIEWER=file.html)
import { spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { execFileSync } from 'node:child_process';

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, '..');
const models = process.env.XRAY_REF_MODELS ?? '/home/user/xray-ref/models';
const plant = join(models, 'Process-Plant.ifc');
const house = join(models, 'AC20-FZK-Haus.ifc');
const keep = process.env.CLI_RENDER_OUT;
const out = keep ?? mkdtempSync(join(tmpdir(), 'xray-cli-render-'));
mkdirSync(out, { recursive: true });

function loadPlaywright() {
  const global = (() => { try { return join(execFileSync('npm', ['root', '-g'], { encoding: 'utf8' }).trim(), 'playwright'); } catch { return ''; } })();
  const candidates = [process.env.PLAYWRIGHT_MODULE, resolve(root, 'node_modules/playwright'), global, 'playwright'].filter(Boolean);
  for (const c of candidates) { try { return createRequire(import.meta.url)(c); } catch { /* next */ } }
  throw new Error('playwright not found; set PLAYWRIGHT_MODULE');
}
const { chromium } = loadPlaywright();

let failed = false;
function check(name, ok, detail = '') {
  if (!ok) failed = true;
  console.log(`${ok ? 'PASS' : 'FAIL'} ${name}${detail ? ` (${detail})` : ''}`);
}

/** Run the CLI; returns the seconds it took and its standard error. */
function cli(args) {
  const t0 = Date.now();
  const r = spawnSync(process.execPath, [join(root, 'tools/xray.mjs'), ...args, ...(process.env.CLI_RENDER_VIEWER ? ['--viewer', process.env.CLI_RENDER_VIEWER] : [])], { cwd: root, encoding: 'utf8', maxBuffer: 1 << 28, env: { ...process.env, NODE_PATH: (() => { try { return execFileSync('npm', ['root', '-g'], { encoding: 'utf8' }).trim(); } catch { return ''; } })() } });
  return { code: r.status, secs: (Date.now() - t0) / 1000, err: r.stderr, out: r.stdout };
}

const png = (p) => { const b = readFileSync(p); return { w: b.readUInt32BE(16), h: b.readUInt32BE(20), sig: b.subarray(1, 4).toString(), bytes: b.length }; };
const noNet = (s) => !/https?:\/\/(?!www\.w3\.org\/)|\bsrc="(?!data:)|url\((?!#)|@import|<link|<script[^>]*src|<iframe/i.test(s);
const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));

let browser;
try {
  browser = await chromium.launch({ args: ['--disable-gpu'] });
  const page = await (await browser.newContext()).newPage();
  /** Mean luminance (0..255) of a PNG, and how many pixels are within `tol` of one of the colours (of a pin). */
  const stats = async (file, colours) => {
    const src = `data:image/png;base64,${readFileSync(file).toString('base64')}`;
    return page.evaluate(async ({ src, colours }) => {
      const img = new Image();
      await new Promise((r, j) => { img.onload = r; img.onerror = j; img.src = src; });
      const c = document.createElement('canvas');
      c.width = img.naturalWidth; c.height = img.naturalHeight;
      const g = c.getContext('2d'); g.drawImage(img, 0, 0);
      const d = g.getImageData(0, 0, c.width, c.height).data;
      let sum = 0; let pin = 0; let n = 0;
      for (let i = 0; i < d.length; i += 4) {
        sum += 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2]; n++;
        for (const k of colours) if (Math.abs(d[i] - k[0]) + Math.abs(d[i + 1] - k[1]) + Math.abs(d[i + 2] - k[2]) < 40) { pin++; break; }
      }
      return { mean: sum / n, pin };
    }, { src, colours });
  };
  const pinColours = (html) => {
    if (!/id="xo-shots"/.test(html)) return [];
    // the colour of a pin is on its element of the plan (`data-c`)
    return [...new Set([...html.matchAll(/class="xo-pin" id="xo-p\d+"[^>]*? data-c="(#[0-9a-fA-F]{6})"/g)].map((m) => m[1]))].map(hex);
  };

  // ---------------------------------------------------------------- 1. the process plant, per level, glow
  if (!existsSync(plant)) throw new Error(`no model at ${plant}; set XRAY_REF_MODELS`);
  const o1 = join(out, 'plant');
  rmSync(o1, { recursive: true, force: true });
  const a = cli(['run', 'issues.overhead', '--render', '--param', 'format=html', '--param', 'look=glow', '--param', 'splitBy=level', '--param', "where=Status = 'Open' AND Priority IN ('High', 'Critical')", '--issues', join(root, 'public/samples/process-plant-punch.json'), '--out', `${o1}/`, plant]);
  check('plant: the CLI exits 0', a.code === 0, `${a.secs.toFixed(1)} s, exit ${a.code}`);
  if (a.code !== 0) console.log(a.err.split('\n').slice(-12).join('\n'));
  const times = a.err.split('\n').filter((l) => /\[render\]|viewer ready|model opened/.test(l));
  console.log(times.join('\n'));
  const htmls = readdirSync(o1).filter((n) => n.endsWith('.html') && n !== 'index.html');
  check('plant: one HTML per level (at least 2) and the index', htmls.length >= 2 && existsSync(join(o1, 'index.html')), htmls.join(', '));
  const index = readFileSync(join(o1, 'index.html'), 'utf8');
  check('plant: the index has a thumbnail per file', (index.match(/<img src="data:image\/jpeg;base64,/g) ?? []).length === htmls.length);
  check('plant: the index is self-contained', noNet(index));
  for (const h of htmls) {
    const base = h.replace(/\.html$/, '');
    const html = readFileSync(join(o1, h), 'utf8');
    check(`${base}: the HTML embeds the 3D area picture, no network`, /id="xo-img"[^>]*src="data:image\/(webp|jpeg);base64,/.test(html) && noNet(html));
    const cols = pinColours(html);
    const t = join(o1, `${base}-3d.png`);
    const s = join(o1, `${base}-split.png`);
    check(`${base}: -3d.png and -split.png exist`, existsSync(t) && existsSync(s));
    if (!existsSync(t) || !existsSync(s)) continue;
    const pt = png(t); const ps = png(s);
    check(`${base}: -3d.png is 1600 x 1000 PNG`, pt.sig === 'PNG' && pt.w === 1600 && pt.h === 1000, `${pt.w}x${pt.h}, ${(pt.bytes / 1024).toFixed(0)} KB`);
    check(`${base}: -split.png is 1600 x 1000 PNG`, ps.sig === 'PNG' && ps.w === 1600 && ps.h === 1000, `${ps.w}x${ps.h}, ${(ps.bytes / 1024).toFixed(0)} KB`);
    const st = await stats(t, cols);
    check(`${base}: glow 3D is dark (mean luminance < 90)`, st.mean < 90 && st.mean > 3, `mean ${st.mean.toFixed(1)}`);
    check(`${base}: pins are burned into the 3D picture`, st.pin > 150, `${st.pin} pin-colour pixels`);
    const ss = await stats(s, cols);
    check(`${base}: the split picture shows pins (plan and 3D)`, ss.pin > 300, `${ss.pin} pin-colour pixels, mean ${ss.mean.toFixed(1)}`);
  }

  // ---------------------------------------------------------------- 2. the house, ghost, shots on a near subset
  if (!existsSync(house)) throw new Error(`no model at ${house}; set XRAY_REF_MODELS`);
  const o2 = join(out, 'house');
  rmSync(o2, { recursive: true, force: true });
  const b = cli(['run', 'issues.overhead', '--render', '--param', 'format=html', '--param', 'look=ghost', '--param', 'shots=true', '--param', 'near=#1', '--param', 'radius=6', '--issues', join(root, 'public/samples/fzk-haus-punch.json'), '--out', `${o2}/`, house]);
  check('house: the CLI exits 0', b.code === 0, `${b.secs.toFixed(1)} s, exit ${b.code}`);
  if (b.code !== 0) console.log(b.err.split('\n').slice(-12).join('\n'));
  console.log(b.err.split('\n').filter((l) => /\[render\]|viewer ready|model opened/.test(l)).join('\n'));
  const hh = readdirSync(o2).filter((n) => n.endsWith('.html'));
  check('house: one HTML', hh.length === 1, hh.join(', '));
  if (hh.length === 1) {
    const base = hh[0].replace(/\.html$/, '');
    const html = readFileSync(join(o2, hh[0]), 'utf8');
    const m = /<script type="application\/json" id="xo-shots">([\s\S]*?)<\/script>/.exec(html);
    const shots = m ? Object.keys(JSON.parse(m[1]).shots) : [];
    check('house: the HTML has a picture per issue', shots.length >= 5, `${shots.length} pictures`);
    const dir = join(o2, `${base}-shots`);
    const files = existsSync(dir) ? readdirSync(dir) : [];
    check('house: a PNG per issue picture', files.length === shots.length && files.length > 0, `${files.length} files`);
    const dims = files.map((f) => png(join(dir, f)));
    check('house: the shot PNGs are 960 x 600', dims.length > 0 && dims.every((d) => d.sig === 'PNG' && d.w === 960 && d.h === 600), dims.slice(0, 1).map((d) => `${d.w}x${d.h}`).join());
    if (files.length) {
      const st = await stats(join(dir, files[0]), pinColours(html));
      check('house: a shot is not blank and shows its pin', st.mean > 20 && st.mean < 245 && st.pin > 30, `mean ${st.mean.toFixed(1)}, ${st.pin} pin-colour pixels`);
    }
    check('house: -3d.png and -split.png', existsSync(join(o2, `${base}-3d.png`)) && existsSync(join(o2, `${base}-split.png`)));
    check('house: the HTML is self-contained', noNet(html));
  }
  console.log(`output: ${out}${keep ? '' : ' (temporary)'}`);
} catch (e) {
  failed = true;
  console.log(`FAIL smoke error: ${e?.stack ?? e}`);
} finally {
  await browser?.close();
  if (!keep) rmSync(out, { recursive: true, force: true });
}
console.log(failed ? 'SMOKE FAILED' : 'SMOKE OK');
process.exit(failed ? 1 : 0);
