// The operator registry and its run pipeline (docs/design/operators.md section 3). Pure but for `load`: ledger, undo and the parameter
// dialog are hooks the host sets. Never throws from `run`; a throw inside an operator becomes `internal`, logged without the params.

import { buildRecord, cleanFacts, factsDigest } from './record';
import { gate } from './gate';
import { MAX_PARAMS_CHARS, checkParams, secretProperties } from './schema';
import type {
  AnyOp, OpContext, OpError, OpErrorCode, OpImpl, OpListEntry, OpManifest, OpNeed, OpOutcome, OpParams, OpRegistry, OpRunRecord, OpSurface, RunOptions, ViewerOpContext,
} from './types';

export interface RegistryHooks {
  /** One `op.run` event. Called for `ledger: 'run'` operators after they ran. */
  ledger?(rec: OpRunRecord): void;
  /** `undo: 'own'`: the inverse of a run, as one undo entry. */
  pushUndo?(label: string, undo: () => void | Promise<void>): void;
  /** The dialog (viewer): the parameters, or null when the user cancelled. Used when the operator has no `invoke`. */
  askForm?(op: AnyOp, initial: OpParams, ctx: ViewerOpContext): Promise<OpParams | null>;
}

const fail = (code: OpErrorCode, message: string): OpOutcome => ({ ok: false, error: { code, message } });

/** The fixed sentence for a need that is not met, or null. Order of the design: model, selection, viewer, issues, partitions, geometry. */
export function needRefusal(need: OpNeed, ctx: OpContext): OpError | null {
  switch (need) {
    case 'model': return ctx.model ? null : { code: 'no_model', message: 'No model is open.' };
    case 'selection': {
      // `count` is an optional shortcut of the viewer's port: a palette open must not copy a big selection once per operator
      const s = ctx.selection as typeof ctx.selection & { count?(): number };
      return (s.count ? s.count() : s.get().length) > 0 ? null : { code: 'poll_refused', message: 'Nothing is selected.' };
    }
    case 'viewer': return ctx.viewer ? null : { code: 'needs_viewer', message: ctx.host === 'cli' ? 'This operator needs the viewer; it cannot run from the command line.' : 'This operator needs the viewer.' };
    case 'issues': return ctx.issues ? null : { code: 'poll_refused', message: 'No issues are loaded.' };
    case 'partitions': return ctx.partitions ? null : { code: 'poll_refused', message: 'No location partitions are available.' };
    case 'geometry': return ctx.viewer?.app.geometry ? null : { code: 'poll_refused', message: 'This needs the model geometry, which is not loaded.' };
  }
}

export function needsRefusal(needs: readonly OpNeed[], ctx: OpContext): OpError | null {
  for (const n of needs) { const r = needRefusal(n, ctx); if (r) return r; }
  return null;
}

const ID = /^[a-z][A-Za-z0-9]*(\.[A-Za-z][A-Za-z0-9]*)+$/;
const NEEDS_EXPENSIVE: ReadonlySet<string> = new Set(['write', 'export', 'destructive']);

export interface Registry extends OpRegistry {
  readonly hooks: RegistryHooks;
  /** The needs and `poll` as a structured refusal (the code the run would give), or null. */
  refusal(id: string, ctx: OpContext): OpError | null;
  /** Start loading the implementation (cached); keys call it when they see the operator is enabled, so the run itself does not wait for the chunk. */
  preload(id: string): void;
}

export function createRegistry(hooks: RegistryHooks = {}): Registry {
  const ops = new Map<string, AnyOp>();
  const impls = new Map<string, Promise<OpImpl>>();
  const loaded = new Map<string, OpImpl>();
  const running = new Set<string>();
  const listeners = new Set<() => void>();
  const changed = (): void => { for (const l of listeners) l(); };

  const refusal = (id: string, ctx: OpContext): OpError | null => {
    const op = ops.get(id);
    if (!op) return { code: 'unknown_op', message: `No operator "${id}".` };
    const n = needsRefusal(op.needs, ctx);
    if (n) return n;
    let why: string | null = null;
    try { why = op.poll ? op.poll(ctx) : null; } catch { why = 'This operator could not be checked.'; }
    return why ? { code: 'poll_refused', message: why } : null;
  };

  const load = (op: AnyOp): Promise<OpImpl> => {
    let p = impls.get(op.id);
    if (!p) {
      p = op.load();
      impls.set(op.id, p);
      p.then((i) => { if (impls.get(op.id) === p) loaded.set(op.id, i); }, () => { if (impls.get(op.id) === p) impls.delete(op.id); });
    }
    return p;
  };

  const reg: Registry = {
    hooks,
    register<P extends OpParams, R>(op: OpManifest<P, R>): () => void {
      if (!ID.test(op.id)) throw new Error(`operator id "${op.id}" is not dotted`);
      const secret = secretProperties(op.params);
      if (secret.length) throw new Error(`operator ${op.id}: parameter ${secret[0]} looks like a key or token; operators take none`);
      if (op.effect === 'view' || op.effect === 'read') { if (op.ledger === 'run') throw new Error(`operator ${op.id}: only operators that change data are recorded`); }
      if (op.surfaces.includes('script') && op.effect !== 'read' && op.effect !== 'view' && op.effect !== 'export') throw new Error(`operator ${op.id}: only read, view and export operators may have the script surface`);
      ops.set(op.id, op as AnyOp);
      impls.delete(op.id);
      loaded.delete(op.id);
      changed();
      return () => { if (ops.get(op.id) === (op as AnyOp)) { ops.delete(op.id); impls.delete(op.id); loaded.delete(op.id); changed(); } };
    },
    get: (id) => ops.get(id),
    list(filter) {
      const t = filter?.text?.trim().toLowerCase();
      return [...ops.values()].filter((o) => (!filter?.surface || o.surfaces.includes(filter.surface)) && (!filter?.group || o.group === filter.group)
        && (!t || `${o.id} ${o.label} ${o.description ?? ''}`.toLowerCase().includes(t)));
    },
    onChanged(cb) { listeners.add(cb); return () => listeners.delete(cb); },
    poll: (id, ctx) => refusal(id, ctx)?.message ?? null,
    refusal,
    preload(id) { const op = ops.get(id); if (op) void load(op).catch(() => undefined); },

    run(id, params, ctx, o = {}) {
      const op = ops.get(id);
      if (!op) return Promise.resolve(fail('unknown_op', `No operator "${id}".`));
      // 2. defaults and validation
      let size = 0;
      try { size = JSON.stringify(params ?? {}).length; } catch { return Promise.resolve(fail('bad_params', 'params: not plain JSON')); }
      if (size > MAX_PARAMS_CHARS) return Promise.resolve(fail('limit', 'The parameters are over 256 KB.'));
      const checked = checkParams(op.params, params ?? {});
      if (!checked.ok) return Promise.resolve(fail('bad_params', checked.message));
      const p = checked.params;
      // 3 and 4. needs, then poll
      const why = refusal(id, ctx);
      if (why) return Promise.resolve({ ok: false, error: why });
      // 5. gate by effect and via
      const g = gate(op.effect, ctx.via, { ...(o.confirmed !== undefined ? { confirmed: o.confirmed } : {}), ...(o.scriptExport ? { scriptExport: true } : {}), replay: op.replay });
      if (g) return Promise.resolve({ ok: false, error: g });
      if (NEEDS_EXPENSIVE.has(op.effect) && running.has(id)) return Promise.resolve(fail('busy', `${op.label} is already running.`));
      running.add(id);

      // 8. ledger and undo, then release
      const finish = (outcome: OpOutcome, params: OpParams): OpOutcome => {
        running.delete(id);
        if (op.ledger === 'run') {
          try { hooks.ledger?.(buildRecord(op, { via: ctx.via, host: ctx.host, params, outcome })); } catch { /* the ledger must not break the run */ }
        }
        if (op.undo === 'own' && outcome.ok && outcome.undo) {
          try { hooks.pushUndo?.(op.label, outcome.undo); } catch { /* no undo stack */ }
        }
        return outcome;
      };
      const internal = (e: unknown): OpOutcome => {
        console.error(`[ops] ${id}: failed`, e instanceof Error ? e.message : 'error');
        return fail('internal', `${op.label} failed unexpectedly.`);
      };
      // 7. execute. With the implementation already loaded and no dialog, it runs inside this call (a key press is
      // synchronous: Escape clears the selection before the next event); the returned promise is then already settled.
      const exec = (impl: OpImpl, params: OpParams): Promise<OpOutcome> => {
        if (ctx.signal.aborted) { running.delete(id); return Promise.resolve(fail('cancelled', 'Cancelled.')); }
        let out: OpOutcome | Promise<OpOutcome>;
        try { out = impl.execute(ctx, params); } catch (e) { return Promise.resolve(finish(internal(e), params)); }
        if (out instanceof Promise) return out.then((r) => finish(r, params), (e) => finish(internal(e), params));
        return Promise.resolve(finish(out, params));
      };
      const dialog = !!o.ask && !!ctx.viewer;
      const ready = loaded.get(id);
      if (ready && !dialog) return exec(ready, p);
      return (async (): Promise<OpOutcome> => {
        let impl: OpImpl;
        try { impl = await load(op); } catch (e) {
          running.delete(id);
          console.error(`[ops] ${id}: could not load`, e instanceof Error ? e.message : 'error');
          return fail('internal', `${op.label} could not be loaded.`);
        }
        let q = p;
        // 6. ask. (The dialog needs the implementation's `invoke`, so it loads first.)
        if (dialog) {
          const vctx = ctx as ViewerOpContext;
          let got: OpParams | null;
          try { got = impl.invoke ? ((await impl.invoke(vctx, p)) as OpParams | null) : hooks.askForm ? await hooks.askForm(op, p, vctx) : p; } catch { running.delete(id); return fail('internal', `${op.label} could not ask for its parameters.`); }
          if (!got) { running.delete(id); return fail('cancelled', 'Cancelled.'); }
          const again = checkParams(op.params, got);
          if (!again.ok) { running.delete(id); return fail('bad_params', again.message); }
          q = again.params;
        }
        return exec(impl, q);
      })();
    },
  };
  return reg;
}

/** The manifests as plain entries (`xray ops list --json`, MCP `op_list`, the palette). With a context, `refused` says why one cannot run now. */
export function listEntries(reg: OpRegistry, o: { surface?: OpSurface; group?: string; text?: string; ctx?: OpContext } = {}): OpListEntry[] {
  const { ctx, ...filter } = o;
  return reg.list(filter).map((op) => {
    const e: OpListEntry = { id: op.id, label: op.label, group: op.group, version: op.version, params: op.params, effect: op.effect, needs: op.needs, undo: op.undo, surfaces: op.surfaces };
    if (op.description) e.description = op.description;
    const why = ctx ? reg.poll(op.id, ctx) : null;
    if (why) e.refused = why;
    return e;
  });
}

/** Run a recorded `op.run` again (replay): refuses another version, runs with `via: 'replay'`, compares the digest of the facts. */
export async function replayRecord(reg: OpRegistry, ctx: OpContext, rec: OpRunRecord): Promise<{ digest?: string; same: boolean } | { noted: true } | { problem: string }> {
  const op = reg.get(rec.op);
  if (!op) return { problem: `operator ${rec.op} is not known here` };
  if (op.replay !== 'rerun') return { noted: true };
  if (op.version !== rec.v) return { problem: `operator ${rec.op} is version ${op.version}, the ledger has ${rec.v}` };
  const r = await reg.run(rec.op, rec.params, { ...ctx, via: 'replay' });
  if (!r.ok) return { problem: `${r.error.code}: ${r.error.message}` };
  const digest = factsDigest(cleanFacts(r.facts));
  return { digest, same: rec.digest === undefined || rec.digest === digest };
}
