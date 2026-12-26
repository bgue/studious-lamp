// Status sync back: the buttons of a field page (`updates`), the updates file xray-issue-updates/2 (validation, merge, tables per source
// system), `issues.importUpdates` from the command line and the plan of the viewer's apply. A browser (Playwright) marks a page and reads the file.
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { buildOverhead, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml } from '../src/issues/overheadSvg';
import { UPDATE_LIMITS, csvCell, mergeUpdates, parseStatusMap, parseUpdates, tablesOf } from '../src/issues/updates';
import type { UpdateEntry, UpdatesDoc } from '../src/issues/updates';
import { confirmText, planUpdates, writeUpdateSet } from '../src/issues/updatesApply';
import { georefFromSite } from '../src/map/geo';
import { exportParamsOf } from '../src/issues/overheadExportParams';
import { validateValue } from '../src/issues/importValidate';
import { coerceParams } from '../src/ops/cliArgs';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import { topic } from './field-helpers-a';
import { FZK_PATH } from './ledger-replay-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';
// @ts-expect-error plain .mjs without types
import { loadPlaywright } from '../tools/xray/render.mjs';

vi.setConfig({ testTimeout: 240000 });

const el = (id: number, ifcClass: string, b: [number, number, number, number, number, number]): ElementRecord =>
  ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass, name: `E${id}`, storey: null, color: [1, 1, 1, 1], bounds: b } as ElementRecord);
const sc = { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }], elements: [el(0, 'IfcSlab', [0, 0, -10, 20, 0.3, 0])], relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map() } as unknown as SceneModel;
const record = 'https://rfi.example.com/item/RFI-1';
const t1 = topic({ pinNumber: 1, title: 'Leaking seal', topicStatus: 'Open', assignedTo: 'Jane Planted', pin: { position: [4, 2, 0] } }, { source: 'RFI System', externalId: 'RFI-1', links: [{ url: record, kind: 'record', origin: 'import' }] });
const t2 = topic({ pinNumber: 2, title: 'Loose bolt', topicStatus: 'Open', pin: { position: [8, 2, 0] } });
const t3 = topic({ pinNumber: 3, title: 'Cracked sill', topicStatus: 'Open', pin: { position: [12, 2, 0] } }, { source: 'punch', externalId: '=1+1' });
const topics = [t1, t2, t3] as FieldTopic[];
const source: OverheadSource = { modelName: 'Plant.ifc', scene: sc, partition: null, box: null, issues: () => plainIssueSet(topics, sc), isPrivate: () => false, people: false, numberOf: (t) => t.pinNumber ?? 0 };
const data = (updates: boolean) => {
  const d = buildOverhead(source, { region: { kind: 'model' }, filter: true, grid: false, detail: true, payload: true, date: new Date('2026-12-22T10:00:00Z') });
  if (updates) d.updates = { id: 'abc', name: 'plant-issues' };
  return d;
};

const entry = (o: Partial<UpdateEntry> = {}): UpdateEntry => ({ key: 'rfi system:rfi-1', source: 'RFI System', externalId: 'RFI-1', guid: t1.guid, n: 1, status: 'done', at: '2026-12-22T11:00:00.000Z', ...o });
const bolt = (o: Partial<UpdateEntry> = {}): UpdateEntry => ({ key: `guid:${t2.guid.toLowerCase()}`, guid: t2.guid, n: 2, status: 'constrained', reason: 'material', at: '2026-12-22T11:05:00.000Z', ...o });
const doc = (updates: unknown[]): UpdatesDoc => ({ format: 'xray-issue-updates/2', page: { title: 'P', made: '2026-12-22T10:00:00.000Z', model: 'Plant.ifc', viewer: 64 }, made: '2026-12-22T12:00:00.000Z', updates: updates as UpdateEntry[] });
const problems = (d: unknown): string[] => { const r = parseUpdates(typeof d === 'string' ? d : JSON.stringify(d)); return r.ok ? [] : r.problems.map((p) => `${p.pointer}: ${p.problem}`); };

describe('the page', () => {
  it('without updates there is nothing of it; with it the buttons, the bar and no network', () => {
    const off = buildOverheadHtml(data(false));
    for (const w of ['xo-upd-data', 'id="xu-bar"', 'xu-save', 'xray-issue-updates', 'xo-upd:']) expect(off, w).not.toContain(w);
    const on = buildOverheadHtml(data(true));
    for (const w of ['xo-upd-data', 'id="xu-save"', 'xray-issue-updates/2', 'Constrained', "connect-src 'none'", "default-src 'none'"]) expect(on, w).toContain(w);
    expect(on).not.toContain('Jane Planted');
    expect(on).not.toMatch(/fetch\(|XMLHttpRequest|WebSocket|sendBeacon/);
  });
  it('the dialog asks for it only with a properties panel', () => {
    const c = { region: 'model', rect: null, filter: true, grid: true, units: false, cells: false, props: [], look: 'current' as never, gps: false, nearby: 25, nearPin: null, panes: 'plan' as const, panel: 'closed' as const, photos: false, progress: false, updates: true, area: false, areaCam: 'frame' as const, shots: false };
    const x = { captions: [], geo: false, render: false, plan: false, where: '', splitBy: '' };
    expect(exportParamsOf(c, x, 'html').params['updates']).toBe(true);
    const none = exportParamsOf({ ...c, panel: 'none' as never }, x, 'html');
    expect(none.params['updates']).toBeUndefined();
    expect(none.notes.join()).toMatch(/properties panel/);
  });
});

describe('the updates file', () => {
  const schema = JSON.parse(readFileSync(join(__dirname, '../public/schemas/xray-issue-updates-2.schema.json'), 'utf8'));
  it('a good one passes, the schema agrees', () => {
    const d = doc([entry({ note: 'two\nlines' }), bolt()]);
    expect(problems(d)).toEqual([]);
    const out: unknown[] = [];
    validateValue(d, schema, schema, '', out as never);
    expect(out).toEqual([]);
  });
  it('bad ones are refused with a JSON pointer, without the value', () => {
    expect(problems('nope{')).toEqual([': not JSON']);
    expect(problems({ format: 'other' })[0]).toMatch(/^\/format:/);
    expect(problems(doc([entry({ status: 'deleted' as never })]))).toEqual(['/updates/0/status: must be one of done, notdone, constrained, question']);
    expect(problems(doc([{ ...entry(), by: 'Jane' }]))).toEqual(['/updates/0/by: unknown key']);
    expect(problems(doc([entry({ note: 'x'.repeat(501) })]))).toEqual(['/updates/0/note: is longer than 500 characters']);
    expect(problems(doc([entry({ note: 'a\u0007' })]))[0]).toMatch(/note: has a control/);
    expect(problems(doc([entry({ at: 'yesterday' })]))[0]).toMatch(/^\/updates\/0\/at:/);
    expect(problems(doc([entry({ at: '2026-02-30T10:00:00Z' })]))[0]).toMatch(/^\/updates\/0\/at:/);
    expect(problems(doc([entry({ key: 'x:y' })]))[0]).toMatch(/^\/updates\/0\/key: does not match/);
    expect(problems(doc([entry(), entry()]))).toEqual(['/updates/1/key: the same issue is listed twice']);
    expect(problems(doc([null, 5]))).toEqual(['/updates/0: must be an object', '/updates/1: must be an object']);
    expect(problems('{"format":"xray-issue-updates/2","__proto__":{}}').join()).toMatch(/__proto__: unknown key/);
    expect(problems(doc([entry({ note: 'SECRET-VALUE'.repeat(60) })])).join()).not.toContain('SECRET');
  });
  it('constrained needs a reason from the list, and only constrained has one', () => {
    const { reason: _r, ...bare } = bolt();
    expect(problems(doc([bare]))[0]).toMatch(/^\/updates\/0\/reason: must be one of access, material/);
    expect(problems(doc([bolt({ reason: 'because' as never })]))[0]).toMatch(/reason: must be one of/);
    expect(problems(doc([entry({ reason: 'permit' })]))).toEqual(['/updates/0/reason: is only for constrained']);
  });
  it('a file of version 1 is read in the words of version 2; a reason in it is refused', () => {
    const { reason: _r, ...blocked } = bolt();
    const v1 = (u: unknown) => ({ format: 'xray-issue-updates/1', page: { title: 'P', made: '2026-12-22T10:00:00.000Z', model: 'Plant.ifc', release: 60 }, made: '2026-12-22T12:00:00.000Z', updates: [u] });
    const r = parseUpdates(JSON.stringify(v1({ ...blocked, status: 'blocked' })));
    expect(r.ok && [r.doc.format, r.doc.page.viewer, r.doc.updates[0]!.status, r.doc.updates[0]!.reason]).toEqual(['xray-issue-updates/2', 60, 'constrained', undefined]);
    expect(problems(v1({ ...blocked, status: 'constrained' }))).toEqual(['/updates/0/status: must be one of done, blocked, info']);
    expect(problems(v1({ ...blocked, status: 'blocked', reason: 'permit' }))).toEqual(['/updates/0/reason: unknown key']);
    expect(parseStatusMap('blocked:On hold')).toMatchObject({ constrained: 'On hold' });
  });
  it('too large and too many are refused', () => {
    expect(problems(`{"x":"${'a'.repeat(UPDATE_LIMITS.maxBytes)}"}`)).toEqual([': the file is larger than 5 MB']);
    expect(problems(doc(new Array(UPDATE_LIMITS.maxEntries + 1).fill(0)))).toEqual(['/updates: has more than 10000 entries']);
  });
});

describe('merge, tables per source and formula injection', () => {
  const a = doc([entry({ status: 'constrained', reason: 'material', at: '2026-12-22T11:00:00.000Z' }), bolt()]);
  const b = doc([entry({ status: 'done', at: '2026-12-22T11:04:00.000Z', note: '=HYPERLINK("x")' }), bolt({ at: '2026-12-22T11:30:00.000Z', note: 'later' })]);
  const m = mergeUpdates([{ name: 'a.json', doc: a }, { name: 'b.json', doc: b }]);
  it('the latest mark wins, different statuses are listed', () => {
    expect(m.entries.map((e) => [e.n, e.status, e.note])).toEqual([[1, 'done', '=HYPERLINK("x")'], [2, 'constrained', 'later']]);
    expect(m.conflicts).toEqual([{ issue: 'rfi system:rfi-1', chosen: 'done', close: true, marks: [{ file: 'a.json', status: 'constrained', at: '2026-12-22T11:00:00.000Z' }, { file: 'b.json', status: 'done', at: '2026-12-22T11:04:00.000Z' }] }]);
    // the order of the files does not decide
    expect(mergeUpdates([{ name: 'b.json', doc: b }, { name: 'a.json', doc: a }]).entries.find((e) => e.n === 1)!.status).toBe('done');
  });
  it('one table per source, mapped statuses, the record link of the matched issue, unknown keys', () => {
    const extra = entry({ key: 'punch:=1+1', source: 'punch', externalId: '=1+1', guid: t3.guid, n: 3, status: 'question' });
    const gone = entry({ key: '../evil:9', source: '../evil', externalId: '9', guid: 'nobody', n: 9 });
    const t = tablesOf([...m.entries, extra, gone], topics, parseStatusMap('done:Closed,constrained:On hold,question:Needs info'));
    expect(t.matched).toBe(3);
    expect(t.unknown).toEqual(['../evil:9']);
    expect(t.tables.map((x) => [x.source, x.file])).toEqual([[null, 'updates-unsourced'], ['../evil', 'updates-evil'], ['punch', 'updates-punch'], ['RFI System', 'updates-RFI-System']]);
    expect(t.tables[3]!.rows[0]).toMatchObject({ externalId: 'RFI-1', status: 'Closed', recordUrl: record, matched: true });
    expect(t.tables[0]!.rows[0]).toMatchObject({ externalId: '', status: 'On hold', guid: t2.guid });
    // without a list: the file's own source, no record link
    expect(tablesOf(m.entries, null, parseStatusMap(undefined)).tables[1]!.rows[0]).toMatchObject({ status: 'done', recordUrl: '', matched: null });
    expect(() => parseStatusMap('finished:x')).toThrow(/statusMap/);
  });
  it('CSV cells are quoted and a formula is neutralised', () => {
    for (const v of ['=1+1', '+1', '-1', '@x', '\tx', '\rx', '\nx']) expect(csvCell(v)).toBe(`"'${v}"`);
    expect(csvCell('say "hi", ok')).toBe('"say ""hi"", ok"');
  });
});

describe('apply in the viewer', () => {
  it('counts, skips what is unknown or older, writes the Field update set', () => {
    const list = topics.map((t) => ({ ...t })) as FieldTopic[];
    const es = [entry({ note: 'ok' }), bolt(), entry({ key: 'a:b', source: 'a', externalId: 'b', guid: 'nobody' })];
    const p = planUpdates(es, list);
    expect([p.apply.length, p.unknown, p.counts]).toEqual([2, 1, { done: 1, constrained: 1, question: 0, notdone: 0 }]);
    expect(confirmText('f.json', p)).toContain('1 set to Done\n1 set to Constrained\n1 not in this list (skipped)');
    for (const x of p.apply) writeUpdateSet(x.topic, x.entry);
    expect(list[0]!.field!.psets!['Field update']).toEqual({ Status: 'Done', Note: 'ok', At: es[0]!.at });
    expect(list[0]!.field!.externalId).toBe('RFI-1');
    expect(list[1]!.field!.psets!['Constraint']).toEqual({ Reason: 'Material' });
    // a later update that is not constrained clears the reason
    writeUpdateSet(list[1]!, bolt({ status: 'done', reason: undefined, at: '2026-12-22T15:00:00.000Z' }));
    expect(list[1]!.field!.psets!['Constraint']).toBeUndefined();
    const again = planUpdates(es, list);
    expect([again.apply.length, again.older]).toEqual([0, 2]);
  });
});

describe('xray run issues.importUpdates', () => {
  const dir = mkdtempSync(join(tmpdir(), 'xray-upd-'));
  afterAll(() => rmSync(dir, { recursive: true, force: true }));
  const cli = async (argv: string[]) => {
    let out = ''; let err = '';
    const code = (await run(argv, { out: (s: string) => (out += s + '\n'), err: (s: string) => (err += s + '\n') })) as number;
    return { code, out, err };
  };
  it('--param file= repeats', () => {
    const schema = { type: 'object', properties: { file: { type: 'array', items: { type: 'object', format: 'file' } } } } as never;
    expect(coerceParams(schema, [['file', 'a.json'], ['file', 'b.json']])).toEqual({ file: [{ $file: 'a.json' }, { $file: 'b.json' }] });
    expect(coerceParams(schema, [['file', '["a.json","b.json"]']])).toEqual({ file: [{ $file: 'a.json' }, { $file: 'b.json' }] });
  });
  it('matches a list with recordUrl, writes per source, refuses a bad file', async () => {
    writeFileSync(join(dir, 'list.json'), JSON.stringify({ format: 'xray-issue-import/2', source: { name: 'rfi', recordUrl: 'https://rfi.example.com/{externalId}' }, issues: [{ externalId: 'R-7', title: 'Door', x: 2, y: 2, z: 1 }] }));
    const e = { key: 'rfi:r-7', source: 'rfi', externalId: 'R-7', guid: 'whatever', n: 1, status: 'done', note: '@cmd', at: '2026-12-22T11:00:00Z' };
    writeFileSync(join(dir, 'a-updates.json'), JSON.stringify(doc([e])));
    writeFileSync(join(dir, 'b-updates.json'), JSON.stringify(doc([{ ...e, status: 'constrained', reason: 'material', at: '2026-12-22T09:00:00Z' }, bolt()])));
    const out = join(dir, 'out') + '/';
    const r = await cli(['run', 'issues.importUpdates', '--param', `file=${join(dir, 'a-updates.json')}`, '--param', `file=${join(dir, 'b-updates.json')}`, '--param', 'statusMap=done:Closed,constrained:On hold', '--issues', join(dir, 'list.json'), '--out', out, FZK_PATH]);
    expect(r.code, r.err).toBe(0);
    expect(readdirSync(out).sort()).toEqual(['result.json', 'selection.json', 'updates-rfi.csv', 'updates-rfi.json', 'updates-summary.json', 'updates-unsourced.csv', 'updates-unsourced.json']);
    expect(readFileSync(join(out, 'updates-rfi.csv'), 'utf8')).toContain('"R-7","Closed","\'@cmd","2026-12-22T11:00:00Z","https://rfi.example.com/R-7"');
    const s = JSON.parse(readFileSync(join(out, 'updates-summary.json'), 'utf8'));
    expect([s.matched, s.unknown.length, s.conflicts.length]).toEqual([1, 1, 1]);
    // no list, no model
    const bare = await cli(['run', 'issues.importUpdates', '--param', `file=${join(dir, 'a-updates.json')}`, '--out', join(dir, 'bare') + '/']);
    expect(bare.code, bare.err).toBe(0);
    writeFileSync(join(dir, 'bad.json'), JSON.stringify(doc([{ ...e, status: 'nope' }])));
    const bad = await cli(['run', 'issues.importUpdates', '--param', `file=${join(dir, 'bad.json')}`, '--out', out]);
    expect(bad.code).toBe(1);
    expect(bad.err).toContain('/updates/0/status');
  });
  it('an exported page carries the buttons with --param updates=true, and needs the panel', async () => {
    writeFileSync(join(dir, 'one.json'), JSON.stringify({ format: 'xray-issue-import/2', source: { name: 'rfi' }, issues: [{ externalId: 'R-7', title: 'Door', x: 2, y: 2, z: 1 }] }));
    const page = join(dir, 'p.html');
    const r = await cli(['run', 'issues.overhead', '--param', 'format=html', '--param', 'updates=true', '--issues', join(dir, 'one.json'), '--out', page, FZK_PATH]);
    expect(r.code, r.err).toBe(0);
    expect(readFileSync(page, 'utf8')).toContain('id="xo-upd-data"');
    writeFileSync(join(dir, 'jobs.json'), JSON.stringify([{ name: 'crew', format: 'html', updates: true }]));
    const b = await cli(['batch', join(dir, 'jobs.json'), '--issues', join(dir, 'one.json'), '--out', join(dir, 'pack') + '/', FZK_PATH]);
    expect(b.code, b.err).toBe(0);
    expect(readdirSync(join(dir, 'pack')).filter((n) => n.endsWith('.html') && readFileSync(join(dir, 'pack', n), 'utf8').includes('id="xo-upd-data"'))).toHaveLength(1);
    const no = await cli(['run', 'issues.overhead', '--param', 'format=html', '--param', 'updates=true', '--param', 'panel=none', '--issues', join(dir, 'one.json'), '--out', page, FZK_PATH]);
    expect(no.code).toBe(1);
    expect(no.err).toMatch(/properties panel/);
  });
});

describe('marking a page in a browser', () => {
  const pw = loadPlaywright();
  let browser: any = null;
  const dir = mkdtempSync(join(tmpdir(), 'xray-updb-'));
  beforeAll(async () => {
    if (!pw) return;
    try { browser = await pw.chromium.launch({ args: ['--disable-gpu'] }); } catch { browser = null; }
  });
  afterAll(async () => { await browser?.close(); rmSync(dir, { recursive: true, force: true }); });

  for (const phone of [false, true]) {
    it(`marks two issues, reloads, saves and the file passes (${phone ? 'phone' : 'desktop'})`, async () => {
      if (!browser) return;
      const file = join(dir, `p${Number(phone)}.html`);
      writeFileSync(file, buildOverheadHtml(data(true)));
      const ctx = await browser.newContext({ viewport: phone ? { width: 390, height: 800 } : { width: 1400, height: 900 }, hasTouch: phone, acceptDownloads: true });
      const page = await ctx.newPage();
      const errors: string[] = [];
      const net: string[] = [];
      page.on('pageerror', (e: Error) => errors.push(e.message));
      page.on('request', (q: { url(): string }) => { if (/^https?:/.test(q.url())) net.push(q.url()); });
      await page.goto(`file://${file}`);
      const pick = (n: number) => page.evaluate((k: number) => document.getElementById(`xo-p${k}`)!.dispatchEvent(new MouseEvent('click', { bubbles: true })), n);
      expect(await page.isDisabled('#xu-save')).toBe(true);
      await pick(1);
      // the record of the issue in its own system, in front of the groups; it is not listed a second time
      expect(await page.locator('.xo-rec a').evaluate((x: HTMLAnchorElement) => [x.textContent, x.href, x.rel, x.referrerPolicy, x.target])).toEqual(['Open in rfi.example.com', record, 'noopener noreferrer', 'no-referrer', '_blank']);
      expect(await page.locator('.xo-lk a').count()).toBe(0);
      await page.click('[data-xu=done]');
      await page.fill('#xu-note', 'Fixed <img src=x onerror=alert(1)>');
      await pick(2);
      await page.click('[data-xu=question]');
      await page.click('[data-xu=constrained]');
      expect(await page.textContent('.xu-msg')).toContain('Choose why');
      expect(await page.textContent('#xu-save')).toBe('Save updates (2)');
      await page.selectOption('#xu-why', 'permit');
      await pick(3);
      await page.click('[data-xu=done]');
      await page.click('[data-xu=clear]');
      expect(await page.getAttribute('#xo-p1 .xu-badge', 'data-s')).toBe('done');
      await page.reload();
      // at once, or a moment later from the second copy (overheadKeep.ts)
      await page.waitForFunction(() => document.getElementById('xu-save')!.textContent === 'Save updates (2)', null, { timeout: 15000 });
      expect(await page.getAttribute('#xo-p2 .xu-badge', 'data-s')).toBe('constrained');
      expect(await page.getAttribute('#xo-r1 .xu-rb', 'data-s')).toBe('done');
      expect(await page.locator('#xo-p3 .xu-badge').count()).toBe(0);
      await pick(1);
      expect(await page.inputValue('#xu-note')).toBe('Fixed <img src=x onerror=alert(1)>');
      const [dl] = await Promise.all([page.waitForEvent('download'), page.click('#xu-psave')]);
      expect(dl.suggestedFilename()).toBe('plant-issues-updates.json');
      const r = parseUpdates(new Uint8Array(readFileSync(await dl.path())));
      expect(r.ok, JSON.stringify(r)).toBe(true);
      if (r.ok) {
        expect(r.doc.page.model).toBe('Plant');
        expect(r.doc.updates[1]!.reason).toBe('permit');
        expect(r.doc.updates.map((e) => [e.key, e.n, e.status])).toEqual([['rfi system:rfi-1', 1, 'done'], [`guid:${t2.guid.toLowerCase()}`, 2, 'constrained']]);
        expect(JSON.stringify(r.doc)).not.toContain('Jane');
      }
      expect(errors).toEqual([]);
      expect(net).toEqual([]);
      await ctx.close();
    });
  }
  it('the live map page offers one way to report: the older Your update (marks sent as BCF) is off with the updates', () => {
    const d = buildOverhead({ ...source, georef: georefFromSite({ lat: 49.1, lon: 8.43, trueNorth: 12 }, [0, 0, 0])!, geoStatus: 'From IfcSite' }, { region: { kind: 'model' }, filter: true, grid: false, detail: true, payload: true });
    const geo = (h: string): Record<string, unknown> => JSON.parse(/id="xo-geo">([\s\S]*?)<\/script>/.exec(h)![1]!);
    expect(geo(buildOverheadHtml(d, { gps: true }))['mk']).toBe(1);
    d.updates = { id: 'one', name: 'one' };
    expect(geo(buildOverheadHtml(d, { gps: true }))['mk']).toBeUndefined();
  });
  it('the live map page: a mark from the panel, typing keys in the note stays in the note', async () => {
    if (!browser) return;
    const d = buildOverhead({ ...source, georef: georefFromSite({ lat: 49.1, lon: 8.43, trueNorth: 12 }, [0, 0, 0])!, geoStatus: 'From IfcSite' }, { region: { kind: 'model' }, filter: true, grid: false, detail: true, payload: true });
    d.updates = { id: 'live', name: 'live' };
    const file = join(dir, 'live.html');
    writeFileSync(file, buildOverheadHtml(d, { gps: true }));
    const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
    const page = await ctx.newPage();
    const errors: string[] = [];
    page.on('pageerror', (e: Error) => errors.push(e.message));
    await page.goto(`file://${file}`);
    await page.evaluate(() => (window as any).XO.select(1));
    await page.click('[data-xu=done]');
    await page.click('#xu-note');
    await page.keyboard.type('a ] [ b');
    await page.keyboard.press('ArrowLeft');
    expect(await page.textContent('#xf-sh-t')).toBe('#1 Leaking seal');
    expect(await page.textContent('#xf-rec')).toBe('Open in rfi.example.com');
    expect(await page.isVisible('#xf-rec a')).toBe(true);
    expect(await page.getAttribute('#xo-p1 .xu-badge', 'data-s')).toBe('done');
    expect(await page.evaluate(() => (window as any).XO_UPD.marks()[0].note)).toBe('a ] [ b');
    // another issue has its own buttons, and only one set of them is in the card
    await page.evaluate(() => (window as any).XO.select(2));
    expect(await page.textContent('#xf-rec')).toBe('');
    expect(await page.locator('[data-xu=done]').count()).toBe(1);
    expect(await page.getAttribute('[data-xu=done]', 'aria-pressed')).toBe('false');
    await page.setViewportSize({ width: 390, height: 780 });
    await page.click('[data-xu=constrained]');
    await page.selectOption('#xu-why', 'weather');
    expect(await page.getAttribute('#xo-r2 .xu-rb', 'data-s')).toBe('constrained');
    await page.evaluate(() => (window as any).XO.clear());
    expect(await page.locator('#xu-sec').count()).toBe(0);
    expect(errors).toEqual([]);
    await ctx.close();
  });
  it('finds the marks again when localStorage comes back empty or old', async () => {
    if (!browser) return;
    const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
    const page = await ctx.newPage();
    const file = join(dir, 'lost.html');
    writeFileSync(file, buildOverheadHtml(data(true)));
    await page.goto(`file://${file}`);
    const pick = (n: number) => page.evaluate((k: number) => document.getElementById(`xo-p${k}`)!.dispatchEvent(new MouseEvent('click', { bubbles: true })), n);
    const marks = (): Promise<string> => page.evaluate(() => (window as any).XO_UPD.marks().map((m: any) => `${m.n} ${m.status} ${m.note ?? ''}`).sort().join('|'));
    const settled = (want: string) => page.waitForFunction((w: string) => (window as any).XO_UPD.marks().map((m: any) => `${m.n} ${m.status} ${m.note ?? ''}`).sort().join('|') === w, want, { timeout: 15000 });
    await pick(1);
    await page.click('[data-xu=done]');
    const old = await page.evaluate(() => JSON.stringify(Object.entries(localStorage)));
    await page.fill('#xu-note', 'Fixed');
    await pick(2);
    await page.click('[data-xu=question]');
    await page.waitForTimeout(500);
    await page.evaluate(() => localStorage.clear());
    await page.reload();
    await settled('1 done Fixed|2 question ');
    expect(await page.textContent('#xu-save')).toBe('Save updates (2)');
    expect(await page.getAttribute('#xo-p2 .xu-badge', 'data-s')).toBe('question');
    // an old copy; a mark that was taken away does not come back
    await pick(2);
    await page.click('[data-xu=clear]');
    await page.waitForTimeout(500);
    await page.evaluate((o: string) => { for (const [k, v] of JSON.parse(o)) localStorage.setItem(k, v); }, old);
    await page.reload();
    await settled('1 done Fixed');
    // and the next mark is added to what was there
    await pick(3);
    await page.click('[data-xu=notdone]');
    await page.waitForTimeout(500);
    await page.reload();
    await settled('1 done Fixed|3 notdone ');
    expect(await marks()).toBe('1 done Fixed|3 notdone ');
    await ctx.close();
  });
  it('works when the browser gives no storage', async () => {
    if (!browser) return;
    const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } });
    await ctx.addInitScript(() => { for (const k of ['localStorage', 'indexedDB']) Object.defineProperty(window, k, { get() { throw new Error('no storage'); } }); });
    const page = await ctx.newPage();
    const file = join(dir, 'ns.html');
    writeFileSync(file, buildOverheadHtml(data(true)));
    await page.goto(`file://${file}`);
    await page.evaluate(() => document.getElementById('xo-p1')!.dispatchEvent(new MouseEvent('click', { bubbles: true })));
    await page.click('[data-xu=done]');
    expect(await page.textContent('#xu-count')).toContain('Save before you close the page');
    expect(await page.isDisabled('#xu-save')).toBe(false);
    await ctx.close();
  });
});
