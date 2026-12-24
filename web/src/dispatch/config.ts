// The settings of the dispatch planner (docs/design/dispatch-planner section 2): who does what, zones or people, times, goal. The configurator in the
// viewer and `xray dispatch export --config` use the same file, xray-dispatch-config/1. It holds roles, filters and numbers: never a name of a person, and
// never a command. Pure; tested in tests/dispatch-core.test.ts.

import type { FieldTopic, IssueTable } from '../issues/fieldTypes';
import { WALK_SPEED, LEVEL_CHANGE_METRES } from './travel';
import { NOMINAL, NOMINAL_LIMITS } from './nominal';
import type { NominalSettings } from './nominal';
import { DispatchError } from './read';
import type { PriorityOrder } from './types';

export const CONFIG_FORMAT = 'xray-dispatch-config/1';

export interface TeamRow {
  /** An issue filter. The first row that matches an issue gives it its team. */
  where: string;
  /** The role, such as "QA" or "Foreman". Empty: these issues are left out. */
  team: string;
  /** A property whose value goes after the team name, so that each value is a team of its own: Discipline gives "QA Mechanical", "QA Civil". */
  by?: string;
}

export interface DispatchConfig {
  format: typeof CONFIG_FORMAT;
  title?: string;
  /** Command line only: which issues, as a filter. The viewer takes the issues its list shows. */
  issues?: string;
  teams: TeamRow[];
  divide: 'people' | 'zones';
  /** People for each team, by the name of the team. Not named: 1. */
  people: Record<string, number>;
  /** The property or place that makes a zone: level, unit, part, cell or a property such as Area. */
  zone_by: string;
  /** Where every walk starts and ends: an issue (#12), an element tag, or "x, y" in metres. Empty: at the first job, with no way back counted. */
  start: string;
  shift_hours: number;
  /** When the shift starts (ISO). Absent: tomorrow at 7:00. */
  starts?: string;
  /** Standard minutes by kind of issue; `*` is every other kind. An issue's own estimate comes first. */
  minutes: Record<string, number>;
  /** A property read for the estimate of an issue, such as Work.Hours planned. */
  estimate_from?: string;
  walking: {
    speed: number;
    /** Degrees. Null: from the grid of the model. */
    grid_angle: number | null;
    access_factor: number;
    level_change_metres: number;
    /** Zones that are hard to get to, by name: 1.5 is half as far again. */
    zones: Record<string, number>;
  };
  goal: 'best' | 'options';
  order: PriorityOrder;
  /** A walk is split into lists of about this many jobs when the pages are made. */
  list_size: number;
  /** Viewer only: the way of working the plans are held against (nominal.ts). It is not in the problem file. */
  nominal: NominalSettings;
}

export const defaultConfig = (): DispatchConfig => ({
  format: CONFIG_FORMAT, teams: [], divide: 'people', people: {}, zone_by: 'level', start: '', shift_hours: 4, minutes: {},
  walking: { speed: WALK_SPEED, grid_angle: null, access_factor: 1, level_change_metres: LEVEL_CHANGE_METRES, zones: {} },
  goal: 'best', order: 'first', list_size: 10, nominal: { ...NOMINAL },
});

const LIMITS = { teams: 60, text: 1000, name: 80, people: 50, map: 300 } as const;
const isMap = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);

/** A configuration read from a file or the storage. What is absent keeps its default; what is wrong throws DispatchError. */
export function readConfig(v: unknown): DispatchConfig {
  if (!isMap(v)) throw new DispatchError('The dispatch settings must be a JSON object.');
  if (v.format !== CONFIG_FORMAT) throw new DispatchError(`This is not a file of dispatch settings (${CONFIG_FORMAT}).`);
  const c = defaultConfig();
  const known = new Set(['format', 'title', 'issues', 'teams', 'divide', 'people', 'zone_by', 'start', 'shift_hours', 'starts', 'minutes', 'estimate_from', 'walking', 'goal', 'order', 'list_size', 'nominal']);
  for (const k of Object.keys(v)) if (!known.has(k)) throw new DispatchError(`The dispatch settings have an unknown field "${k.slice(0, 40)}".`);
  const text = (k: string, max: number = LIMITS.text): string | undefined => { const x = v[k]; if (x === undefined) return undefined; if (typeof x !== 'string' || x.length > max) throw new DispatchError(`${k}: must be text of at most ${max} characters.`); return x.trim(); };
  const num = (o: Record<string, unknown>, k: string, lo: number, hi: number, what = k): number | undefined => { const x = o[k]; if (x === undefined) return undefined; if (typeof x !== 'number' || !(x >= lo && x <= hi)) throw new DispatchError(`${what}: must be a number from ${lo} to ${hi}.`); return x; };
  const pick = <T extends string>(k: string, values: readonly T[]): T | undefined => { const x = v[k]; if (x === undefined) return undefined; if (!values.includes(x as T)) throw new DispatchError(`${k}: must be one of ${values.join(', ')}.`); return x as T; };
  const map = (x: unknown, what: string, lo: number, hi: number, whole = false): Record<string, number> => {
    if (x === undefined) return {};
    if (!isMap(x) || Object.keys(x).length > LIMITS.map) throw new DispatchError(`${what}: must be a map of name to number.`);
    for (const [k, n] of Object.entries(x)) if (!k.trim() || k.length > LIMITS.name || typeof n !== 'number' || !(n >= lo && n <= hi) || (whole && !Number.isInteger(n))) throw new DispatchError(`${what}: "${k.slice(0, 40)}" must be a ${whole ? 'whole ' : ''}number from ${lo} to ${hi}.`);
    return { ...(x as Record<string, number>) };
  };
  const title = text('title', 200); if (title) c.title = title;
  const issues = text('issues'); if (issues) c.issues = issues;
  if (v.teams !== undefined) {
    if (!Array.isArray(v.teams) || v.teams.length > LIMITS.teams) throw new DispatchError(`teams: must be a list of at most ${LIMITS.teams} lines.`);
    c.teams = v.teams.map((r: unknown, i): TeamRow => {
      if (!isMap(r) || typeof r.where !== 'string' || typeof r.team !== 'string' || r.where.length > LIMITS.text || r.team.length > LIMITS.name || (r.by !== undefined && (typeof r.by !== 'string' || r.by.length > LIMITS.name))) throw new DispatchError(`teams: line ${i + 1} needs a filter (where) and a team name (team), and may have by.`);
      return { where: r.where.trim(), team: r.team.trim(), ...(typeof r.by === 'string' && r.by.trim() ? { by: r.by.trim() } : {}) };
    });
  }
  c.divide = pick('divide', ['people', 'zones'] as const) ?? c.divide;
  c.people = map(v.people, 'people', 0, LIMITS.people, true);
  c.zone_by = text('zone_by', LIMITS.name) || c.zone_by;
  c.start = text('start', 200) ?? '';
  c.shift_hours = num(v, 'shift_hours', 0.25, 24) ?? c.shift_hours;
  const starts = text('starts', 40);
  if (starts) { if (Number.isNaN(Date.parse(starts))) throw new DispatchError('starts: must be a date and time, such as 2027-01-11T07:00:00+01:00.'); c.starts = starts; }
  c.minutes = map(v.minutes, 'minutes', 0, 100000);
  const est = text('estimate_from', 160); if (est) c.estimate_from = est;
  if (v.walking !== undefined) {
    const w = v.walking;
    if (!isMap(w)) throw new DispatchError('walking: must be a map.');
    for (const k of Object.keys(w)) if (!(k in c.walking)) throw new DispatchError(`walking: unknown field "${k.slice(0, 40)}".`);
    c.walking = {
      speed: num(w, 'speed', 0.1, 5, 'walking.speed') ?? c.walking.speed,
      grid_angle: w.grid_angle === null ? null : num(w, 'grid_angle', -45, 45, 'walking.grid_angle') ?? null,
      access_factor: num(w, 'access_factor', 1, 10, 'walking.access_factor') ?? c.walking.access_factor,
      level_change_metres: num(w, 'level_change_metres', 0, 1000, 'walking.level_change_metres') ?? c.walking.level_change_metres,
      zones: map(w.zones, 'walking.zones', 1, 10),
    };
  }
  c.goal = pick('goal', ['best', 'options'] as const) ?? c.goal;
  c.order = pick('order', ['first', 'bands', 'free'] as const) ?? c.order;
  c.list_size = num(v, 'list_size', 1, 200) ?? c.list_size;
  if (v.nominal !== undefined) {
    const n = v.nominal;
    if (!isMap(n)) throw new DispatchError('nominal: must be a map.');
    for (const k of Object.keys(n)) if (!(k in c.nominal)) throw new DispatchError(`nominal: unknown field "${k.slice(0, 40)}".`);
    const at = num(n, 'at_a_time', ...NOMINAL_LIMITS.at_a_time, 'nominal.at_a_time');
    if (at !== undefined && !Number.isInteger(at)) throw new DispatchError('nominal.at_a_time: must be a whole number.');
    c.nominal = { at_a_time: at ?? c.nominal.at_a_time, trip_minutes: num(n, 'trip_minutes', ...NOMINAL_LIMITS.trip_minutes, 'nominal.trip_minutes') ?? c.nominal.trip_minutes };
  }
  return c;
}

/** The words a team gets by default: inspections go to QA, work to do to a foreman; anything else is left out until somebody gives it a team. */
const ROLE_OF: ReadonlyArray<[RegExp, string]> = [[/inspect/i, 'QA'], [/punch|work.?order|defect|snag|fault/i, 'Foreman']];

/** A line for each type of the issues, and the discipline (or trade) when the issues have one. */
export function suggestTeams(topics: readonly FieldTopic[], table: IssueTable, isPrivate: (set: string, prop: string) => boolean): TeamRow[] {
  const count = new Map<string, number>();
  for (const t of topics) if (t.topicType) count.set(t.topicType, (count.get(t.topicType) ?? 0) + 1);
  const by = propertyFor(table, ['Discipline', 'Trade', 'Specialty', 'Speciality'], isPrivate);
  return [...count].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, LIMITS.teams).map(([type]) => {
    const team = ROLE_OF.find(([re]) => re.test(type))?.[1] ?? '';
    return { where: `type = '${type.replace(/'/g, "''")}'`, team, ...(by && team ? { by } : {}) };
  });
}

/** The first of these properties the issues have (its short name), never a private one. */
export function propertyFor(table: IssueTable, names: readonly string[], isPrivate: (set: string, prop: string) => boolean): string | null {
  const cols = table.columns().filter((c) => c.source === 'pset' && c.count > 0);
  for (const n of names) {
    const hit = cols.filter((c) => c.name.slice(c.name.indexOf('.') + 1).toLowerCase() === n.toLowerCase());
    const c = hit[0];
    if (c && !isPrivate(c.name.slice(0, c.name.indexOf('.')), c.name.slice(c.name.indexOf('.') + 1))) return hit.length === 1 ? c.name.slice(c.name.indexOf('.') + 1) : c.name;
  }
  return null;
}
