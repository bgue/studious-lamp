// Issue relations: the query text of a relation, reading one back out of a query, and the pure core of `issues.related`. Pure.
// Design: docs/design/issue-relations.md sections 4 and 6.

import type { Vec3 } from '../bcf/model';
import { literal, parseQuery, quoteIdent } from '../query';
import type { Expr, Operand } from '../query';
import type { SceneModel } from '../types';
import { applyFilter } from './fieldFilter';
import type { FieldTopic, IssueTable } from './fieldTypes';
import { RefError, distanceBetween, relationKey, resolveRef } from './relations';

/** The relations of the quick form and the operator. A `Set.Prop` is also accepted by the operator (`relationQuery`). */
export type RelationName = 'level' | 'unit' | 'part' | 'cell' | 'zone' | 'system' | 'distance' | 'planDistance';
export const RELATION_NAMES: readonly RelationName[] = ['level', 'unit', 'part', 'cell', 'zone', 'system', 'distance', 'planDistance'];

export interface RelationSpec {
  /** The reference: ABC-123, #12, an element tag... */
  ref: string;
  /** A RelationName or a `Set.Prop`. */
  relation: string;
  /** Metres, for `distance` and `planDistance`. */
  within?: number;
  /** Topic types (any when empty). */
  types?: readonly string[];
}

const q = (s: string): string => literal(s);

/** The query text of a relation. Throws Error for a distance relation without a positive `within`. */
export function relationQuery(r: RelationSpec): string {
  const parts: string[] = [];
  const types = (r.types ?? []).map((t) => t.trim()).filter(Boolean);
  if (types.length) parts.push(types.length === 1 ? `${quoteIdent('type')} = ${q(types[0]!)}` : `${quoteIdent('type')} IN (${types.map(q).join(', ')})`);
  const rel = r.relation.trim();
  if (rel === 'distance' || rel === 'planDistance') {
    if (!(typeof r.within === 'number' && r.within > 0 && Number.isFinite(r.within))) throw new Error(`${rel} needs a distance in metres greater than 0`);
    parts.push(`${rel}(${q(r.ref)}) <= ${r.within}`);
  } else if (rel === 'level') parts.push(`sameLevel(${q(r.ref)})`);
  else parts.push(`same(${q(r.ref)}, ${q(relationKey(rel))})`);
  return parts.join(' AND ');
}

/** A relation found in a query: the first relation function in it. */
export interface ActiveRelation {
  fn: 'sameLevel' | 'same' | 'distance' | 'planDistance';
  ref: string;
  /** `same`: the key. */
  key?: string;
  /** Distance functions compared with `<` or `<=` to a number: the radius in metres. */
  within?: number;
}

const FNS = new Map<string, ActiveRelation['fn']>([['samelevel', 'sameLevel'], ['same', 'same'], ['distance', 'distance'], ['plandistance', 'planDistance']]);

function callOf(o: Operand): ActiveRelation | null {
  if (o.kind !== 'call') return null;
  const fn = FNS.get(o.name.toLowerCase());
  const ref = o.args[0]?.value;
  if (!fn || typeof ref !== 'string') return null;
  const key = o.args[1]?.value;
  return { fn, ref, ...(typeof key === 'string' ? { key } : {}) };
}

/** The first relation of a query (depth first), with the radius when it is `distance(..) <= N`. Null for no relation or a syntax error. */
export function relationOf(query: string): ActiveRelation | null {
  if (!/[a-z]\s*\(/i.test(query)) return null;
  let ast: Expr;
  try { ast = parseQuery(query); } catch { return null; }
  const walk = (e: Expr): ActiveRelation | null => {
    switch (e.kind) {
      case 'and': case 'or':
        for (const x of e.items) { const r = walk(x); if (r) return r; }
        return null;
      case 'not': return walk(e.expr);
      case 'cmp': {
        const l = callOf(e.left);
        if (l) {
          if ((l.fn === 'distance' || l.fn === 'planDistance') && (e.op === '<=' || e.op === '<') && e.right.kind === 'lit' && typeof e.right.value === 'number') l.within = e.right.value;
          return l;
        }
        return callOf(e.right);
      }
      case 'between': { const l = callOf(e.left); if (l && e.hi.kind === 'lit' && typeof e.hi.value === 'number') l.within = e.hi.value; return l; }
      case 'truthy': return callOf(e.operand);
      case 'isnull': return callOf(e.left);
      default: return null;
    }
  };
  return walk(ast);
}

/** What the list, the pins and the ring need of an active relation. */
export interface RelationView {
  relation: ActiveRelation;
  /** The reference when it resolves, else null (the query then reports the error). */
  refLabel: string | null;
  /** Guid of the reference issue (highlighted in the list). */
  refGuid: string | null;
  /** The reference pin, IFC frame. */
  refPosition: Vec3 | null;
  /** Distance functions only: guid -> metres for every issue with a pin. */
  distances: ReadonlyMap<string, number>;
}

export function relationView(relation: ActiveRelation, table: IssueTable, model: SceneModel | null): RelationView {
  let ref;
  try { ref = resolveRef(relation.ref, table, model); } catch (e) { if (e instanceof RefError) return { relation, refLabel: null, refGuid: null, refPosition: null, distances: new Map() }; throw e; }
  const distances = new Map<string, number>();
  if ((relation.fn === 'distance' || relation.fn === 'planDistance') && ref.position) {
    for (const t of table.topics) if (t.pin) distances.set(t.guid, distanceBetween(t.pin.position, ref.position, relation.fn === 'planDistance'));
  }
  return { relation, refLabel: ref.label, refGuid: ref.issue?.guid ?? null, refPosition: ref.position, distances };
}

// ---------------------------------------------------------------- the operator core

export interface RelatedRow {
  topic: FieldTopic;
  /** Metres to the reference (3D, or in plan for `planDistance`); null without a pin or for a non-distance relation. */
  distance: number | null;
}
export interface RelatedResult {
  query: string;
  reference: { label: string; kind: 'issue' | 'element'; guid?: string };
  rows: RelatedRow[];
}

/** The issues in a relation to a reference. Throws RefError or Error with the message to show. */
export function relatedIssues(table: IssueTable, model: SceneModel | null, spec: RelationSpec): RelatedResult {
  const query = relationQuery(spec);
  const hit = applyFilter(table, query);
  if (hit.error) throw new Error(hit.error.bare);
  const ref = resolveRef(spec.ref, table, model);
  const plan = spec.relation === 'planDistance';
  const withDistance = (spec.relation === 'distance' || plan) && ref.position;
  const rows = hit.rows.map((r): RelatedRow => {
    const topic = table.topics[r]!;
    return { topic, distance: withDistance && topic.pin ? distanceBetween(topic.pin.position, ref.position!, plan) : null };
  });
  if (withDistance) rows.sort((a, b) => (a.distance ?? Infinity) - (b.distance ?? Infinity));
  return { query, reference: { label: ref.label, kind: ref.kind, ...(ref.issue ? { guid: ref.issue.guid } : {}) }, rows };
}
