// Implementation of `issues.related`: the issues of a given type in a relation (same level, unit, part, cell, zone, system, a property,
// or within N metres) to a reference issue or element. The pure core is `relatedIssues` (relationQuery.ts), the code the query
// functions use. In the viewer it reads the issues of the loaded model; on the command line the issues of `--issues` (alias `--bcf`).
// A table with the distance goes to `ctx.log` (standard error), the rows to the result.

import type { OpContext, OpImpl, OpOutcome } from '../ops/types';
import type { FieldHost, FieldTopic } from './fieldTypes';
import { issueTable } from './issueTable';
import { relatedIssues } from './relationQuery';
import { typeLabel } from './typeWords';

export type IssuesRelatedParams = { ref: string; relation: string; within?: number; types?: string[] };

const fail = (code: 'bad_params' | 'failed', message: string): OpOutcome => ({ ok: false, error: { code, message } });
const PARTITION_RELATIONS = new Set(['unit', 'part', 'cell', 'zone', 'system']);
const LOG_ROWS = 200;

const cell = (s: string, n: number): string => (s.length > n ? `${s.slice(0, n - 1)}…` : s.padEnd(n));

export const issuesRelated: OpImpl<IssuesRelatedParams> = {
  async execute(ctx: OpContext, p): Promise<OpOutcome> {
    const model = ctx.model?.scene ?? null;
    const host = ctx.viewer ? (ctx.services.get('field')?.host as FieldHost | undefined) : undefined;
    const topics: readonly FieldTopic[] = host ? host.topics() : ((ctx.issues?.topics() ?? []) as readonly FieldTopic[]);
    const relation = (p.relation ?? '').trim();
    if (!relation) return fail('bad_params', 'relation: give level, unit, part, cell, zone, system, distance, planDistance or a Set.Prop');
    if ((relation === 'distance' || relation === 'planDistance') && !(typeof p.within === 'number' && p.within > 0)) return fail('bad_params', `within: ${relation} needs a distance in metres, such as --param within=10`);
    // zone and system (and an element reference) read the partitions of the model: computed on first use
    if (ctx.partitions && model && PARTITION_RELATIONS.has(relation)) await ctx.partitions.ensure();
    const table = issueTable(topics, model);
    let res;
    try {
      res = relatedIssues(table, model, { ref: p.ref ?? '', relation, ...(p.within !== undefined ? { within: p.within } : {}), types: p.types ?? [] });
    } catch (e) {
      return fail('bad_params', e instanceof Error ? e.message : 'The relation could not be evaluated');
    }
    const rows = res.rows.map((r) => ({
      ...(r.topic.pinNumber !== undefined ? { number: r.topic.pinNumber } : {}),
      ...(r.topic.field?.externalId ? { externalId: r.topic.field.externalId } : {}),
      guid: r.topic.guid, title: r.topic.title, type: typeLabel(r.topic.topicType), status: r.topic.topicStatus,
      ...(r.topic.field?.level ? { level: r.topic.field.level.name } : {}),
      ...(r.distance !== null ? { distance: Math.round(r.distance * 100) / 100 } : {}),
    }));
    if (ctx.log) {
      const withD = rows.some((r) => 'distance' in r);
      ctx.log(`${res.reference.label}: ${rows.length} issue${rows.length === 1 ? '' : 's'} (${res.query})`);
      if (rows.length) ctx.log(`${cell('#', 5)} ${cell('Id', 12)} ${cell('Type', 12)} ${cell('Status', 10)} ${cell('Level', 12)}${withD ? ` ${'Distance'.padStart(9)}` : ''}  Title`);
      for (const r of rows.slice(0, LOG_ROWS)) {
        const x = r as Record<string, unknown>;
        ctx.log(`${cell(x['number'] !== undefined ? `#${x['number']}` : '', 5)} ${cell(String(x['externalId'] ?? ''), 12)} ${cell(String(x['type']), 12)} ${cell(String(x['status']), 10)} ${cell(String(x['level'] ?? ''), 12)}${withD ? ` ${(x['distance'] !== undefined ? `${x['distance']} m` : '').padStart(9)}` : ''}  ${String(x['title'])}`);
      }
      if (rows.length > LOG_ROWS) ctx.log(`… ${rows.length - LOG_ROWS} more (all are in the JSON result)`);
    }
    return {
      ok: true,
      value: { query: res.query, reference: { ...res.reference }, count: rows.length, issues: rows },
      summary: `${rows.length} issue${rows.length === 1 ? '' : 's'} ${relation === 'distance' || relation === 'planDistance' ? `within ${p.within} m${relation === 'planDistance' ? ' in plan' : ''} of` : `with the ${relation} of`} ${res.reference.label}`,
      facts: { matched: rows.length },
    };
  },
};
