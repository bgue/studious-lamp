// Field issues: topics made in the viewer, as data. Quick create (one issue, optionally on an element) and bulk create (one issue per
// selected element, anchored, no snapshot, no viewpoint). Pure: the caller adopts the result in one step (`FieldHost.adopt`).
// Design section 5.

import type { BcfTopic, Vec3 } from '../bcf/model';
import { viewerToIfc } from '../bcf/model';
import type { ModelIdentity } from '../markup/model';
import type { ElementRecord, SceneModel } from '../types';
import { cleanField, findDef } from './fieldModel';
import { deriveLevel } from './fieldLevel';
import { locationOfTopic } from './fieldLocation';
import type { IssueLocator } from './fieldLocation';
import type { BulkCreate, FieldHost, FieldTemplate, FieldTopic, IssueField, IssueLevel, IssuePsets, QuickCreate } from './fieldTypes';
import { isClosedStatus } from './issueTable';
import { typeLabel } from './typeWords';

/** At most this many issues per bulk action. */
export const BULK_LIMIT = 2000;
/** Above this count the panel asks first. */
export const BULK_CONFIRM = 50;
export const DEFAULT_TITLE_TEMPLATE = '{type}: {tag}';

/** What the creators need of the viewer: a subset of `FieldHost`, plus the identity of the loaded model when known. */
export type CreateCtx = Pick<FieldHost, 'model' | 'topics' | 'author' | 'now' | 'newGuid' | 'nextPinNumber' | 'templates'> & {
  identity?(): ModelIdentity | null;
  fileName?(): string;
  /** The partitions when they are computed already (null: not yet; the plugin then fills the location after the first compute). */
  locatorNow?(): IssueLocator | null;
};

/** Add `field.location` from the partitions to a new topic, when they are there. */
function withLocation(ctx: CreateCtx, t: FieldTopic): void {
  const loc = ctx.locatorNow?.();
  if (!loc) return;
  const l = locationOfTopic(t, loc);
  if (l) t.field = { ...(t.field ?? {}), location: l };
}

// ---------------------------------------------------------------- elements

/** A column of an element as the templates name it: `name`, `class`, `storey`, `tag`, `Attr.Tag` or `<Pset>.<Prop>`. */
export function elementColumn(model: Pick<SceneModel, 'storeys'> | null, el: ElementRecord, col: string): string | number | boolean | undefined {
  switch (col) {
    case 'name':
      return el.name || undefined;
    case 'class':
      return el.ifcClass;
    case 'tag':
      return el.props?.['Attr.Tag'] ?? (el.name || undefined);
    case 'storey':
      return model?.storeys.find((s) => s.id === el.storey)?.name;
    default:
      return el.props?.[col];
  }
}

/** The bounds centre of an element in IFC project coordinates (the bounds are in the viewer frame). */
export function elementCentreIfc(model: Pick<SceneModel, 'originShift'>, el: ElementRecord): Vec3 | null {
  const b = el.bounds;
  if (!b || b.length < 6 || b.some((x) => !Number.isFinite(x))) return null;
  const r = (x: number): number => Math.round(x * 1e6) / 1e6;
  const v = viewerToIfc([(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2], model.originShift);
  return [r(v[0]), r(v[1]), r(v[2])];
}

function elementOf(model: SceneModel | null, guid: string | undefined): ElementRecord | undefined {
  if (!model || !guid) return undefined;
  const id = model.byGlobalId.get(guid.replace(/~\d+$/, ''));
  return id === undefined ? undefined : model.elements[id];
}

// ---------------------------------------------------------------- titles

/** Replace `{type}`, `{name}`, `{tag}`, `{class}`, `{level}`; a missing value is empty and leaves no dangling separator. */
export function titleOf(template: string, vars: { type?: string; name?: string; tag?: string; class?: string; level?: string }): string {
  const t = (template.trim() || DEFAULT_TITLE_TEMPLATE).replace(/\{(type|name|tag|class|level)\}/g, (_m, k: keyof typeof vars) => vars[k] ?? '');
  return t.replace(/\s+/g, ' ').replace(/^[\s:,;\-]+|[\s:,;\-]+$/g, '').slice(0, 200);
}

// ---------------------------------------------------------------- psets

/** Properties with `fromElement` that the given values do not set, taken from the element. Returns a new object. */
export function psetsWithElement(templates: readonly FieldTemplate[], model: SceneModel | null, el: ElementRecord | undefined, given: IssuePsets | undefined): IssuePsets {
  const out: IssuePsets = {};
  for (const [s, p] of Object.entries(given ?? {})) out[s] = { ...p };
  if (!el) return out;
  for (const t of templates) {
    for (const d of t.props) {
      if (!d.fromElement) continue;
      const have = out[t.name]?.[d.name];
      if (have !== undefined && have !== '') continue;
      const v = elementColumn(model, el, d.fromElement);
      if (v === undefined || v === '') continue;
      (out[t.name] ??= {})[d.name] = typeof v === 'string' ? v.slice(0, 200) : v;
    }
  }
  return out;
}

/** Values the user left empty are dropped; values of a `number` property typed as text become numbers. */
export function tidyPsets(templates: readonly FieldTemplate[], psets: IssuePsets | undefined): IssuePsets | undefined {
  if (!psets) return undefined;
  const out: IssuePsets = {};
  for (const [s, props] of Object.entries(psets)) {
    for (const [p, v] of Object.entries(props)) {
      if (v === '' || v === undefined || v === null) continue;
      const d = findDef(templates, s, p);
      const val = d?.kind === 'number' && typeof v === 'string' && v.trim() !== '' && Number.isFinite(Number(v)) ? Number(v) : v;
      (out[s] ??= {})[p] = val;
    }
  }
  return Object.keys(out).length ? out : undefined;
}

// ---------------------------------------------------------------- topics

function baseTopic(ctx: CreateCtx, type: string, title: string, number: number): FieldTopic {
  const now = ctx.now().toISOString();
  const t: BcfTopic = {
    guid: ctx.newGuid(),
    topicType: type.trim() || 'Issue',
    topicStatus: 'Open',
    title: title.trim() || 'Untitled',
    labels: [],
    referenceLinks: [],
    creationDate: now,
    creationAuthor: ctx.author().trim() || 'unknown',
    headerFiles: [],
    documentReferences: [],
    relatedTopics: [],
    comments: [],
    viewpoints: [],
    pinNumber: number,
  };
  const file = ctx.fileName?.();
  if (file) t.headerFiles.push({ filename: file, date: now, isExternal: true });
  const id = ctx.identity?.();
  if (id) t.model = { ...id };
  return t;
}

function fieldBlock(level: IssueLevel | undefined, psets: IssuePsets | undefined, how: 'manual' | 'none'): IssueField | undefined {
  return cleanField({ ...(level ? { level } : {}), ...(psets ? { psets } : {}), anchor: { how } });
}

/**
 * One issue. The pin is `position` (IFC frame), else the bounds centre of `elementGuid` (`local` is zero: it follows the element).
 * The level is `q.level` when given (the form prefills it from section 3), else derived from the element or the pin height.
 */
export function quickTopic(ctx: CreateCtx, q: QuickCreate, number = ctx.nextPinNumber()): FieldTopic {
  const model = ctx.model();
  const templates = ctx.templates();
  const el = elementOf(model, q.elementGuid);
  const position = q.position ?? (model && el ? elementCentreIfc(model, el) ?? undefined : undefined);
  const t = baseTopic(ctx, q.type, q.title || titleOf(DEFAULT_TITLE_TEMPLATE, { type: typeLabel(q.type), name: el?.name, tag: el ? String(elementColumn(model, el, 'tag') ?? '') : '' }), number);
  if (position) {
    t.pin = { position: [position[0], position[1], position[2]] };
    if (el && !q.position) {
      t.pin.elementGuid = el.globalId;
      t.pin.local = [0, 0, 0];
    } else if (el && q.elementGuid) t.pin.elementGuid = el.globalId;
  }
  const level = q.level ?? deriveLevel(model, { ...(el ? { elementGuid: el.globalId } : {}), ...(position ? { z: position[2] } : {}) });
  const psets = tidyPsets(templates, psetsWithElement(templates, model, el, q.psets));
  const f = fieldBlock(level, psets, position ? 'manual' : 'none');
  if (f) t.field = f;
  withLocation(ctx, t);
  return t;
}

export interface BulkResult {
  topics: FieldTopic[];
  /** Elements skipped because an open issue of the same type is already anchored to them. */
  skipped: number;
  /** Elements over the limit of 2,000 that were left out. */
  truncated: number;
  /** GlobalIds that are not elements of the model. */
  missing: number;
}

/** One issue per element, anchored at its bounds centre. Pin numbers count up from the next free one. No snapshot, no viewpoint. */
export function bulkTopics(ctx: CreateCtx, b: BulkCreate): BulkResult {
  const model = ctx.model();
  const templates = ctx.templates();
  const out: BulkResult = { topics: [], skipped: 0, truncated: 0, missing: 0 };
  if (!model) return out;
  const taken = new Set<string>();
  if (b.skipAnchored) {
    for (const t of ctx.topics()) {
      if (t.topicType === b.type && t.pin?.elementGuid && !isClosedStatus(t.topicStatus)) taken.add(t.pin.elementGuid.replace(/~\d+$/, ''));
    }
  }
  const seen = new Set<string>();
  let number = ctx.nextPinNumber();
  for (const g of b.elementGuids) {
    if (seen.has(g)) continue;
    seen.add(g);
    const el = elementOf(model, g);
    if (!el) {
      out.missing++;
      continue;
    }
    if (taken.has(el.globalId)) {
      out.skipped++;
      continue;
    }
    if (out.topics.length >= BULK_LIMIT) {
      out.truncated++;
      continue;
    }
    const centre = elementCentreIfc(model, el);
    const level = deriveLevel(model, { elementGuid: el.globalId, ...(centre ? { z: centre[2] } : {}) });
    const tag = String(elementColumn(model, el, 'tag') ?? '');
    const title = titleOf(b.titleTemplate, { type: typeLabel(b.type), name: el.name ?? '', tag, class: el.ifcClass, level: level?.name ?? '' });
    const t = baseTopic(ctx, b.type, title, number++);
    if (centre) t.pin = { position: centre, elementGuid: el.globalId, local: [0, 0, 0] };
    const f = fieldBlock(level, tidyPsets(templates, psetsWithElement(templates, model, el, b.psets)), centre ? 'manual' : 'none');
    if (f) t.field = f;
    withLocation(ctx, t);
    out.topics.push(t);
  }
  return out;
}

/** Pure core shared by the viewer and the CLI: the topics for these GlobalIds. `title` is a template (`{type}`, `{tag}`, `{name}`, ...). */
export function createOnTopics(ctx: CreateCtx, p: { globalIds: string[]; type: string; title?: string }): { topics: FieldTopic[]; missing: number; unplaced: number } {
  const r = bulkTopics(ctx, { type: p.type, titleTemplate: p.title?.trim() || DEFAULT_TITLE_TEMPLATE, elementGuids: p.globalIds, skipAnchored: false });
  return { topics: r.topics, missing: r.missing, unplaced: r.topics.filter((t) => !t.pin).length };
}

/** The ledger data of one bulk create: counts, the type and property names. No titles, no values. */
export function bulkEventData(type: string, r: BulkResult, psets: IssuePsets | undefined): Record<string, unknown> {
  const props = new Set<string>();
  for (const [s, p] of Object.entries(psets ?? {})) for (const k of Object.keys(p)) props.add(`${s}.${k}`);
  return { type, created: r.topics.length, skipped: r.skipped, truncated: r.truncated, properties: [...props].slice(0, 50) };
}
