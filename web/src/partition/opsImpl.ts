// Implementations of the partition operators. Loaded on the first run (`ops.ts`). They work on `ctx.partitions`, so they run in the viewer and
// headless. Facts hold counts and enum-like words only: no cell name, no tag, no GlobalId (partitions.md section 7).

import type { OpImpl, OpOutcome, OpParams } from '../ops/types';
import type { ComputeRun } from './runtime';
import type { PartitionParams, SchemeKind } from './types';

const bad = (message: string): OpOutcome => ({ ok: false, error: { code: 'bad_params', message } });

/** The schemes of a run as plain data: ids, roles, counts, coverage; no cell names. */
export function summarise(run: ComputeRun): Record<string, unknown> {
  const set = run.set;
  const x = run.extras;
  const out: Record<string, unknown> = {
    profile: set.profile,
    hash: set.hash,
    elements: run.report.elements,
    schemes: set.schemes.map((s) => ({ id: s.id, kind: s.kind, role: s.role, origin: s.origin, inPath: s.inPath, cells: s.cells.filter((c) => !c.retired).length, coverage: Math.round(s.coverage * 1000) / 1000 })),
    skipped: set.skipped.map((k) => ({ kind: k.kind, reason: k.reason })),
  };
  if (x.clusterCounts) out['clusterCounts'] = x.clusterCounts;
  if (x.tagSuggestion) out['tagSuggestion'] = { pattern: x.tagSuggestion.pattern, score: Math.round(x.tagSuggestion.score * 100) / 100, cells: x.tagSuggestion.cells.length, confirmed: false };
  return out;
}

export const partitionCompute: OpImpl<Partial<PartitionParams> & OpParams> = {
  async execute(ctx, p) {
    const port = ctx.partitions;
    if (!port) return { ok: false, error: { code: 'poll_refused', message: 'No location partitions are available.' } };
    const patch: Partial<PartitionParams> = {};
    for (const k of ['profile', 'clusterGap', 'seedMaxLength', 'chainageBin', 'corridor', 'bandMinGap', 'tagPattern'] as const) if (p[k] !== undefined) (patch as Record<string, unknown>)[k] = p[k];
    if (p.off !== undefined) patch.off = [...(p.off as SchemeKind[])];
    if (p.on !== undefined) patch.on = [...(p.on as SchemeKind[])];
    let run: ComputeRun;
    try { run = await port.compute(patch); } catch (e) {
      return { ok: false, error: { code: 'failed', message: e instanceof Error ? e.message : 'The partitions could not be computed.' } };
    }
    const value = summarise(run);
    const inPath = run.set.schemes.filter((s) => s.inPath).length;
    const cells = run.set.schemes.reduce((a, s) => a + s.cells.filter((c) => !c.retired).length, 0);
    const wants = run.set.params.tagPattern === null && run.extras.tagSuggestion ? ' A tag prefix is suggested; confirm it with tagPattern.' : '';
    return {
      ok: true,
      value,
      summary: `${run.set.schemes.length} schemes, ${cells} cells, ${inPath} in the path (${run.set.profile}).${wants}`,
      facts: { profile: run.set.profile, schemes: run.set.schemes.length, inPath, cells, elements: run.report.elements, skipped: run.set.skipped.length, hash: run.set.hash.slice(0, 16) },
    };
  },
};

export const partitionLocate: OpImpl<{ globalId?: string; point?: number[]; tag?: string }> = {
  async execute(ctx, p) {
    const port = ctx.partitions;
    if (!port) return { ok: false, error: { code: 'poll_refused', message: 'No location partitions are available.' } };
    if (p.globalId === undefined && p.point === undefined && p.tag === undefined) return bad('give a globalId, a point or a tag');
    if (p.point !== undefined && p.point.length !== 3) return bad('point: needs three numbers, x y z');
    if (p.globalId !== undefined && !ctx.model?.scene.byGlobalId.has(p.globalId)) return bad('globalId: no element of the model has it');
    await port.ensure();
    const q: { globalId?: string; point?: [number, number, number]; tag?: string } = {};
    if (p.globalId !== undefined) q.globalId = p.globalId;
    if (p.point !== undefined) q.point = [p.point[0]!, p.point[1]!, p.point[2]!];
    if (p.tag !== undefined) q.tag = p.tag;
    const path = port.locate(q);
    return { ok: true, value: { text: path.text, entries: path.entries.map((e) => ({ ...e })) }, summary: path.text || 'No location found', facts: { entries: path.entries.length } };
  },
};

export const partitionRename: OpImpl<{ scheme: string; cell: string; name: string }> = {
  async execute(ctx, p) {
    const port = ctx.partitions;
    if (!port) return { ok: false, error: { code: 'poll_refused', message: 'No location partitions are available.' } };
    await port.ensure();
    if (!port.rename(p.scheme, p.cell, p.name)) return bad('scheme and cell must name a cell of the partitions, and the name must not be empty');
    return { ok: true, value: { renamed: true }, summary: 'Renamed one cell', facts: { renamed: 1 } };
  },
};
