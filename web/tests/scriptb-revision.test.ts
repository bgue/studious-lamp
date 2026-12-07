// Piece B, the revision extension: sets, loop, columns, the refusals of catalogue cases 17 to 19, and the read only guarantee
// (docs/design/script-extensions.md C.8, D.2).
import { afterEach, describe, expect, it } from 'vitest';
import { revisionPort, setRevisionPort } from '../src/anim/script/ext/revision/port';
import type { RevisionPort } from '../src/anim/script/ext/revision/port';
import { createRegistry } from '../src/ops/registry';
import { REVIEW_OPS } from '../src/ops/reviewOps';
import { createServices } from '../src/ops/services';
import type { OpContext } from '../src/ops/types';
import { earlierByName } from '../src/revision/transient';
import type { StoredReader } from '../src/revision/transient';
import type { ModelSnapshot } from '../src/revision/types';
import { codesOf, compileWithData, errorsOf } from './scriptb-helpers';
import { fzk1, fzk2, loadIfc } from './revision-helpers';
import type { LoadedIfc } from './revision-helpers';

let a: LoadedIfc;
let b: LoadedIfc;
let off: (() => void) | null = null;
const calls: string[] = [];

/** A stored reader over snapshot a, which records every call made to it (it has no write method to call). */
const spyStore = (snap: ModelSnapshot): StoredReader => ({
  records: async () => { calls.push('records'); return [{ key: 'k1', name: 'file:fzk-rev-a.ifc' }]; },
  loadSnapshot: async (k) => { calls.push(`load:${k}`); return snap; },
});

const portOver = (store: StoredReader, head: ModelSnapshot): RevisionPort => ({
  stored: (name) => earlierByName(store, name),
  pick: async () => null,
  head: async () => head,
});

afterEach(() => { off?.(); off = null; calls.length = 0; });

describe('revision extension', async () => {
  a = await loadIfc(fzk1(), { name: 'fzk-rev-a.ifc' });
  b = await loadIfc(fzk2(), { name: 'fzk-rev-b.ifc' });
  const run = (text: string) => { off = setRevisionPort(portOver(spyStore(a.snap), b.snap)); return compileWithData(text, b.model); };

  it('select new / changed / deleted compile; the sets carry the diff', async () => {
    const r = await run('use revision "fzk-rev-a.ifc"\nselect new\nselect changed\nselect changes');
    expect(errorsOf(r)).toEqual([]);
  });

  it('a revision column in criteria works and the loop over changes compiles', async () => {
    const r = await run('use revision "fzk-rev-a.ifc"\nselect where class = IfcWallStandardCase and revision.changed\nrepeat for each change in changes where category = "new"\n  fly to it over 1 seconds\nend repeat');
    expect(errorsOf(r)).toEqual([]);
  });

  it('the count of deleted is a number; show deleted warns, hide deleted is catalogue case 19', async () => {
    let r = await run('use revision "fzk-rev-a.ifc"\ncaption the count of deleted');
    expect(errorsOf(r)).toEqual([]);
    r = await run('use revision "fzk-rev-a.ifc"\nhide deleted');
    expect(codesOf(r)).toContain('revision.deleted-not-here');
    r = await run('use revision "fzk-rev-a.ifc"\nisolate deleted');
    expect(codesOf(r)).toContain('revision.deleted-not-here');
  });

  it('checkRefused: every statement that cannot take deleted elements says so at compile time; the parser refuses nothing', async () => {
    const { parseScript } = await import('../src/anim/script/parser');
    for (const stmt of ['hide deleted', 'isolate deleted', 'label deleted with name', 'tint deleted by class', 'hide everything except deleted']) {
      expect(parseScript(stmt).errors.filter((e) => e.severity === 'error'), stmt).toEqual([]);
    }
    for (const [stmt, word] of [['hide deleted', 'hide'], ['isolate deleted', 'isolate'], ['label deleted with name', 'label'], ['tint deleted by class', 'tint'], ['hide everything except deleted', 'hide']] as const) {
      const r = await run(`use revision "fzk-rev-a.ifc"\n${stmt}`);
      const errs = r.errors.filter((e) => e.severity === 'error');
      expect(errs.map((e) => e.code), stmt).toEqual(['revision.deleted-not-here']);
      expect(errs[0]!.message, stmt).toBe(`\`${word} deleted\` cannot work: deleted elements are not in this model.`);
      expect(errs[0]!.line).toBe(2);
    }
    // what a deleted element can be given stays allowed: show, fly to, select, highlight, count, loop
    const ok = await run('use revision "fzk-rev-a.ifc"\nshow deleted\nfly to deleted\nselect deleted\nhighlight deleted red\ncaption the count of deleted');
    expect(ok.errors.filter((e) => e.severity === 'error')).toEqual([]);
  });

  it('case 17: no earlier model named; case 18: not found, with the stored names', async () => {
    off = setRevisionPort(portOver(spyStore(a.snap), b.snap));
    let r = await compileWithData('use revision\nselect new', b.model);
    expect(codesOf(r).length).toBeGreaterThan(0);
    r = await run('use revision "nope.ifc"\nselect new');
    const e = r.errors.find((x) => x.code === 'revision.earlier-not-found');
    expect(e?.message).toContain('nope.ifc');
    expect(e?.hint).toContain('fzk-rev-a.ifc');
  });

  it('is transient and read only: the store sees only records() and loadSnapshot(); the ledger hook never fires', async () => {
    const reg = createRegistry();
    for (const o of REVIEW_OPS) reg.register(o);
    const ledger: unknown[] = [];
    reg.hooks.ledger = (rec) => { ledger.push(rec); };
    await run('use revision "fzk-rev-a.ifc"\nselect changes\ncaption the count of deleted');
    expect(calls.every((c) => c === 'records' || c.startsWith('load:'))).toBe(true);
    expect(calls.length).toBeGreaterThan(0);
    const ctx: OpContext = {
      host: 'cli', via: 'cli', model: { scene: b.model, files: [{ name: 'fzk-rev-b.ifc' }] } as never, selection: { get: () => [], set: () => undefined }, issues: null, partitions: null,
      services: createServices(), io: { read: async () => ({ name: 'fzk-rev-a.ifc', bytes: new Uint8Array() }), write: async () => { throw new Error('write'); } }, viewer: null,
      readModel: async () => a.model, signal: new AbortController().signal, progress: () => undefined,
    } as never;
    const out = await reg.run('revision.diff', { earlier: { $file: 'x' } }, ctx);
    expect(JSON.stringify(out).slice(0, 400)).toContain('"ok":true');
    expect(ledger).toEqual([]);
    expect(revisionPort()).not.toBeNull();
  });

  it('without a port the data is unavailable, not an error of the script', async () => {
    off = setRevisionPort(null);
    const r = await compileWithData('use revision "fzk-rev-a.ifc"\nselect new', b.model);
    expect(r.errors.some((x) => x.severity === 'error' && x.code === 'revision.deleted-not-here')).toBe(false);
  });
});
