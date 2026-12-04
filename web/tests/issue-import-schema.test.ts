// @vitest-environment node
// The published issue import format xray-issue-import/1: the schema file, its validity, the validator, the parser and the docs agree; the shipped
// samples and fixtures validate; the operator prints it. Regenerate the generated files with `UPDATE_ISSUE_IMPORT=1 npx vitest run tests/issue-import-schema.test.ts`.
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it } from 'vitest';
import { CANONICAL, PERSON_SYNONYMS, SYNONYMS, detectMapping } from '../src/issues/importMap';
import { ImportLimitError, parseIssueCsv, parseIssueJson, parseIssueListAsync, sniffIssueList } from '../src/issues/importParse';
import { ISSUE_FIELDS, ISSUE_IMPORT_FORMAT, ISSUE_IMPORT_SCHEMA_FILE, buildSchema, canonicalOnly, csvTemplate, fieldTable, importSchemaText, referenceMarkdown } from '../src/issues/importSchema';
import { rowOfPointer, validateImportDocument, validateValue } from '../src/issues/importValidate';
import { logImport, reportOf } from '../src/issues/importLog';
import { planImport } from '../src/issues/importPlan';
import { ctxOf, fakeConsole, optionsFor, smallModel } from './field-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

const webRoot = join(__dirname, '..');
const schemaPath = join(webRoot, 'public', 'schemas', ISSUE_IMPORT_SCHEMA_FILE);
const docPath = join(webRoot, 'docs-features', 'issue-import.md');
const samples = join(webRoot, 'public', 'samples');
const fixtures = join(__dirname, 'fixtures', 'field');
const read = (p: string): string => readFileSync(p, 'utf8');
const update = process.env.UPDATE_ISSUE_IMPORT === '1';
const schemaText = (): string => importSchemaText('json-schema').text;
const BEGIN = '<!-- fields:start -->';
const END = '<!-- fields:end -->';
const docWithTable = (doc: string): string => doc.slice(0, doc.indexOf(BEGIN) + BEGIN.length) + `\n${fieldTable()}\n` + doc.slice(doc.indexOf(END));

if (update) {
  writeFileSync(schemaPath, schemaText());
  writeFileSync(docPath, docWithTable(read(docPath)));
}

const doc = (issues: unknown[], extra: Record<string, unknown> = {}): string => JSON.stringify({ format: ISSUE_IMPORT_FORMAT, issues, ...extra });

describe('the schema file', () => {
  it('is the one the code builds', () => {
    expect(read(schemaPath)).toBe(schemaText());
  });

  it('is a valid draft 2020-12 schema in the subset the validator knows', () => {
    const s = buildSchema() as Record<string, unknown>;
    expect(s.$schema).toBe('https://json-schema.org/draft/2020-12/schema');
    expect(s.$id).toMatch(/^https:\/\/.+\/xray-issue-import-1\.schema\.json$/);
    expect(typeof s.title).toBe('string');
    expect(typeof s.description).toBe('string');
    const known = new Set(['$schema', '$id', '$ref', '$defs', 'title', 'description', 'examples', 'oneOf', 'type', 'enum', 'const', 'required', 'properties', 'additionalProperties', 'items', 'minItems', 'maxItems', 'minLength', 'minimum', 'maximum', 'pattern']);
    const types = new Set(['string', 'number', 'integer', 'boolean', 'object', 'array', 'null']);
    const refs: string[] = [];
    const walk = (n: unknown, inProps = false): void => {
      if (Array.isArray(n)) { n.forEach((x) => walk(x)); return; }
      if (n === null || typeof n !== 'object') return;
      for (const [k, v] of Object.entries(n as Record<string, unknown>)) {
        if (!inProps && !known.has(k)) throw new Error(`unknown keyword ${k}`);
        if (!inProps && k === '$ref') refs.push(v as string);
        if (!inProps && k === 'type') for (const t of Array.isArray(v) ? v : [v]) expect(types.has(t as string), String(t)).toBe(true);
        if (!inProps && k === 'pattern') new RegExp(v as string);
        if (!inProps && k === 'required') expect(Array.isArray(v)).toBe(true);
        if (k === 'examples') continue;
        walk(v, k === 'properties' || k === '$defs');
      }
    };
    walk(s);
    const defs = s.$defs as Record<string, unknown>;
    for (const r of refs) expect(defs[r.replace('#/$defs/', '')], r).toBeTruthy();
  });

  it('has examples that validate against it', () => {
    const s = buildSchema() as { examples: unknown[] };
    expect(s.examples.length).toBeGreaterThan(0);
    for (const e of s.examples) {
      const v = validateImportDocument(e);
      expect(v.problems).toEqual([]);
      expect(parseIssueJson(JSON.stringify(e)).errors).toEqual([]);
    }
  });
});

describe('agreement of schema, parser and docs', () => {
  const issueProps = (): string[] => Object.keys((buildSchema().$defs as Record<string, { properties: object }>).issue!.properties);

  it('schema properties, field table and CANONICAL name the same keys', () => {
    const keys = ISSUE_FIELDS.map((f) => f.key);
    expect(issueProps()).toEqual(keys);
    expect(canonicalOnly()).toEqual([]);
    expect(keys.filter((k) => k !== 'props').sort()).toEqual(Object.keys(CANONICAL).sort());
  });

  it('a file that declares the format maps every canonical key to its target with confidence 1', () => {
    const issue: Record<string, unknown> = { title: 'T', externalId: 'A-1', type: 'Punch', status: 'Open', priority: 'High', description: 'd', due: '2027-01-15', level: '1', tag: 'ABC', globalId: '0123456789012345678901', x: 1, y: 2, z: 3, lat: 1, lon: 2, elevation: 4, assignee: 'a', labels: ['a'], props: { Field: { Area: 'North' } } };
    expect(Object.keys(issue).sort()).toEqual(ISSUE_FIELDS.map((f) => f.key).sort());
    const parsed = parseIssueJson(doc([issue]));
    expect(parsed.errors).toEqual([]);
    const map = new Map(detectMapping(parsed, { storeys: [], templates: [] }).map((m) => [m.column, m]));
    for (const [key, target] of Object.entries(CANONICAL)) expect(map.get(key), key).toMatchObject({ target, confidence: 1 });
    expect(map.get('props.Field.Area')).toMatchObject({ target: { pset: 'Field', prop: 'Area' }, confidence: 1 });
  });

  it('every header synonym of the code is in the docs and the field table', () => {
    const text = read(docPath);
    const all = new Set<string>([...Object.values(SYNONYMS).flat(), ...PERSON_SYNONYMS]);
    const table = fieldTable();
    for (const w of all) expect(table.includes(`\`${w}\``), w).toBe(true);
    expect(text).toContain(table);
    for (const f of ISSUE_FIELDS) expect(text).toContain(`\`${f.key}\``);
  });

  it('the docs state the limits of the code', async () => {
    const { IMPORT_LIMITS } = await import('../src/issues/importParse');
    const text = read(docPath);
    expect(text).toContain(`${IMPORT_LIMITS.maxBytes / 1024 / 1024} MB`);
    expect(text).toContain(IMPORT_LIMITS.maxRows.toLocaleString('en-US'));
    expect(text).toContain(`${IMPORT_LIMITS.maxColumns} columns`);
    expect(text).toContain(ISSUE_IMPORT_FORMAT);
    expect((buildSchema().$defs as Record<string, { maxItems: number }>).issues!.maxItems).toBe(IMPORT_LIMITS.maxRows);
  });

  it('the manual section lists the same keys', () => {
    const m = read(join(webRoot, '..', 'docs', 'manual', '15-issues.md'));
    for (const f of ISSUE_FIELDS) expect(m).toContain(`\`${f.key}\``);
    expect(m).toContain(ISSUE_IMPORT_FORMAT);
  });

  it('the CSV template reads back with the canonical targets', () => {
    const p = parseIssueCsv(csvTemplate());
    expect(p.errors).toEqual([]);
    expect(sniffIssueList('t.csv', csvTemplate())).toBe('csv');
    const map = new Map(detectMapping(p, { storeys: [], templates: [] }).map((m) => [m.column, m.target]));
    for (const [key, target] of Object.entries(CANONICAL)) expect(map.get(key), key).toEqual(target);
    expect(map.get('Field.Specialty')).toEqual({ pset: 'Field', prop: 'Specialty' });
  });
});

describe('the validator', () => {
  it('lists problems with JSON pointer and row, without any value of the file', () => {
    const text = doc([
      { title: 'ok', externalId: 'A' },
      { title: 'Secret title', lat: 120, due: '15.01.2027' },
      { externalId: 'B' },
      'text',
      { title: 'x', globalId: 'short', labels: [1], props: { Field: { n: { deep: 1 } } } },
    ]);
    const p = parseIssueJson(text);
    expect(p.rows.map((r) => r.row)).toEqual([2]);
    expect(p.errors.map((e) => [e.row, e.column, e.problem])).toEqual([
      [3, '/issues/1/lat', 'must be at most 90'],
      [3, '/issues/1/due', 'has the wrong form'],
      [4, '/issues/2/title', 'is required'],
      [5, '/issues/3', 'must be an object'],
      [6, '/issues/4/globalId', 'has the wrong form'],
      [6, '/issues/4/labels/0', 'must be a string'],
      [6, '/issues/4/props/Field/n', 'must be a string or a number or a boolean'],
    ]);
    expect(p.meta?.validation).toEqual({ format: ISSUE_IMPORT_FORMAT, issues: 5, invalid: 4, errors: 7 });
    expect(JSON.stringify(p.errors)).not.toContain('Secret');
  });

  it('stops on a problem in the header of the document, with pointers', () => {
    expect(() => parseIssueJson(JSON.stringify({ format: ISSUE_IMPORT_FORMAT }))).toThrow(/\/issues is required/);
    expect(() => parseIssueJson(JSON.stringify({ format: ISSUE_IMPORT_FORMAT, issues: [], units: 'km' }))).toThrow(/\/units must be one of "m", "mm", "ft"/);
    expect(() => parseIssueJson(JSON.stringify({ format: ISSUE_IMPORT_FORMAT, issues: [], source: {} }))).toThrow(/\/source\/name is required/);
    expect(() => parseIssueJson(JSON.stringify({ format: 'xray-issue-import/2', issues: [] }))).toThrow(/"xray-issue-import\/2".*xray-issue-import\/1/);
    expect(() => parseIssueJson(JSON.stringify({ format: 7, issues: [] }))).toThrow(ImportLimitError);
  });

  it('the async parser gives the same result', async () => {
    const text = doc([{ title: 'a' }, { lat: 91, title: 'b' }], { source: { name: 'plant' }, units: 'mm', frame: 'viewer' });
    const a = parseIssueJson(text);
    const b = await parseIssueListAsync('json', text, undefined, async () => {});
    expect(b).toEqual(a);
    expect(a.meta).toMatchObject({ declared: true, sourceName: 'plant', units: 'mm', frame: 'viewer' });
  });

  it('old JSON without the format still imports, unvalidated', () => {
    const p = parseIssueJson(JSON.stringify({ issues: [{ id: '1', lat: 500 }] }));
    expect(p.rows).toHaveLength(1);
    expect(p.meta).toBeUndefined();
    expect(parseIssueJson(JSON.stringify([{ title: 'a' }, { title: 'b' }])).rows).toHaveLength(2);
  });

  it('knows pointers and rows', () => {
    expect(rowOfPointer('/issues/0/title')).toBe(2);
    expect(rowOfPointer('/12')).toBe(14);
    expect(rowOfPointer('/units')).toBe(1);
    const out: Array<{ pointer: string; problem: string }> = [];
    validateValue({ a: 1 }, { type: 'object', additionalProperties: false, properties: {} }, {}, '', out);
    expect(out).toEqual([{ pointer: '/a', problem: 'is not allowed here' }]);
  });

  it('puts the validation counts in the console summary and the report', () => {
    const model = smallModel();
    const parsed = parseIssueJson(doc([{ externalId: '1', title: 'a', x: 1, y: 1, z: 1 }, { externalId: '2', lat: 99 }]));
    const o = optionsFor(parsed, model, {});
    const plan = planImport(parsed, o, null, ctxOf(model));
    const r = reportOf(plan, { file: 'p.json', format: 'json', source: 'p', ms: { parse: 1, scan: 0, plan: 1, adopt: 1 }, ...(parsed.meta?.validation ? { validation: parsed.meta.validation } : {}) });
    const k = fakeConsole();
    logImport(r, k.c);
    expect(k.lines).toContain('schema xray-issue-import/1: 2 issues checked, 1 with problems (not imported), 2 problems');
    expect(r.errors.map((e) => e.column)).toEqual(['/issues/1/title', '/issues/1/lat']);
  });
});

describe('the shipped samples and fixtures validate', () => {
  it('the process plant JSON sample is a document in this format with the same issues as the CSV', () => {
    const text = read(join(samples, 'process-plant-punch.json'));
    const v = validateImportDocument(JSON.parse(text));
    expect(v.problems).toEqual([]);
    expect(v.summary.issues).toBe(60);
    const j = parseIssueJson(text);
    const c = parseIssueCsv(read(join(samples, 'process-plant-punch.csv')));
    expect(j.errors).toEqual([]);
    expect(j.rows).toHaveLength(c.rows.length);
    expect(j.meta?.sourceName).toBe('process-plant-punch');
    const m = new Map(detectMapping(j, { storeys: [], templates: [] }).map((x) => [x.column, x.target]));
    expect(m.get('externalId')).toBe('externalId');
    expect(m.get('props.Field.Discipline')).toEqual({ pset: 'Field', prop: 'Discipline' });
    expect(j.rows[0]!.cells.externalId).toBe(c.rows[0]!.cells.ID);
    expect(j.rows.map((r) => r.cells.tag ?? '')).toEqual(c.rows.map((r) => r.cells.Tag));
  });

  it.each(['process-plant-punch.csv', 'bridge-inspection.csv'])('%s reads without errors and maps id and title', (f) => {
    const p = parseIssueCsv(read(join(samples, f)));
    expect(p.errors).toEqual([]);
    const targets = detectMapping(p, { storeys: [], templates: [] }).map((m) => m.target);
    expect(targets).toContain('externalId');
    expect(targets).toContain('title');
    expect(targets).toContain('type');
  });

  it('punch-small.csv reads without errors; punch-small.json validates as a document', () => {
    expect(parseIssueCsv(read(join(fixtures, 'punch-small.csv'))).errors).toEqual([]);
    const issues = (JSON.parse(read(join(fixtures, 'punch-small.json'))) as { issues: unknown[] }).issues;
    const v = validateImportDocument({ format: ISSUE_IMPORT_FORMAT, issues });
    expect(v.problems).toEqual([]);
    expect(parseIssueJson(read(join(fixtures, 'punch-small.json'))).errors).toEqual([]);
  });
});

describe('operator issues.importSchema', () => {
  const dir = mkdtempSync(join(tmpdir(), 'xray-schema-'));
  afterAll(() => rmSync(dir, { recursive: true, force: true }));
  async function cli(argv: string[]): Promise<{ code: number; out: string; err: string }> {
    let out = '';
    let err = '';
    const code = (await run(argv, { out: (s: string) => (out += `${s}\n`), err: (s: string) => (err += `${s}\n`) })) as number;
    return { code, out, err };
  }

  it('writes the schema to --out, exactly the published file', async () => {
    const f = join(dir, 'schema.json');
    const r = await cli(['run', 'issues.importSchema', '--param', 'format=json-schema', '--out', f]);
    expect(r.code).toBe(0);
    expect(read(f)).toBe(read(schemaPath));
  });

  it('writes the CSV template and the reference, and returns the text without --out when write is off', async () => {
    const f = join(dir, 'template.csv');
    expect((await cli(['run', 'issues.importSchema', '--param', 'format=csv-template', '--out', f])).code).toBe(0);
    expect(read(f)).toBe(csvTemplate());
    const g = join(dir, 'format.md');
    expect((await cli(['run', 'issues.importSchema', '--param', 'format=markdown', '--out', g])).code).toBe(0);
    expect(read(g)).toBe(referenceMarkdown());
    const r = await cli(['run', 'issues.importSchema', '--param', 'write=false', '--json']);
    expect(r.code).toBe(0);
    const j = JSON.parse(r.out);
    expect(j.value).toMatchObject({ format: 'json-schema', schema: ISSUE_IMPORT_FORMAT, written: false });
    expect(JSON.parse(j.value.text)).toEqual(buildSchema());
  });

  it('rejects an unknown format and is listed for cli, palette and mcp', async () => {
    expect((await cli(['run', 'issues.importSchema', '--param', 'format=xsd', '--out', join(dir, 'x')])).code).toBe(1);
    const list = await cli(['ops', 'show', 'issues.importSchema', '--json']);
    const e = JSON.parse(list.out);
    expect(e).toMatchObject({ id: 'issues.importSchema', effect: 'read' });
    expect(e.surfaces).toEqual(['palette', 'cli', 'mcp']);
  });
});
