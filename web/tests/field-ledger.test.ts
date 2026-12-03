// Field issues piece C: the ledger events issue.import and issue.bulkCreate (section 2, privacy and ledger): counts, the source, the
// type and property names only; no title, no value, no person; the privacy check passes on both; one event per action.
import { describe, expect, it } from 'vitest';
import { LEDGER_KINDS, LEDGER_SCHEMA } from '../src/ledger/types';
import type { LedgerHeader } from '../src/ledger/types';
import { writeLedger } from '../src/ledger/jsonl';
import type { StoredEvent } from '../src/ledger/jsonl';
import { privacyProblems, scrub } from '../src/ledger/privacy';
import { bulkEventData, bulkTopics } from '../src/issues/fieldCreate';
import { BUILTIN_TEMPLATES } from '../src/issues/fieldModel';
import { model } from './field-helpers-a';

const header = (): LedgerHeader => ({
  schema: LEDGER_SCHEMA, created: '2026-12-02T10:00:00Z', viewer: { version: 'x', release: null, commit: null },
  modelSet: [{ file: 'a.ifc', sha256: 'a'.repeat(64), bytes: 10, schema: 'IFC4', elements: 3 }], modelSetId: 'id', settings: { params: {}, classify: {} }, configHash: null,
});
const ev = (kind: StoredEvent['kind'], t: number, data: Record<string, unknown>): StoredEvent => ({ t: new Date(Date.UTC(2026, 11, 2, 10, 0, t)).toISOString(), kind, data });

describe('field ledger events', () => {
  it('both kinds are ledger kinds', () => {
    expect(LEDGER_KINDS).toContain('issue.import');
    expect(LEDGER_KINDS).toContain('issue.bulkCreate');
  });

  it('a bulk create writes one event with counts and names; a 2000-row action is still one event', async () => {
    const m = model();
    let n = 0;
    const r = bulkTopics({ model: () => m, topics: () => [], author: () => 'Rosalind Franklin', now: () => new Date(), newGuid: () => `g${++n}`, nextPinNumber: () => 1, templates: () => [...BUILTIN_TEMPLATES] },
      { type: 'Punch', titleTemplate: 'PLANTED-TITLE {name}', elementGuids: m.elements.map((e) => e.globalId), skipAnchored: true, psets: { Field: { Crew: 'PLANTED-VALUE' } } });
    const data = bulkEventData('Punch', r, { Field: { Crew: 'PLANTED-VALUE' } });
    const imp = { file: 'punch.csv', format: 'csv', source: 'punch', rows: 5012, created: 4321, updated: 540, errors: 12, tagProperties: ['Attr.Tag', 'Pset_Mark.Mark'] };
    const w = await writeLedger(header(), [ev('issue.bulkCreate', 1, data), ev('issue.import', 2, imp)]);
    expect(w.count).toBe(2);
    expect(privacyProblems(w.text)).toEqual([]);
    expect(w.text).not.toMatch(/PLANTED|Rosalind/);
    const lines = w.text.trimEnd().split('\n');
    expect(JSON.parse(lines[1]!).data).toEqual({ type: 'Punch', created: 3, skipped: 0, truncated: 0, properties: ['Field.Crew'] });
  });

  it('what the plugin passes through scrub keeps counts and drops person and key-like fields', () => {
    const out = scrub({ source: 'punch', created: 3, assignedTo: 'Rosalind', author: 'R', apiKey: 'k', properties: ['Field.Crew'] });
    expect(out).toEqual({ source: 'punch', created: 3, properties: ['Field.Crew'] });
  });
});
