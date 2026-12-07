// Implementations of `revision.compare` and `revision.report` (ops/reviewOps.ts). Loaded on the first run. Both run headless: the comparison is by
// GlobalId and attributes of two IFC files (the headless model keeps no triangles, so there is no geometry signature and no move or reshape
// is seen). In the viewer they open the banner of the revision plugin, or export the report of its open walk.

import { getRevision } from '../ops/featureApis';
import type { OpContext, OpFileRef, OpImpl, OpOutcome } from '../ops/types';
import type { SceneModel } from '../types';
import { diffModels } from './diff';
import { reportFileNames, revisionReportCsv, revisionSummaryMd } from './report';
import { snapshotOf } from './snapshot';
import type { ModelSnapshot, RevisionDiff } from './types';

type FileParam = { [key: string]: string };
const ref = (f: FileParam): OpFileRef => f as unknown as OpFileRef;
const failed = (message: string, code: 'failed' | 'poll_refused' | 'bad_params' = 'failed'): OpOutcome => ({ ok: false, error: { code, message } });
const missing = (what: string): OpOutcome => failed(`${what} is not available.`, 'poll_refused');
const quiet = (facts: Record<string, number | boolean | string> = {}, value: unknown = facts): OpOutcome => ({ ok: true, value, facts });
const done = (summary: string, facts: Record<string, number | boolean | string> = {}, value: unknown = facts): OpOutcome => ({ ok: true, value, summary, facts });
const msg = (e: unknown): string => (e instanceof Error ? e.message : String(e));

// ---------------------------------------------------------------- revision

const snap = (name: string, scene: SceneModel): ModelSnapshot => snapshotOf({ name, model: scene, schemaHash: '', reviewFingerprint: '' });

/** The two models of a command-line run as snapshots, and their comparison. The earlier model is the base, the loaded one the head. */
async function headlessDiff(ctx: OpContext, earlier: FileParam | undefined): Promise<{ base: ModelSnapshot; head: ModelSnapshot; diff: RevisionDiff } | OpOutcome> {
  if (!earlier) return failed('earlier: give the earlier IFC file (--param earlier=path/to/earlier.ifc).', 'bad_params');
  if (!ctx.model) return failed('Open a model first: this compares it with an earlier one.', 'poll_refused');
  if (!ctx.readModel) return failed('Reading a second model is only possible on the command line.', 'poll_refused');
  let scene: SceneModel;
  let name: string;
  try {
    const f = await ctx.io.read(ref(earlier));
    name = f.name;
    scene = await ctx.readModel(f);
  } catch (e) { return failed(`The earlier model could not be read: ${msg(e)}`); }
  const base = snap(name, scene);
  const head = snap(ctx.model.files.map((f) => f.name).join(' + ') || 'model', ctx.model.scene);
  return { base, head, diff: diffModels(base, head, { geometryAffectsClassification: false }) };
}
const isOutcome = (x: unknown): x is OpOutcome => typeof x === 'object' && x !== null && 'ok' in x;

const MAX_ENTRIES = 500;

export const revisionCompare: OpImpl<{ earlier?: FileParam }> = {
  async execute(ctx, p) {
    if (ctx.viewer) {
      const rev = getRevision();
      if (!rev) return missing('The revision tool');
      if (!p.earlier) { rev.compare(); return quiet({ dialog: true }); }
      try {
        const f = await ctx.io.read(ref(p.earlier));
        const s = await rev.controller.startFromFile(new File([f.bytes as BlobPart], f.name));
        if (!s) return failed(rev.controller.banner?.kind === 'notice' ? rev.controller.banner.message : 'The comparison did not start.');
        const c = s.diff.counts;
        return done(`Compared: ${c.new} new, ${c.deleted} deleted, ${c.changed + c.rematched} changed`, { new: c.new, deleted: c.deleted, changed: c.changed, rematched: c.rematched, unchanged: c.unchanged }, { counts: c });
      } catch (e) { return failed(msg(e)); }
    }
    const r = await headlessDiff(ctx, p.earlier);
    if (isOutcome(r)) return r;
    const { base, head, diff } = r;
    const c = diff.counts;
    const bi = new Map(base.globalId.map((g, i) => [g, i]));
    const hi = new Map(head.globalId.map((g, i) => [g, i]));
    const entries = diff.entries.slice(0, MAX_ENTRIES).map((e) => {
      const h = e.head !== undefined ? hi.get(e.head) : undefined;
      const s = h !== undefined ? head : base;
      const i = h ?? bi.get(e.base ?? '') ?? 0;
      return { category: e.category, flags: e.flags, ifcClass: s.ifcClass[i] ?? '', name: s.name[i] ?? '', ...(e.base ? { base: e.base } : {}), ...(e.head ? { head: e.head } : {}), ...(e.props ? { properties: e.props.length } : {}) };
    });
    const facts = { new: c.new, deleted: c.deleted, changed: c.changed, rematched: c.rematched, unchanged: c.unchanged, geometryCompared: false };
    return done(
      `${c.new} new, ${c.deleted} deleted, ${c.changed} changed, ${c.unchanged} unchanged (by GlobalId and attributes; geometry is not compared on the command line)`,
      facts,
      { base: { name: base.identity.name, elements: base.identity.elementCount }, head: { name: head.identity.name, elements: head.identity.elementCount }, counts: c, flags: diff.flagCounts, geometryCompared: false, entries, truncated: diff.entries.length > MAX_ENTRIES },
    );
  },
};

export const revisionReport: OpImpl<{ earlier?: FileParam }> = {
  async execute(ctx, p) {
    let csv: string, summary: string, names: { csv: string; summary: string }, changes: number;
    if (ctx.viewer) {
      if (p.earlier) return failed('In the viewer the report is of the open walk: compare with an earlier model first, then export. (earlier is for the command line.)', 'bad_params');
      const rev = getRevision();
      if (!rev) return missing('The revision tool');
      const r = rev.report();
      if (!r) return failed('Open a revision walk first: compare with an earlier model.', 'poll_refused');
      ({ csv, summary, names } = r);
      changes = rev.controller.state?.session.diff.entries.length ?? 0;
      await ctx.io.write(names.csv, csv, 'text/csv;charset=utf-8');
      // two downloads in a row: the browser blocks the second one when it follows at once
      await new Promise<void>((res) => setTimeout(res, 300));
      await ctx.io.write(names.summary, summary, 'text/markdown;charset=utf-8');
    } else {
      const r = await headlessDiff(ctx, p.earlier);
      if (isOutcome(r)) return r;
      const input = { base: r.base, head: r.head, diff: r.diff, generatedAt: new Date().toISOString() };
      csv = revisionReportCsv(input);
      summary = revisionSummaryMd(input);
      names = reportFileNames(r.base.identity.name, r.head.identity.name);
      changes = r.diff.entries.length;
      await ctx.io.write(names.csv, csv, 'text/csv;charset=utf-8');
      await ctx.io.write(names.summary, summary, 'text/markdown;charset=utf-8');
    }
    return done(`Wrote ${names.csv} and ${names.summary} (${changes} change${changes === 1 ? '' : 's'})`, { changes }, { csv: names.csv, summary: names.summary, changes });
  },
};
