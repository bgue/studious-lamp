// MCP over JSON-RPC 2.0 (docs/design/agent-mcp.md section 2). Transport-free: `handle(message)` returns the response object or null for a
// notification, so stdio, tests and any later transport share it.
import { isToolName, type BridgeError, type ToolName } from '../protocol';
import type { CallOutcome } from './bridge';
import { checkArgs, TOOLS, toolList } from './schemas';

export const SUPPORTED_PROTOCOLS = ['2025-06-18', '2025-03-26'] as const;
export const LATEST_PROTOCOL = '2025-06-18';
export const SERVER_INFO = { name: 'xray-mcp', version: '0.1.0' };

export const SERVER_INSTRUCTIONS =
  'Controls the xray IFC viewer the user has open in the browser. Show things with xrayanim scripts (script_run); read data with model_info, query and issue_list; ' +
  'record findings with issue_propose (the user must accept them). Every action that changes what the user sees takes a `say` line that is shown as a caption. ' +
  'Everything else the viewer can do is an operator: list them with op_list and run one with op_run (read and view operators are free; export and destructive ones need the user to allow them on the agent chip). ' +
  'Read the resources xray://docs/script-grammar and xray://docs/query first.';

export interface McpResource {
  uri: string;
  name: string;
  description: string;
  mimeType: string;
  /** Text of the resource. */
  read: () => Promise<string> | string;
}

export interface McpHandlerOptions {
  /** Forward a tool call to the viewer. */
  call: (tool: ToolName, args: unknown) => Promise<CallOutcome>;
  resources: McpResource[];
  log?: (line: string) => void;
}

export interface JsonRpcResponse {
  jsonrpc: '2.0';
  id: string | number | null;
  result?: unknown;
  error?: { code: number; message: string; data?: unknown };
}

export interface McpHandler {
  handle(message: unknown): Promise<JsonRpcResponse | null>;
}

const E = { parse: -32700, invalid: -32600, method: -32601, params: -32602, internal: -32603, notFound: -32002 };

const errText = (e: BridgeError): string => `${e.code}: ${e.message}`;

/** One MCP tool result for a viewer outcome. */
export function toToolResult(tool: ToolName, o: CallOutcome): { content: unknown[]; isError?: true } {
  if (!o.ok) return { content: [{ type: 'text', text: errText(o.error) }], isError: true };
  const r = o.result as { data?: unknown; mimeType?: unknown } | null;
  if (tool === 'screenshot' && r && typeof r.data === 'string' && typeof r.mimeType === 'string') {
    return { content: [{ type: 'image', data: r.data, mimeType: r.mimeType }] };
  }
  // an operator that ran but failed (bad_params, needs_viewer, poll_refused, ...) is a tool error: `<code>: <message>`
  if (tool === 'op_run' && r && (r as { ok?: unknown }).ok === false) {
    const e = (r as { error?: { code?: unknown; message?: unknown } }).error;
    return { content: [{ type: 'text', text: `${String(e?.code ?? 'internal')}: ${String(e?.message ?? 'The operator failed.')}` }], isError: true };
  }
  return { content: [{ type: 'text', text: JSON.stringify(o.result ?? null) }] };
}

const toolError = (code: BridgeError['code'], message: string): { content: unknown[]; isError: true } =>
  ({ content: [{ type: 'text', text: errText({ code, message }) }], isError: true });

export function createMcpHandler(opts: McpHandlerOptions): McpHandler {
  const log = opts.log ?? ((): void => {});
  const fail = (id: JsonRpcResponse['id'], code: number, message: string): JsonRpcResponse => ({ jsonrpc: '2.0', id, error: { code, message } });
  const ok = (id: JsonRpcResponse['id'], result: unknown): JsonRpcResponse => ({ jsonrpc: '2.0', id, result });

  async function dispatch(id: JsonRpcResponse['id'], method: string, params: Record<string, unknown>): Promise<JsonRpcResponse> {
    switch (method) {
      case 'initialize': {
        const asked = params['protocolVersion'];
        const version = (SUPPORTED_PROTOCOLS as readonly unknown[]).includes(asked) ? (asked as string) : LATEST_PROTOCOL;
        return ok(id, {
          protocolVersion: version,
          capabilities: { tools: { listChanged: false }, resources: { listChanged: false, subscribe: false } },
          serverInfo: SERVER_INFO,
          instructions: SERVER_INSTRUCTIONS,
        });
      }
      case 'ping':
        return ok(id, {});
      case 'tools/list':
        return ok(id, { tools: toolList() });
      case 'tools/call': {
        const name = params['name'];
        if (typeof name !== 'string' || !isToolName(name)) return fail(id, E.params, `unknown tool "${String(name)}"`);
        const def = TOOLS.find((t) => t.name === name);
        const args = params['arguments'] ?? {};
        const problem = def ? checkArgs(def, args) : 'unknown tool';
        if (problem) return ok(id, toolError('bad_args', problem));
        return ok(id, toToolResult(name, await opts.call(name, args)));
      }
      case 'resources/list':
        return ok(id, { resources: opts.resources.map(({ uri, name, description, mimeType }) => ({ uri, name, description, mimeType })) });
      case 'resources/templates/list':
        return ok(id, { resourceTemplates: [] });
      case 'resources/read': {
        const uri = params['uri'];
        const res = opts.resources.find((r) => r.uri === uri);
        if (!res) return fail(id, E.notFound, `unknown resource "${String(uri)}"`);
        try {
          return ok(id, { contents: [{ uri: res.uri, mimeType: res.mimeType, text: await res.read() }] });
        } catch (e) {
          // a tool-style failure from the viewer (model_summary) or an unreadable doc file
          const be = (e as { bridgeError?: BridgeError }).bridgeError;
          return fail(id, E.internal, be ? errText(be) : `cannot read ${res.uri}: ${e instanceof Error ? e.message : String(e)}`);
        }
      }
      default:
        return fail(id, E.method, `method not found: ${method}`);
    }
  }

  return {
    async handle(message) {
      if (typeof message !== 'object' || message === null || Array.isArray(message)) return fail(null, E.invalid, 'a JSON-RPC request must be an object');
      const m = message as Record<string, unknown>;
      const hasId = typeof m['id'] === 'string' || typeof m['id'] === 'number';
      if (m['jsonrpc'] !== '2.0' || typeof m['method'] !== 'string') {
        // a response from the client (we send no requests) or garbage
        return hasId && m['method'] === undefined ? null : fail(hasId ? (m['id'] as string | number) : null, E.invalid, 'invalid JSON-RPC request');
      }
      const method = m['method'];
      if (!hasId) {
        log(`notification ${method}`);
        return null;
      }
      const params = typeof m['params'] === 'object' && m['params'] !== null && !Array.isArray(m['params']) ? (m['params'] as Record<string, unknown>) : {};
      try {
        return await dispatch(m['id'] as string | number, method, params);
      } catch (e) {
        log(`internal error in ${method}: ${e instanceof Error ? e.message : String(e)}`);
        return fail(m['id'] as string | number, E.internal, 'internal error');
      }
    },
  };
}

export const JSONRPC_PARSE_ERROR: JsonRpcResponse = { jsonrpc: '2.0', id: null, error: { code: E.parse, message: 'parse error' } };
