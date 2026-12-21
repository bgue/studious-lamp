// Issue maps across several models: Building-Architecture + Building-Structural + Building-Hvac (and AC20-FZK-Haus with another storey naming) loaded
// together, issues anchored to elements of different models. One level per name and elevation, the footprints of every model, the page and the
// index name all the models, the cache keys on all the files, the payload and the panel say which model an issue is on, and `where model = ...`.
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { levelBands } from '../src/issues/overheadRegion';
import { modelsLabel, sceneModels } from '../src/issues/modelFiles';
import { fileNameOf } from '../src/issues/issueSubset';
import { loadHeadlessScene } from '../src/ops/headlessContext';
import type { HeadlessFile } from '../src/ops/headlessContext';
import type { SceneCachePort } from '../src/ops/sceneCache';
import type { SceneModel } from '../src/types';
import { modelIfc, wasmPath } from './ifcsave-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 300000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-models-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));
const A = modelIfc('Building-Architecture.ifc');
const S = modelIfc('Building-Structural.ifc');
const H = modelIfc('Building-Hvac.ifc');
const FZK = modelIfc('AC20-FZK-Haus.ifc');

const issue = (id: string, guid: string, level: string, title = id): Record<string, unknown> => ({ externalId: id, title, type: 'Punch', status: 'Open', priority: 'High', level, globalId: guid });
const list = (name: string, issues: Array<Record<string, unknown>>): string => {
  const p = join(dir, name);
  writeFileSync(p, JSON.stringify({ format: 'xray-issue-import/2', source: { name }, frame: 'ifc', units: 'm', issues }));
  return p;
};
/** One issue on an element of each of the three Building models. */
const three = list('three.json', [
  issue('A-1', '1AQAupaRP1txwK1AGiN61V', '00 groundfloor'), issue('A-2', '2e9pghUJbBqR4jTInsONQT', '00 groundfloor'),
  issue('S-1', '0pFmhV8oD1dB40_b4pscr8', '00 groundfloor'), issue('S-2', '3Fbgsvr8nAYfGs9y5keub0', '00 groundfloor'),
  issue('H-1', '23uPJWDfXEcwHH3kdFgV9c', '00 groundfloor'), issue('H-2', '38WbwIGD90nB_3T2BTU5Ed', '00 groundfloor'),
]);
/** The FZK house (Erdgeschoss, Dachgeschoss) with the Building models (00 groundfloor, the same height as Erdgeschoss). */
const mixed = list('mixed.json', [
  issue('F-1', '2XPyKWY018sA1ygZKgQPtU', 'Erdgeschoss'), issue('F-2', '0oTQ6V1VbChulreA_hfmUa', 'Dachgeschoss'),
  issue('B-1', '1AQAupaRP1txwK1AGiN61V', '00 groundfloor'), issue('B-2', '1pPHnf7cXCpPsNEnQf8_6B', 'Erdgeschoss'),
]);

async function cli(argv: string[]): Promise<{ code: number; err: string; json: any }> {
  let out = '';
  let err = '';
  const code = (await run(argv, { out: (s: string) => (out += `${s}\n`), err: (s: string) => (err += `${s}\n`) })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, err, json };
}
/** The public block of an HTML page. */
const payloadOf = (html: string): any => JSON.parse(/<script type="application\/json" id="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(html)![1]!.replace(/\\u003c/g, '<'));
const rows = (html: string): number => (html.match(/<tr id="xo-r/g) ?? []).length;

describe('levels of federated models', () => {
  it('storeys at the same height with other names share one band, so each name still draws the whole floor', () => {
    const scene = { storeys: [{ id: 0, name: '00 groundfloor', elevation: 0 }, { id: 1, name: 'Erdgeschoss', elevation: 0 }, { id: 2, name: 'Dachgeschoss', elevation: 2.7 }] } as unknown as SceneModel;
    const b = levelBands(scene);
    const by = (n: string) => b.find((x) => x.name === n)!;
    expect(by('00 groundfloor')).toMatchObject({ lo: -Infinity, hi: 2.2 });
    expect(by('Erdgeschoss')).toMatchObject({ lo: -Infinity, hi: 2.2 });
    expect(by('Dachgeschoss')).toMatchObject({ lo: 2.2, hi: Infinity });
  });
  it('one storey per level keeps the bands it had', () => {
    const scene = { storeys: [{ id: 0, name: 'EG', elevation: 0 }, { id: 1, name: 'OG', elevation: 3 }, { id: 2, name: 'DG', elevation: 6 }] } as unknown as SceneModel;
    expect(levelBands(scene).map((x) => [x.lo, x.hi])).toEqual([[-Infinity, 2.5], [2.5, 5.5], [5.5, Infinity]]);
  });
});

describe('model names', () => {
  it('a federation is named by the first model and the count, not cut in the middle of the second', () => {
    const f = fileNameOf({ model: 'Building-Architecture.ifc, Building-Structural.ifc, Building-Hvac.ifc', region: 'model', look: 'solid' }, 'html');
    expect(f).toBe('Building-Architecture-and-2-more-issues-model.html');
    expect(fileNameOf({ model: 'file:a.ifc', region: 'model', look: 'solid' }, 'svg')).toBe('a-issues-model.svg');
    expect(modelsLabel(['a.ifc', 'b.ifc', 'c.ifc'])).toBe('a and 2 more');
    expect(modelsLabel(['a.ifc'])).toBe('a');
  });
});

describe('a map across the three Building models', () => {
  it('draws the footprints of all models, names all models on the page and the index, and says which model each issue is on', async () => {
    const out = join(dir, 'three');
    const r = await cli(['run', 'issues.overhead', '--param', 'format=html', '--param', 'splitBy=level', '--issues', three, '--out', `${out}/`, A, S, H]);
    expect(r.code).toBe(0);
    const files = r.json.value.files as Array<{ file: string; issues: number }>;
    expect(files).toHaveLength(1);
    expect(files[0]!.file).toBe('Building-Architecture-and-2-more-00-groundfloor-solid.html');
    expect(files[0]!.issues).toBe(6);
    const html = readFileSync(join(out, files[0]!.file), 'utf8');
    expect(rows(html)).toBe(6);
    const pl = payloadOf(html);
    expect(pl.model.files).toEqual(['Building-Architecture.ifc', 'Building-Structural.ifc', 'Building-Hvac.ifc']);
    expect(pl.model.name).toBe('Building-Architecture, Building-Structural, Building-Hvac');
    const modelOf = Object.fromEntries(pl.issues.map((i: any) => [i.externalId, i.model]));
    expect(modelOf).toEqual({ 'A-1': 'Building-Architecture.ifc', 'A-2': 'Building-Architecture.ifc', 'S-1': 'Building-Structural.ifc', 'S-2': 'Building-Structural.ifc', 'H-1': 'Building-Hvac.ifc', 'H-2': 'Building-Hvac.ifc' });
    // the table has the column, the panel reads the model from the block
    expect(html).toContain('<button type="button">Model</button>');
    expect(html).toContain('md:i.model');
    expect(html).toMatch(/<title>[^<]*Building-Hvac/);
    const index = readFileSync(join(out, 'index.html'), 'utf8');
    for (const n of ['Building-Architecture', 'Building-Structural', 'Building-Hvac']) expect(index).toContain(n);
  });

  it('draws every element of every file (the svg of three models has as many shapes as the three files have elements)', async () => {
    const all = await cli(['run', 'issues.overhead', '--issues', three, '--out', join(dir, 'all.svg'), A, S, H]);
    const one = await cli(['run', 'issues.overhead', '--issues', three, '--out', join(dir, 'one.svg'), A]);
    expect(all.code).toBe(0);
    expect(all.json.value.elements).toBe(26);
    expect(one.json.value.elements).toBeLessThan(all.json.value.elements);
    expect(all.json.value.shapes).toBeGreaterThan(one.json.value.shapes);
    const svg = readFileSync(join(dir, 'all.svg'), 'utf8');
    expect(svg).toContain('Building-Hvac');
  });

  it('where model = ... keeps the issues on one model; region=level works across the models', async () => {
    const hv = await cli(['run', 'issues.overhead', '--param', 'format=html', '--param', "where=model = 'Building-Hvac.ifc'", '--issues', three, '--out', join(dir, 'hv.html'), A, S, H]);
    expect(hv.code).toBe(0);
    expect(hv.json.value.issues).toBe(2);
    const hvHtml = readFileSync(join(dir, 'hv.html'), 'utf8');
    expect(payloadOf(hvHtml).issues.map((i: any) => i.externalId).sort()).toEqual(['H-1', 'H-2']);
    const lv = await cli(['run', 'issues.overhead', '--param', 'region=level:00 groundfloor', '--issues', three, '--out', join(dir, 'lv.svg'), A, S, H]);
    expect(lv.code).toBe(0);
    expect(lv.json.value.issues).toBe(6);
    const bad = await cli(['run', 'issues.overhead', '--param', "where=model = 'Nope.ifc'", '--issues', three, '--out', join(dir, 'bad.svg'), A, S, H]);
    expect(bad.json?.value?.issues ?? 0).toBe(0);
  });

  it('a single model has no model column and no model field', async () => {
    const r = await cli(['run', 'issues.overhead', '--param', 'format=html', '--issues', three, '--out', join(dir, 'single.html'), A]);
    expect(r.code).toBe(0);
    const html = readFileSync(join(dir, 'single.html'), 'utf8');
    expect(html).not.toContain('<button type="button">Model</button>');
    expect(JSON.stringify(payloadOf(html).issues)).not.toContain('"model"');
  });
});

describe('levels across models, named differently', () => {
  it('FZK-Haus and the Building models: one page per level name, and each floor holds the elements of both models', async () => {
    const out = join(dir, 'mixed');
    const r = await cli(['run', 'issues.overhead', '--param', 'splitBy=level', '--issues', mixed, '--out', `${out}/`, FZK, A]);
    expect(r.code).toBe(0);
    const files = r.json.value.files as Array<{ file: string; label: string; issues: number }>;
    expect(files.map((f) => [f.label, f.issues]).sort()).toEqual([['Level 00 groundfloor', 1], ['Level Dachgeschoss', 1], ['Level Erdgeschoss', 2]].sort());
    // the floor '00 groundfloor' is at the height of Erdgeschoss: it draws FZK's elements too, not only the Building file's
    const ground = await cli(['run', 'issues.overhead', '--param', 'region=level:00 groundfloor', '--issues', mixed, '--out', join(dir, 'g.svg'), FZK, A]);
    const alone = await cli(['run', 'issues.overhead', '--param', 'region=level:00 groundfloor', '--issues', mixed, '--out', join(dir, 'g1.svg'), A]);
    expect(ground.code).toBe(0);
    expect(ground.json.value.shapes).toBeGreaterThan(alone.json.value.shapes);
  });
});

describe('the model cache keys on all the files', () => {
  const file = (n: string): HeadlessFile => ({ name: n.split('/').pop()!, bytes: new Uint8Array(readFileSync(n)) });
  const sha = (b: Uint8Array): string => createHash('sha256').update(b).digest('hex');
  const port = (): SceneCachePort & { store: Map<string, Uint8Array> } => {
    const store = new Map<string, Uint8Array>();
    return { buildId: 'b1', store, get: (k) => store.get(k) ?? null, put: (k, b) => { store.set(k, b); } };
  };
  it('the same files hit; another set of files, or another order, misses; the elements keep their file', async () => {
    const c = port();
    const log: string[] = [];
    const o = { cache: c, hash: sha, log: (l: string) => log.push(l) };
    const first = await loadHeadlessScene([file(A), file(S), file(H)], wasmPath, o);
    expect(sceneModels(first)).toEqual(['Building-Architecture.ifc', 'Building-Structural.ifc', 'Building-Hvac.ifc']);
    const again = await loadHeadlessScene([file(A), file(S), file(H)], wasmPath, o);
    expect(log.filter((l) => l.startsWith('[cache] hit'))).toEqual(['[cache] hit Building-Architecture.ifc, Building-Structural.ifc, Building-Hvac.ifc']);
    expect(sceneModels(again)).toEqual(sceneModels(first));
    await loadHeadlessScene([file(A), file(S)], wasmPath, o);
    await loadHeadlessScene([file(S), file(A), file(H)], wasmPath, o);
    expect(c.store.size).toBe(3);
  });
});
