// @vitest-environment node
// Format xray-issue-import/2: the schema file, the table in the docs, the validator (links, secrets, types, repeats), the parser (JSON and the CSV
// headers), the planner (properties, links, record links, privacy, re-import, `complete`), the operators. Regenerate the generated files with
// `UPDATE_ISSUE_IMPORT=1 npx vitest run tests/issue-import-schema-v2.test.ts`.
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it } from 'vitest';
import type { FieldTopic } from '../src/issues/fieldTypes';
import { exportField, isPrivateProp } from '../src/issues/fieldModel';
import { checkLinkUrl, expandRecordUrl, safeHref } from '../src/issues/importLinks';
import { parseV2Header } from '../src/issues/importHeaders';
import { detectMapping } from '../src/issues/importMap';
import { ImportLimitError, parseIssueCsv, parseIssueJson } from '../src/issues/importParse';
import { ISSUE_FIELDS_V2, ISSUE_IMPORT_FORMAT_2, ISSUE_IMPORT_SCHEMA_FILE_2, buildSchema2, csvTemplate2, fieldTable2, importSchemaText2 } from '../src/issues/importSchema2';
import { logImport, reportOf } from '../src/issues/importLog';
import { planImport } from '../src/issues/importPlan';
import { validateImportDocumentV2 } from '../src/issues/importValidate';
import { ctxOf, fakeConsole, optionsFor } from './field-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

const webRoot = join(__dirname, '..');
const schemaPath = join(webRoot, 'public', 'schemas', ISSUE_IMPORT_SCHEMA_FILE_2);
const docPath = join(webRoot, 'docs-features', 'issue-import.md');
const read = (p: string): string => readFileSync(p, 'utf8');
const update = process.env.UPDATE_ISSUE_IMPORT === '1';
const BEGIN = '<!-- fields2:start -->';
const END = '<!-- fields2:end -->';
const docWithTable = (doc: string): string => doc.slice(0, doc.indexOf(BEGIN) + BEGIN.length) + `\n${fieldTable2()}\n` + doc.slice(doc.indexOf(END));
if (update) {
  writeFileSync(schemaPath, importSchemaText2('json-schema').text);
  writeFileSync(docPath, docWithTable(read(docPath)));
}

const doc = (issues: unknown[], source: Record<string, unknown> = { name: 'rfi' }): string => JSON.stringify({ format: ISSUE_IMPORT_FORMAT_2, source, issues });
const issue = (extra: Record<string, unknown> = {}): Record<string, unknown> => ({ externalId: 'R-1', title: 'T', ...extra });
const problems = (issues: unknown[], source?: Record<string, unknown>): Array<{ pointer: string; problem: string }> =>
  validateImportDocumentV2(JSON.parse(doc(issues, source))).problems.map((p) => ({ pointer: p.pointer, problem: p.problem }));

describe('the schema file and the docs', () => {
  it('the schema file is the one the code builds, and the docs hold the table', () => {
    expect(read(schemaPath)).toBe(importSchemaText2('json-schema').text);
    expect(read(docPath)).toContain(fieldTable2());
    for (const f of ISSUE_FIELDS_V2) expect(read(docPath)).toContain(`\`${f.key}\``);
  });

  it('is draft 2020-12 with the format 2 id, and its example validates and parses', () => {
    const s = buildSchema2() as { $schema: string; $id: string; examples: unknown[] };
    expect(s.$schema).toBe('https://json-schema.org/draft/2020-12/schema');
    expect(s.$id).toBe('urn:xray:schema:issue-import:2');
    for (const e of s.examples) {
      expect(validateImportDocumentV2(e).problems).toEqual([]);
      const p = parseIssueJson(JSON.stringify(e));
      expect(p.errors).toEqual([]);
      expect(p.meta).toMatchObject({ version: 2, recordUrl: 'https://rfi.example.com/items/{externalId}', complete: true });
      expect(p.rows[0]!.props!.length).toBe(5);
      expect(p.rows[0]!.links!.length).toBe(2);
    }
  });

  it('the schema keeps every key of version 1 and adds properties, links, upstreamId and space', () => {
    const keys = ISSUE_FIELDS_V2.map((f) => f.key);
    for (const k of ['externalId', 'title', 'props', 'assignee', 'properties', 'links', 'upstreamId', 'space']) expect(keys).toContain(k);
  });

  it('the CSV template reads back: typed headers and links', () => {
    const p = parseIssueCsv(csvTemplate2());
    expect(p.meta).toMatchObject({ version: 2 });
    expect(p.errors).toEqual([]);
    const row = p.rows[0]!;
    expect(row.props!.map((x) => [x.set, x.name, x.type, x.unit, x.private])).toEqual([
      ['rfi', 'Cost impact', 'number', 'EUR', undefined],
      ['rfi', 'Answered', 'date', undefined, undefined],
      ['rfi', 'Raised by', 'person', undefined, undefined],
      ['rfi', 'Internal note', undefined, undefined, true],
    ]);
    expect(row.links!.map((l) => [l.url ?? l.issue, l.label, l.kind])).toEqual([['https://docs.example.com/drawings/A-201.pdf', 'Drawing A-201', 'document'], [{ source: 'punch', externalId: 'P-0012' }, 'Raised punch item', undefined]]);
    // the typed and link columns are not offered for mapping
    expect(p.columns.some((c) => /\[|^link|^issue\./.test(c))).toBe(false);
    expect(p.columns).toContain('rfi.Question');
  });
});

describe('links', () => {
  it('allows https, http and mailto', () => {
    for (const u of ['https://a.example.com/x.pdf', 'http://a.example.com/', 'mailto:a@example.com?subject=Hello']) expect(checkLinkUrl(u).ok, u).toBe(true);
  });

  it('refuses other schemes, userinfo and secret parameters, in any case', () => {
    const bad = ['javascript:alert(1)', 'data:text/html,x', 'file:///etc/passwd', 'ftp://a.example.com/', 'vbscript:x', 'blob:https://a.example.com/x', 'https://u:p@a.example.com/', 'https://user@a.example.com/',
      ...['token', 'access_token', 'key', 'apikey', 'sig', 'signature', 'password', 'auth', 'code', 'TOKEN', 'Sig'].map((k) => `https://a.example.com/f?${k}=abc`), 'https://a.example.com/f?a=1&Signature=x',
      'https://a.example.com/#access_token=abc', 'https://a.example.com/x y', '//a.example.com/', 'a.example.com/x', ''];
    for (const u of bad) expect(checkLinkUrl(u).ok, u).toBe(false);
    expect(checkLinkUrl('https://a.example.com/f?monkey=1&codec=2').ok).toBe(true);
  });

  it('refusal phrases carry no part of the URL', () => {
    const r = checkLinkUrl('https://a.example.com/f?token=SECRETVALUE');
    expect(r.ok ? '' : r.problem).not.toContain('SECRETVALUE');
    expect(r.ok ? '' : r.problem).toContain('not to a signed download');
  });

  it('safeHref parses again: a stored javascript: url gives no href', () => {
    expect(safeHref('javascript:alert(1)')).toBeNull();
    expect(safeHref(undefined)).toBeNull();
    expect(safeHref('https://a.example.com/x')).toBe('https://a.example.com/x');
  });

  it('expands recordUrl with encoded fields and gives nothing for a missing field', () => {
    expect(expandRecordUrl('https://r.example.com/i/{externalId}?t={title}', { externalId: 'A B/1', title: 'x&y' })).toBe('https://r.example.com/i/A%20B%2F1?t=x%26y');
    expect(expandRecordUrl('https://r.example.com/{externalId}', { externalId: '' })).toBeNull();
  });
});

describe('validation of a document', () => {
  it('reports each refusal with its pointer', () => {
    const p = problems([
      issue({ links: [{ url: 'javascript:alert(1)' }, { url: 'https://a.example.com/?token=x' }, { url: 'https://u:p@a.example.com/' }, { label: 'none' }, { url: 'https://a.example.com/', issue: { source: 'a', externalId: '1' } }] }),
    ]);
    expect(p.map((x) => x.pointer)).toEqual(['/issues/0/links/0/url', '/issues/0/links/1/url', '/issues/0/links/2/url', '/issues/0/links/3', '/issues/0/links/4']);
    expect(p[0]!.problem).toContain('https:, http: or mailto:');
    expect(p[2]!.problem).toContain('user name or password');
  });

  it('checks property values against their type, names, repeats and limits', () => {
    const p = problems([issue({ properties: [
      { name: 'Cost', value: 'abc', type: 'number' }, { name: 'D', value: '15.01.2027', type: 'date' }, { name: 'U', value: 'ftp://x', type: 'url' }, { name: 'B', value: 'maybe', type: 'boolean' },
      { set: 'rfi', name: 'Q', value: 'a' }, { name: 'Q', value: 'b' }, { name: '', value: 1 }, { name: 'X', value: 'x', type: 'colour' }, { name: 'Y' }, { name: 'Z', value: 'x', extra: 1 },
    ] })]);
    const by = Object.fromEntries(p.map((x) => [x.pointer, x.problem]));
    expect(by['/issues/0/properties/0/value']).toBe('is not a number');
    expect(by['/issues/0/properties/1/value']).toContain('ISO 8601');
    expect(by['/issues/0/properties/2/value']).toContain('https:, http: or mailto:');
    expect(by['/issues/0/properties/3/value']).toBe('is not yes or no');
    expect(by['/issues/0/properties/5']).toContain('/issues/0/properties/4');
    expect(by['/issues/0/properties/6/name']).toBeTruthy();
    expect(by['/issues/0/properties/7/type']).toContain('must be one of');
    expect(by['/issues/0/properties/8/value']).toBe('is required');
    expect(by['/issues/0/properties/9/extra']).toBe('is not allowed here');
  });

  it('limits: 500 properties, 50 links, 2,000 characters, 80 character names', () => {
    const props = Array.from({ length: 501 }, (_, i) => ({ name: `P${i}`, value: 1 }));
    const links = Array.from({ length: 51 }, (_, i) => ({ url: `https://a.example.com/${i}` }));
    const p = problems([issue({ properties: props, links }), issue({ externalId: 'R-2', properties: [{ name: 'a'.repeat(81), value: 'x' }, { name: 'L', value: 'x'.repeat(2001) }] })]);
    expect(p.map((x) => x.pointer)).toEqual(['/issues/0/properties', '/issues/0/links', '/issues/1/properties/0/name', '/issues/1/properties/1/value']);
  });

  it('checks source: a name, and a recordUrl that is an allowed link with known fields', () => {
    expect(validateImportDocumentV2(JSON.parse(JSON.stringify({ format: ISSUE_IMPORT_FORMAT_2, issues: [] }))).documentProblems.map((x) => x.problem)).toEqual(['needs source or sources']);
    const ru = (s: string): string[] => problems([], { name: 'x', recordUrl: s }).map((x) => x.problem);
    expect(ru('https://r.example.com/{externalId}')).toEqual([]);
    expect(ru('https://r.example.com/{nope}')[0]).toContain('{nope}');
    expect(ru('javascript:{externalId}')[0]).toContain('https:');
    expect(ru('https://r.example.com/{externalId}?token=1')[0]).toContain('secret');
    expect(ru('https://r.example.com/{assignee}')[0]).toContain('{assignee}');
  });

  it('a version 1 file is validated as before and a version 3 file is refused', () => {
    expect(() => parseIssueJson(JSON.stringify({ format: 'xray-issue-import/3', issues: [] }))).toThrow(ImportLimitError);
    const v1 = parseIssueJson(JSON.stringify({ format: 'xray-issue-import/1', issues: [{ title: 'x', properties: [{ name: 'a', value: 1 }] }] }));
    expect(v1.rows[0]!.props).toBeUndefined();
  });

  it('a bad issue is left out and counted, a good one stays', () => {
    const p = parseIssueJson(doc([issue({ links: [{ url: 'javascript:x' }] }), issue({ externalId: 'R-2' })]));
    expect(p.rows.map((r) => r.cells['externalId'])).toEqual(['R-2']);
    expect(p.meta!.validation).toMatchObject({ issues: 2, invalid: 1 });
    expect(p.errors[0]).toMatchObject({ row: 2, column: '/issues/0/links/0/url' });
  });
});

describe('CSV headers', () => {
  it('parses the forms', () => {
    expect(parseV2Header('Set.Name')).toBeNull();
    expect(parseV2Header('Cost [EUR]')).toBeNull();
    expect(parseV2Header('rfi.Cost impact [number EUR]')).toEqual({ kind: 'prop', set: 'rfi', name: 'Cost impact', type: 'number', unit: 'EUR', private: false });
    expect(parseV2Header('Note [number, private]')).toEqual({ kind: 'prop', name: 'Note', type: 'number', private: true });
    expect(parseV2Header('S.Ok [yes/no]')).toMatchObject({ type: 'boolean' });
    expect(parseV2Header('link')).toEqual({ kind: 'link' });
    expect(parseV2Header('link.A-201 [document]')).toEqual({ kind: 'link', label: 'A-201', linkKind: 'document' });
    expect(parseV2Header('issue.Raised punch')).toEqual({ kind: 'issue', label: 'Raised punch' });
  });

  it('a CSV of version 1 headers is not touched', () => {
    const p = parseIssueCsv('externalId,title,Field.Specialty\nA-1,T,Mechanical\n');
    expect(p.meta).toBeUndefined();
    expect(p.rows[0]!.props).toBeUndefined();
    expect(p.columns).toEqual(['externalId', 'title', 'Field.Specialty']);
  });

  it('reads 1,000 columns when typed headers are used, 200 otherwise', () => {
    const many = (n: number, suffix: string): string => `${Array.from({ length: n }, (_, i) => `P${i}${suffix}`).join(',')}\n${Array.from({ length: n }, () => '1').join(',')}\n`;
    expect(() => parseIssueCsv(many(300, ''))).toThrow(ImportLimitError);
    expect(parseIssueCsv(many(300, ' [number]')).rows[0]!.props).toHaveLength(300);
    expect(() => parseIssueCsv(many(1001, ' [number]'))).toThrow(ImportLimitError);
  });

  it('an issue link cell needs source:externalId; empty cells leave the property out', () => {
    const p = parseIssueCsv('externalId,title,issue.Raised,Q [text]\nA-1,T,nocolon,\n');
    expect(p.errors).toEqual([{ row: 2, column: 'issue.Raised', problem: 'an issue link is written source:externalId' }]);
    expect(p.rows[0]!.props).toBeUndefined();
  });
});

const topicsOf = (plan: ReturnType<typeof planImport>): FieldTopic[] => [...plan.create, ...plan.update];

describe('the planner', () => {
  const file = doc([
    issue({
      title: 'Door', properties: [
        { name: 'Cost', value: 1200, unit: 'EUR' }, { name: 'Answered', value: '2027-01-10T08:00:00Z', type: 'date' }, { name: 'Note', value: 'internal', private: true },
        { name: 'Raised by', value: 'A. Person', type: 'person' }, { name: 'inspector', value: 'B. Person' }, { set: 'Other', name: 'Ok', value: 'yes', type: 'boolean' }, { name: 'Page', value: 'https://a.example.com/p', type: 'url' },
      ],
      links: [{ url: 'https://docs.example.com/a.pdf', label: 'A', kind: 'document' }, { issue: { source: 'punch', externalId: 'P-1' } }],
    }),
  ], { name: 'rfi', recordUrl: 'https://rfi.example.com/items/{externalId}' });
  const plan = (keepPeople: boolean, over = {}, ctx = {}): ReturnType<typeof planImport> => {
    const parsed = parseIssueJson(file);
    return planImport(parsed, optionsFor(parsed, null, { source: 'rfi', keepPeople, ...(parsed.meta?.recordUrl ? { recordUrl: parsed.meta.recordUrl } : {}), ...over }), null, ctxOf(null, ctx));
  };

  it('stores typed values in the set of the source, with unit, type and origin', () => {
    const p = plan(false);
    expect(p.errors).toEqual([]);
    const f = p.create[0]!.field!;
    expect(f.psets!['rfi']).toMatchObject({ Cost: 1200, Answered: '2027-01-10', Note: 'internal', Page: 'https://a.example.com/p' });
    expect(f.psets!['Other']).toEqual({ Ok: true });
    expect(f.propMeta!['rfi']!['Cost']).toEqual({ origin: 'import', type: 'number', unit: 'EUR' });
    expect(f.propMeta!['rfi']!['Answered']).toMatchObject({ type: 'date' });
    expect(f.propMeta!['rfi']!['Page']).toMatchObject({ type: 'url' });
  });

  it('drops persons without the opt-in (also by name) and keeps them private with it', () => {
    const off = plan(false);
    expect(JSON.stringify(off.create[0]!.field)).not.toContain('Person');
    expect(off.counts.propsDropped).toBe(2);
    const on = plan(true);
    const f = on.create[0]!.field!;
    expect(f.psets!['rfi']).toMatchObject({ 'Raised by': 'A. Person', inspector: 'B. Person' });
    const templates = on.templates!;
    for (const k of ['Raised by', 'inspector', 'Note']) expect(isPrivateProp(templates, 'rfi', k), k).toBe(true);
    expect(isPrivateProp(templates, 'rfi', 'Cost')).toBe(false);
  });

  it('private properties never leave through exportField, labels, the log or the ledger', () => {
    const p = plan(true);
    const f = p.create[0]!.field!;
    const out = exportField(f, p.templates!)!;
    expect(JSON.stringify(out)).not.toMatch(/internal|A\. Person|B\. Person/);
    expect(out.propMeta!['rfi']!['Note']).toBeUndefined();
    expect(exportField(f, p.templates!, true)!.psets!['rfi']!['Note']).toBe('internal');
    const { c, all } = fakeConsole();
    const report = reportOf(p, { file: 'rfi.json', format: 'json', source: 'rfi', ms: { parse: 1, scan: 0, plan: 1, adopt: 0 } });
    logImport(report, c);
    expect(all + JSON.stringify(report)).not.toMatch(/internal|A\. Person|B\. Person|Door|docs\.example\.com/);
  });

  it('makes the links: the file\'s, and the record link from recordUrl', () => {
    const l = plan(false).create[0]!.field!.links!;
    expect(l.map((x) => [x.url ?? x.issue, x.kind, x.origin])).toEqual([
      ['https://docs.example.com/a.pdf', 'document', 'import'], [{ source: 'punch', externalId: 'P-1' }, 'related', 'import'], ['https://rfi.example.com/items/R-1', 'record', 'import'],
    ]);
  });

  it('refuses a bad link of a CSV row and keeps the row', () => {
    const parsed = parseIssueCsv('externalId,title,link.Bad,link.Good\nA-1,T,javascript:alert(1),https://a.example.com/x\n');
    const p = planImport(parsed, optionsFor(parsed, null, { source: 'x' }), null, ctxOf(null));
    expect(p.counts.created).toBe(1);
    expect(p.errors).toEqual([{ row: 2, column: 'link.Bad', problem: 'the link must start with https:, http: or mailto:' }]);
    expect(p.create[0]!.field!.links!.map((x) => x.url)).toEqual(['https://a.example.com/x']);
  });

  it('a version 1 file plans exactly as before: no meta, no links, no new counts', () => {
    const parsed = parseIssueJson(JSON.stringify({ format: 'xray-issue-import/1', issues: [{ title: 'x', externalId: 'A', props: { Field: { Area: 'B' } } }] }));
    const p = planImport(parsed, optionsFor(parsed, null), null, ctxOf(null));
    expect(p.create[0]!.field).toEqual({ source: 'punch', externalId: 'A', anchor: { how: 'none' }, psets: { Field: { Area: 'B' } } });
    expect(p.counts).not.toHaveProperty('props');
    expect(p.templates).toBeUndefined();
  });

  it('re-import replaces what the import wrote, keeps what the user added', () => {
    const first = plan(false);
    const t0 = structuredClone(first.create[0]!) as FieldTopic;
    // the user adds a property and a link
    t0.field!.psets!['Mine'] = { Note: 'mine' };
    t0.field!.links = [...t0.field!.links!, { url: 'https://me.example.com/', kind: 'other', origin: 'user' }];
    const next = doc([issue({ title: 'Door', properties: [{ name: 'Cost', value: 5 }], links: [{ url: 'https://docs.example.com/b.pdf' }] })], { name: 'rfi' });
    const parsed = parseIssueJson(next);
    const p = planImport(parsed, optionsFor(parsed, null, { source: 'rfi' }), null, ctxOf(null, { topics: [t0] }));
    expect(p.counts.updated).toBe(1);
    const f = p.update[0]!.field!;
    expect(f.psets).toEqual({ rfi: { Cost: 5 }, Mine: { Note: 'mine' } });
    expect(f.links!.map((x) => x.url)).toEqual(['https://me.example.com/', 'https://docs.example.com/b.pdf']);
  });

  it('complete: flags what the file no longer lists, keeps its status, closes only when asked; a returning issue loses the flag', () => {
    const mk = (id: string, status = 'Open'): FieldTopic => ({ ...plan(false).create[0]!, guid: `g-${id}`, topicStatus: status, labels: [], field: { source: 'rfi', externalId: id } });
    const a = mk('R-1'), b = mk('R-9'), c = mk('R-8', 'Closed');
    const parsed = parseIssueJson(doc([issue({ externalId: 'R-1' })], { name: 'rfi', complete: true }));
    const run1 = (over = {}): ReturnType<typeof planImport> => planImport(parsed, optionsFor(parsed, null, { source: 'rfi', complete: true, ...over }), null, ctxOf(null, { topics: [a, b, c] }));
    const p = run1();
    const flagged = p.update.filter((t) => t.labels.includes('not-in-source'));
    expect(flagged.map((t) => t.guid).sort()).toEqual(['g-R-8', 'g-R-9']);
    expect(flagged.find((t) => t.guid === 'g-R-9')!.topicStatus).toBe('Open');
    expect(flagged[0]!.field!.notInSource).toBe('2026-12-03');
    expect(p.counts).toMatchObject({ flagged: 2 });
    const q = run1({ closeMissing: true });
    expect(q.update.find((t) => t.guid === 'g-R-9')!.topicStatus).toBe('Closed');
    expect(q.counts.closed).toBe(1);
    // not complete: nothing is flagged
    expect(run1({ complete: false }).update.some((t) => t.labels.includes('not-in-source'))).toBe(false);
    // coming back
    const back = { ...b, labels: ['not-in-source'], field: { ...b.field, notInSource: '2026-12-01' } } as FieldTopic;
    const p2 = planImport(parseIssueJson(doc([issue({ externalId: 'R-9' })])), optionsFor(parsed, null, { source: 'rfi' }), null, ctxOf(null, { topics: [back] }));
    expect(p2.update[0]!.labels).not.toContain('not-in-source');
    expect(p2.update[0]!.field!.notInSource).toBeUndefined();
  });

  it('upstreamId without a source tree leaves the issue unplaced and says why; a CSV header upstreamId maps to the anchor', () => {
    const parsed = parseIssueCsv('externalId,title,upstreamId,space\nA-1,T,367888,Room 1\n');
    const m = new Map(detectMapping(parsed, { storeys: [], templates: [] }).map((x) => [x.column, x.target]));
    expect(m.get('upstreamId')).toBe('upstreamId');
    expect(m.get('space')).toEqual({ pset: 'Field', prop: 'space' });
    const j = parseIssueJson(doc([issue({ upstreamId: 367888 })]));
    const p = planImport(j, optionsFor(j, null, { source: 'rfi' }), null, ctxOf(null));
    expect(p.counts.unplaced).toBe(1);
  });
});

const dir = mkdtempSync(join(tmpdir(), 'xray-import2-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));
async function cli(argv: string[]): Promise<{ code: number; out: string; err: string; json: any }> {
  let out = '', err = '';
  const code = (await run(argv, { out: (s: string) => (out += `${s}\n`), err: (s: string) => (err += `${s}\n`) })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, out, err, json };
}

describe('the operators', () => {
  it('issues.importSchema --param version=2 prints the schema, the template and the reference', async () => {
    for (const [format, needle] of [['json-schema', 'urn:xray:schema:issue-import:2'], ['csv-template', 'link.Drawing A-201 [document]'], ['markdown', 'xray-issue-import/2']] as const) {
      const r = await cli(['run', 'issues.importSchema', '--param', 'version=2', '--param', `format=${format}`, '--param', 'write=false', '--json']);
      expect(r.code, r.out + r.err).toBe(0);
      expect(r.json.value.text).toContain(needle);
    }
    const v1 = await cli(['run', 'issues.importSchema', '--param', 'write=false', '--json']);
    expect(v1.json.value.text).toContain('urn:xray:schema:issue-import:1');
  });

  it('issues.validateImport passes a good file and fails a bad one with pointers, row and column, and no values', async () => {
    const good = join(dir, 'good.json');
    writeFileSync(good, doc([issue({ links: [{ url: 'https://a.example.com/x' }] })]));
    const ok = await cli(['run', 'issues.validateImport', '--param', `file=${good}`, '--json']);
    expect(ok.code).toBe(0);
    expect(ok.json.value).toMatchObject({ rows: 1, problems: [] });
    const badJson = join(dir, 'bad.json');
    writeFileSync(badJson, doc([issue({ links: [{ url: 'https://a.example.com/f?token=SECRETVALUE' }] }), issue({ externalId: 'R-2', properties: [{ name: 'A', value: 1 }, { name: 'A', value: 2 }] })]));
    const bad = await cli(['run', 'issues.validateImport', '--param', `file=${badJson}`]);
    expect(bad.code).not.toBe(0);
    const text = bad.out + bad.err;
    expect(text).toContain('/issues/0/links/0/url');
    expect(text).toContain('/issues/1/properties/1');
    expect(text).toContain('2 issues would be left out');
    expect(text).not.toContain('SECRETVALUE');
    const badCsv = join(dir, 'bad.csv');
    writeFileSync(badCsv, 'externalId,title,link.Page,Cost [number]\nA-1,T,javascript:alert(1),abc\n');
    const c = await cli(['run', 'issues.validateImport', '--param', `file=${badCsv}`]);
    expect(c.code).not.toBe(0);
    expect(c.out + c.err).toContain('row 2, column link.Page');
    expect(c.out + c.err).toContain('row 2, column Cost [number]: not a number');
  });
});
