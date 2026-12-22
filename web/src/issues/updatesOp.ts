// Implementation of `issues.importUpdates`: reads the updates files crews saved from field pages, merges them and writes one table per source
// system (CSV and JSON) with a summary. With a list of issues (--issues) the entries are matched to it. Nothing of the issues is changed.

import type { OpContext, OpImpl, OpOutcome } from '../ops/types';
import type { FieldTopic } from './fieldTypes';
import { UPDATE_LIMITS, csvOfRows, mergeUpdates, parseStatusMap, parseUpdates, problemText, tablesOf } from './updates';
import type { StatusMap, UpdatesDoc } from './updates';

type Params = { file: Array<{ $file: string }>; statusMap?: string };

const refuse = (message: string): OpOutcome => ({ ok: false, error: { code: 'bad_params', message } });

export const issuesImportUpdates: OpImpl<Params> = {
  async execute(ctx: OpContext, p): Promise<OpOutcome> {
    let map: StatusMap;
    try { map = parseStatusMap(p.statusMap); } catch (e) { return refuse((e as Error).message); }
    if (!p.file.length) return refuse('file: give at least one updates file');
    const docs: Array<{ name: string; doc: UpdatesDoc }> = [];
    for (const ref of p.file) {
      let f: { name: string; bytes: Uint8Array };
      try { f = await ctx.io.read(ref); } catch (e) { return refuse(`Could not read an updates file: ${e instanceof Error ? e.message : 'error'}`); }
      const r = parseUpdates(f.bytes);
      if (!r.ok) return refuse(problemText(f.name, r.problems));
      docs.push({ name: f.name, doc: r.doc });
    }
    const { entries, conflicts } = mergeUpdates(docs);
    const topics = ctx.issues ? (ctx.issues.topics() as FieldTopic[]) : null;
    const t = tablesOf(entries, topics, map);
    const sources = t.tables.map((x) => ({ source: x.source, rows: x.rows.length, files: [`${x.file}.csv`, `${x.file}.json`] }));
    const summary = { files: docs.length, entries: entries.length, ...(topics ? { matched: t.matched, unknown: t.unknown } : {}), conflicts, sources };
    for (const x of t.tables) {
      await ctx.io.write(`${x.file}.csv`, csvOfRows(x.rows), 'text/csv;charset=utf-8');
      await ctx.io.write(`${x.file}.json`, `${JSON.stringify({ source: x.source, updates: x.rows }, null, 1)}\n`, 'application/json');
    }
    await ctx.io.write('updates-summary.json', `${JSON.stringify(summary, null, 1)}\n`, 'application/json');
    ctx.log?.(`[updates] ${entries.length} issues from ${docs.length} file${docs.length === 1 ? '' : 's'}: ${sources.map((s) => `${s.source ?? 'no source'} ${s.rows}`).join(', ') || 'none'}`);
    if (topics) ctx.log?.(`[updates] matched ${t.matched}, not in the list ${t.unknown.length}${t.unknown.length ? `: ${t.unknown.slice(0, UPDATE_LIMITS.problems).join(', ')}` : ''}`);
    for (const c of conflicts.slice(0, UPDATE_LIMITS.problems)) ctx.log?.(`[updates] conflict ${c.issue}: ${c.marks.map((m) => `${m.status} (${m.file}, ${m.at})`).join(', ')}; kept ${c.chosen}`);
    return {
      ok: true,
      value: summary,
      summary: `${entries.length} update${entries.length === 1 ? '' : 's'} for ${sources.length} source${sources.length === 1 ? '' : 's'}${topics ? `, ${t.matched} matched, ${t.unknown.length} not in the list` : ''}, ${conflicts.length} conflict${conflicts.length === 1 ? '' : 's'}`,
      facts: { entries: entries.length, conflicts: conflicts.length, sources: sources.length },
    };
  },
};
