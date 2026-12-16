// Step B of docs/design/script-objects-checks.md: objects you can name and ask (element, storey, type, set, system, view, issue, file, model),
// their facts, the relations of an element (host, fillers, openings, parent, parts, connected, systems), lists of objects, and objects in the
// places that take elements. A small model with a wall, doors, a window, pipes in a system, an aggregate, two storeys and two files.
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { compileScript } from '../src/anim/script/compiler';
import type { CompileOptions } from '../src/anim/script/compiler';
import { objectSourceOf } from '../src/anim/script/objects';
import { parseScript } from '../src/anim/script/parser';
import { runTask } from '../src/anim/script/task';
import type { TaskIo, TaskResult } from '../src/anim/script/task';
import { UNKNOWN, isObj, jsonOfVal, mkObj, paramOfVal, sameVal, showVal, typeName, writeVal } from '../src/anim/script/values';
import type { ElementRef } from '../src/anim/score';
import type { IssueRef, IssueSource } from '../src/issues/walkMath';
import { readProps } from '../src/fullprops/read';
import { FullPropIndex } from '../src/fullprops/store';
import { runQuery } from '../src/query';
import { modelTable, resetModelTable, setModelFullProps } from '../src/query/table';
import type { ElementRecord, SceneModel } from '../src/types';
import { fxIfc } from './ifcsave-helpers';

const GIDS = { wall: 'W000000000000000000001', door1: 'D000000000000000000001', door2: 'D000000000000000000002', win: 'N000000000000000000001', slab: 'S000000000000000000001', pipe1: 'P000000000000000000001', pipe2: 'P000000000000000000002', stair: 'T000000000000000000001', flight: 'F000000000000000000001', wall2: 'W000000000000000000002', door3: 'D000000000000000000003' };

function model(): SceneModel {
  const mk = (id: number, globalId: string, ifcClass: string, name: string | undefined, storey: number | null, bounds: ElementRecord['bounds'], file: string, props?: Record<string, string | number | boolean>): ElementRecord => ({
    id, globalId, ifcClass, ...(name !== undefined ? { name } : {}), storey, color: [1, 1, 1, 1], bounds, file, ...(props ? { props } : {}),
  });
  const elements: ElementRecord[] = [
    mk(0, GIDS.wall, 'IfcWall', 'Wall A', 0, [0, 0, 0, 5, 3, 0.2], 'arch.ifc', { 'Pset_WallCommon.FireRating': 'EI 60', 'Attr.ObjectType': 'Brick 200' }),
    mk(1, GIDS.door1, 'IfcDoor', 'Door 1', 0, [1, 0, 0, 1.9, 2.1, 0.2], 'arch.ifc', { 'Pset_DoorCommon.FireRating': 'EI 30', 'Attr.ObjectType': 'Single' }),
    mk(2, GIDS.door2, 'IfcDoor', 'Door 2', 0, [3, 0, 0, 3.9, 2.1, 0.2], 'arch.ifc', { 'Attr.ObjectType': 'Single' }),
    mk(3, GIDS.win, 'IfcWindow', undefined, 0, [4, 1, 0, 4.5, 2, 0.2], 'arch.ifc'),
    mk(4, GIDS.slab, 'IfcSlab', 'Slab 2', 1, [0, 3, 0, 5, 3.3, 5], 'arch.ifc'),
    mk(5, GIDS.pipe1, 'IfcPipeSegment', 'Pipe 1', 1, [0, 3.1, 0, 1, 3.2, 0.1], 'mep.ifc'),
    mk(6, GIDS.pipe2, 'IfcPipeSegment', 'Pipe 2', 1, [1, 3.1, 0, 2, 3.2, 0.1], 'mep.ifc'),
    mk(7, GIDS.stair, 'IfcStair', 'Stair', 0, [6, 0, 0, 7, 3, 1], 'arch.ifc'),
    mk(8, GIDS.flight, 'IfcStairFlight', 'Flight', 0, [6, 0, 0, 7, 1.5, 1], 'arch.ifc'),
    mk(9, GIDS.wall2, 'IfcWall', 'Wall B', 1, [0, 3, 6, 5, 6, 6.2], 'arch.ifc'),
    mk(10, GIDS.door3, 'IfcDoor', 'Door 3', 1, [8, 3, 0, 9, 5, 0.2], 'arch.ifc', { 'Attr.ObjectType': 'Double' }),
  ];
  return {
    schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Level 1', elevation: 0 }, { id: 1, name: 'Level 2', elevation: 3.2 }], elements,
    relations: {
      voids: [[0, 501], [0, 502], [0, 503]], fills: [[501, 1], [502, 2], [503, 3]], hosts: [[1, 0], [2, 0], [3, 0]], parts: [[8, 7]], ports: [[5, 6]],
      systems: [{ name: 'Heating', elements: [5, 6] }, { name: 'Cooling', elements: [6] }],
    },
    byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])),
  };
}

const ISSUES: IssueRef[] = [
  { guid: 'iss-0001', number: 12, title: 'Crack in wall', type: 'Defect', status: 'Open', priority: 'High', level: 'Level 1', elevation: 0, x: 1, y: 1, z: 1 },
  { guid: 'iss-0002', number: 13, title: 'Door sticks', type: 'Defect', status: 'Closed', priority: 'Low', level: 'Level 2', elevation: 3.2, x: 2, y: 2, z: 2 },
];
const issueSource: IssueSource = { list: () => ISSUES, elements: (g) => (g === 'iss-0001' ? [GIDS.wall, GIDS.door1] : []), field: (g, c) => (g === 'iss-0001' && c === 'Field.Specialty' ? 'Fire' : null) };

interface Setup {
  m: SceneModel;
  opts: CompileOptions;
}
function setup(over: Partial<CompileOptions> = {}, noObjects = false): Setup {
  const m = model();
  resetModelTable(m);
  const table = modelTable(m);
  const gids = (ids: Iterable<number>): string[] => [...ids].map((i) => m.elements[i]!.globalId);
  const SETS: Record<string, string[]> = { 'Fire doors': [GIDS.door1, GIDS.door2], Pipes: [GIDS.pipe1, GIDS.pipe2] };
  const resolve = (ref: ElementRef): string[] | null => {
    if ('globalIds' in ref) return ref.globalIds.filter((g) => m.byGlobalId.has(g));
    if ('all' in ref) return m.elements.map((e) => e.globalId);
    if ('query' in ref) {
      const r = runQuery(m, ref.query);
      return r.error ? null : gids(r.ids);
    }
    if ('set' in ref) return SETS[ref.set] ?? [];
    if ('allExcept' in ref) {
      const inner = new Set(resolve(ref.allExcept) ?? []);
      return m.elements.map((e) => e.globalId).filter((g) => !inner.has(g));
    }
    return null;
  };
  const elementField = (gid: string, field: string): string | number | boolean | null => {
    const id = m.byGlobalId.get(gid);
    const rec = id === undefined ? undefined : m.elements[id];
    if (!rec) return null;
    if (field === 'type') {
      const v = rec.props?.['Attr.PredefinedType'] ?? rec.props?.['Attr.ObjectType'];
      return v === undefined ? null : String(v);
    }
    const acc = table.accessor(field);
    return acc ? acc(id!) : null;
  };
  const opts: CompileOptions = {
    resolve,
    elementField,
    propertyUnknown: (g, f) => !table.propertyKnown(m.byGlobalId.get(g)!, f),
    setNames: () => Object.keys(SETS),
    views: ['Entrance', 'Plant room'],
    issues: issueSource,
    ...(noObjects
      ? {}
      : {
          objects: objectSourceOf(m, {
            modelName: 'Test building',
            files: [{ name: 'arch.ifc', schema: 'IFC4' }, { name: 'mep.ifc', schema: 'IFC2X3' }],
            table,
            viewHides: (n) => (n === 'Entrance' ? { mode: 'hide', ids: [GIDS.slab, GIDS.wall2] } : n === 'Plant room' ? { mode: 'show', ids: [GIDS.pipe1, GIDS.pipe2] } : null),
          }),
        }),
    ...over,
  };
  return { m, opts };
}

function io(): TaskIo {
  const ctl = new AbortController();
  let clock = 0;
  return { async runOp() { return { ok: true, value: {} }; }, say: () => undefined, sleep: async (ms) => { clock += ms; }, now: () => clock, signal: ctl.signal };
}
const run = (text: string, o: CompileOptions): Promise<TaskResult> => runTask(`script task\n${text}`, o, io());
/** The log lines of a task; compile errors fail the test with the text. */
async function logs(text: string, o: CompileOptions = setup().opts): Promise<string[]> {
  const r = await run(text, o);
  expect(r.diagnostics.filter((d) => d.severity === 'error').map((d) => `${d.code ?? ''} line ${d.line}: ${d.message}`), text).toEqual([]);
  return r.log;
}
/** The first error of a task text. */
async function problem(text: string, o: CompileOptions = setup().opts): Promise<{ code: string; message: string; hint: string }> {
  const r = await run(text, o);
  const d = r.diagnostics.find((x) => x.severity === 'error');
  expect(d, text).toBeDefined();
  return { code: d!.code ?? '', message: d!.message, hint: d!.hint ?? '' };
}
const E = (id: string): string => `element "${id}"`;
const ONE = (gid: string): string => `repeat for each element in elements "${gid}"\n`;

describe('naming objects', () => {
  it('every kind can be named, and gives its text', async () => {
    const out = await logs([
      `log ${E(GIDS.door1)}`,
      `log ${E(GIDS.win)}`, // no name: the GlobalId
      'log storey "Level 2"',
      'log set "Fire doors"',
      'log system "Heating"',
      'log view "Entrance"',
      'log issue 12',
      'log file "mep.ifc"',
      'log the model',
    ].join('\n'));
    expect(out).toEqual(['Door 1', GIDS.win, 'Level 2', 'Fire doors', 'Heating', 'Entrance', 'Crack in wall', 'mep.ifc', 'Test building']);
  });

  it('a name is found without regard to case, and gives the real name', async () => {
    expect(await logs('log storey "level 2" & "|" & set "FIRE DOORS" & "|" & system "heating" & "|" & file "ARCH.IFC"')).toEqual(['Level 2|Fire doors|Heating|arch.ifc']);
  });

  it('the name may be a value: a name, a join, the text of another object', async () => {
    const out = await logs(['put "Level " & 2 into n', 'log storey (n)', 'put storey "Level 1" into s', 'log storey (s)', 'put 12 into k', 'log issue (k)'].join('\n'));
    expect(out).toEqual(['Level 2', 'Level 1', 'Crack in wall']);
  });

  it('issues are named by pin number, #number or guid', async () => {
    expect(await logs('log issue 13 & "|" & issue "#12" & "|" & issue "iss-0002"')).toEqual(['Door sticks|Crack in wall|Door sticks']);
  });

  it('an unknown name is a check-time error with the names that exist', async () => {
    const storey = await problem('log storey "Level 9"');
    expect(storey.code).toBe('object.unknown');
    expect(storey.message).toBe('There is no storey named "Level 9".');
    expect(storey.hint).toContain('"Level 1"');
    expect((await problem('log storey "Levl 2"')).hint).toContain('Did you mean');
    expect((await problem('log storey "Levl 2"')).hint).toContain('Level 2');
    expect((await problem('log set "Fire dors"')).hint).toContain('Did you mean `Fire doors`?');
    expect((await problem('log view "Entrnce"')).hint).toContain('Did you mean `Entrance`?');
    expect((await problem('log system "Gas"')).message).toBe('There is no system named "Gas".');
    expect((await problem('log file "x.ifc"')).code).toBe('object.unknown');
    expect((await problem('log issue 99')).message).toBe('There is no issue with the pin number 99.');
    expect((await problem('log element "nope"')).message).toBe('There is no element with the GlobalId "nope".');
  });

  it('a film checks the names too', () => {
    const { opts } = setup();
    const r = compileScript('caption storey "Level 9"', opts);
    expect(r.errors.map((e) => e.code)).toContain('object.unknown');
  });

  it('without a model the objects say so', async () => {
    const p = await problem('log storey "Level 2"', { ...setup().opts, objects: null });
    expect(p.code).toBe('object.needs-model');
    expect(p.hint).toContain('Open a model');
  });

  it('the object words are still ordinary names where no name follows', async () => {
    expect(await logs('put 3 into system\nput 4 into view\nlog system & "," & view')).toEqual(['3,4']);
  });
});

describe('text form and equality', () => {
  it('an object used as text gives its text; an element without a name its GlobalId', async () => {
    const out = await logs([
      ONE(GIDS.door1) + '  log "On " & the storey of it & " in " & the type of it',
      'end repeat',
      ONE(GIDS.win) + '  log the host of it',
      'end repeat',
    ].join('\n'));
    expect(out).toEqual(['On Level 1 in Single', 'Wall A']);
  });

  it('=, is and <> between an object and text compare the text (old scripts keep working)', async () => {
    const out = await logs([
      ONE(GIDS.door1),
      '  if the storey of it = "Level 1" then log "eq"',
      '  if the storey of it is "level 1" then log "is"',
      '  if the storey of it <> "Level 2" then log "ne"',
      '  if the storey of it is not "Level 1" then log "bad"',
      '  if the host of it = "Wall A" then log "host text"',
      '  if the type of it = "Single" then log "type text"',
      '  if the storey of it contains "evel" then log "contains"',
      '  if the storey of it is one of "Level 2", "level 1" then log "one of"',
      '  if the storey of it begins with "Lev" then log "begins"',
      'end repeat',
    ].join('\n'));
    expect(out).toEqual(['eq', 'is', 'ne', 'host text', 'type text', 'contains', 'one of', 'begins']);
  });

  it('between two objects = compares identity', async () => {
    const out = await logs([
      `put ${E(GIDS.door1)} into a`,
      `put ${E(GIDS.door1)} into b`,
      `put ${E(GIDS.door2)} into c`,
      'if a = b then log "same"',
      'if a = c then log "wrong"',
      'if a <> c then log "different"',
      'if the storey of a = the storey of c then log "same storey"',
      'if storey "Level 1" = storey "Level 2" then log "wrong storey"',
      'if the host of a = the host of c then log "same host"',
      // two objects of different kinds with the same text are not the same object
      'if set "Pipes" = system "Heating" then log "wrong kinds"',
    ].join('\n'));
    expect(out).toEqual(['same', 'different', 'same storey', 'same host']);
  });

  it('where storey = the storey of it still means the text', async () => {
    const out = await logs([
      ONE(GIDS.door3),
      '  log the count of (where storey = the storey of it and class = IfcDoor)',
      '  put the storey of it into s',
      '  log the count of (where storey = s and class = IfcWall)',
      '  log the count of class IfcDoor',
      'end repeat',
    ].join('\n'));
    expect(out).toEqual(['1', '1', '3']);
  });

  it('is empty: an object is not empty, a missing one-valued relation is', async () => {
    const out = await logs([
      ONE(GIDS.door1),
      '  if the host of it is empty then log "no host"',
      '  if the host of it is not empty then log "has host"',
      '  if the storey of it is not empty then log "has storey"',
      'end repeat',
      ONE(GIDS.door3),
      '  if the host of it is empty then log "no host"',
      '  if the parent of it is empty then log "no parent"',
      '  if the host of it = "" then log "equals empty"',
      'end repeat',
    ].join('\n'));
    expect(out).toEqual(['has host', 'has storey', 'no host', 'no parent', 'equals empty']);
  });

  it('is a number reads the text; arithmetic on an object is an error that names the kind', async () => {
    const p = await problem('put storey "Level 1" + 1 into x');
    expect(p.message).toBe('This is a storey, not a number.');
    expect(await logs('if storey "Level 1" is a number then log "n"\nif storey "Level 1" is not a number then log "not n"')).toEqual(['not n']);
  });

  it('text functions take the text of an object', async () => {
    expect(await logs('log upper(storey "Level 2") & "|" & length(system "Heating") & "|" & item 1 of storey "Level 2"')).toEqual(['LEVEL 2|7|Level 2']);
  });

  it('the value helpers', () => {
    const o = mkObj('storey', 'Level 2');
    expect(showVal(o)).toBe('Level 2');
    expect(typeName(o)).toBe('a storey');
    expect(typeName(mkObj('element', 'g', 'n'))).toBe('an element');
    expect(typeName(mkObj('model', '', 'M'))).toBe('the model');
    expect(writeVal(o)).toBe('storey "Level 2"');
    expect(sameVal(o, 'LEVEL 2')).toBe(true);
    expect(sameVal(o, mkObj('storey', 'Level 2'))).toBe(true);
    expect(sameVal(o, mkObj('set', 'Level 2'))).toBe(false);
    expect(sameVal(UNKNOWN, o)).toBe(false);
    expect(isObj(o)).toBe(true);
    expect(isObj(UNKNOWN)).toBe(false);
    expect(isObj(new Map())).toBe(false);
    expect(isObj([])).toBe(false);
  });
});

describe('facts', () => {
  it('element', async () => {
    const out = await logs([
      ONE(GIDS.door1),
      '  log the name of it & "|" & the class of it & "|" & the globalid of it & "|" & the storey of it & "|" & the type of it',
      '  log the file of it & "|" & the height of it & "|" & the width of it & "|" & the depth of it & "|" & round(the volume of it, 3)',
      '  log property "Pset_DoorCommon.FireRating" of it',
      'end repeat',
    ].join('\n'));
    expect(out).toEqual([`Door 1|IfcDoor|${GIDS.door1}|Level 1|Single`, 'arch.ifc|2.1|0.9|0.2|0.378', 'EI 30']);
  });

  it('width is the larger of the two horizontal sizes, depth the smaller', async () => {
    // the wall is 5 m along x and 0.2 m along z: its width is 5, its depth 0.2; the second wall is 0.2 along x? no: 5 x 6.2... (z size 0.2)
    const out = await logs(`log the width of ${E(GIDS.wall)} & " " & the depth of ${E(GIDS.wall)} & " " & the height of ${E(GIDS.wall)}\nlog the width of ${E(GIDS.stair)} & " " & the depth of ${E(GIDS.stair)}`);
    expect(out).toEqual(['5 0.2 3', '1 1']);
  });

  it('the facts of an element object, a name, and a GlobalId as text', async () => {
    const out = await logs([`put ${E(GIDS.door2)} into d`, 'log the name of d & "|" & the class of d & "|" & the storey of d', `log the name of "${GIDS.door1}"`, `log the host of "${GIDS.door1}"`].join('\n'));
    expect(out).toEqual(['Door 2|IfcDoor|Level 1', 'Door 1', 'Wall A']);
  });

  it('property "X" always reads a property, even when the name is a fact word', async () => {
    const out = await logs(`log property "Pset_DoorCommon.FireRating" of ${E(GIDS.door1)}\nlog "[" & property "height" of ${E(GIDS.door1)} & "]"`);
    expect(out).toEqual(['EI 30', '[]']);
  });

  it('storey', async () => {
    const out = await logs('log the name of storey "Level 2" & "|" & the elevation of storey "Level 2" & "|" & the count of the elements of storey "Level 2"');
    expect(out).toEqual(['Level 2|3.2|5']);
  });

  it('type: name, class, elements (the instances), property', async () => {
    const out = await logs([
      ONE(GIDS.door1),
      '  put the type of it into t',
      '  log the name of t & "|" & the class of t & "|" & the count of the elements of t',
      '  repeat for each e in the elements of t',
      '    log "  " & the name of e',
      '  end repeat',
      'end repeat',
    ].join('\n'));
    expect(out).toEqual(['Single|IfcDoor|2', '  Door 1', '  Door 2']);
  });

  it('type: a type with the same name in another class is another type', async () => {
    const { opts } = setup();
    const out = await logs(`put the type of ${E(GIDS.door3)} into t\nlog the count of the elements of t`, opts);
    expect(out).toEqual(['1']);
  });

  it('type property: from the full property index, the values of the type object; unknown without the index', async () => {
    const m: SceneModel = (() => {
      const mk = (id: number, g: string, x: number, props: Record<string, string | number | boolean>): ElementRecord => ({ id, globalId: g, expressId: x, ifcClass: 'IfcWall', name: `W${id}`, storey: 0, color: [1, 1, 1, 1], bounds: [id, 0, 0, id + 1, 1, 1], file: 'props-mm.ifc', props });
      const elements = [mk(0, '2O2Fr$t4X7Zf8NOew3FLOH', 100, { 'Attr.ObjectType': 'WT1' }), mk(1, '1111111111111111111111', 101, { 'Attr.ObjectType': 'WT1' }), mk(2, '2222222222222222222222', 102, { 'Attr.ObjectType': 'WT2' })];
      return { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'L0', elevation: 0 }], elements, relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])) };
    })();
    const optsOf = (): CompileOptions => {
      const table = modelTable(m);
      return { elementField: (g, f) => { const id = m.byGlobalId.get(g); const a = table.accessor(f === 'type' ? 'Attr.ObjectType' : f); return id === undefined || !a ? null : a(id); }, resolve: (r) => ('globalIds' in r ? r.globalIds : null), objects: objectSourceOf(m, { table }) };
    };
    const text = ['repeat for each element in elements "1111111111111111111111"', '  log property "Pset_WallCommon.FireRating" of it', '  put the type of it into t', '  log property "Pset_WallCommon.FireRating" of t', '  if property "Pset_WallCommon.FireRating" of t is unknown then log "unknown"', '  if property "Pset_WallCommon.FireRating" of t is empty then log "empty"', '  log "[" & property "Nothing.Here" of t & "]"', '  log the name of t', 'end repeat'].join('\n');
    // no index: the type's property is unknown (and reads as empty text)
    resetModelTable(m);
    expect(await logs(text, optsOf())).toEqual(['', '', 'unknown', '[]', 'WT1']);
    const idx = new FullPropIndex(readProps(new Uint8Array(readFileSync(fxIfc('props-mm.ifc'))), 'props-mm.ifc'), m.elements, ['props-mm.ifc']);
    setModelFullProps(m, idx);
    resetModelTable(m);
    modelTable(m);
    setModelFullProps(m, idx);
    // element 1 has no value of its own: its FireRating comes from the type, and so does the one of the type object
    expect(await logs(text, optsOf())).toEqual(['EI 90', 'EI 90', '[]', 'WT1']);
    setModelFullProps(m, null);
    resetModelTable(m);
  });

  it('set, system, view, file, model', async () => {
    const out = await logs([
      'log the name of set "Fire doors" & "|" & the count of the elements of set "Fire doors"',
      'log the name of system "Heating" & "|" & the count of the elements of system "Heating"',
      'log the name of view "Entrance" & "|" & the count of the elements of view "Entrance"',
      'log the name of file "mep.ifc" & "|" & the schema of file "mep.ifc" & "|" & the count of the elements of file "mep.ifc"',
      'log the name of the model & "|" & the count of the elements of the model',
    ].join('\n'));
    expect(out).toEqual(['Fire doors|2', 'Heating|2', 'Entrance|9', 'mep.ifc|IFC2X3|2', 'Test building|11']);
  });

  it('the elements of a view are the visible ones: hides and isolates', async () => {
    expect(await logs('log the count of the elements of view "Entrance"\nlog the count of the elements of view "Plant room"')).toEqual(['9', '2']);
  });

  it('issue: title, status, priority, number, custom property, elements', async () => {
    const out = await logs([
      'put issue 12 into i',
      'log the title of i & "|" & the name of i & "|" & the status of i & "|" & the priority of i & "|" & the number of i & "|" & the level of i',
      'log property "Field.Specialty" of i',
      'log the count of the elements of i',
      'log the name of the item 1 of the elements of i',
    ].join('\n').replace('the name of the item 1 of the elements of i', 'the name of item 1 of the elements of i'));
    expect(out).toEqual(['Crack in wall|Crack in wall|Open|High|12|Level 1', 'Fire', '2', 'Wall A']);
  });

  it('facts that already exist inside repeat for each issue keep working', async () => {
    const out = await logs(['repeat for each issue in issues', '  log the title of it & " " & the status of it & " " & the number of it', 'end repeat'].join('\n'));
    expect(out).toEqual(['Crack in wall Open 12', 'Door sticks Closed 13']);
  });

  it('inside repeat for each issue, the elements of it', async () => {
    const out = await logs(['repeat for each issue in issues', '  log the number of it & ": " & the count of the elements of it', 'end repeat'].join('\n'));
    expect(out).toEqual(['12: 2', '13: 0']);
  });

  it('inside repeat for each set, the name and the elements of it', async () => {
    const out = await logs(['repeat for each set in sets', '  log the name of it & ": " & the count of the elements of it', 'end repeat'].join('\n'));
    expect(out).toEqual(['Fire doors: 2', 'Pipes: 2']);
  });

  it('an object has only the facts of its kind', async () => {
    const p = await problem('log the colour of storey "Level 2"');
    expect(p.code).toBe('object.no-fact');
    expect(p.message).toBe('A storey has no `colour`.');
    expect(p.hint).toContain('name, elevation and elements');
    expect((await problem('log the elevaton of storey "Level 2"')).hint).toContain('`elevation`');
    expect((await problem('log property "X" of storey "Level 2"')).code).toBe('object.no-property');
  });

  it('a value that is not an element cannot be asked for element facts', async () => {
    const p = await problem(`log property "Pset_X.Y" of storey "Level 2"`);
    expect(p.code).toBe('object.no-property');
    const q = await problem('put storey "Level 2" into s\nrepeat for each element in elements "' + GIDS.door1 + '"\n  log the name of it\nend repeat\nlog the name of (the host of s)');
    expect(q.code).toBeTruthy();
  });
});

describe('relations', () => {
  it('host: the wall a door fills; empty when there is none', async () => {
    const out = await logs([
      'repeat for each element in class IfcDoor',
      '  if the host of it is empty then',
      '    log the name of it & " has no host"',
      '  else',
      '    log the name of it & " in " & the name of the host of it & " (" & the class of the host of it & ")"',
      '  end if',
      'end repeat',
    ].join('\n'));
    expect(out).toEqual(['Door 1 in Wall A (IfcWall)', 'Door 2 in Wall A (IfcWall)', 'Door 3 has no host']);
  });

  it('a door and its wall: facts of the host through the relation', async () => {
    const out = await logs([
      ONE(GIDS.door1),
      '  log property "Pset_WallCommon.FireRating" of the host of it',
      '  if property "Pset_DoorCommon.FireRating" of it >= property "Pset_WallCommon.FireRating" of the host of it then log "rated enough"',
      '  if property "Pset_DoorCommon.FireRating" of it < property "Pset_WallCommon.FireRating" of the host of it then log "rated lower"',
      '  log the storey of the host of it',
      'end repeat',
    ].join('\n'));
    expect(out).toEqual(['EI 60', 'rated lower', 'Level 1']);
  });

  it('fillers: a list of objects, counted and looped', async () => {
    const out = await logs([
      ONE(GIDS.wall),
      '  log the count of the fillers of it',
      '  log the number of items in the fillers of it',
      '  repeat for each door in the fillers of it',
      '    log door & " " & the class of door & " " & index',
      '  end repeat',
      '  log the first of the fillers of it & "|" & the last of the fillers of it & "|" & item 2 of the fillers of it',
      'end repeat',
    ].join('\n'));
    expect(out).toEqual(['3', '3', 'Door 1 IfcDoor 1', 'Door 2 IfcDoor 2', `${GIDS.win} IfcWindow 3`, `Door 1|${GIDS.win}|Door 2`]);
  });

  it('a many-valued relation that is empty is an empty list', async () => {
    const out = await logs([ONE(GIDS.door1), '  log the count of the fillers of it', '  if the fillers of it is empty then log "none"', '  repeat for each f in the fillers of it', '    log "never"', '  end repeat', 'end repeat'].join('\n'));
    expect(out).toEqual(['0', 'none']);
  });

  it('openings: a number', async () => {
    const out = await logs(`log the openings of ${E(GIDS.wall)} & " " & the openings of ${E(GIDS.wall2)} & " " & the openings of ${E(GIDS.door1)}`);
    expect(out).toEqual(['3 0 0']);
  });

  it('parent and parts', async () => {
    const out = await logs([
      ONE(GIDS.flight),
      '  log the name of the parent of it',
      'end repeat',
      ONE(GIDS.stair),
      '  log the count of the parts of it & " " & the name of item 1 of the parts of it',
      '  if the parent of it is empty then log "top"',
      'end repeat',
    ].join('\n'));
    expect(out).toEqual(['Stair', '1 Flight', 'top']);
  });

  it('connected: the elements the ports connect to, either way round', async () => {
    const out = await logs(`log the name of item 1 of the connected of ${E(GIDS.pipe1)} & " " & the name of item 1 of the connected of ${E(GIDS.pipe2)} & " " & the count of the connected of ${E(GIDS.wall)}`);
    expect(out).toEqual(['Pipe 2 Pipe 1 0']);
  });

  it('systems: a list of system objects', async () => {
    const out = await logs([
      ONE(GIDS.pipe2),
      '  log the count of the systems of it',
      '  repeat for each s in the systems of it',
      '    log the name of s & ": " & the count of the elements of s',
      '  end repeat',
      '  log the systems of it',
      'end repeat',
      ONE(GIDS.wall),
      '  log the count of the systems of it',
      'end repeat',
    ].join('\n'));
    expect(out).toEqual(['2', 'Heating: 2', 'Cooling: 1', '[Heating, Cooling]', '0']);
  });

  it('the elements of every kind give a list of element objects', async () => {
    const out = await logs([
      'repeat for each e in the elements of storey "Level 2"',
      '  log the name of e',
      'end repeat',
      `log the count of the elements of ${E(GIDS.door1)}`,
    ].join('\n'));
    expect(out).toEqual(['Slab 2', 'Pipe 1', 'Pipe 2', 'Wall B', 'Door 3', '1']);
  });

  it('the host of a host chains; the parent of a missing relation chains to empty', async () => {
    const out = await logs(`log the name of the host of ${E(GIDS.door1)}\nlog the name of the parent of the host of ${E(GIDS.door1)}`);
    expect(out).toEqual(['Wall A', '']);
  });

  it('relations need the model, and say so', async () => {
    const p = await problem(ONE(GIDS.door1) + '  log the host of it\nend repeat', setup({}, true).opts);
    expect(p.code).toBe('object.needs-model');
  });

  it('without the objects of the model, the storey and the type of an element are still their text (older hosts)', async () => {
    const { opts } = setup({}, true);
    const out = await logs(ONE(GIDS.door1) + '  log the storey of it & "|" & the type of it\n  if the storey of it = "Level 1" then log "ok"\nend repeat', opts);
    expect(out).toEqual(['Level 1|Single', 'ok']);
  });
});

describe('lists of objects', () => {
  it('make a list, keep objects in names and records, loop, count, join', async () => {
    const out = await logs([
      `put [${E(GIDS.door1)}, ${E(GIDS.door2)}] into doors`,
      'log count(doors) & " " & join(doors) & " " & join(doors, "+")',
      'put {first: item 1 of doors, level: storey "Level 2"} into r',
      'log the name of field "first" of r & "|" & field "level" of r',
      'append storey "Level 1" to doors',
      'log the count of doors',
      'if doors contains element "' + GIDS.door2 + '" then log "has door 2"',
      'if element "' + GIDS.door1 + '" is in doors then log "door 1 is in"',
      'if doors contains "Door 2" then log "by text"',
    ].join('\n'));
    expect(out).toEqual(['2 Door 1, Door 2 Door 1+Door 2', 'Door 1|Level 2', '3', 'has door 2', 'door 1 is in', 'by text']);
  });

  it('unique keeps one of the same object', async () => {
    expect(await logs(`log count(unique([${E(GIDS.door1)}, ${E(GIDS.door1)}, ${E(GIDS.door2)}]))`)).toEqual(['2']);
  });

  it('sort puts them in the order of their text', async () => {
    expect(await logs(`log join(sort [${E(GIDS.door2)}, ${E(GIDS.door1)}])`)).toEqual(['Door 1, Door 2']);
  });

  it('json() gives kind, name and key', async () => {
    const out = await logs(`log json(${E(GIDS.door1)})\nlog json(storey "Level 2")\nlog json([the model, issue 12])`);
    expect(out).toEqual([
      `{"kind":"element","name":"Door 1","key":"${GIDS.door1}"}`,
      '{"kind":"storey","name":"Level 2","key":"Level 2"}',
      '[{"kind":"model","name":"Test building","key":""},{"kind":"issue","name":"Crack in wall","key":"iss-0001"}]',
    ]);
  });

  it('a list of objects loops with a name of your own, also a word like `system`', async () => {
    const out = await logs(['repeat for each system in the systems of ' + E(GIDS.pipe2), '  log the name of system', 'end repeat'].join('\n'));
    // `system` is not a reserved name
    expect(out).toEqual(['Heating', 'Cooling']);
  });

  it('the value helpers: json and operator parameters', () => {
    const e = mkObj('element', 'G1', 'Door 1');
    expect(jsonOfVal([e, mkObj('storey', 'L')])).toEqual([{ kind: 'element', name: 'Door 1', key: 'G1' }, { kind: 'storey', name: 'L', key: 'L' }]);
    expect(paramOfVal([e, mkObj('issue', 'iss-1', 'Crack'), mkObj('storey', 'L2'), mkObj('set', 'Fire doors')])).toEqual(['G1', 'iss-1', 'L2', 'Fire doors']);
    expect(paramOfVal(new Map([['a', e]]))).toEqual({ a: 'G1' });
  });
});

describe('objects in the places that take elements', () => {
  /** The cues of a film that run in a loop over one element. */
  const cues = (text: string, o: CompileOptions = setup().opts): { cues: Array<Record<string, unknown>>; errors: string[] } => {
    const r = compileScript(text, o);
    return { cues: (r.score?.cues ?? []) as unknown as Array<Record<string, unknown>>, errors: r.errors.filter((e) => e.severity === 'error').map((e) => `${e.code ?? ''} ${e.message}`) };
  };
  const ids = (c: Record<string, unknown>): string[] => ((c.elements as { globalIds: string[] }).globalIds);

  it('select, tint, isolate, show, hide, label, section box and fly to take a list, an object and a name', () => {
    const wall = ONE(GIDS.wall);
    const body = [
      '  select (the fillers of it)',
      '  tint (the fillers of it) red',
      '  isolate (the fillers of it)',
      '  show (the fillers of it)',
      '  hide (the fillers of it)',
      '  label (the fillers of it) with name',
      '  section box around (the fillers of it)',
      '  fly to (the fillers of it)',
      'end repeat',
    ].join('\n');
    const { cues: c, errors } = cues(wall + body);
    expect(errors).toEqual([]);
    // select, tint, isolate, show, hide, label, section box, fly to: one cue each, each with the three fillers of the wall
    expect(c.map((x) => x.kind)).toEqual(['select', 'tint', 'visibility', 'visibility', 'visibility', 'label', 'sectionBox', 'camera']);
    for (const x of c) {
      const json = JSON.stringify(x);
      if (x.kind === 'camera' || x.kind === 'sectionBox') continue; // these take the bounds of the elements
      for (const g of [GIDS.door1, GIDS.door2, GIDS.win]) expect(json, String(x.kind)).toContain(g);
    }
  });

  it('one element object, the host, the parts and an object of another kind', () => {
    const one = (extra: string): string[] => {
      const r = cues(ONE(GIDS.door1) + `  ${extra}\nend repeat`);
      expect(r.errors, extra).toEqual([]);
      const e = r.cues.find((x) => x.kind === 'select' || x.kind === 'tint')!.elements as { globalIds?: string[]; set?: string };
      return e.globalIds ?? [`set:${e.set}`];
    };
    expect(one('select (the host of it)')).toEqual([GIDS.wall]);
    expect(one('tint (the host of it) red')).toEqual([GIDS.wall]);
    expect(one('select the host of it')).toEqual([GIDS.wall]); // also without parentheses
    expect(one('tint the host of it red')).toEqual([GIDS.wall]);
    expect(one('select (the storey of it)').sort()).toEqual([GIDS.wall, GIDS.door1, GIDS.door2, GIDS.win, GIDS.stair, GIDS.flight].sort());
    expect(one('select (system "Heating")').sort()).toEqual([GIDS.pipe1, GIDS.pipe2].sort());
    expect(one('select (element "' + GIDS.slab + '")')).toEqual([GIDS.slab]);
    expect(one('select (set "Fire doors")')).toEqual(['set:Fire doors']);
    expect(one('select set "Fire doors"')).toEqual(['set:Fire doors']);
    expect(one('select (the type of it)').sort()).toEqual([GIDS.door1, GIDS.door2].sort());
    expect(one('select (the file of it)').length).toBe(9);
  });

  it('a name that holds a list or an object, in parentheses', () => {
    const r = cues(['put the fillers of ' + E(GIDS.wall) + ' into doors', 'select (doors)', 'put the host of ' + E(GIDS.door1) + ' into w', 'tint (w) blue'].join('\n'));
    expect(r.errors).toEqual([]);
    expect(ids(r.cues.find((x) => x.kind === 'select')!).sort()).toEqual([GIDS.door1, GIDS.door2, GIDS.win].sort());
    expect(ids(r.cues.find((x) => x.kind === 'tint')!)).toEqual([GIDS.wall]);
  });

  it('a list of objects of different kinds gives the elements of each, once', () => {
    const r = cues(`put [${E(GIDS.door1)}, set "Fire doors", system "Heating"] into mix\nselect (mix)`);
    expect(r.errors).toEqual([]);
    expect(ids(r.cues.find((x) => x.kind === 'select')!)).toEqual([GIDS.door1, GIDS.door2, GIDS.pipe1, GIDS.pipe2]);
  });

  it('an empty relation selects nothing: empty text is no elements', () => {
    const r = cues(ONE(GIDS.door3) + '  select (the host of it)\nend repeat');
    expect(r.errors).toEqual([]);
    expect(ids(r.cues.find((x) => x.kind === 'select')!)).toEqual([]);
  });

  it('the parenthesised criteria are read as before, also with relations after them', () => {
    const r = cues(['select (class IfcDoor)', 'select (class IfcDoor) within 2 m of (class IfcWall)', 'tint (where class = IfcDoor and storey = "Level 1") red'].join('\n'));
    expect(r.errors).toEqual([]);
    const sel = r.cues.filter((x) => x.kind === 'select');
    expect(sel.length).toBe(2);
    expect((sel[0]!.elements as { query?: string }).query).toBe("class = 'IfcDoor'");
  });

  it('a value as the base of a relation: (the fillers of it) within 1 m of ...', () => {
    const r = cues(ONE(GIDS.wall) + '  select (the fillers of it) within 1 m of (class IfcWall)\nend repeat');
    expect(r.errors).toEqual([]);
    expect(r.cues.find((x) => x.kind === 'select')).toBeDefined();
  });

  it('counting and there are: the count of a list, of one object, of a bare name', async () => {
    const out = await logs([
      ONE(GIDS.wall),
      '  log the count of the fillers of it',
      '  log the count of (the fillers of it)',
      '  if there are (the fillers of it) then log "there are"',
      '  if there are no (the parts of it) then log "no parts"',
      'end repeat',
      `put the systems of ${E(GIDS.pipe2)} into ss`,
      'log the count of (ss)',
      'log the count of storey "Level 2"',
    ].join('\n'));
    expect(out).toEqual(['3', '3', 'there are', 'no parts', '2', '5']);
  });

  it('repeat for each element in a list of objects: it is the element', async () => {
    const out = await logs([ONE(GIDS.wall) + '  repeat for each element in (the fillers of it)', '    log the name of it', '  end repeat', 'end repeat', 'repeat for each element in the elements of system "Heating"', '  log the name of it', 'end repeat'].join('\n'));
    expect(out).toEqual(['Door 1', 'Door 2', '', 'Pipe 1', 'Pipe 2']);
  });

  it('a value that is not elements says so', async () => {
    const p = await problem('put 3 into n\nselect (n)');
    expect(p.code).toBe('object.not-elements');
    expect(p.message).toBe('This is a number, not elements.');
  });

  it('the old grammar of elements still reports a bad word', () => {
    const r = compileScript('select clas IfcWall', setup().opts);
    expect(r.errors.some((e) => /Expected which elements/.test(e.message))).toBe(true);
  });
});

describe('in <unit> on element facts', () => {
  it('the height of it in mm, with units in a comparison', async () => {
    const out = await logs([
      ONE(GIDS.door1),
      '  log the height of it in mm & " mm"',
      '  log "w " & the width of it in cm',
      '  if the height of it >= 2 m then log "tall enough"',
      '  if the width of it >= 900 mm then log "wide enough"',
      '  if the width of it < 900 mm then log "narrow"',
      'end repeat',
    ].join('\n'));
    expect(out).toEqual(['2100 mm', 'w 90', 'tall enough', 'wide enough']);
  });
});

describe('operator parameters', () => {
  /** Run an operator that records its parameters. */
  async function params(text: string): Promise<Record<string, unknown>[]> {
    const seen: Record<string, unknown>[] = [];
    const { opts } = setup({
      ops: {
        get: (id: string) => (id === 'test.echo' ? { effect: 'read', surfaces: ['script'], params: { type: 'object', additionalProperties: true } as never } : undefined),
        list: () => [{ id: 'test.echo' }],
      },
    });
    const i = io();
    i.runOp = async (_id, p) => { seen.push(p as Record<string, unknown>); return { ok: true, value: {} }; };
    const r = await runTask(`script task\n${text}`, opts, i);
    expect(r.diagnostics.filter((d) => d.severity === 'error').map((d) => d.message), text).toEqual([]);
    return seen;
  }

  it('an element is its GlobalId, an issue its guid, the others their name', async () => {
    const seen = await params([
      `run test.echo(e = ${E(GIDS.door1)}, i = issue 12, s = storey "Level 2", st = set "Fire doors", sy = system "Heating", v = view "Entrance", f = file "mep.ifc", m = the model, ty = the type of ${E(GIDS.door1)})`,
      `run test.echo(list = [${E(GIDS.door1)}, ${E(GIDS.door2)}], rec = {host: the host of ${E(GIDS.door1)}})`,
    ].join('\n'));
    expect(seen[0]).toEqual({ e: GIDS.door1, i: 'iss-0001', s: 'Level 2', st: 'Fire doors', sy: 'Heating', v: 'Entrance', f: 'mep.ifc', m: 'Test building', ty: 'Single' });
    expect(seen[1]).toEqual({ list: [GIDS.door1, GIDS.door2], rec: { host: GIDS.wall } });
  });

  it('a film puts the same parameters in its operator cue', () => {
    const { opts } = setup({ ops: { get: (id: string) => (id === 'test.echo' ? { effect: 'read', surfaces: ['script'], params: { type: 'object', additionalProperties: true } as never } : undefined), list: () => [{ id: 'test.echo' }] } });
    const r = compileScript(`run test.echo(e = ${E(GIDS.door1)}, s = storey "Level 2")`, opts);
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    const op = (r.score!.cues as Array<{ kind: string; params?: Record<string, unknown> }>).find((c) => c.kind === 'op')!;
    expect(op.params).toEqual({ e: GIDS.door1, s: 'Level 2' });
  });
});

describe('films and tasks both', () => {
  it('a film reads facts and relations at compile time, like the name of it', () => {
    const { opts } = setup();
    const r = compileScript([ONE(GIDS.door1) + '  caption the name of the host of it & " / " & the storey of it for 1 seconds', 'end repeat', 'repeat for each door in the fillers of ' + E(GIDS.wall), '  caption door for 1 seconds', 'end repeat'].join('\n'), opts);
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    const titles = (r.score!.cues as Array<{ kind: string; title?: string }>).filter((c) => c.kind === 'caption').map((c) => c.title);
    expect(titles).toEqual(['Wall A / Level 1', 'Door 1', 'Door 2', GIDS.win]);
  });

  it('names carry from one task chunk to the next as plain data (the xray live session)', async () => {
    const { opts } = setup();
    const first = await runTask(`script task\nput the host of ${E(GIDS.door1)} into w\nput the fillers of w into doors\nput storey "Level 2" into s`, opts, io());
    expect(first.ok).toBe(true);
    // the names survive a round trip through JSON: objects are plain data
    const copy = new Map([...first.vars!].map(([k, v]) => [k, JSON.parse(JSON.stringify(v, (_k, x) => (x instanceof Map ? Object.fromEntries(x) : x)))] as const));
    expect(isObj(first.vars!.get('w'))).toBe(true);
    expect(JSON.parse(JSON.stringify(first.vars!.get('w')))).toEqual({ obj: 'element', key: GIDS.wall, name: 'Wall A' });
    void copy;
    const second = await runTask('script task\nlog the name of w & " " & count(doors) & " " & s & " " & the count of the elements of s', { ...opts, vars: first.vars }, io());
    expect(second.diagnostics.filter((d) => d.severity === 'error')).toEqual([]);
    expect(second.log).toEqual(['Wall A 3 Level 2 5']);
  });

  it('the editor check of a task also checks the names', () => {
    const { opts } = setup();
    const p = parseScript('script task\nlog storey "Level 9"');
    expect(p.errors).toEqual([]);
    const r = compileScript('script task\nlog storey "Level 9"', opts);
    expect(r.errors.map((e) => e.code)).toContain('object.unknown');
  });

  it('a loop over a list of objects in a task checks without running', () => {
    const { opts } = setup();
    const r = compileScript(`script task\nrepeat for each d in the fillers of ${E(GIDS.wall)}\n  log the name of d\nend repeat`, opts);
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
  });
  it('an element equals its GlobalId as text, and a list of elements contains it', async () => {
    const out = await logs([
      `put the fillers of element "${GIDS.wall}" into f`,
      `if f contains "${GIDS.door1}" then log "has gid"`,
      `if element "${GIDS.door1}" = "${GIDS.door1}" then log "same"`,
      `put 0 into n`,
      `repeat for each element in class IfcDoor`,
      `  put the host of it into h`,
      `  put the fillers of h into g`,
      `  if g contains it then add 1 to n`,
      `end repeat`,
      'if n > 0 then log "back"',
    ].join('\n'));
    expect(out.slice(0, 2)).toEqual(['has gid', 'same']);
    expect(out[2]).toBe('back');
  });

  it('the count of a name that is followed by into', async () => {
    const out = await logs(['put [1, 2] into p', 'put the count of p into n', 'log n'].join('\n'));
    expect(out).toEqual(['2']);
  });
});

describe('the count of a list carried from an earlier chunk (xray live)', () => {
  it('a name the script starts with counts as a list', async () => {
    const { compileScript } = await import('../src/anim/script/compiler');
    const r = compileScript('script task\nlog the count of doors', { vars: new Map([['doors', ['a', 'b']]]) });
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
  });
});
