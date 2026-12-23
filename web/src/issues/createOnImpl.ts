// Implementation of `issues.createOn` (docs/design/operators.md section 7): one issue per element, anchored at its bounds centre, with the
// level and the location of the element. The tree menu, the 3D view menu, the palette, scripts, MCP and `xray run` all come through here.
// Viewer: the issues are adopted through the field issues service (no snapshot, no viewpoint, as for a bulk create). Headless: the issues
// are added to the --issues bcfzip (or start a new one) and written under --out.

import type { BcfTopic } from '../bcf/model';
import type { OpContext, OpImpl, OpOutcome, ViewerOpContext } from '../ops/types';
import { BULK_LIMIT, createOnTopics } from './fieldCreate';
import type { CreateCtx } from './fieldCreate';
import { BUILTIN_TEMPLATES } from './fieldModel';
import type { FieldTopic } from './fieldTypes';
import { PLAIN_WORD, typeLabel } from './typeWords';

export type CreateOnParams = {
  globalIds: string[];
  type: string;
  title?: string;
};

/** What the viewer's field service does for the operator (plugins/fieldIssues.ts `createOn`). */
export interface CreateOnResult {
  guids: string[];
  missing: number;
  /** Created without a pin: the element has no bounds. */
  unplaced: number;
}

const fail = (code: 'bad_params' | 'failed' | 'limit', message: string): OpOutcome => ({ ok: false, error: { code, message } });
const plural = (n: number, one: string): string => `${n} ${one}${n === 1 ? '' : 's'}`;

function outcome(p: CreateOnParams, r: CreateOnResult, extra: Record<string, unknown> = {}): OpOutcome {
  const n = r.guids.length;
  return {
    ok: true,
    value: { created: n, missing: r.missing, unplaced: r.unplaced, guids: r.guids, type: p.type, ...extra } as never,
    summary: `Created ${plural(n, typeLabel(p.type) === PLAIN_WORD ? 'issue' : `${typeLabel(p.type)} issue`)} on ${plural(n, 'element')}${r.missing ? `, ${r.missing} not in the model` : ''}`,
    facts: { created: n, missing: r.missing, unplaced: r.unplaced },
  };
}

export const issuesCreateOn: OpImpl<CreateOnParams> = {
  /** The palette asks for the type and the title; the elements are the selection. */
  async invoke(ctx: ViewerOpContext, initial: Partial<CreateOnParams>): Promise<CreateOnParams | null> {
    const globalIds = initial.globalIds?.length ? initial.globalIds : ctx.selection.get();
    if (!globalIds.length) {
      ctx.viewer.say('Select elements first');
      return null;
    }
    const { askParams } = await import('../ops/paramDialog');
    const { SEED_TYPES } = await import('./fieldModel');
    const got = await askParams(
      {
        id: 'issues.createOn', label: 'Issue on the selection', group: 'Issues', version: 1, effect: 'write', needs: [], undo: 'none', surfaces: [], ledger: 'run', replay: 'note',
        description: `One issue on each of the ${globalIds.length} selected element${globalIds.length === 1 ? '' : 's'}, anchored to it.`,
        params: { type: 'object', properties: { type: { type: 'string', enum: [...SEED_TYPES], default: 'Inspection' }, title: { type: 'string', description: 'Title or template: {type}: {tag}' } } },
        load: () => Promise.reject(new Error('unused')),
      },
      { type: initial.type ?? 'Inspection', ...(initial.title ? { title: initial.title } : {}) },
    );
    if (!got) return null;
    const title = typeof got['title'] === 'string' ? got['title'].trim() : '';
    return { globalIds: [...globalIds], type: String(got['type'] ?? 'Inspection'), ...(title ? { title } : {}) };
  },

  async execute(ctx: OpContext, p): Promise<OpOutcome> {
    const model = ctx.model;
    if (!model) return fail('bad_params', 'No model is open.');
    const type = p.type.trim();
    if (!type) return fail('bad_params', 'type: give the issue type, such as Inspection.');
    const ids = [...new Set(p.globalIds)];
    if (!ids.length) return fail('bad_params', 'globalIds: give at least one GlobalId.');
    if (ids.length > BULK_LIMIT) return fail('limit', `globalIds: at most ${BULK_LIMIT} elements per run.`);
    const given: CreateOnParams = { globalIds: ids, type, ...(p.title?.trim() ? { title: p.title.trim() } : {}) };
    const known = ids.filter((g) => model.scene.byGlobalId.has(g.replace(/~\d+$/, '')));
    if (!known.length) return fail('bad_params', `globalIds: ${ids.length === 1 ? 'that GlobalId is' : `none of the ${ids.length} GlobalIds is`} an element of the model.`);

    // ---- the viewer
    if (ctx.viewer) {
      const field = ctx.services.get('field');
      if (!field) return fail('failed', 'The field issues are not installed.');
      return outcome(given, field.createOn(given));
    }

    // ---- headless
    const existing: readonly FieldTopic[] = (ctx.issues?.topics() ?? []) as FieldTopic[];
    const pin = 1 + existing.reduce((m, t) => Math.max(m, t.pinNumber ?? 0), 0);
    let locator = null;
    if (ctx.partitions) {
      try { await ctx.partitions.ensure(); locator = ctx.partitions.locator(); } catch { /* no location */ }
    }
    const cctx: CreateCtx = {
      model: () => model.scene, topics: () => existing, author: () => 'unknown', now: () => new Date(), newGuid: () => crypto.randomUUID(),
      nextPinNumber: () => pin, templates: () => [...BUILTIN_TEMPLATES], fileName: () => model.files[0]?.name ?? '', locatorNow: () => locator,
    };
    const r = createOnTopics(cctx, given);
    if (!r.topics.length) return fail('failed', 'No issue was made.');
    ctx.issues?.adopt(r.topics as BcfTopic[]);
    const topics = ctx.issues ? [...ctx.issues.topics()] : [...existing, ...r.topics];
    const { emptyProject } = await import('../bcf/model');
    const { writeBcf } = await import('../bcf/write');
    const { headlessProjectData } = await import('../bcf/projectFile');
    const pd = headlessProjectData(ctx.issues, ctx.partitions as { stored?(): never } | null, cctx.templates() as never);
    const bytes = await writeBcf({ ...emptyProject('2.1'), topics: topics as BcfTopic[] }, '2.1', { templates: pd.templates, project: pd });
    await ctx.io.write('issues.bcfzip', bytes, 'application/octet-stream');
    return outcome(given, { guids: r.topics.map((t) => t.guid), missing: r.missing, unplaced: r.unplaced }, { written: topics.length });
  },
};
