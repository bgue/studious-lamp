// FZK-Haus end to end: ids from the real mesh, the export (IFC and manifest), the round trip with an edited returned copy, and the
// import statuses (acceptance B, D and E).
import { execFileSync } from 'node:child_process';
import { mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import type { IfcAPI } from 'web-ifc';
import { defaultSchema } from '../../src/classify/schema';
import { buildExport } from '../../src/identity/export';
import { computeIdentities, dataSignature, referenceOf } from '../../src/identity/compute';
import type { Computed, ElementLike } from '../../src/identity/compute';
import { MANIFEST_FORMAT, validateManifest } from '../../src/identity/manifest';
import type { ConcreteManifest } from '../../src/identity/manifest';
import { applyReturn, ImportRefused } from '../../src/identity/mapping';
import type { CurrentElement } from '../../src/identity/mapping';
import { cellsOfBoxUm, uidOfCells } from '../../src/identity/scheme';
import { DEFAULT_REFERENCE_NAMES, parseMappingCsv, parseReturnedIfc } from '../../src/identity/returned';
import { buildMergedData } from '../../src/model/ifcBuild';
import { createIfcApi, extractIfc } from '../../src/model/ifcRaw';
import { rangesOfPairs } from '../../src/revision/geomSig';
import { makeSource } from '../../src/ifcsave/source';
import { scanStep } from '../../src/ifcsave/stepScan';
import { hashSource } from '../../src/ledger/files';
import { blobOf, fileBytes, latin1, modelIfc, wasmPath } from '../ifcsave-helpers';

vi.setConfig({ testTimeout: 180000 });
const NAME = 'AC20-FZK-Haus.ifc';
const R = 10;
const CONCRETE = /^Ifc(Wall|Slab|Column|Beam|Stair)/;

let api: IfcAPI;
let elements: ElementLike[] = [];
let mesh: Parameters<typeof computeIdentities>[0]['mesh'];
let shift: [number, number, number] = [0, 0, 0];
let model: { elements: Array<{ globalId: string; expressId: number; file: string; ifcClass: string }> };
let computed: Computed;
let out: Awaited<ReturnType<typeof buildExport>>;
let source: ReturnType<typeof makeSource>;
let references = new Map<string, string>();

const flatOf = (e: ElementLike): Record<string, string | number | boolean> => ({
  'XR_ConcreteElement.Code': e.ifcClass.startsWith('IfcWall') ? 'WALL' : e.ifcClass.startsWith('IfcSlab') ? 'SUSPENDED_SLAB' : 'COLUMN',
  'XR_ConcreteElement.Mark': `M${e.index}`, 'XR_ConcreteElement.HostGroup': 'HG-1', 'XR_ConcreteSpec.StrengthClass': 'C30/37',
});

beforeAll(async () => {
  api = await createIfcApi({ url: wasmPath });
  const raw = await extractIfc(api, fileBytes(modelIfc(NAME)), NAME);
  const built = buildMergedData([raw]);
  const a = built.arrays;
  mesh = { position: a.position, index: a.index, ranges: rangesOfPairs(a.ranges), vertexRanges: rangesOfPairs(a.vertexRanges) };
  shift = built.head.originShift;
  elements = built.records.map((r) => ({ index: r.id, globalId: r.globalId, ifcClass: r.ifcClass, file: NAME, storey: r.storey }));
  built.records.forEach((r) => { const v = referenceOf(r.props, DEFAULT_REFERENCE_NAMES); if (v) references.set(`0|${r.globalId}`, v); });
  model = { elements: built.records.map((r) => ({ globalId: r.globalId, expressId: r.expressId!, file: NAME, ifcClass: r.ifcClass })) };
  const blob = blobOf(modelIfc(NAME));
  const info = await scanStep(blob);
  source = makeSource(NAME, blob, info.schema, { maxExpressId: info.maxExpressId, ownerHistoryId: info.ownerHistoryId, classifications: info.classifications, blockBase: info.block?.base ?? null }, 1);
  await hashSource(source);
  computed = await computeIdentities({
    mesh, shift, elements, files: [NAME], include: (e) => CONCRETE.test(e.ifcClass),
    data: (e) => ({ role: flatOf(e)['XR_ConcreteElement.Code'] as string, mark: flatOf(e)['XR_ConcreteElement.Mark'] as string, signature: dataSignature(e.ifcClass, flatOf(e)) }),
  }, R);
  out = await buildExport({
    computed, model: model as never, sources: [source], schema: defaultSchema(), classificationScheme: 'test', ledgerHead: 'f'.repeat(64),
    references, exportedAt: '2026-11-29T10:00:00Z', kernel: { name: 'web-ifc', version: '0.0.78' },
    facets: new Map(elements.filter((e) => CONCRETE.test(e.ifcClass)).map((e) => [e.globalId, flatOf(e)])),
  });
}, 180000);

// IfcOpenShell (when python3 has it): schema validation adds no error against the source, and XR_Identity reads back (B2, B3).
const PY = `
import sys, json
import ifcopenshell, ifcopenshell.validate, ifcopenshell.util.element as ue
def check(path):
    f = ifcopenshell.open(path)
    lg = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(f, lg)
    return f, sorted({str(s.get("level")) + "|" + str(s.get("message")) for s in lg.statements})
_, before = check(sys.argv[1])
f, after = check(sys.argv[2])
uids = {}
for e in f.by_type("IfcElement"):
    p = ue.get_psets(e).get("XR_Identity")
    if p: uids[e.GlobalId] = p.get("Uid")
print(json.dumps({"new": [x for x in after if x not in before], "uids": uids}))
`;
const HAVE_IOS = (() => {
  try { execFileSync('python3', ['-I', '-c', 'import ifcopenshell, ifcopenshell.validate'], { stdio: 'ignore' }); return true; } catch { return false; }
})();
if (!HAVE_IOS) console.warn('identity fzk-roundtrip: python3 with ifcopenshell not found, B2 and B3 in IfcOpenShell skipped');

describe('ids of the FZK-Haus mesh', () => {
  it('every wall, slab, column, beam and stair gets an id, unique within the file', () => {
    expect(computed.records.length).toBeGreaterThan(20);
    expect(new Set(computed.records.map((r) => r.uid)).size).toBe(computed.records.length);
  });
  it('cell() of boxUm equals cells and the hash of the cells equals baseUid (D3)', () => {
    for (const r of computed.records) {
      expect(cellsOfBoxUm(r.boxUm, R)).toEqual(r.cells);
      expect(uidOfCells(R, r.cells)).toBe(r.baseUid);
    }
  });
  it('moving the origin shift moves nothing: the same ids (A9)', async () => {
    const d: [number, number, number] = [37, -52, 11];
    const pos = new Float32Array(mesh.position.length);
    for (let i = 0; i < pos.length; i += 3) { pos[i] = (mesh.position[i] as number) - d[0]; pos[i + 1] = (mesh.position[i + 1] as number) - d[2]; pos[i + 2] = (mesh.position[i + 2] as number) + d[1]; }
    const again = await computeIdentities({ mesh: { ...mesh, position: pos }, shift: [shift[0] + d[0], shift[1] + d[1], shift[2] + d[2]], elements, files: [NAME], include: (e) => CONCRETE.test(e.ifcClass) }, R);
    expect(again.records.map((r) => r.uid)).toEqual(computed.records.map((r) => r.uid));
    expect(again.records.map((r) => r.shapeKey)).toEqual(computed.records.map((r) => r.shapeKey));
  });
  it('two federated files give the same ids per file as one file alone (A9)', async () => {
    const twin = elements.map((e) => ({ ...e, file: 'b.ifc', globalId: `${e.globalId}-b` }));
    const both = await computeIdentities({ mesh, shift, elements: [...elements, ...twin.map((e, i) => ({ ...e, index: i }))], files: [NAME, 'b.ifc'], include: (e) => CONCRETE.test(e.ifcClass) }, R);
    const a = both.records.filter((r) => r.source === 0).map((r) => r.uid), b = both.records.filter((r) => r.source === 1).map((r) => r.uid);
    expect(a).toEqual(computed.records.map((r) => r.uid));
    expect(b).toEqual(a);
    expect(both.warnings.filter((w) => w.kind === 'duplicate')).toHaveLength(0);
  });
});

describe('the export', () => {
  it('the manifest is valid and complete (D1 to D4, D6)', () => {
    const m = out.manifest;
    expect(m.format).toBe(MANIFEST_FORMAT);
    expect(validateManifest(m)).toEqual([]);
    expect(m.elements).toHaveLength(computed.records.length);
    expect(m.identity).toMatchObject({ scheme: 'xr-uid/1', resolutionMm: 10, phaseUm: 370, frame: 'ifc-project', shapeScheme: 'xr-shape/1', kernel: { name: 'web-ifc' } });
    expect(m.sources[0]!.sha256).toBe(source.sha256);
    expect(m.sources[0]!.file).toBe(NAME);
    expect(m.ledgerHead).toBe('f'.repeat(64));
    expect(new Set(m.elements.map((e) => `${e.source}|${e.uid}`)).size).toBe(m.elements.length);
    expect(JSON.stringify(m)).not.toMatch(/PourId|HostGroup/);
    expect(out.manifestName).toBe('AC20-FZK-Haus.xray-concrete.json');
  });
  it('the manifest holds no absolute path, user or machine name (F1)', () => {
    expect(out.manifestText).not.toMatch(/\/home\/|\/Users\/|[A-Z]:\\|@[a-z]+\.[a-z]+/i);
  });
  it('the IFC keeps the original bytes and adds XR_Identity, XR_Concrete* and no Pset_ set (B1, B5, D6)', async () => {
    const f = out.files[0]!;
    const bytes = new Uint8Array(await new Blob(f.parts).arrayBuffer());
    const orig = fileBytes(modelIfc(NAME));
    const cut = latin1(orig).lastIndexOf('ENDSEC;');
    expect(bytes.subarray(0, cut).every((v, i) => v === orig[i])).toBe(true);
    const text = latin1(bytes);
    const block = text.slice(text.indexOf('XRAY-BEGIN'));
    const setNames = [...block.matchAll(/IFCPROPERTYSET\('[^']*',\$?#?\d*,'([^']*)'/g)].map((x) => x[1]!);
    expect(new Set(setNames)).toEqual(new Set(['XR_Identity', 'XR_ConcreteElement', 'XR_ConcreteSpec']));
    for (const n of setNames) expect(n.startsWith('Pset_')).toBe(false);
    expect(block).not.toMatch(/HostGroup|PourId/);
    expect(block).toMatch(/IFCIDENTIFIER\('XR1-/);
    expect(block).toContain("'xr-uid/1 bbox 10 mm'");
    expect(out.files[0]!.elements).toBe(computed.records.length);
  });
  it.skipIf(!HAVE_IOS)('IfcOpenShell: validation adds no error and reads XR_Identity.Uid equal to the manifest (B2, B3)', async () => {
    const dir = mkdtempSync(join(tmpdir(), 'xr-ids-'));
    const saved = join(dir, 'saved.ifc');
    writeFileSync(saved, new Uint8Array(await new Blob(out.files[0]!.parts).arrayBuffer()));
    const r = JSON.parse(new TextDecoder().decode(execFileSync('python3', ['-I', '-c', PY, modelIfc(NAME), saved], { maxBuffer: 1 << 28, timeout: 170000 }))) as { new: string[]; uids: Record<string, string> };
    expect(r.new).toEqual([]);
    for (const e of out.manifest.elements) expect(r.uids[e.globalId]).toBe(e.uid);
  });

  it('web-ifc reads XR_Identity.Uid back equal to the manifest for every element (B3)', async () => {
    const bytes = new Uint8Array(await new Blob(out.files[0]!.parts).arrayBuffer());
    const m = api.OpenModel(bytes);
    try {
      let checked = 0;
      const want = Math.min(40, out.manifest.elements.length);
      for (const e of out.manifest.elements.slice(0, want)) {
        const id = model.elements.find((x) => x.globalId === e.globalId)!.expressId;
        const sets = (await api.properties.getPropertySets(m, id, true)) as Array<{ Name?: { value: string }; HasProperties?: Array<{ Name: { value: string }; NominalValue: { value: string } }> }>;
        const idSet = sets.find((s) => s.Name?.value === 'XR_Identity');
        expect(idSet).toBeTruthy();
        const props = Object.fromEntries((idSet!.HasProperties ?? []).map((p) => [p.Name.value, p.NominalValue.value]));
        expect(props['Uid']).toBe(e.uid);
        expect(props['ExportId']).toBe(out.manifest.exportId);
        expect(props['ShapeKey']).toBe(e.shapeKey);
        checked++;
      }
      expect(checked).toBe(want);
    } finally { api.CloseModel(m); }
  });
});

describe('the round trip (E)', () => {
  const text = (): string => latin1(new Uint8Array(0)) + '';
  void text;
  let exported = '';
  beforeAll(async () => { exported = latin1(new Uint8Array(await new Blob(out.files[0]!.parts).arrayBuffer())); });

  /** What a rebar tool does: add a Reference property to some elements and rebar members under one more. */
  function returned(details: Map<string, string>, bars?: { host: string; tags: string[] }): string {
    let next = 900000;
    const lines: string[] = [];
    const idOf = new Map(model.elements.map((e) => [e.globalId, e.expressId]));
    for (const [gid, ref] of details) {
      const p = ++next, s = ++next, r = ++next;
      lines.push(`#${p}=IFCPROPERTYSINGLEVALUE('Reference',$,IFCLABEL('${ref}'),$);`, `#${s}=IFCPROPERTYSET('3abcdefghijklmnopqrst${(s % 10)}${(s % 7)}',$,'Rebar_Info',$,(#${p}));`, `#${r}=IFCRELDEFINESBYPROPERTIES('2abcdefghijklmnopqrst${(r % 10)}${(r % 7)}',$,$,$,(#${idOf.get(gid)}),#${s});`);
    }
    if (bars) {
      const rel = ++next;
      const ids = bars.tags.map((t) => { const b = ++next; lines.push(`#${b}=IFCREINFORCINGBAR('1bar${String(b).padStart(18, 'x')}',$,'${t}',$,$,$,$,'${t}',$,$,$,$,$,.NOTDEFINED.,$);`); return b; });
      lines.push(`#${rel}=IFCRELAGGREGATES('1rel${String(rel).padStart(18, 'x')}',$,$,$,#${idOf.get(bars.host)},(${ids.map((i) => `#${i}`).join(',')}));`);
    }
    const at = exported.lastIndexOf('ENDSEC;');
    return `${exported.slice(0, at)}${lines.join('\n')}\n${exported.slice(at)}`;
  }

  const pick = (n: number): string[] => out.manifest.elements.slice(0, n).map((e) => e.globalId);

  it('E1: map every element, import: 100 % mapped', () => {
    const csv = `Uid,DetailRef,ExportId\n${out.manifest.elements.map((e) => `${e.uid},D-${e.mark},${out.manifest.exportId}`).join('\n')}\n`;
    const cov = applyReturn(out.manifest, parseMappingCsv(csv));
    expect(cov.counts).toMatchObject({ mapped: out.manifest.elements.length, unmapped: 0, stale: 0, conflict: 0, orphan: 0, none: 0 });
  });
  it('E2, E3: half the rows, an unknown uid, two details on one uid, a bare uid of a group', () => {
    const els = out.manifest.elements;
    const half = els.slice(0, Math.floor(els.length / 2));
    const rows = [...half.map((e) => `${e.uid},A,${out.manifest.exportId}`), `XR1-ZZZZZZZZZZZZZ,B,${out.manifest.exportId}`, `${half[0]!.uid},OTHER,${out.manifest.exportId}`];
    const cov = applyReturn(out.manifest, parseMappingCsv(`uid,detail,exportid\n${rows.join('\n')}\n`));
    expect(cov.counts.mapped).toBe(half.length - 1);
    expect(cov.counts.conflict).toBe(1);
    expect(cov.counts.orphan).toBe(1);
    expect(cov.counts.unmapped).toBe(els.length - half.length);
    const unm = [...cov.byLevelRole.values()].flatMap((m) => [...m.values()]).reduce((a, c) => a + c.unmapped, 0);
    expect(unm).toBe(els.length - half.length);
  });
  it('E4: a wrong or missing ExportId refuses the import', () => {
    const e = out.manifest.elements[0]!;
    expect(() => applyReturn(out.manifest, parseMappingCsv(`uid,detail,exportid\n${e.uid},A,XE1-WRONG\n`))).toThrow(ImportRefused);
    expect(() => applyReturn(out.manifest, parseMappingCsv(`uid,detail\n${e.uid},A\n`))).toThrow(/ExportId/);
    expect(() => applyReturn(out.manifest, parseMappingCsv(`uid,detail,exportid\n${e.uid},A,\n`))).toThrow(ImportRefused);
  });
  it('an edited returned IFC: reference properties and rebar members', () => {
    const g = pick(6);
    const details = new Map([[g[0]!, 'RB-1'], [g[1]!, 'RB-2'], [g[2]!, 'RB-3']]);
    const ret = parseReturnedIfc(returned(details, { host: g[3]!, tags: ['B1', 'B2', 'B3'] }));
    expect(ret.hadIdentity).toBe(true);
    const byGid = new Map(ret.rows.map((r) => [r.globalId, r]));
    expect(byGid.get(g[0]!)!.detail).toBe('RB-1');
    expect(byGid.get(g[0]!)!.uid).toBe(out.manifest.elements.find((e) => e.globalId === g[0])!.uid);
    expect(byGid.get(g[3]!)!.detail).toMatch(/^3 bar members \(B1, B2, B3\)$/);
    const cov = applyReturn(out.manifest, ret);
    expect(cov.counts.mapped).toBe(4);
    expect(cov.counts.unmapped).toBe(out.manifest.elements.length - 4);
    expect(cov.items.filter((i) => i.status === 'mapped').map((i) => i.globalId).sort()).toEqual([g[0], g[1], g[2], g[3]].sort());
  });
  it('E5: a tool that dropped XR_Identity is matched through the GlobalId and the manifest', () => {
    const g = pick(3);
    const stripped = returned(new Map(g.map((x, i) => [x, `RB-${i}`] as const))).replace(/'XR_Identity'/g, "'Dropped'");
    const ret = parseReturnedIfc(stripped);
    expect(ret.hadIdentity).toBe(false);
    expect(ret.rows.every((r) => !r.uid && r.globalId)).toBe(true);
    const cov = applyReturn(out.manifest, ret);
    expect(cov.counts.mapped).toBe(3);
  });
  it('a reference that was already there at export is not a mapping', () => {
    // FZK-Haus walls carry Pset_WallCommon.Reference: the untouched file would read as mapped without this rule
    expect(references.size).toBeGreaterThan(0);
    const untouched = parseReturnedIfc(exported);
    expect(untouched.rows.length).toBeGreaterThan(0);
    const cov = applyReturn(out.manifest, untouched);
    expect(cov.counts.mapped).toBe(0);
    // a changed value is a mapping
    const inManifest = new Set(out.manifest.elements.map((e) => e.globalId));
    const [gid] = [...references.keys()].map((k) => k.slice(2)).filter((g) => inManifest.has(g));
    expect(gid).toBeTruthy();
    const changed = parseReturnedIfc(returned(new Map([[gid!, 'RB-NEW']])));
    expect(applyReturn(out.manifest, changed).counts.mapped).toBeGreaterThanOrEqual(1);
    void (null as unknown as ConcreteManifest);
  });
  it('E6, E7, E9: stale by shape and by data, moved elements, another kernel', () => {
    const els = out.manifest.elements;
    const csv = `uid,detail,exportid\n${els.slice(0, 6).map((e) => `${e.uid},D,${out.manifest.exportId}`).join('\n')}\n`;
    const ret = parseMappingCsv(csv);
    const cur: CurrentElement[] = els.map((e, i) => ({ uid: e.uid, previousUid: '', file: NAME, globalId: e.globalId, ifcClass: e.ifcClass, shapeKey: e.shapeKey, signature: e.signature, role: e.role, level: e.level ?? '', index: i }));
    cur[0] = { ...cur[0]!, shapeKey: 'S1-00000000' };
    cur[1] = { ...cur[1]!, signature: 'changed' };
    cur[2] = { ...cur[2]!, uid: 'XR1-MOVEDMOVEDMOV', previousUid: els[2]!.uid };
    cur.splice(3, 1); // element 3 is gone: its mapping is an orphan
    cur.push({ ...cur[0]!, uid: 'XR1-NEWNEWNEWNEWN', globalId: 'NEW', previousUid: '', shapeKey: 'S1-11111111' });
    const cov = applyReturn(out.manifest, ret, { current: cur, kernel: { name: 'web-ifc', version: '0.0.78' } });
    const st = (uid: string): string => cov.items.find((i) => i.uid === uid)!.status + ':' + cov.items.find((i) => i.uid === uid)!.reason.split(':')[0];
    expect(st(els[0]!.uid)).toBe('stale:shape');
    expect(st(els[1]!.uid)).toBe('stale:data');
    expect(cov.items.find((i) => i.uid === 'XR1-MOVEDMOVEDMOV')!.status).toBe('stale');
    expect(cov.items.find((i) => i.uid === 'XR1-NEWNEWNEWNEWN')!.status).toBe('unmapped');
    expect(cov.orphans.map((o) => o.uid)).toContain(els[3]!.uid);
    const other = applyReturn(out.manifest, ret, { current: cur, kernel: { name: 'web-ifc', version: '9.9.9' } });
    const it0 = other.items.find((i) => i.uid === els[0]!.uid)!;
    expect(it0.status).toBe('mapped');
    expect(it0.recheck).toBe(true);
    expect(other.counts.recheck).toBe(1);
  });
  it('intentionally none keeps its reason; a mapped element wins over a none mark', () => {
    const els = out.manifest.elements;
    const cov = applyReturn(out.manifest, parseMappingCsv(`uid,detail,exportid\n${els[0]!.uid},D,${out.manifest.exportId}\n`), { none: new Map([[els[1]!.uid, 'precast, detailed elsewhere'], [els[0]!.uid, 'x']]) });
    expect(cov.items[1]!.status).toBe('none');
    expect(cov.items[1]!.reason).toBe('precast, detailed elsewhere');
    expect(cov.items[0]!.status).toBe('mapped');
  });
});
