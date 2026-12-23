// @vitest-environment node
// Format 2 in the issue model and its exports: the field block (clean, copy, private), the BCF round trip of links and properties, the pin detail of the
// exported pages (links, private properties), the PDF sheet, the export plan, and the anchors upstreamId and space.
import { describe, expect, it } from 'vitest';
import { emptyProject } from '../src/bcf/model';
import type { BcfVersion } from '../src/bcf/model';
import { parseBcf } from '../src/bcf/parse';
import { writeBcf } from '../src/bcf/write';
import { sidecarJson } from '../src/bcf/sidecar';
import { readZip } from '../src/bcf/zip';
import { cleanField, cloneField, exportField, isEmptyField } from '../src/issues/fieldModel';
import type { FieldTemplate, FieldTopic, IssueField } from '../src/issues/fieldTypes';
import { pinDetail } from '../src/issues/overheadDetail';
import { panelJson, PANEL_SCRIPT } from '../src/issues/overheadPanel';
import { buildReportModel } from '../src/issues/reportModel';
import { buildIssueReport } from '../src/issues/reportPdf';
import { buildPlan, defaultChoice } from '../src/issues/fieldExport';
import { setViews } from '../src/issues/propsModel';
import { linksSection } from '../src/issues/linkDom';
import { recordHost, resolveIssueLink, linksFromReferences } from '../src/issues/importLinks';
import { parseIssueCsv, parseIssueJson } from '../src/issues/importParse';
import { issueTable } from '../src/issues/issueTable';
import { filterRows } from '../src/query';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { planImport } from '../src/issues/importPlan';
import { ISSUE_IMPORT_FORMAT_2 } from '../src/issues/importSchema2';
import { ctxOf, optionsFor, sceneOf } from './field-helpers';
import { topic } from './field-helpers-a';

const TPL: FieldTemplate[] = [{ name: 'rfi', props: [{ name: 'Internal note', kind: 'text', private: true }, { name: 'Raised by', kind: 'person' }] }];
const FIELD: IssueField = {
  psets: { rfi: { Question: 'Is EI 30 enough?', 'Internal note': 'SECRET-NOTE', 'Raised by': 'A. Planted-Name', Cost: 1200 } },
  propMeta: { rfi: { Cost: { origin: 'import', type: 'number', unit: 'EUR' }, 'Internal note': { origin: 'import' } } },
  links: [
    { url: 'https://rfi.example.com/items/R-1', label: 'Record in rfi', kind: 'record', origin: 'import' },
    { url: 'https://docs.example.com/A-201.pdf', label: 'A-201', kind: 'document', origin: 'import' },
    { issue: { source: 'punch', externalId: 'P-1' }, kind: 'related', origin: 'import' },
  ],
  source: 'rfi', externalId: 'R-1', notInSource: '2026-12-19',
};
const isPriv = (s: string, p: string): boolean => TPL.some((t) => t.name === s && t.props.some((d) => d.name === p && (d.private || d.kind === 'person')));

describe('the field block', () => {
  it('survives clean and clone', () => {
    expect(cleanField(JSON.parse(JSON.stringify(FIELD)))).toEqual(FIELD);
    expect(cloneField(FIELD)).toEqual(FIELD);
    expect(cloneField(FIELD).links![0]).not.toBe(FIELD.links![0]);
    expect(isEmptyField({ links: FIELD.links })).toBe(false);
  });

  it('cleaning drops links this viewer would not open', () => {
    const f = cleanField({ links: [{ url: 'javascript:alert(1)', kind: 'x' }, { url: 'https://a.example.com/?token=1' }, { url: 'https://u:p@a.example.com/' }, { url: 'https://a.example.com/ok', label: 'ok' }, { issue: { source: '', externalId: '1' } }, 5] });
    expect(f!.links).toEqual([{ url: 'https://a.example.com/ok', label: 'ok', kind: 'other', origin: 'import' }]);
  });

  it('private properties leave with their metadata only when the export opts in', () => {
    const out = exportField(FIELD, TPL)!;
    expect(JSON.stringify(out)).not.toMatch(/SECRET-NOTE|Planted-Name/);
    expect(out.propMeta!['rfi']).toEqual({ Cost: FIELD.propMeta!['rfi']!['Cost'] });
    expect(out.links).toHaveLength(3);
    expect(exportField(FIELD, TPL, true)!.psets!['rfi']!['Internal note']).toBe('SECRET-NOTE');
  });

  it('the properties panel shows unit and type through the row meta', () => {
    const rows = setViews(FIELD, [], [], false)[0]!.rows;
    expect(rows.find((r) => r.key === 'Cost')).toMatchObject({ type: 'number', meta: { unit: 'EUR' } });
  });
});

describe.each(['2.1', '3.0'] as BcfVersion[])('BCF %s', (version) => {
  const project = (): ReturnType<typeof emptyProject> => {
    const p = emptyProject(version);
    p.topics.push(topic({ title: 'Door', referenceLinks: ['javascript:alert(1)', 'https://other-tool.example.com/x'] }, FIELD));
    return p;
  };

  it('round trips the links and the properties through ReferenceLink, DocumentReference and the side file', async () => {
    const src = project();
    const bytes = await writeBcf(src, version, { templates: TPL });
    const back = await parseBcf(bytes, { templates: TPL });
    expect(back.warnings).toEqual([]);
    const t = back.topics[0]! as FieldTopic;
    // links of the side file keep label and kind; the foreign https link is added as `other`; the javascript: one is refused
    const urls = t.field!.links!.map((l) => l.url ?? `${l.issue!.source}:${l.issue!.externalId}`);
    expect(urls).toEqual(['https://rfi.example.com/items/R-1', 'https://docs.example.com/A-201.pdf', 'punch:P-1', 'https://other-tool.example.com/x']);
    expect(t.field!.links![1]).toMatchObject({ kind: 'document', label: 'A-201' });
    expect(t.field!.links![3]).toMatchObject({ kind: 'other' });
    // private values did not leave
    expect(t.field!.psets!['rfi']).toEqual({ Question: 'Is EI 30 enough?', Cost: 1200 });
    expect(t.field!.propMeta!['rfi']).toEqual({ Cost: { origin: 'import', type: 'number', unit: 'EUR' } });
    expect(t.field!.notInSource).toBe('2026-12-19');
    // a second export does not double anything
    const again = await parseBcf(await writeBcf(back, version, { templates: TPL }), { templates: TPL });
    expect((again.topics[0]! as FieldTopic).field!.links).toEqual(t.field!.links);
  });

  it('writes the url links as ReferenceLink and the document links as external DocumentReference', async () => {
    const bytes = await writeBcf(project(), version, { templates: TPL });
    let markup = '';
    for (const e of readZip(bytes)) if (e.name.endsWith('markup.bcf')) markup += new TextDecoder().decode(await e.read());
    expect(markup).toContain('https://rfi.example.com/items/R-1');
    expect(markup).toMatch(/<DocumentReference[^>]*>[\s\S]*https:\/\/docs\.example\.com\/A-201\.pdf[\s\S]*<Description>A-201<\/Description>/);
    expect(markup).not.toContain('SECRET-NOTE');
    expect(markup).not.toContain('Planted-Name');
    const side = sidecarJson(project().topics[0]!, version, new Map(), { templates: TPL })!;
    expect(side).not.toContain('SECRET-NOTE');
    expect(side).toContain('"kind": "document"');
  });

  it('a foreign ReferenceLink with a secret or a script scheme is not taken', () => {
    expect(linksFromReferences(['javascript:x', 'https://a.example.com/?sig=abc', 'file:///x', 'mailto:a@example.com'], undefined).map((l) => l.url)).toEqual(['mailto:a@example.com']);
  });
});

describe('the pages and sheets of the field export', () => {
  const t = topic({ title: 'Door', pinNumber: 1, pin: { position: [1, 2, 3] } }, FIELD);

  it('the pin detail carries url links, never private values or issue links', () => {
    const d = pinDetail(t, false, isPriv);
    expect(d.lk).toEqual([['Record in rfi', 'record', 'https://rfi.example.com/items/R-1'], ['A-201', 'document', 'https://docs.example.com/A-201.pdf']]);
    expect(JSON.stringify(d)).not.toMatch(/SECRET-NOTE|Planted-Name/);
    expect(pinDetail(t, true, isPriv).ps![0]![1].map((r) => r[0])).not.toContain('Internal note');
    expect(pinDetail(t, false, isPriv, false).lk).toBeUndefined();
  });

  it('the page script builds an anchor only after parsing, with rel and no referrer, and has no network call', () => {
    expect(PANEL_SCRIPT).toContain("noopener noreferrer");
    expect(PANEL_SCRIPT).toContain("no-referrer");
    expect(PANEL_SCRIPT).toMatch(/function lnk\(h,t\)\{var U=URL[^;]*;try\{u=new U\(h\)/);
    expect(PANEL_SCRIPT).not.toMatch(/innerHTML|fetch\(|XMLHttpRequest|sendBeacon|WebSocket|prefetch|favicon/);
    // the data cannot end the script block
    const json = panelJson({ pins: [{ n: 1, title: 'x', type: 't', status: 's', priority: 'p', x: 0, y: 0 }], details: { 1: { pos: '', lk: [['</script>', 'k', 'https://a.example.com/?a=</script>']] } }, northDeg: 0 } as never);
    expect(json).not.toContain('</script>');
  });

  it('the PDF sheet prints the links as clickable annotations unless cleared', () => {
    const model = buildReportModel({ topics: [t], modelName: 'm', filter: 'f', date: new Date('2026-12-19T00:00:00Z'), resolve: () => null, isOpen: () => true, tied: () => false } as never);
    expect(model.issues[0]!.links).toEqual([{ label: 'Record in rfi', kind: 'record', url: 'https://rfi.example.com/items/R-1' }, { label: 'A-201', kind: 'document', url: 'https://docs.example.com/A-201.pdf' }]);
    const on = new TextDecoder('latin1').decode(buildIssueReport(model, new Map(), { page: 'A4' }));
    const off = new TextDecoder('latin1').decode(buildIssueReport(model, new Map(), { page: 'A4', links: false }));
    expect(on).toContain('/URI (https://docs.example.com/A-201.pdf)');
    expect(off).not.toContain('docs.example.com');
    expect(on).not.toMatch(/SECRET-NOTE|Planted-Name/);
  });

  it('the export plan passes `links: false` to the page and the sheets only when the box is cleared', () => {
    const issues = [{ guid: 'g', n: 1, title: 't', type: 'Punch', status: 'Open', level: '', pin: true, photos: 0 }] as never;
    const c = defaultChoice();
    expect(c.links).toBe(true);
    const on = buildPlan({ ...c, format: 'both' }, issues, { located: false });
    expect(on.html!.params).not.toHaveProperty('links');
    expect(on.pdf!.params).not.toHaveProperty('links');
    const off = buildPlan({ ...c, format: 'both', links: false }, issues, { located: false });
    expect(off.html!.params).toMatchObject({ links: false });
    expect(off.pdf!.params).toMatchObject({ links: false });
  });
});

describe('links in the panel', () => {
  it('resolves an issue link by its dedupe key, case-folded, and names the record host', () => {
    const target = topic({ title: 'Punch item', pinNumber: 7 }, { source: 'Punch', externalId: 'p-1' });
    expect(resolveIssueLink(FIELD.links![2]!, [target])).toBe(target);
    expect(resolveIssueLink(FIELD.links![2]!, [])).toBeUndefined();
    expect(recordHost(FIELD.links)).toBe('rfi.example.com');
    expect(recordHost([{ url: 'javascript:x', kind: 'record', origin: 'import' }])).toBeNull();
  });

  it('linksSection needs the DOM and is checked by the smoke test', () => {
    expect(typeof linksSection).toBe('function');
  });
});

describe('anchors', () => {
  const model = sceneOf([
    { name: 'Wall', ifcClass: 'IfcWall', at: [5, 5, 1] }, { name: 'Pump A', at: [20, 0, 1] }, { name: 'Pump B part', at: [30, 0, 1] },
    { name: 'Room 101', ifcClass: 'IfcSpace', at: [50, 10, 1.5] },
  ]);
  const withSpace = { ...model, spatial: { nodes: [{ guid: model.elements[3]!.globalId, ifcClass: 'IfcSpace', name: '101', longName: 'Office', parent: -1 }], containers: new Map(), grids: [], alignments: [], groups: [] } } as never;
  const index = (map: Record<string, number[]>, empty = false): never => ({ empty, byKey: (k: string) => (map[k] ?? []).map((_, i) => i + 1000 * Number(k)), ownElements: (ref: number) => map[String(Math.floor(ref / 1000))] ?? [], elementsBelow: () => [] }) as never;
  const run = (issue: Record<string, unknown>, ctx: Record<string, unknown>, m = withSpace) => {
    const parsed = parseIssueJson(JSON.stringify({ format: ISSUE_IMPORT_FORMAT_2, source: { name: 'rfi' }, issues: [{ externalId: 'R-1', title: 't', ...issue }] }));
    return planImport(parsed, optionsFor(parsed, m, { source: 'rfi', tagProperties: [] }), null, ctxOf(m, ctx));
  };

  it('upstreamId finds the element through the source tree', () => {
    const p = run({ upstreamId: 367 }, { sourceIndex: index({ '367': [1] }) });
    expect(p.rows[0]!).toMatchObject({ outcome: 'create', elementGuid: model.elements[1]!.globalId });
    expect(p.create[0]!.field!.anchor).toMatchObject({ how: 'tag', property: 'source.key' });
    expect(p.counts.unplaced).toBe(0);
  });

  it('upstreamId without a tree, or with an unknown key, leaves the issue unplaced and says why', () => {
    expect(run({ upstreamId: 367 }, {}).rows[0]!.reason).toBe('upstreamId needs the source tree (drop its .tree.json)');
    expect(run({ upstreamId: 1 }, { sourceIndex: index({}, true) }).rows[0]!.reason).toContain('needs the source tree');
    expect(run({ upstreamId: 999 }, { sourceIndex: { empty: false, byKey: () => [], ownElements: () => [], elementsBelow: () => [] } }).rows[0]!.reason).toBe('upstreamId not in the source tree');
    expect(run({ upstreamId: 5 }, {}).counts.unplaced).toBe(1);
  });

  it('the globalId stays first, then upstreamId, then the room', () => {
    const p = run({ globalId: model.elements[0]!.globalId, upstreamId: 367, space: 'Office' }, { sourceIndex: index({ '367': [1] }) });
    expect(p.rows[0]!.elementGuid).toBe(model.elements[0]!.globalId);
  });

  it('space puts the pin at the centre of the room, 1 m above its floor', () => {
    const p = run({ space: 'Office' }, {});
    expect(p.counts.unplaced).toBe(0);
    const pos = p.rows[0]!.position!;
    expect(pos[0]).toBeCloseTo(50, 5);
    expect(pos[1]).toBeCloseTo(10, 5);
    expect(pos[2]).toBeCloseTo(1.5 - 0.5 + 1, 5); // floor of the room bounds + 1 m
    expect(p.create[0]!.field!.anchor).toMatchObject({ how: 'xyz', property: 'space' });
    expect(run({ space: '101' }, {}).counts.unplaced).toBe(0);
    expect(run({ space: 'Nowhere' }, {}).rows[0]!.reason).toBe('room not found in the model');
  });
});

describe('typed property columns in the issue table', () => {
  // the sample files themselves, through the parser and the planner, then queries over the issue table
  const m = sceneOf([{ name: 'Wall', ifcClass: 'IfcWall', at: [5, 5, 1] }]);
  const imported = (file: string, source: string): FieldTopic[] => {
    const text = readFileSync(fileURLToPath(new URL(`../public/samples/${file}`, import.meta.url)), 'utf8');
    const parsed = file.endsWith('.csv') ? parseIssueCsv(text) : parseIssueJson(text);
    return planImport(parsed, optionsFor(parsed, m, { source, tagProperties: [] }), null, ctxOf(m, {})).create as FieldTopic[];
  };
  const rows = (topics: FieldTopic[], q: string): string[] => {
    const t = issueTable(topics, m);
    return filterRows(q, t).map((r) => topics[r]!.field!.externalId!);
  };

  it('a number from a CSV [number] header compares as a number', () => {
    const wo = imported('fzk-workorders.csv', 'fzk-workorders');
    const costs = wo.map((t) => t.field!.psets!.wo!.Cost);
    expect(costs.every((c) => typeof c === 'number')).toBe(true);
    const over = wo.filter((t) => (t.field!.psets!.wo!.Cost as number) > 900).map((t) => t.field!.externalId);
    expect(over.length).toBeGreaterThan(0);
    expect(rows(wo, '"wo.Cost" > 900').sort()).toEqual(over.sort());
    // as text, "950" > "1200" would hold; as numbers it does not
    expect(rows(wo, '"wo.Cost" > 1200').every((id) => (wo.find((t) => t.field!.externalId === id)!.field!.psets!.wo!.Cost as number) > 1200)).toBe(true);
  });

  it('a JSON number and a date compare by value', () => {
    const rfi = imported('fzk-rfi.json', 'fzk-rfi');
    const set = Object.keys(rfi[0]!.field!.psets!)[0]!;
    const answered = rfi.filter((t) => typeof t.field!.psets![set]?.Answered === 'string' && (t.field!.psets![set]!.Answered as string) >= '2026-12-01').map((t) => t.field!.externalId);
    expect(rows(rfi, `"${set}.Answered" >= '2026-12-01'`).sort()).toEqual(answered.sort());
    expect(rows(rfi, `"${set}.Cost impact" >= 0`).length).toBe(rfi.filter((t) => typeof t.field!.psets![set]?.['Cost impact'] === 'number').length);
  });
});
