// `xray film` on Process-Plant (docs/design/script-extensions.md D.3). Needs Playwright with Chromium: skipped with a message when absent.
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { unzlibSync } from 'fflate';
import { describe, expect, it } from 'vitest';
import { WEB } from './revision-helpers';
// @ts-expect-error plain JS module
import { loadPlaywright } from '../tools/xray/render.mjs';
// @ts-expect-error plain JS module
import { runFilm } from '../tools/xray/film.mjs';

const MODEL = resolve(WEB, '..', 'models', 'Process-Plant.ifc');
const SCRIPT = resolve(WEB, 'tests/fixtures/film-plant.xrayanim');
const can = existsSync(MODEL) && !!loadPlaywright();
if (!can) console.warn('film-cli: skipped, Playwright with Chromium (or the model) is missing');

const concat = (parts: Uint8Array[]): Uint8Array => {
  const out = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of parts) { out.set(p, at); at += p.length; }
  return out;
};
interface Img { w: number; h: number; px: Uint8Array; bpp: number }
/** A 8-bit PNG, not interlaced, colour type 2 or 6. */
function decodePng(buf: Uint8Array): Img {
  const dv = new DataView(buf.buffer, buf.byteOffset, buf.byteLength);
  let o = 8, w = 0, h = 0, ct = 0;
  const idat: Uint8Array[] = [];
  while (o < buf.length) {
    const len = dv.getUint32(o), type = String.fromCharCode(buf[o + 4]!, buf[o + 5]!, buf[o + 6]!, buf[o + 7]!), data = buf.subarray(o + 8, o + 8 + len);
    if (type === 'IHDR') { w = dv.getUint32(o + 8); h = dv.getUint32(o + 12); ct = data[9]!; }
    if (type === 'IDAT') idat.push(data);
    o += 12 + len;
  }
  const bpp = ct === 6 ? 4 : 3;
  const raw = unzlibSync(concat(idat));
  const stride = w * bpp;
  const px = new Uint8Array(h * stride);
  for (let y = 0; y < h; y++) {
    const f = raw[y * (stride + 1)]!;
    for (let x = 0; x < stride; x++) {
      const v = raw[y * (stride + 1) + 1 + x]!;
      const a = x >= bpp ? px[y * stride + x - bpp]! : 0;
      const b = y > 0 ? px[(y - 1) * stride + x]! : 0;
      const c = x >= bpp && y > 0 ? px[(y - 1) * stride + x - bpp]! : 0;
      const p = a + b - c, pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c);
      const pred = f === 0 ? 0 : f === 1 ? a : f === 2 ? b : f === 3 ? (a + b) >> 1 : pa <= pb && pa <= pc ? a : pb <= pc ? b : c;
      px[y * stride + x] = (v + pred) & 255;
    }
  }
  return { w, h, px, bpp };
}
const count = (i: Img, f: (r: number, g: number, b: number) => boolean): number => {
  let n = 0;
  for (let k = 0; k < i.px.length; k += i.bpp) if (f(i.px[k]!, i.px[k + 1]!, i.px[k + 2]!)) n++;
  return n;
};
/** The orange of the crane sector over the plant: strong red, middle green, little blue. */
const orange = (r: number, g: number, b: number): boolean => r > 220 && g > 120 && g < 190 && b < 90;

describe.skipIf(!can)('xray film on Process-Plant', () => {
  it('stills at the state of their export statement, without the HUD', async () => {
    const out = mkdtempSync(join(tmpdir(), 'film-cli-'));
    try {
      const err: string[] = [];
      const code = await runFilm([SCRIPT, MODEL, '--out', out, '--size', '480x270', '--stills-only'], { out: () => undefined, err: (s: string) => err.push(s) });
      expect(code, err.join('\n')).toBe(0);
      expect(existsSync(join(out, 'plant.mp4'))).toBe(false);
      const film = JSON.parse(readFileSync(join(out, 'film.json'), 'utf8'));
      expect(film.diagnostics).toEqual([]);
      expect(film.chapters.items).toHaveLength(2);
      expect(film.subtitles.cues).toHaveLength(1);
      const first = decodePng(readFileSync(join(out, 'stills/p101-exclusion.png')));
      const second = decodePng(readFileSync(join(out, 'stills/crane-swing.png')));
      expect([first.w, first.h, second.w, second.h]).toEqual([480, 270, 480, 270]);
      expect(readFileSync(join(out, 'stills/p101-exclusion.png')).join()).not.toBe(readFileSync(join(out, 'stills/crane-swing.png')).join());
      // not blank, and different: the model area, not a timer
      const colours = new Set<number>();
      for (let k = 0; k < first.px.length; k += first.bpp * 7) colours.add((first.px[k]! >> 4) * 256 + (first.px[k + 1]! >> 4) * 16 + (first.px[k + 2]! >> 4));
      expect(colours.size).toBeGreaterThan(20);
      // the overview still: the model is centred in the frame and fills at least half of its width
      const box = ((i: Img) => {
        let x0 = i.w, x1 = 0, y0 = i.h, y1 = 0;
        for (let y = 0; y < i.h; y++) {
          const r = y * i.w * i.bpp; // the sky of a row is the colour at its left edge
          for (let x = 0; x < i.w; x++) {
            const k = r + x * i.bpp;
            if (Math.abs(i.px[k]! - i.px[r]!) + Math.abs(i.px[k + 1]! - i.px[r + 1]!) + Math.abs(i.px[k + 2]! - i.px[r + 2]!) > 45) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); }
          }
        }
        return { cx: (x0 + x1) / 2 / i.w, cy: (y0 + y1) / 2 / i.h, w: (x1 - x0) / i.w };
      })(second);
      expect(Math.abs(box.cx - 0.5)).toBeLessThan(0.1);
      expect(Math.abs(box.cy - 0.5)).toBeLessThan(0.1);
      expect(box.w).toBeGreaterThan(0.5);
      // no progress bar: the bottom row holds no blue bar
      const row = (i: Img) => count({ ...i, px: i.px.subarray((i.h - 1) * i.w * i.bpp), h: 1 }, (r, g, b) => b > 220 && r < 120);
      expect(row(first)).toBe(0);
      expect(row(second)).toBe(0);
    } finally {
      rmSync(out, { recursive: true, force: true });
    }
  }, 300_000);

  it('a still shows the cues before it, also those of the same instant, and not those after it', async () => {
    const out = mkdtempSync(join(tmpdir(), 'film-cli-'));
    try {
      const script = join(out, 'order.xrayanim');
      writeFileSync(script, ['export picture(name = "base")', 'wait 1 second', 'export picture(name = "before")', 'zone "Crane" swing 18 m from 20 to 200 degrees height 12 m colour orange around point 10, -8, 0', 'export picture(name = "after")', 'wait 1 second'].join('\n'));
      const err: string[] = [];
      const code = await runFilm([script, MODEL, '--out', join(out, 'o'), '--size', '480x270', '--stills-only'], { out: () => undefined, err: (s: string) => err.push(s) });
      expect(code, err.join('\n')).toBe(0);
      const img = (n: string) => decodePng(readFileSync(join(out, 'o/stills', `${n}.png`)));
      const [base, before, after] = [img('base'), img('before'), img('after')];
      const diff = (a: Img, b: Img): number => {
        let n = 0;
        for (let k = 0; k < a.px.length; k += a.bpp) if (Math.abs(a.px[k]! - b.px[k]!) + Math.abs(a.px[k + 1]! - b.px[k + 1]!) + Math.abs(a.px[k + 2]! - b.px[k + 2]!) > 24) n++;
        return n;
      };
      expect(diff(base, before)).toBeLessThan(20); // the zone does not exist yet at "before"
      expect(diff(before, after)).toBeGreaterThan(300); // and exists at "after", the next statement of the same instant
      expect(count(after, orange)).toBeGreaterThan(count(before, orange));
    } finally {
      rmSync(out, { recursive: true, force: true });
    }
  }, 300_000);
});
