// Field import, step 4: turn the mapped rows into topics (design 4.3, 4.4 steps 6 and 7, section 3). Pure: no DOM, no viewer.
// `planImport` makes no change anywhere: it returns the topics to create and the changed copies of existing ones, ready for
// `FieldHost.adopt`. The async variant slices 2,000 rows per step and yields between slices.

import { enuOf, enuToViewer } from '../map/geo';
import type { Georef } from '../map/geo';
import { ifcToViewer, viewerToIfc } from '../bcf/model';
import type { Vec3 } from '../bcf/model';
import type { ElementId, SceneModel } from '../types';
import type {
  FieldTemplate, FieldTopic, IssueLink, IssuePropMeta, FieldValue, ImportCounts, ImportError, ImportOptions, ImportPlan, ImportTarget, IssueAnchor, IssueField, IssueLevel,
  IssuePsets, LengthUnit, LevelSource, ParsedImport, PlannedRow, RawRow, TagScan, TagSource,
} from './fieldTypes';
import { IMPORT_LIMITS, yieldToUi } from './importParse';
import { cleanName, numOf } from './importMap';
import { locationOfTopic, refreshedLocation } from './fieldLocation';
import type { IssueLocator } from './fieldLocation';
import { levelOfElement, levelOfText, levelOfZ } from './fieldLevel';
import { modelTagSource, normaliseTag } from './tagIndex';
import { RECORD_FIELDS, checkLinkUrl, expandRecordUrl, linkOfRaw, sameTarget } from './importLinks';
import { IMPORT_LIMITS_V2 } from './importLimits';
import { planProps, withDefs } from './importProps';
import type { SourceIndex } from '../sourcetree/store';
import type { TagScanX } from './tagIndex';

export const UNIT_TO_METRE: Readonly<Record<LengthUnit, number>> = { m: 1, mm: 0.001, ft: 0.3048 };
/** A point farther than this outside the model bounds is an error for its row. */
export const OUTSIDE_METRES = 500;
/** Nearest candidate must be within this distance for `tag+xyz`. */
export const NEAR_METRES = 5;
const MAX_CANDIDATES = 8;
const ONE_METRE_ABOVE = 1;

const lowerOf = (s: string): string => s.trim().toLowerCase();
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
  /** The source tree of the model (for `upstreamId`); absent or empty: such rows are unplaced and the reason says so. */
  sourceIndex?: Pick<SourceIndex, 'empty' | 'byKey' | 'ownElements' | 'elementsBelow'> | null;
}

export interface ImportPlanX extends ImportPlan {
  /** Rows whose level text matched no storey (kept as text). */
  levelNotInModel: number;
  /** Level source of every created or updated topic. */
  levels: Record<LevelSource | 'none', number>;
  /** Format 2: the templates with the definitions that make private and person properties private; absent when nothing changes. */
  templates?: FieldTemplate[];
  /** Rows per source, when the file holds more than one source. */
  sources?: Array<{ name: string; rows: number }>;
}

const NOT_IN_SOURCE = 'not-in-source';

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
  /** Several sources in one file: the declared spelling of each name, and the rows per source. */
  private readonly spelling = new Map<string, string>();
  private readonly perSource = new Map<string, { name: string; rows: number }>();
  private readonly srcOpts = new Map<string, { recordUrl?: string; complete?: boolean; system?: string }>();
  /** Format 2: properties and links are read, and an import replaces what an earlier import of the source wrote. */
  private readonly v2: boolean;
  private defAdds: Array<{ set: string; def: import('./fieldTypes').FieldPropDef; makePrivate: boolean }> = [];
  private spaceNoGeometry = new Set<string>();
  private spaceCache = new Map<string, { position: Vec3; ambiguous: boolean } | null>();

  constructor(private readonly parsed: ParsedImport, private readonly o: ImportOptions, private readonly scan: TagScan | null, private readonly ctx: PlanCtx) {
    for (const m of o.mapping) {
      if (m.target === 'ignore') continue;
      if (m.target === 'person') this.persons.push(m.column);
      else if (m.target === 'labels') this.labelCols.push(m.column);
      else if (typeof m.target === 'object') this.psetCols.push({ column: m.column, set: m.target.pset, prop: m.target.prop });
      else if (!(m.target in this.col)) this.col[m.target] = m.column;
    }
    for (const t of ctx.templates) for (const p of t.props) this.defs.set(`${t.name}\u0000${p.name}`, p.kind);
    this.v2 = parsed.meta?.version === 2;
    for (const e of o.sources ?? []) { this.spelling.set(lowerOf(e.name), e.name); this.srcOpts.set(lowerOf(e.name), e); }
    // the sources of the file: those the rows name (a row naming none has the default source) and those declared complete
    const wanted = new Set<string>();
    for (const r of parsed.rows) { const n = this.srcOf(r); wanted.add(lowerOf(n)); const c = this.perSource.get(lowerOf(n)); if (c) c.rows++; else this.perSource.set(lowerOf(n), { name: n, rows: 1 }); }
    if (!parsed.rows.length) wanted.add(lowerOf(o.source));
    for (const e of o.sources ?? []) if (e.complete === true) wanted.add(lowerOf(e.name));
    for (const t of ctx.topics) {
      const f = t.field;
      if (f?.source && f.externalId && wanted.has(lowerOf(f.source))) this.existing.set(dedupeKey(f.source, f.externalId), t);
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
    for (const e of parsed.errors) this.error(e.row, e.column, e.problem);
  }

  private error(row: number, column: string | undefined, problem: string): void {
    this.errors.push({ row, ...(column ? { column } : {}), problem });
    this.counts.errors++;
  }

  /** The source of a row: the one it names (JSON `source`, or the cell of the `source` column), else the default; the spelling of its first use wins. */
  private srcOf(r: RawRow): string {
    const c = this.col.source ? (r.cells[this.col.source] ?? '').trim() : '';
    const n = (r.source ?? c).trim().slice(0, 200) || this.o.source.trim();
    const k = lowerOf(n);
    return this.spelling.get(k) ?? (this.spelling.set(k, n), n);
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
    const source = this.srcOf(r);
    const externalId = this.cell(r, 'externalId');
    const key = externalId ? dedupeKey(source, externalId) : '';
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
    // format 2: typed properties and links of the row
    let meta: IssuePropMeta = {};
    let links: IssueLink[] = [];
    if (this.v2) {
      const pp = planProps(r.props ?? [], source, o.keepPeople, this.ctx.templates, r.row);
      for (const e of pp.errors) this.error(e.row, e.column, e.problem);
      for (const [s2, vals] of Object.entries(pp.psets)) psets[s2] = { ...(psets[s2] ?? {}), ...vals };
      meta = pp.meta;
      this.defAdds.push(...pp.defs);
      if (pp.count) this.counts.props = (this.counts.props ?? 0) + pp.count;
      if (pp.dropped) this.counts.propsDropped = (this.counts.propsDropped ?? 0) + pp.dropped;
      links = this.linksOf(r, externalId, source);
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
      const f: IssueField = { ...prior.field, source, externalId };
      const keepPin = prior.field?.anchor?.how === 'manual';
      if (!keepPin) f.anchor = a.anchor;
      if (level) f.level = level;
      if (this.v2) {
        // what an earlier import of this source wrote is replaced as a whole; what the user added stays
        const oldMeta = prior.field?.propMeta ?? {};
        const merged: IssuePsets = {};
        const keptMeta: IssuePropMeta = {};
        for (const [s, p] of Object.entries(prior.field?.psets ?? {})) {
          for (const [k, v] of Object.entries(p)) {
            const m = oldMeta[s]?.[k];
            if (m?.origin === 'import') continue;
            (merged[s] ??= {})[k] = v;
            if (m) (keptMeta[s] ??= {})[k] = { ...m };
          }
        }
        for (const [s, p] of Object.entries(psets)) merged[s] = { ...(merged[s] ?? {}), ...p };
        for (const [s, p] of Object.entries(meta)) keptMeta[s] = { ...(keptMeta[s] ?? {}), ...p };
        if (Object.keys(merged).length) f.psets = merged; else delete f.psets;
        if (Object.keys(keptMeta).length) f.propMeta = keptMeta; else delete f.propMeta;
        const userLinks = (prior.field?.links ?? []).filter((l) => l.origin !== 'import');
        const all = [...userLinks, ...links.filter((l) => !userLinks.some((u) => sameTarget(u, l)))];
        if (all.length) f.links = all; else delete f.links;
      } else if (Object.keys(psets).length) {
        const merged: IssuePsets = {};
        for (const [s, p] of Object.entries(prior.field?.psets ?? {})) merged[s] = { ...p };
        for (const [s, p] of Object.entries(psets)) merged[s] = { ...(merged[s] ?? {}), ...p };
        f.psets = merged;
      }
      delete f.notInSource;
      topic = { ...prior, title, topicType: type || prior.topicType, modifiedDate: iso, modifiedAuthor: this.ctx.author, field: f };
      if (description) topic.description = description;
      if (priority) topic.priority = priority;
      if (due) topic.dueDate = due;
      if (labels.length) topic.labels = [...new Set([...prior.labels, ...labels])];
      if (topic.labels.includes(NOT_IN_SOURCE)) topic.labels = topic.labels.filter((l) => l !== NOT_IN_SOURCE);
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
      const f: IssueField = { source, anchor: a.anchor };
      if (externalId) f.externalId = externalId;
      if (level) f.level = level;
      if (Object.keys(psets).length) f.psets = psets;
      if (Object.keys(meta).length) f.propMeta = meta;
      if (links.length) f.links = links;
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

  /** The links of a row: the file's own (refused ones are errors), then the record link made from `recordUrl` unless the row has one. */
  private linksOf(r: RawRow, externalId: string, source: string): IssueLink[] {
    const out: IssueLink[] = [];
    for (const raw of r.links ?? []) {
      if (out.length >= IMPORT_LIMITS_V2.linksPerIssue) { this.error(r.row, raw.at, `more than ${IMPORT_LIMITS_V2.linksPerIssue} links: the rest are left out`); break; }
      const l = linkOfRaw(raw);
      if ('problem' in l) { this.error(r.row, raw.at, l.problem); continue; }
      if (!out.some((x) => sameTarget(x, l.link))) out.push(l.link);
    }
    const tpl = (this.srcOpts.get(lowerOf(source))?.recordUrl ?? this.o.recordUrl)?.trim();
    if (tpl && out.length < IMPORT_LIMITS_V2.linksPerIssue && !out.some((l) => l.kind === 'record')) {
      const fields: Record<string, string | undefined> = { externalId };
      for (const k of RECORD_FIELDS) if (k !== 'externalId') fields[k] = this.cell(r, (k === 'due' ? 'dueDate' : k) as keyof PlanRun['col']);
      fields['source'] = source;
      const url = expandRecordUrl(tpl, fields);
      const c = url ? checkLinkUrl(url) : null;
      if (c?.ok) {
        const rec: IssueLink = { url: c.href, label: `Record in ${(this.srcOpts.size ? this.srcOpts.get(lowerOf(source))?.system : this.o.system)?.trim() || source}`.slice(0, 200), kind: 'record', origin: 'import' };
        if (!out.some((x) => sameTarget(x, rec))) out.push(rec);
      } else if (url) this.error(r.row, undefined, 'the record link made from source.recordUrl is not allowed (check the template)');
    }
    if (out.length) this.counts.links = (this.counts.links ?? 0) + out.length;
    return out;
  }

  /** A room by the text of its name, number or long name: where the pin goes (1 m above the floor at the centre), or null. */
  private spaceAt(text: string): { position: Vec3; ambiguous: boolean } | null {
    const key = text.trim().toLowerCase();
    if (this.spaceCache.has(key)) return this.spaceCache.get(key)!;
    const model = this.ctx.model;
    let found: { position: Vec3; ambiguous: boolean } | null = null;
    const nodes = model?.spatial?.nodes ?? [];
    const hits: number[] = [];
    nodes.forEach((n, i) => {
      if (!/^ifcspace$/i.test(n.ifcClass)) return;
      const name = n.name.trim().toLowerCase(), long = (n.longName ?? '').trim().toLowerCase();
      if (name === key || (long && (long === key || `${name} ${long}` === key || `${name} - ${long}` === key))) hits.push(i);
    });
    if (model && hits.length) {
      const shift = this.shift;
      const first = nodes[hits[0]!]!;
      let b: number[] | null = null;
      const eid = model.byGlobalId.get(first.guid);
      if (eid !== undefined) b = (model.elements.find((e) => e.id === eid) ?? model.elements[eid])?.bounds ?? null;
      if (!b) {
        // the room has no geometry of its own: the elements it contains
        const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
        for (const [guid, c] of model.spatial?.containers ?? []) {
          if (c.node !== hits[0]) continue;
          const id = model.byGlobalId.get(guid);
          const e = id === undefined ? undefined : (model.elements.find((x) => x.id === id) ?? model.elements[id]);
          if (!e) continue;
          for (let k = 0; k < 3; k++) { if (e.bounds[k]! < lo[k]!) lo[k] = e.bounds[k]!; if (e.bounds[k + 3]! > hi[k]!) hi[k] = e.bounds[k + 3]!; }
        }
        if (Number.isFinite(lo[0]!)) b = [lo[0]!, lo[1]!, lo[2]!, hi[0]!, hi[1]!, hi[2]!];
      }
      if (b) {
        const p = viewerToIfc([(b[0]! + b[3]!) / 2, b[1]!, (b[2]! + b[5]!) / 2], shift);
        found = { position: [p[0], p[1], p[2] + ONE_METRE_ABOVE], ambiguous: hits.length > 1 };
      }
    }
    if (!found && hits.length) this.spaceNoGeometry.add(key);
    this.spaceCache.set(key, found);
    return found;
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
    // 1b. the upstream id, through the source tree
    const up = this.cell(r, 'upstreamId');
    if (up && src) {
      const idx = this.ctx.sourceIndex;
      if (!idx || idx.empty) reason = reason || 'upstreamId needs the source tree (drop its .tree.json)';
      else {
        const refs = idx.byKey(up);
        const els: number[] = [];
        for (const ref of refs) for (const id of Array.from(idx.ownElements(ref))) if (!els.includes(id)) els.push(id);
        if (!els.length) for (const ref of refs) for (const id of idx.elementsBelow(ref)) if (!els.includes(id)) els.push(id);
        if (els.length) return place(Math.min(...els), 'tag', 'source.key', 'exact');
        reason = reason || (refs.length ? 'upstreamId has no element in the model' : 'upstreamId not in the source tree');
      }
    } else if (up && !reason) reason = 'no element source';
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

    // 2b. a room
    const spaceText = this.cell(r, 'space');
    if (spaceText) {
      const sp = this.spaceAt(spaceText);
      if (sp) {
        anchor.how = 'xyz';
        anchor.property = 'space';
        c.byXyz++;
        return { anchor, position: sp.position, reason: sp.ambiguous ? 'room name matches several spaces: the first is used' : reason };
      }
      reason = reason || (this.spaceNoGeometry.has(spaceText.trim().toLowerCase()) ? 'the room has no geometry in the model: add x, y, z or a tag' : 'room not found in the model');
    }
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

  /** Does `complete` hold for this source: its own entry says so, or the dialog or file box does. A source with no row in the file counts only when declared complete (or when the file is empty). */
  private completeFor(source: string): boolean {
    const k = lowerOf(source);
    const own = this.srcOpts.get(k)?.complete === true;
    return own || (this.o.complete === true && (this.perSource.has(k) || this.perSource.size === 0));
  }

  /** `source.complete`: an issue of this source that the file no longer lists gets the label `not-in-source` and a note with the date; its status stays unless asked. */
  private flagMissing(): void {
    const day = this.ctx.now.toISOString().slice(0, 10);
    const iso = this.ctx.now.toISOString();
    let flagged = 0, closed = 0;
    for (const [k, t] of this.existing) {
      if (this.seen.has(k) || !this.completeFor(t.field?.source ?? '')) continue;
      const f: IssueField = { ...(t.field ?? {}) };
      const already = t.labels.includes(NOT_IN_SOURCE);
      const wantClose = this.o.closeMissing === true && !/^(closed|done|resolved)$/i.test(t.topicStatus);
      if (already && !wantClose) continue;
      if (!already) f.notInSource = day;
      const next: FieldTopic = { ...t, field: f, labels: already ? t.labels : [...t.labels, NOT_IN_SOURCE], modifiedDate: iso, modifiedAuthor: this.ctx.author };
      if (wantClose) { next.topicStatus = 'Closed'; closed++; }
      this.update.push(next);
      if (!already) flagged++;
    }
    if (flagged) this.counts.flagged = flagged;
    if (closed) this.counts.closed = closed;
  }

  finish(): ImportPlanX {
    const levels: Record<LevelSource | 'none', number> = { element: 0, z: 0, import: 0, manual: 0, none: 0 };
    for (const t of [...this.create, ...this.update]) levels[t.field?.level?.source ?? 'none']++;
    const inFile = this.seen;
    let notInFile = 0;
    for (const k of this.existing.keys()) if (!inFile.has(k)) notInFile++;
    this.counts.notInFile = notInFile;
    if (this.v2 && (this.o.complete || (this.o.sources ?? []).some((e) => e.complete === true))) this.flagMissing();
    const templates = withDefs(this.ctx.templates, this.defAdds) ?? undefined;
    const sources = [...this.perSource.values()];
    return { rows: this.rows, create: this.create, update: this.update, errors: this.errors, counts: this.counts, levelNotInModel: this.levelNotInModel, levels, ...(templates ? { templates } : {}), ...(sources.length > 1 ? { sources } : {}) };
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
