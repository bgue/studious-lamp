// Operator registry: contract for docs/design/operators.md. Types only. No DOM and no Node imports; the imports below are type-only, so
// the viewer, the `xray` CLI bundle, the MCP server and the tests all compile against this file.

import type { ViewerApp } from '../app';
import type { BcfTopic } from '../bcf/model';
import type { IssueLocator } from '../issues/fieldLocation';
import type { RenderPort } from '../issues/overheadRender';
import type { ComputeRun } from '../partition/runtime';
import type { LocateQuery, LocationPath, PartitionParams, PartitionSet } from '../partition/types';
import type { SceneModel } from '../types';

// ------------------------------------------------------------------ parameters and results

export type OpScalar = string | number | boolean | null;
export type OpValue = OpScalar | OpValue[] | { [key: string]: OpValue };
/** Parameters are plain JSON. Elements are named by GlobalId, never by viewer index. No person, key or token (section 6). */
export type OpParams = { [key: string]: OpValue };

/** The JSON Schema subset the validator, the dialog builder, the CLI and the MCP gateway understand. */
export interface OpSchema {
  type?: 'string' | 'number' | 'integer' | 'boolean' | 'array' | 'object' | 'null';
  description?: string;
  properties?: Record<string, OpSchema>;
  required?: string[];
  items?: OpSchema;
  enum?: OpScalar[];
  default?: OpValue;
  minimum?: number;
  maximum?: number;
  maxLength?: number;
  maxItems?: number;
  additionalProperties?: boolean;
  /** `globalId`, `criteria` (the query language), `file` (a file reference, see OpFileRef), `colour`. */
  format?: 'globalId' | 'criteria' | 'file' | 'colour';
  /** Display unit for the dialog: 'm', 'deg', 's'. */
  'x-unit'?: string;
  /** The value is never written to the ledger, the console or an MCP result. */
  'x-private'?: boolean;
}
export type OpParamsSchema = OpSchema & { type: 'object' };

/** A file parameter. The host resolves it: a picked or dropped file in the viewer, a path on the CLI. Refused over MCP. */
export interface OpFileRef { $file: string }

// ------------------------------------------------------------------ safety

/**
 * What a run can do, worst case. read: nothing changes. view: camera, visibility, selection, modes (the session's view state).
 * write: stored project data changes (issues, sets, views, decisions, partitions). export: data leaves the viewer (a download, a
 * screenshot, a saved IFC). destructive: stored data is removed or replaced and the undo stack cannot bring it back.
 */
export type OpEffect = 'read' | 'view' | 'write' | 'export' | 'destructive';

/** What must be there for the operator to run; the registry turns a missing one into a poll reason before `poll` is called. */
export type OpNeed = 'model' | 'selection' | 'viewer' | 'issues' | 'partitions' | 'geometry';

/** none: nothing to undo. stack: the viewer's undo stack already captures the change. own: `execute` returns `undo`. */
export type OpUndo = 'none' | 'stack' | 'own';

/** Where an operator is offered. Keys always go through an XrayAction (hold, repeat and modifiers stay there). */
export type OpSurface = 'palette' | 'cli' | 'mcp' | 'script';

/** never: view and read operators. run: one `op.run` event. domain: the implementation records its own kind (`classify.run`, `issue.import`). */
export type OpLedger = 'never' | 'run' | 'domain';

/** rerun: `xray-replay` runs it again with the recorded parameters and compares the digest. note: counted, not run. */
export type OpReplay = 'rerun' | 'note';

export type OpHost = 'viewer' | 'cli';
/** `task`: a `script task` run (src/anim/script/task.ts): it runs read, view and write operators itself, export ones behind an `export` statement. */
export type OpVia = 'key' | 'palette' | 'ui' | 'script' | 'task' | 'agent' | 'cli' | 'replay';

// ------------------------------------------------------------------ context

export interface ModelPort {
  modelSetId: string;
  scene: SceneModel;
  files: ReadonlyArray<{ name: string; sha256: string }>;
  /** GlobalIds matching a criteria text of src/query. */
  query(criteria: string): string[];
  /** The IFC files the model was made from, as they were opened (bytes). Absent or empty: the model did not come from IFC (a glb, a sample). */
  sourceFiles?(): Promise<Array<{ name: string; bytes: Uint8Array }>>;
}

/** The selection as GlobalIds. In the viewer it is the live selection; headless it starts from `--select` and lives for the run. */
export interface SelectionPort {
  get(): string[];
  set(globalIds: readonly string[]): void;
}

/** Issues as data (no camera, no snapshot). Headless it is backed by a bcfzip or a side file given on the command line. */
export interface IssuesPort {
  topics(): readonly BcfTopic[];
  /** Add or replace topics by guid in one step (the list and the pins are rebuilt once). */
  adopt(topics: readonly BcfTopic[]): void;
  remove(guids: readonly string[]): number;
}

/**
 * The partitions of the loaded model set, computed on first use (`partition/runtime.ts`). `compute` and `ensure` run in slices; `locate`
 * reads the current set (empty path until one is computed).
 */
export interface PartitionsPort {
  current(): PartitionSet | null;
  /** The last run with its counts and suggestions, or null. */
  last(): ComputeRun | null;
  /** Compute with the parameters given on top of the current ones. */
  compute(params?: Partial<PartitionParams>): Promise<ComputeRun>;
  /** The set, computed on first use. */
  ensure(): Promise<PartitionSet>;
  locate(q: LocateQuery): LocationPath;
  /** The locator for issues (null until computed). */
  locator(): IssueLocator | null;
  rename(scheme: string, key: string, name: string): boolean;
}

/** Files in and out. Viewer: pickers and downloads. CLI: paths, with writes only under `--out`. */
export interface IoPort {
  read(ref: OpFileRef): Promise<{ name: string; bytes: Uint8Array }>;
  write(name: string, data: Uint8Array | string, mime?: string): Promise<void>;
}

/** Only in the viewer. An operator that touches it lists `viewer` in `needs`, so it is refused headless before it loads. */
export interface ViewerPort {
  app: ViewerApp;
  /** Show a caption (agent pacing and scripts use it). */
  say(text: string): void;
}

/** Typed seams between features (replaces `window.__xray*`). Features add their entry by declaration merging on this interface. */
export interface ServiceMap {}
export type ServiceName = keyof ServiceMap & string;

export interface ServiceRegistry {
  /** Register a service. Returns an unregister function. A second provider of a name replaces the first. */
  provide<K extends ServiceName>(name: K, api: ServiceMap[K]): () => void;
  get<K extends ServiceName>(name: K): ServiceMap[K] | undefined;
  /** Resolves when the service is provided (now or later), so install order does not matter. */
  when<K extends ServiceName>(name: K): Promise<ServiceMap[K]>;
  has(name: string): boolean;
}

export interface OpContext {
  host: OpHost;
  via: OpVia;
  model: ModelPort | null;
  selection: SelectionPort;
  issues: IssuesPort | null;
  partitions: PartitionsPort | null;
  services: ServiceRegistry;
  io: IoPort;
  viewer: ViewerPort | null;
  signal: AbortSignal;
  progress(done: number, total: number, what?: string): void;
  /** One line of console output (the CLI sends it to standard error; the viewer leaves it out and uses the browser console). */
  log?(line: string): void;
  /** Only on the command line: read another IFC file as a model of its own (revision.compare reads the earlier model with it). */
  readModel?(file: { name: string; bytes: Uint8Array }): Promise<SceneModel>;
  /** Only on the command line: change the files the model is made of (model.open, model.add, model.remove). `ctx.model` and the partitions are the new ones afterwards. */
  setModelFiles?(change: (current: ReadonlyArray<{ name: string; bytes: Uint8Array }>) => Array<{ name: string; bytes: Uint8Array }>): Promise<void>;
  /** Only on the command line with --render: a headless browser that draws the 3D pictures (issues.overhead). */
  render?: RenderPort;
}
export type ViewerOpContext = OpContext & { host: 'viewer'; viewer: ViewerPort };

// ------------------------------------------------------------------ outcome

export type OpErrorCode =
  | 'unknown_op' | 'bad_params' | 'poll_refused' | 'needs_viewer' | 'no_model' | 'confirm_required' | 'not_allowed'
  | 'busy' | 'cancelled' | 'model_changed' | 'limit' | 'failed' | 'internal';

export interface OpError { code: OpErrorCode; message: string }

export type OpOutcome<R = unknown> =
  | {
    ok: true;
    value: R;
    /** One plain line for the status bar, the CLI and the agent. */
    summary?: string;
    /** Counts and short facts for the ledger and the replay digest: numbers, booleans and enum-like strings only. */
    facts?: Record<string, number | boolean | string>;
    /** With `undo: 'own'`: puts back what the run changed. */
    undo?: () => void | Promise<void>;
  }
  | { ok: false; error: OpError };

// ------------------------------------------------------------------ the operator

/** The lazy part: loaded on the first run. */
export interface OpImpl<P extends OpParams = OpParams, R = unknown> {
  execute(ctx: OpContext, params: P): OpOutcome<R> | Promise<OpOutcome<R>>;
  /** Viewer only: ask the user for the parameters (a dialog). Null means cancelled. Without it a form is built from the schema. */
  invoke?(ctx: ViewerOpContext, initial: Partial<P>): Promise<P | null>;
}

/** The part registered at install: plain data plus `poll` and `load`. Cheap to import; pulls in no feature code. */
export interface OpManifest<P extends OpParams = OpParams, R = unknown> {
  /** Dotted and stable: `select.where`, `partition.compute`. The id of the action it replaces, where there is one. */
  id: string;
  label: string;
  group: string;
  description?: string;
  /** Bump when the parameters or the meaning change; replay refuses a different version. */
  version: number;
  params: OpParamsSchema;
  result?: OpSchema;
  effect: OpEffect;
  needs: OpNeed[];
  undo: OpUndo;
  surfaces: OpSurface[];
  ledger: OpLedger;
  replay: OpReplay;
  /** Null when it can run now, else one plain sentence saying why not. Synchronous and cheap: it runs on every palette open. */
  poll?(ctx: OpContext): string | null;
  load(): Promise<OpImpl<P, R>>;
}
export type AnyOp = OpManifest<any, any>;

export interface RunOptions {
  /** The user confirmed (dialog, `--yes`, the agent chip). Needed for `export` and `destructive` unless via is key, palette or ui. */
  confirmed?: boolean;
  /** The script or task wrote `export <operator>(...)`: the explicit statement lets an `export` operator run from a script or a task (it hands out a file). */
  scriptExport?: boolean;
  /** Open the dialog first (palette and toolbar do, keys do not). */
  ask?: boolean;
}

export interface OpRegistry {
  register<P extends OpParams, R>(op: OpManifest<P, R>): () => void;
  get(id: string): AnyOp | undefined;
  list(filter?: { surface?: OpSurface; group?: string; text?: string }): AnyOp[];
  onChanged(cb: () => void): () => void;
  /** Needs, then `poll`, without loading the implementation. */
  poll(id: string, ctx: OpContext): string | null;
  /** Validate, fill defaults, check needs and poll, gate by effect and via, load, execute, record. Never throws. */
  run(id: string, params: OpParams, ctx: OpContext, o?: RunOptions): Promise<OpOutcome>;
}

// ------------------------------------------------------------------ surfaces

/** An action bound to an operator: `actionFromOp` makes the XrayAction (`enabled` is poll, `run` is registry.run). */
export interface OpBinding { op: string; params?: OpParams; keys: string[]; label?: string; group?: string; repeat?: boolean }

/** The manifest without functions: `xray ops list --json`, MCP `op_list`, the palette. */
export type OpListEntry = Pick<OpManifest, 'id' | 'label' | 'group' | 'description' | 'version' | 'params' | 'effect' | 'needs' | 'undo' | 'surfaces'> & {
  /** Present when the operator cannot run now. */
  refused?: string;
};

/** MCP gateway tools (added to mcp/protocol.ts ToolArgs / ToolResults at the join). */
export interface OpListArgs { text?: string; group?: string }
export interface OpListResult { ops: OpListEntry[] }
export interface OpRunArgs { id: string; params?: OpParams; say: string }
export interface OpRunResult { ok: boolean; summary?: string; value?: OpValue; error?: OpError }

/** The script statement `run <op> ( name = expr, ... )` after parsing; values are evaluated by the compiler. */
export interface RunStatement { op: string; args: Array<{ name: string; line: number }>; line: number }

/** `data` of the ledger event `op.run`. No names, no file paths, no private parameters. */
export interface OpRunRecord {
  op: string;
  v: number;
  via: OpVia;
  host: OpHost;
  /** Canonical (keys sorted), private values dropped, file references reduced to `{ sha256, bytes }`, long strings to `{ chars, sha256 }`. */
  params: OpParams;
  ok: boolean;
  code?: OpErrorCode;
  facts?: Record<string, number | boolean | string>;
  /** sha256 of the canonical `facts`; what replay compares. */
  digest?: string;
}
