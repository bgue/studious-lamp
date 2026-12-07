// prepareScript: the async step before a compile (docs/design/script-extensions.md A.8).
// parse -> collect needs -> prepare (per extension, cached) -> compile (sync). Pure: it uses only what the host hands it.

import type { Program } from './ast';
import { extension, findCollection } from './ext/registry';
import './ext';
import type { ExtData, ExtHost, ExtNeed, Unavailable } from './ext/types';
import { isUnavailable } from './ext/types';

/** Per extension, its option values and the words the script uses; only extensions that have a `prepare`. */
export function collectNeeds(program: Program): ExtNeed[] {
  const needs = new Map<string, ExtNeed>();
  const need = (ns: string): ExtNeed | null => {
    if (!extension(ns)?.prepare) return null;
    let n = needs.get(ns);
    if (!n) needs.set(ns, (n = { ns, options: {}, used: [] }));
    return n;
  };
  const walk = (v: unknown): void => {
    if (Array.isArray(v)) {
      for (const x of v) walk(x);
      return;
    }
    if (typeof v !== 'object' || v === null) return;
    const o = v as Record<string, unknown>;
    if (o.kind === 'useExt' && typeof o.ext === 'string') {
      const n = need(o.ext);
      if (n) for (const op of (o.options as Array<{ name: string; value: unknown }>) ?? []) n.options[op.name] = op.value;
    } else if (o.kind === 'ext' && typeof o.ext === 'string') need(o.ext)?.used.push(String(o.stmt ?? ''));
    else if (o.k === 'ext' && typeof o.ext === 'string') need(o.ext)?.used.push(String(o.set ?? ''));
    else if (o.kind === 'forEachIn' && typeof o.collection === 'string') {
      const c = findCollection(o.collection);
      if (c) need(c.hit.ext.ns)?.used.push(o.collection);
    }
    for (const k of Object.keys(o)) if (k !== 'node') walk(o[k]);
  };
  walk(program.body);
  return [...needs.values()];
}

const cache = new Map<string, ExtData | Unavailable>();

/** Forget what was prepared (a new model was opened, or a test). */
export function clearPrepared(): void {
  cache.clear();
}

/** Prepare what the script needs. The key of the cache is the extension, its options and the model identity; an unavailable answer is never cached. */
export async function prepareScript(program: Program, host: ExtHost): Promise<Record<string, ExtData | Unavailable>> {
  const out: Record<string, ExtData | Unavailable> = {};
  for (const n of collectNeeds(program)) {
    if (host.signal.aborted) break;
    const ext = extension(n.ns)!;
    const key = host.modelKey ? `${n.ns}|${JSON.stringify(n.options, (_k, v) => (typeof v === 'function' ? undefined : v))}|${host.modelKey}` : null;
    const hit = key ? cache.get(key) : undefined;
    if (hit) {
      out[n.ns] = hit;
      continue;
    }
    let r: ExtData | Unavailable;
    try {
      r = await ext.prepare!(n, host);
    } catch (e) {
      r = { unavailable: e instanceof Error ? e.message : String(e) };
    }
    out[n.ns] = r;
    if (key && !isUnavailable(r)) cache.set(key, r);
  }
  return out;
}
