// MCP tool definitions: names and argument shapes mirror src/mcp/protocol.ts (the contract); this file only adds JSON Schema and prose.
import { MUTATING_TOOLS, type ToolName } from '../protocol';

export interface JsonSchema {
  type?: string | string[];
  description?: string;
  properties?: Record<string, JsonSchema>;
  required?: string[];
  items?: JsonSchema;
  enum?: unknown[];
  minimum?: number;
  maximum?: number;
  additionalProperties?: boolean | JsonSchema;
}

export interface ToolDef {
  name: ToolName;
  description: string;
  inputSchema: JsonSchema & { type: 'object' };
  /** True for tools that change what the user sees or stores (they require `say`). */
  mutating: boolean;
}

const SAY: JsonSchema = { type: 'string', description: 'One short line shown to the user as a caption before the action. Say what you are about to do and why.' };
const PARAMS: JsonSchema = {
  type: 'object',
  description: 'Values for `param` declarations of the script.',
  additionalProperties: { type: ['string', 'number', 'boolean'] },
};
const obj = (properties: Record<string, JsonSchema>, required: string[] = []): ToolDef['inputSchema'] => ({
  type: 'object',
  properties,
  ...(required.length ? { required } : {}),
  additionalProperties: false,
});

const DEFS: Record<ToolName, { description: string; inputSchema: ToolDef['inputSchema'] }> = {
  model_info: {
    description: 'Describe the loaded model set: its id and, per model, element count, storeys and element classes. Read-only.',
    inputSchema: obj({}),
  },
  query: {
    description: 'Find elements with the viewer criteria language (read resource xray://docs/query). Returns GlobalIds. Read-only.',
    inputSchema: obj(
      {
        criteria: { type: 'string', description: 'Criteria as written after `select where`.' },
        limit: { type: 'integer', minimum: 1, maximum: 2000, description: 'Most GlobalIds returned. Default 200, at most 2000.' },
      },
      ['criteria'],
    ),
  },
  script_check: {
    description: 'Compile an xrayanim script without running it. Returns diagnostics, duration and cue count (read resource xray://docs/script-grammar). Read-only.',
    inputSchema: obj({ text: { type: 'string', description: 'The script source.' }, params: PARAMS }, ['text']),
  },
  script_run: {
    description: 'Play an xrayanim script in the viewer while the user watches. Returns a run id at once; poll script_status. Fails with busy if something is already playing.',
    inputSchema: obj(
      {
        text: { type: 'string', description: 'The script source.' },
        say: SAY,
        leave: { type: 'boolean', description: 'false (default): the view is restored after the run. true: the end state stays, for a following issue_propose.' },
        params: PARAMS,
        answers: { type: 'array', items: { type: 'string' }, description: 'For a task (first line: script task): the answers to its ask, answer and confirm statements, in order. Without one, ask uses its default or the task stops.' },
      },
      ['text', 'say'],
    ),
  },
  script_status: {
    description: 'State of a script run: running, done, stopped, failed or took_over, with the current source line and time. Read-only.',
    inputSchema: obj({ runId: { type: 'string', description: 'The id script_run returned.' } }, ['runId']),
  },
  script_stop: {
    description: 'Stop the current (or the given) script run.',
    inputSchema: obj({ runId: { type: 'string', description: 'Run to stop. Default: the current run.' }, say: SAY }, ['say']),
  },
  issue_propose: {
    description: 'Stage an issue proposal (status Draft, label agent). The user must Accept it in the Issues tab; nothing is exported before that. The viewpoint is the current view.',
    inputSchema: obj(
      {
        title: { type: 'string' },
        description: { type: 'string' },
        say: SAY,
        globalIds: { type: 'array', items: { type: 'string' }, description: 'Elements the issue is about (GlobalIds).' },
        priority: { type: 'string', enum: ['Low', 'Normal', 'High', 'Critical'] },
        type: { type: 'string', description: 'Issue type.' },
      },
      ['title', 'say'],
    ),
  },
  issue_list: {
    description: 'List the issues of the project and, by default, the pending agent proposals. Read-only.',
    inputSchema: obj({
      includeProposals: { type: 'boolean', description: 'Include proposals not accepted yet. Default true.' },
      limit: { type: 'integer', minimum: 1 },
    }),
  },
  screenshot: {
    description: 'A PNG of the current view. Refused with consent_required unless the user turned on "Allow screenshots" on the agent chip.',
    inputSchema: obj(
      {
        say: SAY,
        width: { type: 'integer', minimum: 1, maximum: 1280, description: 'Width in pixels, at most 1280 (default 1024).' },
      },
      ['say'],
    ),
  },
  op_list: {
    description:
      'List the operators of the viewer (the same registry as the command palette): id, label, group, what it does, its parameter schema, effect (read, view, write, export, destructive), ' +
      'what it needs and, when it cannot run now, why. Read-only. Run one with op_run.',
    inputSchema: obj({
      text: { type: 'string', description: 'Only operators whose id, label or description contains this text.' },
      group: { type: 'string', description: 'Only operators of this group.' },
    }),
  },
  op_run: {
    description:
      'Run one operator (see op_list) with its parameters. `read` operators run at once. `view`, `write` operators need a `say` line (a caption, then the run). ' +
      '`export` and `destructive` operators are refused with consent_required unless the user turned on "Allow destructive operators" on the agent chip. ' +
      'Files cannot be given. The result says ok, a summary and a value, or an error code (unknown_op, bad_params, needs_viewer, no_model, poll_refused, ...).',
    inputSchema: obj(
      {
        id: { type: 'string', description: 'The operator id from op_list, for example select.where.' },
        params: { type: 'object', description: "The operator's parameters (its schema is in op_list). Plain JSON." },
        say: { type: 'string', description: 'One short line shown to the user as a caption before the run. Required unless the operator is read-only.' },
      },
      ['id'],
    ),
  },
};

export const TOOLS: ToolDef[] = (Object.keys(DEFS) as ToolName[]).map((name) => ({
  name,
  description: DEFS[name].description,
  inputSchema: DEFS[name].inputSchema,
  mutating: MUTATING_TOOLS.has(name),
}));

/** The tools/list payload (no internal fields). */
export function toolList(): Array<Pick<ToolDef, 'name' | 'description' | 'inputSchema'>> {
  return TOOLS.map(({ name, description, inputSchema }) => ({ name, description, inputSchema }));
}

const typeOk = (v: unknown, t: string | string[] | undefined): boolean => {
  if (!t || typeof t !== 'string') return true;
  if (t === 'integer') return typeof v === 'number' && Number.isInteger(v);
  if (t === 'array') return Array.isArray(v);
  if (t === 'object') return typeof v === 'object' && v !== null && !Array.isArray(v);
  return typeof v === t;
};

/** A light check of the arguments against the schema (required, top-level types, enums, bounds). Returns a message or null. */
export function checkArgs(def: ToolDef, args: unknown): string | null {
  if (typeof args !== 'object' || args === null || Array.isArray(args)) return 'arguments must be an object';
  const a = args as Record<string, unknown>;
  for (const k of def.inputSchema.required ?? []) {
    if (a[k] === undefined) return `missing required argument "${k}"`;
  }
  for (const [k, v] of Object.entries(a)) {
    const s = def.inputSchema.properties?.[k];
    if (!s) return `unknown argument "${k}"`;
    if (v === undefined) continue;
    if (!typeOk(v, s.type)) return `argument "${k}" must be of type ${s.type}`;
    if (s.enum && !s.enum.includes(v)) return `argument "${k}" must be one of ${s.enum.join(', ')}`;
    if (typeof v === 'number') {
      if (s.minimum !== undefined && v < s.minimum) return `argument "${k}" must be at least ${s.minimum}`;
      if (s.maximum !== undefined && v > s.maximum) return `argument "${k}" must be at most ${s.maximum}`;
    }
  }
  if (def.mutating && (typeof a['say'] !== 'string' || a['say'].trim() === '')) return 'say must be a non-empty string';
  return null;
}
