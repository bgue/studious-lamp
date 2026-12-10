// The field runtime (src/field): the generated script is up to date with its sources, it is one plain script that sends nothing, it is
// small, and its pure parts run in node. The browser side is tested by bench/smoke-overhead-gps.mjs and bench/smoke-field-marks.mjs.
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { beforeAll, describe, expect, it } from 'vitest';
import { FIELD_RUNTIME_HASH, FIELD_RUNTIME_JS, FIELD_RUNTIME_SOURCES } from '../src/field/runtime.gen';
import { dayOf, plural, safeName } from '../src/field/text';
import { FIELD3D_GZ_B64, FIELD3D_HASH, FIELD3D_RAW_BYTES, FIELD3D_SOURCES } from '../src/field/field3d.gen';
import { MODEL3D_PAGE_BYTES } from '../src/issues/overheadShots';
import { fromBase64, gunzipBytes } from '../src/field/modelPack';

const root = resolve(__dirname, '..');

describe('field runtime build', () => {
  it('src/field/runtime.gen.ts is up to date: run `npm run field` after changing a source of the runtime', () => {
    const h = createHash('sha256');
    for (const s of FIELD_RUNTIME_SOURCES) { h.update(s); h.update('\0'); h.update(readFileSync(resolve(root, s))); h.update('\0'); }
    expect(h.digest('hex').slice(0, 16)).toBe(FIELD_RUNTIME_HASH);
    expect(FIELD_RUNTIME_SOURCES).toContain('src/field/main.ts');
  });

  it('is one plain script: nothing that ends a script element, no import, no network API', () => {
    expect(FIELD_RUNTIME_JS).not.toMatch(/<\/script|<!--/i);
    expect(FIELD_RUNTIME_JS).not.toMatch(/^\s*(import|export)\s/m);
    expect(FIELD_RUNTIME_JS).not.toMatch(/\b(fetch|XMLHttpRequest|sendBeacon|WebSocket|EventSource|importScripts|postMessage|document\.cookie)\b/);
    expect(() => new Function(FIELD_RUNTIME_JS)).not.toThrow();
  });

  it('is under 60 KB minified', () => {
    expect(FIELD_RUNTIME_JS.length).toBeLessThan(60 * 1024);
  });
});

describe('field3d build (the interactive 3D viewer, a second entry)', () => {
  let code = '';
  beforeAll(async () => { code = new TextDecoder().decode(await gunzipBytes(fromBase64(FIELD3D_GZ_B64))); });

  it('src/field/field3d.gen.ts is up to date: run `npm run field` after changing a source of the viewer', () => {
    const h = createHash('sha256');
    for (const s of FIELD3D_SOURCES) { h.update(s); h.update('\0'); h.update(readFileSync(resolve(root, s))); h.update('\0'); }
    expect(h.digest('hex').slice(0, 16)).toBe(FIELD3D_HASH);
    expect(FIELD3D_SOURCES).toContain('src/field/view3d.ts');
    expect(FIELD3D_SOURCES).toContain('src/field/modelPack.ts');
  });

  it('is one plain script that cannot end its text block, reads no network and evaluates nothing', () => {
    expect(code.length).toBe(FIELD3D_RAW_BYTES);
    expect(code).not.toMatch(/<\/script|<!--/i);
    expect(code).not.toMatch(/^\s*(import|export)\s/m);
    expect(code).not.toMatch(/\b(fetch|XMLHttpRequest|sendBeacon|WebSocket|EventSource|importScripts|postMessage)\b|document\.cookie|\beval\(|new Function|new Worker/);
    expect(code).toContain('XF3D');
  });

  it('is about 0.55 MB minified, 0.14 MB gzip, and the estimate of the dialog knows what it weighs in a page', () => {
    expect(code.length).toBeGreaterThan(400 * 1024);
    expect(code.length).toBeLessThan(700 * 1024);
    expect(FIELD3D_GZ_B64.length).toBeLessThan(260 * 1024);
    expect(Math.abs(FIELD3D_GZ_B64.length - MODEL3D_PAGE_BYTES) / FIELD3D_GZ_B64.length).toBeLessThan(0.05);
  });

  it('the base runtime stays small: the viewer is not in it', () => {
    expect(FIELD_RUNTIME_JS).not.toContain('WebGLRenderer');
    expect(FIELD_RUNTIME_JS).toContain('xo-f3d');
  });
});

describe('field text helpers', () => {
  it('plural', () => {
    expect(plural(1, 'issue')).toBe('1 issue');
    expect(plural(3, 'issue')).toBe('3 issues');
    expect(plural(0, 'photo')).toBe('0 photos');
  });
  it('safeName keeps letters, digits, dot, dash and underscore, and never returns an empty name', () => {
    expect(safeName('L2 walk')).toBe('L2-walk');
    expect(safeName('  ../../etc/passwd  ')).toBe('etcpasswd');
    expect(safeName('Erdgeschoß: Süd')).not.toMatch(/[^\w.-]/);
    expect(safeName('///')).toBe('field');
    expect(safeName('x'.repeat(200)).length).toBeLessThanOrEqual(60);
  });
  it('dayOf', () => { expect(dayOf('2026-12-10T08:00:00.000Z')).toBe('2026-12-10'); });
});
