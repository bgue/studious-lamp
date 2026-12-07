// Piece B, the clash extension: rows from penetration results, the collection, the sets, the relation, the columns, the options,
// the pending and unavailable messages (docs/design/script-extensions.md C.7, D.2; catalogue cases 7, 13 to 16).
import { afterEach, describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import { setClashEngine } from '../src/anim/script/ext/clash/engine';
import type { ClashEngine } from '../src/anim/script/ext/clash/engine';
import { penetrationRows, nearestChain } from '../src/anim/script/ext/clash/rows';
import type { Penetration } from '../src/penetrations/analysis';
import type { SceneModel } from '../src/types';
import { codesOf, compileWithData, errorsOf } from './scriptb-helpers';
import { fzkModel, modelOptions } from './scriptk-helpers';

/** Synthetic penetrations over the walls and slabs of FZK-Haus: a beam as the "MEP" element pushed through a few hosts. */
function syntheticPenetrations(scene: SceneModel, n: number): Penetration[] {
  const meps = scene.elements.filter((e) => /beam|member|stair/i.test(e.ifcClass));
  const hosts = scene.elements.filter((e) => /wall|slab/i.test(e.ifcClass));
  const out: Penetration[] = [];
  for (let i = 0; i < n; i++) {
    const mep = meps[i % meps.length]!;
    const host = hosts[i % hosts.length]!;
    const status = (['none', 'opening', 'unknown'] as const)[i % 3]!;
    out.push({
      id: i + 1, mep: mep.id, host: host.id, storey: mep.storey, location: [i, 1 + (i % 2), -i], orientation: 'x' as never, sizeMm: [100 + i, 100], hostThicknessMm: 200,
      status, gapMm: status === 'opening' ? -10 + i : null, openingExpressId: null,
    });
  }
  return out;
}

const engineOf = (rows: Penetration[] | null): ClashEngine => ({ penetrations: () => rows, clearance: () => null });
let off: (() => void) | null = null;
afterEach(() => { off?.(); off = null; });
const use = (rows: Penetration[] | null): void => { off = setClashEngine(engineOf(rows)); };

describe('clash rows', () => {
  const scene = fzkModel();
  const pens = syntheticPenetrations(scene, 6);
  const rows = penetrationRows(pens, scene);
  it('keep every row that has GlobalIds, with the fields a script reads', () => {
    expect(rows).toHaveLength(6);
    const r = rows[0]!;
    expect(r.title).toMatch(/^Penetration: .* through /);
    expect(['opening', 'no opening', 'unknown']).toContain(r.status);
    expect(r.first).toBeTruthy();
    expect(r.second).toBeTruthy();
    expect(typeof r.x).toBe('number');
    expect(r.key).toMatch(/^clash:penetration\|/);
  });
  it('the nearest order is a walk from the worst clash that always takes the closest one left', () => {
    const chain = nearestChain(rows);
    expect(chain).toHaveLength(rows.length);
    expect(chain[0]!.severity).toBe(Math.max(...rows.map((x) => x.severity)));
  });
});

describe('clash extension in a script', () => {
  const scene = fzkModel();
  const pens = syntheticPenetrations(scene, 8);

  it('loops over the clashes worst first, and `it` is both elements', async () => {
    use(pens);
    const r = await compileWithData('repeat for each clash in clashes\n  caption the title of it for 1 seconds\n  select it\nend repeat', scene);
    expect(errorsOf(r)).toEqual([]);
    const captions = r.score!.cues.filter((c) => c.kind === 'caption');
    expect(captions).toHaveLength(8);
  });

  it('`the count of clashes` is the number of clashes, the loop visits as many; `the count of (clashing)` counts elements', async () => {
    use(pens);
    const r = await compileWithData('put the count of clashes into n\nput the count of (clashing) into e\nput 0 into k\nrepeat for each clash in clashes\n  put k + 1 into k\nend repeat\ncaption n & "/" & k & "/" & e for 1 seconds', scene);
    expect(errorsOf(r)).toEqual([]);
    const cap = (r.score!.cues.find((c) => c.kind === 'caption') as unknown as { title: string }).title;
    const [n, k, e] = cap.split('/').map(Number);
    expect(n).toBe(8);
    expect(k).toBe(8);
    expect(e).toBeGreaterThan(0);
    expect(e).toBeLessThanOrEqual(16);
  });

  it('filters by a field and orders by a named order', async () => {
    use(pens);
    const r = await compileWithData('repeat for each clash in clashes where status = "no opening" in order of nearest\n  caption the status of it for 1 seconds\nend repeat', scene);
    expect(errorsOf(r)).toEqual([]);
    const caps = r.score!.cues.filter((c) => c.kind === 'caption').map((c) => (c as unknown as { title: string }).title);
    expect(caps.length).toBeGreaterThan(0);
    expect(new Set(caps)).toEqual(new Set(['no opening']));
  });

  it('`clashing` and `clashes` are the elements of every clash; `clashing with` gives the partners', async () => {
    use(pens);
    const r = await compileWithData('select clashing\nselect class IfcWall clashing with class IfcBeam', scene);
    expect(errorsOf(r)).toEqual([]);
    const [a, b] = r.score!.cues as unknown as Array<{ elements: { globalIds: string[] } }>;
    expect(a!.elements.globalIds.length).toBeGreaterThan(0);
    expect(Array.isArray(b!.elements.globalIds)).toBe(true);
  });

  it('the columns of every element are in the query', async () => {
    use(pens);
    const r = await compileWithData('put the count of (where clash.count > 0) into n\nput the count of (where clash.clashing = false) into m\ncaption n & "/" & m for 1 seconds', scene);
    expect(errorsOf(r)).toEqual([]);
    const cap = (r.score!.cues.find((c) => c.kind === 'caption') as unknown as { title: string }).title;
    const [n, m] = cap.split('/').map(Number);
    expect(n).toBeGreaterThan(0);
    expect(n! + m!).toBe(scene.elements.length);
  });

  it('`use clash check` takes a list, and refuses a check it does not know', async () => {
    use(pens);
    const ok = await compileWithData('use clash check penetration, clearance\nrepeat for each clash in clashes\n  wait 1\nend repeat', scene);
    expect(errorsOf(ok)).toEqual([]);
    const bad = compileScript('use clash check penetratoin', modelOptions(scene));
    expect(codesOf(bad)).toContain('clash.check-unknown');
  });

  it('an unprepared script is only a check: one info, no error', () => {
    use(pens);
    const r = compileScript('repeat for each clash in clashes\n  wait 1\nend repeat\nselect clashing', modelOptions(scene));
    expect(r.errors.map((e) => `${e.severity} ${e.code}`)).toEqual(['info clash.pending']);
    expect(r.pending).toEqual(['clash']);
  });

  it('no model, or no engine, is one `ext.unavailable` (catalogue case 7)', async () => {
    use(pens);
    const none = await compileWithData('repeat for each clash in clashes\n  wait 1\nend repeat\nselect clashing', scene, {}, { model: false });
    expect(none.errors.map((e) => e.code)).toEqual(['ext.unavailable']);
    expect(none.errors[0]!.message).toBe('`repeat for each clash` needs the clash extension, and it cannot work here: no model is open.');
    off?.();
    const noEngine = await compileWithData('repeat for each clash in clashes\n  wait 1\nend repeat', scene);
    expect(noEngine.errors.map((e) => e.code)).toEqual(['ext.unavailable']);
  });

  it('a field that is not there and an unknown order give the kernel messages (catalogue cases 13 and 14)', async () => {
    use(pens);
    const f = await compileWithData('repeat for each clash in clashes where prioriti = "High"\n  wait 1\nend repeat', scene);
    expect(f.errors.map((e) => e.code)).toEqual(['collection.field-unknown']);
    expect(f.errors[0]!.suggestions).toEqual(['priority']);
    const o = await compileWithData('repeat for each clash in clashes in order of distance\n  wait 1\nend repeat', scene);
    expect(o.errors.map((e) => e.code)).toEqual(['collection.order-unknown']);
  });

  it('a loop over more than 500 clashes is `collection.too-many` (catalogue case 15)', async () => {
    const scene2 = scene;
    use(syntheticPenetrations(scene2, 600));
    const r = await compileWithData('repeat for each clash in clashes\n  wait 0.1\nend repeat', scene2);
    expect(r.errors.map((e) => e.code)).toEqual(['collection.too-many']);
  });
});
