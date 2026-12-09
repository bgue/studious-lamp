// Implementation of gapOps.ts: classification overrides over the classify service and issue raising over `window.__xrayClash`.

import { fail, msg, ok, plural } from './opKit';
import { getClassifyApi } from './featureApis';
import type { ClashCheck } from '../issues/clash';
import type { OpContext, OpImpl, OpOutcome } from './types';
import type { ClassifyResult } from '../classify/types';

const classify = () => getClassifyApi();
const NO_CLASSIFY = (): OpOutcome => fail('The classifier is not available.', 'poll_refused');
const idsOf = (ctx: OpContext, given?: string[]): string[] => [...new Set(given ?? ctx.selection.get())];

/** Put an element's earlier result back: its manual one, or the computed one that the override hid. */
function restore(api: NonNullable<ReturnType<typeof classify>>, id: string, before: ClassifyResult | undefined): void {
  api.removeOverride(id);
  if (!before) return;
  if (before.source === 'manual') api.override(id, { discipline: before.discipline.code, subDiscipline: before.subDiscipline?.code ?? null, masterformat: before.masterformat?.division ?? null });
  else api.adoptResults([before]);
}

export const classifyOverrideSet: OpImpl<{ elements?: string[]; discipline: string; subDiscipline?: string; division?: string }> = {
  execute(ctx, p) {
    const api = classify();
    if (!api) return NO_CLASSIFY();
    const ids = idsOf(ctx, p.elements);
    if (!ids.length) return fail('elements: give GlobalIds, or select elements first.', 'bad_params');
    const prior = new Map(api.results().map((r) => [r.id, r]));
    const done: string[] = [];
    const failed: string[] = [];
    let first = '';
    for (const id of ids) {
      try {
        api.override(id, { discipline: p.discipline, ...(p.subDiscipline !== undefined ? { subDiscipline: p.subDiscipline || null } : {}), ...(p.division !== undefined ? { masterformat: p.division || null } : {}) });
        done.push(id);
      } catch (e) {
        first ||= msg(e);
        failed.push(id);
        // The codes are the same for every element: a schema error stops at the first.
        if (/not in the schema/.test(msg(e))) break;
      }
    }
    if (!done.length) return fail(first || 'No element could be set.', 'bad_params');
    const out = ok(`${plural(done.length, 'element')} set to ${p.discipline}${failed.length ? `; ${failed.length} failed` : ''}`, { set: done.length, failed: failed.length }, { set: done.length, discipline: p.discipline, failed });
    return { ...out, undo: () => { const a = classify(); if (a) for (const id of done) restore(a, id, prior.get(id)); } };
  },
};

export const classifyOverrideClear: OpImpl<{ elements?: string[] }> = {
  execute(ctx, p) {
    const api = classify();
    if (!api) return NO_CLASSIFY();
    const ids = idsOf(ctx, p.elements);
    if (!ids.length) return fail('elements: give GlobalIds, or select elements first.', 'bad_params');
    const prior = new Map(api.results().map((r) => [r.id, r]));
    const had = ids.filter((id) => prior.get(id)?.source === 'manual');
    for (const id of had) api.removeOverride(id);
    const out = ok(had.length ? `${plural(had.length, 'hand-made result')} removed` : 'None of the elements had a hand-made result', { cleared: had.length, noOverride: ids.length - had.length });
    return had.length ? { ...out, undo: () => { const a = classify(); if (a) for (const id of had) { const b = prior.get(id)!; a.override(id, { discipline: b.discipline.code, subDiscipline: b.subDiscipline?.code ?? null, masterformat: b.masterformat?.division ?? null }); } } } : out;
  },
};

async function raise(ctx: OpContext, check: ClashCheck, p: { limit?: number; dryRun?: boolean }): Promise<OpOutcome> {
  const api = typeof window === 'undefined' ? undefined : window.__xrayClash;
  if (!api) return fail('The clash tools are not available.', 'poll_refused');
  const counts = api.preview(check);
  if (!counts) return fail(check === 'penetration' ? 'Run the penetrations check first (penetrations.run).' : 'Run the clearance check first.', 'poll_refused');
  if (p.dryRun) return ok(`${counts.fresh} new, ${counts.already} already raised, ${counts.resolved} not found in the latest run`, { fresh: counts.fresh, already: counts.already, resolved: counts.resolved }, { ...counts, raised: [] });
  if (!counts.fresh && !counts.resolved) return ok('Nothing new to raise', { fresh: 0 }, { ...counts, raised: [] });
  if (p.limit === undefined && counts.fresh > api.config.maxBatch) return fail(`${counts.fresh} new results is more than ${api.config.maxBatch} issues at once. Give limit (the worst first), or dryRun to count.`, 'limit');
  let r;
  try { r = await api.raise(check, p.limit !== undefined ? { limit: p.limit } : {}); } catch (e) { return fail(msg(e)); }
  if (r.cancelled) return fail('Raising was cancelled.', 'cancelled');
  const v = { ...r.counts, raised: r.raised, failed: r.failed.length, skipped: r.skipped, flagged: r.flagged, backAgain: r.backAgain, closable: r.closable };
  const out = ok(`${plural(r.raised.length, 'issue')} raised${r.failed.length ? `, ${r.failed.length} failed` : ''}${r.skipped ? `, ${r.skipped} left out by the limit` : ''}`, { raised: r.raised.length, failed: r.failed.length, skipped: r.skipped, flagged: r.flagged }, v);
  const issues = ctx.issues;
  return r.raised.length && issues ? { ...ok(out.ok ? out.summary : undefined, { raised: r.raised.length, failed: r.failed.length, skipped: r.skipped, flagged: r.flagged }, v), undo: () => { issues.remove(r.raised); } } as OpOutcome : out;
}

export const clashRaiseIssues: OpImpl<{ check?: ClashCheck; limit?: number; dryRun?: boolean }> = { execute: (ctx, p) => raise(ctx, p.check ?? 'penetration', p) };
export const penetrationsRaiseIssues: OpImpl<{ limit?: number; dryRun?: boolean }> = { execute: (ctx, p) => raise(ctx, 'penetration', p) };
