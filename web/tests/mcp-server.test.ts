// The MCP handler, tool schemas and resources, and an end-to-end initialize -> tools/call through the bridge to a fake viewer.
import { fileURLToPath } from 'node:url';
import { afterEach, describe, expect, it } from 'vitest';
import { isToolName, MUTATING_TOOLS, type ToolName } from '../src/mcp/protocol';
import { createMcpHandler, type JsonRpcResponse } from '../src/mcp/server/mcp';
import { createResources } from '../src/mcp/server/resources';
import { TOOLS, toolList } from '../src/mcp/server/schemas';
import { FakeViewer, startBridge, type Started } from './mcp-helpers';

const DOCS = fileURLToPath(new URL('../docs-features', import.meta.url));
const NINE: ToolName[] = ['model_info', 'query', 'script_check', 'script_run', 'script_status', 'script_stop', 'issue_propose', 'issue_list', 'screenshot'];

const open: Started[] = [];
const viewers: FakeViewer[] = [];
afterEach(async () => {
  viewers.splice(0).forEach((v) => v.detach());
  for (const s of open.splice(0)) await s.bridge.close();
});

async function rig(): Promise<{ s: Started; v: FakeViewer; rpc: (method: string, params?: unknown, id?: number) => Promise<JsonRpcResponse> }> {
  const s = await startBridge();
  open.push(s);
  const v = new FakeViewer(s.bridge);
  viewers.push(v);
  const h = createMcpHandler({ call: (t, a) => s.bridge.call(t, a), resources: createResources(s.bridge, DOCS) });
  let n = 0;
  const rpc = async (method: string, params?: unknown, id = ++n): Promise<JsonRpcResponse> =>
    (await h.handle({ jsonrpc: '2.0', id, method, ...(params === undefined ? {} : { params }) })) as JsonRpcResponse;
  return { s, v, rpc };
}

describe('initialize and basics', () => {
  it('echoes a supported protocolVersion, else answers 2025-06-18', async () => {
    const { rpc } = await rig();
    for (const [asked, want] of [['2025-06-18', '2025-06-18'], ['2025-03-26', '2025-03-26'], ['2024-11-05', '2025-06-18'], [undefined, '2025-06-18']] as const) {
      const r = await rpc('initialize', { protocolVersion: asked, capabilities: {}, clientInfo: { name: 't', version: '1' } });
      const res = r.result as { protocolVersion: string; capabilities: Record<string, unknown>; serverInfo: { name: string } };
      expect(res.protocolVersion).toBe(want);
      expect(Object.keys(res.capabilities).sort()).toEqual(['resources', 'tools']);
      expect(res.serverInfo.name).toBe('xray-mcp');
    }
  });

  it('answers ping, ignores notifications, rejects unknown methods and junk', async () => {
    const { s } = await rig();
    const h = createMcpHandler({ call: (t, a) => s.bridge.call(t, a), resources: [] });
    expect(await h.handle({ jsonrpc: '2.0', id: 1, method: 'ping' })).toEqual({ jsonrpc: '2.0', id: 1, result: {} });
    expect(await h.handle({ jsonrpc: '2.0', method: 'notifications/initialized' })).toBeNull();
    expect(await h.handle({ jsonrpc: '2.0', id: 2, method: 'nope' })).toMatchObject({ id: 2, error: { code: -32601 } });
    expect(await h.handle([1])).toMatchObject({ id: null, error: { code: -32600 } });
    expect(await h.handle({ jsonrpc: '2.0', id: 3, method: 'tools/call', params: { name: 'rm_rf' } })).toMatchObject({ error: { code: -32602 } });
  });
});

describe('tools/list', () => {
  it('lists the nine tools of protocol.ts unchanged plus op_list and op_run, each with an object inputSchema', async () => {
    const { rpc } = await rig();
    const { tools } = (await rpc('tools/list')).result as { tools: Array<{ name: string; description: string; inputSchema: { type: string; required?: string[]; properties: Record<string, unknown> } }> };
    expect(tools.map((t) => t.name).sort()).toEqual([...NINE, 'op_list', 'op_run'].sort());
    for (const t of tools) {
      expect(isToolName(t.name)).toBe(true);
      expect(t.inputSchema.type).toBe('object');
      expect(t.description.length).toBeGreaterThan(10);
      expect(Object.keys(t)).toEqual(['name', 'description', 'inputSchema']);
    }
    expect(JSON.parse(JSON.stringify(toolList()))).toEqual(tools);
  });

  it('requires `say` on exactly the mutating tools plus screenshot, and matches the argument names of protocol.ts', async () => {
    const byName = Object.fromEntries(TOOLS.map((t) => [t.name, t.inputSchema]));
    for (const n of ['script_run', 'script_stop', 'issue_propose', 'screenshot'] as const) expect(byName[n]?.required).toContain('say');
    for (const n of NINE) if (!['script_run', 'script_stop', 'issue_propose', 'screenshot'].includes(n)) expect(byName[n]?.required ?? []).not.toContain('say');
    for (const n of MUTATING_TOOLS) expect(byName[n]?.required).toContain('say');
    const keys = (n: ToolName): string[] => Object.keys(byName[n]?.properties ?? {}).sort();
    expect(keys('model_info')).toEqual([]);
    expect(keys('query')).toEqual(['criteria', 'limit']);
    expect(keys('script_check')).toEqual(['params', 'text']);
    expect(keys('script_run')).toEqual(['answers', 'leave', 'params', 'say', 'text']);
    expect(keys('script_status')).toEqual(['runId']);
    expect(keys('script_stop')).toEqual(['runId', 'say']);
    expect(keys('issue_propose')).toEqual(['description', 'globalIds', 'priority', 'say', 'title', 'type']);
    expect(keys('issue_list')).toEqual(['includeProposals', 'limit']);
    expect(keys('screenshot')).toEqual(['say', 'width']);
    expect(byName.query?.required).toEqual(['criteria']);
    expect(byName.issue_propose?.properties?.['priority']?.enum).toEqual(['Low', 'Normal', 'High', 'Critical']);
    expect(byName.screenshot?.properties?.['width']?.maximum).toBe(1280);
    expect(byName.query?.properties?.['limit']?.maximum).toBe(2000);
  });
});

describe('tools/call', () => {
  it('rejects bad arguments before the viewer sees them', async () => {
    const { s, v, rpc } = await rig();
    await v.attach();
    const cases: Array<[string, unknown, string]> = [
      ['script_run', { text: 'x' }, 'say'],
      ['script_run', { text: 'x', say: '  ' }, 'say'],
      ['query', {}, 'criteria'],
      ['query', { criteria: 'a', limit: 5000 }, 'at most'],
      ['issue_propose', { title: 't', say: 's', priority: 'Urgent' }, 'one of'],
      ['model_info', { extra: 1 }, 'unknown argument'],
      ['query', 'nope', 'object'],
    ];
    for (const [name, args, frag] of cases) {
      const r = (await rpc('tools/call', { name, arguments: args })).result as { isError: boolean; content: Array<{ text: string }> };
      expect(r.isError, name).toBe(true);
      expect(r.content[0]?.text).toMatch(/^bad_args: /);
      expect(r.content[0]?.text).toContain(frag);
    }
    expect(v.lines.some((m) => m.type === 'call')).toBe(false);
    expect(s.bridge.connected()).toBe(true);
  });

  it('turns a viewer error into isError with `<code>: <message>`', async () => {
    const { v, rpc } = await rig();
    await v.attach();
    v.answer = (m) => ({ id: m.id, ok: false, error: { code: 'consent_required', message: 'Allow screenshots on the agent chip.' } });
    const r = (await rpc('tools/call', { name: 'screenshot', arguments: { say: 'look' } })).result;
    expect(r).toEqual({ isError: true, content: [{ type: 'text', text: 'consent_required: Allow screenshots on the agent chip.' }] });
  });

  it('answers not_connected as a tool error when no viewer is attached', async () => {
    const { rpc } = await rig();
    const r = (await rpc('tools/call', { name: 'model_info', arguments: {} })).result as { isError: boolean; content: Array<{ text: string }> };
    expect(r.isError).toBe(true);
    expect(r.content[0]?.text).toMatch(/^not_connected: /);
  });
});

describe('end to end: MCP -> bridge -> fake viewer', () => {
  it('initialize, then tools/call query and screenshot', async () => {
    const { v, rpc } = await rig();
    await v.attach();
    v.answer = (m) => {
      if (m.tool === 'query') return { id: m.id, ok: true, result: { count: 2, globalIds: ['a', 'b'], truncated: false } };
      if (m.tool === 'screenshot') return { id: m.id, ok: true, result: { mimeType: 'image/png', data: 'iVBORw0KGgo=', width: 10, height: 10 } };
      return undefined;
    };
    expect(((await rpc('initialize', { protocolVersion: '2025-06-18' })).result as { protocolVersion: string }).protocolVersion).toBe('2025-06-18');
    const q = (await rpc('tools/call', { name: 'query', arguments: { criteria: 'class IfcDoor', limit: 10 } })).result as { content: Array<{ type: string; text: string }>; isError?: boolean };
    expect(q.isError).toBeUndefined();
    expect(q.content).toHaveLength(1);
    expect(q.content[0]?.type).toBe('text');
    expect(JSON.parse(q.content[0]?.text ?? '')).toEqual({ count: 2, globalIds: ['a', 'b'], truncated: false });
    expect(v.lines.find((m) => m.type === 'call')).toMatchObject({ tool: 'query', args: { criteria: 'class IfcDoor', limit: 10 } });
    const shot = (await rpc('tools/call', { name: 'screenshot', arguments: { say: 'Showing the door', width: 800 } })).result;
    expect(shot).toEqual({ content: [{ type: 'image', data: 'iVBORw0KGgo=', mimeType: 'image/png' }] });
  });
});

describe('resources', () => {
  it('lists the four resources', async () => {
    const { rpc } = await rig();
    const { resources } = (await rpc('resources/list')).result as { resources: Array<{ uri: string; mimeType: string }> };
    expect(resources.map((r) => r.uri)).toEqual(['xray://docs/script-grammar', 'xray://docs/script-guide', 'xray://docs/query', 'xray://model/summary']);
  });

  it('reads the grammar, guide and query docs from the doc files', async () => {
    const { rpc } = await rig();
    for (const [uri, file] of [['xray://docs/script-grammar', 'animation-script-grammar.md'], ['xray://docs/script-guide', 'animation-script-guide.md'], ['xray://docs/query', 'sets-query.md']] as const) {
      const r = (await rpc('resources/read', { uri })).result as { contents: Array<{ uri: string; mimeType: string; text: string }> };
      const text = (await import('node:fs')).readFileSync(`${DOCS}/${file}`, 'utf8');
      expect(r.contents).toEqual([{ uri, mimeType: 'text/markdown', text }]);
      expect(text.length).toBeGreaterThan(200);
    }
  });

  it('forwards xray://model/summary to model_info, and reports an unknown uri', async () => {
    const { v, rpc } = await rig();
    expect((await rpc('resources/read', { uri: 'xray://model/summary' })).error?.message).toMatch(/not_connected/);
    await v.attach();
    v.answer = (m) => ({ id: m.id, ok: true, result: { modelSetId: 's1', models: [] } });
    const r = (await rpc('resources/read', { uri: 'xray://model/summary' })).result as { contents: Array<{ text: string; mimeType: string }> };
    expect(r.contents[0]?.mimeType).toBe('application/json');
    expect(JSON.parse(r.contents[0]?.text ?? '')).toEqual({ modelSetId: 's1', models: [] });
    expect(v.lines.find((m) => m.type === 'call')).toMatchObject({ tool: 'model_info', args: {} });
    expect((await rpc('resources/read', { uri: 'xray://nope' })).error?.code).toBe(-32002);
  });
});
