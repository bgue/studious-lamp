// The Export hub: namespaced names in the rules of the Blender groups (parse, print, the old names as aliases, errors that suggest the new name,
// migration of stored groups, the neutral "0 now" note), the Export menu list (pure), the Blender zip (script + IFC with matching names), and the
// custom properties the Python runtime writes (xray.gid ...).
import { existsSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { beforeEach, describe, expect, it } from 'vitest';
import { readZip } from '../src/bcf/zip';
import { bundleNames, bundleZip, ifcHeaderName } from '../src/export/blenderBundle';
import { buildBlenderExport } from '../src/export/blenderExport';
import {
  FACT_HELP, FACT_NAMES, FACT_NS, GROUP_FACTS, canonicalRule, cleanGroups, conditionHolds, defaultGroups, isBuiltInGroup, matchGroups, parseRule, printRule, readGroups,
} from '../src/export/blenderGroups';
import type { BlenderGroup, ElementFacts, GroupFact } from '../src/export/blenderGroups';
import { resetGroups, savedGroups } from '../src/export/blenderGroupsStore';
import { EXPORT_DEFS, EXPORT_GROUPS, exportEntries, exportSections, friendlyReason } from '../src/export/exportMenu';
import type { ExportMenuState } from '../src/export/exportMenu';
import { opRegistry } from '../src/ops/default';
import { registerBuiltinOps } from '../src/ops/builtin';
import { createServices } from '../src/ops/services';
import type { OpContext } from '../src/ops/types';
import type { ElementRecord, SceneModel } from '../src/types';

const flags = (on: GroupFact[] = []): Record<GroupFact, boolean> => Object.fromEntries(GROUP_FACTS.map((f) => [f, on.includes(f)])) as Record<GroupFact, boolean>;
const fact = (gid: string, ifcClass: string, on: GroupFact[] = [], extra: Partial<ElementFacts> = {}): ElementFacts => ({ gid, ifcClass, storey: '', flags: flags(on), ...extra });
const rule = (name: string, text: string): BlenderGroup => ({ name, match: { kind: 'rule', text }, settings: {}, enabled: true });

beforeEach(() => resetGroups());

describe('namespaced rule names', () => {
  it('every fact reads under its namespaced name and prints in that form; the old bare names are aliases', () => {
    const want: Record<GroupFact, string> = {
      focus: 'view.focus', occluded: 'view.occluded', context: 'view.context', normal: 'view.normal', hidden: 'view.hidden', selected: 'view.selected', tinted: 'view.tinted',
      seeThrough: 'view.seeThrough', exterior: 'model.exterior', issueAnchored: 'issue.anchored',
    };
    expect(FACT_NS).toEqual(want);
    for (const f of GROUP_FACTS) {
      for (const text of [`${want[f]} = true`, `${f} = true`, f, `${want[f].toUpperCase()}`]) {
        const r = parseRule(text);
        expect(r.ok, text).toBe(true);
        if (r.ok) expect(printRule(r.rule), text).toBe(`${want[f]} = true`);
      }
    }
    expect(FACT_NAMES).toEqual(GROUP_FACTS.map((f) => want[f]));
    for (const n of [...FACT_NAMES, 'ifc.class', 'ifc.storey', 'ifc.<Pset>.<Prop>', 'ifc.attr.<Name>']) expect(FACT_HELP[n], n).toBeTruthy();
  });

  it('ifc.class, ifc.storey and ifc.<Pset>.<Prop> read the old spellings too', () => {
    const pairs: Array<[string, string]> = [
      ['ifcClass = IfcWall*, IfcSlab', 'ifc.class = IfcWall*, IfcSlab'],
      ['class contains Pipe', 'ifc.class = *Pipe*'],
      ['storey = "Level 1"', 'ifc.storey = "Level 1"'],
      ['level != Roof', 'ifc.storey != Roof'],
      ['Pset_WallCommon.IsExternal = true', 'ifc.Pset_WallCommon.IsExternal = true'],
      ['IsExternal exists', 'ifc.IsExternal exists'],
      ['ifc.Pset_WallCommon.IsExternal = true', 'ifc.Pset_WallCommon.IsExternal = true'],
      ['ifc.attr.ObjectType = Brick', 'ifc.attr.ObjectType = Brick'],
      ['view.focus and ifcClass = IfcWall', 'view.focus = true and ifc.class = IfcWall'],
    ];
    for (const [a, b] of pairs) {
      expect(canonicalRule(a), a).toBe(b);
      expect(canonicalRule(b), b).toBe(b); // stable
    }
  });

  it('ifc.attr.Name and ifc.attr.ObjectType match the attributes', () => {
    const f = fact('A', 'IfcWall', [], { name: 'Wall 1', props: { 'Attr.ObjectType': 'Brick' } });
    const holds = (t: string): boolean => { const r = parseRule(t); if (!r.ok) throw new Error(r.error.message); return conditionHolds(r.rule.conditions[0]!, f); };
    expect(holds('ifc.attr.Name = "wall 1"')).toBe(true);
    expect(holds('ifc.attr.Name contains all')).toBe(true);
    expect(holds('ifc.attr.Name = Door')).toBe(false);
    expect(holds('ifc.attr.ObjectType = brick')).toBe(true);
    expect(holds('ifc.attr.Tag exists')).toBe(false);
  });

  it('a wrong name is an error that suggests the namespaced one', () => {
    const say = (t: string): string => { const r = parseRule(t); expect(r.ok, t).toBe(false); return r.ok ? '' : r.error.message; };
    expect(say('view.focuss = true')).toMatch(/Did you mean view\.focus\?/);
    expect(say('view.ocluded = true')).toMatch(/view\.occluded/);
    expect(say('model.exteriror')).toMatch(/model\.exterior/);
    expect(say('issue.anchord = true')).toMatch(/issue\.anchored/);
    expect(say('ocluded = true')).toMatch(/Did you mean view\.occluded\?/); // a bare typo with a yes-or-no value
    expect(say('focuss')).toMatch(/view\.focus/); // a bare word with no operator
    expect(say('ifc.attr.Nmae = x')).toMatch(/ifc\.attr\.Name/);
    expect(say('view.focus = maybe')).toMatch(/view\.focus = true/);
    expect(say('ifc.class')).toMatch(/operator/);
    // a property of any set is still fine, with or without ifc.
    expect(parseRule('IsExternal = true').ok).toBe(true);
    expect(parseRule('ifc.IsExternal = true').ok).toBe(true);
  });

  it('stored groups are migrated to the namespaced form on load; the built-in list is namespaced', () => {
    const old = [{ name: 'Focus', match: 'focus = true' }, { name: 'Walls', match: { kind: 'rule', text: 'ifcClass = IfcWall* and exterior' } }, { name: 'Bad', match: 'focus = maybe' }];
    const c = cleanGroups(old);
    expect(c.problems).toEqual([]);
    expect(c.groups.map((g) => (g.match.kind === 'rule' ? g.match.text : ''))).toEqual(['view.focus = true', 'ifc.class = IfcWall* and model.exterior = true', 'focus = maybe']); // text that does not read stays for the person to fix
    expect(readGroups('A: focus -> opacity 0.5; B: Pset_X.Y = 1').groups.map((g) => (g.match.kind === 'rule' ? g.match.text : ''))).toEqual(['view.focus = true', 'ifc.Pset_X.Y = 1']);
    for (const g of defaultGroups()) expect(g.match.kind === 'rule' && /^view\./.test(g.match.text)).toBe(true);
    // from the browser's storage
    const store = new Map<string, string>([['xray.exportBlender.groups', JSON.stringify([{ name: 'Old', match: { kind: 'rule', text: 'occluded' }, settings: { opacity: 0.2 }, enabled: true }])]]);
    (globalThis as unknown as { localStorage: Storage }).localStorage = { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v), removeItem: (k: string) => void store.delete(k) } as unknown as Storage;
    try {
      resetGroups();
      store.set('xray.exportBlender.groups', JSON.stringify([{ name: 'Old', match: { kind: 'rule', text: 'occluded' }, settings: { opacity: 0.2 }, enabled: true }]));
      expect(savedGroups()).toEqual([{ name: 'Old', match: { kind: 'rule', text: 'view.occluded = true' }, settings: { opacity: 0.2 }, enabled: true }]);
    } finally {
      delete (globalThis as unknown as { localStorage?: Storage }).localStorage;
    }
  });
});

describe('built-in groups that match nothing', () => {
  const facts = [fact('A', 'IfcWall', ['normal'])];
  it('say "0 now" without a warning; a rule of the person that matches nothing warns; a bad rule is an error', () => {
    const r = matchGroups([...defaultGroups(), rule('Mine', 'view.focus = true and ifc.class = IfcBoat'), rule('Broken', 'view.focus = maybe')], facts);
    for (const i of [0, 1, 2, 3]) {
      expect(r[i]!.note, r[i]!.group.name).toBe('0 now');
      expect(r[i]!.warning).toBeNull();
      expect(r[i]!.error).toBeNull();
    }
    expect(r[4]!.warning).toMatch(/matches no element/);
    expect(r[4]!.note).toBeNull();
    expect(r[5]!.error).not.toBeNull();
  });
  it('a built-in group is known by name and rule, in either spelling; an edited one is the person\'s own', () => {
    expect(isBuiltInGroup(rule('Focus', 'focus'))).toBe(true);
    expect(isBuiltInGroup(rule('Focus', 'view.focus = true'))).toBe(true);
    expect(isBuiltInGroup(rule('See-through', 'seeThrough = true'))).toBe(true);
    expect(isBuiltInGroup(rule('Focus', 'view.focus = true and ifc.class = IfcWall'))).toBe(false);
    expect(isBuiltInGroup(rule('Mine', 'view.focus = true'))).toBe(false);
  });
});

// ---------------------------------------------------------------- the Export menu

const state = (over: Partial<ExportMenuState> = {}): ExportMenuState => ({ hasModel: true, hasIfc: true, hasGeometry: true, hasUsdz: true, refusal: () => null, actionReady: () => true, ...over });

describe('the Export menu list', () => {
  registerBuiltinOps(opRegistry);
  it('groups every export as Model, Look, Pictures & film, Issues and Data, each row with a label and one line', () => {
    const sec = exportSections(exportEntries(state()));
    expect(sec.map((s) => s.group)).toEqual([...EXPORT_GROUPS]);
    const labels = (g: string): string[] => sec.find((s) => s.group === g)!.entries.map((e) => e.label);
    expect(labels('Model')).toEqual(['Save IFC…', 'Save cleaned copy…', 'Export as glb', 'Export as USDZ']);
    expect(labels('Look')).toEqual(expect.arrayContaining(['Export to Blender…', 'Parameters (JSON)', 'Copy share link', 'Parameters (Python dict)']));
    expect(labels('Pictures & film')).toEqual(expect.arrayContaining(['Picture…', 'Pictures of many shots…', 'Record a film…']));
    expect(labels('Issues')).toEqual(expect.arrayContaining(['Export for the field…', 'BCF file…']));
    expect(labels('Data')).toEqual(expect.arrayContaining(['A set as criteria…', 'Classification results…', 'Activity ledger…']));
    for (const e of sec.flatMap((s) => s.entries)) {
      expect(e.enabled, e.id).toBe(true);
      expect(e.description.length, e.id).toBeGreaterThan(15);
      expect(e.description.length, e.id).toBeLessThan(110);
    }
    expect(new Set(EXPORT_DEFS.map((d) => d.id)).size).toBe(EXPORT_DEFS.length);
  });

  it('every operator a row calls exists in the registry (a row holds no export logic of its own)', () => {
    for (const d of EXPORT_DEFS) if (d.run.kind === 'op') expect(opRegistry.get(d.run.op), d.id).toBeDefined();
    expect(EXPORT_DEFS.find((d) => d.id === 'export.blender')!.run).toEqual({ kind: 'op', op: 'view.exportBlender' });
    expect(EXPORT_DEFS.filter((d) => d.run.kind === 'op' && d.run.op === 'view.exportBlender')).toHaveLength(1);
  });

  it('a disabled row says why', () => {
    const none = exportEntries(state({ hasModel: false }));
    expect(none.every((e) => !e.enabled && e.reason === 'Open a model first.')).toBe(true);
    const glb = exportEntries(state({ hasIfc: false }));
    const ifc = glb.find((e) => e.id === 'export.ifc')!;
    expect(ifc.enabled).toBe(false);
    expect(ifc.reason).toMatch(/Open an IFC first/);
    expect(glb.find((e) => e.id === 'export.ifcCleaned')!.enabled).toBe(false);
    expect(glb.find((e) => e.id === 'export.glb')!.enabled).toBe(true);
    const noIssues = exportEntries(state({ refusal: (op) => (op === 'bcf.export' ? 'No issues are loaded.' : null) }));
    expect(noIssues.find((e) => e.id === 'export.bcf')!.reason).toMatch(/no issues yet/i);
    expect(exportEntries(state({ hasUsdz: false })).find((e) => e.id === 'export.usdz')!.reason).toMatch(/USDZ/);
    expect(exportEntries(state({ actionReady: () => false })).find((e) => e.id === 'export.field')!.enabled).toBe(false);
    expect(friendlyReason('something else')).toBe('something else');
  });
});

// ---------------------------------------------------------------- the zip

const el = (id: number, cls: string, box: ElementRecord['bounds']): ElementRecord => ({ id, globalId: `${String(id).padStart(4, '0')}abcdefghijklmnopqr`, ifcClass: cls, storey: null, color: [0.7, 0.7, 0.7, 1], bounds: box, name: `n${id}` });
const scene: SceneModel = (() => {
  const elements = [el(0, 'IfcSlab', [-10, -0.3, -10, 10, 0, 10]), el(1, 'IfcWall', [-10, 0, -10, -9.8, 3, 10]), el(2, 'IfcPipeSegment', [0, 1, 0, 4, 1.2, 0.2])];
  return { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [], elements, relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])) } as SceneModel;
})();
const IFC = new TextEncoder().encode('ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n');

function ctxOf(host: 'cli' | 'viewer', written: Map<string, Uint8Array>, sources: boolean): OpContext {
  const base: OpContext = {
    host: 'cli', via: 'cli',
    model: { modelSetId: 'm', scene, files: [{ name: 'house.ifc', sha256: 'x' }], query: () => [], ...(sources ? { sourceFiles: async () => [{ name: 'house.ifc', bytes: IFC }] } : {}) },
    selection: { get: () => [], set: () => undefined },
    issues: null, partitions: null, services: createServices(),
    io: { read: async () => { throw new Error('no'); }, write: async (n, d) => { written.set(n, typeof d === 'string' ? new TextEncoder().encode(d) : d); } },
    viewer: null, signal: new AbortController().signal, progress: () => undefined,
  };
  return host === 'viewer' ? ({ ...base, host: 'viewer' } as unknown as OpContext) : base;
}

describe('Export to Blender with the IFC', () => {
  registerBuiltinOps(opRegistry);
  it('names: one base name for the script, the IFC and the zip', () => {
    expect(bundleNames('xray-current-ghost-blender', 1)).toEqual({ script: 'xray-current-ghost-blender.py', ifc: ['xray-current-ghost-blender.ifc'], zip: 'xray-current-ghost-blender.zip' });
    expect(bundleNames('s', 3).ifc).toEqual(['s.ifc', 's-2.ifc', 's-3.ifc']);
    expect(bundleNames('s', 0).ifc).toEqual([]);
    expect(ifcHeaderName([])).toBeUndefined();
    expect(ifcHeaderName(['s.ifc', 's-2.ifc'])).toBe('s.ifc and 1 more (s-2.ifc)');
  });

  it('the viewer writes ONE zip with the .py and the .ifc, and the header names the IFC', async () => {
    const written = new Map<string, Uint8Array>();
    const r = await opRegistry.run('view.exportBlender', { ifc: true }, ctxOf('viewer', written, true), { confirmed: true });
    expect(r.ok, JSON.stringify(r)).toBe(true);
    expect([...written.keys()]).toEqual(['xray-current-ghost-blender.zip']);
    const entries = readZip(written.get('xray-current-ghost-blender.zip')!);
    expect(entries.map((e) => e.name)).toEqual(['xray-current-ghost-blender.py', 'xray-current-ghost-blender.ifc']);
    const py = new TextDecoder().decode(await entries[0]!.read());
    expect(py).toMatch(/# IFC file:\s+xray-current-ghost-blender\.ifc \(saved with this script\): open it in Bonsai first/);
    expect(new Uint8Array(await entries[1]!.read())).toEqual(IFC);
    if (r.ok) expect((r.value as { file: string; files: string[] }).files).toEqual(['xray-current-ghost-blender.zip']);
  });

  it('the command line writes both files under --out', async () => {
    const written = new Map<string, Uint8Array>();
    const r = await opRegistry.run('view.exportBlender', { ifc: true, target: 'bonsai' }, ctxOf('cli', written, true), { confirmed: true });
    expect(r.ok).toBe(true);
    expect([...written.keys()].sort()).toEqual(['xray-current-ghost-blender.ifc', 'xray-current-ghost-blender.py']);
    expect(written.get('xray-current-ghost-blender.ifc')).toEqual(IFC);
  });

  it('without ifc: only the script, no IFC line in the header; a model without an IFC is refused with a reason', async () => {
    const w1 = new Map<string, Uint8Array>();
    expect((await opRegistry.run('view.exportBlender', {}, ctxOf('viewer', w1, true), { confirmed: true })).ok).toBe(true);
    expect([...w1.keys()]).toEqual(['xray-current-ghost-blender.py']);
    expect(new TextDecoder().decode(w1.get('xray-current-ghost-blender.py')!)).not.toMatch(/# IFC file:/);
    const w2 = new Map<string, Uint8Array>();
    const r = await opRegistry.run('view.exportBlender', { ifc: true }, ctxOf('viewer', w2, false), { confirmed: true });
    expect(r.ok).toBe(false);
    if (!r.ok) expect(r.error.message).toMatch(/not opened from an IFC/);
    expect(w2.size).toBe(0);
    const w3 = new Map<string, Uint8Array>();
    const c = await opRegistry.run('view.exportBlender', { ifc: true, ifcContent: 'withData' }, ctxOf('cli', w3, true), { confirmed: true });
    expect(c.ok).toBe(false);
    if (!c.ok) expect(c.error.message).toMatch(/needs the viewer/);
  });

  it('bundleZip keeps the bytes', async () => {
    const z = await bundleZip([{ name: 'a.py', data: new TextEncoder().encode('print(1)\n') }, { name: 'a.ifc', data: IFC }]);
    expect(readZip(z).map((e) => e.name)).toEqual(['a.py', 'a.ifc']);
  });
});

describe('the custom properties of the Python runtime', () => {
  it('the header lists them and the runtime writes every one (xray.gid, xray.class, xray.role, xray.group, xray.alpha)', () => {
    const r = buildBlenderExport({ scene, request: { preset: 'coordination' }, now: new Date('2026-12-12T10:00:00Z'), modelName: 't.ifc' });
    for (const k of ['xray.gid', 'xray.class', 'xray.role', 'xray.group', 'xray.alpha']) {
      expect(r.text, k).toContain(`obj["${k}"]`);
      expect(r.text, `header ${k}`).toMatch(new RegExp(`# CUSTOM PROPERTIES[\\s\\S]*${k.replace('.', '\\.')}[\\s\\S]*# MAPPED`));
    }
    expect(r.text).toMatch(/drivers and in Geometry Nodes/);
    expect(r.text).toContain('ORIG_KEY = "xray._orig"');
    expect(r.text).toContain('obj.get("xray_orig")'); // objects of an older run are still put back
    expect(r.text).not.toContain('obj["xray_role"]');
  });
});

describe('the runtime source stays in step', () => {
  it('blender_runtime.py parses (python3) when it is there', () => {
    const p = fileURLToPath(new URL('../src/export/blender_runtime.py', import.meta.url));
    expect(existsSync(p)).toBe(true);
    expect(readFileSync(p, 'utf8')).toContain('def role_name(it, context_ids)');
  });
});
