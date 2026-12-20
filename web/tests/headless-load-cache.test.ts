// The headless load that keeps positions only (no crease normals, no merged GPU buffers) gives the same scene and the same plan outlines as the
// full load; and the opt-in model cache (`--cache DIR`, XRAY_CACHE_DIR): a miss then a hit give the same scene, a bad entry is ignored and rewritten,
// another file misses, nothing is written without the flag, file and directory modes.
import { createHash } from 'node:crypto';
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { hullsOfScene } from '../src/issues/overheadHull';
import { loadHeadlessScene } from '../src/ops/headlessContext';
import type { HeadlessFile } from '../src/ops/headlessContext';
import { decodeScene, encodeScene } from '../src/ops/sceneCache';
import type { SceneCachePort } from '../src/ops/sceneCache';
import { modelIfc, wasmPath } from './ifcsave-helpers';
// @ts-expect-error plain .mjs without types
import { createDirCache } from '../tools/xray/cache.mjs';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 300000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-cache-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));
const file = (n: string): HeadlessFile => ({ name: n, bytes: new Uint8Array(readFileSync(modelIfc(n))) });
const sha = (b: Uint8Array): string => createHash('sha256').update(b).digest('hex');
/** The parts of a scene a consumer reads, without the Map of byGlobalId's insertion order mattering. */
const shape = (s: Awaited<ReturnType<typeof loadHeadlessScene>>): unknown => ({ ...s, byGlobalId: [...s.byGlobalId.entries()] });

describe('positions-only load equals the full load', () => {
  for (const name of ['AC20-FZK-Haus.ifc', 'Process-Plant.ifc']) {
    it(`${name}: elements, relations, storeys, spatial and the plan hulls are identical`, async () => {
      const f = file(name);
      const full = await loadHeadlessScene([f], wasmPath, { positionsOnly: false });
      const lean = await loadHeadlessScene([f], wasmPath, { positionsOnly: true });
      expect(shape(lean)).toEqual(shape(full));
      const a = hullsOfScene(full)!;
      const b = hullsOfScene(lean)!;
      expect(b.n).toBe(a.n);
      expect(Array.from(b.start)).toEqual(Array.from(a.start));
      expect(Array.from(b.pts)).toEqual(Array.from(a.pts));
      expect(b.pts.length).toBeGreaterThan(0);
    });
  }
});

function memoryPort(buildId = 'b1'): SceneCachePort & { store: Map<string, Uint8Array>; gets: number } {
  const store = new Map<string, Uint8Array>();
  const p = { buildId, store, gets: 0, get(k: string) { p.gets++; return store.get(k) ?? null; }, put(k: string, b: Uint8Array) { store.set(k, b); } };
  return p;
}

describe('model cache', () => {
  it('a miss stores, a hit gives an identical scene with the same hulls', async () => {
    const f = file('AC20-FZK-Haus.ifc');
    const port = memoryPort();
    const log: string[] = [];
    const first = await loadHeadlessScene([f], wasmPath, { cache: port, hash: sha, log: (l) => log.push(l) });
    expect(log).toEqual(['[cache] stored AC20-FZK-Haus.ifc']);
    expect(port.store.size).toBe(1);
    const second = await loadHeadlessScene([f], wasmPath, { cache: port, hash: sha, log: (l) => log.push(l) });
    expect(log[1]).toBe('[cache] hit AC20-FZK-Haus.ifc');
    expect(second).not.toBe(first);
    expect(shape(second)).toEqual(shape(first));
    expect(second.spatial).toBeDefined();
    expect(second.byGlobalId).toBeInstanceOf(Map);
    const h1 = hullsOfScene(first)!;
    const h2 = hullsOfScene(second)!;
    expect(Array.from(h2.pts)).toEqual(Array.from(h1.pts));
    expect(Array.from(h2.start)).toEqual(Array.from(h1.start));
  });

  it('another file, another name, another build and the other geometry mode all miss', async () => {
    const port = memoryPort();
    const f = file('AC20-FZK-Haus.ifc');
    await loadHeadlessScene([f], wasmPath, { cache: port, hash: sha });
    const log: string[] = [];
    const l = (x: string): void => { log.push(x); };
    await loadHeadlessScene([{ ...f, name: 'copy.ifc' }], wasmPath, { cache: port, hash: sha, log: l });
    await loadHeadlessScene([f], wasmPath, { cache: { ...port, buildId: 'b2', get: port.get, put: port.put }, hash: sha, log: l });
    expect(log).toEqual(['[cache] stored copy.ifc', '[cache] stored AC20-FZK-Haus.ifc']);
    expect(port.store.size).toBe(3);
    const other = file('Process-Plant.ifc');
    await loadHeadlessScene([other], wasmPath, { cache: port, hash: sha, log: l });
    expect(log[2]).toBe('[cache] stored Process-Plant.ifc');
  });

  it('a corrupt, cut short or foreign entry is ignored and rewritten, never an error', async () => {
    const f = file('AC20-FZK-Haus.ifc');
    const port = memoryPort();
    const good = await loadHeadlessScene([f], wasmPath, { cache: port, hash: sha });
    const [key, bytes] = [...port.store.entries()][0]!;
    for (const bad of [new Uint8Array([1, 2, 3]), bytes.slice(0, bytes.length >> 1), bytes.slice(0, 40), new Uint8Array(bytes.length).fill(65), (() => { const b = bytes.slice(); b[10] = 0x7b; b[12] = b[12]! ^ 0xff; return b; })()]) {
      port.store.set(key, bad);
      const log: string[] = [];
      const again = await loadHeadlessScene([f], wasmPath, { cache: port, hash: sha, log: (x) => log.push(x) });
      expect(log).toEqual(['[cache] stored AC20-FZK-Haus.ifc']);
      expect(shape(again)).toEqual(shape(good));
      expect(port.store.get(key)!.length).toBe(bytes.length);
    }
  });

  it('encode and decode round trip, and a different key text reads as a miss', async () => {
    const f = file('AC20-FZK-Haus.ifc');
    const port = memoryPort();
    const s = await loadHeadlessScene([f], wasmPath, { cache: port, hash: sha });
    const v = { position: new Float32Array([1, 2, 3, 4, 5, 6]), vertexRanges: new Uint32Array([0, 2]) };
    const bytes = encodeScene(s, v, 'k1');
    expect(decodeScene(bytes, 'k2')).toBeNull();
    const back = decodeScene(bytes, 'k1')!;
    expect(Array.from(back.vertices.position)).toEqual([1, 2, 3, 4, 5, 6]);
    // an unaligned buffer (a file read into a pooled buffer) reads the same
    const shifted = new Uint8Array(bytes.length + 3);
    shifted.set(bytes, 3);
    expect(decodeScene(shifted.subarray(3), 'k1')!.scene.elements.length).toBe(s.elements.length);
  });
});

describe('--cache on the command line', () => {
  const jobs = join(dir, 'jobs.json');
  writeFileSync(jobs, JSON.stringify([{ name: 'all', format: 'html' }]));
  const model = modelIfc('AC20-FZK-Haus.ifc');
  const cli = async (argv: string[]): Promise<{ code: number; err: string }> => {
    let err = '';
    const code = (await run(argv, { out: () => undefined, err: (s: string) => (err += `${s}\n`) })) as number;
    return { code, err };
  };
  const pagesOf = (d: string): string => readFileSync(join(d, readdirSync(d).find((n) => n.endsWith('-solid.html'))!), 'utf8').replace(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/g, 'UUID').replace(/20\d\d-\d\d-\d\dT[\d:.]+Z/g, 'TS');

  it('writes nothing without the flag or the variable; with it: stored, then hit, same page, modes 0700 and 0600', async () => {
    const cdir = join(dir, 'cache');
    const prior = process.env.XRAY_CACHE_DIR;
    delete process.env.XRAY_CACHE_DIR;
    try {
      const none = await cli(['batch', jobs, '--out', `${join(dir, 'o0')}/`, model]);
      expect(none.code).toBe(0);
      expect(none.err).not.toContain('[cache]');
      expect(existsSync(cdir)).toBe(false);

      const a = await cli(['batch', jobs, '--cache', cdir, '--out', `${join(dir, 'o1')}/`, model]);
      expect(a.err).toContain('[cache] stored AC20-FZK-Haus.ifc');
      const b = await cli(['batch', jobs, '--cache', cdir, '--out', `${join(dir, 'o2')}/`, model]);
      expect(b.err).toContain('[cache] hit AC20-FZK-Haus.ifc');
      expect(pagesOf(join(dir, 'o2'))).toBe(pagesOf(join(dir, 'o1')));
      expect(pagesOf(join(dir, 'o1'))).toBe(pagesOf(join(dir, 'o0')));
      const entries = readdirSync(cdir);
      expect(entries.filter((n) => n.endsWith('.xrsc')).length).toBe(1);
      expect(entries.some((n) => n.startsWith('.tmp-'))).toBe(false);
      const mode = (p: string): number => (statSync(p) as unknown as { mode: number }).mode & 0o777;
      expect(mode(cdir)).toBe(0o700);
      expect(mode(join(cdir, entries[0]!))).toBe(0o600);

      // the environment variable does the same as the flag
      process.env.XRAY_CACHE_DIR = cdir;
      const c = await cli(['batch', jobs, '--out', `${join(dir, 'o3')}/`, model]);
      expect(c.err).toContain('[cache] hit AC20-FZK-Haus.ifc');

      // a corrupt entry is rewritten, the run goes on
      writeFileSync(join(cdir, entries[0]!), 'junk');
      const d = await cli(['batch', jobs, '--out', `${join(dir, 'o4')}/`, model]);
      expect(d.code).toBe(0);
      expect(d.err).toContain('[cache] stored AC20-FZK-Haus.ifc');
      expect(pagesOf(join(dir, 'o4'))).toBe(pagesOf(join(dir, 'o1')));
    } finally {
      if (prior === undefined) delete process.env.XRAY_CACHE_DIR; else process.env.XRAY_CACHE_DIR = prior;
    }
  });

  it('the directory port reads nothing it cannot and writes whole files', () => {
    const p = createDirCache(join(dir, 'p'), model);
    expect(p.get('nope')).toBeNull();
    p.put('k', new Uint8Array([1, 2, 3]));
    expect(Array.from(p.get('k'))).toEqual([1, 2, 3]);
    expect(p.buildId).toMatch(/^[0-9a-f]{64}$/);
  });
});
