// Issue relations: resolving a reference such as ABC-123 to an issue or an element, and the query functions built on it
// (sameLevel, same, distance, planDistance). Pure. Design: docs/design/issue-relations.md sections 2 and 3.
// The reference is resolved once, when the query is compiled; a text that matches nothing, or several things in the same tier, is a
// QueryError at the position of the text.

import { viewerToIfc } from '../bcf/model';
import type { Vec3 } from '../bcf/model';
import { QueryError, compareValues, modelTable } from '../query';
import type { Accessor, CallArg, Value } from '../query';
import type { SceneModel } from '../types';
import type { FieldTopic, IssueTable } from './fieldTypes';

export type RefTier = 'pin' | 'externalId' | 'serverId' | 'index' | 'guid' | 'title' | 'globalId' | 'tag' | 'name';

/** A reference that did not resolve: nothing matched, or `candidates` (at most 8 lines) matched in the same tier. */
export class RefError extends Error {
  constructor(message: string, readonly candidates: string[] = []) {
    super(message);
    this.name = 'RefError';
  }
}

/** What a relation needs of its reference. */
export interface RefInfo {
  kind: 'issue' | 'element';
  tier: RefTier;
  /** One line naming it, for messages and the list. */
  label: string;
  /** The issue, for an issue reference. */
  issue?: FieldTopic;
  /** Pin, or centre of the element bounds. IFC project frame, metres. */
  position: Vec3 | null;
  /** The reference's value of a column key (`level`, `unit`, `Set.Prop`...), or null. */
  value(key: string): Value;
}

const MAX_CANDIDATES = 8;
const norm = (s: string | undefined | null): string => (s ?? '').trim().toLowerCase();
const issueLine = (t: FieldTopic): string => `${t.pinNumber !== undefined ? `#${t.pinNumber} ` : ''}"${t.title}"${t.field?.externalId ? ` (${t.field.externalId})` : ''}`;

function pick(ref: string, tier: string, found: Array<{ line: string }>): void {
  if (found.length > 1) {
    const shown = found.slice(0, MAX_CANDIDATES).map((f) => f.line);
    throw new RefError(`"${ref}" is ambiguous (${found.length} ${tier} match): ${shown.join('; ')}${found.length > shown.length ? `; and ${found.length - shown.length} more` : ''}`, shown);
  }
}

/** The column key `same()` and the relation forms use: the partition roles and `level` under their names, anything else as written. */
export function relationKey(key: string): string {
  const l = key.trim().toLowerCase();
  return l === 'storey' ? 'level' : ['unit', 'part', 'cell', 'level', 'zone', 'system', 'facility'].includes(l) ? l : key.trim();
}

/**
 * Resolve a reference against the issues first (pin number, external id, server id or BCF index, guid, exact title), then the elements
 * of the model (GlobalId, tag, name). The first tier with a match decides. Throws RefError.
 */
export function resolveRef(refText: string, table: IssueTable, model: SceneModel | null): RefInfo {
  const ref = refText.trim();
  if (!ref) throw new RefError('The reference is empty: give an issue id such as ABC-123, #12, or an element tag');
  const T = table.topics;
  const tiers: Array<[RefTier, string, (t: FieldTopic) => boolean]> = [];
  const pin = /^#(\d+)$/.exec(ref);
  if (pin) tiers.push(['pin', 'pin number', (t) => t.pinNumber === Number(pin[1])]);
  tiers.push(
    ['externalId', 'external id', (t) => norm(t.field?.externalId) === norm(ref)],
    ['serverId', 'server id', (t) => norm(t.serverAssignedId) === norm(ref)],
    ['index', 'BCF index', (t) => /^\d+$/.test(ref) && t.index === Number(ref)],
    ['guid', 'guid', (t) => norm(t.guid) === norm(ref)],
    ['title', 'title', (t) => norm(t.title) === norm(ref)],
  );
  for (const [tier, what, test] of tiers) {
    const found = T.filter(test).map((t) => ({ t, line: issueLine(t) }));
    if (!found.length) continue;
    pick(ref, what, found);
    return issueRef(table, T.indexOf(found[0]!.t), tier);
  }
  if (model) {
    const els = model.elements;
    const gid = model.byGlobalId.get(ref);
    if (gid !== undefined && els[gid]) return elementRef(model, gid, 'globalId');
    for (const [tier, what, test] of [
      ['tag', 'tag', (e: SceneModel['elements'][number]) => norm(String(e.props?.['Attr.Tag'] ?? '')) === norm(ref)],
      ['name', 'name', (e: SceneModel['elements'][number]) => norm(e.name) === norm(ref)],
    ] as const) {
      const found = els.filter(test).map((e) => ({ id: e.id, line: `${e.name || e.ifcClass} (${e.ifcClass}, ${e.globalId})` }));
      if (!found.length) continue;
      pick(ref, `element ${what}`, found);
      return elementRef(model, found[0]!.id, tier);
    }
  }
  throw new RefError(`No issue or element matches "${ref}". Use an external id (ABC-123), a pin number (#12), a title, or an element tag, name or GlobalId`);
}

function issueRef(table: IssueTable, row: number, tier: RefTier): RefInfo {
  const t = table.topics[row]!;
  return {
    kind: 'issue', tier, issue: t, label: issueLine(t),
    position: t.pin ? [...t.pin.position] as Vec3 : null,
    value(key) {
      const a = table.accessor(relationKey(key));
      return a ? a(row) : null;
    },
  };
}

function elementRef(model: SceneModel, id: number, tier: RefTier): RefInfo {
  const e = model.elements[id]!;
  const b = e.bounds;
  const mt = modelTable(model);
  return {
    kind: 'element', tier, label: `${e.name || e.ifcClass} (${e.ifcClass})`,
    position: viewerToIfc([(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2], model.originShift ?? [0, 0, 0]),
    value(key) {
      const k = relationKey(key);
      const a = mt.accessor(k === 'level' ? 'storey' : k);
      return a ? a(id) : null;
    },
  };
}

// ---------------------------------------------------------------- the query functions

export const RELATION_FUNCTIONS = ['sameLevel', 'same', 'distance', 'planDistance'] as const;
const FN = new Map<string, (typeof RELATION_FUNCTIONS)[number]>(RELATION_FUNCTIONS.map((f) => [f.toLowerCase(), f]));

const dist3 = (a: Vec3, b: Vec3): number => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
const dist2 = (a: Vec3, b: Vec3): number => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** The metres between two points: 3D, or in plan (x, y). */
export const distanceBetween = (a: Vec3, b: Vec3, plan: boolean): number => (plan ? dist2(a, b) : dist3(a, b));

/**
 * The accessor of a function call over the rows of an issue table (`IssueTable.call`). Throws QueryError at the argument for an unknown
 * function, a wrong argument count or kind, an unresolvable reference, or a reference that lacks what the relation needs.
 */
export function relationCall(table: IssueTable, model: SceneModel | null, name: string, args: readonly CallArg[], pos: number): Accessor {
  const fn = FN.get(name.toLowerCase());
  if (!fn) throw new QueryError(`Unknown function ${name}( ): use ${RELATION_FUNCTIONS.map((f) => `${f}( )`).join(', ')}`, pos);
  const want = fn === 'same' ? 2 : 1;
  if (args.length !== want) throw new QueryError(`${fn}( ) takes ${want === 2 ? "a reference and a key, such as same('ABC-123', 'unit')" : `a reference, such as ${fn}('ABC-123')`}; found ${args.length} argument${args.length === 1 ? '' : 's'}`, args[want]?.pos ?? pos);
  for (const a of args) if (typeof a.value !== 'string') throw new QueryError(`${fn}( ): the ${a === args[0] ? 'reference' : 'key'} must be text in quotes`, a.pos);
  const refArg = args[0]!;
  let ref: RefInfo;
  try {
    ref = resolveRef(String(refArg.value), table, model);
  } catch (e) {
    if (e instanceof RefError) throw new QueryError(`${fn}( ): ${e.message}`, refArg.pos);
    throw e;
  }
  const rows = table.size;
  if (fn === 'distance' || fn === 'planDistance') {
    if (!ref.position) throw new QueryError(`${fn}( ): ${ref.label} has no pin position`, refArg.pos);
    const p = ref.position;
    const plan = fn === 'planDistance';
    const T = table.topics;
    return (r) => (r < rows && T[r]!.pin ? distanceBetween(T[r]!.pin!.position, p, plan) : null);
  }
  const key = fn === 'sameLevel' ? 'level' : relationKey(String(args[1]!.value));
  const acc = table.accessor(key);
  const want0 = ref.value(key);
  if (want0 === null) throw new QueryError(`${fn}( ): ${ref.label} has no ${key === 'level' ? 'level' : `value for ${key}`}`, refArg.pos);
  if (!acc) return () => null;
  return (r) => {
    const v = acc(r);
    const c = compareValues(v, want0);
    return c === null ? null : c === 0;
  };
}
