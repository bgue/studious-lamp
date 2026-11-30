// The decisions file `.xrd.json` (schema id `xray-classify-decisions/1`): what people decided about a review package, small, one per
// reviewer session, mergeable. Pure: it builds, serializes, parses, checks and merges; no DOM, no file access. Design:
// docs/design/classification-offline.md, sections 6 and 10.
//
// Each decision carries the signature of the element it was made on (`sig`, decisionSig.ts), so a decision about an element that has
// changed since is found and not applied (xrdApply.ts). Privacy: the reviewer's name is written only when the caller passes the explicit
// opt-in (`includeReviewer`); `parseXrd` keeps nothing but the fields below, so nothing else a file carries is passed on. Determinism:
// decisions are sorted and every object has a fixed key order, so equal decisions give equal bytes.

import type { ElementSignature } from './decisionSig';

export const XRD_SCHEMA_ID = 'xray-classify-decisions/1';

export const XRD_ACTIONS = ['accept', 'change', 'unsure', 'reject'] as const;
export type XrdAction = (typeof XRD_ACTIONS)[number];
export const XRD_SCOPES = ['element', 'signature'] as const;
export type XrdScope = (typeof XRD_SCOPES)[number];
export type XrdFieldValue = string | number | boolean;

export interface XrdDecision {
  /** ISO time of the decision. */
  at: string;
  file: string;
  /** The element; for scope `signature` the element the decision was made on. */
  globalId: string;
  facet: string;
  action: XrdAction;
  /** The accepted or chosen code. Required for `accept` and `change`; null otherwise. */
  code: string | null;
  fields: Record<string, XrdFieldValue>;
  scope: XrdScope;
  /** Scope `signature`: the signature id of the package (`s17`) that the decision covers. */
  signature?: string;
  note: string | null;
  /** The element as it was when decided; absent when the decision was made without a model (a package alone). */
  sig?: ElementSignature;
}

export interface XrdPackageRef {
  /** sha256 of the review package text this was decided on; null when no package was loaded. */
  sha256: string | null;
  models: Array<{ file: string; sha256: string }>;
}

export interface XrdFile {
  schema: typeof XRD_SCHEMA_ID;
  package: XrdPackageRef;
  session: { started: string; tool: string; reviewer: string | null };
  decisions: XrdDecision[];
}

export interface XrdOptions {
  package?: Partial<XrdPackageRef>;
  started: string;
  tool: string;
  reviewer?: string | null;
  /** The explicit opt-in. Without it the reviewer is null, whatever name is passed. */
  includeReviewer?: boolean;
  decisions: readonly XrdDecision[];
}

const cmp = (a: string, b: string): number => (a < b ? -1 : a > b ? 1 : 0);

const sortedFields = (f: Record<string, XrdFieldValue> | undefined): Record<string, XrdFieldValue> =>
  Object.fromEntries(Object.entries(f ?? {}).sort(([a], [b]) => cmp(a, b)));

function cleanSig(s: ElementSignature): ElementSignature {
  return {
    v: s.v, a: s.a, p: s.p,
    st: s.st ? { name: s.st.name, elevation: s.st.elevation } : null,
    ...(s.g ? { g: [...s.g] } : {}),
  };
}

/** One decision with a fixed key order and sorted fields. */
export function normaliseDecision(d: XrdDecision): XrdDecision {
  return {
    at: d.at, file: d.file, globalId: d.globalId, facet: d.facet, action: d.action, code: d.code ?? null,
    fields: sortedFields(d.fields), scope: d.scope,
    ...(d.scope === 'signature' && d.signature ? { signature: d.signature } : {}),
    note: d.note ?? null,
    ...(d.sig ? { sig: cleanSig(d.sig) } : {}),
  };
}

const order = (a: XrdDecision, b: XrdDecision): number =>
  cmp(a.at, b.at) || cmp(a.file, b.file) || cmp(a.globalId, b.globalId) || cmp(a.facet, b.facet) || cmp(a.scope, b.scope) || cmp(a.action, b.action) || cmp(a.code ?? '', b.code ?? '');

export function buildXrd(o: XrdOptions): XrdFile {
  const reviewer = o.includeReviewer === true && o.reviewer && o.reviewer.trim() ? o.reviewer.trim().slice(0, 80) : null;
  const models = [...(o.package?.models ?? [])].map((m) => ({ file: m.file, sha256: m.sha256 })).sort((a, b) => cmp(a.file, b.file));
  return {
    schema: XRD_SCHEMA_ID,
    package: { sha256: o.package?.sha256 ?? null, models },
    session: { started: o.started, tool: o.tool, reviewer },
    decisions: o.decisions.map(normaliseDecision).sort(order),
  };
}

/** The file as text: 1-space indent, a final newline (like the package). */
export const serializeXrd = (f: XrdFile): string => JSON.stringify(f, null, 1) + '\n';

// ---------------------------------------------------------------- reading

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const text = (v: unknown): v is string => typeof v === 'string';
const validTime = (v: unknown): v is string => text(v) && !Number.isNaN(Date.parse(v));

function parseSig(v: unknown): ElementSignature | undefined {
  if (!isObj(v) || !text(v['a']) || typeof v['v'] !== 'number') return undefined;
  const st = isObj(v['st']) && text(v['st']['name']) && typeof v['st']['elevation'] === 'number' ? { name: v['st']['name'], elevation: v['st']['elevation'] } : null;
  const g = Array.isArray(v['g']) && v['g'].length === 11 && v['g'].every((x) => typeof x === 'number') ? (v['g'] as number[]) : undefined;
  return { v: v['v'], a: v['a'], p: text(v['p']) ? v['p'] : null, st, ...(g ? { g } : {}) };
}

function parseDecision(v: unknown, i: number, errs: string[]): XrdDecision | null {
  const at = `decisions[${i}]`;
  if (!isObj(v)) { errs.push(`${at} must be an object.`); return null; }
  const n = errs.length;
  if (!validTime(v['at'])) errs.push(`${at} needs "at" as an ISO time.`);
  if (!text(v['file']) || !v['file']) errs.push(`${at} needs "file".`);
  if (!text(v['globalId']) || !v['globalId']) errs.push(`${at} needs "globalId".`);
  if (!text(v['facet']) || !v['facet']) errs.push(`${at} needs "facet".`);
  if (!XRD_ACTIONS.includes(v['action'] as XrdAction)) errs.push(`${at} "action" must be ${XRD_ACTIONS.join(', ')}.`);
  const scope = v['scope'] === undefined ? 'element' : v['scope'];
  if (!XRD_SCOPES.includes(scope as XrdScope)) errs.push(`${at} "scope" must be element or signature.`);
  const needsCode = v['action'] === 'accept' || v['action'] === 'change';
  if (needsCode && (!text(v['code']) || !v['code'])) errs.push(`${at} needs a "code" for ${String(v['action'])}.`);
  else if (v['code'] !== undefined && v['code'] !== null && !text(v['code'])) errs.push(`${at} "code" must be text or null.`);
  const fields: Record<string, XrdFieldValue> = {};
  if (v['fields'] !== undefined) {
    if (!isObj(v['fields'])) errs.push(`${at} "fields" must be an object.`);
    else for (const [k, x] of Object.entries(v['fields'])) { if (typeof x === 'string' || typeof x === 'number' || typeof x === 'boolean') fields[k] = x; else errs.push(`${at} field "${k}" must be text, a number or true or false.`); }
  }
  if (scope === 'signature' && !(text(v['signature']) && v['signature'])) errs.push(`${at} with scope signature needs "signature".`);
  if (v['note'] !== undefined && v['note'] !== null && !text(v['note'])) errs.push(`${at} "note" must be text or null.`);
  if (errs.length > n) return null;
  const sig = parseSig(v['sig']);
  return normaliseDecision({
    at: v['at'] as string, file: v['file'] as string, globalId: v['globalId'] as string, facet: v['facet'] as string, action: v['action'] as XrdAction,
    code: text(v['code']) && v['code'] ? v['code'] : null, fields, scope: scope as XrdScope,
    ...(scope === 'signature' ? { signature: v['signature'] as string } : {}),
    note: text(v['note']) && v['note'] ? v['note'] : null,
    ...(sig ? { sig } : {}),
  });
}

/** Problems with a file read from disk (plain messages); empty when it is a decisions file this tool understands. */
export function checkXrd(v: unknown): string[] {
  const errs: string[] = [];
  if (!isObj(v)) return ['The decisions file must be a JSON object.'];
  if (v['schema'] !== XRD_SCHEMA_ID) errs.push(`"schema" must be ${XRD_SCHEMA_ID}.`);
  const p = v['package'];
  if (!isObj(p)) errs.push('"package" is missing.');
  else if (!Array.isArray(p['models'])) errs.push('"package.models" must be a list.');
  if (!isObj(v['session'])) errs.push('"session" is missing.');
  else if (!validTime(v['session']['started'])) errs.push('"session.started" must be an ISO time.');
  if (!Array.isArray(v['decisions'])) errs.push('"decisions" must be a list.');
  else v['decisions'].forEach((d, i) => { parseDecision(d, i, errs); });
  return errs.slice(0, 20);
}

/** Read a decisions file from text or an object. `file` is null when `errors` is not empty. Only the known fields are kept. */
export function parseXrd(input: unknown): { file: XrdFile | null; errors: string[] } {
  let v = input;
  if (typeof input === 'string') {
    try { v = JSON.parse(input); } catch { return { file: null, errors: ['The decisions file is not valid JSON.'] }; }
  }
  const errors = checkXrd(v);
  if (errors.length || !isObj(v)) return { file: null, errors };
  const p = v['package'] as Record<string, unknown>;
  const s = v['session'] as Record<string, unknown>;
  const errs: string[] = [];
  const decisions = (v['decisions'] as unknown[]).map((d, i) => parseDecision(d, i, errs)).filter((d): d is XrdDecision => !!d);
  const models = (p['models'] as unknown[]).filter(isObj).filter((m) => text(m['file']) && text(m['sha256'])).map((m) => ({ file: m['file'] as string, sha256: m['sha256'] as string }));
  return {
    file: {
      schema: XRD_SCHEMA_ID,
      package: { sha256: text(p['sha256']) ? p['sha256'] : null, models },
      session: { started: s['started'] as string, tool: text(s['tool']) ? s['tool'] : '', reviewer: text(s['reviewer']) && s['reviewer'] ? s['reviewer'] : null },
      decisions,
    },
    errors: [],
  };
}

// ---------------------------------------------------------------- merging

const stripFed = (gid: string): string => gid.replace(/~\d+$/, '');
/** The item a decision is about: an element and facet, or a signature and facet. */
export const decisionKey = (d: Pick<XrdDecision, 'scope' | 'file' | 'globalId' | 'signature' | 'facet'>): string =>
  d.scope === 'signature' ? `s\u0001${d.file}\u0001${d.signature ?? ''}\u0001${d.facet}` : `e\u0001${d.file}\u0001${stripFed(d.globalId)}\u0001${d.facet}`;

const sameValue = (a: XrdDecision, b: XrdDecision): boolean => a.action === b.action && a.code === b.code && JSON.stringify(a.fields) === JSON.stringify(b.fields);

export interface XrdConflict {
  key: string;
  file: string;
  globalId: string;
  facet: string;
  scope: XrdScope;
  /** The differing decisions, with the index of the file each came from. */
  decisions: Array<{ from: number; decision: XrdDecision }>;
}

export interface XrdMerge {
  decisions: XrdDecision[];
  conflicts: XrdConflict[];
}

/**
 * Merge decisions files (section 6). Within one file the latest decision of an item wins (a later line wins a tie). Across files equal
 * decisions merge; different ones are a conflict, listed and left undecided, unless `prefer` names the index of a file whose decision wins.
 */
export function mergeXrd(files: readonly XrdFile[], o: { prefer?: number } = {}): XrdMerge {
  const perFile = files.map((f) => {
    const m = new Map<string, XrdDecision>();
    f.decisions.forEach((d) => {
      const k = decisionKey(d);
      const cur = m.get(k);
      if (!cur || d.at >= cur.at) m.set(k, d);
    });
    return m;
  });
  const keys = [...new Set(perFile.flatMap((m) => [...m.keys()]))].sort(cmp);
  const decisions: XrdDecision[] = [];
  const conflicts: XrdConflict[] = [];
  for (const k of keys) {
    const mine = perFile.map((m, from) => ({ from, decision: m.get(k)! })).filter((x) => x.decision);
    const first = mine[0]!.decision;
    const distinct = mine.filter((x, i) => mine.findIndex((y) => sameValue(y.decision, x.decision)) === i);
    if (distinct.length === 1) {
      decisions.push(mine.reduce((a, x) => (x.decision.at >= a.at ? x.decision : a), first));
      continue;
    }
    const pref = o.prefer === undefined ? undefined : mine.find((x) => x.from === o.prefer);
    if (pref) { decisions.push(pref.decision); continue; }
    conflicts.push({ key: k, file: first.file, globalId: first.globalId, facet: first.facet, scope: first.scope, decisions: mine });
  }
  decisions.sort(order);
  return { decisions, conflicts };
}
