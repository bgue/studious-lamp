// Implementation of `issues.update` (src/issues/ops.ts): change the status, priority, type, assignee, due date, description or title of
// issues you name (a GlobalId-like guid, a pin number such as #12, an external id) or find with an issue query. The change goes through the
// issues port, so it works in the viewer and on the command line (where the caller writes the BCF).

import type { BcfTopic } from '../bcf/model';
import type { OpContext, OpImpl, OpOutcome } from '../ops/types';
import { applyFilter } from './fieldFilter';
import type { FieldTopic } from './fieldTypes';
import { issueTable } from './issueTable';

export type IssuesUpdateParams = {
  issues?: string[];
  where?: string;
  status?: string;
  priority?: string;
  type?: string;
  assignedTo?: string;
  dueDate?: string;
  description?: string;
  title?: string;
};

const FIELDS = ['status', 'priority', 'type', 'assignedTo', 'dueDate', 'description', 'title'] as const;
const fail = (code: 'bad_params' | 'failed' | 'limit', message: string): OpOutcome => ({ ok: false, error: { code, message } });
const plural = (n: number, w: string): string => `${n} ${w}${n === 1 ? '' : 's'}`;
export const UPDATE_LIMIT = 5000;

/** The topic a reference names: a guid, `#12` or `12` (the pin number), an external id, or an exact title. */
export function findIssue(topics: readonly BcfTopic[], ref: string): BcfTopic | undefined {
  const r = ref.trim();
  if (!r) return undefined;
  const byGuid = topics.find((t) => t.guid === r);
  if (byGuid) return byGuid;
  const n = /^#?(\d+)$/.exec(r);
  if (n) {
    const num = Number(n[1]);
    const byPin = topics.find((t) => t.pinNumber === num);
    if (byPin) return byPin;
  }
  return topics.find((t) => t.serverAssignedId === r) ?? topics.find((t) => t.title === r);
}

export const issuesUpdate: OpImpl<IssuesUpdateParams> = {
  async execute(ctx: OpContext, p): Promise<OpOutcome> {
    const port = ctx.issues;
    if (!port) return fail('failed', 'No issues are loaded.');
    const set = FIELDS.filter((f) => p[f] !== undefined);
    if (!set.length) return fail('bad_params', 'Give at least one thing to change: status, priority, type, assignedTo, dueDate, description or title.');
    const topics = port.topics();
    const picked = new Map<string, BcfTopic>();
    const missing: string[] = [];
    for (const ref of p.issues ?? []) {
      const t = findIssue(topics, ref);
      if (t) picked.set(t.guid, t);
      else missing.push(ref);
    }
    if (p.where !== undefined && p.where.trim() !== '') {
      const hit = applyFilter(issueTable(topics as readonly FieldTopic[], ctx.model?.scene ?? null), p.where);
      if (hit.error) return fail('bad_params', `where: ${hit.error.message}`);
      for (const g of hit.guids) {
        const t = topics.find((x) => x.guid === g);
        if (t) picked.set(g, t);
      }
    } else if (!(p.issues?.length)) return fail('bad_params', 'Name the issues: issues = ["#12", "#14"], or where = "Status = \'Open\'".');
    if (picked.size > UPDATE_LIMIT) return fail('limit', `That is ${picked.size} issues; one run changes at most ${UPDATE_LIMIT}.`);
    if (missing.length && !picked.size) return fail('bad_params', `issues: no issue is ${missing.length === 1 ? `"${missing[0]}"` : `any of ${missing.slice(0, 4).map((m) => `"${m}"`).join(', ')}`}. Use a guid, a pin number such as #12, or an external id.`);
    const now = new Date().toISOString();
    const out: BcfTopic[] = [];
    let changed = 0;
    for (const t of picked.values()) {
      const n: BcfTopic = { ...t };
      if (p.status !== undefined && p.status.trim()) n.topicStatus = p.status.trim();
      if (p.type !== undefined && p.type.trim()) n.topicType = p.type.trim().slice(0, 80);
      if (p.title !== undefined && p.title.trim()) n.title = p.title.trim().slice(0, 500);
      for (const k of ['priority', 'assignedTo', 'dueDate'] as const) {
        if (p[k] === undefined) continue;
        const v = p[k]!.trim();
        if (v) n[k] = v;
        else delete n[k];
      }
      if (p.description !== undefined) {
        const d = p.description.replace(/\r\n/g, '\n').trim();
        if (d) n.description = d;
        else delete n.description;
      }
      if (JSON.stringify(n) === JSON.stringify(t)) continue;
      n.modifiedDate = now;
      out.push(n);
      changed++;
    }
    if (changed) port.adopt(out);
    // on the command line there is no viewer to keep the list: the issues go back out as BCF under --out
    if (changed && !ctx.viewer) {
      const { emptyProject } = await import('../bcf/model');
      const { writeBcf } = await import('../bcf/write');
      const { headlessProjectData } = await import('../bcf/projectFile');
      const { BUILTIN_TEMPLATES } = await import('./fieldModel');
      const pd = headlessProjectData(ctx.issues, ctx.partitions as { stored?(): never } | null, [...BUILTIN_TEMPLATES] as never);
      const bytes = await writeBcf({ ...emptyProject('2.1'), topics: [...port.topics()] }, '2.1', { templates: pd.templates, project: pd });
      await ctx.io.write('issues.bcfzip', bytes, 'application/octet-stream');
    }
    const what = set.join(', ');
    return {
      ok: true,
      value: { matched: picked.size, changed, missing: missing.length, fields: [...set], guids: out.map((t) => t.guid) } as never,
      summary: `Updated ${plural(changed, 'issue')} (${what})${picked.size > changed ? `, ${picked.size - changed} already had it` : ''}${missing.length ? `, ${missing.length} not found` : ''}`,
      facts: { matched: picked.size, changed, missing: missing.length },
    };
  },
};
