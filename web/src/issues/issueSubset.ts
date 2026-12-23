// Subsets of an issue list for the overhead export (`issues.overhead`, `issues.overheadBatch`): the `where` query, proximity
// (`near` + `radius`), grouping (`splitBy`), file names and the job list. Pure; tested in tests/issues-subset.test.ts.
//
//   where     the issue query language (Type = 'RFI' AND Priority IN ('High', 'Critical'), Level = 'Deck', unit = '20', Field.Area = 'North')
//   near      an issue (#12, ABC-123, a title, a guid), an element (tag, name, GlobalId) or a point "x,y,z" / "x,y" (IFC metres)
//   radius    metres in plan (the plan distance of the pins); sameLevel keeps the level of the reference only
//   splitBy   level | unit | part | cell | type | priority | status | <Set.Prop>: one group per value (task: one sheet per task of `dispatch`, overheadDispatch.ts)

import { displayModelName } from './modelTitle';
import type { Vec3 } from '../bcf/model';
import type { SceneModel } from '../types';
import { applyFilter } from './fieldFilter';
import type { FieldTopic } from './fieldTypes';
import { issueTable } from './issueTable';
import { levelBands } from './overheadRegion';
import { RefError, distanceBetween, resolveRef } from './relations';

export interface SubsetSpec {
  /** The chosen issues: pin numbers (`12`, `#12`), external ids or guids. The other fields then narrow this list (the multi-selection of the Issues list). */
  ids?: readonly string[];
  where?: string;
  near?: string;
  radius?: number;
  sameLevel?: boolean;
}

export interface Subset {
  topics: FieldTopic[];
  /** The subset in words ("Priority = 'High'; within 15 m of Pump P-101 in plan"), empty for no subset. */
  text: string;
  /** The centre of the proximity, IFC frame, when `near` was given. */
  centre: Vec3 | null;
}

/** An Error whose message is the sentence to show (the operator turns it into `bad_params`). */
export class SubsetError extends Error {}

const NUM = '[-+]?(?:\\d+\\.?\\d*|\\.\\d+)(?:e[-+]?\\d+)?';
const POINT = new RegExp(`^\\s*(${NUM})\\s*[,;]\\s*(${NUM})(?:\\s*[,;]\\s*(${NUM}))?\\s*$`, 'i');

const levelAt = (scene: SceneModel | null, z: number): string | null => scene ? levelBands(scene).find((b) => z >= b.lo && z < b.hi)?.name ?? null : null;

/** The level of an issue: its own, else the storey its pin height falls in; null when it has neither. */
export const levelNameOf = (t: FieldTopic, scene: SceneModel | null): string | null => t.field?.level?.name ?? (t.pin ? levelAt(scene, t.pin.position[2]) : null);

/** The centre of a `near` text: a point, an issue or an element. Throws SubsetError. */
export function resolveNear(near: string, topics: readonly FieldTopic[], scene: SceneModel | null): { position: Vec3; label: string; level: string | null } {
  const pt = POINT.exec(near);
  if (pt) {
    const x = Number(pt[1]);
    const y = Number(pt[2]);
    const z = pt[3] !== undefined ? Number(pt[3]) : null;
    return { position: [x, y, z ?? 0], label: `${x}, ${y}${z !== null ? `, ${z}` : ''}`, level: z !== null ? levelAt(scene, z) : null };
  }
  try {
    const ref = resolveRef(near, issueTable(topics, scene), scene);
    if (!ref.position) throw new SubsetError(`near: ${ref.label} has no pin position`);
    const lv = ref.value('level');
    return { position: ref.position, label: ref.label, level: typeof lv === 'string' ? lv : null };
  } catch (e) {
    if (e instanceof RefError) throw new SubsetError(`near: ${e.message}`);
    throw e;
  }
}

/** The issues of `topics` that pass `where` and `near`. No spec: all of them. Throws SubsetError. */
export function subsetTopics(topics: readonly FieldTopic[], scene: SceneModel | null, spec: SubsetSpec): Subset {
  const parts: string[] = [];
  let out = [...topics];
  let centre: Vec3 | null = null;
  const ids = (spec.ids ?? []).map((x) => String(x).trim()).filter(Boolean);
  if (spec.ids !== undefined) {
    if (!ids.length) throw new SubsetError('ids: give at least one issue number, such as ["12", "#15"]');
    const nums = new Set<number>();
    const keys = new Set<string>();
    for (const id of ids) {
      const m = /^#?(\d+)$/.exec(id);
      if (m) nums.add(Number(m[1])); else keys.add(id.toLowerCase());
    }
    out = out.filter((t) => (t.pinNumber !== undefined && nums.has(t.pinNumber)) || keys.has(t.guid.toLowerCase()) || (!!t.field?.externalId && keys.has(t.field.externalId.toLowerCase())));
    parts.push(`${out.length} chosen issue${out.length === 1 ? '' : 's'}`);
  }
  const where = (spec.where ?? '').trim();
  if (where) {
    const hit = applyFilter(issueTable(topics, scene), where);
    if (hit.error) throw new SubsetError(`where: ${hit.error.bare}`);
    const keep = new Set(hit.rows);
    const chosen = new Set(out.map((t) => t.guid));
    out = topics.filter((t, i) => keep.has(i) && chosen.has(t.guid));
    parts.push(where);
  }
  const near = (spec.near ?? '').trim();
  if (near) {
    if (!(typeof spec.radius === 'number' && spec.radius > 0 && Number.isFinite(spec.radius))) throw new SubsetError('radius: near needs a radius in metres greater than 0, such as radius=15');
    // the reference is looked up among all issues, so that #12 works even when `where` leaves it out
    const ref = resolveNear(near, topics, scene);
    centre = ref.position;
    const r = spec.radius;
    out = out.filter((t) => !!t.pin && distanceBetween(t.pin.position, ref.position, true) <= r);
    let words = `within ${r} m of ${ref.label} in plan`;
    if (spec.sameLevel) {
      if (!ref.level) throw new SubsetError(`sameLevel: ${ref.label} has no level; give near as an issue or element with a level, or a point with a height ("x,y,z")`);
      const want = ref.level.toLowerCase();
      out = out.filter((t) => (levelNameOf(t, scene) ?? '').toLowerCase() === want);
      words += `, level ${ref.level}`;
    }
    parts.push(words);
  } else if (spec.sameLevel) throw new SubsetError('sameLevel: needs near');
  return { topics: out, text: parts.join('; '), centre };
}

// ---------------------------------------------------------------- groups

export interface Group {
  /** The value, "none" for issues without one. */
  key: string;
  /** For titles: "Level Deck", "Priority High". */
  label: string;
  /** Safe for a file name. */
  slug: string;
  topics: FieldTopic[];
}

export const SPLIT_NAMES = ['level', 'unit', 'part', 'cell', 'type', 'priority', 'status'] as const;

/** A safe file name part: letters, digits, dot, dash; at most 40 characters. */
export const slugOf = (s: string): string => s.replace(/[^\w.-]+/g, '-').replace(/_/g, '-').replace(/^-+|-+$/g, '').replace(/-{2,}/g, '-').slice(0, 40) || 'x';

const PRIORITY_RANK = ['critical', 'high', 'major', 'medium', 'normal', 'low', 'minor'];

/** Group issues by a column. Order: level by elevation, priority by weight, others by name; "none" last. Throws SubsetError for an unknown column. */
export function groupTopics(topics: readonly FieldTopic[], scene: SceneModel | null, splitBy: string): Group[] {
  const col = splitBy.trim();
  if (!col) throw new SubsetError('splitBy: give level, unit, part, cell, type, priority, status or a property such as Field.Area');
  const table = issueTable(topics, scene);
  const low = col.toLowerCase();
  const name = low === 'storey' ? 'level' : low === 'topictype' ? 'type' : low === 'topicstatus' ? 'status' : (SPLIT_NAMES as readonly string[]).includes(low) ? low : col;
  const acc = table.accessor(name);
  if (!acc) {
    const props = table.columns().filter((c) => c.source === 'pset').map((c) => c.name).slice(0, 6);
    throw new SubsetError(`splitBy: no issue column "${col}". Use ${SPLIT_NAMES.join(', ')}${props.length ? ` or a property such as ${props.join(', ')}` : ''}`);
  }
  const lead = name === 'level' ? 'Level' : name === 'unit' ? 'Unit' : name === 'part' ? 'Part' : name === 'cell' ? 'Cell' : name === 'type' ? 'Type' : name === 'priority' ? 'Priority' : name === 'status' ? 'Status' : name;
  const by = new Map<string, FieldTopic[]>();
  topics.forEach((t, i) => {
    const v = acc(i);
    const key = v === null || v === '' ? 'none' : String(v);
    const l = by.get(key);
    if (l) l.push(t); else by.set(key, [t]);
  });
  const elev = new Map<string, number>();
  if (name === 'level') for (const t of topics) if (t.field?.level) { if (t.field.level.elevation !== undefined) elev.set(t.field.level.name, t.field.level.elevation); };
  if (name === 'level' && scene) for (const b of levelBands(scene)) if (!elev.has(b.name)) elev.set(b.name, b.elevation);
  const rank = (k: string): number => (name === 'priority' ? (PRIORITY_RANK.indexOf(k.toLowerCase()) + 1 || 99) : 0);
  const keys = [...by.keys()].sort((a, b) => {
    if (a === 'none' || b === 'none') return a === 'none' ? (b === 'none' ? 0 : 1) : -1;
    if (name === 'level') { const d = (elev.get(a) ?? Infinity) - (elev.get(b) ?? Infinity); if (d) return d; }
    const d = rank(a) - rank(b);
    return d || a.localeCompare(b, undefined, { numeric: true });
  });
  return keys.map((key) => ({ key, label: key === 'none' ? `${lead}: none` : `${lead} ${key}`, slug: key === 'none' ? `no-${slugOf(lead.toLowerCase())}` : slugOf(name === 'level' ? key.replace(/\s*[+-]\d+(\.\d+)?\s*m?$/, '') || key : key), topics: by.get(key)! }));
}

// ---------------------------------------------------------------- file names

export interface NameParts { model: string; region: string; group?: string; look: string; job?: string; n?: number; split?: string }

/** One name for the file name: a federation of several files is named by the first and the count, never cut in the middle of the second name. */
const modelSlug = (m: string): string => {
  const names = displayModelName(m).split(',').map((x) => x.trim()).filter(Boolean);
  return slugOf(names.length > 1 ? `${names[0]}-and-${names.length - 1}-more` : names[0] ?? m);
};

/**
 * The file name. Default for one file: `<model>-issues-<region>.<ext>` (the name the operator always wrote); for a group or a job:
 * `<model>-<job>-<group>-<look>.<ext>`. `template` may use {model} {region} {group} {look} {job} {split} {n}; the extension is added when it has none.
 */
export function fileNameOf(p: NameParts, ext: 'svg' | 'html', template?: string): string {
  const m = modelSlug(p.model);
  const vars: Record<string, string> = { model: m, region: slugOf(p.region), group: p.group ? slugOf(p.group) : '', look: slugOf(p.look), job: p.job ? slugOf(p.job) : '', split: p.split ? slugOf(p.split) : '', n: p.n !== undefined ? String(p.n) : '' };
  let base: string;
  if (template && template.trim()) {
    base = template.replace(/\{(\w+)\}/g, (_, k: string) => {
      if (!(k in vars)) throw new SubsetError(`fileName: unknown field {${k}}; the fields are ${Object.keys(vars).map((x) => `{${x}}`).join(' ')}`);
      return vars[k]!;
    });
    base = base.replace(/[\\/:*?"<>|\s]+/g, '-').replace(/\.{2,}/g, '.').replace(/-{2,}/g, '-').replace(/^[-.]+|[-]+$/g, '');
    if (!base) throw new SubsetError('fileName: the template gives an empty name');
    base = base.replace(/\.(svg|html)$/i, '');
  } else if (p.group || p.job) {
    base = [m, p.job ? vars['job'] : '', p.group ? vars['group'] : '', vars['look']].filter(Boolean).join('-');
  } else base = `${m}-issues-${vars['region']}`;
  return `${base}.${ext}`;
}

/** Make a name unique among `taken` ("a.html", "a-2.html", ...), and record it. */
export function uniqueName(name: string, taken: Set<string>): string {
  let n = name;
  const dot = name.lastIndexOf('.');
  for (let i = 2; taken.has(n.toLowerCase()); i++) n = `${name.slice(0, dot)}-${i}${name.slice(dot)}`;
  taken.add(n.toLowerCase());
  return n;
}

// ---------------------------------------------------------------- jobs

export interface Job {
  name?: string;
  /** The chosen issues (pin numbers, external ids or guids), see SubsetSpec. */
  ids?: string[];
  where?: string;
  region?: string;
  /** A plan rectangle on top of the region, IFC metres: "x0,y0,x1,y1" or four numbers. */
  bbox?: string | number[];
  /** An area between grid lines: "A-C/1-4". */
  grid?: string;
  near?: string;
  radius?: number;
  sameLevel?: boolean;
  splitBy?: string;
  /** Dispatch: a where filter or a list of issue numbers that picks the task issues; the others of the subset near a task are opportunistic (overheadDispatch.ts). */
  dispatch?: string;
  /** Dispatch: metres in plan round a task (default 15), and `same` (default) or `all` levels. */
  dispatchRadius?: number;
  dispatchLevels?: string;
  /** Dispatch: every other issue of the subset is if time, at any distance. */
  dispatchAll?: boolean;
  /** Dispatch: `walk` (default) or `distance`, and for walk the times, see issues.overhead. */
  dispatchOrder?: string;
  proforma?: string;
  estimateFrom?: string;
  walkSpeed?: number;
  timeBudget?: number;
  look?: string;
  format?: 'svg' | 'html';
  gps?: boolean;
  props?: string[];
  title?: string;
  fileName?: string;
  cut?: number;
  /** Command line, with --render: draw the 3D pictures and the PNG files (see issues.overhead). */
  render?: boolean;
  area?: boolean;
  png?: boolean;
  width?: number;
  height?: number;
  scale?: number;
  shots?: boolean;
  shotLimit?: number;
  /** HTML: the starting layout of the page, see issues.overhead. */
  panes?: string;
  panel?: string;
  /** HTML: embed the photos of the issues, see issues.overhead. */
  photos?: boolean;
  /** HTML: carry field progress capture (activities near each pin), see issues.overhead. */
  progress?: boolean;
  /** HTML: crews mark issues done or constrained, see issues.overhead. */
  updates?: boolean;
  /** HTML with gps: the radius in metres the Nearby mode starts with, see issues.overhead. */
  nearby?: number;
  /** HTML with gps: the pin number the page starts in Nearby on, see issues.overhead. */
  nearPin?: number;
  /** With since: only the new and changed issues on the page, see issues.overhead. */
  changedOnly?: boolean;
}

const JOB_KEYS: Record<string, 'string' | 'number' | 'boolean' | 'strings' | 'bbox'> = {
  name: 'string', bbox: 'bbox', grid: 'string', ids: 'strings', captions: 'strings', compass: 'boolean', headingUp: 'boolean', nearbyMode: 'boolean', marks: 'boolean', where: 'string', region: 'string', near: 'string', radius: 'number', sameLevel: 'boolean', splitBy: 'string', dispatch: 'string', dispatchRadius: 'number', dispatchLevels: 'string', dispatchAll: 'boolean', dispatchOrder: 'string', proforma: 'string', estimateFrom: 'string', walkSpeed: 'number', timeBudget: 'number', look: 'string',
  format: 'string', gps: 'boolean', props: 'strings', title: 'string', fileName: 'string', cut: 'number',
  render: 'boolean', area: 'boolean', png: 'boolean', width: 'number', height: 'number', scale: 'number', shots: 'boolean', shotLimit: 'number',
  panes: 'string', panel: 'string', photos: 'boolean', progress: 'boolean', updates: 'boolean', nearby: 'number', nearPin: 'number', changedOnly: 'boolean', model3d: 'string', model3dRadius: 'number', gridLines: 'boolean', units: 'boolean', cells: 'boolean', areaCamera: 'string',
};

export const MAX_JOBS = 200;

/**
 * The jobs of a job file: an array of jobs, or `{ "jobs": [...], "defaults": {...} }` where each job takes the defaults it does not set.
 * Throws SubsetError with the position (`jobs[2].radius: expected number`).
 */
export function parseJobs(text: string | unknown): Job[] {
  let doc: unknown = text;
  if (typeof text === 'string') {
    try { doc = JSON.parse(text); } catch (e) { throw new SubsetError(`the job file is not JSON: ${e instanceof Error ? e.message : 'error'}`); }
  }
  const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
  let list: unknown = doc;
  let defaults: Record<string, unknown> = {};
  if (isObj(doc)) {
    if (!Array.isArray(doc['jobs'])) throw new SubsetError('the job file is a list of jobs, or { "jobs": [...], "defaults": {...} }');
    list = doc['jobs'];
    if (doc['defaults'] !== undefined) {
      if (!isObj(doc['defaults'])) throw new SubsetError('defaults: expected an object');
      defaults = doc['defaults'];
    }
  }
  if (!Array.isArray(list)) throw new SubsetError('the job file is a list of jobs, or { "jobs": [...], "defaults": {...} }');
  if (!list.length) throw new SubsetError('the job file has no jobs');
  if (list.length > MAX_JOBS) throw new SubsetError(`jobs: more than ${MAX_JOBS} jobs`);
  return list.map((raw, i) => {
    if (!isObj(raw)) throw new SubsetError(`jobs[${i}]: expected an object`);
    const merged: Record<string, unknown> = { ...defaults, ...raw };
    const job: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(merged)) {
      const kind = JOB_KEYS[k];
      if (!kind) throw new SubsetError(`jobs[${i}].${k}: unknown job field; the fields are ${Object.keys(JOB_KEYS).join(', ')}`);
      const ok = kind === 'bbox' ? typeof v === 'string' || (Array.isArray(v) && v.length === 4 && v.every((x) => typeof x === 'number')) : kind === 'strings' ? Array.isArray(v) && v.every((x) => typeof x === 'string') : typeof v === kind && (kind !== 'number' || Number.isFinite(v));
      if (!ok) throw new SubsetError(`jobs[${i}].${k}: expected ${kind === 'strings' ? 'a list of texts' : kind === 'bbox' ? '"x0,y0,x1,y1" or four numbers' : kind}`);
      job[k] = v;
    }
    if (job['format'] !== undefined && job['format'] !== 'svg' && job['format'] !== 'html') throw new SubsetError(`jobs[${i}].format: svg or html`);
    return job as Job;
  });
}
