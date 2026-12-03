// From the parameters and the outcome of a run to the `op.run` ledger event (`OpRunRecord`, docs/design/operators.md section 6): canonical,
// private values dropped, files reduced to a hash and a size, long strings and GlobalId lists to a hash, then the ledger's own scrub.
// Facts keep numbers, booleans and enum-like strings only. Pure.

import { scrub } from '../ledger/privacy';
import { sha256HexSync } from '../ledger/sha256';
import { canonical, canonicalJson } from './schema';
import type { AnyOp, OpErrorCode, OpHost, OpOutcome, OpParams, OpRunRecord, OpSchema, OpValue, OpVia } from './types';

export const LONG_STRING = 200;
export const LONG_ID_LIST = 50;

/** What the host knows of a file parameter after it read it. */
export type FileFacts = (ref: { $file: string }) => { sha256: string; bytes: number } | undefined;

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);

function reduce(schema: OpSchema | undefined, v: unknown, files: FileFacts | undefined): OpValue | undefined {
  if (schema?.['x-private']) return undefined;
  if (schema?.format === 'file' && isObj(v) && typeof v['$file'] === 'string') {
    const f = files?.({ $file: v['$file'] });
    return { sha256: f?.sha256 ?? '', bytes: f?.bytes ?? 0 };
  }
  if (typeof v === 'string') return v.length > LONG_STRING ? { chars: v.length, sha256: sha256HexSync(v) } : v;
  if (Array.isArray(v)) {
    if (schema?.items?.format === 'globalId' && v.length > LONG_ID_LIST) return { count: v.length, sha256: sha256HexSync(canonicalJson(v)) };
    const out: OpValue[] = [];
    for (const x of v) { const r = reduce(schema?.items, x, files); if (r !== undefined) out.push(r); }
    return out;
  }
  if (isObj(v)) {
    const out: { [k: string]: OpValue } = {};
    for (const k of Object.keys(v).sort()) {
      const r = reduce(schema?.properties?.[k], v[k], files);
      if (r !== undefined) out[k] = r;
    }
    return out;
  }
  return v as OpValue;
}

/** The parameters as the ledger holds them. */
export function recordParams(schema: OpSchema, params: OpParams, files?: FileFacts): OpParams {
  const r = reduce(schema, params, files) as OpParams;
  return scrub(canonical(r) as OpParams);
}

const ENUM_LIKE = /^[^\s]{0,40}$/;

/** Facts the ledger may hold: finite numbers, booleans, strings without spaces of at most 40 characters. Anything else is left out. */
export function cleanFacts(facts: Record<string, number | boolean | string> | undefined): Record<string, number | boolean | string> | undefined {
  if (!facts) return undefined;
  const out: Record<string, number | boolean | string> = {};
  for (const k of Object.keys(facts).sort()) {
    const v = facts[k];
    if (typeof v === 'number' ? Number.isFinite(v) : typeof v === 'boolean' ? true : typeof v === 'string' && ENUM_LIKE.test(v)) out[k] = v as never;
  }
  return Object.keys(out).length ? out : undefined;
}

export const factsDigest = (facts: Record<string, number | boolean | string> | undefined): string => sha256HexSync(canonicalJson(facts ?? {}));

export function buildRecord(op: AnyOp, o: { via: OpVia; host: OpHost; params: OpParams; outcome: OpOutcome; files?: FileFacts }): OpRunRecord {
  const rec: OpRunRecord = { op: op.id, v: op.version, via: o.via, host: o.host, params: recordParams(op.params, o.params, o.files), ok: o.outcome.ok };
  if (o.outcome.ok) {
    const facts = cleanFacts(o.outcome.facts);
    if (facts) rec.facts = facts;
    rec.digest = factsDigest(facts);
  } else {
    rec.code = o.outcome.error.code as OpErrorCode;
  }
  return rec;
}
