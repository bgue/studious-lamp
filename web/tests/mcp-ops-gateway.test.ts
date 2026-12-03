// The operator gateway (docs/design/operators.md section 5, join J3): MCP tools op_list and op_run through the real dispatcher,
// a real registry with fake operators, and the JSON-RPC handler. Gating, needs_viewer, bad_params, privacy, the nine old tools unchanged.
import { describe, expect, it } from 'vitest';
import { AgentDispatcher } from '../src/agent/dispatcher';
import type { AgentDeps } from '../src/agent/dispatcher';
import { isToolName, MUTATING_TOOLS } from '../src/mcp/protocol';
import { createMcpHandler } from '../src/mcp/server/mcp';
import { TOOLS, checkArgs } from '../src/mcp/server/schemas';
import { scrub } from '../src/ledger/privacy';
import { createRegistry, listEntries } from '../src/ops/registry';
import { createServices } from '../src/ops/services';
import type { AnyOp, OpContext, OpEffect, OpOutcome } from '../src/ops/types';

function ctx(viewer: boolean): OpContext {
  let sel: string[] = [];
  return {
    host: viewer ? 'viewer' : 'cli', via: 'agent', model: { modelSetId: 'm', scene: { elements: [], storeys: [], byGlobalId: new Map() } as never, files: [], query: () => [] },
    selection: { get: () => sel, set: (g) => { sel = [...g]; } }, issues: null, partitions: null, services: createServices(),
    io: { read: async () => { throw new Error('no'); }, write: async () => undefined }, viewer: viewer ? ({ app: {}, say: () => undefined } as never) : null,
    signal: new AbortController().signal, progress: () => undefined,
  };
}

const runs: string[] = [];
function op(id: string, effect: OpEffect, over: Partial<AnyOp> = {}, value: unknown = { n: 1 }): AnyOp {
  return {
    id, label: id, group: 'Test', version: 1, effect, needs: [], undo: 'none', surfaces: ['mcp'], ledger: 'never', replay: 'note',
    params: { type: 'object', properties: { n: { type: 'integer', default: 5 } }, additionalProperties: false },
    load: async () => ({ execute: async (): Promise<OpOutcome> => { runs.push(id); return { ok: true, value, summary: `ran ${id}` }; } }),
    ...over,
  } as AnyOp;
}

function rig(viewer = true) {
  runs.length = 0;
  const reg = createRegistry();
  reg.register(op('t.read', 'read'));
  reg.register(op('t.view', 'view'));
  reg.register(op('t.write', 'write'));
  reg.register(op('t.export', 'export'));
  reg.register(op('t.destroy', 'destructive'));
  reg.register(op('t.needsViewer', 'view', { needs: ['viewer'] }));
  reg.register(op('t.palette', 'read', { surfaces: ['palette'] }));
  reg.register(op('t.leaky', 'read', {}, { title: 'x', apiKey: 'secret', picture: 'data:image/png;base64,AAAA' }));
  const state = { allow: false, say: [] as string[] };
  const deps: Partial<AgentDeps> = {
    modelKey: () => 'm1', screenshotsAllowed: () => false, issues: () => null,
    showSay: (t: string) => state.say.push(t), hideSay: () => undefined, sleep: () => Promise.resolve(), now: () => 0,
    opList: (f) => listEntries(reg, { surface: 'mcp', ...f, ctx: ctx(viewer) }),
    opEffect: (id) => { const o = reg.get(id); return o && o.surfaces.includes('mcp') ? o.effect : undefined; },
    opRun: async (id, params, confirmed) => {
      const o = reg.get(id);
      if (!o || !o.surfaces.includes('mcp')) return { ok: false, error: { code: 'unknown_op', message: `No operator "${id}" is offered to agents.` } };
      const r = await reg.run(id, params, ctx(viewer), { confirmed });
      return r.ok ? { ...r, value: scrub(r.value) } : r;
    },
    destructiveAllowed: () => state.allow,
  };
  return { d: new AgentDispatcher(deps as AgentDeps), state, reg };
}

describe('protocol and schemas', () => {
  it('adds op_list and op_run; the nine old tools keep their names and mutating set', () => {
    expect(isToolName('op_list') && isToolName('op_run')).toBe(true);
    expect(TOOLS.map((t) => t.name)).toEqual([...['model_info', 'query', 'script_check', 'script_run', 'script_status', 'script_stop', 'issue_propose', 'issue_list', 'screenshot'], 'op_list', 'op_run']);
    expect([...MUTATING_TOOLS].sort()).toEqual(['issue_propose', 'script_run', 'script_stop']);
  });
  it('op_run needs an id; say is optional in the schema (read operators need none)', () => {
    const def = TOOLS.find((t) => t.name === 'op_run')!;
    expect(def.inputSchema.required).toEqual(['id']);
    expect(checkArgs(def, {})).toMatch(/id/);
    expect(checkArgs(def, { id: 'a.b', params: { n: 1 } })).toBeNull();
    expect(checkArgs(def, { id: 'a.b', extra: 1 })).toMatch(/unknown argument/);
  });
});

describe('op_list', () => {
  it('lists only operators with the mcp surface, with effect and parameter schema, and filters by text and group', async () => {
    const { d } = rig();
    const r = await d.call('op_list', {});
    expect(r.ok).toBe(true);
    const ops = (r as { result: { ops: Array<{ id: string; effect: string; params: unknown }> } }).result.ops;
    expect(ops.map((o) => o.id)).not.toContain('t.palette');
    expect(ops.find((o) => o.id === 't.destroy')).toMatchObject({ effect: 'destructive', params: { type: 'object' } });
    const some = (await d.call('op_list', { text: 'export' })) as { result: { ops: Array<{ id: string }> } };
    expect(some.result.ops.map((o) => o.id)).toEqual(['t.export']);
    expect(((await d.call('op_list', { group: 'Nope' })) as { result: { ops: unknown[] } }).result.ops).toEqual([]);
  });
  it('rejects non-string filters', async () => {
    expect(await rig().d.call('op_list', { text: 3 })).toMatchObject({ ok: false, error: { code: 'bad_args' } });
  });
});

describe('op_run', () => {
  it('a read operator runs without say and returns summary and value', async () => {
    const { d, state } = rig();
    expect(await d.call('op_run', { id: 't.read' })).toEqual({ ok: true, result: { ok: true, summary: 'ran t.read', value: { n: 1 } } });
    expect(state.say).toEqual([]);
  });
  it('view and write operators need say, then show it and run', async () => {
    const { d, state } = rig();
    expect(await d.call('op_run', { id: 't.view' })).toMatchObject({ ok: false, error: { code: 'bad_args' } });
    expect(runs).toEqual([]);
    expect(await d.call('op_run', { id: 't.write', say: 'Writing' })).toMatchObject({ ok: true, result: { ok: true } });
    expect(await d.call('op_run', { id: 't.view', say: 'Looking' })).toMatchObject({ ok: true, result: { ok: true } });
    expect(state.say).toEqual(['Writing', 'Looking']);
    expect(runs).toEqual(['t.write', 't.view']);
  });
  it('export and destructive operators are refused with consent_required until the chip toggle is on, and never run before', async () => {
    const { d, state } = rig();
    for (const id of ['t.export', 't.destroy']) expect(await d.call('op_run', { id, say: 'Go' })).toMatchObject({ ok: false, error: { code: 'consent_required' } });
    expect(runs).toEqual([]);
    expect(state.say).toEqual([]);
    state.allow = true;
    expect(await d.call('op_run', { id: 't.destroy', say: 'Go' })).toMatchObject({ ok: true, result: { ok: true } });
    expect(runs).toEqual(['t.destroy']);
    state.allow = false;
    expect(await d.call('op_run', { id: 't.destroy', say: 'Go' })).toMatchObject({ ok: false, error: { code: 'consent_required' } });
  });
  it('gated operators still need say once allowed', async () => {
    const { d, state } = rig();
    state.allow = true;
    expect(await d.call('op_run', { id: 't.export' })).toMatchObject({ ok: false, error: { code: 'bad_args' } });
  });
  it('bad_params names the path and nothing runs', async () => {
    const { d } = rig();
    expect(await d.call('op_run', { id: 't.read', params: { n: 'x' } })).toEqual({ ok: true, result: { ok: false, error: { code: 'bad_params', message: 'n: expected integer, got string' } } });
    expect(await d.call('op_run', { id: 't.read', params: { m: 1 } })).toMatchObject({ result: { ok: false, error: { code: 'bad_params' } } });
    expect(runs).toEqual([]);
  });
  it('a file parameter is refused as bad_params, at any depth', async () => {
    const { d } = rig();
    expect(await d.call('op_run', { id: 't.read', params: { f: { $file: 'a.ifc' } } })).toMatchObject({ result: { ok: false, error: { code: 'bad_params' } } });
    expect(await d.call('op_run', { id: 't.read', params: { l: [{ x: { $file: 'a' } }] } })).toMatchObject({ result: { ok: false, error: { code: 'bad_params' } } });
    expect(runs).toEqual([]);
  });
  it('an operator that needs the viewer reports needs_viewer when there is none', async () => {
    const { d } = rig(false);
    expect(await d.call('op_run', { id: 't.needsViewer', say: 'Go' })).toMatchObject({ result: { ok: false, error: { code: 'needs_viewer' } } });
    expect(await rig(true).d.call('op_run', { id: 't.needsViewer', say: 'Go' })).toMatchObject({ result: { ok: true } });
  });
  it('unknown operators and operators without the mcp surface are unknown_op; bad shapes are bad_args', async () => {
    const { d } = rig();
    expect(await d.call('op_run', { id: 'no.such' })).toMatchObject({ result: { ok: false, error: { code: 'unknown_op' } } });
    expect(await d.call('op_run', { id: 't.palette' })).toMatchObject({ result: { ok: false, error: { code: 'unknown_op' } } });
    expect(await d.call('op_run', {})).toMatchObject({ ok: false, error: { code: 'bad_args' } });
    expect(await d.call('op_run', { id: 't.read', params: [] })).toMatchObject({ ok: false, error: { code: 'bad_args' } });
  });
  it('the value is scrubbed like the ledger: no key-like fields, no pictures', async () => {
    const { d } = rig();
    const r = (await d.call('op_run', { id: 't.leaky' })) as { result: { value: Record<string, unknown> } };
    const text = JSON.stringify(r.result.value);
    expect(text).not.toContain('secret');
    expect(text).not.toContain('data:image');
    expect(r.result.value['title']).toBe('x');
  });
});

describe('MCP handler', () => {
  it('lists the two tools and turns an operator failure into a tool error `<code>: <message>`', async () => {
    const { d } = rig();
    const h = createMcpHandler({ call: async (t, a) => { const r = await d.call(t, a); return r.ok ? { ok: true, result: r.result } : { ok: false, error: r.error }; }, resources: [] });
    const list = (await h.handle({ jsonrpc: '2.0', id: 1, method: 'tools/list' }))!.result as { tools: Array<{ name: string }> };
    expect(list.tools.map((t) => t.name)).toEqual(expect.arrayContaining(['op_list', 'op_run']));
    const bad = (await h.handle({ jsonrpc: '2.0', id: 2, method: 'tools/call', params: { name: 'op_run', arguments: { id: 't.read', params: { n: 'x' } } } }))!.result as { isError?: boolean; content: Array<{ text: string }> };
    expect(bad.isError).toBe(true);
    expect(bad.content[0]!.text).toBe('bad_params: n: expected integer, got string');
    const refused = (await h.handle({ jsonrpc: '2.0', id: 3, method: 'tools/call', params: { name: 'op_run', arguments: { id: 't.destroy', say: 'Go' } } }))!.result as { isError?: boolean; content: Array<{ text: string }> };
    expect(refused.isError).toBe(true);
    expect(refused.content[0]!.text).toMatch(/^consent_required: /);
    const ok = (await h.handle({ jsonrpc: '2.0', id: 4, method: 'tools/call', params: { name: 'op_run', arguments: { id: 't.read' } } }))!.result as { isError?: boolean; content: Array<{ text: string }> };
    expect(ok.isError).toBeUndefined();
    expect(JSON.parse(ok.content[0]!.text)).toMatchObject({ ok: true, summary: 'ran t.read' });
  });
});
