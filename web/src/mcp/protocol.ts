// Agent bridge protocol (docs/design/agent-mcp.md section 3): the shared contract between the xray-mcp server (Node, src/mcp/server)
// and the viewer's bridge client (src/agent). Pure types and constants; no DOM, no Node imports, so both sides import it.

import type { OpListArgs, OpListResult, OpRunArgs, OpRunResult } from '../ops/types';

/** Protocol tag carried in hello and every request. Bump on an incompatible change. */
export const BRIDGE_PROTOCOL = 'xray-agent-bridge/1';

/** Default port of the bridge. Fixed so the viewer's origin (and its storage) stays the same between runs. */
export const DEFAULT_BRIDGE_PORT = 7811;

/** The meta tag the server injects into the page it serves. The viewer reads it once, then removes the element. */
export const TOKEN_META_NAME = 'xray-agent';

/** HTTP paths of the bridge (all but GET / need `Authorization: Bearer <token>`). */
export const BRIDGE_PATHS = {
  page: '/',
  hello: '/agent/hello',
  stream: '/agent/stream',
  result: '/agent/result',
} as const;

/** Server -> viewer keep-alive interval on the stream, in milliseconds. */
export const PING_MS = 15_000;

/** How long the server waits for a viewer result before failing the MCP call with `timeout`. script_run returns at once. */
export const CALL_TIMEOUT_MS = 30_000;

/** Limits for scripts an agent runs (passed as CompileOptions.limits). */
export const AGENT_SCRIPT_LIMITS = { maxDuration: 120, maxCues: 500 } as const;

/** Issue proposal caps (enforced in the viewer, not the server). */
export const PROPOSAL_LIMITS = { perCall: 10, pending: 25 } as const;

/** Pacing (viewer side): a caption with `say` shows at least this long, and a write waits this long after it appears. */
export const PACING = { sayMinMs: 1500, dwellBeforeWriteMs: 600 } as const;

export type ToolName =
  | 'model_info'
  | 'query'
  | 'script_check'
  | 'script_run'
  | 'script_status'
  | 'script_stop'
  | 'issue_propose'
  | 'issue_list'
  | 'screenshot'
  /** The operator gateway (docs/design/operators.md section 5): generated from the registry in the viewer. */
  | 'op_list'
  | 'op_run';

/** Tools that change what the user sees or stores. They need `say` and are paced. */
export const MUTATING_TOOLS: ReadonlySet<ToolName> = new Set<ToolName>(['script_run', 'script_stop', 'issue_propose']);

export type ErrorCode =
  | 'not_connected' // no viewer tab is attached (server side)
  | 'timeout' // the viewer did not answer within CALL_TIMEOUT_MS (server side)
  | 'bad_args'
  | 'busy' // a script is already playing (the user's or the agent's)
  | 'model_changed' // the model set changed between the call and its effect
  | 'no_model'
  | 'user_took_over' // the user clicked or scrolled the canvas during an agent run, or pressed Stop
  | 'limit' // proposal cap, script limits
  | 'consent_required' // screenshot, or an export or destructive operator, while the session toggle is off
  | 'compile_error'
  | 'unknown_run'
  | 'internal';

export interface BridgeError {
  code: ErrorCode;
  message: string;
  /** For `compile_error`: the diagnostics of the script, with their traces. */
  diagnostics?: ScriptDiag[];
}

// ------------------------------------------------------------------ tool arguments and results

export type ModelInfoArgs = Record<string, never>;
export interface ModelInfoResult {
  modelSetId: string | null;
  models: Array<{ name: string; elements: number; storeys: string[]; classes: Record<string, number> }>;
}

export interface QueryArgs {
  /** The criteria language of src/query (as after `select where`). */
  criteria: string;
  /** Most GlobalIds returned; default 200, at most 2000. */
  limit?: number;
}
export interface QueryResult {
  count: number;
  globalIds: string[];
  truncated: boolean;
}

export interface ScriptCheckArgs {
  text: string;
  params?: Record<string, string | number | boolean>;
}
/** The technical part of a script diagnostic (the same shape as `DiagnosticTrace` of the compiler; declared here because this file does not import the script modules). */
export interface ScriptDiagTrace {
  phase: 'lex' | 'parse' | 'compile' | 'prepare' | 'run';
  /** Grammar rule path, outermost first. */
  rule?: string[];
  found?: { kind: string; text?: string; line: number; col: number };
  expected?: string[];
  stmt?: string;
  resolving?: { kind: string } & Record<string, string | number>;
  excerpt?: string;
  internal?: { name: string; message: string; stack: string[] };
}
export interface ScriptDiag {
  line: number;
  severity: 'error' | 'warning' | 'info';
  message: string;
  col?: number;
  /** Stable code, `syntax.unexpected`. */
  code?: string;
  /** The technical part: phase, grammar rule path, what was found and expected, what was resolved, the source excerpt. */
  trace?: ScriptDiagTrace;
}
export interface ScriptCheckResult {
  ok: boolean;
  errors: ScriptDiag[];
  /** Length of the compiled score in seconds, or null when it does not compile. */
  duration: number | null;
  cues: number;
}

export interface ScriptRunArgs {
  text: string;
  /** One line shown as a caption before the run starts. Required. */
  say: string;
  /** false (default): demonstrate, the view is restored after the run. true: the end state stays (for a following issue_propose). */
  leave?: boolean;
  params?: Record<string, string | number | boolean>;
  /** A task (`script task`): the answers, in order, for its `ask`, `answer` and `confirm` statements (nobody is there to type them). */
  answers?: string[];
}
export interface ScriptRunResult {
  runId: string;
  duration: number;
  /** The script was a task: it runs one statement after another; poll script_status for its end and its log. */
  task?: true;
}

export interface ScriptStatusArgs {
  runId: string;
}
export type RunState = 'running' | 'done' | 'stopped' | 'failed' | 'took_over';
export interface ScriptStatusResult {
  runId: string;
  state: RunState;
  /** Source line of the cue playing, or the last one. */
  line: number | null;
  t: number;
  duration: number;
  error?: BridgeError;
  /** A task run: how it ended, its log and what could not be undone. */
  task?: { message: string; log: string[]; ops: Array<{ op: string; ok: boolean; line: number; message?: string }>; notUndone: string[] };
}

export interface ScriptStopArgs {
  runId?: string;
  say: string;
}
export interface ScriptStopResult {
  stopped: boolean;
}

export interface IssueProposeArgs {
  title: string;
  description?: string;
  say: string;
  /** Elements the issue is about (GlobalIds). The viewpoint is the current view. */
  globalIds?: string[];
  priority?: 'Low' | 'Normal' | 'High' | 'Critical';
  type?: string;
}
export interface IssueProposeResult {
  proposalId: string;
  /** true when an identical pending proposal (same title and element set) already existed; its id is returned. */
  deduped: boolean;
  pending: number;
}

export interface IssueListArgs {
  /** Include agent proposals that are not accepted yet. Default true. */
  includeProposals?: boolean;
  limit?: number;
}
export interface IssueSummary {
  id: string;
  title: string;
  status: string;
  priority?: string;
  labels: string[];
  elements: number;
  /** 'topic' for an issue of the project, 'proposal' for a staged agent proposal. */
  kind: 'topic' | 'proposal';
}
export interface IssueListResult {
  issues: IssueSummary[];
  truncated: boolean;
}

export interface ScreenshotArgs {
  say: string;
  /** Width in pixels, at most 1280 (default 1024). */
  width?: number;
}
export interface ScreenshotResult {
  mimeType: 'image/png';
  /** Base64 PNG, without the data: prefix. */
  data: string;
  width: number;
  height: number;
}

export type { OpListArgs, OpListResult, OpRunArgs, OpRunResult };

export interface ToolArgs {
  model_info: ModelInfoArgs;
  query: QueryArgs;
  script_check: ScriptCheckArgs;
  script_run: ScriptRunArgs;
  script_status: ScriptStatusArgs;
  script_stop: ScriptStopArgs;
  issue_propose: IssueProposeArgs;
  issue_list: IssueListArgs;
  screenshot: ScreenshotArgs;
  op_list: OpListArgs;
  op_run: OpRunArgs;
}
export interface ToolResults {
  model_info: ModelInfoResult;
  query: QueryResult;
  script_check: ScriptCheckResult;
  script_run: ScriptRunResult;
  script_status: ScriptStatusResult;
  script_stop: ScriptStopResult;
  issue_propose: IssueProposeResult;
  issue_list: IssueListResult;
  screenshot: ScreenshotResult;
  op_list: OpListResult;
  op_run: OpRunResult;
}

// ------------------------------------------------------------------ wire messages

/** POST /agent/hello body: sent by the viewer when it attaches (and after a reload). */
export interface HelloMessage {
  protocol: typeof BRIDGE_PROTOCOL;
  release: number | null;
  modelSetId: string | null;
  models: string[];
}

/** One NDJSON line on GET /agent/stream. */
export type StreamMessage =
  | { type: 'ping' }
  | { type: 'call'; id: number; tool: ToolName; args: unknown }
  /** The server has a newer viewer stream; this one should stop reconnecting. */
  | { type: 'replaced' };

/** POST /agent/result body. */
export type ResultMessage =
  | { id: number; ok: true; result: unknown }
  | { id: number; ok: false; error: BridgeError };

/** Is a string a known tool name? */
export function isToolName(s: string): s is ToolName {
  return (
    s === 'model_info' || s === 'query' || s === 'script_check' || s === 'script_run' || s === 'script_status' ||
    s === 'script_stop' || s === 'issue_propose' || s === 'issue_list' || s === 'screenshot' || s === 'op_list' || s === 'op_run'
  );
}
