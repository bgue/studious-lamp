// @vitest-environment node
// Several sources in one list (format 2): `sources`, the `source` of an issue and of a CSV row, the dedupe key, the record link and `complete`
// per source, the report line, the schema, and the sample file.
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import type { FieldTopic, ImportOptions, ParsedImport } from '../src/issues/fieldTypes';
import { parseIssueCsv, parseIssueJson } from '../src/issues/importParse';
import { planImport } from '../src/issues/importPlan';
import { detectMapping } from '../src/issues/importMap';
import { ISSUE_IMPORT_FORMAT_2, buildSchema2 } from '../src/issues/importSchema2';
import { validateImportDocumentV2 } from '../src/issues/importValidate';
import { ledgerData, logImport, reportOf } from '../src/issues/importLog';
import { ctxOf, fakeConsole, FIELD_TEMPLATE } from './field-helpers';

const SOURCES = [{ name: 'rfi', recordUrl: 'https://rfi.example.com/items/{externalId}' }, { name: 'Punch', system: 'Quality', complete: true }];
const doc = (over: Record<string, unknown>): string => JSON.stringify({ format: ISSUE_IMPORT_FORMAT_2, sources: SOURCES, issues: [], ...over });
const issue = (externalId: string, source: string | undefined, extra: Record<string, unknown> = {}): Record<string, unknown> => ({ externalId, title: `t ${externalId}`, ...(source !== undefined ? { source } : {}), ...extra });

/** The options the importer builds from the meta of the file (as `issues.import` and the dialog do). */
function optionsOf(parsed: ParsedImport, over: Partial<ImportOptions> = {}): ImportOptions {
  const m = parsed.meta;
  return {
    source: m?.sourceName ?? 'file', mapping: detectMapping(parsed, { storeys: [], templates: [FIELD_TEMPLATE] }), frame: 'ifc', unit: 'm', defaultType: 'Punch', tagProperties: [], tiers: ['exact'], updateStatus: false, keepPeople: false,
    ...(m?.recordUrl ? { recordUrl: m.recordUrl } : {}), ...(m?.complete ? { complete: true } : {}),
    ...(m?.sources ? { sources: m.sources.map((e) => ({ name: e.name, ...(e.recordUrl ? { recordUrl: e.recordUrl } : {}), ...(e.complete ? { complete: true } : {}) })) } : {}), ...over,
  };
}
const run = (parsed: ParsedImport, topics: readonly FieldTopic[] = [], over: Partial<ImportOptions> = {}) => planImport(parsed, optionsOf(parsed, over), null, ctxOf(null, { topics }));
const problems = (text: string): Array<{ pointer: string; problem: string }> => validateImportDocumentV2(JSON.parse(text)).problems.map((p) => ({ pointer: p.pointer, problem: p.problem }));

describe('sources in JSON', () => {
  it('reads several sources and gives each issue its declared spelling', () => {
    const p = parseIssueJson(doc({ issues: [issue('1', 'RFI'), issue('2', 'punch')] }));
    expect(p.meta?.sources?.map((s) => s.name)).toEqual(['rfi', 'Punch']);
    expect(p.meta?.recordUrl).toBeUndefined();
    expect(p.rows.map((r) => r.source)).toEqual(['rfi', 'Punch']);
    expect(p.columns).not.toContain('source');
    expect(p.errors).toEqual([]);
  });

  it('refuses an issue that names a source the file does not declare, at its pointer', () => {
    const t = doc({ issues: [issue('1', 'rfi'), issue('2', 'qa')] });
    expect(problems(t)).toEqual([{ pointer: '/issues/1/source', problem: 'source "qa" is not declared in source or sources (rfi, Punch)' }]);
    const p = parseIssueJson(t);
    expect(p.rows).toHaveLength(1);
    expect(p.errors).toEqual([{ row: 3, column: '/issues/1/source', problem: 'source "qa" is not declared in source or sources (rfi, Punch)' }]);
    expect(run(p).counts).toMatchObject({ rows: 1, created: 1, errors: 1 });
  });

  it('refuses an issue with no source when the file declares several and no default', () => {
    expect(problems(doc({ issues: [issue('1', undefined)] }))).toEqual([{ pointer: '/issues/0/source', problem: 'names no source; the file declares several: rfi, Punch' }]);
    expect(problems(doc({ source: { name: 'main' }, issues: [issue('1', undefined)] }))).toEqual([]);
  });

  it('an issue without source takes source.name, or the only entry of sources', () => {
    const one = parseIssueJson(doc({ sources: [{ name: 'solo' }], issues: [issue('1', undefined)] }));
    expect(one.meta?.sourceName).toBe('solo');
    expect(one.meta?.sources).toBeUndefined();
    expect(run(one).create[0]!.field!.source).toBe('solo');
    const two = parseIssueJson(doc({ source: { name: 'main' }, issues: [issue('1', undefined), issue('2', 'punch')] }));
    const plan = run(two);
    expect(plan.create.map((t) => t.field!.source)).toEqual(['main', 'Punch']);
  });

  it('checks the entries: names unique case-insensitively, at most 50, a name is needed', () => {
    expect(problems(doc({ sources: [{ name: 'a' }, { name: 'A' }], issues: [] }))).toEqual([{ pointer: '/sources/1/name', problem: 'repeats the name of /sources/0/name; a source name is unique, letter case does not count' }]);
    expect(problems(doc({ source: { name: 'a' }, sources: [{ name: 'A' }], issues: [] }))[0]!.pointer).toBe('/sources/0/name');
    expect(problems(doc({ sources: Array.from({ length: 51 }, (_, i) => ({ name: `s${i}` })), issues: [] })).map((p) => p.pointer)).toEqual(['/sources']);
    expect(problems(doc({ sources: [{ name: '' }, { system: 'x' }, { name: 'x'.repeat(81) }], issues: [] })).map((p) => p.pointer).sort()).toEqual(['/sources/0/name', '/sources/1/name', '/sources/2/name']);
  });

  it('needs source or sources', () => {
    const t = JSON.stringify({ format: ISSUE_IMPORT_FORMAT_2, issues: [] });
    expect(problems(t)).toEqual([{ pointer: '', problem: 'needs source or sources' }]);
    expect(() => parseIssueJson(t)).toThrow(/needs source or sources/);
  });

  it('checks the record URL of every entry like the one of source', () => {
    const bad = (u: string): string[] => problems(doc({ sources: [{ name: 'a' }, { name: 'b', recordUrl: u }], issues: [] })).map((p) => `${p.pointer} ${p.problem}`);
    expect(bad('https://r.example.com/{externalId}')).toEqual([]);
    expect(bad('https://r.example.com/{source}/{externalId}')).toEqual([]);
    expect(bad('https://r.example.com/{nope}')[0]).toMatch(/^\/sources\/1\/recordUrl .*\{nope\}/);
    expect(bad('javascript:{externalId}')[0]).toContain('/sources/1/recordUrl');
    expect(bad('https://r.example.com/{externalId}?token=1')[0]).toContain('secret');
    expect(bad('https://user:pw@r.example.com/{externalId}')[0]).toContain('/sources/1/recordUrl');
    expect(bad('mailto:x@example.com')[0]).toContain('https:');
  });

  it('the default set of properties is the source of the issue', () => {
    const p = parseIssueJson(doc({ issues: [issue('1', 'rfi', { properties: [{ name: 'Q', value: 'a' }] }), issue('2', 'punch', { properties: [{ name: 'Q', value: 'b' }] })] }));
    const plan = run(p);
    expect(plan.create.map((t) => Object.keys(t.field!.psets ?? {}))).toEqual([['rfi'], ['Punch']]);
  });
});

describe('planning with several sources', () => {
  const parsed = (): ParsedImport => parseIssueJson(doc({ issues: [issue('7', 'rfi'), issue('7', 'punch'), issue('8', 'rfi'), issue('7', 'RFI')] }));

  it('the same externalId under two sources makes two issues; under one source it is a duplicate', () => {
    const plan = run(parsed());
    expect(plan.counts).toMatchObject({ created: 3, duplicatesInFile: 1 });
    expect(plan.create.map((t) => `${t.field!.source}:${t.field!.externalId}`)).toEqual(['rfi:7', 'Punch:7', 'rfi:8']);
  });

  it('a second import updates each issue under its own source', () => {
    const first = run(parsed());
    const second = run(parsed(), first.create);
    expect(second.counts).toMatchObject({ created: 0, updated: 3 });
  });

  it('the record link comes from the source of the issue', () => {
    const plan = run(parsed());
    const links = plan.create.map((t) => (t.field!.links ?? []).filter((l) => l.kind === 'record').map((l) => `${l.url} ${l.label}`));
    expect(links).toEqual([['https://rfi.example.com/items/7 Record in rfi'], [], ['https://rfi.example.com/items/8 Record in rfi']]);
  });

  it('{source} works in a template, and a default template applies to sources without their own', () => {
    const p = parseIssueJson(doc({ issues: [issue('1', 'rfi'), issue('2', 'punch')] }));
    const plan = run(p, [], { recordUrl: 'https://all.example.com/{source}/{externalId}' });
    const rec = (i: number): string | undefined => plan.create[i]!.field!.links?.find((l) => l.kind === 'record')?.url;
    expect(rec(0)).toBe('https://rfi.example.com/items/1');
    expect(rec(1)).toBe('https://all.example.com/Punch/2');
  });

  it('complete flags only the issues of its own source', () => {
    const first = run(parseIssueJson(doc({ issues: [issue('1', 'rfi'), issue('2', 'rfi'), issue('1', 'punch'), issue('2', 'punch')] })));
    expect(first.counts.flagged).toBeUndefined();
    const again = run(parseIssueJson(doc({ issues: [issue('1', 'rfi'), issue('1', 'punch')] })), first.create);
    const flagged = again.update.filter((t) => t.labels.includes('not-in-source'));
    expect(flagged.map((t) => `${t.field!.source}:${t.field!.externalId}`)).toEqual(['Punch:2']);
    expect(again.counts.flagged).toBe(1);
  });

  it('a source with complete and no issue in the file is flagged whole', () => {
    const first = run(parseIssueJson(doc({ issues: [issue('1', 'rfi'), issue('1', 'punch')] })));
    const again = run(parseIssueJson(doc({ issues: [issue('1', 'rfi')] })), first.create);
    expect(again.update.filter((t) => t.labels.includes('not-in-source')).map((t) => t.field!.source)).toEqual(['Punch']);
  });

  it('counts the rows per source for the report, the console and the ledger', () => {
    const p = parseIssueJson(doc({ issues: [issue('1', 'rfi'), issue('2', 'rfi'), issue('3', 'punch')] }));
    const plan = run(p);
    expect(plan.sources).toEqual([{ name: 'rfi', rows: 2 }, { name: 'Punch', rows: 1 }]);
    const report = reportOf(plan, { file: 'x.json', format: 'json', source: 'rfi', ms: { parse: 0, scan: 0, plan: 0, adopt: 0 } });
    const c = fakeConsole();
    logImport(report, c.c);
    expect(c.lines).toContain('sources: rfi 2, Punch 1');
    expect(c.lines).toContain('source "rfi", format json');
    expect(ledgerData(report)['sources']).toEqual([{ name: 'rfi', rows: 2 }, { name: 'Punch', rows: 1 }]);
    expect(JSON.stringify(ledgerData(report))).not.toContain('t 1');
  });

  it('one source: the report and the console are as before', () => {
    const p = parseIssueJson(doc({ sources: [{ name: 'solo' }], issues: [issue('1', undefined), issue('2', undefined)] }));
    const plan = run(p);
    expect(plan.sources).toBeUndefined();
    const report = reportOf(plan, { file: 'x.json', format: 'json', source: 'solo', ms: { parse: 0, scan: 0, plan: 0, adopt: 0 } });
    const c = fakeConsole();
    logImport(report, c.c);
    expect(c.all).not.toContain('sources:');
    expect(ledgerData(report)['sources']).toBeUndefined();
  });
});

describe('the source column of a CSV', () => {
  const v2 = 'externalId,title,source,Q [text]\n1,One,rfi,a\n1,Two,punch,b\n2,Three,,c\n3,Four,RFI,d\n';

  it('is the source of each row in a file with typed headers; an empty cell is the default source', () => {
    const p = parseIssueCsv(v2);
    expect(p.meta?.version).toBe(2);
    expect(detectMapping(p, { storeys: [], templates: [] }).find((m) => m.column === 'source')!.target).toBe('source');
    const plan = planImport(p, optionsOf(p, { source: 'dflt' }), null, ctxOf(null));
    expect(plan.create.map((t) => `${t.field!.source}:${t.field!.externalId}`)).toEqual(['rfi:1', 'punch:1', 'dflt:2', 'rfi:3']);
    expect(plan.sources).toEqual([{ name: 'rfi', rows: 2 }, { name: 'punch', rows: 1 }, { name: 'dflt', rows: 1 }]);
    expect(plan.create[0]!.field!.psets).toEqual({ rfi: { Q: 'a' } });
  });

  it('the dialog record link and Complete apply to every source with rows', () => {
    const p = parseIssueCsv(v2);
    const first = planImport(p, optionsOf(p, { source: 'dflt', recordUrl: 'https://x.example.com/{source}/{externalId}' }), null, ctxOf(null));
    expect(first.create.map((t) => t.field!.links?.[0]?.url)).toEqual(['https://x.example.com/rfi/1', 'https://x.example.com/punch/1', 'https://x.example.com/dflt/2', 'https://x.example.com/rfi/3']);
    const small = parseIssueCsv('externalId,title,source,Q [text]\n1,One,rfi,a\n');
    const again = planImport(small, optionsOf(small, { source: 'dflt', complete: true }), null, ctxOf(null, { topics: first.create }));
    expect(again.update.filter((t) => t.labels.includes('not-in-source')).map((t) => t.field!.externalId)).toEqual(['3']);
  });

  it('in a file with plain headers (version 1) it stays a property of the set Field', () => {
    const p = parseIssueCsv('externalId,title,source\n1,One,rfi\n');
    expect(p.meta).toBeUndefined();
    expect(detectMapping(p, { storeys: [], templates: [] }).find((m) => m.column === 'source')!.target).toEqual({ pset: 'Field', prop: 'source' });
    const plan = planImport(p, optionsOf(p, { source: 'dflt' }), null, ctxOf(null));
    expect(plan.create[0]!.field).toMatchObject({ source: 'dflt', psets: { Field: { source: 'rfi' } } });
    expect(plan.sources).toBeUndefined();
  });
});

describe('one source behaves as before', () => {
  it('a v2 file with source gives its recordUrl and complete to the options, and every row its name', () => {
    const p = parseIssueJson(JSON.stringify({ format: ISSUE_IMPORT_FORMAT_2, source: { name: 'one', recordUrl: 'https://o.example.com/{externalId}', complete: true }, issues: [issue('1', undefined)] }));
    expect(p.meta).toMatchObject({ sourceName: 'one', recordUrl: 'https://o.example.com/{externalId}', complete: true });
    expect(p.meta?.sources).toBeUndefined();
    expect(p.rows[0]!.source).toBeUndefined();
    const plan = run(p);
    expect(plan.create[0]!.field).toMatchObject({ source: 'one' });
    expect(plan.create[0]!.field!.links![0]!.url).toBe('https://o.example.com/1');
  });

  it('the schema file is the generated one and asks for source or sources', () => {
    const file = JSON.parse(readFileSync(fileURLToPath(new URL('../public/schemas/xray-issue-import-2.schema.json', import.meta.url)), 'utf8'));
    expect(file).toEqual(JSON.parse(JSON.stringify(buildSchema2())));
    const d = (file.$defs as Record<string, { required: string[]; anyOf: unknown }>)['document']!;
    expect(d.required).toEqual(['format', 'issues']);
    expect(d.anyOf).toEqual([{ required: ['source'] }, { required: ['sources'] }]);
  });
});

describe('the sample fzk-mixed.json', () => {
  const text = readFileSync(fileURLToPath(new URL('../public/samples/fzk-mixed.json', import.meta.url)), 'utf8');
  it('validates and holds three sources', () => {
    expect(validateImportDocumentV2(JSON.parse(text)).problems).toEqual([]);
    const p = parseIssueJson(text);
    expect(p.meta?.sources?.map((s) => s.name)).toEqual(['fzk-rfi', 'fzk-punch', 'fzk-inspection']);
    expect(p.meta?.sources?.find((s) => s.name === 'fzk-rfi')?.recordUrl).toBeTruthy();
    expect(p.meta?.sources?.find((s) => s.name === 'fzk-punch')?.complete).toBe(true);
    const plan = run(p);
    expect(plan.counts).toMatchObject({ created: 12, errors: 0 });
    expect(plan.sources).toEqual([{ name: 'fzk-rfi', rows: 4 }, { name: 'fzk-punch', rows: 5 }, { name: 'fzk-inspection', rows: 3 }]);
  });
});
