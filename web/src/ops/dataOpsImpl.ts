// Implementations of the data operators (`dataOps.ts`). They work on `ctx.model`, `ctx.partitions` and `ctx.issues`, so they run in the viewer and
// headless. Facts hold counts and enum-like words only: no names, no GlobalIds.

import { EXPORT_SCHEMA } from '../selectionSets';
import { toCsv } from '../tools/csv';
import type { ElementRecord } from '../types';
import type { OpContext, OpImpl, OpOutcome } from './types';

const bad = (message: string): OpOutcome => ({ ok: false, error: { code: 'bad_params', message } });
const r3 = (x: number): number => Math.round(x * 1000) / 1000;
const SAFE_WORD = /^[A-Za-z0-9_.:-]{1,40}$/;

// ---------------------------------------------------------------- quantities

type QParams = { by?: string; scheme?: string; sum?: string; where?: string };
interface Row { group: string; count: number; sum?: number }

const boxVolume = (b: ElementRecord['bounds']): number => Math.max(0, b[3] - b[0]) * Math.max(0, b[4] - b[1]) * Math.max(0, b[5] - b[2]);

async function quantityRows(ctx: OpContext, p: QParams): Promise<{ rows: Row[]; by: string; sum?: string } | OpOutcome> {
  const m = ctx.model!;
  const scene = m.scene;
  const by = p.by ?? 'class';
  let els = scene.elements;
  if (p.where) {
    let ids: string[];
    try { ids = m.query(p.where); } catch (e) { return bad(`where: ${e instanceof Error ? e.message : 'bad criteria'}`); }
    const keep = new Set(ids);
    els = els.filter((e) => keep.has(e.globalId));
  }
  const storeyName = new Map(scene.storeys.map((s) => [s.id, s.name]));
  let keyOf: (e: ElementRecord) => string;
  if (by === 'class') keyOf = (e) => e.ifcClass;
  else if (by === 'storey') keyOf = (e) => (e.storey === null ? '(no storey)' : storeyName.get(e.storey) ?? `storey ${e.storey}`);
  else if (by === 'material') keyOf = (e) => e.material || '(none)';
  else if (by === 'file') keyOf = (e) => e.file ?? m.files[0]?.name ?? '(model)';
  else if (by === 'partition') {
    if (!ctx.partitions) return { ok: false, error: { code: 'poll_refused', message: 'No location partitions are available.' } };
    const set = await ctx.partitions.ensure();
    const scheme = p.scheme ? set.schemes.find((s) => s.id === p.scheme || s.kind === p.scheme) : set.schemes.find((s) => s.inPath) ?? set.schemes[0];
    if (!scheme) return bad(p.scheme ? `scheme: no scheme "${p.scheme}"` : 'the model has no partition scheme');
    keyOf = (e) => { const i = scheme.cellOf[e.id] ?? -1; return i < 0 ? '(none)' : scheme.cells[i]?.name ?? '(none)'; };
  } else return bad(`by: unknown grouping "${by}"`);
  const sumKey = p.sum;
  const value = (e: ElementRecord): number | null => {
    if (!sumKey) return null;
    if (sumKey === 'bounds.volume') return boxVolume(e.bounds);
    const v = e.props?.[sumKey];
    return typeof v === 'number' ? v : typeof v === 'string' && v.trim() !== '' && Number.isFinite(Number(v)) ? Number(v) : null;
  };
  const acc = new Map<string, Row>();
  for (const e of els) {
    const k = keyOf(e);
    let r = acc.get(k);
    if (!r) { r = { group: k, count: 0, ...(sumKey ? { sum: 0 } : {}) }; acc.set(k, r); }
    r.count++;
    const v = value(e);
    if (v !== null && r.sum !== undefined) r.sum += v;
  }
  const rows = [...acc.values()].sort((a, b) => (a.group < b.group ? -1 : a.group > b.group ? 1 : 0));
  for (const r of rows) if (r.sum !== undefined) r.sum = r3(r.sum);
  return { rows, by, ...(sumKey ? { sum: sumKey } : {}) };
}

const isOutcome = (x: unknown): x is OpOutcome => typeof x === 'object' && x !== null && 'ok' in x;

export const quantitiesTable: OpImpl<QParams> = {
  async execute(ctx, p) {
    const q = await quantityRows(ctx, p);
    if (isOutcome(q)) return q;
    const total = { count: q.rows.reduce((a, r) => a + r.count, 0), ...(q.sum ? { sum: r3(q.rows.reduce((a, r) => a + (r.sum ?? 0), 0)) } : {}) };
    return { ok: true, value: { by: q.by, rows: q.rows, total }, summary: `${total.count} elements in ${q.rows.length} group${q.rows.length === 1 ? '' : 's'} by ${q.by}`, facts: { groups: q.rows.length, elements: total.count, by: q.by } };
  },
};

export const quantitiesExport: OpImpl<QParams> = {
  async execute(ctx, p) {
    const q = await quantityRows(ctx, p);
    if (isOutcome(q)) return q;
    const header = [q.by, 'count', ...(q.sum ? [q.sum] : [])];
    const csv = toCsv(header, q.rows.map((r) => [r.group, r.count, ...(q.sum ? [r.sum ?? 0] : [])]));
    await ctx.io.write('quantities.csv', csv, 'text/csv;charset=utf-8');
    return { ok: true, value: { rows: q.rows.length, bytes: csv.length }, summary: `Wrote quantities.csv with ${q.rows.length} rows`, facts: { rows: q.rows.length, by: q.by } };
  },
};

// ---------------------------------------------------------------- distance

export const measureDistance: OpImpl<{ a: string; b: string }> = {
  execute(ctx, p) {
    const by = ctx.model!.scene.byGlobalId;
    const els = ctx.model!.scene.elements;
    const ia = by.get(p.a);
    const ib = by.get(p.b);
    if (ia === undefined) return bad('a: no element of the model has this GlobalId');
    if (ib === undefined) return bad('b: no element of the model has this GlobalId');
    const A = els[ia]!.bounds;
    const B = els[ib]!.bounds;
    const gap = [0, 1, 2].map((i) => Math.max(0, A[i]! - B[i + 3]!, B[i]! - A[i + 3]!));
    const g = Math.hypot(gap[0]!, gap[1]!, gap[2]!);
    const ca = [0, 1, 2].map((i) => (A[i]! + A[i + 3]!) / 2);
    const cb = [0, 1, 2].map((i) => (B[i]! + B[i + 3]!) / 2);
    // viewer frame is Y up; report in the IFC frame (x, y, z up) like the measure tool: dz is the height difference
    const dx = cb[0]! - ca[0]!;
    const dz = cb[1]! - ca[1]!;
    const dy = -(cb[2]! - ca[2]!);
    const centres = Math.hypot(dx, dy, dz);
    const value = { gap: r3(g), centres: r3(centres), dx: r3(dx), dy: r3(dy), dz: r3(dz) };
    return { ok: true, value, summary: `Gap ${value.gap} m, centres ${value.centres} m apart`, facts: { gap: value.gap, centres: value.centres, dz: value.dz } };
  },
};

// ---------------------------------------------------------------- model summary

export const modelSummary: OpImpl<{ scheme?: string }> = {
  async execute(ctx, p) {
    const port = ctx.partitions;
    if (!port) return { ok: false, error: { code: 'poll_refused', message: 'No location partitions are available.' } };
    const set = await port.ensure();
    const els = ctx.model!.scene.elements;
    const chosen = p.scheme ? set.schemes.filter((s) => s.id === p.scheme || s.kind === p.scheme) : set.schemes;
    if (p.scheme && !chosen.length) return bad(`scheme: no scheme "${p.scheme}"`);
    const schemes = chosen.map((s) => {
      const cells = s.cells.map((c) => ({ cell: c.key, name: c.name, count: c.count, ...(c.retired ? { retired: true } : {}) })).filter((c) => !c.retired || c.count > 0);
      const out: Record<string, unknown> = { id: s.id, kind: s.kind, label: s.label, origin: s.origin, inPath: s.inPath, coverage: r3(s.coverage), cells };
      if (p.scheme) {
        const top = s.cells.map(() => new Map<string, number>());
        for (const e of els) { const i = s.cellOf[e.id] ?? -1; if (i >= 0) { const m = top[i]!; m.set(e.ifcClass, (m.get(e.ifcClass) ?? 0) + 1); } }
        out['cells'] = cells.map((c) => {
          const i = s.cells.findIndex((x) => x.key === c.cell);
          const classes = [...(top[i] ?? new Map<string, number>())].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)).slice(0, 3).map(([ifcClass, n]) => ({ ifcClass, n }));
          return { ...c, classes };
        });
      }
      return out;
    });
    const cells = schemes.reduce((a, s) => a + (s['cells'] as unknown[]).length, 0);
    return { ok: true, value: { profile: set.profile, elements: els.length, schemes }, summary: `${schemes.length} scheme${schemes.length === 1 ? '' : 's'}, ${cells} cells (${set.profile})`, facts: { schemes: schemes.length, cells, elements: els.length, profile: set.profile } };
  },
};

// ---------------------------------------------------------------- sets

export const setsExport: OpImpl<{ name: string; criteria: string; model?: string }> = {
  async execute(ctx, p) {
    let gids: string[];
    try { gids = ctx.model!.query(p.criteria); } catch (e) { return bad(`criteria: ${e instanceof Error ? e.message : 'bad criteria'}`); }
    const model = p.model && SAFE_WORD.test(p.model) ? p.model : 'model';
    const doc = { schema: EXPORT_SCHEMA, model, sets: [{ name: p.name, globalIds: gids, kind: 'criteria', query: p.criteria }] };
    await ctx.io.write('sets.json', JSON.stringify(doc, null, 2) + '\n', 'application/json');
    return { ok: true, value: { members: gids.length }, summary: `Wrote sets.json with 1 set of ${gids.length} elements`, facts: { sets: 1, members: gids.length } };
  },
};

// ---------------------------------------------------------------- issues

function count(list: Iterable<string | undefined>): Record<string, number> {
  const m = new Map<string, number>();
  for (const v of list) { const k = v && v.trim() ? v : '(none)'; m.set(k, (m.get(k) ?? 0) + 1); }
  return Object.fromEntries([...m].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)));
}

export const issuesSummary: OpImpl = {
  execute(ctx) {
    const topics = ctx.issues?.topics() ?? [];
    const byStatus = count(topics.map((t) => t.topicStatus));
    const byType = count(topics.map((t) => t.topicType));
    const byPriority = count(topics.map((t) => t.priority));
    const withPin = topics.filter((t) => !!t.pin).length;
    return {
      ok: true, value: { total: topics.length, byStatus, byType, byPriority, withPin },
      summary: `${topics.length} issue${topics.length === 1 ? '' : 's'}: ${Object.entries(byStatus).map(([k, n]) => `${n} ${k}`).join(', ') || 'none'}`,
      facts: { total: topics.length, statuses: Object.keys(byStatus).length, types: Object.keys(byType).length, withPin },
    };
  },
};
