// Dispatch mode of the issue maps: send one person to do a necessary task and show the rest as opportunistic ("if time"). The `dispatch` filter picks
// the task issues of the subset; the other issues of the subset within `dispatchRadius` metres (in plan) of a task, on the same level unless
// `dispatchLevels = all` (with `dispatchAll`: every other issue, at any distance), are opportunistic, each with its distance to the nearest task; everything else is left off the page. `splitBy = task` makes one
// sheet per task. Pure; tested in tests/issues-dispatch.test.ts. The page markup is in overheadDispatchPage.ts.

import type { SceneModel } from '../types';
import { applyFilter } from './fieldFilter';
import type { FieldTopic } from './fieldTypes';
import { issueTable } from './issueTable';
import { SubsetError, levelNameOf, subsetTopics } from './issueSubset';
import { distanceBetween } from './relations';

export const DISPATCH_RADIUS_DEFAULT = 15;
export const DISPATCH_RADIUS_MAX = 5000;

export interface DispatchSpec {
  /** A `where` filter, a list of pin numbers (`12, 15`) or `ids:` and a list of pin numbers, external ids or guids. */
  dispatch: string;
  /** Metres in plan. Default 15. */
  radius?: number;
  /** `same` (default): an opportunistic issue is on the level of its task; `all`: any level. */
  levels?: string;
  /** Every other issue of the subset is opportunistic, at any distance and on any level (no radius). */
  all?: boolean;
}

export interface DispatchRole {
  role: 'task' | 'opportunistic';
  /** Opportunistic: the plan distance in metres to the nearest task, and that task's guid. */
  distance?: number;
  nearTask?: string;
}

/** One sheet: the tasks it is for and what is opportunistic round them. */
export interface DispatchSheet {
  tasks: FieldTopic[];
  /** Every issue of the sheet (tasks first), with its role. */
  roles: Map<string, DispatchRole>;
  opportunistic: FieldTopic[];
}

export interface DispatchPlan {
  /** Metres; 0: no limit (`all`). */
  radius: number;
  levels: 'same' | 'all';
  /** The tasks that have a pin, in the order of the subset. */
  tasks: FieldTopic[];
  /** Tasks the subset picked that have no pin (they cannot be placed, so they are not on any sheet). */
  unplaced: number;
  /** The whole page: all tasks, every opportunistic issue near any of them. */
  sheet: DispatchSheet;
  /** The words for the title block and the log. */
  text: string;
  /** One sheet per task (`splitBy = task`). */
  perTask(): DispatchSheet[];
}

const IDS_LIST = /^\s*#?\d+(?:\s*[,;]\s*#?\d+)*\s*$/;

/** The task issues among `topics`: by number list, `ids:` list or `where` filter. Throws SubsetError. */
function pickTasks(topics: readonly FieldTopic[], scene: SceneModel | null, text: string): FieldTopic[] {
  const t = text.trim();
  if (!t) throw new SubsetError('dispatch: give a filter that picks the task issues, such as dispatch="Type = \'Fire damper\'" or dispatch="12, 15"');
  const idsText = /^ids:/i.test(t) ? t.slice(4) : IDS_LIST.test(t) ? t : null;
  if (idsText !== null) {
    const ids = idsText.split(/[,;]/).map((x) => x.trim()).filter(Boolean);
    if (!ids.length) throw new SubsetError('dispatch: ids: needs at least one issue number, external id or guid');
    return [...subsetTopics(topics, scene, { ids }).topics];
  }
  const hit = applyFilter(issueTable(topics, scene), t);
  if (hit.error) throw new SubsetError(`dispatch: ${hit.error.bare}${/^[\w#.:-]+(?:\s*[,;]\s*[\w#.:-]+)*$/.test(t) ? `; for issue numbers, external ids or guids write ids:${t}` : ''}`);
  const keep = new Set(hit.rows);
  return topics.filter((_, i) => keep.has(i));
}

const levelKey = (t: FieldTopic, scene: SceneModel | null): string => (levelNameOf(t, scene) ?? '').toLowerCase();

/** Roles for one sheet: `tasks` and the issues of `others` that are near one of them. */
function sheetOf(tasks: FieldTopic[], others: readonly FieldTopic[], scene: SceneModel | null, radius: number, levels: 'same' | 'all'): DispatchSheet {
  const roles = new Map<string, DispatchRole>();
  for (const t of tasks) roles.set(t.guid, { role: 'task' });
  const opportunistic: Array<{ t: FieldTopic; d: number; near: string }> = [];
  for (const o of others) {
    if (!o.pin || roles.has(o.guid)) continue;
    let best: { d: number; near: string } | null = null;
    for (const k of tasks) {
      const d = distanceBetween(o.pin.position, k.pin!.position, true);
      if (d > radius) continue;
      if (levels === 'same' && levelKey(o, scene) !== levelKey(k, scene)) continue;
      if (!best || d < best.d) best = { d, near: k.guid };
    }
    if (best) opportunistic.push({ t: o, d: best.d, near: best.near });
  }
  opportunistic.sort((a, b) => a.d - b.d);
  for (const o of opportunistic) roles.set(o.t.guid, { role: 'opportunistic', distance: Math.round(o.d * 10) / 10, nearTask: o.near });
  return { tasks, roles, opportunistic: opportunistic.map((o) => o.t) };
}

/**
 * Work out the dispatch of a subset. `topics` is the subset (where, ids already applied). Throws SubsetError: nothing matches the dispatch filter,
 * none of the tasks has a pin, a bad radius or levels.
 */
export function planDispatch(topics: readonly FieldTopic[], scene: SceneModel | null, spec: DispatchSpec): DispatchPlan {
  if (spec.all && (spec.radius !== undefined || spec.levels !== undefined)) throw new SubsetError('dispatchAll: every other issue is "if time" whatever the distance, so not with dispatchRadius or dispatchLevels');
  const radius = spec.radius ?? DISPATCH_RADIUS_DEFAULT;
  if (!(typeof radius === 'number' && Number.isFinite(radius) && radius > 0 && radius <= DISPATCH_RADIUS_MAX)) throw new SubsetError(`dispatchRadius: metres in plan, greater than 0 and at most ${DISPATCH_RADIUS_MAX} (got ${String(spec.radius)}); default ${DISPATCH_RADIUS_DEFAULT}`);
  const lv = spec.levels ?? (spec.all ? 'all' : 'same');
  if (lv !== 'same' && lv !== 'all') throw new SubsetError('dispatchLevels: same (opportunistic issues on the level of their task) or all');
  const levels: 'same' | 'all' = lv;
  const picked = pickTasks(topics, scene, spec.dispatch);
  if (!picked.length) throw new SubsetError(`dispatch: no issue of the subset matches "${spec.dispatch.trim()}" (the subset has ${topics.length} issue${topics.length === 1 ? '' : 's'}), so there is no task to send anyone to`);
  const tasks = picked.filter((t) => !!t.pin);
  if (!tasks.length) throw new SubsetError(`dispatch: the ${picked.length} task issue${picked.length === 1 ? '' : 's'} that "${spec.dispatch.trim()}" picks ${picked.length === 1 ? 'has' : 'have'} no pin, so ${picked.length === 1 ? 'it' : 'they'} cannot be placed on a map`);
  const isTask = new Set(tasks.map((t) => t.guid));
  const rest = topics.filter((t) => !isTask.has(t.guid));
  const within = spec.all ? Infinity : radius;
  const sheet = sheetOf(tasks, rest, scene, within, levels);
  const text = `dispatch ${spec.dispatch.trim()}: ${tasks.length} task${tasks.length === 1 ? '' : 's'}, ${sheet.opportunistic.length} if time${withinText(spec.all ? 0 : radius, levels === 'same' ? ' on the same level' : ' on any level')}`;
  return {
    radius: spec.all ? 0 : radius, levels, tasks, unplaced: picked.length - tasks.length, sheet, text,
    // on a sheet of one task, the other tasks are on their own sheets and are left off
    perTask: () => tasks.map((k) => sheetOf([k], rest, scene, within, levels)),
  };
}

/** " within 15 m on the same level"; nothing when there is no limit (radius 0). */
export const withinText = (radius: number, tail: string): string => (radius > 0 ? ` within ${radius} m${tail}` : '');

/** The distance text of the table: "Task", "6 m from #12". */
export const distanceText = (role: 'task' | 'opportunistic' | undefined, distance: number | undefined, nearTask: number | undefined): string =>
  role === 'task' ? 'Task' : role === 'opportunistic' ? `${distance !== undefined ? `${Math.round(distance * 10) / 10} m` : '?'} from #${nearTask ?? '?'}` : '';

/** "Task #12 — Fix fire damper (and 4 nearby if time)", "3 tasks (and 9 nearby if time)". `number` gives the pin number of a topic. */
export function dispatchTitle(tasks: readonly FieldTopic[], opportunistic: number, number: (t: FieldTopic) => number): string {
  const tail = opportunistic ? `and ${opportunistic} nearby if time` : 'nothing else nearby';
  const head = tasks.length === 1 ? `Task #${number(tasks[0]!)} \u2014 ${tasks[0]!.title.trim() || 'untitled'}` : `${tasks.length} tasks`;
  return `${head} (${tail})`;
}
