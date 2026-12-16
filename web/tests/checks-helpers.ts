// A small model for the tests of check blocks: a wall with a fire rating, doors with and without ratings and widths, a window, two storeys.
import { runQuery } from '../src/query';
import { modelTable, resetModelTable } from '../src/query/table';
import { objectSourceOf } from '../src/anim/script/objects';
import { runTask } from '../src/anim/script/task';
import type { CompileOptions } from '../src/anim/script/compiler';
import type { TaskIo, TaskResult } from '../src/anim/script/task';
import type { CheckRun } from '../src/checks/results';
import type { Cue, ElementRef } from '../src/anim/score';
import type { ElementRecord, SceneModel } from '../src/types';

export const G = { wall: 'W000000000000000000001', door1: 'D000000000000000000001', door2: 'D000000000000000000002', win: 'N000000000000000000001', door3: 'D000000000000000000003', wall2: 'W000000000000000000002', door4: 'D000000000000000000004' };

export function checkModel(): SceneModel {
  const mk = (id: number, globalId: string, ifcClass: string, name: string | undefined, storey: number, bounds: ElementRecord['bounds'], props?: Record<string, string | number | boolean>): ElementRecord => ({
    id, globalId, ifcClass, ...(name !== undefined ? { name } : {}), storey, color: [1, 1, 1, 1], bounds, file: 'arch.ifc', ...(props ? { props } : {}),
  });
  const elements: ElementRecord[] = [
    mk(0, G.wall, 'IfcWall', 'Wall A', 0, [0, 0, 0, 5, 3, 0.2], { 'Pset_WallCommon.FireRating': 'EI 60' }),
    mk(1, G.door1, 'IfcDoor', 'D-001', 0, [1, 0, 0, 1.9, 2.1, 0.2], { 'Pset_DoorCommon.FireRating': 'EI 30', 'Qto_DoorBaseQuantities.Width': 0.9 }),
    mk(2, G.door2, 'IfcDoor', 'Door 2', 0, [3, 0, 0, 3.9, 2.1, 0.2], { 'Qto_DoorBaseQuantities.Width': 0.8 }),
    mk(3, G.win, 'IfcWindow', undefined, 0, [4, 1, 0, 4.5, 2, 0.2]),
    mk(4, G.door3, 'IfcDoor', 'D-003', 1, [8, 3, 0, 9, 5, 0.2], { 'Pset_DoorCommon.FireRating': 'EI 90', 'Qto_DoorBaseQuantities.Width': 1 }),
    mk(5, G.wall2, 'IfcWall', 'Wall B', 1, [0, 3, 6, 5, 6, 6.2], { 'Pset_WallCommon.FireRating': 'EI 30' }),
    mk(6, G.door4, 'IfcDoor', 'D-004', 1, [1, 3, 6, 1.9, 5, 6.2], { 'Pset_DoorCommon.FireRating': 'EI 30', 'Qto_DoorBaseQuantities.Width': 0.95 }),
  ];
  return {
    schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Level 1', elevation: 0 }, { id: 1, name: 'Level 2', elevation: 3.2 }], elements,
    relations: { voids: [], fills: [], hosts: [[1, 0], [2, 0], [3, 0], [6, 5]], parts: [], ports: [], systems: [] },
    byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])),
  };
}

export interface CheckSetup { m: SceneModel; opts: CompileOptions; unknownFor: Set<string> }

/** Compile options over the check model. `unknownFor`: elements whose missing properties are unknown (no source) instead of empty. */
export function checkSetup(over: Partial<CompileOptions> = {}): CheckSetup {
  const m = checkModel();
  resetModelTable(m);
  const table = modelTable(m);
  const unknownFor = new Set<string>();
  const gids = (ids: Iterable<number>): string[] => [...ids].map((i) => m.elements[i]!.globalId);
  const resolve = (ref: ElementRef): string[] | null => {
    if ('globalIds' in ref) return ref.globalIds.filter((g) => m.byGlobalId.has(g));
    if ('all' in ref) return m.elements.map((e) => e.globalId);
    if ('query' in ref) {
      const r = runQuery(m, ref.query);
      return r.error ? null : gids(r.ids);
    }
    if ('set' in ref) return [];
    if ('allExcept' in ref) {
      const inner = new Set(resolve(ref.allExcept) ?? []);
      return m.elements.map((e) => e.globalId).filter((g) => !inner.has(g));
    }
    return null;
  };
  const elementField = (gid: string, field: string): string | number | boolean | null => {
    const id = m.byGlobalId.get(gid);
    if (id === undefined) return null;
    const acc = table.accessor(field);
    return acc ? acc(id) : null;
  };
  const opts: CompileOptions = {
    resolve,
    elementField,
    propertyUnknown: (g) => unknownFor.has(g),
    setNames: () => [],
    objects: objectSourceOf(m, { modelName: 'Test building', files: [{ name: 'arch.ifc', schema: 'IFC4' }], table }),
    ...over,
  };
  return { m, opts, unknownFor };
}

export interface RunOut { r: TaskResult; ops: Array<{ id: string; params: Record<string, unknown>; exported: boolean }>; published: CheckRun[]; log: string[]; played: Cue[][] }

/** Run a task on the check model. `runOp` answers every operator with ok. */
export async function runChecks(text: string, o: CompileOptions = checkSetup().opts, maxSteps?: number): Promise<RunOut> {
  const ctl = new AbortController();
  let clock = 0;
  const ops: RunOut['ops'] = [];
  const published: CheckRun[] = [];
  const log: string[] = [];
  const played: Cue[][] = [];
  const io: TaskIo = {
    async runOp(id, params, x) { ops.push({ id, params: params as Record<string, unknown>, exported: x.exported }); return { ok: true, value: {} }; },
    say: (l) => log.push(l),
    sleep: async (ms) => { clock += ms; },
    now: () => clock,
    signal: ctl.signal,
    async playLive(cues) { played.push(cues); },
    publishChecks: (run) => published.push(run),
  };
  const r = await runTask(`script task\n${text}`, o, io, maxSteps ? { maxSteps } : {});
  return { r, ops, published, log, played };
}
