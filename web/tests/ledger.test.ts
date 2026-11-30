// The activity ledger (docs/design/activity-ledger.md): sha256 (stream and Web Crypto against node:crypto), the hash chain and its tamper
// detection with the line number, the cap rule, the IndexedDB store's memory twin, privacy (no key-like field, no data URL, no picture, no
// reviewer without opt-in), the signature string, digests, and the re-apply replay engine against a plain host (applied, skipped with a
// reason, a revision, the final digest). The browser round trip is bench/smoke-ledger.mjs.
import { createHash } from 'node:crypto';
import { describe, expect, it } from 'vitest';
import { decisionDigest, packResult, resultsDigest, unpackResult } from '../src/ledger/digest';
import { readLedger, selectEvents, verifyLedger, writeLedger } from '../src/ledger/jsonl';
import type { StoredEvent } from '../src/ledger/jsonl';
import { privacyProblems, scrub } from '../src/ledger/privacy';
import { Ledger, MemoryLedgerStorage, capEvents, modelSetIdOf } from '../src/ledger/recorder';
import { checkFiles, nest, replayLedger } from '../src/ledger/replay';
import type { ReplayHost } from '../src/ledger/replay';
import { Sha256Stream, sha256Blob, sha256Hex, sha256HexSync } from '../src/ledger/sha256';
import { decodeSig, encodeSig } from '../src/ledger/sig';
import { sameStem } from '../src/revision/snapshot';
import { LEDGER_SCHEMA } from '../src/ledger/types';
import type { LedgerHeader } from '../src/ledger/types';
import { defaultSchema } from '../src/classify/schema';
import type { ClassifyResult } from '../src/classify/types';

const node = (b: Uint8Array | string): string => createHash('sha256').update(b).digest('hex');

const header = (over: Partial<LedgerHeader> = {}): LedgerHeader => ({
  schema: LEDGER_SCHEMA, created: '2026-11-29T10:00:00Z', viewer: { version: 'x', release: null, commit: null },
  modelSet: [{ file: 'a.ifc', sha256: 'a'.repeat(64), bytes: 10, schema: 'IFC4', elements: 3 }], modelSetId: 'id', settings: { params: {}, classify: {} }, configHash: null, ...over,
});
const ev = (kind: StoredEvent['kind'], t: number, extra: Partial<StoredEvent> = {}): StoredEvent => ({ t: new Date(Date.UTC(2026, 10, 29, 10, 0, t)).toISOString(), kind, ...extra });

describe('sha256', () => {
  it('matches node:crypto for every length around the block size, in one piece and in odd chunks', async () => {
    for (const n of [0, 1, 3, 55, 56, 57, 63, 64, 65, 119, 120, 128, 1000, 70001]) {
      const b = new Uint8Array(n).map((_, i) => (i * 31 + 7) & 255);
      expect(sha256HexSync(b)).toBe(node(b));
      expect(await sha256Hex(b)).toBe(node(b));
      const s = new Sha256Stream();
      for (let o = 0; o < n; o += 37) s.update(b.subarray(o, Math.min(n, o + 37)));
      expect(s.hex()).toBe(node(b));
    }
    expect(await sha256Hex('héllo')).toBe(node('héllo'));
  });
  it('hashes a Blob in chunks', async () => {
    const b = new Uint8Array(300000).map((_, i) => (i * 13) & 255);
    const seen: number[] = [];
    expect(await sha256Blob(new Blob([b]), { chunk: 4096, onProgress: (f) => seen.push(f) })).toBe(node(b));
    expect(seen.length).toBeGreaterThan(0);
    expect(seen[seen.length - 1]).toBeCloseTo(1, 5);
  });
});

describe('hash chain', () => {
  const events = [ev('model.load', 0, { data: { file: 'a.ifc' } }), ev('classify.run', 1, { data: { n: 3 } }), ev('review.confirm', 2, { target: { gid: 'G1' } }), ev('review.commit', 3, { data: { commitId: 'c1' } }), ev('save.ifc', 4)];

  it('writes a header and chained events, and verifies', async () => {
    const w = await writeLedger(header(), events);
    const lines = w.text.trimEnd().split('\n');
    expect(lines.length).toBe(6);
    expect(w.count).toBe(5);
    const first = JSON.parse(lines[1]!);
    expect(first.seq).toBe(1);
    expect(first.prev).toBe(node(lines[0]!));
    expect(JSON.parse(lines[2]!).prev).toBe(node(lines[1]!));
    expect(w.head).toBe(node(lines[5]!));
    const v = await verifyLedger(w.text, { events: 5, head: w.head });
    expect(v.ok).toBe(true);
    expect(v.events).toBe(5);
  });

  it('finds an edited line and names the line after it', async () => {
    const lines = (await writeLedger(header(), events)).text.trimEnd().split('\n');
    lines[3] = lines[3]!.replace('G1', 'G2'); // line 4 of the file (event 3)
    const v = await verifyLedger(`${lines.join('\n')}\n`);
    expect(v.ok).toBe(false);
    expect(v.badLine).toBe(5);
    expect(v.problem).toMatch(/line 4/);
  });
  it('finds a removed line', async () => {
    const lines = (await writeLedger(header(), events)).text.trimEnd().split('\n');
    lines.splice(3, 1);
    const v = await verifyLedger(`${lines.join('\n')}\n`);
    expect(v.ok).toBe(false);
    expect(v.badLine).toBe(4);
  });
  it('finds an inserted line and a changed header', async () => {
    const w = (await writeLedger(header(), events)).text.trimEnd().split('\n');
    const ins = [...w];
    ins.splice(2, 0, ins[2]!);
    expect((await verifyLedger(`${ins.join('\n')}\n`)).badLine).toBe(4);
    const h = [...w];
    h[0] = h[0]!.replace('2026-11-29T10:00:00Z', '2026-11-29T11:00:00Z');
    const v = await verifyLedger(`${h.join('\n')}\n`);
    expect(v.ok).toBe(false);
    expect(v.badLine).toBe(2);
  });
  it('finds a cut at the end only with the count or head of the manifest', async () => {
    const w = await writeLedger(header(), events);
    const lines = w.text.trimEnd().split('\n');
    const cut = `${lines.slice(0, 4).join('\n')}\n`;
    expect((await verifyLedger(cut)).ok).toBe(true);
    const v = await verifyLedger(cut, { events: 5 });
    expect(v.ok).toBe(false);
    expect(v.problem).toMatch(/cut/);
    expect((await verifyLedger(cut, { head: w.head })).ok).toBe(false);
  });
  it('reports a line that is not JSON and an empty file', async () => {
    const lines = (await writeLedger(header(), events)).text.trimEnd().split('\n');
    lines[2] = '{not json';
    const v = await verifyLedger(`${lines.join('\n')}\n`);
    expect(v.badLine).toBe(3);
    expect((await verifyLedger('')).ok).toBe(false);
    expect((await verifyLedger('{"schema":"other/1"}\n')).badLine).toBe(1);
  });
  it('writes a classification-only export with its own chain and says what was left out', async () => {
    const w = await writeLedger(header(), [...events, ev('settings.change', 5, { data: { path: 'x' } })], { filter: 'classification' });
    const r = readLedger(w.text);
    expect(r.header?.filter).toEqual({ kind: 'classification', dropped: 2 });
    expect(r.events.map((e) => e.kind)).toEqual(['model.load', 'classify.run', 'review.confirm', 'review.commit']);
    expect((await verifyLedger(w.text)).ok).toBe(true);
    expect(selectEvents(events, { from: ev('x' as never, 2).t }).kept.length).toBe(3);
  });
});

describe('recorder, cap and store', () => {
  it('thins out the oldest settings events first and never drops decisions or runs', () => {
    const list: Array<{ kind: string; n: number }> = [];
    for (let i = 0; i < 10; i++) list.push({ kind: i % 3 === 0 ? 'review.confirm' : 'settings.change', n: i });
    const out = capEvents(list, 7);
    expect(out.length).toBe(7);
    expect(out.filter((e) => e.kind === 'review.confirm').length).toBe(4);
    expect(out.filter((e) => e.kind === 'settings.change').map((e) => e.n)).toEqual([5, 7, 8]);
    const keep = capEvents(Array.from({ length: 5 }, (_, i) => ({ kind: 'classify.run', n: i })), 2);
    expect(keep.length).toBe(5);
  });
  it('keeps the model set id the same for the same hashes in any order', () => {
    expect(modelSetIdOf([{ sha256: 'b' }, { sha256: 'a' }])).toBe(modelSetIdOf([{ sha256: 'a' }, { sha256: 'b' }]));
    expect(modelSetIdOf([{ sha256: 'a' }])).not.toBe(modelSetIdOf([{ sha256: 'a' }, { sha256: 'b' }]));
  });
  it('records, stores per model set and takes the session up again', async () => {
    const storage = new MemoryLedgerStorage();
    const files = [{ file: 'a.ifc', sha256: 'a'.repeat(64), bytes: 1, schema: 'IFC4', elements: 2 }];
    const a = new Ledger({ storage, settings: () => ({ params: { x: 1 }, classify: {} }) });
    await a.begin(files);
    a.record({ kind: 'model.load', data: { file: 'a.ifc' } });
    a.record({ kind: 'review.confirm', target: { gid: 'G' } });
    await a.flush();
    expect(storage.docs.size).toBe(1);
    const b = new Ledger({ storage });
    await b.begin(files);
    expect(b.size).toBe(2);
    expect(b.header().settings.params).toEqual({ x: 1 });
    const c = new Ledger({ storage });
    await c.begin([{ ...files[0]!, sha256: 'c'.repeat(64) }]);
    expect(c.size).toBe(0);
  });
});

describe('privacy', () => {
  it('drops key-like fields, pictures, data URLs and (without opt-in) people, and cuts URL credentials', () => {
    const r = scrub({
      provider: 'jev', apiKey: 'sk-1', nested: { hfToken: 't', password: 'p', ok: 1 }, snapshot: 'x', image: 'y', thumbnails: [1],
      pic: 'data:image/png;base64,AAAA', author: 'Rosalind', reviewer: 'R', endpoint: 'https://user:pw@host.example/v1/x?key=1#f', note: 'fine',
    });
    expect(r).toEqual({ provider: 'jev', nested: { ok: 1 }, endpoint: 'https://host.example/v1/x', note: 'fine' });
    expect(scrub({ author: 'Rosalind' }, { includeReviewers: true })).toEqual({ author: 'Rosalind' });
  });
  it('finds problems in a written ledger text', async () => {
    const bad = await writeLedger(header(), [ev('review.commit', 1, { data: { apiKey: 'x', pic: 'data:image/png;base64,AA', author: 'R' } })]);
    const p = privacyProblems(bad.text);
    expect(p.some((x) => /key-like/.test(x))).toBe(true);
    expect(p.some((x) => /data URL/.test(x))).toBe(true);
    expect(p.some((x) => /person/.test(x))).toBe(true);
    expect(privacyProblems(bad.text, { includeReviewers: true }).some((x) => /person/.test(x))).toBe(false);
    expect(privacyProblems((await writeLedger(header(), [ev('review.commit', 1, { data: { commitId: 'c' } })])).text)).toEqual([]);
  });
  it('the recorder scrubs what it is given', () => {
    const l = new Ledger();
    const e = l.record({ kind: 'settings.change', data: { path: 'p', after: 'data:text/plain,hi', apiKey: 'k' } });
    expect(e.data).toEqual({ path: 'p' });
  });
});

describe('signature string', () => {
  it('round-trips, including a storey name with the separators', () => {
    const s = { v: 1, a: 'aaaa1111bbbb2222', p: 'cccc', st: { name: 'Level | 1 @ x %', elevation: 3.5 }, g: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11] };
    expect(decodeSig(encodeSig(s))).toEqual(s);
    expect(decodeSig(encodeSig({ v: 1, a: 'x', p: null, st: null }))).toEqual({ v: 1, a: 'x', p: null, st: null });
    expect(decodeSig('')).toBeUndefined();
  });
});

describe('digests and rows', () => {
  const schema = defaultSchema();
  const disc = schema.disciplines.find((d) => d.subDisciplines.length > 0)!;
  const mk = (id: string, source: ClassifyResult['source'] = 'rules'): ClassifyResult => ({
    id, discipline: { code: disc.code, label: disc.label, confidence: 0.8123456789, probabilities: { [disc.code]: 0.8123456789 } },
    subDiscipline: { code: disc.subDisciplines[0]!.code, label: disc.subDisciplines[0]!.label, confidence: 0.7, probabilities: {} }, masterformat: null, buildingElement: 0.9, source, needsReview: true, rationale: 'because',
  });
  it('rows keep the numbers and the codes', () => {
    const r = mk('G1');
    const back = unpackResult(packResult(r), schema);
    expect(back.discipline.confidence).toBe(0.8123456789);
    expect(back.subDiscipline?.code).toBe(r.subDiscipline?.code);
    expect(back.needsReview).toBe(true);
    expect(back.rationale).toBe('because');
    expect(back.buildingElement).toBe(0.9);
    expect(() => unpackResult(['G', 'NOPE', 1, '', 0, '', 0, 1, 'rules', 0, 0, '', '', ''], schema)).toThrow(/not in the schema/);
  });
  it('rows keep the division section of a rules result', () => {
    const div = schema.masterformat.divisions[0]!;
    const r = { ...mk('G2'), masterformat: { division: div.division, title: div.title, confidence: 0.6, probabilities: {}, section: '03 30 00' } };
    expect(unpackResult(packResult(r), schema).masterformat).toMatchObject({ division: div.division, confidence: 0.6, section: '03 30 00' });
  });
  it('digests do not depend on order, and change with a code or a source', () => {
    expect(resultsDigest([mk('A'), mk('B')])).toBe(resultsDigest([mk('B'), mk('A')]));
    expect(resultsDigest([mk('A')])).not.toBe(resultsDigest([mk('A', 'model')]));
    expect(decisionDigest([mk('A', 'confirmed')], [])).toBe(decisionDigest([mk('A', 'confirmed')], []));
    expect(decisionDigest([mk('A', 'confirmed')], [])).not.toBe(decisionDigest([mk('A', 'corrected')], []));
    expect(decisionDigest([], [{ globalId: 'A', facet: 'Trade', code: 'X', source: 'human' }])).not.toBe(decisionDigest([], []));
  });
});

// ---------------------------------------------------------------- replay engine

class FakeHost implements ReplayHost {
  log: string[] = [];
  pendingN = 0;
  commits = 0;
  gone = new Set<string>();
  changed = new Set<string>();
  decisions = new Map<string, string>();
  staged: string[] = [];
  constructor(public open: Array<{ name: string; sha256: string }>) {}
  files() { return this.open; }
  hasElement(gid: string) { return !this.gone.has(gid); }
  async checkSignature(gid: string) { return this.gone.has(gid) ? 'gone' as const : this.changed.has(gid) ? 'changed' as const : 'ok' as const; }
  async applySettings() { this.log.push('settings'); return []; }
  async applySettingChange(path: string) { this.log.push(`set:${path}`); return null; }
  async adoptRun(rows: readonly unknown[]) { this.log.push(`run:${rows.length}`); return { taken: rows.length, problems: [] }; }
  async adoptFacets(rows: readonly unknown[]) { this.log.push(`facets:${rows.length}`); return rows.length; }
  async propose(d: { gid: string; after: Record<string, unknown> }) { this.staged.push(`${d.gid}=${String(d.after['discipline'])}`); this.pendingN++; return null; }
  async commit() { this.commits++; for (const s of this.staged) { const [g, c] = s.split('='); this.decisions.set(g!, c!); } this.staged = []; this.pendingN = 0; return { id: `n${this.commits}` }; }
  async revert(id: string) { this.log.push(`revert:${id}`); return null; }
  async cleanupApply() { return { digest: 'd', elements: 1 }; }
  async cleanupRevert() { return null; }
  digest() { return [...this.decisions].sort().map(([g, c]) => `${g}:${c}`).join(',') || 'none'; }
}

const FILE_A = 'a'.repeat(64);
const dec = (gid: string, code: string, t: number, file = FILE_A): StoredEvent => ev('review.correct', t, { target: { gid, file }, data: { action: 'correct', before: { discipline: 'X' }, after: { discipline: code, subDiscipline: null, division: null } } });

async function ledgerText(host: FakeHost | null, events: StoredEvent[]): Promise<string> {
  return (await writeLedger(header(), events)).text;
}

describe('replay (re-apply)', () => {
  it('applies settings, a run, decisions and commits in order; the final digest matches the ledger', async () => {
    const recordedDigest = 'G1:ARC,G2:STR';
    const text = await ledgerText(null, [
      ev('model.load', 0), ev('settings.change', 1, { data: { path: 'display.edgeAlpha', before: 0.8, after: 0.5 } }), ev('classify.run', 2, { data: { results: [['G1'], ['G2']] } }),
      dec('G1', 'ARC', 3), dec('G2', 'STR', 4), ev('review.commit', 5, { data: { commitId: 'c1', digest: recordedDigest } }), ev('facets.run', 6, { data: { results: [['G1', {}]] } }), ev('facets.run', 6, { data: { resultsStored: false } }), ev('view.save', 7),
    ]);
    const host = new FakeHost([{ name: 'a.ifc', sha256: FILE_A }]);
    const r = await replayLedger(text, host);
    expect(r.ok).toBe(true);
    expect(host.log).toEqual(['settings', 'set:display.edgeAlpha', 'run:2', 'facets:1']);
    expect(r.applied).toBe(6);
    expect(r.noted).toBe(1);
    expect(r.commits).toBe(1);
    expect(r.skipped.map((s) => s.reason).sort()).toEqual(['facet results of the run were not stored (too many elements)', 'recorded for the audit, not re-applied yet']);
    expect(r.digest).toMatchObject({ final: recordedDigest, recorded: recordedDigest, match: true, source: 'review.commit' });
  });

  it('refuses a ledger that does not verify, naming the line, and a re-derive request without models', async () => {
    const lines = (await ledgerText(null, [ev('model.load', 0), dec('G1', 'ARC', 1)])).trimEnd().split('\n');
    lines[1] = lines[1]!.replace('model.load', 'model.add');
    const r = await replayLedger(`${lines.join('\n')}\n`, new FakeHost([{ name: 'a.ifc', sha256: FILE_A }]));
    expect(r.ok).toBe(false);
    expect(r.refused).toMatch(/line 3/);
    const r2 = await replayLedger(await ledgerText(null, [ev('model.load', 0)]), new FakeHost([{ name: 'a.ifc', sha256: FILE_A }]), { mode: 'rederive' });
    expect(r2.refused).toMatch(/Re-derive needs the model files/);
  });

  it('offers a differing file as a revision, skips events on gone and changed elements, applies the rest', async () => {
    const text = await ledgerText(null, [dec('G1', 'ARC', 1), dec('G2', 'STR', 2), dec('G3', 'MEC', 3), ev('review.commit', 4, { data: { commitId: 'c1', digest: 'x' } })]);
    const host = new FakeHost([{ name: 'a.ifc', sha256: 'b'.repeat(64) }]);
    host.gone.add('G2');
    host.changed.add('G3');
    const refused = await replayLedger(text, host);
    expect(refused.ok).toBe(false);
    expect(refused.files[0]).toMatchObject({ status: 'revision', openFile: 'a.ifc' });
    const r = await replayLedger(text, host, { acceptRevisions: 'all' });
    expect(r.ok).toBe(true);
    expect([...host.decisions]).toEqual([['G1', 'ARC']]);
    expect(r.skippedList.map((s) => `${s.gid}:${s.reason}`)).toEqual(['G2:element gone', 'G3:element changed']);
    expect(r.digest.match).toBe(false);
  });

  it('skips events of a missing file and never commits an empty group', async () => {
    const text = await ledgerText(null, [dec('G1', 'ARC', 1), ev('review.commit', 2, { data: { commitId: 'c1' } })]);
    const r = await replayLedger(text, new FakeHost([]));
    expect(r.files[0]!.status).toBe('missing');
    expect(r.skipped.map((s) => s.reason)).toContain('file missing');
    expect(r.commits).toBe(0);
  });

  it('replays a revert through the commit it reverts', async () => {
    const text = await ledgerText(null, [
      dec('G1', 'ARC', 1), ev('review.commit', 2, { data: { commitId: 'c1' } }),
      ev('review.revert', 3, { target: { gid: 'G1', file: FILE_A }, data: { action: 'revert' } }), ev('review.commit', 4, { data: { commitId: 'c2', reverts: 'c1' } }),
    ]);
    const host = new FakeHost([{ name: 'a.ifc', sha256: FILE_A }]);
    const r = await replayLedger(text, host);
    expect(host.log).toContain('revert:n1');
    expect(r.commits).toBe(2);
    expect(r.applied).toBe(4);
  });

  it('checks files by hash, then by name, and nests a dotted path', () => {
    const set = [{ file: 'a.ifc', sha256: 'h1', bytes: 1, schema: '', elements: 1 }, { file: 'b.ifc', sha256: 'h2', bytes: 1, schema: '', elements: 1 }, { file: 'c.ifc', sha256: 'h3', bytes: 1, schema: '', elements: 1 }];
    expect(checkFiles(set, [{ name: 'renamed.ifc', sha256: 'h1' }, { name: 'B.IFC', sha256: 'zz' }]).map((f) => f.status)).toEqual(['same', 'revision', 'missing']);
    // a revision under a new name: the same stem, or the one file left over on each side
    expect(checkFiles([set[0]!], [{ name: 'a v2.ifc', sha256: 'q' }], sameStem).map((f) => `${f.status}:${f.openFile}`)).toEqual(['revision:a v2.ifc']);
    expect(checkFiles([set[0]!], [{ name: 'fzk-v2.ifc', sha256: 'q' }]).map((f) => f.status)).toEqual(['revision']);
    expect(checkFiles([set[0]!, set[1]!], [{ name: 'x.ifc', sha256: 'q' }]).map((f) => f.status)).toEqual(['missing', 'missing']);
    expect(nest('a.b.c', 3)).toEqual({ a: { b: { c: 3 } } });
  });
});

describe('privacy: allowed key-like paths', () => {
  it('lets a config section declare a key-like field (the keymap) and still flags it elsewhere', () => {
    const line = JSON.stringify({ config: { viewer: { keymap: { 'view.frame': ['f'] } } }, data: { apiKey: 'x' } });
    expect(privacyProblems(line, { allowPaths: ['config.viewer.keymap'] })).toEqual(['line 1: key-like field data.apiKey']);
    expect(privacyProblems(line)).toContain('line 1: key-like field config.viewer.keymap');
  });
});
