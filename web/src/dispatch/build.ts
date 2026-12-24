// The issues and the settings (config.ts) to a problem file: a team for each issue, what is left out and why, places, zones, minutes and the walks to
// fill. Pure; tested in tests/dispatch-core.test.ts. The file holds issue keys, titles, places, kinds and priorities: no descriptions, comments,
// assignees or names, and no private property.

import { canonicalJson } from '../config/canonical';
import { applyFilter } from '../issues/fieldFilter';
import type { FieldTopic } from '../issues/fieldTypes';
import { issueTable, isClosedStatus } from '../issues/issueTable';
import { SubsetError, levelNameOf, resolveNear, slugOf } from '../issues/issueSubset';
import { issueKey } from '../issues/overheadSince';
import { estimateOf } from '../issues/overheadWalk';
import { levelLadder } from '../issues/overheadWalk';
import { PROFORMA_MINUTES } from '../issues/overheadRoute';
import { priorityRank } from '../issues/priorityRank';
import { typesShownAs } from '../issues/typeWords';
import { UPDATE_SET } from '../issues/updateWords';
import { sha256HexSync } from '../ledger/sha256';
import type { SceneModel } from '../types';
import type { DispatchConfig } from './config';
import { DispatchError, MAX_JOBS, MAX_SLOTS, checkProblem } from './read';
import { waitsFor } from './site';
import { gridAngle } from './travel';
import { PROBLEM_FORMAT } from './types';
import type { ExcludedReason, Job, Level, Location, Problem, Slot, Team, Zone } from './types';

export interface BuildInput {
  topics: readonly FieldTopic[];
  scene: SceneModel;
  numberOf(t: FieldTopic): number;
  isPrivate(set: string, prop: string): boolean;
  modelName: string;
  /** Of the model file; left out when several files are open. */
  sha256?: string;
  /** The time of making (milliseconds). */
  now: number;
}

export interface Built {
  problem: Problem;
  /** The teams that have jobs, in the order they came up, with the number of jobs and the kinds of them. */
  teams: Array<{ id: string; label: string; jobs: number }>;
  zones: Array<{ label: string; jobs: number }>;
  kinds: Array<{ kind: string; jobs: number; minutes: number; ownEstimate: number }>;
  excluded: Array<{ reason: ExcludedReason; count: number }>;
  notes: string[];
}

export const EXCLUDED_TEXT: Record<ExcludedReason, string> = {
  closed: 'closed', no_position: 'no position in the model', reported_done: 'reported done', constrained: 'constrained', given_out: 'already given out', no_team: 'no team', no_zone: 'no zone',
  // the only other reason there is: a question from site that nobody answered
  other: 'question open',
};
export const PRIORITY_VALUE = (rank: number): number => (rank <= 1 ? 1000 : rank === 2 ? 100 : rank === 3 ? 10 : 1);

/** The minutes for each kind: today's table with the changes of the settings (a kind may be named by the word people see). */
export function minutesTable(changes: Readonly<Record<string, number>>): Record<string, number> {
  const out: Record<string, number> = { ...PROFORMA_MINUTES };
  for (const [k, m] of Object.entries(changes)) {
    const key = Object.keys(out).find((x) => x.toLowerCase() === k.trim().toLowerCase()) ?? typesShownAs(k)[0] ?? k.trim();
    out[key] = m;
  }
  return out;
}

class Ids {
  private readonly used = new Set<string>();
  private readonly of = new Map<string, string>();
  constructor(private readonly prefix: string) {}
  /** The same text gets the same id, two texts never share one. */
  get(text: string): string {
    let id = this.of.get(text);
    if (id) return id;
    const base = slugOf(text).toLowerCase() || this.prefix;
    id = base;
    for (let i = 2; this.used.has(id); i++) id = `${base}-${i}`;
    this.used.add(id); this.of.set(text, id);
    return id;
  }
}

const midnightPlus7 = (now: number): Date => { const d = new Date(now); d.setDate(d.getDate() + 1); d.setHours(7, 0, 0, 0); return d; };
const isoLocal = (d: Date): string => {
  const p = (n: number): string => String(Math.abs(n)).padStart(2, '0');
  const o = -d.getTimezoneOffset();
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}${o < 0 ? '-' : '+'}${p(Math.trunc(o / 60))}:${p(o % 60)}`;
};
const median = (v: number[]): number => { const s = [...v].sort((a, b) => a - b); return s[Math.floor((s.length - 1) / 2)]!; };
const r3 = (v: number): number => Math.round(v * 1000) / 1000;

export function buildProblem(input: BuildInput, c: DispatchConfig): Built {
  const { scene } = input;
  const topics = input.topics;
  const notes: string[] = [];
  const table = issueTable(topics, scene);
  const column = (name: string, what: string): ((i: number) => string | null) => {
    const col = table.columns().find((x) => x.name.toLowerCase() === name.toLowerCase() || (x.source === 'pset' && x.name.slice(x.name.indexOf('.') + 1).toLowerCase() === name.toLowerCase()));
    if (col?.source === 'pset' && input.isPrivate(col.name.slice(0, col.name.indexOf('.')), col.name.slice(col.name.indexOf('.') + 1))) throw new DispatchError(`${what}: "${name}" is a private property and does not go into a plan.`);
    const acc = table.accessor(name);
    if (!acc) return () => null;
    return (i) => { const v = acc(i); return v === null || String(v).trim() === '' ? null : String(v).trim().slice(0, 80); };
  };

  // ---- the team of each issue: the first line that matches
  if (!c.teams.length) throw new DispatchError('No line says who does what: give at least one team.');
  const teamOf = new Array<string | null>(topics.length).fill(null);
  const seen = new Array<boolean>(topics.length).fill(false);
  c.teams.forEach((row, n) => {
    const hit = applyFilter(table, row.where);
    if (hit.error) throw new DispatchError(`Line ${n + 1} of the teams: ${hit.error.bare}`);
    const by = row.by ? column(row.by, `Line ${n + 1} of the teams`) : null;
    for (const i of hit.rows) {
      if (seen[i]) continue;
      seen[i] = true;
      if (!row.team) continue;
      const v = by?.(i);
      teamOf[i] = v ? `${row.team} ${v}` : row.team;
    }
  });

  const disciplineOf = column('Discipline', 'Discipline');
  const zoneOf = column(c.zone_by, 'Zones');
  const ladder = levelLadder(scene.storeys ?? [], topics);
  const minutes = minutesTable(c.minutes);
  const teamIds = new Ids('team'), zoneIds = new Ids('zone');
  const excluded: NonNullable<Problem['excluded']> = [];
  const jobs: Job[] = [];
  const locations: Location[] = [];
  const zones = new Map<string, Zone>();
  const teams = new Map<string, Team & { jobs: number }>();
  const kinds = new Map<string, { jobs: number; minutes: number; ownEstimate: number }>();
  const factor = (label: string): number => Object.entries(c.walking.zones).find(([k]) => k.trim().toLowerCase() === label.toLowerCase())?.[1] ?? 1;
  const start0 = c.starts ? c.starts : isoLocal(midnightPlus7(input.now));
  const horizon = Date.parse(start0);
  const usedKeys = new Set<string>();

  topics.forEach((t, i) => {
    const n = input.numberOf(t);
    let key = issueKey(t);
    if (usedKeys.has(key)) key = t.guid;
    usedKeys.add(key);
    const out = (reason: ExcludedReason): void => { excluded.push({ issue: key, ...(n > 0 ? { number: n } : {}), reason }); };
    const ps = t.field?.psets;
    const reported = String(ps?.[UPDATE_SET]?.['Status'] ?? '');
    if (/^(closed|resolved|verified|cancel+ed)$/i.test(t.topicStatus.trim())) return out('closed');
    if (reported === 'Done' && /^(done|completed)$/i.test(t.topicStatus.trim())) return out('reported_done');
    if (isClosedStatus(t.topicStatus)) return out('closed');
    const waits = waitsFor(t);
    if (waits) return out(waits.reason);
    if (!t.pin) return out('no_position');
    const label = teamOf[i];
    if (!label || (c.divide === 'people' && peopleOf(c, label) === 0)) return out('no_team');
    const zone = zoneOf(i);
    if (c.divide === 'zones' && !zone) return out('no_zone');
    const team = teams.get(label) ?? { id: teamIds.get(label), label, jobs: 0 };
    team.jobs++;
    teams.set(label, team);
    let z: Zone | undefined;
    if (zone) {
      z = zones.get(zone);
      if (!z) { const f = factor(zone); z = { id: zoneIds.get(zone), label: zone, ...(f > 1 ? { access_factor: f } : {}) }; zones.set(zone, z); }
    }
    const e = estimateOf(t, { proforma: minutes, ...(c.estimate_from ? { estimateFrom: c.estimate_from } : {}) }, input.isPrivate);
    if (e.unreadable) notes.push(`#${n}: its estimate cannot be read, so the standard minutes are used.`);
    const kind = t.topicType || 'Issue';
    const k = kinds.get(kind) ?? { jobs: 0, minutes: 0, ownEstimate: 0 };
    k.jobs++; k.minutes += e.estimate.minutes; if (e.estimate.basis === 'issue') k.ownEstimate++;
    kinds.set(kind, k);
    const [x, y, h] = t.pin.position;
    const place: Location = { id: `at-${n > 0 ? n : `x${i}`}`, x: r3(x), y: r3(y), z: r3(h ?? 0), level: ladder.idOf(t), ...(z?.access_factor ? { access_factor: z.access_factor } : {}) };
    locations.push(place);
    const rank = priorityRank(t.priority);
    const due = t.dueDate ? Date.parse(/^\d{4}-\d\d-\d\d$/.test(t.dueDate.slice(0, 10)) ? `${t.dueDate.slice(0, 10)}${start0.slice(10)}` : t.dueDate) : NaN;
    const discipline = disciplineOf(i);
    jobs.push({
      id: key, ...(n > 0 ? { number: n } : {}), ...(t.title.trim() ? { title: t.title.trim().slice(0, 200) } : {}), kind, ...(discipline ? { discipline } : {}), team: team.id, location: place.id, ...(z ? { zone: z.id } : {}),
      work_minutes: e.estimate.minutes, work_basis: e.estimate.basis === 'issue' ? 'issue' : 'standard', priority: rank, value: PRIORITY_VALUE(rank),
      // wanted by the end of the shift of that day
      ...(Number.isFinite(due) ? { due: r3((due - horizon) / 60000 + c.shift_hours * 60) } : {}),
    });
  });
  if (!jobs.length) throw new DispatchError(`No issue is left to plan${excluded.length ? ` (${countText(excluded)})` : ''}.`);
  if (jobs.length > MAX_JOBS) throw new DispatchError(`${jobs.length} jobs are too many for one plan; at most ${MAX_JOBS}. Filter the issues first.`);

  // ---- where the walks start: the place given (and back to it), else the middle of the work with no way back
  let start: Location;
  let back = true;
  if (c.start) {
    let at;
    try { at = resolveNear(c.start, topics, scene); } catch (e) { if (e instanceof SubsetError) throw new DispatchError(`Start: ${e.message.replace(/^near: /, '')}`); throw e; }
    const p = at.position;
    start = { id: 'start', x: r3(p[0]), y: r3(p[1]), z: r3(p[2] ?? 0), level: ladder.idAt(at.level ? ladder.elevationOf(at.level) ?? p[2] : /^[^,;]*[,;][^,;]*$/.test(c.start) ? -Infinity : p[2]) };
  } else {
    const count = new Map<string, number>();
    for (const l of locations) count.set(l.level, (count.get(l.level) ?? 0) + 1);
    const level = [...count].sort((a, b) => b[1] - a[1])[0]![0];
    const on = locations.filter((l) => l.level === level);
    start = { id: 'start', x: median(on.map((l) => l.x)), y: median(on.map((l) => l.y)), z: median(on.map((l) => l.z)), level };
    back = false;
  }

  // ---- the walks to fill
  const slots: Slot[] = [];
  const base = { start: 'start', ...(back ? { end: 'start' } : {}), from_minute: 0, to_minute: r3(c.shift_hours * 60) };
  const slotIds = new Ids('walk');
  for (const t of teams.values()) {
    if (c.divide === 'people') {
      const n = peopleOf(c, t.label);
      for (let k = 1; k <= n; k++) slots.push({ id: slotIds.get(`${t.id}-${k}`), label: n > 1 ? `${t.label} ${k}` : t.label, teams: [t.id], ...base, ...(n > 1 ? { balance_group: t.id } : {}) });
    } else {
      for (const z of zones.values()) if (jobs.some((j) => j.team === t.id && j.zone === z.id)) slots.push({ id: slotIds.get(`${t.id}-${z.id}`), label: `${t.label}, ${z.label}`, teams: [t.id], zones: [z.id], ...base });
    }
  }
  if (slots.length > MAX_SLOTS) throw new DispatchError(`${slots.length} walks are too many for one plan; at most ${MAX_SLOTS}.`);

  const levels: Level[] = ladder.levels;
  const problem: Problem = {
    format: PROBLEM_FORMAT, id: '', ...(c.title ? { title: c.title } : {}), made: new Date(input.now).toISOString().replace(/\.\d+Z$/, 'Z'), horizon_start: start0,
    mode: c.divide === 'zones' ? 'zones' : 'assignees',
    model: { name: input.modelName, ...(input.sha256 && /^[0-9a-f]{64}$/.test(input.sha256) ? { sha256: input.sha256 } : {}) },
    levels, ...(zones.size ? { zones: [...zones.values()] } : {}), teams: [...teams.values()].map(({ id, label }) => ({ id, label })),
    locations: [start, ...locations], jobs, slots,
    travel: { method: 'formula', walk_speed: c.walking.speed, grid_angle: c.walking.grid_angle ?? gridAngle((scene.spatial?.grids ?? []).flatMap((g) => [...g.u, ...g.v])), access_factor: c.walking.access_factor, level_change_metres: c.walking.level_change_metres },
    rules: { priority_order: c.order, one_zone_per_slot: false },
    goals: goalsOf(c, slots.some((s) => s.balance_group)),
    ...(excluded.length ? { excluded } : {}),
  };
  problem.id = problemId(problem);
  checkProblem(problem);
  const zoneJobs = new Map<string, number>();
  for (const j of jobs) if (j.zone) zoneJobs.set(j.zone, (zoneJobs.get(j.zone) ?? 0) + 1);
  const byReason = new Map<ExcludedReason, number>();
  for (const e of excluded) byReason.set(e.reason, (byReason.get(e.reason) ?? 0) + 1);
  return {
    problem, notes,
    teams: [...teams.values()], zones: [...zones.values()].map((z) => ({ label: z.label, jobs: zoneJobs.get(z.id) ?? 0 })),
    kinds: [...kinds].map(([kind, v]) => ({ kind, ...v })).sort((a, b) => b.jobs - a.jobs || a.kind.localeCompare(b.kind)),
    excluded: [...byReason].map(([reason, count]) => ({ reason, count })).sort((a, b) => b.count - a.count),
  };
}

/** People of a team: the number of the settings, 1 when it names none. */
export function peopleOf(c: Pick<DispatchConfig, 'people'>, team: string): number {
  return Object.entries(c.people).find(([k]) => k.trim().toLowerCase() === team.toLowerCase())?.[1] ?? 1;
}

/** The two goals a planner chooses from (section 2, step 4). Work left out is always settled first; evenness only counts where a team has several people. */
export function goalsOf(c: Pick<DispatchConfig, 'goal'>, balanced: boolean): Problem['goals'] {
  const first = { goal: 'unserved_value', tier: 1 } as const;
  if (c.goal === 'options' && balanced) return { approach: 'pareto', max_plans: 5, max_seconds: 60, seed: 1, terms: [first, { goal: 'walk_minutes' }, { goal: 'imbalance_minutes' }] };
  return { approach: 'tiers', max_seconds: 60, seed: 1, terms: [first, { goal: 'walk_minutes', tier: 2, weight: 1 }, ...(balanced ? [{ goal: 'imbalance_minutes', tier: 2, weight: 0.25 } as const] : [])] };
}

/** The id is made from the content, so the same problem made again has the same id and a changed one never fits an old solution. */
export const problemId = (p: Problem): string => `XDP-${sha256HexSync(canonicalJson({ ...p, id: '', made: '' })).slice(0, 16)}`;

/** "closed 3, no team 2". */
export function countText(list: ReadonlyArray<{ reason: ExcludedReason }>): string {
  const n = new Map<ExcludedReason, number>();
  for (const e of list) n.set(e.reason, (n.get(e.reason) ?? 0) + 1);
  return [...n].sort((a, b) => b[1] - a[1]).map(([r, k]) => `${EXCLUDED_TEXT[r]} ${k}`).join(', ');
}
