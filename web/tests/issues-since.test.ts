// "What is new since the last pack": the baseline file (issues-state.json), the comparison of a page with it, the marks on the pages and the
// command line end to end (AC20-FZK-Haus with the sample RFI list, edited between two runs).
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { SINCE_SCRIPT } from '../src/issues/overheadSincePage';
import { STATE_FORMAT, buildState, compare, hash16, issueKey, parseState, stateText, totals } from '../src/issues/overheadSince';
import type { IssuesState, PageEntry } from '../src/issues/overheadSince';
import { modelIfc } from './ifcsave-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 300000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-since-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));

const entry = (key: string, n: number, over: Partial<PageEntry> = {}): PageEntry => ({ key, n, guid: `g-${key}`, title: `Title ${key}`, type: 'RFI', status: 'Open', hash: hash16(key), ...over });
const baseOf = (pages: Array<{ file: string; entries: PageEntry[] }>, made = '2026-12-01T08:00:00.000Z'): IssuesState => buildState(pages, 'Model.ifc', new Date(made));

describe('the key and the hash', () => {
  it('key is source:externalId lower-cased, else guid:', () => {
    expect(issueKey({ guid: 'ABC-1', field: { source: ' RFI-Log ', externalId: ' Rfi-001 ' } } as never)).toBe('rfi-log:rfi-001');
    expect(issueKey({ guid: 'ABC-1' } as never)).toBe('guid:abc-1');
    expect(issueKey({ guid: 'ABC-1', field: { source: 'x' } } as never)).toBe('guid:abc-1');
  });
  it('hash16 is 16 hex characters and stable', () => {
    expect(hash16('a')).toMatch(/^[0-9a-f]{16}$/);
    expect(hash16('a')).toBe(hash16('a'));
    expect(hash16('a')).not.toBe(hash16('b'));
    expect(hash16('')).toMatch(/^[0-9a-f]{16}$/);
  });
});

describe('compare', () => {
  const p1 = [entry('s:1', 1), entry('s:2', 2), entry('s:3', 3)];
  const base = baseOf([{ file: 'a.html', entries: p1 }, { file: 'b.html', entries: [entry('s:3', 3), entry('s:4', 4)] }]);
  const listed = new Set(['s:1', 's:2', 's:3', 's:4']);

  it('new, changed (with the old status) and unchanged', () => {
    const now = [entry('s:1', 11), entry('s:2', 12, { hash: 'ffffffffffffffff', status: 'Closed' }), entry('s:9', 19)];
    const c = compare(base, now, 'a.html', listed);
    expect(c.marks).toEqual({ 12: 'changed', 19: 'new' });
    expect(c.was).toEqual({ 12: 'Open' });
    expect(c.counts).toEqual({ new: 1, changed: 1, gone: 1 });
    expect(c.gone).toEqual([{ key: 's:3', n: 3, title: 'Title s:3', status: 'Open' }]);
    expect(c.date).toBe('2026-12-01');
  });
  it('a change that is not the status has no "was"', () => {
    const c = compare(base, [entry('s:1', 1, { hash: 'ffffffffffffffff', title: 'Other' }), entry('s:2', 2), entry('s:3', 3)], 'a.html', listed);
    expect(c.marks).toEqual({ 1: 'changed' });
    expect(c.was).toEqual({});
  });
  it('gone is per page file: an issue only on page b is not gone from page a', () => {
    const c = compare(base, p1, 'a.html', listed);
    expect(c.counts.gone).toBe(0);
    const b = compare(base, [entry('s:3', 3)], 'b.html', listed);
    expect(b.gone.map((g) => g.n)).toEqual([4]);
  });
  it('a page the baseline does not know: gone is what is in no list now', () => {
    const c = compare(base, [entry('s:1', 1)], 'other.html', new Set(['s:1', 's:2', 's:3']));
    expect(c.gone.map((g) => g.n)).toEqual([4]);
  });
  it('totals count each issue once', () => {
    const pa = { entries: [entry('s:3', 3, { hash: 'ffffffffffffffff' })], since: compare(base, [entry('s:3', 3, { hash: 'ffffffffffffffff' })], 'a.html', listed) };
    const pb = { entries: [entry('s:3', 3, { hash: 'ffffffffffffffff' }), entry('s:7', 7)], since: compare(base, [entry('s:3', 3, { hash: 'ffffffffffffffff' }), entry('s:7', 7)], 'b.html', listed) };
    expect(totals(base, [pa, pb])).toEqual({ date: '2026-12-01', new: 1, changed: 1, gone: 3 });
  });
  it('the key survives a re-import with other guids: it is the key that matches', () => {
    const before = [entry(issueKey({ guid: 'old-1', field: { source: 'rfi', externalId: 'R-1' } } as never), 1, { guid: 'old-1' })];
    const b = baseOf([{ file: 'a.html', entries: before }]);
    const after = [entry(issueKey({ guid: 'new-9', field: { source: 'rfi', externalId: 'R-1' } } as never), 1, { guid: 'new-9' })];
    const c = compare(b, after, 'a.html', new Set(['rfi:r-1']));
    expect(c.counts).toEqual({ new: 0, changed: 0, gone: 0 });
  });
  it('guid fallback matches only the same guid', () => {
    const b = baseOf([{ file: 'a.html', entries: [entry('guid:aaa', 1)] }]);
    expect(compare(b, [entry('guid:bbb', 1)], 'a.html', new Set(['guid:bbb'])).counts).toEqual({ new: 1, changed: 0, gone: 1 });
  });
});

describe('the state file', () => {
  it('is sorted by key, lists the files, and differs between runs only in made', () => {
    const pages = [{ file: 'b.html', entries: [entry('s:2', 2), entry('s:1', 1)] }, { file: 'a.html', entries: [entry('s:1', 1)] }];
    const a = baseOf(pages, '2026-12-01T08:00:00.000Z');
    const b = baseOf(pages, '2026-12-08T08:00:00.000Z');
    expect(a.issues.map((i) => i.key)).toEqual(['s:1', 's:2']);
    expect(a.issues[0]!.files).toEqual(['a.html', 'b.html']);
    expect(stateText(a).replace(/"made": "[^"]+"/, '')).toBe(stateText(b).replace(/"made": "[^"]+"/, ''));
    expect(parseState(stateText(a))).toEqual(a);
  });
  it('refuses another format with a plain sentence', () => {
    expect(() => parseState('{"format":"xray-issue-import/2","issues":[]}')).toThrow(/not an issues-state\.json/);
    expect(() => parseState('nope')).toThrow(/not an issues-state\.json/);
    expect(() => parseState(JSON.stringify({ format: STATE_FORMAT, issues: [{ title: 'x' }] }))).toThrow(/without a key/);
  });
});

// ------------------------------------------------------------------ the command line

const model = modelIfc('AC20-FZK-Haus.ifc');
const rfi = join(__dirname, '../public/samples/fzk-rfi.json');
async function cli(argv: string[]): Promise<{ code: number; out: string; err: string; json: any }> {
  let out = '';
  let err = '';
  const code = (await run(argv, { out: (s: string) => (out += `${s}\n`), err: (s: string) => (err += `${s}\n`) })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, out, err, json };
}
const rows = (html: string): number => (html.match(/<tr id="xo-r/g) ?? []).length;
const jobs = join(dir, 'jobs.json');
writeFileSync(jobs, JSON.stringify({ defaults: { format: 'html', props: ['Question to'] }, jobs: [{ name: 'all' }, { name: 'by-level', splitBy: 'level', format: 'svg' }] }));

describe('xray batch --since (AC20-FZK-Haus, sample RFI list)', () => {
  const first = join(dir, 'week1');
  const second = join(dir, 'week2');
  const third = join(dir, 'week3');
  const list2 = join(dir, 'rfi2.json');

  it('writes issues-state.json, stable across two runs, with no private text', async () => {
    const r = await cli(['batch', jobs, '--issues', rfi, '--out', `${first}/`, model]);
    expect(r.code).toBe(0);
    expect(r.json.value.since).toBeUndefined();
    const text = readFileSync(join(first, 'issues-state.json'), 'utf8');
    const st = JSON.parse(text);
    expect(st.format).toBe('xray-issues-state/1');
    expect(st.model).toContain('AC20-FZK-Haus');
    expect(st.issues.map((i: { key: string }) => i.key)).toEqual(['fzk-rfi:rfi-001', 'fzk-rfi:rfi-002', 'fzk-rfi:rfi-003', 'fzk-rfi:rfi-004']);
    expect(Object.keys(st.issues[0]).filter((k) => k !== 'alt').sort()).toEqual(['files', 'hash', 'key', 'n', 'status', 'title', 'type']);
    expect(st.issues[0].hash).toMatch(/^[0-9a-f]{16}$/);
    // privacy: the private property and the person property are not in the file
    for (const secret of ['Ask the client', 'Fire engineer', 'Architect', 'Electrician', '09 21 16', 'docs.example.com', 'Raised punch']) expect(text).not.toContain(secret);
    const again = await cli(['batch', jobs, '--issues', rfi, '--out', `${join(dir, 'week1b')}/`, model]);
    expect(again.code).toBe(0);
    const t2 = readFileSync(join(dir, 'week1b', 'issues-state.json'), 'utf8');
    expect(t2.replace(/"made": "[^"]+"/, '')).toBe(text.replace(/"made": "[^"]+"/, ''));
    // without since the pages carry nothing of it
    const html = readFileSync(join(first, (r.json.value.files as Array<{ file: string }>)[0]!.file), 'utf8');
    expect(html).not.toMatch(/Since |xo-rg|xo-newonly|data-sn|New and changed|No longer listed/);
    expect(readFileSync(join(first, 'index.html'), 'utf8')).not.toMatch(/Since|Changed|compared with/);
  });

  it('pages without since are the same as before the feature (no marks, no column)', async () => {
    const r = await cli(['run', 'issues.overhead', '--param', 'format=html', '--issues', rfi, '--out', join(dir, 'plain.html'), model]);
    expect(r.code).toBe(0);
    const html = readFileSync(join(dir, 'plain.html'), 'utf8');
    expect(html).not.toMatch(/xo-rg|data-sn|Since|xo-newonly/);
    expect(html).not.toContain('<th scope="col"><button type="button">Since');
    const svg = await cli(['run', 'issues.overhead', '--issues', rfi, '--out', join(dir, 'plain.svg'), model]);
    expect(svg.code).toBe(0);
    expect(readFileSync(join(dir, 'plain.svg'), 'utf8')).not.toMatch(/xo-rg|Since/);
  });

  it('marks new and changed issues, lists the gone one, counts them in the index and the result', async () => {
    const d = JSON.parse(readFileSync(rfi, 'utf8'));
    d.issues = d.issues.filter((i: { externalId: string }) => i.externalId !== 'RFI-003');
    d.issues.find((i: { externalId: string }) => i.externalId === 'RFI-002').status = 'Closed';
    d.issues.push({ externalId: 'RFI-005', title: 'Handrail height', type: 'RFI', status: 'Open', priority: 'High', x: 3.2, y: 2.1, z: 1.0 });
    writeFileSync(list2, JSON.stringify(d));
    const r = await cli(['batch', jobs, '--issues', list2, '--since', first, '--out', `${second}/`, model]);
    expect(r.code).toBe(0);
    expect(r.json.value.since).toMatchObject({ new: 1, changed: 1, gone: 1 });
    expect(r.json.summary).toMatch(/since \d{4}-\d{2}-\d{2}: 1 new, 1 changed, 1 no longer listed/);
    const all = (r.json.value.files as Array<{ file: string; since?: { new: number; changed: number; gone: number } }>)[0]!;
    expect(all.since).toEqual({ new: 1, changed: 1, gone: 1 });
    const html = readFileSync(join(second, all.file), 'utf8');
    expect(html).toMatch(/Since \d{4}-\d{2}-\d{2}: 1 new · 1 changed · 1 no longer listed/);
    expect((html.match(/data-sn="n"/g) ?? []).length).toBe(2); // the pin and the row
    expect((html.match(/data-sn="c"/g) ?? []).length).toBe(2);
    expect(html).toContain('<button type="button">Since</button>');
    expect(html).toContain('Changed (was Open)');
    expect(html).toContain('>New<');
    expect(html).toContain('id="xo-newonly"');
    expect(html).toMatch(/<ul class="xo-gone" id="xo-gone"><li>#\d+ Slab-033 opening \(last status Open\)<\/li><\/ul>/);
    expect(html).toContain('stroke-dasharray:3.5 2.5');
    expect(html).toContain('New (solid ring)');
    expect(html).toContain('Changed (dashed ring)');
    expect(html).not.toMatch(/https?:\/\/(?!www\.w3\.org|docs\.example|rfi\.example|www\.google)/);
    const index = readFileSync(join(second, 'index.html'), 'utf8');
    expect(index).toContain('<th class="n">New</th><th class="n">Changed</th><th class="n">Gone</th>');
    expect(index).toContain('compared with the pack of');
    // the second pack is itself a baseline: nothing changed against it
    const same = await cli(['batch', jobs, '--issues', list2, '--since', join(second, 'issues-state.json'), '--out', `${third}/`, model]);
    expect(same.code).toBe(0);
    expect(same.json.value.since).toMatchObject({ new: 0, changed: 0, gone: 0 });
    expect(readFileSync(join(third, all.file), 'utf8')).not.toContain('class="xo-gone"');
  });

  it('a description or due date edit is a change on a page with the panel, not on the SVG without one; a re-import alone is no change', async () => {
    const same = await cli(['batch', jobs, '--issues', rfi, '--since', first, '--out', `${join(dir, 'same')}/`, model]);
    expect(same.code).toBe(0);
    expect(same.json.value.since).toMatchObject({ new: 0, changed: 0, gone: 0 });
    const d = JSON.parse(readFileSync(rfi, 'utf8'));
    const it1 = d.issues.find((i: { externalId: string }) => i.externalId === 'RFI-001');
    it1.description = `${it1.description ?? ''} Updated after site visit.`;
    it1.due = '2027-02-01';
    const list3 = join(dir, 'rfi-desc.json');
    writeFileSync(list3, JSON.stringify(d));
    const r = await cli(['batch', jobs, '--issues', list3, '--since', first, '--out', `${join(dir, 'desc')}/`, model]);
    expect(r.code).toBe(0);
    const files = r.json.value.files as Array<{ file: string; since?: { changed: number } }>;
    expect(files.find((f) => f.file.endsWith('.html'))!.since!.changed).toBe(1);
    for (const f of files.filter((x) => x.file.endsWith('.svg'))) expect(f.since!.changed).toBe(0);
  });

  it('changedOnly keeps the new and changed issues; the state still lists all', async () => {
    const out = join(dir, 'changed');
    const r = await cli(['batch', jobs, '--issues', list2, '--since', join(first, 'issues-state.json'), '--changed-only', '--out', `${out}/`, model]);
    expect(r.code).toBe(0);
    const all = (r.json.value.files as Array<{ file: string; issues: number }>)[0]!;
    expect(all.issues).toBe(2);
    const html = readFileSync(join(out, all.file), 'utf8');
    expect(rows(html)).toBe(2);
    expect(html).toContain('No longer listed (1)');
    const st = JSON.parse(readFileSync(join(out, 'issues-state.json'), 'utf8'));
    expect(st.issues.length).toBe(4);
  });

  it('a single issues.overhead page compares too, and the GPS page marks its pins', async () => {
    const r = await cli(['run', 'issues.overhead', '--param', 'format=html', '--param', 'props=Question to', '--issues', list2, '--since', join(first, 'issues-state.json'), '--out', join(dir, 'one.html'), model]);
    expect(r.code).toBe(0);
    expect(r.json.value.since).toMatchObject({ new: 1, changed: 1, gone: 1 });
    const html = readFileSync(join(dir, 'one.html'), 'utf8');
    expect(html).toContain('Handrail height');
    expect(rows(html)).toBe(r.json.value.issues);
    const svg = await cli(['run', 'issues.overhead', '--issues', list2, '--since', first, '--out', join(dir, 'one.svg'), model]);
    expect(svg.code).toBe(0);
    const s = readFileSync(join(dir, 'one.svg'), 'utf8');
    // a page of another kind (no property column, no links) shows other things than the first pack's page did, so more issues read as changed
    expect(s).toMatch(/Since \d{4}-\d{2}-\d{2}: 1 new · \d+ changed · 1 no longer listed/);
    expect(s).toContain('xo-rg');
  });

  it('the GPS page has the marks, the checkbox, the legend and the list; nothing external', async () => {
    const r = await cli(['run', 'issues.overhead', '--param', 'format=html', '--param', 'gps=true', '--issues', list2, '--since', first, '--out', join(dir, 'gps.html'), model]);
    expect(r.code).toBe(0);
    const html = readFileSync(join(dir, 'gps.html'), 'utf8');
    expect(html).toMatch(/Since \d{4}-\d{2}-\d{2}: 1 new · \d+ changed · 1 no longer listed/);
    expect(html).toContain('id="xo-newonly"');
    expect(html).toContain('New (solid ring)');
    expect(html).toContain('class="xo-rg"');
    expect(html).toContain('No longer listed (1)');
    expect(html).not.toMatch(/<link|<script[^>]*src|<img|<iframe/i);
  });

  it('the checkbox script toggles a class on the body', () => {
    let on: (() => void) | undefined;
    const cls = new Set<string>();
    const box = { checked: false, addEventListener: (_: string, f: () => void) => { on = f; } };
    const doc = { getElementById: (id: string) => (id === 'xo-newonly' ? box : null), body: { classList: { toggle: (c: string, v: boolean) => { if (v) cls.add(c); else cls.delete(c); } } } };
    new Function('document', SINCE_SCRIPT)(doc);
    box.checked = true; on!();
    expect([...cls]).toEqual(['xo-new']);
    box.checked = false; on!();
    expect([...cls]).toEqual([]);
  });

  it('refusals: another format, a missing file, changedOnly without since', async () => {
    const a = await cli(['batch', jobs, '--issues', rfi, '--since', rfi, '--out', `${dir}/x/`, model]);
    expect(a.code).toBe(1);
    expect(a.err).toContain('not an issues-state.json');
    const b = await cli(['batch', jobs, '--issues', rfi, '--since', join(dir, 'missing.json'), '--out', `${dir}/x/`, model]);
    expect(b.code).toBe(1);
    const c = await cli(['batch', jobs, '--issues', rfi, '--changed-only', '--out', `${dir}/x/`, model]);
    expect(c.code).toBe(1);
    expect(c.err).toContain('changedOnly: needs since');
    const d = await cli(['run', 'issues.overhead', '--issues', rfi, '--changed-only', '--out', join(dir, 'd.svg'), model]);
    expect(d.code).toBe(1);
    expect(existsSync(join(dir, 'x', 'issues-state.json'))).toBe(false);
  });
});
