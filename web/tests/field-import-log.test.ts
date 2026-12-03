import { describe, expect, it } from 'vitest';
import { LOG_ROW_CAP, ledgerData, logCancelled, logImport, reportOf } from '../src/issues/importLog';
import { planImport, tagsOf } from '../src/issues/importPlan';
import { parseIssueCsv } from '../src/issues/importParse';
import { modelTagSource, scanTags } from '../src/issues/tagIndex';
import { createImportDialog } from '../src/issues/importUi';
import { ctxOf, fakeConsole, fakeHost, fieldFixture, generatePunch, optionsFor, pumpModel, smallModel } from './field-helpers';

const meta = { file: 'punch.csv', format: 'csv' as const, source: 'punch', ms: { parse: 40, scan: 120, plan: 60, adopt: 90 } };
const noYield = async (): Promise<void> => {};

async function smallReport(keepPeople = false) {
  const model = smallModel();
  const parsed = parseIssueCsv(fieldFixture('punch-small.csv'));
  const o = optionsFor(parsed, model, { keepPeople });
  const scan = await scanTags(tagsOf(parsed, o), modelTagSource(model), { yielder: noYield });
  return reportOf(planImport(parsed, o, scan, ctxOf(model)), meta);
}

describe('field import log (design 4.6)', () => {
  it('prints the exact lines', async () => {
    const r = await smallReport();
    const k = fakeConsole();
    logImport(r, k.c);
    expect(k.lines.slice(0, 11)).toEqual([
      'GROUP [field-import] punch.csv: 10 rows, 8 created, 0 updated, 2 errors (310 ms)',
      'source "punch", format csv',
      'anchored by tag: 4 (Attr.Tag 4; exact 3, loose 1, zeros 0, token 0)',
      'ambiguous tag: 2 (chosen by x,y,z 1, left ambiguous 1)',
      'placed by x,y,z: 1',
      'placed by lat/lon: 0',
      'unplaced: 3',
      'duplicates updated: 0, duplicates in file: 1, not in file: 0',
      'level: from element 1, from z 0, from file 4, none 3',
      'time: parse 40 ms, scan 120 ms, plan 60 ms, adopt 90 ms',
      'TABLE',
    ]);
    expect(k.lines[11]).toBe('TABLE');
    expect(k.lines[12]).toBe('END');
    expect(k.tables[0]).toEqual([
      { row: 10, column: 'ID', problem: 'duplicate in file: first row wins' },
      { row: 11, column: '', problem: 'coordinates outside the model: check unit and frame' },
    ]);
    // unmatched: rows of created issues without an element
    expect(k.tables[1]).toEqual([
      { row: 6, externalId: '5', tag: 'P-102', placed: 'none', reason: 'tag matches several elements', candidates: 2 },
      { row: 7, externalId: '6', tag: '', placed: 'xyz', reason: '', candidates: 0 },
      { row: 8, externalId: '7', tag: 'ZZ-999', placed: 'none', reason: 'tag not found in model', candidates: 0 },
      { row: 9, externalId: '8', tag: 'M-77', placed: 'none', reason: 'tag not found in model', candidates: 0 },
    ]);
  });
  it('holds no title, description, person or property value; keeping people changes nothing in the log', async () => {
    for (const keep of [false, true]) {
      const k = fakeConsole();
      logImport(await smallReport(keep), k.c);
      const all = k.all;
      for (const secret of ['Maria', 'Jonas', 'Planted', 'Leaking seal', 'Valve stuck', 'Mechanical', 'Electrical', 'tester', 'Crack in slab']) expect(all).not.toContain(secret);
    }
  });
  it('the ledger data names the source, format, counts and tag properties only', async () => {
    const d = ledgerData(await smallReport());
    expect(d).toMatchObject({ source: 'punch', format: 'csv', rows: 10, created: 8, tagProperties: ['Attr.Tag'] });
    const s = JSON.stringify(d);
    for (const secret of ['Maria', 'Leaking', 'Mechanical', 'P-101A']) expect(s).not.toContain(secret);
  });
  it('caps the tables at 200 rows and says how many more', () => {
    const m = pumpModel(10, 1);
    const parsed = parseIssueCsv('ID,Title,X,Y\n' + Array.from({ length: 450 }, (_, i) => `${i},Title number ${i},9000,9000`).join('\n'));
    const plan = planImport(parsed, optionsFor(parsed, m, { tagProperties: [] }), null, ctxOf(m));
    expect(plan.errors).toHaveLength(450);
    const k = fakeConsole();
    logImport(reportOf(plan, meta), k.c);
    expect(k.tables[0]).toHaveLength(LOG_ROW_CAP);
    expect(k.lines).toContain('... and 250 more');
  });
  it('prints no tables when there is nothing to list, and one line when cancelled', async () => {
    const m = smallModel();
    const parsed = parseIssueCsv('ID,Title,Tag\n1,Leaking seal,P-101A\n');
    const o = optionsFor(parsed, m);
    const scan = await scanTags(tagsOf(parsed, o), modelTagSource(m), { yielder: noYield });
    const k = fakeConsole();
    logImport(reportOf(planImport(parsed, o, scan, ctxOf(m)), meta), k.c);
    expect(k.tables).toHaveLength(0);
    expect(k.lines.at(-1)).toBe('END');
    const lines: string[] = [];
    logCancelled('punch.csv', { log: (s?: unknown) => { lines.push(String(s)); } });
    expect(lines).toEqual(['[field-import] punch.csv: cancelled, nothing changed']);
  });
});

describe('field import: generator truth', () => {
  it('generator truth: 5,000 rows are counted as generated', async () => {
    const m = pumpModel(2000, 2);
    const g = generatePunch(5000, m);
    const parsed = parseIssueCsv(g.csv);
    const o = optionsFor(parsed, m, { tagProperties: ['Pset_Mark.Mark'] });
    const scan = await scanTags(tagsOf(parsed, o), modelTagSource(m), { yielder: noYield });
    expect(scan.suggested).toEqual(['Pset_Mark.Mark']);
    const plan = planImport(parsed, o, scan, ctxOf(m));
    const k = fakeConsole();
    logImport(reportOf(plan, meta), k.c);
    expect(plan.counts.byTag).toBe(g.byTag);
    expect(k.all).not.toContain(g.person);
    expect(typeof createImportDialog(fakeHost(m)).open).toBe('function');
  });
});
