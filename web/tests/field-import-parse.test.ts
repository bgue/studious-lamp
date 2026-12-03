import { describe, expect, it } from 'vitest';
import { fieldFixture } from './field-helpers';
import { IMPORT_LIMITS, ImportLimitError, cleanHeaders, formatOfName, parseIssueCsv, parseIssueJson, parseIssueListAsync, sniffIssueList } from '../src/issues/importParse';

const fx = fieldFixture;

describe('field import: csv', () => {
  it('reads the small fixture with row numbers (header is row 1)', () => {
    const p = parseIssueCsv(fx('punch-small.csv'));
    expect(p.format).toBe('csv');
    expect(p.columns.slice(0, 6)).toEqual(['ID', 'Title', 'Type', 'Status', 'Priority', 'Tag']);
    expect(p.rows).toHaveLength(10);
    expect(p.rows[0]!.row).toBe(2);
    expect(p.rows[0]!.cells.Tag).toBe('P-101A');
    expect(p.errors).toEqual([]);
  });
  it('accepts a BOM, semicolons, quotes and CRLF', () => {
    const p = parseIssueCsv('\uFEFFid;title;note\r\n1;"A; B";"say ""hi"""\r\n2;plain;\r\n');
    expect(p.columns).toEqual(['id', 'title', 'note']);
    expect(p.rows[0]!.cells).toEqual({ id: '1', title: 'A; B', note: 'say "hi"' });
    expect(p.rows[1]!.cells.note).toBe('');
  });
  it('makes headers unique and non-empty', () => {
    expect(cleanHeaders(['a', 'a', '', ' b '])).toEqual(['a', 'a_2', 'column 3', 'b']);
  });
  it('reports a row with more cells than the header and keeps going', () => {
    const p = parseIssueCsv('a,b\n1,2\n1,2,3\n4,5\n');
    expect(p.rows.map((r) => r.row)).toEqual([2, 4]);
    expect(p.errors).toEqual([{ row: 3, problem: 'more cells than header columns' }]);
  });
  it('cuts cells: 2000 characters for a description, 200 for the rest', () => {
    const p = parseIssueCsv(`Title,Description\n${'t'.repeat(500)},${'d'.repeat(5000)}\n`);
    expect(p.rows[0]!.cells.Title).toHaveLength(IMPORT_LIMITS.cellChars);
    expect(p.rows[0]!.cells.Description).toHaveLength(IMPORT_LIMITS.descriptionChars);
  });
  it('stops over the row, column and size limits before anything is read', () => {
    const many = 'a\n' + '1\n'.repeat(IMPORT_LIMITS.maxRows + 1);
    expect(() => parseIssueCsv(many)).toThrow(ImportLimitError);
    expect(() => parseIssueCsv(Array.from({ length: 201 }, (_, i) => `c${i}`).join(',') + '\n1\n')).toThrow(/201 columns/);
    expect(() => parseIssueCsv('a\n' + 'x'.repeat(IMPORT_LIMITS.maxBytes + 1))).toThrow(/10 MB/);
    expect(() => parseIssueCsv('')).toThrow(ImportLimitError);
    // exactly at the limit is fine
    expect(parseIssueCsv('a\n' + '1\n'.repeat(IMPORT_LIMITS.maxRows)).rows).toHaveLength(IMPORT_LIMITS.maxRows);
  });
});

describe('field import: json', () => {
  it('reads { issues: [...] } and makes dotted columns of nested objects', () => {
    const p = parseIssueJson(fx('punch-small.json'));
    expect(p.format).toBe('json');
    expect(p.rows).toHaveLength(5);
    expect(p.columns).toContain('psets.Field.Specialty');
    expect(p.columns).toContain('position.x');
    expect(p.rows[0]!.cells['psets.Field.Cost']).toBe('120.5');
    expect(p.rows[4]!.cells.labels).toBe('wall;paint');
    expect(p.rows[0]!.row).toBe(2);
  });
  it('reads a bare array and flags a non-object entry', () => {
    const p = parseIssueJson('[{"id":1,"ok":true,"gone":null},5,{"id":2}]');
    expect(p.rows.map((r) => r.cells.id)).toEqual(['1', '2']);
    expect(p.rows[0]!.cells).toEqual({ id: '1', ok: 'true', gone: '' });
    expect(p.errors).toEqual([{ row: 3, problem: 'not an object' }]);
  });
  it('rejects text that is not a list', () => {
    expect(() => parseIssueJson('{"a":1}')).toThrow(ImportLimitError);
    expect(() => parseIssueJson('{nope')).toThrow(/not valid JSON/);
  });
});

describe('field import: async and sniff', () => {
  it('works in slices of 2,000 rows and yields between them', async () => {
    const text = 'id,title\n' + Array.from({ length: 4500 }, (_, i) => `${i},t${i}`).join('\n');
    let yields = 0;
    const seen: number[] = [];
    const p = await parseIssueListAsync('csv', text, (d) => seen.push(d), async () => { yields++; });
    expect(p.rows).toHaveLength(4500);
    expect(yields).toBe(3);
    expect(seen).toEqual([2000, 4000, 4500]);
    expect(p.rows[4499]!.cells.id).toBe('4499');
  });
  it('gives the same result for json', async () => {
    const text = JSON.stringify(Array.from({ length: 2500 }, (_, i) => ({ id: i, psets: { Field: { a: i } } })));
    const p = await parseIssueListAsync('json', text, undefined, async () => {});
    expect(p.rows).toHaveLength(2500);
    expect(p.columns).toEqual(['id', 'psets.Field.a']);
  });
  it('recognises an issue list and leaves other files alone', () => {
    expect(sniffIssueList('punch.csv', fx('punch-small.csv'))).toBe('csv');
    expect(sniffIssueList('punch.json', fx('punch-small.json'))).toBe('json');
    expect(sniffIssueList('people.csv', 'first,last,age\nA,B,3\n')).toBeNull();
    expect(sniffIssueList('data.json', '{"a":1}')).toBeNull();
    expect(sniffIssueList('data.json', '[1,2]')).toBeNull();
    expect(sniffIssueList('model.ifc', 'ISO-10303-21;')).toBeNull();
    expect(formatOfName('a.JSON')).toBe('json');
  });
});
