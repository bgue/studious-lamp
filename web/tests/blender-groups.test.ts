// Settings groups of "Export to Blender": the rule parser and printer, matching of every fact, wildcards and property paths, lists, sets and the
// selection, first match wins, the built-in groups, the stored form (validation, the configuration section, the setting), the GROUPS section of the
// script, the See-through look, and the operator with the `groups` and `groupsFile` parameters.
import { spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, beforeEach, describe, expect, it } from 'vitest';
import { applySeeThroughToLook, collectFacts, issueAnchoredIds } from '../src/export/blenderFacts';
import {
  GROUP_FACTS, canonicalRule, cleanGroups, collectionNames, defaultGroups, effectiveGroups, factsUsed, matchGroups, parseGroupsText, parseRule, printGroups, printRule, readGroups, wildcard,
} from '../src/export/blenderGroups';
import type { BlenderGroup, ElementFacts, GroupFact } from '../src/export/blenderGroups';
import { resetGroups, savedGroups, saveGroups } from '../src/export/blenderGroupsStore';
import { buildBlenderExport } from '../src/export/blenderExport';
import { modelLook } from '../src/export/blenderLook';
import { LOOK_LABEL, defaultStyleDoc, lookOf } from '../src/export/blenderStyle';
import { settingsRegistry } from '../src/settings/registry';
import { SEE_THROUGH_DEFAULTS } from '../src/model/seeThrough';
import { opRegistry } from '../src/ops/default';
import { registerBuiltinOps } from '../src/ops/builtin';
import { createServices } from '../src/ops/services';
import type { OpContext } from '../src/ops/types';
import type { ElementRecord, SceneModel } from '../src/types';
import { runTaskHeadless } from '../src/anim/script/taskHeadless';

const dir = mkdtempSync(join(tmpdir(), 'xray-groups-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));
beforeEach(() => resetGroups());

function flags(on: GroupFact[] = []): Record<GroupFact, boolean> {
  const f = {} as Record<GroupFact, boolean>;
  for (const k of GROUP_FACTS) f[k] = on.includes(k);
  return f;
}
const fact = (gid: string, ifcClass: string, on: GroupFact[] = [], extra: Partial<ElementFacts> = {}): ElementFacts => ({ gid, ifcClass, storey: '', flags: flags(on), ...extra });
const rule = (name: string, text: string, settings = {}, enabled = true): BlenderGroup => ({ name, match: { kind: 'rule', text }, settings, enabled });
const idsOf = (groups: BlenderGroup[], facts: ElementFacts[], ctx = {}) => matchGroups(groups, facts, ctx).map((r) => r.ids);

describe('the rule text', () => {
  it('reads and prints every form, in one canonical spelling', () => {
    const cases: Array<[string, string]> = [
      ['view.occluded = true', 'view.occluded = true'],
      ['view.occluded', 'view.occluded = true'],
      ['not view.focus', 'view.focus = false'],
      ['  VIEW.FOCUS   =  yes ', 'view.focus = true'],
      ['view.hidden != true', 'view.hidden = false'],
      ['view.focus = true and ifc.class = IfcWall*', 'view.focus = true and ifc.class = IfcWall*'],
      ['ifc.class in IfcWall*, IfcSlab', 'ifc.class = IfcWall*, IfcSlab'],
      ['ifc.class != IfcSpace', 'ifc.class != IfcSpace'],
      ['ifc.class contains Pipe', 'ifc.class = *Pipe*'],
      ['ifc.storey = "Level 1"', 'ifc.storey = "Level 1"'],
      ['ifc.storey contains ground', 'ifc.storey contains ground'],
      ['ifc.Pset_WallCommon.IsExternal = true', 'ifc.Pset_WallCommon.IsExternal = true'],
      ['ifc.IsExternal=TRUE', 'ifc.IsExternal = TRUE'],
      ['ifc.Pset_X.Fire contains "2 h"', 'ifc.Pset_X.Fire contains "2 h"'],
      ['ifc.FireRating exists', 'ifc.FireRating exists'],
      ['ifc.FireRating missing', 'ifc.FireRating missing'],
      ['ifc.Reference != W01', 'ifc.Reference != W01'],
      ['view.seeThrough = true or issue.anchored = true', 'view.seeThrough = true or issue.anchored = true'],
      ['view.see-through and model.exterior', 'view.seeThrough = true and model.exterior = true'],
      ['ifc.attr.name = Wall 1', 'ifc.attr.Name = "Wall 1"'],
      ['ifc.attr.PredefinedType != SOLIDWALL', 'ifc.attr.PredefinedType != SOLIDWALL'],
    ];
    for (const [text, want] of cases) {
      const r = parseRule(text);
      expect(r.ok, text).toBe(true);
      if (!r.ok) continue;
      expect(printRule(r.rule), text).toBe(want);
      // printing and reading again is stable
      const again = parseRule(want);
      expect(again.ok && printRule(again.rule), want).toBe(want);
    }
    expect(canonicalRule('view.occluded')).toBe('view.occluded = true');
    expect(canonicalRule('= =')).toBe('= ='); // not a rule: the text stays as it is
  });

  it('refuses what it cannot read, with a plain message and a technical detail', () => {
    const bad: Array<[string, RegExp]> = [
      ['', /empty/i],
      ['view.focus = maybe', /true or false/],
      ['view.focus > 3', /operator|missing/i],
      ['view.focus = true and', /empty/i],
      ['view.focus = true and view.hidden = true or view.tinted = true', /not both/],
      ['ifc.storey = "Level 1', /quote/i],
      ['ifc.class', /operator|missing/i],
      ['ifc.class contains', /at least one class|needs/i],
      ['ifc.Pset.Prop =', /needs a value/],
      ['ifc.Pset.Prop exists 3', /takes no value/],
      ['ifc.Prop in a,b', /ifc\.class/],
      ['not ifc.Pset.X = 3', /not/],
      ['view.focus contains yes', /yes-or-no/],
      ['a/b = 3', /not a property/],
      ['ifc.attr.Colour = red', /not an attribute/],
    ];
    for (const [text, re] of bad) {
      const r = parseRule(text);
      expect(r.ok, text).toBe(false);
      if (r.ok) continue;
      expect(r.error.message, text).toMatch(re);
      expect(r.error.detail.length, text).toBeGreaterThan(3);
      expect(r.error.at).toBeGreaterThanOrEqual(0);
    }
  });

  it('matches wildcards: * and ? whole-text, any case, with regex characters literal', () => {
    expect(wildcard('IfcWall*', 'IfcWallStandardCase')).toBe(true);
    expect(wildcard('ifcwall*', 'IfcWall')).toBe(true);
    expect(wildcard('IfcWall', 'IfcWallStandardCase')).toBe(false);
    expect(wildcard('Ifc?lab', 'IfcSlab')).toBe(true);
    expect(wildcard('a.b', 'axb')).toBe(false);
    expect(wildcard('*(1)*', 'door (1) x')).toBe(true);
  });
});

describe('matching', () => {
  const facts = [
    fact('F1', 'IfcWall', ['focus'], { storey: 'Level 1', props: { 'Pset_WallCommon.IsExternal': true, 'Pset_WallCommon.FireRating': '2 h', 'Qto.Area': 12.5 } }),
    fact('O1', 'IfcWallStandardCase', ['occluded', 'exterior', 'context'], { storey: 'Level 1', props: { 'Pset_WallCommon.IsExternal': false } }),
    fact('O2', 'IfcSlab', ['occluded', 'seeThrough'], { storey: 'Level 2' }),
    fact('N1', 'IfcDoor', ['normal', 'selected', 'tinted'], { storey: 'Ground floor' }),
    fact('H1', 'IfcPipeSegment', ['hidden', 'issueAnchored']),
  ];
  const take = (text: string) => matchGroups([rule('g', text)], facts)[0]!.ids;

  it('every fact', () => {
    expect(take('view.focus = true')).toEqual(['F1']);
    expect(take('view.occluded = true')).toEqual(['O1', 'O2']);
    expect(take('context = true')).toEqual(['O1']);
    expect(take('normal = true')).toEqual(['N1']);
    expect(take('hidden = true')).toEqual(['H1']);
    expect(take('selected = true')).toEqual(['N1']);
    expect(take('tinted = true')).toEqual(['N1']);
    expect(take('exterior = true')).toEqual(['O1']);
    expect(take('seeThrough = true')).toEqual(['O2']);
    expect(take('issueAnchored = true')).toEqual(['H1']);
    expect(take('focus = false')).toEqual(['O1', 'O2', 'N1', 'H1']);
  });

  it('ifcClass with wildcards, lists and exclusion; storey; and / or', () => {
    expect(take('ifcClass = IfcWall*')).toEqual(['F1', 'O1']);
    expect(take('ifcClass = IfcSlab, IfcDoor')).toEqual(['O2', 'N1']);
    expect(take('ifcClass != IfcWall*')).toEqual(['O2', 'N1', 'H1']);
    expect(take('occluded = true and ifcClass = IfcWall*')).toEqual(['O1']);
    expect(take('focus = true or hidden = true')).toEqual(['F1', 'H1']);
    expect(take('storey = "Level 1"')).toEqual(['F1', 'O1']);
    expect(take('storey = Level*')).toEqual(['F1', 'O1', 'O2']);
    expect(take('storey contains ground')).toEqual(['N1']);
    expect(take('storey != "Level 1"')).toEqual(['O2', 'N1', 'H1']);
  });

  it('properties: Pset.Prop, a bare Prop, equals, contains, exists, missing, numbers', () => {
    expect(take('Pset_WallCommon.IsExternal = true')).toEqual(['F1']);
    expect(take('Pset_WallCommon.IsExternal = false')).toEqual(['O1']);
    expect(take('IsExternal = true')).toEqual(['F1']);
    expect(take('pset_wallcommon.isexternal exists')).toEqual(['F1', 'O1']);
    expect(take('IsExternal missing')).toEqual(['O2', 'N1', 'H1']);
    expect(take('FireRating contains h')).toEqual(['F1']);
    expect(take('Pset_WallCommon.FireRating = "2 H"')).toEqual(['F1']);
    expect(take('Qto.Area = 12.50')).toEqual(['F1']);
    expect(take('Area = 12.5')).toEqual(['F1']);
    expect(take('Pset_WallCommon.IsExternal != true')).toEqual(['O1', 'O2', 'N1', 'H1']);
    expect(take('Pset_WallCommon.Nope = true')).toEqual([]);
    expect(take('Wall.IsExternal = true')).toEqual([]); // a dotted path is exact, not a suffix
  });

  it('a list, a saved set (any case) and the selection; each says what it could not find', () => {
    const g: BlenderGroup[] = [
      { name: 'list', match: { kind: 'list', ids: ['O2', 'N1', 'X9'] }, settings: {}, enabled: true },
      { name: 'set', match: { kind: 'set', name: 'my set' }, settings: {}, enabled: true },
      { name: 'sel', match: { kind: 'selection' }, settings: {}, enabled: true },
    ];
    const ctx = { sets: new Map([['My Set', ['F1', 'H1']]]), selection: ['F1'] };
    const r = matchGroups(g, facts, ctx);
    expect(r[0]!.ids).toEqual(['O2', 'N1']);
    expect(r[0]!.warning).toMatch(/1 GlobalId not in the model/);
    expect(r[1]!.ids).toEqual(['F1', 'H1']);
    expect(r[2]!.ids).toEqual([]); // F1 is taken by the set above
    expect(r[2]!.matched).toBe(1);
    expect(r[2]!.warning).toMatch(/taken by a group above/);
    // no viewer: no sets, no selection
    const none = matchGroups(g, facts, {});
    expect(none[1]!.error?.message).toMatch(/only known in the viewer/);
    expect(none[2]!.warning).toMatch(/Nothing is selected/);
    const missing = matchGroups([g[1]!], facts, { sets: new Map() });
    expect(missing[0]!.error?.message).toMatch(/no saved set named "my set"/);
  });

  it('the first enabled group that matches takes the element; the rest keep matching what is left', () => {
    const groups = [rule('A', 'occluded = true and ifcClass = IfcWall*'), rule('B', 'occluded = true'), rule('Off', 'focus = true', {}, false), rule('C', 'focus = true'), rule('Never', 'focus = true')];
    const r = matchGroups(groups, facts);
    expect(r.map((x) => x.ids)).toEqual([['O1'], ['O2'], [], ['F1'], []]);
    expect(r[1]!.matched).toBe(2); // B matches O1 too, A took it
    expect(r[2]!.matched).toBe(1); // a disabled group still counts for the dialog
    expect(r[4]!.warning).toMatch(/taken by a group above/);
    expect(r.every((x) => !x.error)).toBe(true);
    const all = r.flatMap((x) => x.ids);
    expect(new Set(all).size).toBe(all.length); // no element is in two groups
  });

  it('a rule that does not parse takes nothing and says why; one that matches nothing warns', () => {
    const r = matchGroups([rule('bad', 'focus = maybe'), rule('none', 'ifcClass = IfcBoat'), rule('ok', 'focus')], facts);
    expect(r[0]!.error?.message).toMatch(/true or false/);
    expect(r[0]!.ids).toEqual([]);
    expect(r[1]!.warning).toMatch(/matches no element/);
    expect(r[2]!.ids).toEqual(['F1']);
  });

  it('works out only the facts the rules ask for', () => {
    expect([...factsUsed([rule('a', 'exterior = true and ifcClass = IfcWall*'), rule('b', 'focus', {}, false), rule('c', 'issueAnchored = true')])].sort()).toEqual(['exterior', 'issueAnchored']);
  });
});

describe('the facts of the model and the look', () => {
  const el = (id: number, cls: string, extra: Partial<ElementRecord> = {}): ElementRecord => ({ id, globalId: `G${id}`, ifcClass: cls, storey: 0, color: [0.5, 0.5, 0.5, 1], bounds: [id * 3, 0, 0, id * 3 + 1, 3, 4], ...extra });
  const elements = [el(0, 'IfcWall', { props: { 'Pset_WallCommon.IsExternal': true } }), el(1, 'IfcWall', { props: { 'Pset_WallCommon.IsExternal': false }, storey: 1 }), el(2, 'IfcPump'), el(3, 'IfcSlab', { storey: null })];
  const scene = { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Ground', elevation: 0 }, { id: 1, name: 'Level 1', elevation: 3 }], elements, relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])) } as unknown as SceneModel;
  const base = { scene, contextIds: null, focusIds: null, hiddenIds: [], tintedIds: [], seeThroughIds: null, issueIds: new Set<string>(), focusClasses: new Set(['IfcPump']), ctxClasses: new Set(['IfcWall']) };

  it('headless: the focus and the context come from the classes; the exterior from the property; the storey by name', () => {
    const look = modelLook(scene, new Set(['IfcPump']), true);
    const f = collectFacts({ ...base, look, needs: new Set<GroupFact>(['exterior']) });
    const by = new Map(f.map((x) => [x.gid, x]));
    expect(by.get('G2')!.flags.focus).toBe(true);
    expect(by.get('G0')!.flags.context).toBe(true);
    expect(by.get('G0')!.flags.exterior).toBe(true);
    expect(by.get('G1')!.flags.exterior).toBe(false);
    expect(by.get('G1')!.storey).toBe('Level 1');
    expect(by.get('G3')!.storey).toBe('');
    expect(by.get('G0')!.flags.normal).toBe(true);
  });

  it('from a viewer look: roles, selection, tints, hidden, issues and the See-through ids', () => {
    const look = { source: 'viewer' as const, opacity: true, occ: null, elements: [
      { gid: 'G0', color: [0.5, 0.5, 0.5] as [number, number, number], alpha: 0.3, role: 'g' as const },
      { gid: 'G1', color: [0.5, 0.5, 0.5] as [number, number, number], alpha: 1, role: 'n' as const, sel: true },
      { gid: 'G2', color: [0.5, 0.5, 0.5] as [number, number, number], alpha: 1, role: 'f' as const },
      { gid: 'G3', color: [0.5, 0.5, 0.5] as [number, number, number], alpha: 1, role: 'h' as const },
    ] };
    const f = collectFacts({ ...base, look, contextIds: ['G0'], focusIds: ['G2'], hiddenIds: [], tintedIds: ['G1'], seeThroughIds: [0], issueIds: new Set(['G3']), needs: new Set<GroupFact>() });
    const by = new Map(f.map((x) => [x.gid, x.flags]));
    expect(by.get('G0')).toMatchObject({ occluded: true, context: true, seeThrough: true, normal: false });
    expect(by.get('G1')).toMatchObject({ selected: true, tinted: true, normal: true });
    expect(by.get('G2')).toMatchObject({ focus: true });
    expect(by.get('G3')).toMatchObject({ hidden: true, issueAnchored: true, normal: false });
  });

  it('the elements an issue names: its pin and its viewpoint selection (with a ~n suffix cut); none without an issues plugin', () => {
    const topic = { pin: { elementGuid: 'G0' }, viewpoints: [{ data: { selection: [{ ifcGuid: 'G2~3' }] }, annotations: [] }] };
    const app = { services: { get: (n: string) => (n === 'issues' ? { controller: { topics: () => [topic] } } : undefined) } } as never;
    expect([...issueAnchoredIds(app)].sort()).toEqual(['G0', 'G2']);
    expect(issueAnchoredIds(null).size).toBe(0);
    expect(issueAnchoredIds({ services: { get: () => undefined } } as never).size).toBe(0);
  });

  it('See-through put into a look: ghosts the outer wall with the mode\'s opacity and colour loss, leaves focus and hidden alone', () => {
    const look = modelLook(scene, new Set(['IfcPump']), true);
    look.elements.find((e) => e.gid === 'G0')!.color = [0.9, 0.4, 0.2];
    const n = applySeeThroughToLook(look, scene, { ...SEE_THROUGH_DEFAULTS, enabled: true, target: 'outer-walls', opacity: 0.2, desaturate: 1 });
    expect(n).toBe(1);
    const w = look.elements.find((e) => e.gid === 'G0')!;
    expect(w.alpha).toBe(0.2);
    expect(w.role).toBe('g');
    const lum = 0.9 * 0.299 + 0.4 * 0.587 + 0.2 * 0.114;
    expect(w.color[0]).toBeCloseTo(lum * 0.92, 2);
    expect(look.elements.find((e) => e.gid === 'G1')!.alpha).toBe(1);
    expect(look.elements.find((e) => e.gid === 'G2')!.role).toBe('f');
  });
});

describe('defaults, collections and the text form', () => {
  it('the built-in groups mirror today\'s look and change nothing in Blender; See-through goes first while the mode is on', () => {
    const d = defaultGroups();
    expect(d.map((g) => [g.name, g.match.kind === 'rule' ? g.match.text : ''])).toEqual([['Focus', 'view.focus = true'], ['Occluders', 'view.occluded = true'], ['Context', 'view.context = true'], ['Hidden', 'view.hidden = true']]);
    expect(d.every((g) => g.enabled && Object.keys(g.settings).length === 0)).toBe(true);
    expect(effectiveGroups(d, false)).toEqual(d);
    const on = effectiveGroups(d, true);
    expect(on.map((g) => g.name)).toEqual(['See-through', 'Focus', 'Occluders', 'Context', 'Hidden']);
    expect(on[0]!.match).toEqual({ kind: 'rule', text: 'view.seeThrough = true' });
    // an edited list is the person's own: no group is added behind their back, unless they never mention the mode
    const mine = [rule('Walls', 'ifcClass = IfcWall*')];
    expect(effectiveGroups(mine, true)).toEqual(mine);
    const own = [rule('Ghosts', 'view.seeThrough = true'), ...d];
    expect(effectiveGroups(own, true)).toEqual(own);
  });

  it('collection names: XRAY_<name> by default, never the script\'s own role collections, unique', () => {
    const g = [rule('Focus', 'focus'), rule('Context', 'context'), rule('Walls', 'x', { collection: 'My walls' }), rule('Walls', 'y', { collection: 'my walls' }), rule('A', 'a')];
    expect(collectionNames(g)).toEqual(['XRAY_Focus group', 'XRAY_Context group', 'My walls', 'my walls 2', 'XRAY_A']);
  });

  it('prints and reads the whole list as text', () => {
    const groups: BlenderGroup[] = [
      rule('Occluders', 'view.occluded = true', { opacity: 0.2, desaturate: 0.8, colour: '#aabbcc', emissionStrength: 2, emissionColour: '#ff8800', roughness: 0.4, metallic: 0.1, wireframe: true, castShadows: false, holdout: true, visibleInRender: true, visibleInViewport: false, showInFront: true, collection: 'XRAY occ', passIndex: 3 }),
      { name: 'Picked', match: { kind: 'list', ids: ['AAA', 'BBB'] }, settings: {}, enabled: false },
      { name: 'My set', match: { kind: 'set', name: 'Big pipes' }, settings: { opacity: 1 }, enabled: true },
      { name: 'Now', match: { kind: 'selection' }, settings: {}, enabled: true },
    ];
    const text = printGroups(groups);
    expect(text.split('\n')).toHaveLength(4);
    expect(text).toContain('Occluders: view.occluded = true -> colour #aabbcc, opacity 0.2');
    expect(text).toContain('[off] Picked: list AAA, BBB');
    const back = parseGroupsText(text);
    expect(back.problems).toEqual([]);
    expect(back.groups).toEqual(groups.map((g) => (g.match.kind === 'rule' ? { ...g, match: { kind: 'rule', text: 'view.occluded = true' } } : g)));
    expect(printGroups(back.groups)).toBe(text);
    expect(parseGroupsText('# nothing\n\n').groups).toEqual([]);
    expect(parseGroupsText('A: focus -> opacity 0.5; B: hidden').groups.map((g) => g.name)).toEqual(['A', 'B']); // `;` ends a group too (one line in a script)
  });

  it('reports a bad line with its number and a plain message', () => {
    const r = parseGroupsText('Good: focus\nno colon here\nBad: focus -> opacity 3, shiny yes\n[off] Odd: set');
    expect(r.groups.map((g) => g.name)).toEqual(['Good', 'Bad', 'Odd']);
    expect(r.problems.map((p) => p.line)).toEqual([2, 3, 3, 4].filter((l) => r.problems.some((p) => p.line === l)));
    expect(r.problems.find((p) => p.line === 2)!.message).toMatch(/Name: rule/);
    expect(r.problems.some((p) => p.line === 3 && /opacity/.test(p.message))).toBe(true);
    expect(r.problems.some((p) => p.line === 3 && /shiny/.test(p.message))).toBe(true);
  });

  it('readGroups takes a list, JSON text or the text form', () => {
    const list = [rule('A', 'view.focus = true', { opacity: 0.5 })];
    expect(readGroups(list).groups).toEqual(list);
    expect(readGroups(JSON.stringify(list)).groups).toEqual(list);
    expect(readGroups('A: focus -> opacity 0.5').groups).toEqual(list); // the old bare name is read and written namespaced
    expect(readGroups('[not json').problems.length).toBeGreaterThan(0);
    expect(readGroups({ nope: 1 }).problems.length).toBeGreaterThan(0);
    expect(readGroups([{ name: 'S', match: 'focus = true' }]).groups[0]!.match).toEqual({ kind: 'rule', text: 'view.focus = true' });
  });
});

describe('the stored form', () => {
  it('validates each key with its path', () => {
    const bad: Array<[unknown, RegExp]> = [
      [[{ name: '', match: 'x' }], /needs a name/],
      [[{ name: 'a', match: 5 }], /rule text or a map/],
      [[{ name: 'a', match: { kind: 'list', ids: [1] } }], /list of GlobalIds/],
      [[{ name: 'a', match: { kind: 'sky' } }], /rule, list, set or selection/],
      [[{ name: 'a', match: 'x', settings: { opacity: 2 } }], /from 0 to 1/],
      [[{ name: 'a', match: 'x', settings: { colour: 'red' } }], /#aabbcc/],
      [[{ name: 'a', match: 'x', settings: { passIndex: 1.5 } }], /whole number/],
      [[{ name: 'a', match: 'x', settings: { wireframe: 'yes' } }], /true or false/],
      [[{ name: 'a', match: 'x', settings: { glow: 1 } }], /unknown setting/],
      [[{ name: 'a', match: 'x', enabled: 3 }], /true or false/],
      [[{ name: 'a', match: 'x', who: 'me' }], /unknown key/],
      ['text', /list of groups/],
    ];
    for (const [v, re] of bad) {
      const r = cleanGroups(v);
      expect(r.problems.length, JSON.stringify(v)).toBeGreaterThan(0);
      expect(r.problems.map((p) => p.message).join(' | '), JSON.stringify(v)).toMatch(re);
    }
    expect(cleanGroups(Array.from({ length: 41 }, (_, i) => ({ name: `g${i}`, match: 'focus' }))).problems[0]!.message).toMatch(/at most 40/);
  });

  it('saves, round-trips and refuses a bad list without changing the saved one', () => {
    expect(savedGroups()).toEqual(defaultGroups());
    expect(saveGroups([rule('Mine', 'view.focus = true', { opacity: 0.4 })])).toEqual([]);
    expect(savedGroups()).toEqual([rule('Mine', 'view.focus = true', { opacity: 0.4 })]);
    expect(saveGroups([{ name: 'x', match: 'focus', settings: { opacity: 9 } }]).length).toBe(1);
    expect(savedGroups().map((g) => g.name)).toEqual(['Mine']);
  });

  it('is the setting export.blender.groups (project scope), checked on write', () => {
    const def = settingsRegistry.get('export.blender.groups')!;
    expect(def.kind).toBe('json');
    expect(def.scope).toBe('project');
    expect(def.default).toEqual(defaultGroups());
    const b = def.backend as { kind: string; get(a: null): unknown; set(a: null, v: unknown): string | void };
    expect(b.kind).toBe('live');
    expect(b.set(null, [rule('FromSetting', 'hidden')])).toBeUndefined();
    expect((b.get(null) as BlenderGroup[]).map((g) => g.name)).toEqual(['FromSetting']);
    expect(b.set(null, [{ name: 'x', match: 'focus', settings: { opacity: 7 } }])).toMatch(/opacity.*from 0 to 1/);
    expect((b.get(null) as BlenderGroup[]).map((g) => g.name)).toEqual(['FromSetting']);
  });
});

// ---------------------------------------------------------------- the script

function el(id: number, cls: string, box: [number, number, number, number, number, number], color: [number, number, number, number], extra: Partial<ElementRecord> = {}): ElementRecord {
  return { id, globalId: `${String(id).padStart(4, '0')}abcdefghijklmnopqr`, ifcClass: cls, storey: 0, color, bounds: box, material: '', name: `n${id}`, ...extra };
}
const elements = [
  el(0, 'IfcWall', [-10, 0, -10, -9.8, 3, 10], [0.9, 0.9, 0.85, 1], { props: { 'Pset_WallCommon.IsExternal': true } }),
  el(1, 'IfcWall', [-5, 0, -5, -4.8, 3, 5], [0.9, 0.9, 0.85, 1], { props: { 'Pset_WallCommon.IsExternal': false } }),
  el(2, 'IfcPipeSegment', [0, 1, 0, 4, 1.2, 0.2], [0.88, 0.62, 0.2, 1]),
  el(3, 'IfcPump', [5, 0, 0, 6, 1, 1], [0.1, 0.4, 0.85, 1]),
];
const scene = { schema: 'xray-model/1', units: 'm', originShift: [10, 20, 30], storeys: [{ id: 0, name: 'Ground', elevation: 0 }], elements, relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])) } as unknown as SceneModel;
const gid = (i: number): string => elements[i]!.globalId;
const DATE = new Date('2026-12-06T10:00:00Z');
const gen = (request: Record<string, unknown>) => buildBlenderExport({ scene, request: { preset: 'coordination', ...request }, now: DATE, modelName: 't.ifc' });

/** GROUPS and STYLE as Python reads them. */
function pyData(text: string): { GROUPS: any[]; STYLE: any } {
  const file = join(dir, `s${Math.random().toString(36).slice(2)}.py`);
  writeFileSync(file, text);
  const code = ['import ast, json, sys', 'tree = ast.parse(open(sys.argv[1]).read())', 'out = {}',
    'for n in tree.body:', '    if isinstance(n, ast.Assign) and n.targets[0].id in ("STYLE", "GROUPS"):', '        out[n.targets[0].id] = ast.literal_eval(n.value)', 'print(json.dumps(out))'].join('\n');
  const r = spawnSync('python3', ['-I', '-c', code, file], { encoding: 'utf8' });
  expect(r.status, r.stderr).toBe(0);
  return JSON.parse(r.stdout);
}

describe('the GROUPS section of the script', () => {
  it('carries the groups as an editable list: why, settings, collection, and the GlobalIds each takes', () => {
    const r = gen({ groups: [rule('Ext walls', 'Pset_WallCommon.IsExternal = true', { opacity: 0.25, desaturate: 0.5, colour: '#336699', emissionStrength: 1.5, passIndex: 2, wireframe: true }), rule('Walls', 'ifcClass = IfcWall*', { castShadows: false })] });
    const { GROUPS } = pyData(r.text);
    expect(GROUPS).toHaveLength(2);
    expect(GROUPS[0]).toEqual({
      name: 'Ext walls', match: 'ifc.Pset_WallCommon.IsExternal = true', enabled: true, collection: 'XRAY_Ext walls',
      settings: { colour: '#336699', opacity: 0.25, desaturate: 0.5, emission_strength: 1.5, wireframe: true, pass_index: 2 }, ids: [gid(0)],
    });
    expect(GROUPS[1]!.ids).toEqual([gid(1)]); // the first group took element 0
    expect(GROUPS[1]!.settings).toEqual({ cast_shadows: false });
    expect(r.counts.groups).toEqual([{ name: 'Ext walls', taken: 1, matched: 1, enabled: true }, { name: 'Walls', taken: 1, matched: 2, enabled: true }]);
    expect(r.text).toMatch(/^# ---- SETTINGS GROUPS: edit and run again/m);
    expect(r.text).toContain('XRAY_GROUP_<name>');
    expect(r.mapped.join(' ')).toMatch(/settings groups: 2 groups \(Ext walls 1, Walls 1\)/);
    expect(r.groupResults).toHaveLength(2);
  });

  it('with no groups given uses the saved list (the built-in one first), and an empty list writes none', () => {
    const r = gen({});
    const { GROUPS } = pyData(r.text);
    expect(GROUPS.map((g) => g.name)).toEqual(['Focus', 'Occluders', 'Context', 'Hidden']);
    expect(GROUPS[0]!.match).toBe('view.focus = true');
    expect(GROUPS[0]!.ids).toEqual([gid(2)]); // coordination: the pipes are the focus (by class, no viewer)
    expect(GROUPS.map((g) => g.collection)).toEqual(['XRAY_Focus group', 'XRAY_Occluders', 'XRAY_Context group', 'XRAY_Hidden']);
    saveGroups([rule('Saved', 'ifcClass = IfcPump')]);
    expect(pyData(gen({}).text).GROUPS.map((g) => g.name)).toEqual(['Saved']);
    const none = gen({ groups: [] });
    expect(pyData(none.text).GROUPS).toEqual([]);
    expect(none.text).toMatch(/^GROUPS = \[\]$/m);
    expect(none.counts.groups).toEqual([]);
  });

  it('is stable: the same request gives the same text, and a disabled group takes nothing', () => {
    const groups = [rule('A', 'focus'), rule('B', 'ifcClass = IfcWall*', { opacity: 0.5 }, false)];
    expect(gen({ groups }).text).toBe(gen({ groups }).text);
    const g = pyData(gen({ groups }).text).GROUPS;
    expect(g[1]).toMatchObject({ enabled: false, ids: [] });
  });

  it('refuses a bad list with a plain message, and a rule that does not parse is carried with no elements', () => {
    expect(() => gen({ groups: [{ name: 'x', match: { kind: 'list', ids: [3] } }] })).toThrow(/groups: .*list of GlobalIds/);
    const r = gen({ groups: [rule('Broken', 'focus = maybe')] });
    expect(pyData(r.text).GROUPS[0]).toMatchObject({ enabled: false, ids: [] });
    expect(r.groupResults[0]!.error?.message).toMatch(/true or false/);
  });

  it('writes no person: only the names given for the groups and the GlobalIds', () => {
    const r = gen({ groups: [rule('Walls', 'ifcClass = IfcWall*')] });
    const section = r.text.slice(r.text.indexOf('GROUPS = ['), r.text.indexOf('RENDER_OUTPUT'));
    expect(section).not.toMatch(/@|author|reviewer|email/i);
  });

  it('the generated script is valid Python and the runtime has the group functions', () => {
    const r = gen({ groups: [rule('A', 'focus', { opacity: 0.3 })] });
    const file = join(dir, 'compiled.py');
    writeFileSync(file, r.text);
    const c = spawnSync('python3', ['-I', '-m', 'py_compile', file], { encoding: 'utf8' });
    expect(c.status, c.stderr).toBe(0);
    expect(r.text).toContain('def apply_groups(scene, items):');
    expect(r.text).toContain('def group_node_group(name, st):');
  });
});

describe('the See-through look', () => {
  const on = { ...SEE_THROUGH_DEFAULTS, enabled: true };
  it('is named and labelled, with x-ray on or off', () => {
    const d = defaultStyleDoc();
    expect(lookOf(d)).toBe('ghost');
    d.seeThrough = { ...on };
    expect(lookOf(d)).toBe('seethrough');
    expect(LOOK_LABEL.seethrough).toBe('See-through');
    d.xray = false;
    expect(lookOf(d)).toBe('seethrough');
    d.seeThrough.enabled = false;
    expect(lookOf(d)).toBe('solid');
  });

  it('a headless export with the mode on ghosts the outer walls with the mode\'s opacity, no extra desaturation in the shader, and a See-through group in front', () => {
    const preset = { id: 'st', name: 'St', base: 'defaults', builtIn: false, params: { schema: 'xray-params/1', seeThrough: { enabled: true, target: 'outer-walls', opacity: 0.3, desaturate: 0.6 } } };
    const r = buildBlenderExport({ scene, request: { preset: 'st' }, now: DATE, modelName: 't.ifc', app: { services: { get: (n: string) => (n === 'presets' ? { list: () => [{ id: 'st' }], get: () => preset } : undefined) } } as never });
    expect(r.look).toBe('seethrough');
    const { STYLE, GROUPS } = pyData(r.text);
    expect(STYLE.look).toBe('seethrough');
    expect(STYLE.roles.context.shader).toBe('ghost');
    expect(STYLE.roles.context.desaturate).toBe(0);
    expect(STYLE.occluders).toBe('exported');
    expect(GROUPS[0]).toMatchObject({ name: 'See-through', match: 'view.seeThrough = true', ids: [gid(0)] });
    expect(r.mapped.join(' ')).toMatch(/see-through: 1 element ghosted/);
    const lk = /"a": 0.3,/.test(r.text);
    expect(lk).toBe(true);
  });
});

describe('the operator: groups and groupsFile', () => {
  registerBuiltinOps(opRegistry);
  const ctx = (written: Map<string, string>, files: Record<string, string> = {}): OpContext => ({
    host: 'cli', via: 'cli',
    model: { modelSetId: 'm', scene, files: [{ name: 'test.ifc', sha256: 'x' }], query: () => [] },
    selection: { get: () => [], set: () => undefined },
    issues: null, partitions: null, services: createServices(),
    io: {
      read: async (f: { $file: string }) => { const t = files[f.$file]; if (t === undefined) throw new Error(`no file ${f.$file}`); return { bytes: new TextEncoder().encode(t), name: f.$file }; },
      write: async (n: string, d: string | Uint8Array) => { written.set(n, typeof d === 'string' ? d : new TextDecoder().decode(d)); },
    },
    viewer: null, signal: new AbortController().signal, progress: () => undefined,
  } as unknown as OpContext);

  it('takes a JSON list, the text form, or a file', async () => {
    const w = new Map<string, string>();
    const a = await opRegistry.run('view.exportBlender', { groups: [{ name: 'Pumps', match: 'ifcClass = IfcPump', settings: { opacity: 0.5 } }] } as never, ctx(w), { confirmed: true });
    expect(a.ok).toBe(true);
    expect(pyData([...w.values()][0]!).GROUPS).toEqual([expect.objectContaining({ name: 'Pumps', ids: [gid(3)], settings: { opacity: 0.5 } })]);
    w.clear();
    const b = await opRegistry.run('view.exportBlender', { groups: 'Pipes: ifcClass = IfcPipe* -> colour #ff0000, passIndex 4' } as never, ctx(w), { confirmed: true });
    expect(b.ok).toBe(true);
    expect(pyData([...w.values()][0]!).GROUPS[0]).toMatchObject({ name: 'Pipes', ids: [gid(2)], settings: { colour: '#ff0000', pass_index: 4 } });
    w.clear();
    const c = await opRegistry.run('view.exportBlender', { groupsFile: { $file: 'g.txt' } } as never, ctx(w, { 'g.txt': 'Walls: ifcClass = IfcWall*\n' }), { confirmed: true });
    expect(c.ok).toBe(true);
    expect(pyData([...w.values()][0]!).GROUPS[0]).toMatchObject({ name: 'Walls', ids: [gid(0), gid(1)] });
    if (c.ok) expect((c.value as { groups: unknown[] }).groups).toEqual([{ name: 'Walls', taken: 2, matched: 2, enabled: true }]);
  });

  it('says what is wrong with a bad list or a missing file, and writes nothing', async () => {
    const w = new Map<string, string>();
    const a = await opRegistry.run('view.exportBlender', { groups: 'no colon' } as never, ctx(w), { confirmed: true });
    expect(a.ok).toBe(false);
    if (!a.ok) expect(a.error.message).toMatch(/Name: rule/);
    const b = await opRegistry.run('view.exportBlender', { groupsFile: { $file: 'nope.txt' } } as never, ctx(w), { confirmed: true });
    expect(b.ok).toBe(false);
    if (!b.ok) expect(b.error.message).toMatch(/groupsFile/);
    expect(w.size).toBe(0);
  });

  it('is called from a script: export view.exportBlender(groups = "...") with the text form', async () => {
    const w = new Map<string, string>();
    const r = await runTaskHeadless('script task\nexport view.exportBlender(preset = "coordination", groups = "Pipes: ifcClass = IfcPipe* -> opacity 0.4; Rest: normal = true")\n', { ctx: ctx(w), ops: opRegistry });
    expect(r.ok, JSON.stringify(r)).toBe(true);
    const g = pyData([...w.values()][0]!).GROUPS;
    expect(g.map((x) => x.name)).toEqual(['Pipes', 'Rest']);
    expect(g[0]).toMatchObject({ ids: [gid(2)], settings: { opacity: 0.4 } });
  });
});
