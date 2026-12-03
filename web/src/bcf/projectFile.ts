// Project side file of a BCF zip: `xray-project.json` at the zip root (next to bcf.version).
//
// What the topics' side files (sidecar.ts) cannot hold because it belongs to the project, not to one issue: the field property templates,
// the issue types (and statuses, priorities, labels) in use, the saved issue sets, and the stored form of the partitions (params, confirmed
// tag rule, renamed cells, stable keys) of the model the issues were made on. Other BCF tools ignore the file; the zip stays valid BCF.
//
//   { "format": "xray-project", "version": 1, "generator": "xray-viewer",
//     "templates": [FieldTemplate], "extensions": { "topicTypes": [], "topicStatuses": [], "priorities": [], "topicLabels": [] },
//     "issueSets": [ { "model": "<model name>", "sets": [IssueSet] } ],
//     "partitions": [ StoredPartitions ],            (keyed by its modelSetId: the model identity)
//     "trimmed"?: ["issue set guids", ...] }          (what the size cap removed)
//
// Privacy: no author or user names (extensions.users is not carried), no default values of private or person properties unless the export
// opted in to private data, nothing whose name looks like a key or token. Pure, no DOM.

import { cleanTemplates } from '../issues/fieldStore';
import { isPrivateDef } from '../issues/fieldModel';
import type { FieldTemplate, IssueSet } from '../issues/fieldTypes';
import { SECRET_NAME } from '../ledger/privacy';
import { parseStored, serializeStored } from '../partition/store';
import type { StoredPartitions } from '../partition/types';

export const PROJECT_FILE = 'xray-project.json';
export const PROJECT_FORMAT = 'xray-project';
export const PROJECT_VERSION = 1;
/** The size cap of the file, bytes. Over it, the least valuable parts are dropped (see `buildProjectFile`). */
export const PROJECT_FILE_MAX = 2 * 1024 * 1024;

export interface ProjectExtensions { topicTypes: string[]; topicStatuses: string[]; priorities: string[]; topicLabels: string[] }
export interface ModelIssueSets { model: string; sets: IssueSet[] }

/** What is written. */
export interface ProjectFileData {
  templates?: readonly FieldTemplate[];
  extensions?: Partial<ProjectExtensions>;
  issueSets?: readonly ModelIssueSets[];
  partitions?: readonly StoredPartitions[];
}

/** What is read: always complete lists. */
export interface ProjectFile {
  templates: FieldTemplate[];
  extensions: ProjectExtensions;
  issueSets: ModelIssueSets[];
  partitions: StoredPartitions[];
  version: number;
  /** Notes from the reader (dropped entries) and from the writer's size cap. */
  problems: string[];
}

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const okName = (s: string): boolean => s.trim() !== '' && !SECRET_NAME.test(s);
const words = (v: unknown, max = 500): string[] => (Array.isArray(v) ? [...new Set(v.filter((x): x is string => typeof x === 'string' && okName(x)).map((x) => x.trim().slice(0, 200)))].slice(0, max) : []);

function cleanSets(v: unknown): IssueSet[] {
  if (!Array.isArray(v)) return [];
  const out: IssueSet[] = [];
  const seen = new Set<string>();
  for (const s of v.slice(0, 200)) {
    if (!isObj(s) || s['kind'] !== 'issue-criteria' || typeof s['name'] !== 'string' || typeof s['query'] !== 'string') continue;
    const name = s['name'].trim().slice(0, 120);
    if (!okName(name) || seen.has(name)) continue;
    seen.add(name);
    const guids = Array.isArray(s['guids']) ? s['guids'].filter((g): g is string => typeof g === 'string').slice(0, 100000) : [];
    out.push({ name, kind: 'issue-criteria', query: s['query'].slice(0, 5000), guids });
  }
  return out;
}

/** Templates as they may leave: private and person defaults only with the opt-in; names that look like secrets dropped. */
export function exportTemplates(templates: readonly FieldTemplate[], includePrivate: boolean): FieldTemplate[] {
  return cleanTemplates(templates).filter((t) => okName(t.name)).map((t) => ({
    ...t,
    props: t.props.filter((p) => okName(p.name)).map((p) => {
      if (includePrivate || !isPrivateDef(p) || p.default === undefined) return p;
      const { default: _d, ...rest } = p;
      return rest;
    }),
  }));
}

export interface BuiltProjectFile { text: string; bytes: number; trimmed: string[] }

/** The text of the file, or null when there is nothing to put in it. Cut to PROJECT_FILE_MAX, see the order below. */
export function buildProjectFile(data: ProjectFileData, opts: { includePrivate?: boolean; max?: number } = {}): BuiltProjectFile | null {
  const max = opts.max ?? PROJECT_FILE_MAX;
  const ext = data.extensions ?? {};
  const extensions: ProjectExtensions = { topicTypes: words(ext.topicTypes), topicStatuses: words(ext.topicStatuses), priorities: words(ext.priorities), topicLabels: words(ext.topicLabels) };
  let sets: ModelIssueSets[] = (data.issueSets ?? []).filter((m) => okName(m.model)).map((m) => ({ model: m.model.slice(0, 300), sets: cleanSets(m.sets) })).filter((m) => m.sets.length);
  let partitions: StoredPartitions[] = (data.partitions ?? []).map((p) => parseStored(serializeStored(p)).value).filter((p): p is StoredPartitions => p !== null);
  const templates = exportTemplates(data.templates ?? [], opts.includePrivate === true);
  const nothing = (): boolean => !templates.length && !sets.length && !partitions.length && !Object.values(extensions).some((l) => l.length);
  if (nothing()) return null;
  const trimmed: string[] = [];
  const make = (): string => JSON.stringify({
    format: PROJECT_FORMAT, version: PROJECT_VERSION, generator: 'xray-viewer', templates, extensions, issueSets: sets, partitions, ...(trimmed.length ? { trimmed } : {}),
  });
  const size = (t: string): number => new TextEncoder().encode(t).length;
  let text = make();
  // 1. the guid lists of the sets (re-evaluated from the query on open), 2. the stored cells that are not renames, 3. the sets, 4. the partitions
  if (size(text) > max) {
    sets = sets.map((m) => ({ ...m, sets: m.sets.map((s) => ({ ...s, guids: [] })) }));
    trimmed.push('issue set guids');
    text = make();
  }
  if (size(text) > max) {
    partitions = partitions.map((p) => ({ ...p, overrides: undefined, schemes: p.schemes.map((s) => ({ ...s, cells: s.cells.filter((c) => c.naming === 'user').map((c) => ({ key: c.key, name: c.name, naming: c.naming, count: c.count })) })) }));
    partitions.forEach((p) => { if (!p.overrides) delete p.overrides; });
    trimmed.push('partition cells other than renames');
    text = make();
  }
  if (size(text) > max) { sets = []; trimmed.push('issue sets'); text = make(); }
  if (size(text) > max) { partitions = []; trimmed.push('partitions'); text = make(); }
  return { text: `${text}\n`, bytes: size(text) + 1, trimmed };
}

/** Tolerant reader: bad entries are dropped with a note; a wrong format or broken JSON gives null. */
export function parseProjectFile(input: string): { value: ProjectFile | null; problems: string[] } {
  if (input.length > PROJECT_FILE_MAX * 2) return { value: null, problems: [`${PROJECT_FILE} is too large`] };
  let j: unknown;
  try { j = JSON.parse(input); } catch { return { value: null, problems: [`${PROJECT_FILE} is not valid JSON`] }; }
  if (!isObj(j) || j['format'] !== PROJECT_FORMAT) return { value: null, problems: [`${PROJECT_FILE} is not an ${PROJECT_FORMAT} file`] };
  const problems: string[] = [];
  const version = typeof j['version'] === 'number' ? j['version'] : 1;
  if (version > PROJECT_VERSION) problems.push(`${PROJECT_FILE} version ${version} is newer than ${PROJECT_VERSION}; read what is understood`);
  const e = isObj(j['extensions']) ? j['extensions'] : {};
  const issueSets: ModelIssueSets[] = [];
  if (Array.isArray(j['issueSets'])) {
    for (const m of j['issueSets'].slice(0, 50)) {
      if (!isObj(m) || typeof m['model'] !== 'string' || !m['model']) { problems.push('an issue set group was dropped'); continue; }
      const sets = cleanSets(m['sets']);
      if (sets.length) issueSets.push({ model: m['model'], sets });
    }
  }
  const partitions: StoredPartitions[] = [];
  if (Array.isArray(j['partitions'])) {
    for (const raw of j['partitions'].slice(0, 20)) {
      const p = parseStored(raw);
      if (p.value) partitions.push(p.value); else problems.push(...p.problems);
    }
  }
  if (Array.isArray(j['trimmed']) && j['trimmed'].length) problems.push(`the writer left out: ${j['trimmed'].filter((x) => typeof x === 'string').join(', ')}`);
  return {
    value: {
      templates: cleanTemplates(j['templates']).filter((t) => okName(t.name)),
      extensions: { topicTypes: words(e['topicTypes']), topicStatuses: words(e['topicStatuses']), priorities: words(e['priorities']), topicLabels: words(e['topicLabels']) },
      issueSets, partitions, version, problems,
    },
    problems,
  };
}

// ---------------------------------------------------------------- merge: the incoming file wins on a name clash, local entries stay

/** By name: the incoming template replaces the local one of the same name; others are kept. Order: local first, new ones after. */
export function mergeTemplates(local: readonly FieldTemplate[], incoming: readonly FieldTemplate[]): { merged: FieldTemplate[]; added: number; replaced: number } {
  const by = new Map(incoming.map((t) => [t.name, t]));
  let replaced = 0;
  const merged = local.map((t) => {
    const n = by.get(t.name);
    if (!n) return t;
    by.delete(t.name);
    if (JSON.stringify(n) !== JSON.stringify(t)) replaced++;
    return n;
  });
  const added = by.size;
  return { merged: [...merged, ...by.values()], added, replaced };
}

export function mergeIssueSets(local: readonly IssueSet[], incoming: readonly IssueSet[]): { merged: IssueSet[]; added: number; replaced: number } {
  const by = new Map(incoming.map((s) => [s.name, s]));
  let replaced = 0;
  const merged = local.map((s) => {
    const n = by.get(s.name);
    if (!n) return s;
    by.delete(s.name);
    // a trimmed incoming set has no guids: keep the local ones until the next evaluation
    const next = n.guids.length === 0 && s.guids.length > 0 ? { ...n, guids: s.guids } : n;
    if (JSON.stringify(next) !== JSON.stringify(s)) replaced++;
    return next;
  });
  return { merged: [...merged, ...by.values()], added: by.size, replaced };
}

export const mergeWords = (local: readonly string[], incoming: readonly string[]): string[] => [...new Set([...local, ...incoming])];

// ---------------------------------------------------------------- headless (the `xray` CLI): the file travels with the issue list

const carriedFile = new WeakMap<object, ProjectFile>();

/** Keep the project file that came with an opened BCF, under the issue list object, so that a later write passes it on. */
export function rememberProjectFile(owner: object, pf: ProjectFile | undefined): void {
  if (pf) carriedFile.set(owner, pf);
}

/**
 * What a headless BCF write puts in the project file: what came in with the zip, with the computed partitions of the open model
 * (their stored form, when `stored()` gives one) replacing the incoming ones of the same model set. Templates: `base` and the incoming ones.
 */
export function headlessProjectData(owner: object | null, partitions: { stored?(): StoredPartitions | null } | null, base: readonly FieldTemplate[]): ProjectFileData & { templates: FieldTemplate[] } {
  const pf = owner ? carriedFile.get(owner) : undefined;
  const mine = partitions?.stored?.() ?? null;
  const parts = [...(pf?.partitions ?? []).filter((p) => !mine || p.modelSetId !== mine.modelSetId), ...(mine ? [mine] : [])];
  return { templates: mergeTemplates(base, pf?.templates ?? []).merged, extensions: pf?.extensions ?? {}, issueSets: pf?.issueSets ?? [], partitions: parts };
}
