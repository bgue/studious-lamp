// Implementations of `classify.run` and `classify.export`. Headless they run the rules of the classifier over the scene (no decision model, no
// network, no stored state); in the viewer they use the classifier of the panel, which records its own ledger event.

import { exportCsv, exportJson } from '../classify/results';
import type { ClassifyResult } from '../classify/types';
import { getClassifyApi } from './featureApis';
import type { OpContext, OpImpl, OpOutcome } from './types';

type Scope = 'all' | 'selection';

export async function headlessRun(ctx: OpContext, scope: Scope): Promise<{ results: ClassifyResult[]; schema: unknown; needsReview: number } | OpOutcome> {
  const only = scope === 'selection' ? ctx.selection.get() : undefined;
  if (only && only.length === 0) return { ok: false, error: { code: 'poll_refused', message: 'Nothing is selected.' } };
  const [{ classifyModel }, { defaultSchema }] = await Promise.all([import('../classify/batch'), import('../classify/schema')]);
  const schema = defaultSchema();
  const r = await classifyModel(ctx.model!.scene, { schema, provider: null, facets: ['discipline'], ...(only ? { only } : {}), signal: ctx.signal });
  return { results: r.results, schema, needsReview: r.stats.needsReview };
}

const isOutcome = (x: unknown): x is OpOutcome => typeof x === 'object' && x !== null && 'ok' in x;

function byDiscipline(results: readonly ClassifyResult[]): Record<string, number> {
  const m = new Map<string, number>();
  for (const r of results) m.set(r.discipline.code, (m.get(r.discipline.code) ?? 0) + 1);
  return Object.fromEntries([...m].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)));
}

export const classifyRun: OpImpl<{ scope?: Scope }> = {
  async execute(ctx, p) {
    const scope = p.scope ?? 'all';
    if (ctx.viewer) {
      const api = getClassifyApi();
      if (!api) return { ok: false, error: { code: 'poll_refused', message: 'The classifier is not available.' } };
      const results = await api.classify(scope === 'selection' ? 'selection' : 'all');
      const by = byDiscipline(results);
      const needsReview = results.filter((r) => r.needsReview).length;
      return { ok: true, value: { elements: results.length, byDiscipline: by, needsReview }, summary: `Classified ${results.length} elements, ${needsReview} need review`, facts: { elements: results.length, disciplines: Object.keys(by).length, needsReview } };
    }
    const h = await headlessRun(ctx, scope);
    if (isOutcome(h)) return h;
    const by = byDiscipline(h.results);
    return { ok: true, value: { elements: h.results.length, byDiscipline: by, needsReview: h.needsReview }, summary: `Classified ${h.results.length} elements by rules, ${h.needsReview} need review`, facts: { elements: h.results.length, disciplines: Object.keys(by).length, needsReview: h.needsReview } };
  },
};

export const classifyExport: OpImpl<{ format?: 'csv' | 'json'; scope?: Scope }> = {
  async execute(ctx, p) {
    const format = p.format ?? 'csv';
    let text: string;
    let count: number;
    if (ctx.viewer) {
      const api = getClassifyApi();
      if (!api) return { ok: false, error: { code: 'poll_refused', message: 'The classifier is not available.' } };
      if (api.results().length === 0) return { ok: false, error: { code: 'poll_refused', message: 'There are no classification results yet; run classify.run first.' } };
      text = api.export(format);
      count = api.results().length;
    } else {
      const h = await headlessRun(ctx, p.scope ?? 'all');
      if (isOutcome(h)) return h;
      count = h.results.length;
      text = format === 'csv' ? exportCsv(h.results) : exportJson(h.results, h.schema as never, null, ctx.model!.files[0]?.name ?? 'model');
    }
    const name = `classification.${format}`;
    await ctx.io.write(name, text, format === 'csv' ? 'text/csv;charset=utf-8' : 'application/json');
    return { ok: true, value: { results: count, bytes: text.length }, summary: `Wrote ${name} with ${count} results`, facts: { results: count, format } };
  },
};
