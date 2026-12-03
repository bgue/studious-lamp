import { describe, expect, it } from 'vitest';
import { enuOf, latLonOfEnu } from '../src/map/geo';
import type { Georef } from '../src/map/geo';
import type { FieldTopic, ImportOptions } from '../src/issues/fieldTypes';
import { dedupeKey, planImport, planImportAsync, tagsOf, toViewerPoint } from '../src/issues/importPlan';
import { parseIssueCsv, parseIssueJson } from '../src/issues/importParse';
import { modelTagSource, scanTags } from '../src/issues/tagIndex';
import { ctxOf, fieldFixture, generatePunch, optionsFor, pumpModel, smallModel } from './field-helpers';

const noYield = async (): Promise<void> => {};
const model = smallModel();
const csv = (): ReturnType<typeof parseIssueCsv> => parseIssueCsv(fieldFixture('punch-small.csv'));

async function planSmall(over: Partial<ImportOptions> = {}, ctxOver = {}) {
  const parsed = csv();
  const o = optionsFor(parsed, model, over);
  const scan = await scanTags(tagsOf(parsed, o), modelTagSource(model), { tiers: o.tiers, yielder: noYield });
  const plan = planImport(parsed, o, scan, ctxOf(model, ctxOver));
  return { parsed, o, scan, plan, byExt: (id: string, i = 0) => plan.create.filter((t) => t.field?.externalId === id)[i]! };
}

describe('field import plan: anchoring', () => {
  it('anchors by tag (exact, loose), ambiguous by xyz, the rest by coordinates or not at all', async () => {
    const { plan, byExt } = await planSmall();
    const c = plan.counts;
    expect(c.rows).toBe(10);
    expect(c.created).toBe(8); // rows 1..8; the second id 1 and the far point are not created
    expect(c.duplicatesInFile).toBe(1);
    expect(c.errors).toBe(2); // duplicate in file, outside the model
    expect(plan.errors.map((e) => e.row)).toEqual([10, 11]);
    expect(plan.errors[1]!.problem).toBe('coordinates outside the model: check unit and frame');
    expect(c.byTag).toBe(3); // P-101A exact, P101B loose, V-201 exact
    expect(c.byTagXyz).toBe(1); // P-102 at x=31 -> element 3
    expect(c.ambiguous).toBe(2); // P-102 twice
    expect(c.byXyz).toBe(1); // row 6, no tag
    expect(c.unplaced).toBe(3); // ambiguous without position, unknown tag, M-77 (not confirmed property)

    const r1 = byExt('1');
    expect(r1.pin).toEqual({ position: [0, 0, 1], elementGuid: model.elements[0]!.globalId, local: [0, 0, 0] });
    expect(r1.field!.anchor).toEqual({ how: 'tag', tag: 'P-101A', property: 'Attr.Tag', tier: 'exact' });
    expect(byExt('2').field!.anchor!.tier).toBe('loose');
    expect(byExt('2').pin!.elementGuid).toBe(model.elements[1]!.globalId);
    const r4 = byExt('4');
    expect(r4.field!.anchor!.how).toBe('tag+xyz');
    expect(r4.pin!.elementGuid).toBe(model.elements[3]!.globalId);
    const r5 = byExt('5');
    expect(r5.pin).toBeUndefined();
    expect(r5.field!.anchor!.how).toBe('none');
    expect(r5.field!.anchor!.candidates).toEqual([model.elements[3]!.globalId, model.elements[4]!.globalId]);
    expect(plan.rows.find((r) => r.row === 6)!.reason).toBe('tag matches several elements');
    const r6 = byExt('6');
    expect(r6.pin).toEqual({ position: [3, 4, 1] });
    expect(r6.field!.anchor!.how).toBe('xyz');
    expect(byExt('7').field!.anchor!.how).toBe('none');
    expect(plan.rows.find((r) => r.row === 8)!.reason).toBe('tag not found in model');
  });
  it('a second property, confirmed in order, anchors M-77; an unconfirmed property anchors nothing', async () => {
    const { plan, byExt } = await planSmall({ tagProperties: ['Attr.Tag', 'Pset_Mark.Mark'] }, {});
    // the scan was made for the default tag property list, but hits hold every property found
    expect(byExt('8').field!.anchor).toMatchObject({ how: 'tag', property: 'Pset_Mark.Mark' });
    expect(plan.counts.byTag).toBe(4);
    const none = await planSmall({ tagProperties: [] });
    expect(none.plan.counts.byTag).toBe(0);
    expect(none.plan.counts.byTagXyz).toBe(0);
    expect(none.plan.rows.find((r) => r.row === 2)!.reason).toBe('tag property not confirmed');
  });
  it('tiers not allowed give no match: zeros off keeps P-103 unplaced', async () => {
    const parsed = parseIssueCsv('ID,Title,Tag\n1,Pump three,P-103\n');
    const o = optionsFor(parsed, model);
    const mk = async (tiers: ImportOptions['tiers']) => {
      const scan = await scanTags(['P-103'], modelTagSource(model), { tiers, yielder: noYield });
      return planImport(parsed, { ...o, tiers }, scan, ctxOf(model)).counts;
    };
    expect((await mk(['exact', 'loose'])).byTag).toBe(0);
    expect((await mk(['exact', 'loose', 'zeros'])).byTag).toBe(1);
  });
  it('a GlobalId column skips the tag scan', () => {
    const parsed = parseIssueCsv(`ID,Title,GUID\n1,By guid please,${model.elements[2]!.globalId}\n2,Unknown guid please,${'x'.repeat(22)}\n`);
    const o = optionsFor(parsed, model, { tagProperties: [] });
    expect(o.mapping.find((m) => m.column === 'GUID')!.target).toBe('globalId');
    const plan = planImport(parsed, o, null, ctxOf(model));
    expect(plan.create[0]!.pin!.elementGuid).toBe(model.elements[2]!.globalId);
    expect(plan.create[0]!.field!.anchor).toMatchObject({ how: 'tag', property: 'GlobalId' });
    expect(plan.rows[1]!.reason).toBe('GlobalId not in model');
  });
});

describe('field import plan: coordinates', () => {
  const xy = (x: string, y: string, z: string, over: Partial<ImportOptions> = {}) => {
    const parsed = parseIssueCsv(`ID,Title,X,Y,Z\n1,A point title,${x},${y},${z}\n`);
    return planImport(parsed, optionsFor(parsed, model, { tagProperties: [], ...over }), null, ctxOf(model));
  };
  it('converts mm and ft to metres', () => {
    expect(xy('5000', '2000', '1500', { unit: 'mm' }).create[0]!.pin!.position).toEqual([5, 2, 1.5]);
    const ft = xy('10', '10', '10', { unit: 'ft' }).create[0]!.pin!.position;
    expect(ft[0]).toBeCloseTo(3.048, 6);
  });
  it('viewer frame: x, y up, z -> IFC', () => {
    const shifted = { ...model, originShift: [100, 200, 5] as [number, number, number] };
    const parsed = parseIssueCsv('ID,Title,X,Y,Z\n1,A point title,1,2,3\n');
    const plan = planImport(parsed, optionsFor(parsed, shifted, { tagProperties: [], frame: 'viewer' }), null, ctxOf(shifted, { tags: undefined }));
    // IFC: ( x + sx, -z + sy, y + sz )
    expect(plan.create[0]!.pin!.position).toEqual([101, 197, 7]);
    expect(toViewerPoint([101, 197, 7], [100, 200, 5])).toEqual([1, 2, 3]);
  });
  it('without z the height comes from the elevation column, the level, or the middle of the model', () => {
    const p1 = parseIssueCsv('ID,Title,X,Y,Elevation\n1,A point title,1,1,9\n');
    expect(planImport(p1, optionsFor(p1, model, { tagProperties: [] }), null, ctxOf(model)).create[0]!.pin!.position[2]).toBe(9);
    const p2 = parseIssueCsv('ID,Title,X,Y,Level\n1,A point title,1,1,Level 2\n');
    expect(planImport(p2, optionsFor(p2, model, { tagProperties: [] }), null, ctxOf(model)).create[0]!.pin!.position[2]).toBe(4);
    const p3 = parseIssueCsv('ID,Title,X,Y\n1,A point title,1,1\n');
    expect(planImport(p3, optionsFor(p3, model, { tagProperties: [] }), null, ctxOf(model)).create[0]!.pin!.position[2]).toBe(1);
  });
  it('a point 500 m outside the bounds is an error for its row only', () => {
    const r = xy('571', '0', '1');
    expect(r.counts.created).toBe(0);
    expect(r.errors).toEqual([{ row: 2, problem: 'coordinates outside the model: check unit and frame' }]);
    expect(xy('569', '0', '1').counts.created).toBe(1);
    // mm entered as metres is the classic mistake
    expect(xy('9000000', '0', '1', { unit: 'm' }).counts.errors).toBe(1);
  });
  it('a cell that is not a number is an error with its column, and the row is kept unplaced', () => {
    const parsed = parseIssueCsv('ID,Title,X,Y,Z\n1,A point title,abc,1,1\n');
    const o = optionsFor(parsed, model, { tagProperties: [] });
    o.mapping = o.mapping.map((m) => (m.column === 'X' ? { ...m, target: 'x' as const } : m));
    const r = planImport(parsed, o, null, ctxOf(model));
    expect(r.errors).toEqual([{ row: 2, column: 'X', problem: 'not a number' }]);
    expect(r.counts.created).toBe(1);
    expect(r.counts.unplaced).toBe(1);
  });
  it('places by lat/lon through the georef, height from the level', () => {
    const g: Georef = { lat: 48, lon: 11, rotation: 0, scale: 1, source: 'manual' };
    // 10 m east and 20 m north of the viewer origin, which is the model middle: viewer x = 10, viewer z = -20 -> IFC (10, 20)
    const [lat, lon] = latLonOfEnu(10, 20, g.lat, g.lon);
    const parsed = parseIssueCsv(`ID,Title,Lat,Lon,Level\n1,A point title,${lat},${lon},Level 2\n`);
    const plan = planImport(parsed, optionsFor(parsed, model, { tagProperties: [] }), null, ctxOf(model, { georef: g }));
    const p = plan.create[0]!.pin!.position;
    expect(p[0]).toBeCloseTo(10, 3);
    expect(p[1]).toBeCloseTo(20, 3);
    expect(p[2]).toBe(4);
    expect(plan.counts.byLatLon).toBe(1);
    expect(plan.create[0]!.field!.anchor!.how).toBe('latlon');
    expect(enuOf(lat, lon, g.lat, g.lon)[0]).toBeCloseTo(10, 3);
    const none = planImport(parsed, optionsFor(parsed, model, { tagProperties: [] }), null, ctxOf(model, { georef: null }));
    expect(none.counts.unplaced).toBe(1);
    expect(none.rows[0]!.reason).toBe('no map location for the model');
    const out = parseIssueCsv('ID,Title,Lat,Lon\n1,A point title,50,12\n');
    expect(planImport(out, optionsFor(out, model, { tagProperties: [] }), null, ctxOf(model, { georef: g })).counts.errors).toBe(1);
  });
});

describe('field import plan: dedupe', () => {
  it('a second import updates in place and keeps what the viewer owns', async () => {
    const first = await planSmall();
    const stored: FieldTopic[] = first.plan.create.map((t, i) => ({
      ...t, comments: [{ guid: `c${i}`, date: 'd', author: 'a', comment: 'hello' }] as never,
      // the viewer changed the status of 1, the level and the pin of 2, and the pin of 3 is manual
      ...(t.field?.externalId === '1' ? { topicStatus: 'Resolved' } : {}),
    }));
    const t2 = stored.find((t) => t.field!.externalId === '2')!;
    t2.field = { ...t2.field!, level: { name: 'Level 2', source: 'manual', storeyGuid: 'S1' } };
    const t3 = stored.find((t) => t.field!.externalId === '3')!;
    t3.field = { ...t3.field!, anchor: { how: 'manual' } };
    t3.pin = { position: [99, 99, 99] };

    const parsed = csv();
    const o = optionsFor(parsed, model);
    const scan = first.scan;
    const again = planImport(parsed, o, scan, ctxOf(model, { topics: stored }));
    expect(again.counts.created).toBe(0);
    expect(again.counts.updated).toBe(8);
    expect(again.counts.notInFile).toBe(0);
    const u1 = again.update.find((t) => t.field!.externalId === '1')!;
    expect(u1.guid).toBe(stored.find((t) => t.field!.externalId === '1')!.guid);
    expect(u1.topicStatus).toBe('Resolved');
    expect(u1.comments).toHaveLength(1);
    expect(u1.pinNumber).toBe(stored.find((t) => t.field!.externalId === '1')!.pinNumber);
    expect(u1.modifiedAuthor).toBe('tester');
    expect(again.update.find((t) => t.field!.externalId === '2')!.field!.level).toMatchObject({ source: 'manual', name: 'Level 2' });
    expect(again.update.find((t) => t.field!.externalId === '3')!.pin).toEqual({ position: [99, 99, 99] });
    // status from the file only when ticked
    const withStatus = planImport(parsed, { ...o, updateStatus: true }, scan, ctxOf(model, { topics: stored }));
    expect(withStatus.update.find((t) => t.field!.externalId === '1')!.topicStatus).toBe('Open');
  });
  it('case and spaces do not make a second key; topics of the source that left the file are counted, never removed', () => {
    expect(dedupeKey(' Punch ', ' wo-1 ')).toBe(dedupeKey('punch', 'WO-1'));
    const parsed = parseIssueCsv('ID,Title\nwo-1,First title here\n');
    const o = optionsFor(parsed, null, { tagProperties: [] });
    const mk = (id: string, source = 'Punch'): FieldTopic => ({ guid: id, topicType: 'Punch', topicStatus: 'Open', title: 't', labels: [], referenceLinks: [], creationDate: 'x', creationAuthor: 'a', headerFiles: [], documentReferences: [], relatedTopics: [], comments: [], viewpoints: [], field: { source, externalId: id } });
    const plan = planImport(parsed, o, null, ctxOf(null, { topics: [mk('WO-1'), mk('WO-2'), mk('WO-3', 'other')] }));
    expect(plan.counts.updated).toBe(1);
    expect(plan.counts.created).toBe(0);
    expect(plan.counts.notInFile).toBe(1);
    expect(plan.create).toHaveLength(0);
  });
  it('without an id column every row creates an issue', () => {
    const parsed = parseIssueCsv('Title,Tag\nOne title here,P-1\nOne title here,P-1\n');
    const plan = planImport(parsed, optionsFor(parsed, null, { tagProperties: [] }), null, ctxOf(null));
    expect(plan.counts.created).toBe(2);
    expect(plan.create[0]!.field!.externalId).toBeUndefined();
  });
});

describe('field import plan: fields, level, privacy', () => {
  it('maps people away unless kept, dates and types, defaults, pin numbers', async () => {
    const { plan, byExt } = await planSmall();
    const t = byExt('1');
    expect(t.assignedTo).toBeUndefined();
    expect(JSON.stringify(plan.create)).not.toContain('Maria');
    expect(JSON.stringify(plan.create)).not.toContain('Planted');
    expect(t.creationAuthor).toBe('tester');
    expect(t.topicStatus).toBe('Open');
    expect(t.dueDate).toBe('2026-12-01T00:00:00Z');
    expect(byExt('2').dueDate).toBe('2026-12-01T00:00:00Z'); // 01.12.2026
    expect(t.field!.psets).toEqual({ Field: { Specialty: 'Mechanical' } });
    expect(byExt('3').topicType).toBe('RFI');
    expect(byExt('3').topicStatus).toBe('Closed');
    expect(plan.create.filter((x) => x.pin).map((x) => x.pinNumber)).toEqual([1, 2, 3, 4, 5]);
    const kept = await planSmall({ keepPeople: true });
    expect(kept.byExt('1').assignedTo).toBe('Maria Example');
  });
  it('level: from the file, the element, or z, and the text of a level the model lacks is kept', async () => {
    const { plan, byExt } = await planSmall();
    expect(byExt('1').field!.level).toMatchObject({ name: 'Level 1', source: 'import' });
    expect(byExt('3').field!.level).toMatchObject({ name: 'Level 2', source: 'import', storeyGuid: model.storeys[1]!.guid });
    expect(byExt('2').field!.level).toMatchObject({ source: 'element', name: 'Level 1' });
    expect(byExt('6').field!.level).toMatchObject({ source: 'import' }); // the file names Level 1
    const parsed = parseIssueCsv('ID,Title,Level,X,Y,Z\n1,A point title,Roof deck,1,1,3.2\n2,Another point,,1,1,3.2\n');
    const p = planImport(parsed, optionsFor(parsed, model, { tagProperties: [] }), null, ctxOf(model));
    expect(p.create[0]!.field!.level).toEqual({ name: 'Roof deck', source: 'import' });
    expect(p.levelNotInModel).toBe(1);
    expect(p.create[1]!.field!.level).toMatchObject({ name: 'Level 2', source: 'z' });
    expect(plan.levels.import).toBeGreaterThan(0);
  });
  it('json: nested psets map themselves, labels split', () => {
    const parsed = parseIssueJson(fieldFixture('punch-small.json'));
    const o = optionsFor(parsed, model, { tagProperties: [] });
    const plan = planImport(parsed, o, null, ctxOf(model));
    expect(plan.counts.created).toBe(5);
    const t = plan.create[0]!;
    expect(t.field!.psets).toEqual({ Field: { Specialty: 'Mechanical', Cost: 120.5 } });
    expect(plan.create[4]!.labels).toEqual(['wall', 'paint']);
    expect(plan.create[3]!.pin!.position).toEqual([31, 0.5, 1]);
  });
  it('a value that does not fit its template kind is an error on that cell only', () => {
    const parsed = parseIssueCsv('ID,Title,Cost,Specialty\n1,A point title,cheap,Electrical\n');
    const plan = planImport(parsed, optionsFor(parsed, null, { tagProperties: [] }), null, ctxOf(null));
    expect(plan.errors).toEqual([{ row: 2, column: 'Cost', problem: 'not a number' }]);
    expect(plan.create[0]!.field!.psets).toEqual({ Field: { Specialty: 'Electrical' } });
  });
});

describe('field import plan: sliced', () => {
  it('slices 2,000 rows, reports progress, gives the same plan, and cancels cleanly', async () => {
    const m = pumpModel(300, 2);
    const g = generatePunch(4500, m);
    const parsed = parseIssueCsv(g.csv);
    const o = optionsFor(parsed, m, { tagProperties: ['Pset_Mark.Mark'] });
    const scan = await scanTags(tagsOf(parsed, o), modelTagSource(m), { yielder: noYield });
    const sync = planImport(parsed, o, scan, ctxOf(m));
    let yields = 0;
    const seen: number[] = [];
    const async = await planImportAsync(parsed, o, scan, ctxOf(m), { yielder: async () => { yields++; }, onProgress: (d) => seen.push(d) });
    expect(yields).toBe(3);
    expect(seen).toEqual([2000, 4000, 4500]);
    expect(async!.counts).toEqual(sync.counts);
    expect(sync.counts.byTag).toBe(g.byTag);
    expect(sync.counts.byXyz).toBe(g.byXyz);
    expect(sync.counts.unplaced).toBe(g.unplaced);
    const signal = { cancelled: false };
    expect(await planImportAsync(parsed, o, scan, ctxOf(m), { signal, yielder: async () => { signal.cancelled = true; } })).toBeNull();
  });
});
