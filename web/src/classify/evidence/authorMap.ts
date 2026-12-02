// The mapping from the classification references that an author put in the IFC (Uniclass 2015, OmniClass, MasterFormat) to our codes, and the
// exclusion of the references that our own save wrote. Data: public/classification/author-map.json (schema `xray-classify-author-map/1`),
// imported the way default-schema.json is, so it reaches the single-file build and Node. Pure, no DOM.
// Design: docs/design/classification-consensus.md, "B. Consensus, step 1".
import json from '../../../public/classification/author-map.json';
import type { ClassificationSchema } from '../types';
import type { AuthorRef } from '../evidenceTypes';

export interface AuthorMapRule {
  /** Normalised prefix of the code (see `normaliseCode`). */
  prefix: string;
  discipline?: string;
  subDiscipline?: string;
  /** A MasterFormat division, two digits. */
  division?: string;
  facet?: { Trade?: string; Material?: string };
  /** 0..1: how far the mapping is right when the author's code is what the prefix names. */
  trust: number;
}

export interface AuthorMapSystem {
  id: string;
  /** Regular expression (case-insensitive) tested on the classification's name and source. */
  match: string;
  rules: AuthorMapRule[];
}

export interface AuthorMap {
  schema: 'xray-classify-author-map/1';
  systems: AuthorMapSystem[];
}

/** Fixed trust of an author reference whose code is exactly the rule's prefix, and of one that only starts with it (design: 0.8 and 0.5). */
export const TRUST_EXACT = 0.8;
export const TRUST_PREFIX = 0.5;

/** Lower case; spaces, dots, dashes and underscores become one `_`; a code of digits only is split in pairs ("033000" -> "03_30_00"). */
export function normaliseCode(code: string): string {
  const t = code.trim().toLowerCase();
  if (/^\d{4,8}$/.test(t) && t.length % 2 === 0) return t.replace(/(\d\d)(?=\d)/g, '$1_');
  return t.replace(/[\s.\-_]+/g, '_').replace(/^_+|_+$/g, '');
}

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);

/** Check a map file and drop what is not well formed. Returns the map and the problems found. */
export function parseAuthorMap(v: unknown): { map: AuthorMap; problems: string[] } {
  const problems: string[] = [];
  const map: AuthorMap = { schema: 'xray-classify-author-map/1', systems: [] };
  if (!isObj(v) || v['schema'] !== 'xray-classify-author-map/1' || !Array.isArray(v['systems'])) {
    return { map, problems: ['The author map is not an "xray-classify-author-map/1" file with a "systems" list.'] };
  }
  for (const s of v['systems'] as unknown[]) {
    if (!isObj(s) || typeof s['id'] !== 'string' || typeof s['match'] !== 'string' || !Array.isArray(s['rules'])) { problems.push('A system needs an "id", a "match" and "rules".'); continue; }
    try { new RegExp(s['match'], 'i'); } catch { problems.push(`The "match" of system ${s['id']} is not a regular expression.`); continue; }
    const rules: AuthorMapRule[] = [];
    for (const r of s['rules'] as unknown[]) {
      if (!isObj(r) || typeof r['prefix'] !== 'string' || !r['prefix'] || typeof r['trust'] !== 'number' || !(r['trust'] > 0 && r['trust'] <= 1)) { problems.push(`A rule of ${s['id']} needs a "prefix" and a "trust" above 0 and up to 1.`); continue; }
      const f = isObj(r['facet']) ? r['facet'] : null;
      rules.push({
        prefix: normaliseCode(r['prefix']),
        ...(typeof r['discipline'] === 'string' ? { discipline: r['discipline'] } : {}),
        ...(typeof r['subDiscipline'] === 'string' ? { subDiscipline: r['subDiscipline'] } : {}),
        ...(typeof r['division'] === 'string' ? { division: r['division'] } : {}),
        ...(f ? { facet: { ...(typeof f['Trade'] === 'string' ? { Trade: f['Trade'] } : {}), ...(typeof f['Material'] === 'string' ? { Material: f['Material'] } : {}) } } : {}),
        trust: r['trust'],
      });
    }
    map.systems.push({ id: s['id'], match: s['match'], rules });
  }
  return { map, problems };
}

export const DEFAULT_AUTHOR_MAP: AuthorMap = parseAuthorMap(json).map;

/** How many rules each system of a map has (the coverage report). */
export function authorMapCoverage(map: AuthorMap = DEFAULT_AUTHOR_MAP): Record<string, number> {
  return Object.fromEntries(map.systems.map((s) => [s.id, s.rules.length]));
}

export interface MappedRef {
  ref: AuthorRef;
  /** The id of the system of the map that the reference belongs to, or null (unknown system). */
  system: string | null;
  /** The rule with the longest prefix, or null: the reference is unmapped and never votes. */
  rule: AuthorMapRule | null;
  /** The code is exactly the rule's prefix. */
  exact: boolean;
  /** Fixed trust (0.8 exact, 0.5 prefix) times the rule's own trust; 0 when unmapped. */
  weight: number;
}

const regexOf = new Map<string, RegExp>();
const re = (m: string): RegExp => regexOf.get(m) ?? (regexOf.set(m, new RegExp(m, 'i')), regexOf.get(m)!);

/** Map one reference: find its system by name and source, then the longest rule prefix of its normalised code. */
export function mapAuthorRef(ref: AuthorRef & { source?: string }, map: AuthorMap = DEFAULT_AUTHOR_MAP): MappedRef {
  // by the classification's name first (an OmniClass file may name CSI as its publisher), then by its source
  const sys = map.systems.find((s) => re(s.match).test(ref.system)) ?? (ref.source ? map.systems.find((s) => re(s.match).test(ref.source!)) : undefined);
  const none: MappedRef = { ref, system: sys?.id ?? null, rule: null, exact: false, weight: 0 };
  if (!sys) return none;
  const code = normaliseCode(ref.code);
  let best: AuthorMapRule | null = null;
  for (const r of sys.rules) {
    if (code === r.prefix || code.startsWith(`${r.prefix}_`)) { if (!best || r.prefix.length > best.prefix.length) best = r; }
  }
  if (!best) return none;
  const exact = code === best.prefix;
  return { ref, system: sys.id, rule: best, exact, weight: Math.round((exact ? TRUST_EXACT : TRUST_PREFIX) * best.trust * 1000) / 1000 };
}

/** The relation name our save writes (`XRAY_DEFAULTS.relClassificationName` in ifcsave/plan.ts; a test keeps the two equal). */
export const OWN_REL_NAME = 'Xray classification';
/** The source text our save writes for the discipline system when the schema says none (`XRAY_DEFAULTS.disciplineSystemSource`). */
const OWN_SOURCE = 'project';

/** Name and source of the discipline system that our save writes (the same rule as `systemMeta` of ifcsave/additions.ts; a test keeps them equal). */
export function ownDisciplineSystem(schema: ClassificationSchema): { name: string; source: string } {
  const given = schema.systems?.discipline;
  return { name: given?.name ?? schema.codeList ?? schema.title, source: given?.source ?? OWN_SOURCE };
}

/** What the reader keeps of a reference besides the contract's fields. */
export type RawRefLike = AuthorRef & { source?: string; rel?: string };

/**
 * Is this reference one that our own save wrote? Yes when its relation is the one our save names, or when its classification is the schema's
 * discipline system (name or source equal to the schema's `systemMeta`). The MasterFormat system is not excluded by name alone: an author may
 * use it too; ours is recognised by its relation (and, in the reader, by its place after the block marker).
 */
export function isOwnRef(ref: RawRefLike, schema: ClassificationSchema): boolean {
  if (ref.rel === OWN_REL_NAME) return true;
  const m = ownDisciplineSystem(schema);
  const sys = ref.system.trim().toLowerCase();
  const src = (ref.source ?? '').trim().toLowerCase();
  return (sys !== '' && sys === m.name.trim().toLowerCase()) || (src !== '' && src === m.source.trim().toLowerCase() && (sys === '' || sys === m.name.trim().toLowerCase()));
}

/** The references of an element that count as the author's: our own are left out. */
export function authorRefsOf(refs: readonly RawRefLike[] | undefined, schema: ClassificationSchema): RawRefLike[] {
  return (refs ?? []).filter((r) => !isOwnRef(r, schema));
}
