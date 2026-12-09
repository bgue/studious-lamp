// Implementation of the issue operators (issueOps.ts). They work on `ctx.issues` (the topics as data), so the same code serves the viewer and the
// command line: in the viewer a change goes through `adopt` (one change event, the list and the pins redraw) and is stamped and recorded like
// an edit in the panel; on the command line the changed list is written as issues.bcfzip under --out. What needs the camera (the pin, the
// viewpoint) goes through the BCF controller and runs in the viewer only.

import type { BcfTopic } from '../bcf/model';
import { cloneTopicShallow, nowIso, newGuid } from '../bcf/model';
import type { OpContext, OpImpl, OpOutcome, OpValue } from '../ops/types';
import { fail, ok, plural } from '../ops/opKit';
import { applyFilter } from './fieldFilter';
import { BUILTIN_TEMPLATES } from './fieldModel';
import type { FieldTemplate, FieldTopic } from './fieldTypes';
import { applyIssueFields, columnsOf, describeIssue, sameIssueFields } from './issueFields';
import { issueTable } from './issueTable';

type Who = { id?: string; number?: number };

const topicsOf = (ctx: OpContext): BcfTopic[] => [...(ctx.issues?.topics() ?? [])];
const templatesOf = (ctx: OpContext): readonly FieldTemplate[] => ctx.services.get('field')?.templates?.() ?? BUILTIN_TEMPLATES;
const bcfOf = (ctx: OpContext) => ctx.services.get('issues')?.controller?.bcf ?? null;
const num = (t: BcfTopic): number => t.pinNumber ?? 0;

/** The topic named by an id (guid, unique start of one, `#7`) or a number. */
export function findIssue(topics: readonly BcfTopic[], w: Who): BcfTopic | string {
  let n = w.number;
  let id = w.id?.trim();
  if (id && /^#?\d+$/.test(id)) { n = Number(id.replace('#', '')); id = undefined; }
  if (n !== undefined) return topics.find((t) => t.pinNumber === n) ?? `There is no issue number ${n}.`;
  if (!id) return 'Name the issue: give id (a guid or #7) or number.';
  const low = id.toLowerCase();
  const exact = topics.find((t) => t.guid.toLowerCase() === low || t.serverAssignedId === id);
  if (exact) return exact;
  const hits = low.length >= 4 ? topics.filter((t) => t.guid.toLowerCase().startsWith(low)) : [];
  if (hits.length === 1) return hits[0]!;
  return hits.length > 1 ? `id: "${id}" matches ${hits.length} issues; give more characters.` : `There is no issue "${id}".`;
}

/** Write the list as issues.bcfzip (the command line only; the viewer keeps the list in the session). */
async function persist(ctx: OpContext): Promise<string> {
  if (ctx.viewer || !ctx.issues) return '';
  const { emptyProject } = await import('../bcf/model');
  const { writeBcf } = await import('../bcf/write');
  const { headlessProjectData } = await import('../bcf/projectFile');
  const pd = headlessProjectData(ctx.issues, ctx.partitions as { stored?(): never } | null, []);
  const out = await writeBcf({ ...emptyProject('2.1'), topics: topicsOf(ctx) }, '2.1', { templates: pd.templates, project: pd });
  await ctx.io.write('issues.bcfzip', out, 'application/octet-stream');
  return '; issues.bcfzip written';
}

/** Stamp a changed topic the way the panel does, and tell the activity ledger. */
function stamp(ctx: OpContext, t: BcfTopic, change: string, what: Record<string, unknown> = {}): void {
  const bcf = bcfOf(ctx);
  t.modifiedDate = nowIso();
  t.modifiedAuthor = bcf ? bcf.author.trim() || 'unknown' : 'xray';
  try { bcf?.recordIssue('issue.update', t, { change, ...what }); } catch { /* the ledger must not stop an edit */ }
}

/** A type the project does not list yet joins its topic types, as the panel does. */
function learnType(ctx: OpContext, type: string): void {
  const known = bcfOf(ctx)?.project.extensions.topicTypes;
  if (known && !known.includes(type)) known.push(type);
}

const restore = (ctx: OpContext, before: BcfTopic[]): (() => void) => () => { ctx.issues?.adopt(before); };

const NO_ISSUES = (): OpOutcome => fail('No issues are loaded. On the command line give --issues FILE.bcfzip.', 'poll_refused');
const issueValue = (t: BcfTopic): { id: string; number: number } => ({ id: t.guid, number: num(t) });
const where = (ctx: OpContext, text: string, topics: BcfTopic[]): { rows: BcfTopic[]; unknown: string[] } | OpOutcome => {
  const hit = applyFilter(issueTable(topics as FieldTopic[], ctx.model?.scene ?? null), text);
  if (hit.error) return fail(`where: ${hit.error.message}`, 'bad_params');
  return { rows: hit.rows.map((i) => topics[i]!), unknown: hit.unknown };
};
const isFail = (x: unknown): x is OpOutcome => typeof x === 'object' && x !== null && 'ok' in x;

// ---------------------------------------------------------------- read

export const issueGet: OpImpl<Who & { people?: boolean }> = {
  execute(ctx, p) {
    const t = findIssue(topicsOf(ctx), p);
    if (typeof t === 'string') return fail(t, 'bad_params');
    return ok(`#${num(t)} ${t.title}`, { comments: t.comments.length, viewpoints: t.viewpoints.length }, describeIssue(t as FieldTopic, templatesOf(ctx), { people: p.people === true, detail: true }));
  },
};

export const issueList: OpImpl<{ where?: string; fields?: string[]; people?: boolean; limit?: number; offset?: number }> = {
  execute(ctx, p) {
    const all = topicsOf(ctx);
    let rows = all;
    let unknownQuery: string[] = [];
    if (p.where?.trim()) {
      const w = where(ctx, p.where, all);
      if (isFail(w)) return w;
      rows = w.rows;
      unknownQuery = w.unknown;
    }
    const names = p.fields?.length ? p.fields : ['number', 'id', 'title', 'status', 'type', 'priority'];
    const page = rows.slice(p.offset ?? 0, (p.offset ?? 0) + (p.limit ?? 200));
    const templates = templatesOf(ctx);
    const hidden = new Set<string>();
    const unknown = new Set<string>();
    const issues = page.map((t) => {
      const c = columnsOf(t as FieldTopic, templates, names, p.people === true);
      for (const h of c.hidden) hidden.add(h);
      for (const u of c.unknown) unknown.add(u);
      return c.row;
    });
    return ok(`${plural(rows.length, 'issue')} of ${all.length}${unknownQuery.length ? `. No issue has: ${unknownQuery.join(', ')}` : ''}`, { matched: rows.length, total: all.length },
      { total: all.length, matched: rows.length, count: issues.length, issues, hidden: [...hidden], unknownColumns: [...unknown] });
  },
};

// ---------------------------------------------------------------- write

export const issueUpdate: OpImpl<Who & { fields: Record<string, OpValue> }> = {
  async execute(ctx, p) {
    if (!ctx.issues) return NO_ISSUES();
    const t = findIssue(topicsOf(ctx), p);
    if (typeof t === 'string') return fail(t, 'bad_params');
    const r = applyIssueFields(t, p.fields, templatesOf(ctx));
    if (!r.ok) return fail(r.errors.join(' '), 'bad_params');
    const before = cloneTopicShallow(t);
    stamp(ctx, r.topic, 'fields', { fields: r.changed });
    if (r.topic.topicType !== t.topicType) learnType(ctx, r.topic.topicType);
    ctx.issues.adopt([r.topic]);
    const note = await persist(ctx);
    return { ...ok(`Issue #${num(t)} updated: ${r.changed.join(', ')}${note}`, { changed: r.changed.length }, { ...issueValue(t), changed: r.changed }), undo: restore(ctx, [before]) };
  },
};

export const issueBulkUpdate: OpImpl<{ where?: string; ids?: string[]; fields: Record<string, OpValue> }> = {
  async execute(ctx, p) {
    if (!ctx.issues) return NO_ISSUES();
    const all = topicsOf(ctx);
    let targets: BcfTopic[];
    if (p.ids?.length) {
      targets = [];
      for (const id of p.ids) {
        const t = findIssue(all, { id });
        if (typeof t === 'string') return fail(`ids: ${t}`, 'bad_params');
        if (!targets.includes(t)) targets.push(t);
      }
    } else if (p.where?.trim()) {
      const w = where(ctx, p.where, all);
      if (isFail(w)) return w;
      targets = w.rows;
    } else return fail('Give where (a query) or ids. To change every issue say so with where "1 = 1".', 'bad_params');
    if (targets.length > 2000) return fail(`${targets.length} issues match; at most 2000 change in one run. Narrow the query.`, 'limit');
    const templates = templatesOf(ctx);
    const before: BcfTopic[] = [];
    const next: BcfTopic[] = [];
    let names: string[] = [];
    for (const t of targets) {
      const r = applyIssueFields(t, p.fields, templates);
      if (!r.ok) return fail(`Issue #${num(t)}: ${r.errors.join(' ')} Nothing was changed.`, 'bad_params');
      names = r.changed;
      if (sameIssueFields(t, r.topic)) continue;
      before.push(cloneTopicShallow(t));
      stamp(ctx, r.topic, 'fields', { fields: r.changed, bulk: targets.length });
      if (r.topic.topicType !== t.topicType) learnType(ctx, r.topic.topicType);
      next.push(r.topic);
    }
    if (next.length) ctx.issues.adopt(next);
    const note = await persist(ctx);
    return {
      ...ok(`${plural(next.length, 'issue')} updated of ${targets.length} matched${note}`, { matched: targets.length, changed: next.length }, { matched: targets.length, changed: next.length, unchanged: targets.length - next.length, fields: names }),
      ...(before.length ? { undo: restore(ctx, before) } : {}),
    };
  },
};

export const issueComment: OpImpl<Who & { text: string; viewpoint?: boolean }> = {
  async execute(ctx, p) {
    if (!ctx.issues) return NO_ISSUES();
    const t = findIssue(topicsOf(ctx), p);
    if (typeof t === 'string') return fail(t, 'bad_params');
    const text = p.text.trim();
    if (!text) return fail('text: the comment is empty.', 'bad_params');
    const before = cloneTopicShallow(t);
    let id: string;
    const bcf = bcfOf(ctx);
    if (bcf) {
      try { id = bcf.addComment(t.guid, text, p.viewpoint ? { viewpoint: true } : {}).guid; } catch (e) { return fail(e instanceof Error ? e.message : String(e)); }
    } else {
      if (p.viewpoint) return fail('viewpoint: a comment keeps the current view in the viewer only.', 'bad_params');
      const next = cloneTopicShallow(t);
      id = newGuid();
      next.comments.push({ guid: id, date: nowIso(), author: 'xray', text });
      next.modifiedDate = nowIso();
      next.modifiedAuthor = 'xray';
      ctx.issues.adopt([next]);
    }
    const note = await persist(ctx);
    const now = topicsOf(ctx).find((x) => x.guid === t.guid) ?? t;
    return { ...ok(`Comment added to #${num(t)}${note}`, { comments: now.comments.length }, { ...issueValue(t), comment: id, comments: now.comments.length }), undo: restore(ctx, [before]) };
  },
};

export const issueDelete: OpImpl<Who> = {
  async execute(ctx, p) {
    if (!ctx.issues) return NO_ISSUES();
    const t = findIssue(topicsOf(ctx), p);
    if (typeof t === 'string') return fail(t, 'bad_params');
    const n = ctx.issues.remove([t.guid]);
    if (!n) return fail(`Issue #${num(t)} could not be deleted.`);
    const note = await persist(ctx);
    const remaining = topicsOf(ctx).length;
    return ok(`Issue #${num(t)} deleted${note}`, { deleted: 1, remaining }, { ...issueValue(t), title: t.title, remaining });
  },
};

export const issueSetPin: OpImpl<Who & { position?: number[]; element?: string; clear?: boolean }> = {
  execute(ctx, p) {
    const bcf = bcfOf(ctx);
    if (!bcf || !ctx.issues) return fail('The issues are not installed.', 'poll_refused');
    const t = findIssue(topicsOf(ctx), p);
    if (typeof t === 'string') return fail(t, 'bad_params');
    const given = [p.position ? 1 : 0, p.element ? 1 : 0, p.clear ? 1 : 0].reduce((a, b) => a + b, 0);
    if (given !== 1) return fail('Give exactly one of position, element or clear.', 'bad_params');
    const before = cloneTopicShallow(t);
    let element: string | undefined;
    if (p.clear) bcf.setPin(t.guid, null);
    else if (p.element) {
      if (!bcf.hasGlobalId(p.element)) return fail(`element: no element with GlobalId ${p.element}.`, 'bad_params');
      const point = bcf.defaultPin([p.element]);
      if (!point) return fail('element: it has no bounds to pin on.', 'bad_params');
      bcf.setPin(t.guid, point, p.element);
      element = p.element;
    } else {
      const v = p.position!;
      if (v.length !== 3 || v.some((x) => !Number.isFinite(x))) return fail('position: give three numbers [x, y, z].', 'bad_params');
      bcf.setPin(t.guid, [v[0]!, v[1]!, v[2]!]);
    }
    stamp(ctx, t, 'pin');
    return { ...ok(p.clear ? `Pin removed from #${num(t)}` : `Pin set on #${num(t)}`, { pinned: !p.clear }, { ...issueValue(t), pinned: !p.clear, ...(element ? { element } : {}) }), undo: restore(ctx, [before]) };
  },
};

export const issueSetViewpoint: OpImpl<Who & { from?: 'current' | 'shot'; shot?: string; mode?: 'replace' | 'add' }> = {
  execute(ctx, p) {
    const bcf = bcfOf(ctx);
    if (!bcf || !ctx.issues) return fail('The issues are not installed.', 'poll_refused');
    const t = findIssue(topicsOf(ctx), p);
    if (typeof t === 'string') return fail(t, 'bad_params');
    const from = p.from ?? 'current';
    if (from === 'shot') {
      const views = ctx.services.get('views');
      if (!views) return fail('Saved views are not available.', 'poll_refused');
      if (!p.shot) return fail('shot: name the shot to take.', 'bad_params');
      if (!views.get(p.shot)) return fail(`shot: no shot called "${p.shot}".`, 'bad_params');
      try { views.restore(p.shot, { animate: false }); } catch (e) { return fail(e instanceof Error ? e.message : String(e), 'bad_params'); }
    }
    const before = cloneTopicShallow(t);
    const mode = p.mode ?? (t.viewpoints.length ? 'replace' : 'add');
    let guid: string;
    try {
      if (mode === 'replace' && t.viewpoints[0]) {
        guid = t.viewpoints[0].guid;
        if (!bcf.recaptureViewpoint(t.guid, guid)) return fail('The view could not be captured.');
      } else guid = bcf.addViewpoint(t.guid).guid;
    } catch (e) { return fail(e instanceof Error ? e.message : String(e)); }
    stamp(ctx, t, 'viewpoint');
    return { ...ok(`Viewpoint ${mode === 'add' ? 'added to' : 'replaced on'} #${num(t)}`, { viewpoints: t.viewpoints.length }, { ...issueValue(t), viewpoint: guid, viewpoints: t.viewpoints.length, from }), undo: restore(ctx, [before]) };
  },
};
