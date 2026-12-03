// Field import, step 4: turn the mapped rows into topics (design 4.3, 4.4 steps 6 and 7, section 3). Pure: no DOM, no viewer.
// `planImport` makes no change anywhere: it returns the topics to create and the changed copies of existing ones, ready for
// `FieldHost.adopt`. The async variant slices 2,000 rows per step and yields between slices.

import { enuOf, enuToViewer } from '../map/geo';
import type { Georef } from '../map/geo';
import { ifcToViewer, viewerToIfc } from '../bcf/model';
import type { Vec3 } from '../bcf/model';
import type { ElementId, SceneModel } from '../types';
import type {
  FieldTemplate, FieldTopic, FieldValue, ImportCounts, ImportError, ImportOptions, ImportPlan, ImportTarget, IssueAnchor, IssueField, IssueLevel,
  IssuePsets, LengthUnit, LevelSource, ParsedImport, PlannedRow, RawRow, TagScan, TagSource,
} from './fieldTypes';
import { IMPORT_LIMITS, yieldToUi } from './importParse';
import { cleanName, numOf } from './importMap';
import { locationOfTopic, refreshedLocation } from './fieldLocation';
import type { IssueLocator } from './fieldLocation';
import { levelOfElement, levelOfText, levelOfZ } from './fieldLevel';
import { modelTagSource, normaliseTag } from './tagIndex';
import type { TagScanX } from './tagIndex';

export const UNIT_TO_METRE: Readonly<Record<LengthUnit, number>> = { m: 1, mm: 0.001, ft: 0.3048 };
/** A point farther than this outside the model bounds is an error for its row. */
export const OUTSIDE_METRES = 500;
/** Nearest candidate must be within this distance for `tag+xyz`. */
export const NEAR_METRES = 5;
const MAX_CANDIDATES = 8;
const ONE_METRE_ABOVE = 1;

export const dedupeKey = (source: string, externalId: string): string => `${source.trim().toLowerCase()}\u0000${externalId.trim().toLowerCase()}`;
export const toViewerPoint = (ifc: Vec3, shift: Vec3): Vec3 => ifcToViewer(ifc, shift);

// ---------------------------------------------------------------- level

export interface LevelQuery {
  text?: string;
  elementGuid?: string;
  /** IFC project coordinates. */
  position?: Vec3;
}
/** Derives a level (design section 3): by file text, by anchor element, by pin height (piece A's fieldLevel). */
export type LevelFn = (q: LevelQuery) => IssueLevel | null;

export function levelFn(model: SceneModel | null): LevelFn {
  return (q) => {
    if (q.text) return (model ? levelOfText(model.storeys, q.text) : null) ?? { name: q.text.trim().slice(0, 200), source: 'import' };
    if (!model || !model.storeys.length) return null;
    if (q.elementGuid) {
      const e = levelOfElement(model, q.elementGuid);
      if (e) return e;
    }
    return q.position ? levelOfZ(model.storeys, q.position[2]) : null;
  };
}

// ---------------------------------------------------------------- context

export interface PlanCtx {
  /** Topics already in scope (for dedupe). */
  topics: readonly FieldTopic[];
  model: SceneModel | null;
  georef: Georef | null;
  level: LevelFn;
  author: string;
  now: Date;
  newGuid(): string;
  nextPinNumber(): number;
  templates: readonly FieldTemplate[];
  /** Overrides the element source (tests); default is the model. */
  tags?: TagSource;
  /** The computed partitions: every created or updated issue gets `field.location` (the level stays the storey authority). */
  locator?: IssueLocator;
}

export interface ImportPlanX extends ImportPlan {
  /** Rows whose level text matched no storey (kept as text). */
  levelNotInModel: number;
  /** Level source of every created or updated topic. */
  levels: Record<LevelSource | 'none', number>;
}

// ---------------------------------------------------------------- tags of the import

const mappedColumns = (options: ImportOptions, target: ImportTarget): string[] =>
  options.mapping.filter((m) => (typeof target === 'string' ? m.target === target : typeof m.target === 'object' && m.target.pset === target.pset && m.target.prop === target.prop)).map((m) => m.column);

/** The tag cells of the import (distinct, trimmed), for the scan. */
export function tagsOf(parsed: ParsedImport, options: ImportOptions): string[] {
  const col = mappedColumns(options, 'tag')[0];
  if (!col) return [];
  const seen = new Set<string>();
  for (const r of parsed.rows) {
    const t = (r.cells[col] ?? '').trim();
    if (t) seen.add(t);
  }
  return [...seen];
}

// ---------------------------------------------------------------- cell readers

function isoDate(s: string): string | null {
  const t = s.trim();
  if (/^\d{4}-\d{2}-\d{2}([T ].*)?$/.test(t)) {
    const d = new Date(t.length === 10 ? `${t}T00:00:00Z` : t.replace(' ', 'T'));
    return Number.isNaN(d.getTime()) ? null : t.length === 10 ? `${t}T00:00:00Z` : t;
  }
  const m = /^(\d{1,2})[./](\d{1,2})[./](\d{2}|\d{4})$/.exec(t);
  if (!m) return null;
  const a = Number(m[1]), b = Number(m[2]);
  const y = m[3]!.length === 2 ? 2000 + Number(m[3]) : Number(m[3]);
  // `1.12.2026` is day first; `12/1/2026` is month first (US) unless the first number cannot be a month
  const [day, mon] = t.includes('.') || a > 12 ? [a, b] : [b, a];
  if (mon < 1 || mon > 12 || day < 1 || day > 31) return null;
  return `${String(y).padStart(4, '0')}-${String(mon).padStart(2, '0')}-${String(day).padStart(2, '0')}T00:00:00Z`;
}

function typed(raw: string, kind: string | undefined): { value: FieldValue } | { error: string } {
  if (kind === 'number') { const n = numOf(raw); return Number.isFinite(n) ? { value: n } : { error: 'not a number' }; }
  if (kind === 'boolean') {
    if (/^(true|yes|ja|y|x|1)$/i.test(raw)) return { value: true };
    if (/^(false|no|nein|n|0)$/i.test(raw)) return { value: false };
    return { error: 'not yes or no' };
  }
  if (kind === 'date') { const d = isoDate(raw); return d ? { value: d } : { error: 'not a date' }; }
  return { value: raw };
}

const GUID22 = /^[0-9A-Za-z_$]{22}$/;
const finite = (n: number): boolean => Number.isFinite(n);

// ---------------------------------------------------------------- the run

class PlanRun {
  readonly rows: PlannedRow[] = [];
  readonly create: FieldTopic[] = [];
  readonly update: FieldTopic[] = [];
  readonly errors: ImportError[] = [];
  readonly counts: ImportCounts = { rows: 0, created: 0, updated: 0, duplicatesInFile: 0, errors: 0, byTag: 0, byTagXyz: 0, ambiguous: 0, byXyz: 0, byLatLon: 0, unplaced: 0, notInFile: 0 };
  levelNotInModel = 0;
  private readonly col: Partial<Record<Exclude<ImportTarget, 'ignore' | { pset: string; prop: string }>, string>> = {};
  private readonly persons: string[] = [];
  private readonly psetCols: Array<{ column: string; set: string; prop: string }> = [];
  private readonly labelCols: string[] = [];
  private readonly existing = new Map<string, FieldTopic>();
  private readonly seen = new Set<string>();
  private readonly defs = new Map<string, string>();
  private readonly src: TagSource | null;
  private readonly shift: Vec3;
  private readonly lo: Vec3 | null;
  private readonly hi: Vec3 | null;
  private readonly factor: number;
  private pin: number;
  private readonly srcKey: string;

  constructor(private readonly parsed: ParsedImport, private readonly o: ImportOptions, private readonly scan: TagScan | null, private readonly ctx: PlanCtx) {
    for (const m of o.mapping) {
      if (m.target === 'ignore') continue;
      if (m.target === 'person') this.persons.push(m.column);
      else if (m.target === 'labels') this.labelCols.push(m.column);
      else if (typeof m.target === 'object') this.psetCols.push({ column: m.column, set: m.target.pset, prop: m.target.prop });
      else if (!(m.target in this.col)) this.col[m.target] = m.column;
    }
    for (const t of ctx.templates) for (const p of t.props) this.defs.set(`${t.name}\u0000${p.name}`, p.kind);
    this.srcKey = o.source.trim().toLowerCase();
    for (const t of ctx.topics) {
      const f = t.field;
      if (f?.source && f.externalId && f.source.trim().toLowerCase() === this.srcKey) this.existing.set(dedupeKey(f.source, f.externalId), t);
    }
    this.src = ctx.tags ?? (ctx.model ? modelTagSource(ctx.model) : null);
    this.shift = (ctx.model?.originShift as Vec3 | undefined) ?? [0, 0, 0];
    this.factor = UNIT_TO_METRE[o.unit] ?? 1;
    let lo: Vec3 | null = null, hi: Vec3 | null = null;
    if (this.src && this.src.size > 0) {
      lo = [Infinity, Infinity, Infinity];
      hi = [-Infinity, -Infinity, -Infinity];
      for (let i = 0; i < this.src.size; i++) {
        const c = this.src.centre(i);
        for (let k = 0; k < 3; k++) { if (c[k]! < lo[k]!) lo[k] = c[k]!; if (c[k]! > hi[k]!) hi[k] = c[k]!; }
      }
    }
    this.lo = lo;
    this.hi = hi;
    this.pin = ctx.nextPinNumber();
    this.counts.rows = parsed.rows.length;
    for (const e of parsed.errors) this.error(e.row, undefined, e.problem);
  }

  private error(row: number, column: string | undefined, problem: string): void {
    this.errors.push({ row, ...(column ? { column } : {}), problem });
    this.counts.errors++;
  }

  private cell(r: RawRow, key: keyof PlanRun['col']): string {
    const c = this.col[key];
    return c ? (r.cells[c] ?? '').trim() : '';
  }
  private num(r: RawRow, key: 'x' | 'y' | 'z' | 'lat' | 'lon' | 'elevation', scaled: boolean): number | null {
    const s = this.cell(r, key);
    if (!s) return null;
    const n = numOf(s);
    if (!finite(n)) { this.error(r.row, this.col[key], 'not a number'); return NaN; }
    return scaled ? n * this.factor : n;
  }

  private outside(p: Vec3): boolean {
    if (!this.lo || !this.hi) return false;
    for (let k = 0; k < 3; k++) if (p[k]! < this.lo[k]! - OUTSIDE_METRES || p[k]! > this.hi[k]! + OUTSIDE_METRES) return true;
    return false;
  }
  private midZ(): number { return this.lo && this.hi ? (this.lo[2] + this.hi[2]) / 2 : 0; }

  run(from: number, to: number): void {
    const rows = this.parsed.rows;
    for (let i = from; i < Math.min(to, rows.length); i++) this.row(rows[i]!);
  }

  private row(r: RawRow): void {
    const o = this.o;
    const externalId = this.cell(r, 'externalId');
    const key = externalId ? dedupeKey(o.source, externalId) : '';
    if (key) {
      if (this.seen.has(key)) {
        this.counts.duplicatesInFile++;
        this.error(r.row, this.col.externalId, 'duplicate in file: first row wins');
        this.rows.push({ row: r.row, outcome: 'skip-duplicate', externalId, anchor: { how: 'none' } });
        return;
      }
      this.seen.add(key);
    }
    const prior = key ? this.existing.get(key) : undefined;

    // coordinates
    const x = this.num(r, 'x', true), y = this.num(r, 'y', true), z = this.num(r, 'z', true), elev = this.num(r, 'elevation', true);
    const lat = this.num(r, 'lat', false), lon = this.num(r, 'lon', false);
    const bad = [x, y, z, elev, lat, lon].some((v) => v !== null && Number.isNaN(v));

    // anchor
    const tag = this.cell(r, 'tag');
    const guidCell = this.cell(r, 'globalId');
    const a = this.anchor(r, tag, guidCell, x, y, z, elev, lat, lon, bad);
    if (a.error) {
      this.error(r.row, undefined, a.error);
      this.rows.push({ row: r.row, outcome: 'error', externalId, anchor: a.anchor, reason: a.error });
      return;
    }

    // level: manual keeps; the file; the element; z
    const levelText = this.cell(r, 'level');
    let level: IssueLevel | null;
    if (prior?.field?.level?.source === 'manual') level = prior.field.level;
    else if (levelText) {
      level = this.ctx.level({ text: levelText }) ?? { name: levelText, source: 'import' };
      if (level.elevation === undefined) this.levelNotInModel++; // a storey match carries its elevation (not every storey has a GlobalId)
    } else if (a.elementGuid) level = this.ctx.level({ elementGuid: a.elementGuid });
    else level = a.position ? this.ctx.level({ position: a.position }) : null;

    // field block
    const psets: IssuePsets = {};
    for (const pc of this.psetCols) {
      const raw = (r.cells[pc.column] ?? '').trim();
      if (!raw) continue;
      const set = cleanName(pc.set), prop = cleanName(pc.prop);
      if (!set || !prop) continue;
      const t = typed(raw, this.defs.get(`${pc.set}\u0000${pc.prop}`));
      if ('error' in t) { this.error(r.row, pc.column, t.error); continue; }
      (psets[set] ??= {})[prop] = t.value;
    }
    const title = this.cell(r, 'title') || `${this.cell(r, 'type') || o.defaultType}${externalId ? ` ${externalId}` : ` row ${r.row}`}`;
    const description = this.cell(r, 'description').slice(0, IMPORT_LIMITS.descriptionChars);
    const type = this.cell(r, 'type');
    const priority = this.cell(r, 'priority');
    const statusRaw = this.cell(r, 'status');
    let due: string | undefined;
    const dueRaw = this.cell(r, 'dueDate');
    if (dueRaw) { const d = isoDate(dueRaw); if (d) due = d; else this.error(r.row, this.col.dueDate, 'not a date'); }
    const labels: string[] = [];
    for (const c of this.labelCols) for (const l of (r.cells[c] ?? '').split(/[;,|]/)) if (l.trim()) labels.push(l.trim().slice(0, IMPORT_LIMITS.cellChars));
    const person = o.keepPeople ? this.persons.map((c) => (r.cells[c] ?? '').trim()).find(Boolean) : undefined;

    const iso = this.ctx.now.toISOString();
    let topic: FieldTopic;
    if (prior) {
      const f: IssueField = { ...prior.field, source: o.source, externalId };
      const keepPin = prior.field?.anchor?.how === 'manual';
      if (!keepPin) f.anchor = a.anchor;
      if (level) f.level = level;
      if (Object.keys(psets).length) {
        const merged: IssuePsets = {};
        for (const [s, p] of Object.entries(prior.field?.psets ?? {})) merged[s] = { ...p };
        for (const [s, p] of Object.entries(psets)) merged[s] = { ...(merged[s] ?? {}), ...p };
        f.psets = merged;
      }
      topic = { ...prior, title, topicType: type || prior.topicType, modifiedDate: iso, modifiedAuthor: this.ctx.author, field: f };
      if (description) topic.description = description;
      if (priority) topic.priority = priority;
      if (due) topic.dueDate = due;
      if (labels.length) topic.labels = [...new Set([...prior.labels, ...labels])];
      if (statusRaw && o.updateStatus) topic.topicStatus = statusRaw;
      if (person) topic.assignedTo = person;
      if (!keepPin) {
        if (a.position) topic.pin = this.pinOf(a.position, a.elementGuid);
        else delete topic.pin;
      }
      this.locate(topic);
      this.update.push(topic);
      this.counts.updated++;
    } else {
      const f: IssueField = { source: o.source, anchor: a.anchor };
      if (externalId) f.externalId = externalId;
      if (level) f.level = level;
      if (Object.keys(psets).length) f.psets = psets;
      const guid = this.ctx.newGuid();
      topic = {
        guid, topicType: type || o.defaultType, topicStatus: statusRaw || 'Open', title, labels, referenceLinks: [], creationDate: iso, creationAuthor: this.ctx.author || 'unknown',
        headerFiles: [], documentReferences: [], relatedTopics: [], comments: [], viewpoints: [], field: f,
      };
      if (description) topic.description = description;
      if (priority) topic.priority = priority;
      if (due) topic.dueDate = due;
      if (person) topic.assignedTo = person;
      if (a.position) { topic.pin = this.pinOf(a.position, a.elementGuid); topic.pinNumber = this.pin++; }
      this.locate(topic);
      this.create.push(topic);
      this.counts.created++;
    }
    const pr: PlannedRow = { row: r.row, outcome: prior ? 'update' : 'create', ...(externalId ? { externalId } : {}), guid: topic.guid, anchor: topic.field!.anchor ?? a.anchor };
    if (a.elementGuid) pr.elementGuid = a.elementGuid;
    if (a.position) pr.position = a.position;
    if (a.reason) pr.reason = a.reason;
    this.rows.push(pr);
  }

  /** `field.location` of a planned topic: by its element, its point or its tag text (a row without any anchor still gets its unit from the tag). */
  private locate(topic: FieldTopic): void {
    const loc = this.ctx.locator;
    if (!loc) return;
    const l = topic.field?.location ? refreshedLocation(topic, loc) : locationOfTopic(topic, loc);
    if (l) topic.field = { ...(topic.field ?? {}), location: l };
  }

  private pinOf(position: Vec3, elementGuid?: string): NonNullable<FieldTopic['pin']> {
    return elementGuid ? { position, elementGuid, local: [0, 0, 0] } : { position };
  }

  /** Design 4.4 steps 6 and 7. Counts the placement. */
  private anchor(r: RawRow, tag: string, guidCell: string, x: number | null, y: number | null, z: number | null, elev: number | null, lat: number | null, lon: number | null, bad: boolean): { anchor: IssueAnchor; position?: Vec3; elementGuid?: string; reason?: string; error?: string } {
    const c = this.counts;
    const src = this.src;
    const model = this.ctx.model;
    const anchor: IssueAnchor = { how: 'none' };
    if (tag) anchor.tag = tag.slice(0, IMPORT_LIMITS.cellChars);

    // the point in the file, IFC coordinates
    let point: Vec3 | null = null;
    // IFC frame: x, y and optionally z. Viewer frame (x, y up, z): all three are needed.
    if (!bad && x !== null && y !== null) {
      if (this.o.frame !== 'viewer') point = [x, y, z ?? NaN];
      else if (z !== null) point = viewerToIfc([x, y, z], this.shift);
    }
    const centreAt = (id: ElementId): Vec3 => src!.centre(id);
    const place = (id: ElementId, how: 'tag' | 'tag+xyz', property: string, tier: IssueAnchor['tier']): { anchor: IssueAnchor; position: Vec3; elementGuid: string } => {
      anchor.how = how; anchor.property = property; if (tier) anchor.tier = tier;
      if (how === 'tag') c.byTag++; else c.byTagXyz++;
      return { anchor, position: centreAt(id), elementGuid: src!.globalId(id) };
    };

    // 1. a GlobalId column
    let reason = '';
    if (guidCell && GUID22.test(guidCell) && model && src) {
      const id = model.byGlobalId.get(guidCell);
      if (id !== undefined) return place(id, 'tag', 'GlobalId', 'exact');
      reason = 'GlobalId not in model';
    }
    // 2. the tag
    if (tag && src && this.scan && this.o.tagProperties.length) {
      const key = normaliseTag(tag);
      const byProp = this.scan.hits.get(key);
      const tierOf = (this.scan as Partial<TagScanX>).tierOf;
      let found: { prop: string; ids: readonly ElementId[]; tier: IssueAnchor['tier'] } | null = null;
      if (byProp) {
        for (const prop of this.o.tagProperties) {
          const ids = byProp.get(prop);
          if (!ids?.length) continue;
          const tier = tierOf ? tierOf.call(this.scan, key, prop) : 'exact';
          if (tier && !this.o.tiers.includes(tier)) continue;
          found = { prop, ids, tier };
          break;
        }
      }
      if (found && found.ids.length === 1) return place(found.ids[0]!, 'tag', found.prop, found.tier);
      if (found) {
        c.ambiguous++;
        const cands = found.ids.slice(0, MAX_CANDIDATES);
        const ranked = point ? cands.map((id) => ({ id, d: dist(centreAt(id), point!) })).sort((p, q) => p.d - q.d) : [];
        if (ranked.length >= 2 && ranked[0]!.d <= NEAR_METRES && ranked[1]!.d >= 2 * ranked[0]!.d) return place(ranked[0]!.id, 'tag+xyz', found.prop, found.tier);
        anchor.property = found.prop;
        if (found.tier) anchor.tier = found.tier;
        anchor.candidates = cands.map((id) => src.globalId(id));
        reason = 'tag matches several elements';
      } else reason = 'tag not found in model';
    } else if (tag && !reason) reason = this.o.tagProperties.length ? 'no element source' : 'tag property not confirmed';

    // 3. x, y, z
    if (point) {
      const h = Number.isFinite(point[2]) ? point[2] : this.heightFor(elev, r);
      const p: Vec3 = [point[0], point[1], h];
      if (this.outside(p)) return { anchor, error: 'coordinates outside the model: check unit and frame' };
      anchor.how = 'xyz';
      c.byXyz++;
      return { anchor, position: p, reason };
    }
    // 4. lat and lon
    if (lat !== null && lon !== null && !bad) {
      const g = this.ctx.georef;
      if (!g) reason = reason || 'no map location for the model';
      else if (Math.abs(lat) > 90 || Math.abs(lon) > 180) return { anchor, error: 'latitude or longitude out of range' };
      else {
        const [e, n] = enuOf(lat, lon, g.lat, g.lon);
        const [vx, vz] = enuToViewer(g, e, n);
        const h = this.heightFor(elev, r);
        const p = viewerToIfc([vx, h - this.shift[2], vz], this.shift);
        if (this.outside(p)) return { anchor, error: 'coordinates outside the model: check unit and frame' };
        anchor.how = 'latlon';
        c.byLatLon++;
        return { anchor, position: p, reason };
      }
    }
    c.unplaced++;
    return { anchor, reason: reason || (tag ? 'no coordinates' : 'no tag or coordinates') };
  }

  /** Height for a point without z: an elevation column, else the level's storey elevation plus 1 m, else the middle of the model. */
  private heightFor(elev: number | null, r: RawRow): number {
    if (elev !== null && Number.isFinite(elev)) return elev;
    const text = this.cell(r, 'level');
    const lv = text ? this.ctx.level({ text }) : null;
    if (lv?.elevation !== undefined) return lv.elevation + ONE_METRE_ABOVE;
    return this.midZ();
  }

  finish(): ImportPlanX {
    const levels: Record<LevelSource | 'none', number> = { element: 0, z: 0, import: 0, manual: 0, none: 0 };
    for (const t of [...this.create, ...this.update]) levels[t.field?.level?.source ?? 'none']++;
    const inFile = this.seen;
    let notInFile = 0;
    for (const k of this.existing.keys()) if (!inFile.has(k)) notInFile++;
    this.counts.notInFile = notInFile;
    return { rows: this.rows, create: this.create, update: this.update, errors: this.errors, counts: this.counts, levelNotInModel: this.levelNotInModel, levels };
  }
}

const dist = (a: Vec3, b: Vec3): number => {
  const dz = Number.isFinite(b[2]) ? a[2] - b[2] : 0;
  return Math.hypot(a[0] - b[0], a[1] - b[1], dz);
};

/** Plan the whole import at once (tests, small lists). */
export function planImport(parsed: ParsedImport, options: ImportOptions, scan: TagScan | null, ctx: PlanCtx): ImportPlanX {
  const run = new PlanRun(parsed, options, scan, ctx);
  run.run(0, parsed.rows.length);
  return run.finish();
}

export interface PlanProgress {
  slice?: number;
  yielder?: () => Promise<void>;
  onProgress?: (done: number, total: number) => void;
  signal?: { cancelled: boolean };
}

/** Plan in slices of 2,000 rows, yielding between slices. Null when cancelled (nothing is kept). */
export async function planImportAsync(parsed: ParsedImport, options: ImportOptions, scan: TagScan | null, ctx: PlanCtx, p: PlanProgress = {}): Promise<ImportPlanX | null> {
  const run = new PlanRun(parsed, options, scan, ctx);
  const step = p.slice ?? IMPORT_LIMITS.slice;
  const n = parsed.rows.length;
  for (let i = 0; i < n; i += step) {
    if (p.signal?.cancelled) return null;
    run.run(i, i + step);
    p.onProgress?.(Math.min(n, i + step), n);
    await (p.yielder ?? yieldToUi)();
  }
  return p.signal?.cancelled ? null : run.finish();
}
