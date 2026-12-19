// Compiler of the animation script language: the syntax tree to a Score (src/anim/score.ts). Pure: no DOM, no storage, no
// network, no eval. Runs in a few milliseconds, so the editor compiles on every key.
//
// Time. Statements run in order; a statement starts when the one before it has ended. What a statement lasts:
//   fly to, orbit            `over N seconds` (default 2 for fly, 3 for orbit)
//   set                      `over N seconds`, else instant
//   show, hide, isolate      `fading over N seconds`, else instant
//   mode, apply, select      instant
//   caption, label, hover    `for N seconds` (default 3, 3 and 2); the next statement waits for it
//   wait                     N seconds
//   together                 its statements start at the same moment; it lasts as long as the longest
//   repeat                   its body, again and again (`repeat N times`, `while`, `until`, `with i from a to b`)
//   if                       the statements of the branch whose condition is true; nothing when none is
//   a handler call           the statements of the handler, one after the other, from where it is called
// `if`, `repeat while|until`, `repeat with`, `on` handlers and `function`s are decided and unrolled HERE, while the script compiles: a
// condition is evaluated over what is known now (numbers, text, names, the model through `the count of` and `there are`), so the score
// is a fixed timeline with no branching left. Names live in frames: the script's own (global) frame, and one frame for each call of a
// handler or function holding its parameters and the names it `put`s; a name is read from the frame of the call, then from the global frame.
// 4D: `schedule` plays a plan over its time and does not wait (the next statement starts with it); `at date` and `at milestone` put the
// statements after them at that moment of the running schedule (through the plan's time map), whether or not the statements before have
// ended. `explode`, `collapse`, `section box` and `tint` last their `over` / `fading` time (default 2, 2, 1.5, 0).
// Element references stay references (a query, a set name, GlobalIds) for the player to resolve; only `repeat for each element`
// needs the model, through the optional resolver.

import { scoreEnd, SCORE_SCHEMA } from '../score';
import { checkParams } from '../../ops/schema';
import { listParams, taskAllows } from '../../ops/taskRule';
import { checkField, fieldTypeText } from '../../registry/field';
import type { FieldRegistry } from '../../registry/field';
import type { SettingDef } from '../../settings/types';
import { suggestPaths } from '../../settings/suggest';
import type { OpParams, OpSchema } from '../../ops/types';
import type { Cue, Ease, ElementRef, Score } from '../score';
import type { ChunkUnit, Elements, Length, Num, PlaceStep, Program, QueryCol, QuerySub, Span, Stmt, Str, Text, Value } from './ast';
import { ScriptError, didYouMean, editDistance, fixCandidate, nearest, typoFix } from './diagnostics';
import type { TraceResolving } from './diagnostics';
import { attachTrace, internalDiagnostic, splitSource } from './trace';
import type { Severity } from './diagnostics';
import './ext';
import { collections as allCollections, extension, extensions, findCollection, findColumn, findStatement, isAmbiguous, listText, makeError, opAlias, opCheck, statementByKind, template, userExtensions, fmtCount } from './ext/registry';
import type { CollectionDef, CompileCtx, SetDef, ExtData, ScriptExtension, Unavailable } from './ext/types';
import { PENDING, isPending, isUnavailable } from './ext/types';
import { SOFT_WORDS } from './parser';
import { cleanNumber, compareRatings, compilePattern, isPatternFault, matchPattern, readRating, unitOf } from './units';
import type { Pattern } from './units';
import { EXTRA_FUNCTIONS, UNKNOWN, isObj, mkObj, objKindName, paramOfVal, isUnknown, FnError, LIST_FUNCTIONS, LIST_LIMITS, callExtra, callList, checkLimits, depthOf, isContainer, isFromOp, isList, isRec, jsonOfVal, jsonPath, kvGet, kvKeys, kvSet, placeOf, recGet, recKey, resultVal, sameVal, showVal, sortList, todayText, tooLong, typeName as valTypeName, valOf, writeVal } from './values';
import type { ObjKind, VList, VObj, VRec, Val } from './values';
import { typeKey, typeOfKey } from './objects';
import { summarise } from '../../checks/results';
import type { CheckRow, CheckSeverity, CheckSummary } from '../../checks/results';
import type { NodeSource, ObjectSource } from './objects';
import { compile as compileQuery } from '../../query/compile';
import type { QueryTable } from '../../query/compile';
import { columnsOf, parseQuery } from '../../query/parser';
import type { ScriptDiagnostic } from './diagnostics';
import { COLOUR_NAMES, MODE_WORDS, STATEMENT_WORDS, paramDecls, parseScript } from './parser';
import type { ParamDecl } from './parser';
import { getPlan } from '../fourd/plans';
import { mapSpan, secondsAtPlan } from '../fourd/timeline';
import type { FourDPlan } from '../../schedule/types';
import { WALK_SPEED, isClosed, orderIssues, planDistance, walkTime } from '../../issues/walkMath';
import { planRoute } from '../../issues/walkRoute';
import type { IssueRef, IssueSource, RoundOrder } from '../../issues/walkMath';
import { withSubtypes } from '../../model/ifcSubtypes';

/**
 * `class IfcWall` made into a query: `class = 'IfcWall'` or `class IN (...)` takes the IFC subtypes of each name (IfcWallStandardCase...).
 * `present`: the classes of the open model (lower case); only those subtypes are added, so the query stays as short as the model allows.
 */
export function classWithSubtypes(q: string, present?: ReadonlySet<string> | null): string {
  const m = /^\s*class\s*(?:=\s*'((?:[^']|'')*)'|IN\s*\(((?:\s*'(?:[^']|'')*'\s*,?)+)\))\s*$/i.exec(q);
  if (!m) return q;
  const names = (m[1] !== undefined ? [m[1]] : [...m[2]!.matchAll(/'((?:[^']|'')*)'/g)].map((x) => x[1]!)).map((n) => n.replace(/''/g, "'"));
  const given = new Set(names.map((n) => n.toLowerCase()));
  const all = withSubtypes(names).filter((n) => given.has(n.toLowerCase()) || !present || present.has(n.toLowerCase()));
  if (all.length === names.length) return q;
  return `class IN (${all.map((n) => `'${n.replace(/'/g, "''")}'`).join(', ')})`;
}

export interface Limits {
  /** One loop runs at most this many times. */
  maxIterations: number;
  /** Statements run in all (loops count every pass). */
  maxSteps: number;
  maxCues: number;
  /** Seconds. */
  maxDuration: number;
  /** Handlers and functions called inside one another (recursion) at most this deep. */
  maxCallDepth: number;
}

/** A round whose film is longer than this many seconds is fitted to AUTO_FIT_TO (unless `speed up N times` says otherwise). */
export const AUTO_FIT_OVER = 120;
export const AUTO_FIT_TO = 100;

export const LIMITS: Readonly<Limits> = { maxIterations: 500, maxSteps: 20_000, maxCues: 5000, maxDuration: 3600, maxCallDepth: 16 };

/** Default lengths in seconds. */
export const DEFAULT_SECONDS = { fly: 2, orbit: 3, caption: 3, label: 3, hover: 2, explode: 2, collapse: 2, section: 1.5 } as const;

/** The top-bar modes and the built-in preset each applies (mirrors MODES in src/ui/topBar.ts; a test keeps them in step). */
export const MODE_PRESETS: Readonly<Record<string, string>> = {
  solid: 'solid',
  ghost: 'coordination',
  radiograph: 'radiograph',
  glow: 'focus-glow',
  cutaway: 'peel-only',
  seethrough: 'see-through',
};

/** Label fields that need no property set. */
/** The names a `check ... for each n in the nodes` condition may read bare. */
export const NODE_BARE = ['kind', 'name', 'id', 'key', 'path'] as const;
export const LABEL_FIELDS = ['name', 'class', 'storey', 'material', 'globalid', 'type', 'activity', 'percent', 'finish'] as const;

/** Words that cannot be a name (`put`, a handler, a function, a parameter, a loop variable): the statement words except `fade`, and the words below. */
export const RESERVED: ReadonlySet<string> = new Set<string>([...STATEMENT_WORDS.filter((w) => w !== 'fade' && w !== 'check' && w !== 'expect'), 'then', 'and', 'or', 'not', 'there', 'it', 'index', 'over', 'ease', 'margin', 'fading', 'for', 'with', 'about', 'to', 'into', 'times', 'where', 'class', 'everything', 'selection', 'true', 'false', 'on', 'off', 'yes', 'no', 'active', 'completed', 'critical', 'date', 'milestone', 'box', 'storey', 'storeys', 'radial', 'by', 'from', 'around']);

/** A value given to a script parameter from outside (the Script tab, `--param`, a packed page, `window.__xrayScript.compile`). */
export type ParamValue = string | number | boolean;

/** A parameter the script declares, with the value this compile used. */
export interface ParamInfo extends ParamDecl {
  value: string | number | boolean;
}

/** What the compiler needs to know of the operator registry (src/ops) to check a `run` statement; `OpRegistry` fits. */
export interface OpCatalog {
  get(id: string): { effect: string; surfaces: readonly string[]; params: OpSchema } | undefined;
  list(): ReadonlyArray<{ id: string }>;
}

/** The statements a task may run unless the setting `scripts.task.maxSteps` says otherwise. */
export const TASK_MAX_STEPS = 100_000;

/** The compiler limits of a task, for the check before the run and for the run: one loop may run as many passes as the task may run statements. */
export const taskCompileLimits = (maxSteps: number = TASK_MAX_STEPS): Limits => ({ maxIterations: maxSteps, maxSteps: 1e9, maxCues: 1e9, maxCallDepth: 64, maxDuration: 3600 });

export interface CompileOptions {
  /** Tasks: the statements the task may run (the setting `scripts.task.maxSteps`); also the passes one loop may run. Default TASK_MAX_STEPS. */
  taskMaxSteps?: number;
  /** Names the script starts with, in its own frame (the `xray live` session carries the names of one chunk to the next). */
  vars?: ReadonlyMap<string, Val>;
  /** The operators `run` may name (the viewer passes its registry). Absent: the statement compiles unchecked and is checked when it runs. */
  ops?: OpCatalog | null;
  /** Values for the script's `param` lines, by name (case-insensitive). A name the script does not declare gives a warning. */
  params?: Readonly<Record<string, ParamValue>>;
  /** The text of the saved script (library) called `name`, for `use "name"`; null when there is none. Absent: `use` is an error. */
  library?(name: string): string | null;
  /** Names of the scripts `use` may name, for the hint on an unknown name. */
  libraryNames?(): readonly string[];
  /** A fact of an element for `the name of it`, `property "..." of it`: `field` is name, class, storey, type, material, or a property key
   *  such as Pset_WallCommon.FireRating. Null: the element or the value is not there (the script reads empty text). */
  elementField?(globalId: string, field: string): string | number | boolean | null;
  /**
   * Called when `elementField` found no value for a property: is it unknown (the viewer cannot tell whether the element has it: no source file,
   * or the full property index is off, failed or still building) rather than empty? Absent: never unknown.
   */
  propertyUnknown?(globalId: string, field: string): boolean;
  /** The names of the columns and property keys of the open model, for the did-you-mean of an unknown field. Absent: none. */
  fieldNames?(): readonly string[];
  /** Element reference -> GlobalIds, for `repeat for each element`. Null: the reference cannot be resolved now. */
  resolve?(ref: ElementRef): string[] | null;
  /** Names of the stored selection sets: for `repeat for each set` and for checking `set "Name"`. */
  setNames?(): string[] | null;
  /** The objects of the model (storeys, types, files, systems, saved views, the relations of an element): for `storey "Level 2"`, `the host of it`, `the elements of ...`. Absent: those forms say the model is needed (`the storey of it` and `the type of it` still give their text). */
  objects?: ObjectSource | null;
  /** The known settings paths (params paths). Absent: not checked, with a warning. */
  paramPaths?: readonly string[] | null;
  /** The settings registry (src/settings). With it, `set` takes the canonical paths of the settings a film may change, still takes the old params paths (with a warning that names the new path), checks the value and says "did you mean" for an unknown path. Absent: `paramPaths` alone, as before. */
  settings?: FieldRegistry<SettingDef> | null;
  /** The presets by id and name. Absent: not checked. */
  presets?: ReadonlyArray<{ id: string; name: string }> | null;
  /** The saved view names. Absent: not checked. */
  views?: readonly string[] | null;
  /** 4D plans by name, for `schedule` and `at`. Default: the registry of src/anim/fourd/plans.ts. */
  plans?(name: string): FourDPlan | null;
  /** Names of the known plans, for the hint on an unknown name. */
  planNames?(): readonly string[];
  /** The issues, for `repeat for each issue`, `walk to issue` and the other issue statements. Absent: those statements are an error. */
  issues?: IssueSource | null;
  /** The script name, stored in `score.source`. */
  name?: string;
  /** What `prepareScript` computed, by extension namespace (src/anim/script/prepare.ts). Absent for an extension that needs preparing: the compile is a check only (pending). */
  prepared?: Readonly<Record<string, ExtData | Unavailable>>;
  limits?: Partial<Limits>;
}

export interface CompileResult {
  /** The script is a task (`script task`): there is no score; `errors` is the editor's check, and the task runner (task.ts) runs it. */
  task?: true;
  /** Extensions whose data was not prepared: the loops over them did not run and the score is only a check (do not play it). */
  pending?: string[];
  /** The parameters the script declares and the value used for each. */
  params: ParamInfo[];
  /** Null when there is an error. */
  score: Score | null;
  errors: ScriptDiagnostic[];
  program: Program;
}

export type Ctx =
  | { kind: 'element'; gid: string }
  | { kind: 'set'; name: string }
  | { kind: 'issue'; guid: string }
  /** A row of a collection of an extension (or `storeys`): `it` as text is its label, as elements its members. */
  | { kind: 'row'; def: CollectionDef; row: unknown; ids: string[] | null }
  /** A task: the answer of `ask`, `answer` or `confirm`. */
  | { kind: 'value'; v: Val }
  | null;

/** See `Compiler.runLoop`. */
export interface LoopPlan {
  count: number;
  bind(i: number): void;
  finish(): void;
}

/** The running schedule: where its cue starts and how long it is, and the plan, for `at`. */
interface Running {
  t0: number;
  dur: number;
  plan: FourDPlan;
}

/** Plan time (ms, local read as UTC) of an ISO date `YYYY-MM-DD`, with an optional `THH:MM[:SS]` (or a space); null when it is not a real date. */
export function parsePlanDate(text: string): number | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2}))?)?$/.exec(text.trim());
  if (!m) return null;
  const [y, mo, d, h, mi, se] = [m[1], m[2], m[3], m[4] ?? '0', m[5] ?? '0', m[6] ?? '0'].map(Number) as [number, number, number, number, number, number];
  const ms = Date.UTC(y, mo - 1, d, h, mi, se);
  const back = new Date(ms);
  if (back.getUTCFullYear() !== y || back.getUTCMonth() !== mo - 1 || back.getUTCDate() !== d || h > 23 || mi > 59 || se > 59) return null;
  return ms;
}

export class Abort extends Error {}
/** An error that follows from an earlier one (a name whose `put` failed, an extension that is not available): dropped, never shown (R3, R4). */
export class PoisonError extends ScriptError {
  constructor() {
    super('poison', 0, 0, 1);
  }
}
/** `return` in a function or a handler: unwinds to the call. */
export class ReturnSignal {
  constructor(
    readonly value: Val | undefined,
    /** `exit <handler>`: the time reached (a plain `return` keeps the time of the call). */
    readonly t?: number,
  ) {}
}
/** `exit repeat` / `next repeat`: unwinds to the loop, carrying the time reached. */
export class LoopSignal {
  constructor(
    readonly kind: 'exit' | 'next',
    readonly t: number,
  ) {}
}

/** FNV-1a of a text: the default seed of the random generator, so the same script gives the same film. */
export function fnv1a(text: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) {
    h ^= text.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return h >>> 0;
}

export const CHUNK_JOIN: Record<ChunkUnit, string> = { item: ',', word: ' ', line: '\n', char: '' };
export const CHUNK_NAME: Record<ChunkUnit, string> = { item: 'item', word: 'word', line: 'line', char: 'char' };

/** The pieces of a text: items (between commas, trimmed), words (between spaces), lines (between line breaks), chars. */
export function chunksOf(text: string, unit: ChunkUnit): string[] {
  switch (unit) {
    case 'item':
      return text.trim() === '' ? [] : text.split(',').map((x) => x.trim());
    case 'word':
      return text.split(/\s+/).filter(Boolean);
    case 'line':
      return text === '' ? [] : text.split(/\r\n|\r|\n/);
    case 'char':
      return Array.from(text);
  }
}

/** Names the script may read without defining them. A name of the script's own wins. */
export const CONSTANTS = new Map<string, Val>([['pi', Math.PI], ['empty', ''], ['space', ' '], ['tab', '\t'], ['comma', ','], ['quote', '"'], ['newline', '\n']]);
/** The built-in functions (a function of the script with the same name wins). */
export const BUILTIN_FUNCTIONS = ['round', 'trunc', 'floor', 'ceil', 'abs', 'min', 'max', 'sqrt', 'random', 'number', ...(Object.keys(EXTRA_FUNCTIONS) as Array<keyof typeof EXTRA_FUNCTIONS & string>), ...(Object.keys(LIST_FUNCTIONS) as Array<keyof typeof LIST_FUNCTIONS & string>)] as const;
const BUILTIN_LOOKUP: ReadonlyMap<string, string> = new Map(BUILTIN_FUNCTIONS.map((n) => [n.toLowerCase(), n]));

/** A value of the language: a number, text, a yes/no, a list or a record (see values.ts). */
export type { Val };
export type DefStmt = Extract<Stmt, { kind: 'def' }>;

export const typeName = valTypeName;
export const fmtVal = showVal;
const queryLiteral = (v: Val): string => (isUnknown(v) ? "''" : isObj(v) ? `'${v.name.replace(/'/g, "''")}'` : typeof v === 'string' ? `'${v.replace(/'/g, "''")}'` : typeof v === 'boolean' ? (v ? 'TRUE' : 'FALSE') : String(showVal(v)));

export class Compiler {
  readonly cues: Cue[] = [];
  readonly diags: ScriptDiagnostic[] = [];
  protected readonly seen = new Set<string>();
  /** Name frames: [0] is the script's own; each call of a handler or function pushes one (parameters and names it `put`s). */
  protected readonly frames: Array<Map<string, Val>> = [new Map()];
  protected readonly defs = new Map<string, DefStmt>();
  protected readonly called = new Set<string>();
  protected readonly callStack: Array<{ name: string; line: number }> = [];
  protected ctx: Ctx = null;
  protected running: Running | null = null;
  protected steps = 0;
  protected warnedParams = false;
  protected readonly lim: Limits;
  /** State of the seeded random generator (mulberry32): the hash of the script text until `set the random seed`. */
  protected rngState: number;
  /** Library handlers: which library each came from. */
  protected readonly defLib = new Map<DefStmt, { name: string; site: Span }>();
  /** The library (and the call in the script that entered it) of each call in progress; null for the script's own code. */
  protected readonly libStack: Array<{ name: string; at: Span } | null> = [];
  protected readonly libsDone = new Set<string>();
  readonly paramInfos: ParamInfo[] = [];
  /** Names whose definition failed (`put` with an error, a line that did not parse): errors that depend on them are dropped (R3). */
  protected readonly poisoned = new Set<string>();
  /** Handlers whose body has a line that did not parse: not compiled, not reported. */
  protected readonly brokenDefs = new Set<string>();
  /** Causes already reported (R4): an unavailable extension, pending data. */
  protected readonly causes = new Set<string>();
  readonly pendingNs = new Set<string>();
  protected pendingHit = false;
  /** What the statement being compiled is, for `ext.unavailable` ("repeat for each clash"). */
  protected what = '';
  protected site: Span = { line: 1, col: 1, end: 2 };
  /** The kind of the statement being compiled (`site` is its span), for the trace of a diagnostic. */
  protected siteKind = '';
  protected curT = 0;
  protected allIdsCache: string[] | null | undefined;
  protected readonly boundsCache = new Map<string, [number, number, number, number, number, number] | null>();

  constructor(
    protected readonly opts: CompileOptions,
    protected readonly sourceText: string,
  ) {
    this.lim = { ...LIMITS, ...opts.limits };
    this.rngState = fnv1a(sourceText);
    if (opts.vars) for (const [k, v] of opts.vars) this.frames[0]!.set(k, v);
  }

  // ---- diagnostics

  protected report(e: ScriptError, severity: Severity = 'error'): void {
    if (e instanceof PoisonError) return;
    const d = e.toDiagnostic(severity);
    const lib = this.libStack[this.libStack.length - 1];
    if (lib) {
      // a message from inside a library points at the line of the script that called it
      d.message = `In the library "${lib.name}", line ${d.line}: ${d.message}`;
      d.line = lib.at.line;
      d.col = lib.at.col;
      d.end = Math.max(lib.at.end, lib.at.col + 1);
    }
    const key = `${d.severity}|${d.line}|${d.col}|${d.message}`;
    if (this.seen.has(key)) return;
    this.seen.add(key);
    const top = this.callStack[this.callStack.length - 1];
    if (top) {
      d.message += ` (inside \`${top.name}\`, called on line ${top.line})`;
      d.related = [...(d.related ?? []), { line: top.line, col: 1, end: 2, message: `\`${top.name}\` is called here.` }];
    }
    const x = e.extras;
    const prepared = d.code === 'ext.unavailable' || /(^|\.)pending$/.test(d.code ?? '');
    attachTrace(d, this.srcLines(), {
      phase: e.phase ?? (prepared ? 'prepare' : 'compile'),
      ...(this.siteKind ? { stmt: this.siteKind } : {}),
      ...(x.resolving ? { resolving: x.resolving as TraceResolving } : {}),
    });
    this.diags.push(d);
  }
  protected srcLinesCache: string[] | null = null;
  protected srcLines(): string[] {
    return (this.srcLinesCache ??= splitSource(this.sourceText));
  }
  /** Something that is not a `ScriptError` was thrown while compiling a statement: a bug. It becomes an `internal.error` diagnostic and the statement is dropped. */
  bug(e: unknown, at: Span = this.site, stmt: string | undefined = this.siteKind || undefined): void {
    const d = internalDiagnostic(e, at, 'compile', this.srcLines(), stmt);
    const key = `${d.severity}|${d.line}|${d.col}|${d.message}`;
    if (this.seen.has(key)) return;
    this.seen.add(key);
    this.diags.push(d);
  }
  /** An error from a catalogue code (core or extension), at a span. */
  protected codeErr(code: string, at: Span, args: Record<string, string | number> = {}, o: Parameters<typeof makeError>[3] = {}): ScriptError {
    return makeError(code, args, at, o);
  }
  /** A warning or an info from a catalogue code, at the severity of its template. */
  protected codeWarn(code: string, at: Span, args: Record<string, string | number> = {}, o: Parameters<typeof makeError>[3] = {}): void {
    this.report(makeError(code, args, at, o), template(code)?.severity ?? 'warning');
  }
  /** Report a cause once (R4); later uses of it are dropped silently. Returns the error to throw: the real one the first time, a poison after. */
  protected once(cause: string, make: () => ScriptError): ScriptError {
    if (this.causes.has(cause)) return new PoisonError();
    this.causes.add(cause);
    return make();
  }
  protected warn(message: string, at: Span, hint?: string): void {
    this.report(new ScriptError(message, at.line, at.col, at.end, hint), 'warning');
  }
  protected err(message: string, at: Span, hint?: string): ScriptError {
    return new ScriptError(message, at.line, at.col, at.end, hint);
  }

  // ---- numbers and text

  // ---- names

  /** Names each frame declared `global`: they read and write the frame of the script. */
  protected readonly globalSets: Array<Set<string>> = [new Set()];
  protected pushFrame(frame: Map<string, Val>): void {
    this.frames.push(frame);
    this.globalSets.push(new Set());
  }
  protected popFrame(): void {
    this.frames.pop();
    this.globalSets.pop();
  }
  /** The frame a name lives in: the script's, when the running handler said `global` for it. */
  protected frameOf(key: string): Map<string, Val> {
    return this.globalSets[this.globalSets.length - 1]!.has(key) ? this.frames[0]! : this.frames[this.frames.length - 1]!;
  }
  protected lookup(key: string): Val | undefined {
    const top = this.frameOf(key);
    const v = top.get(key);
    if (v !== undefined || top === this.frames[0]) return v;
    return this.frames[0]!.get(key);
  }
  protected assign(key: string, v: Val): void {
    this.frameOf(key).set(key, v);
  }
  /** Put a name back after a loop: the value it had in this frame, or gone. */
  protected restore(key: string, saved: Val | undefined): void {
    const top = this.frameOf(key);
    if (saved === undefined) top.delete(key);
    else top.set(key, saved);
  }
  protected own(key: string): Val | undefined {
    return this.frameOf(key).get(key);
  }
  protected names(): string[] {
    return [...new Set([...this.frames[0]!.keys(), ...this.frames[this.frames.length - 1]!.keys()])];
  }

  // ---- numbers, text and conditions

  /** The value of an expression, worked out now. */
  protected evaluate(n: Num): Val {
    switch (n.k) {
      case 'num':
      case 'str':
      case 'bool':
        return n.v;
      case 'var': {
        const key = n.name.toLowerCase();
        if (key === 'it') {
          if (!this.ctx) throw this.err('`it` has no meaning here.', n, 'Use `it` only inside `repeat for each`, or after `ask`, `answer` or `confirm` in a task.');
          if (this.ctx.kind === 'value') {
            if (this.mode === 'check') this.touchedUnknown = true;
            return this.ctx.v;
          }
          return itText(this.ctx);
        }
        if (key === 'the error' && this.caught.length) return this.caught[this.caught.length - 1]!.rec;
        if (key.startsWith('the ')) {
          this.touchedUnknown = true;
          return this.taskName(key, n);
        }
        if (this.taintedNames.has(key)) this.touchedUnknown = true;
        const v = this.lookup(key) ?? CONSTANTS.get(key) ?? this.simValue(key);
        if (v === undefined) {
          if (this.poisoned.has(key)) throw new PoisonError();
          const dym = didYouMean(n.name, this.names());
          throw this.err(`I do not know the name \`${n.name}\`.`, n, dym || 'Give a name a value first: put 5 into pause.');
        }
        return v;
      }
      case 'neg':
        return -this.num(n.a);
      case 'bin': {
        const a = this.num(n.a);
        const b = this.num(n.b);
        let r: number;
        if (n.op === '+') r = a + b;
        else if (n.op === '-') r = a - b;
        else if (n.op === '*') r = a * b;
        else if (n.op === '^') {
          r = Math.pow(a, b);
          if (Number.isNaN(r)) throw this.err(`${fmt(a)} ^ ${fmt(b)} is not a real number.`, n, 'A negative number can only be raised to a whole power.');
          if (a === 0 && b < 0) throw this.err('This divides by zero (0 to a negative power).', n);
        } else {
          if (b === 0) throw this.err(n.op === '/' ? 'This divides by zero.' : `This divides by zero (\`${n.op}\`).`, n.b);
          r = n.op === '/' ? a / b : n.op === 'div' ? Math.floor(a / b) : a - b * Math.floor(a / b);
        }
        if (!Number.isFinite(r)) throw this.err('This number is too large.', n);
        return r;
      }
      case 'cat':
        return fmtVal(this.evaluate(n.a)) + (n.space ? ' ' : '') + fmtVal(this.evaluate(n.b));
      case 'list': {
        const items = n.items.map((x) => this.evaluate(x));
        this.within(items, n);
        return items;
      }
      case 'record': {
        const rec = new Map<string, Val>();
        for (const f of n.fields) rec.set(f.key, this.evaluate(f.value));
        this.within(rec, n);
        return rec;
      }
      case 'field':
        return this.fieldOf(this.evaluate(n.of), fmtVal(this.evaluate(n.key)), n, true);
      case 'edge':
        return this.edgeOf(n);
      case 'hasField': {
        const base = this.evaluate(n.of);
        const key = fmtVal(this.evaluate(n.key));
        if (isRec(base)) return recGet(base, key) !== undefined;
        if (typeof base === 'string') return kvKeys(base).some((k) => k.toLowerCase() === key.trim().toLowerCase());
        throw this.fnFail(new FnError(`\`has field\` needs a record, and this is ${typeName(base)}.`, 'Make one with {name: "Wall", height: 3}.', 'list.not-a-record', { what: '`has field`', got: typeName(base) }), n.of);
      }
      case 'textTest': {
        const av = this.evaluate(n.a);
        const bv = this.evaluate(n.b);
        const member = this.memberTest(n, av, bv);
        if (member !== undefined) return member;
        const a = fmtVal(av).toLowerCase();
        const b = fmtVal(bv).toLowerCase();
        switch (n.op) {
          case 'contains':
            return a.includes(b);
          case 'in':
            return b.includes(a);
          case 'notin':
            return !b.includes(a);
          case 'begins':
            return a.startsWith(b);
          case 'ends':
            return a.endsWith(b);
        }
        return false;
      }
      case 'prop': {
        if (n.of.k === 'var' && n.of.name === 'the error' && this.caught.length) return this.fieldOf(this.caught[this.caught.length - 1]!.rec, n.fieldNode ? fmtVal(this.evaluate(n.fieldNode)) : n.field, n, true);
        if (n.of.k === 'var' && (n.of.name === 'the result' || n.of.name === 'the error')) return this.resultField(n);
        if (n.of.k === 'var' && n.of.name.toLowerCase() === 'it' && this.ctx?.kind === 'value') return this.valueField(this.ctx.v, n.fieldNode ? fmtVal(this.evaluate(n.fieldNode)) : n.field, n);
        if (n.of.k === 'var' && n.of.name.toLowerCase() === 'it' && this.ctx?.kind === 'issue') {
          const f = n.fieldNode ? fmtVal(this.evaluate(n.fieldNode)) : n.field;
          if (f.trim() === '') throw this.err('The property name is empty.', n, 'Write it like property "Field.Specialty" of it.');
          if (!n.via && f.trim().toLowerCase() === 'elements') return this.objectFact(this.issueObject(this.issueByGuid(this.ctx.guid, n)), n, f);
          return this.issueFact(this.issueByGuid(this.ctx.guid, n), f);
        }
        if (n.of.k === 'var' && n.of.name.toLowerCase() === 'it' && this.ctx?.kind === 'row') {
          const f = n.fieldNode ? fmtVal(this.evaluate(n.fieldNode)) : n.field;
          const row = this.ctx;
          if (!n.via && f.trim().toLowerCase() === 'elements' && row.def.elements && !row.def.fields.some((x) => x.name.toLowerCase() === 'elements')) return this.elementObjs(this.rowIds(row), n);
          return this.rowField(row, f, n);
        }
        const isIt = n.of.k === 'var' && n.of.name.toLowerCase() === 'it';
        const ofv = isIt ? undefined : this.evaluate(n.of);
        if (ofv !== undefined && isRec(ofv)) return this.fieldOf(ofv, n.fieldNode ? fmtVal(this.evaluate(n.fieldNode)) : n.field, n, true);
        const field = n.fieldNode ? fmtVal(this.evaluate(n.fieldNode)) : n.field;
        if (ofv !== undefined && isObj(ofv)) {
          if (field.trim() === '') throw this.err('The property name is empty.', n, 'Write it like property "Pset_WallCommon.FireRating" of it.');
          return this.objectFact(ofv, n, field);
        }
        if (isIt && this.ctx?.kind === 'set') return this.objectFact(mkObj('set', this.ctx.name), n, field);
        const gid = isIt ? this.elementOf(n.of) : this.elementText(ofv!, n.of);
        if (field.trim() === '') throw this.err('The property name is empty.', n, 'Write it like property "Pset_WallCommon.FireRating" of it.');
        if (!n.via) {
          const special = this.elementObjectFact(gid, field.trim().toLowerCase(), n);
          if (special !== undefined) return special;
        }
        return this.fact(gid, field, n.fieldSpan ?? n, !!n.fieldSpan && !n.fieldNode);
      }
      case 'obj':
        return this.nameObject(n);
      case 'nodes':
        return this.allNodes(n);
      case 'elist':
        return this.elementList(n);
      case 'chunk': {
        const base = this.evaluate(n.of);
        if (n.unit === 'item' && isList(base)) return this.listChunk(n, base);
        const text = fmtVal(base);
        const from = this.whole(n.index, `The ${n.unit} number`);
        const pieces = chunksOf(text, n.unit);
        if (n.to) {
          const to = this.whole(n.to, `The last ${n.unit} number`);
          return to < from ? '' : pieces.slice(from - 1, to).join(CHUNK_JOIN[n.unit]);
        }
        return pieces[from - 1] ?? '';
      }
      case 'number': {
        const base = this.evaluate(n.of);
        if (n.unit === 'item' && isContainer(base)) return isList(base) ? base.length : base.size;
        return chunksOf(fmtVal(base), n.unit).length;
      }
      case 'kv': {
        const base = this.evaluate(n.of);
        // the keys and values of an operator result stay lines of text, as they were; keys(r) and values(r) give lists
        if (n.op === 'keys') return isRec(base) && !isFromOp(base) ? [...base.keys()] : kvKeys(fmtVal(base)).join('\n');
        if (n.op === 'values') {
          if (isRec(base) && !isFromOp(base)) return [...base.values()];
          const text = fmtVal(base);
          return kvKeys(text).map((k) => kvGet(text, k)).join('\n');
        }
        const key = fmtVal(this.evaluate(n.key!));
        if (isRec(base)) return this.fieldOf(base, key, n, false);
        return kvGet(fmtVal(base), key);
      }
      case 'sort':
        return this.sortChunks(n);
      case 'cmp':
        return this.compare(n);
      case 'and':
        return this.bool(n.a) && this.bool(n.b);
      case 'or':
        return this.bool(n.a) || this.bool(n.b);
      case 'not':
        return !this.bool(n.a);
      case 'call':
        return this.callFunction(n);
      case 'count':
        return this.count(n.target);
      case 'countRows':
        return this.countRows(n);
      case 'there':
        return (this.count(n.target) > 0) !== n.none;
      case 'isTest':
        return this.isTest(n);
      case 'qty': {
        const def = unitOf(n.unit)!;
        return cleanNumber(this.num(n.a) * def.factor);
      }
      case 'inUnit': {
        const def = unitOf(n.unit)!;
        return cleanNumber(this.num(n.a) / def.factor);
      }
      case 'matches':
        return this.matchesTest(n);
      case 'minutes': {
        const r = readRating(this.evaluate(n.of));
        return r ? cleanNumber(r.minutes) : '';
      }
      case 'checkData':
        return this.checkData(n);
    }
  }

  // ---- check blocks (docs-features/script-checks.md)

  /** How many unknown values (a property the viewer cannot know) have been read: a check compares it before and after a condition. */
  protected unknownReads = 0;
  /** Set while a check's `where` or `expect` line is evaluated; `empty` notes that a missing value met a number there. */
  protected checkCond: { empty: boolean } | null = null;
  /** The checks the script declares (lower case name), found when it starts. */
  protected readonly checkDecls = new Map<string, { name: string; line: number }>();
  /** The checks that have run so far in a task, by lower case name, in the order they ran. */
  protected readonly checkRuns = new Map<string, { name: string; severity: CheckSeverity; line: number; rows: CheckRow[] }>();

  protected checkSummaries(): CheckSummary[] {
    return [...this.checkRuns.values()].map((r) => summarise(r.name, r.severity, r.line, r.rows));
  }

  /** `the checks`, `the results of check "X"`, `failures of check "X"`. */
  protected checkData(n: Extract<Num, { k: 'checkData' }>): Val {
    if (n.what === 'checks') {
      const out = this.checkSummaries().map((c) => new Map<string, Val>([['rule', c.rule], ['severity', c.severity], ['pass', c.pass], ['fail', c.fail], ['warning', c.warning], ['notChecked', c.notChecked], ['error', c.error], ['total', c.total]]) as VRec);
      this.within(out, n);
      return out;
    }
    const written = fmtVal(this.evaluate(n.rule!));
    const key = written.trim().toLowerCase();
    const decl = this.checkDecls.get(key);
    if (!decl) {
      const names = [...this.checkDecls.values()].map((d) => d.name);
      throw this.codeErr('check.unknown', n.rule!, { name: written, list: names.length ? `The checks are ${listText(names.map((x) => `"${x}"`))}.` : 'This script has no `check` block.' }, { suggestions: nearest(written, names) });
    }
    const run = this.checkRuns.get(key);
    if (!run) throw this.codeErr('check.not-run', n.rule!, { name: decl.name });
    // the editor's pass has no results: the block was passed (so the name is fine) and what follows from the list is left to the run
    if (this.mode === 'check') this.touchedUnknown = true;
    if (n.what === 'failures') return this.elementObjs([...new Set(run.rows.filter((r) => r.result === 'fail' || r.result === 'warning').map((r) => r.globalid).filter(Boolean))], n);
    const out = run.rows.map((r) => new Map<string, Val>([['rule', r.rule], ['globalid', r.globalid], ['name', r.name], ['class', r.class], ['result', r.result], ['reason', r.reason], ['line', r.line]]) as VRec);
    this.within(out, n);
    return out;
  }

  /** `class IfcWall` takes its subtypes, but a criteria written out (`where class = 'IfcWall'`) is that class alone, so a rule on it would
   *  skip the model's IfcWallStandardCase walls without a word. A check names each such class of the model that its list leaves out. */
  protected warnMissedSubclasses(target: Elements): void {
    if (target.k !== 'query' || target.subtypes || !this.opts.resolve) return;
    const m = /^\s*class\s*(?:=\s*'((?:[^']|'')*)'|IN\s*\(((?:\s*'(?:[^']|'')*'\s*,?)+)\))\s*$/i.exec(this.queryText(target));
    if (!m) return;
    const names = m[1] !== undefined ? [m[1]] : [...m[2]!.matchAll(/'((?:[^']|'')*)'/g)].map((x) => x[1]!);
    const listed = new Set(names.map((n) => n.replace(/''/g, "'").toLowerCase()));
    for (const name of names.map((n) => n.replace(/''/g, "'"))) {
      for (const suffix of ['StandardCase', 'ElementedCase']) {
        const sub = name + suffix;
        if (/(StandardCase|ElementedCase)$/i.test(name) || listed.has(sub.toLowerCase())) continue;
        const n = this.opts.resolve({ query: `class = '${sub.replace(/'/g, "''")}'` })?.length ?? 0;
        if (n > 0) this.warn(`The model also has ${n} ${sub}, which \`where class\` leaves out.`, target, `Write \`class ${names.join(', ')}\` instead: it takes the subtypes too.`);
      }
    }
  }

  /** The editor's check of a `check` block: the elements, then the lines once, for the first element. Errors that depend on one element's values are left to the run. */
  protected checkBlockCheck(s: Extract<Stmt, { kind: 'check' }>, t: number): number {
    const key = s.word.toLowerCase();
    if (RESERVED.has(key)) throw this.err(`\`${s.word}\` is a word of the language and cannot be a name.`, s.wordSpan, 'Choose another name, like door or wall.');
    const nodeSrc = s.nodes ? this.sourceNodes(s.target) : null;
    const ids = nodeSrc ? [] : this.idsOf(s.target, 'listed');
    if (!nodeSrc) {
      if (ids.length === 0) this.warn('No element matches, so the check has nothing to test.', s.target);
      this.warnMissedSubclasses(s.target);
    }
    if (!s.body.some(hasExpect)) this.codeWarn('check.no-expect', s);
    const savedCtx = this.ctx;
    const savedName = this.own(key);
    const gid = ids[0];
    const firstNode = nodeSrc ? nodeSrc.all()[0] : undefined;
    const bare = nodeSrc ? NODE_BARE.map((b) => [b, this.own(b)] as const) : [];
    if (nodeSrc && firstNode !== undefined) {
      const obj = this.nodeObj(nodeSrc, firstNode);
      this.ctx = { kind: 'value', v: obj };
      this.assign(key, obj);
      this.assignNodeBare(nodeSrc, firstNode);
      if (s.nodes!.where) this.bool(s.nodes!.where);
    } else {
      this.ctx = gid ? { kind: 'element', gid } : { kind: 'value', v: '' };
      this.assign(key, gid ? this.elemObj(gid) : '');
    }
    this.tryDepth++;
    try {
      for (const b of s.body) {
        try {
          this.stmt(b, t);
        } catch (e) {
          if (!(e instanceof ScriptError && this.catchable(e))) throw e;
        }
      }
    } finally {
      this.tryDepth--;
      this.ctx = savedCtx;
      this.restore(key, savedName);
      for (const [b, v] of bare) this.restore(b, v);
    }
    for (const b of s.body) this.taintAssigned(b);
    this.checkRuns.set(s.rule.toLowerCase(), { name: s.rule, severity: s.severity, line: s.line, rows: [] });
    return t;
  }

  /** The editor's check of `where` and `expect`: the condition and the reason are read once. */
  protected checkLine(s: Extract<Stmt, { kind: 'where' | 'expect' }>): void {
    this.bool(s.cond);
    if (s.kind === 'expect' && s.reason) this.text(s.reason);
  }

  /** The patterns read so far, by text: a pattern in a loop is read once. */
  private readonly patterns = new Map<string, Pattern>();

  /** `a matches "D-###"`: the whole text against a simple pattern. A pattern that is not a literal is read here, and a bad one is a run-time error. */
  protected matchesTest(n: Extract<Num, { k: 'matches' }>): boolean {
    const text = fmtVal(this.evaluate(n.a));
    const src = fmtVal(this.evaluate(n.pattern));
    let p = this.patterns.get(src);
    if (!p) {
      const r = compilePattern(src);
      if (isPatternFault(r)) throw makeError('pattern.bad', { pattern: src, why: r.why }, n.pattern);
      p = r;
      if (this.patterns.size < 200) this.patterns.set(src, p);
    }
    return matchPattern(p, text, n.exact);
  }

  /** `a is empty`, `a is a number`, `a is one of x, y`. */
  protected isTest(n: Extract<Num, { k: 'isTest' }>): boolean {
    const readsBefore = this.unknownReads;
    let a = this.evaluate(n.a);
    // `is unknown` handles the unknown value itself: a check that tests it is not left "not checked" by that read
    if (n.test === 'unknown') this.unknownReads = readsBefore;
    let r: boolean;
    if (n.test === 'unknown') {
      r = isUnknown(a);
    } else if (n.test === 'empty') {
      if (typeof a === 'object' && isFromOp(a)) a = showVal(a);
      // an unknown value is not empty: the viewer cannot tell whether the file has a value
      r = !isUnknown(a) && (a === '' || (isList(a) && a.length === 0) || (isRec(a) && a.size === 0));
    } else if (n.test === 'number') {
      if (isObj(a)) a = a.name;
      r = typeof a === 'number' ? Number.isFinite(a) : typeof a === 'string' && a.trim() !== '' && Number.isFinite(Number(a));
    } else {
      let options: readonly Val[] = n.options!.map((o) => this.evaluate(o));
      // one list on the right (`is one of names`) stands for its items
      if (options.length === 1 && isList(options[0]!)) options = options[0] as VList;
      r = options.some((o) => this.compareVals(a, o, '=', n));
    }
    return r !== n.not;
  }

  // ---- errors inside a script (`try`, `catch`, `throw`)

  /** The `catch` parts being run, innermost last: the record `the error` and the name hold, and the error itself for a bare `throw`. */
  protected readonly caught: Array<{ rec: VRec; err: ScriptError }> = [];
  /** How many `try` parts are being run now: an error inside one goes to its `catch` and is not reported. */
  protected tryDepth = 0;

  /** Can a `catch` take this error? Not the limits of the script (statements, loops, time): a script must not keep itself alive. */
  protected catchable(e: unknown): e is ScriptError {
    if (!(e instanceof ScriptError) || e instanceof PoisonError) return false;
    const code = e.toDiagnostic().code ?? '';
    if (code.startsWith('limit.') || code === 'collection.too-many') return false;
    // the editor's check and a film: a misspelt name or operator is a mistake of the script, not something that happens while it runs
    if (this.mode !== 'live' && /^(name|op|syntax|block)\./.test(code) && code !== 'op.refused') return false;
    return true;
  }

  /** The record a `catch` reads: message, code, line, and the operator when one was refused. */
  protected errorRecord(e: ScriptError): VRec {
    const d = e.toDiagnostic();
    const rec = new Map<string, Val>([
      ['message', e.message],
      ['code', d.code ?? 'script.error'],
      ['line', e.line],
    ]);
    if (e.extras.op !== undefined) rec.set('op', e.extras.op);
    return rec;
  }

  /** What the check sees in `the error` and the catch name: the shape, with nothing in it. */
  protected checkRecord(): VRec {
    return new Map<string, Val>([['message', ''], ['code', ''], ['line', 0]]);
  }

  /** The catch part: the name (when given) and `the error` hold the record while it runs. */
  protected enterCatch(s: Extract<Stmt, { kind: 'try' }>, e: ScriptError | null): void {
    this.caught.push({ rec: e ? this.errorRecord(e) : this.checkRecord(), err: e ?? this.err('error', s) });
    if (!s.catchName) return;
    const key = s.catchName.name.toLowerCase();
    this.assign(key, this.caught[this.caught.length - 1]!.rec);
    this.taintedNames.delete(key);
  }

  /** `throw "text"` raises a new error; `throw` alone raises the caught one again. The editor's check only reads the text. */
  protected throwStmt(s: Extract<Stmt, { kind: 'throw' }>): void {
    if (!s.text) {
      const cur = this.caught[this.caught.length - 1];
      if (cur && this.mode !== 'check') throw cur.err;
      return;
    }
    const text = fmtVal(this.evaluate(s.text));
    if (this.mode === 'check') return;
    throw new ScriptError(text, s.line, s.col, s.end, 'The script raised this error itself with `throw`.', { code: 'script.thrown' });
  }

  /** Film: the `try` part is compiled with errors held back; the first one decides, now, that the `catch` part is compiled instead. */
  protected tryFilm(s: Extract<Stmt, { kind: 'try' }>, t: number): number {
    let caught: ScriptError | null = null;
    this.tryDepth++;
    try {
      t = this.seq(s.body, t);
    } catch (e) {
      if (!this.catchable(e)) throw e;
      caught = e;
      t = Math.max(t, this.curT);
    } finally {
      this.tryDepth--;
    }
    if (!caught && this.mode !== 'check') return t;
    this.enterCatch(s, caught);
    try {
      return this.seq(s.handler, t);
    } finally {
      this.caught.pop();
    }
  }

  // ---- lists and records

  /** A built-in of lists refused its arguments: the error, with the stable code the built-in gave. */
  protected fnFail(e: FnError, at: Span): ScriptError {
    const err = this.err(e.message, at, e.hint);
    return e.code ? err.with({ code: e.code }) : err;
  }

  /** A value the script built: over a limit (length, fields, nesting) is an error that names the line. */
  protected within(v: Val, at: Span): void {
    try {
      checkLimits(v);
    } catch (e) {
      if (e instanceof FnError) throw this.fnFail(e, at);
      throw e;
    }
  }

  /** A place in a list: a whole number (a number that reads as one is fine); anything else is an error. */
  protected listIndex(n: Num): number {
    const v = this.evaluate(n);
    const x = typeof v === 'number' ? v : typeof v === 'string' && v.trim() !== '' ? Number(v) : NaN;
    if (!Number.isInteger(x)) {
      const got = typeof v === 'number' ? `the number ${fmt(v)}` : typeof v === 'string' ? `the text "${v}"` : typeName(v);
      throw this.codeErr('list.index-type', n, { got });
    }
    return x;
  }

  /** The `s` for a plural. */
  private items(n: number): string {
    return n === 1 ? 'item' : 'items';
  }

  /** `item 2 of L`, `item -1 of L`, `items 2 to 4 of L`. A place past the end is empty text (and a warning in a film). */
  protected listChunk(n: Extract<Num, { k: 'chunk' }>, l: VList): Val {
    const from = this.listIndex(n.index);
    if (n.to) {
      const to = this.listIndex(n.to);
      const a = from < 0 ? l.length + from : from - 1;
      const b = to < 0 ? l.length + to : to - 1;
      return b < a ? [] : l.slice(Math.max(a, 0), Math.max(b + 1, 0));
    }
    if (from === 0) throw this.codeErr('list.index-range', n.index, { index: 0, count: l.length, items: this.items(l.length) });
    const at = placeOf(from, l.length);
    if (at === null) {
      if (this.mode === 'film') this.codeWarn('list.item-missing', n, { index: from, count: l.length, items: this.items(l.length) });
      return '';
    }
    return l[at]!;
  }

  /** `the first of L`, `the last of L` (of a text: its first or last item). */
  protected edgeOf(n: Extract<Num, { k: 'edge' }>): Val {
    const base = this.evaluate(n.of);
    if (isList(base)) {
      if (base.length === 0) {
        if (this.mode === 'film') this.codeWarn('list.empty', n, { which: n.which });
        return '';
      }
      return n.which === 'first' ? base[0]! : base[base.length - 1]!;
    }
    const pieces = chunksOf(fmtVal(base), 'item');
    return (n.which === 'first' ? pieces[0] : pieces[pieces.length - 1]) ?? '';
  }

  /** A field of a record: its own, else (a dotted name) one inside it. A field it has not is empty text, with a warning in a film. `warn`: this is `the f of R` or `field "f" of R`, not the lenient `value "f" of R`. */
  protected fieldOf(base: Val, key: string, at: Span, warn: boolean): Val {
    if (!isRec(base)) {
      if (typeof base === 'object' && isFromOp(base)) return kvGet(fmtVal(base), key);
      if (isList(base)) throw this.fnFail(new FnError(`\`${key}\` is a field, and this is ${typeName(base)}.`, 'A list has items: item 1 of it. A record has fields: the status of it.', 'list.not-a-record', { what: `The field \`${key}\``, got: typeName(base) }), at);
      return kvGet(fmtVal(base), key);
    }
    // a field of an operator result reads as it always did (its value as lines of text), and is still a real list or record
    if (isFromOp(base)) return resultVal(jsonPath(jsonOfVal(base), key));
    let hit = recGet(base, key);
    if (hit === undefined && key.includes('.')) {
      let cur: Val | undefined = base;
      for (const part of key.split('.')) {
        cur = isRec(cur) ? recGet(cur, part) : isList(cur) ? cur[Number(part) - 1] : undefined;
        if (cur === undefined) break;
      }
      hit = cur;
    }
    if (hit !== undefined) return hit;
    if (warn && this.mode === 'film') {
      const fields = [...base.keys()];
      const near = nearest(key, fields);
      this.codeWarn('list.field-missing', at, { name: key, list: fields.slice(0, 8).join(', ') || '(none)' }, { suggestions: near });
    }
    return '';
  }

  /** `list contains v`, `v is in list`, `v is not in list`: item by item when the list is a list of your own; undefined for the text tests. */
  protected memberTest(n: Extract<Num, { k: 'textTest' }>, a: Val, b: Val): boolean | undefined {
    const own = (v: Val): v is VList | VRec => isContainer(v) && !isFromOp(v);
    const listSide = n.op === 'contains' ? a : n.op === 'in' || n.op === 'notin' ? b : undefined;
    if (listSide === undefined || !own(listSide)) return undefined;
    if (!isList(listSide)) throw this.fnFail(new FnError(`\`${n.op === 'contains' ? 'contains' : 'is in'}\` looks through a list, and this is ${typeName(listSide)}.`, 'A record has fields: ask record has field "name".', 'list.not-a-list', { what: n.op === 'contains' ? '`contains`' : '`is in`', got: typeName(listSide) }), n.op === 'contains' ? n.a : n.b);
    const needle = n.op === 'contains' ? b : a;
    const found = listSide.some((x) => sameVal(x, needle));
    return n.op === 'notin' ? !found : found;
  }

  protected num(n: Num): number {
    if (n.k === 'var' && n.name.toLowerCase() === 'it') throw this.err('`it` is not a number.', n, this.ctx ? 'Use `it` as the elements of a statement, or in text.' : 'Use `it` only inside `repeat for each`.');
    return this.numberOf(this.evaluate(n), n);
  }

  /** The number a value is, or the error that says what it is instead. */
  protected numberOf(v: Val, n: Num): number {
    if (typeof v !== 'number') {
      if (isContainer(v)) throw this.codeErr('list.as-number', n, { what: n.k === 'var' ? `\`${n.name}\`` : 'This', got: typeName(v) });
      throw this.err(n.k === 'var' ? `\`${n.name}\` is ${typeName(v)}, not a number.` : `This is ${typeName(v)}, not a number.`, n, typeof v === 'string' ? 'Join text with &, like "Level " & 2. Arithmetic is for numbers.' : undefined);
    }
    return v;
  }

  /** A condition: a yes/no value. */
  protected bool(n: Num): boolean {
    const v = this.evaluate(n);
    if (typeof v !== 'boolean') throw this.err(`This is ${typeName(v)}, not a yes/no condition.`, n, 'Compare it: n > 0, or name = "Level 1".');
    return v;
  }

  protected compare(n: Extract<Num, { k: 'cmp' }>): boolean {
    return this.compareVals(this.evaluate(n.a), this.evaluate(n.b), n.op, n);
  }

  protected compareVals(a: Val, b: Val, op: Extract<Num, { k: 'cmp' }>['op'], n: Span): boolean {
    const eq = op === '=' || op === '<>';
    let r: number; // the sign of a - b
    // an unknown value compares as the empty text it reads as
    if (isUnknown(a)) a = '';
    if (isUnknown(b)) b = '';
    // two objects are the same when they are of one kind and have one key; an object and anything else compare as the text of the object
    if (isObj(a) && isObj(b) && eq) return (op === '=') === (a.obj === b.obj && a.key === b.key);
    // an element is also equal to its GlobalId as text
    if (eq && isObj(a) && a.obj === 'element' && typeof b === 'string' && b.toLowerCase() === a.key.toLowerCase()) return op === '=';
    if (eq && isObj(b) && b.obj === 'element' && typeof a === 'string' && a.toLowerCase() === b.key.toLowerCase()) return op === '=';
    if (isObj(a)) a = a.name;
    if (isObj(b)) b = b.name;
    // an operator result compares as the text it always was; a list or record of your own, with = and <> only
    if (typeof a === 'object' && isFromOp(a)) a = showVal(a);
    if (typeof b === 'object' && isFromOp(b)) b = showVal(b);
    if (isContainer(a) || isContainer(b)) {
      if (!eq) throw this.err(`${typeName(isContainer(a) ? a : b)[0]!.toUpperCase()}${typeName(isContainer(a) ? a : b).slice(1)} can only be compared with = and <>.`, n, 'Compare one item of it: item 1 of list > 3.');
      r = sameVal(a, b) ? 0 : 1;
    } else if (typeof a === 'boolean' || typeof b === 'boolean') {
      if (typeof a !== typeof b) throw this.err(`A yes/no value cannot be compared with ${typeName(typeof a === 'boolean' ? b : a)}.`, n);
      if (!eq) throw this.err('A yes/no value can only be compared with = and <>.', n);
      r = a === b ? 0 : 1;
    } else if ((typeof a === 'string' || typeof a === 'number') && (typeof b === 'string' || typeof b === 'number') && compareRatings(a, b, op) !== undefined) {
      // two fire ratings ("EI 60", "1 h", 90): by minutes, and for an order the left one must have the letters of the right (units.ts)
      return compareRatings(a, b, op)!;
    } else if (typeof a === 'number' && typeof b === 'number') {
      r = Math.abs(a - b) < 1e-9 ? 0 : a < b ? -1 : 1;
    } else if (typeof a === 'string' && typeof b === 'string') {
      r = a.toLowerCase() === b.toLowerCase() ? 0 : a.localeCompare(b, 'en', { numeric: true, sensitivity: 'base' }) || (eq ? 1 : 0);
    } else {
      // a number against text: fine when the text reads as a number
      const asNum = (v: Val): number => (typeof v === 'number' ? v : typeof v === 'string' && v.trim() !== '' ? Number(v) : NaN);
      const x = asNum(a);
      const y = asNum(b);
      // in a check's `where` or `expect`, a missing value against a number is simply not met: the element lacks what the rule asks for
      if (this.checkCond && ((typeof a === 'string' && a.trim() === '' && typeof b === 'number') || (typeof b === 'string' && b.trim() === '' && typeof a === 'number'))) {
        this.checkCond.empty = true;
        return op === '<>';
      }
      if (Number.isNaN(x) || Number.isNaN(y)) throw this.err(`${typeName(a)[0]!.toUpperCase()}${typeName(a).slice(1)} cannot be compared with ${typeName(b)}.`, n, 'Compare numbers with numbers and text with text.');
      r = Math.abs(x - y) < 1e-9 ? 0 : x < y ? -1 : 1;
    }
    switch (op) {
      case '=':
        return r === 0;
      case '<>':
        return r !== 0;
      case '<':
        return r < 0;
      case '>':
        return r > 0;
      case '<=':
        return r <= 0;
      case '>=':
        return r >= 0;
    }
  }

  /** `the count of clashes`: the rows of a collection (the loop would visit this many before `where` and the cap). */
  protected countRows(n: Extract<Num, { k: 'countRows' }>): number {
    const found = findCollection(n.collection);
    if (!found) throw this.err(`I do not know the collection \`${n.collection}\`.`, n);
    const def = found.hit.def;
    if (def.item === 'issue') {
      return this.needIssues(n).list().length;
    }
    return this.guardPending(found.hit.ext.ns, def.plural, () => {
      const r = def.rows(this.facade());
      if (isPending(r)) {
        this.pendingHit = true;
        return 0;
      }
      return r.length;
    });
  }

  /** How many elements match: needs the model, as `repeat for each element` does. */
  protected count(target: Elements): number {
    // `the count of the fillers of it`: the items of a list of objects (one object: its elements)
    if (target.k === 'value') {
      const v = this.evaluate(target.value);
      if (isList(v)) return v.length;
    }
    return this.idsOf(target, 'counted').length;
  }

  /** The GlobalIds of elements, in the model as it is now. */
  protected idsOf(target: Elements, what: 'counted' | 'listed'): string[] {
    if (target.k === 'schedule') throw this.err(`The elements of a running schedule are known only while it plays, so they cannot be ${what} here.`, target, 'Use elements of the model: where ..., class ..., set "...".');
    if (target.k === 'except') {
      const all = this.allIdsOrThrow(target, what);
      const out = new Set(this.idsOf(target.of, what));
      return all.filter((g) => !out.has(g));
    }
    if (target.k === 'ext') return this.extIds(target, what);
    if (target.k === 'narrow') return this.narrowIds(target, what);
    if (target.k === 'value') return this.elementsOfVal(this.evaluate(target.value), target);
    const ids = this.opts.resolve?.(this.ref(target));
    if (!ids) throw this.err(`${what === 'counted' ? 'Counting' : 'Listing'} elements needs the model, and none is loaded.`, target, 'Open a model, then run the script again.');
    return ids;
  }

  protected allIdsOrThrow(at: Span, what: 'counted' | 'listed'): string[] {
    const all = this.allIds();
    if (!all) throw this.err(`${what === 'counted' ? 'Counting' : 'Listing'} elements needs the model, and none is loaded.`, at, 'Open a model, then run the script again.');
    return all;
  }

  protected allIds(): string[] | null {
    if (this.allIdsCache === undefined) this.allIdsCache = this.opts.resolve?.({ all: true }) ?? null;
    return this.allIdsCache;
  }

  /** The elements of a set word of an extension, at compile time. */
  protected extIds(e: Extract<Elements, { k: 'ext' }>, what: 'counted' | 'listed'): string[] {
    const hit = this.extSet(e);
    const how = hit.def.how;
    if ('live' in how) throw this.err(`\`${e.set}\` is known only while the schedule plays, so it cannot be ${what} here.`, e, 'Name a date to count it, or use elements of the model.');
    if ('column' in how) {
      const ids = this.opts.resolve?.({ query: how.column });
      if (!ids) throw this.err(`${what === 'counted' ? 'Counting' : 'Listing'} elements needs the model, and none is loaded.`, e, 'Open a model, then run the script again.');
      return ids;
    }
    return this.guardPending(hit.ext.ns, e.set, () => how.resolve(e.node, this.facade()));
  }

  protected extSet(e: Extract<Elements, { k: 'ext' }>): { ext: ScriptExtension; def: SetDef } {
    const ext = extension(e.ext);
    const def = ext?.sets?.find((s) => s.words.join(' ') === e.set);
    if (!ext || !def) throw this.err(`I do not know \`${e.set}\`.`, e);
    return { ext, def };
  }

  /** Run something that reads prepared data: when it is pending, say so once, and drop the statement without an error. */
  protected guardPending<T>(ns: string, what: string, f: () => T): T {
    this.pendingHit = false;
    let r: T;
    try {
      r = f();
    } catch (e) {
      if (this.pendingHit) {
        this.pendingHit = false;
        this.pendingInfo(ns, what);
        throw new PoisonError();
      }
      throw e;
    }
    if (this.pendingHit) {
      this.pendingHit = false;
      this.pendingInfo(ns, what);
      throw new PoisonError();
    }
    return r;
  }

  protected pendingInfo(ns: string, what: string): void {
    this.pendingNs.add(ns);
    if (this.causes.has(`pending:${ns}`)) return;
    this.causes.add(`pending:${ns}`);
    const own = extension(ns)?.diagnostics[`${ns}.pending`] ? `${ns}.pending` : 'ext.pending';
    this.codeWarn(own, this.site, { what });
  }

  /** `narrow`: the base (everything when there is none) cut by each relation in turn. */
  protected narrowIds(e: Extract<Elements, { k: 'narrow' }>, what: 'counted' | 'listed'): string[] {
    let ids = e.base ? this.idsOf(e.base, what) : this.allIdsOrThrow(e, what);
    for (const r of e.relations) {
      const ext = extension(r.ext);
      const def = ext?.relations?.find((x) => x.words.join(' ') === r.rel);
      if (!ext || !def) throw this.err(`I do not know the relation \`${r.rel}\`.`, r);
      const res = this.guardPending(ext.ns, r.rel, () => def.resolve(r.node, this.facade()));
      ids = typeof res === 'function' ? ids.filter(res) : ids.filter((g) => res.has(g));
    }
    return ids;
  }

  /** The GlobalId of the element an expression names: `it`, or text holding a GlobalId. */
  protected elementOf(n: Num): string {
    if (n.k === 'var' && n.name.toLowerCase() === 'it') {
      if (!this.ctx) throw this.err('`it` has no meaning here.', n, 'Use `it` inside `repeat for each element`, or give a GlobalId in text.');
      if (this.ctx.kind === 'set') throw this.err('`it` is a selection set here, not an element.', n, 'Loop over elements (`repeat for each element in set "Name"`) to read their names and properties.');
      if (this.ctx.kind === 'issue') throw this.err('`it` is an issue here, not an element.', n, 'Read its facts with `the title of it`, `the type of it`, `the status of it`; act on it with `walk to issue it`.');
      if (this.ctx.kind === 'row') throw this.err(`\`it\` is ${article(this.ctx.def.item)} ${this.ctx.def.item} here, not an element.`, n, `Read its fields with \`the <field> of it\`.`);
      if (this.ctx.kind === 'value') return isObj(this.ctx.v) ? this.elementText(this.ctx.v, n) : fmtVal(this.ctx.v);
      return this.ctx.gid;
    }
    return this.elementText(this.evaluate(n), n);
  }
  protected elementText(v: Val, n: Num): string {
    if (isObj(v)) {
      if (v.obj !== 'element') throw this.err(`This is ${typeName(v)}, not an element.`, n, 'Give `it`, `element "GlobalId"` or an element from `the host of it`.');
      return v.key;
    }
    const t = typeof v === 'object' && isFromOp(v) ? showVal(v) : v;
    if (typeof t !== 'string') throw this.err(`This is ${typeName(v)}, not an element.`, n, 'Give `it` or the GlobalId of an element as text.');
    return t;
  }

  // ---- objects (docs-features/animation-script.md, "Objects and relations")

  /** The facts of each kind of object, for the message of a fact it does not have. */
  protected static readonly OBJECT_FACTS: Readonly<Record<ObjKind, readonly string[]>> = {
    element: ['name', 'class', 'globalid', 'material', 'storey', 'type', 'file', 'height', 'width', 'depth', 'volume', 'host', 'fillers', 'openings', 'parent', 'parts', 'connected', 'systems', 'elements', 'node'],
    storey: ['name', 'elevation', 'elements'],
    type: ['name', 'class', 'elements'],
    set: ['name', 'elements'],
    system: ['name', 'elements'],
    view: ['name', 'elements'],
    issue: ['title', 'name', 'status', 'priority', 'number', 'type', 'level', 'elements'],
    file: ['name', 'schema', 'elements'],
    model: ['name', 'elements'],
    node: ['name', 'kind', 'id', 'key', 'path', 'file', 'parent', 'children', 'elements'],
  };
  /** The words of an element that are objects, relations or sizes, not columns: `the storey of it`, `the host of it`. */
  protected static readonly ELEMENT_OBJECT_FACTS: ReadonlySet<string> = new Set(['storey', 'type', 'file', 'height', 'width', 'depth', 'host', 'fillers', 'openings', 'parent', 'parts', 'connected', 'systems', 'elements', 'node']);

  protected needObjects(at: Span, what: string): ObjectSource {
    const o = this.opts.objects;
    if (!o) throw this.codeErr('object.needs-model', at, { what });
    return o;
  }

  protected readonly elemNames = new Map<string, string>();
  /** An element as an object: its GlobalId as key, its name (the GlobalId when it has none) as text. */
  protected elemObj(gid: string): VObj {
    let name = this.elemNames.get(gid);
    if (name === undefined) {
      const v = this.opts.elementField?.(gid, 'name');
      name = typeof v === 'string' && v.trim() !== '' ? v.trim() : gid;
      this.elemNames.set(gid, name);
    }
    return mkObj('element', gid, name);
  }
  /** The elements `gids` as a list of element objects (at most the limit of a list). */
  protected elementObjs(gids: readonly string[], at: Span): VList {
    const out = gids.map((g) => this.elemObj(g));
    this.within(out, at);
    return out;
  }
  protected rowIds(c: Extract<NonNullable<Ctx>, { kind: 'row' }>): string[] {
    return c.ids ?? (c.ids = c.def.elements!(c.row, this.facade()));
  }
  protected issueObject(r: IssueRef): VObj {
    return mkObj('issue', r.guid, r.title);
  }

  /** A canonical name out of `names` for a written one (exactly, else without regard to case); undefined when none fits. */
  private known(names: readonly string[], written: string): string | undefined {
    return names.find((x) => x === written) ?? names.find((x) => x.toLowerCase() === written.trim().toLowerCase());
  }
  private unknownObject(kind: ObjKind, written: string, names: readonly string[] | null, at: Span): ScriptError {
    const named = kind !== 'element' && kind !== 'issue';
    const near = names ? nearest(written, [...names]) : [];
    const list = names && names.length > 0 ? `The ${kind === 'storey' ? 'storeys' : `${kind}s`} are ${names.slice(0, 6).map((n) => `"${n}"`).join(', ')}${names.length > 6 ? ', ...' : ''}.` : names ? `This model has no ${kind}s.` : '';
    return this.codeErr('object.unknown', at, { kind, name: named ? `named "${written}"` : written, list }, { suggestions: near });
  }

  /** `element "GlobalId"`, `storey "Level 2"`, `set "Fire doors"`, `system "Heating"`, `view "Entrance"`, `issue 12`, `file "a.ifc"`, `the model`. */
  protected nameObject(n: Extract<Num, { k: 'obj' }>): VObj {
    if (n.kind === 'model') return mkObj('model', '', this.needObjects(n, 'The model').modelName());
    const v = this.evaluate(n.of!);
    if (isObj(v) && v.obj === n.kind) return v;
    const written = isObj(v) ? v.name : typeof v === 'number' ? fmt(v) : fmtVal(v).trim();
    switch (n.kind) {
      case 'element': {
        const objs = this.needObjects(n, 'An element');
        if (!objs.hasElement(written)) throw this.unknownObject('element', `with the GlobalId "${written}"`, null, n);
        return this.elemObj(written);
      }
      case 'storey': {
        const names = this.needObjects(n, 'A storey').storeys().map((x) => x.name);
        const hit = this.known(names, written);
        if (hit === undefined) throw this.unknownObject('storey', written, names, n);
        return mkObj('storey', hit);
      }
      case 'set': {
        const names = this.opts.setNames?.();
        if (!names) throw this.codeErr('object.needs-model', n, { what: 'A set' });
        const hit = this.known(names, written);
        if (hit === undefined) throw this.unknownObject('set', written, names, n);
        return mkObj('set', hit);
      }
      case 'system': {
        const names = this.needObjects(n, 'A system').systems();
        const hit = this.known(names, written);
        if (hit === undefined) throw this.unknownObject('system', written, names, n);
        return mkObj('system', hit);
      }
      case 'view': {
        const names = this.opts.views;
        if (!names) return mkObj('view', written);
        const hit = this.known(names, written);
        if (hit === undefined) throw this.unknownObject('view', written, names, n);
        return mkObj('view', hit);
      }
      case 'file': {
        const names = this.needObjects(n, 'A file').files().map((x) => x.name);
        const hit = this.known(names, written);
        if (hit === undefined) throw this.unknownObject('file', written, names, n);
        return mkObj('file', hit);
      }
      case 'node':
        return this.findNode(n, written);
      case 'issue': {
        const idx = this.issueIndex(n);
        const num = typeof v === 'number' ? v : /^#?\d+$/.test(written) ? Number(written.replace('#', '')) : NaN;
        const r = Number.isNaN(num) ? idx.byGuid.get(written) : idx.byNumber.get(num);
        if (!r) throw this.unknownObject('issue', Number.isNaN(num) ? `with the guid "${written}"` : `with the pin number ${fmt(num)}`, null, n);
        return this.issueObject(r);
      }
    }
    throw this.err(`I do not know how to find a ${n.kind}.`, n);
  }

  // ---- nodes of the source tree (docs-features/source-tree.md)

  /** Bare names a check over nodes can read: the facts of the node under test. */
  protected assignNodeBare(src: NodeSource, ref: number): void {
    this.assign('kind', src.kind(ref));
    this.assign('name', src.name(ref));
    this.assign('id', src.id(ref));
    this.assign('key', src.key(ref) ?? '');
    this.assign('path', src.path(ref));
  }

  protected sourceNodes(at: Span): NodeSource {
    const src = this.opts.objects?.nodes();
    if (!src || src.all().length === 0) throw this.err('This needs the source tree: drop its .tree.json on the viewer.', at, 'The nodes come from the file an export of Revit or Navisworks makes. Until it is loaded there are no nodes.');
    return src;
  }
  /** A node as an object: its ref as key, its path as text. */
  protected nodeObj(src: NodeSource, ref: number): VObj {
    return mkObj('node', String(ref), src.path(ref));
  }
  protected allNodes(at: Span): VList {
    const src = this.sourceNodes(at);
    const out = src.all().map((r) => this.nodeObj(src, r));
    this.within(out, at);
    return out;
  }
  /** `node "Clinic.rvt/Level 1"`, `node "Doors"`, `node key "367888"`. */
  protected findNode(n: Extract<Num, { k: 'obj' }>, written: string): VObj {
    const src = this.sourceNodes(n);
    if (n.by === 'key') {
      const hit = src.byKey(written);
      if (hit.length === 0) throw this.codeErr('object.unknown', n, { kind: 'node', name: `with the key "${written}"`, list: '' });
      return this.nodeObj(src, hit[0]!);
    }
    let hit = src.byPath(written);
    if (hit.length === 0) hit = src.byName(written);
    if (hit.length === 0) {
      const near = nearest(written, src.all().slice(0, 5000).map((r) => src.path(r)));
      throw this.codeErr('object.unknown', n, { kind: 'node', name: `with the path or name "${written}"`, list: 'A path has the names from the file down, joined by /.' }, { suggestions: near });
    }
    if (hit.length > 1) {
      const paths = hit.slice(0, 5).map((r) => `"${src.path(r)}"`).join(', ');
      throw this.err(`${hit.length} nodes are called "${written}".`, n, `Give the path of one: ${paths}${hit.length > 5 ? ', ...' : ''}.`);
    }
    return this.nodeObj(src, hit[0]!);
  }
  /** `the name of n`, `the children of n`, `property "Fire Rating" of n`. */
  protected nodeFact(o: VObj, n: Extract<Num, { k: 'prop' }>, field: string, f: string, bad: () => ScriptError): Val {
    const src = this.sourceNodes(n);
    const ref = Number(o.key);
    if (n.via) {
      const v = src.prop(ref, field.trim());
      return v === null ? '' : v;
    }
    switch (f) {
      case 'name':
        return src.name(ref);
      case 'kind':
        return src.kind(ref);
      case 'id':
        return src.id(ref);
      case 'key':
        return src.key(ref) ?? '';
      case 'path':
        return src.path(ref);
      case 'file': {
        const p = src.path(ref);
        const i = p.indexOf('/');
        return i < 0 ? p : p.slice(0, i);
      }
      case 'parent': {
        const p = src.parent(ref);
        return p < 0 ? '' : this.nodeObj(src, p);
      }
      case 'children': {
        const out = src.children(ref).map((r) => this.nodeObj(src, r));
        this.within(out, n);
        return out;
      }
      case 'elements':
        return this.elementObjs(src.elements(ref), n);
    }
    // a prop of the node by its own name, as for an element's property
    const v = src.prop(ref, field.trim());
    if (v !== null) return v;
    throw bad();
  }

  /** The first of a one-valued relation as an object, or empty text. */
  private firstOf(gids: readonly string[]): Val {
    return gids.length === 0 ? '' : this.elemObj(gids[0]!);
  }
  private bound(gid: string, col: string): number | undefined {
    const v = this.opts.elementField?.(gid, col);
    return typeof v === 'number' ? v : undefined;
  }

  /**
   * `the <word> of` an element, when the word is one of the objects, relations and sizes of the language (not a column or a property):
   * the storey, type or file as an object, the host and parent (one object or empty), the fillers, parts, connected and systems (lists),
   * the number of openings, the height, width and depth of its bounds. Undefined for any other word.
   */
  protected elementObjectFact(gid: string, f: string, n: Span): Val | undefined {
    if (!Compiler.ELEMENT_OBJECT_FACTS.has(f)) return undefined;
    switch (f) {
      case 'storey': {
        const t = fmtVal(this.fact(gid, 'storey', n));
        return t === '' ? '' : mkObj('storey', t);
      }
      case 'type': {
        const t = fmtVal(this.fact(gid, 'type', n));
        if (t === '') return '';
        const cls = fmtVal(this.fact(gid, 'class', n));
        return mkObj('type', typeKey({ cls, name: t }), t);
      }
      case 'file': {
        if (!this.opts.objects) return undefined;
        const name = this.opts.objects.fileOf(gid);
        return name === null ? '' : mkObj('file', name);
      }
      case 'height':
      case 'width':
      case 'depth': {
        if (!this.opts.elementField) throw this.err('Reading element properties needs the model, and none is loaded.', n, 'Open a model, then run the script again.');
        const x = this.bound(gid, 'sizeX');
        const y = this.bound(gid, 'sizeY');
        const z = this.bound(gid, 'sizeZ');
        if (x === undefined || y === undefined || z === undefined) return '';
        return cleanNumber(f === 'height' ? y : f === 'width' ? Math.max(x, z) : Math.min(x, z));
      }
      case 'host':
      case 'parent':
        return this.firstOf(this.needObjects(n, `The ${f} of an element`).related(gid, f));
      case 'fillers':
      case 'parts':
      case 'connected':
        return this.elementObjs(this.needObjects(n, `The ${f} of an element`).related(gid, f), n);
      case 'node': {
        const src = this.sourceNodes(n);
        const ref = src.nodeOf(gid);
        return ref < 0 ? '' : this.nodeObj(src, ref);
      }
      case 'systems':
        return this.needObjects(n, 'The systems of an element').systemsOf(gid).map((x) => mkObj('system', x));
      case 'openings':
        return this.needObjects(n, 'The openings of an element').openings(gid);
      case 'elements':
        return [this.elemObj(gid)];
    }
    return undefined;
  }

  /** `the <fact> of <object>` for an object that is a value: the facts of its kind, `property "X"` for an element, a type or an issue. */
  protected objectFact(o: VObj, n: Extract<Num, { k: 'prop' }>, field: string): Val {
    const f = field.trim().toLowerCase();
    const bad = (): ScriptError => {
      const facts = Compiler.OBJECT_FACTS[o.obj];
      const near = nearest(f, [...facts]);
      const a = objKindName(o.obj);
      return this.codeErr('object.no-fact', n.fieldSpan ?? n, { a: a[0]!.toUpperCase() + a.slice(1), name: field.trim(), facts: listText([...facts]) }, { suggestions: near });
    };
    if (n.via && o.obj !== 'element' && o.obj !== 'type' && o.obj !== 'issue' && o.obj !== 'node') throw this.codeErr('object.no-property', n.fieldSpan ?? n, { a: objKindName(o.obj)[0]!.toUpperCase() + objKindName(o.obj).slice(1) });
    switch (o.obj) {
      case 'element': {
        if (!n.via) {
          const special = this.elementObjectFact(o.key, f, n);
          if (special !== undefined) return special;
        }
        return this.fact(o.key, field, n.fieldSpan ?? n, !!n.fieldSpan && !n.fieldNode);
      }
      case 'storey': {
        if (f === 'name') return o.name;
        if (f === 'elevation') return this.needObjects(n, 'The elevation of a storey').storeys().find((x) => x.name === o.key)?.elevation ?? '';
        if (f === 'elements') return this.elementObjs(this.elementsOfObj(o, n), n);
        throw bad();
      }
      case 'type': {
        const t = typeOfKey(o.key);
        if (!n.via && f === 'name') return o.name;
        if (!n.via && f === 'class') return t.cls;
        if (!n.via && f === 'elements') return this.elementObjs(this.elementsOfObj(o, n), n);
        const objs = this.opts.objects;
        // the sets of the type object come from the full property index; without one the value is unknown
        const v = objs ? objs.typeProperty(t, field.trim()) : UNKNOWN;
        if (isUnknown(v)) this.unknownReads++;
        return v === null ? '' : v;
      }
      case 'issue': {
        if (!n.via && f === 'elements') return this.elementObjs(this.elementsOfObj(o, n), n);
        return this.issueFact(this.issueByGuid(o.key, n), field);
      }
      case 'node':
        return this.nodeFact(o, n, field, f, bad);
      default: {
        if (f === 'name') return o.name;
        if (o.obj === 'file' && f === 'schema') return this.needObjects(n, 'The schema of a file').files().find((x) => x.name === o.key)?.schema ?? '';
        if (f === 'elements') return this.elementObjs(this.elementsOfObj(o, n), n);
        throw bad();
      }
    }
  }

  /** The GlobalIds of the elements of an object: itself for an element, the members of a storey, type, set, system, view, file, issue or the whole model. */
  protected elementsOfObj(o: VObj, at: Span): string[] {
    switch (o.obj) {
      case 'element':
        return [o.key];
      case 'set': {
        const ids = this.opts.resolve?.({ set: o.key });
        if (!ids) throw this.codeErr('object.needs-model', at, { what: 'The elements of a set' });
        return ids;
      }
      case 'issue': {
        const src = this.needIssues(at);
        if (!src.elements) throw this.codeErr('object.not-available', at, { what: 'The elements of an issue', hint: 'The issue source of this build does not give them.' });
        return src.elements(o.key);
      }
      case 'node': {
        const src = this.sourceNodes(at);
        return src.elements(Number(o.key));
      }
      default: {
        const ids = this.needObjects(at, `The elements of ${objKindName(o.obj as Exclude<ObjKind, 'node'>)}`).elements(o.obj as Exclude<ObjKind, 'node' | 'element' | 'set' | 'issue'>, o.obj === 'type' ? o.key : o.obj === 'model' ? '' : o.key);
        if (ids === null) throw this.codeErr('object.not-available', at, { what: `The elements of the ${o.obj} "${o.name}"`, hint: 'The viewer cannot tell what a saved view shows here.' });
        return ids;
      }
    }
  }

  /** The GlobalIds an element position takes from a value: an element, a list of them, or any object (its elements); a list of objects gives the elements of each, once. Empty text is none. */
  protected elementsOfVal(v: Val, at: Span): string[] {
    if (isUnknown(v) || v === '') return [];
    if (isObj(v)) return this.elementsOfObj(v, at);
    if (isList(v)) {
      const seen = new Set<string>();
      const out: string[] = [];
      for (const x of v) {
        for (const g of this.elementsOfVal(x, at)) {
          if (!seen.has(g)) {
            seen.add(g);
            out.push(g);
          }
        }
      }
      return out;
    }
    if (typeof v === 'string') return this.opts.resolve?.({ globalIds: [v] }) ?? [v];
    throw this.codeErr('object.not-elements', at, { got: typeName(v) });
  }

  /** One fact of an element as a value; empty text when the element or the fact is missing. */
  protected fact(gid: string, field: string, at: Span, exact = false): Val {
    const f = field.trim();
    const lower = f.toLowerCase();
    const builtin = ['name', 'class', 'storey', 'type', 'globalid', 'material'].includes(lower);
    if (lower === 'globalid') return gid;
    if (!this.opts.elementField) throw this.err('Reading element properties needs the model, and none is loaded.', at, 'Open a model, then run the script again.');
    const v = this.opts.elementField(gid, builtin ? lower : f);
    if (v === null && f.includes('.')) this.checkNamespaceTypos({ query: f }, at, exact);
    // no value and the viewer cannot know whether the file has one (no source file, or the full property index is not there): unknown, not empty
    if (v === null && !builtin && this.opts.propertyUnknown?.(gid, f)) {
      this.unknownReads++;
      return UNKNOWN;
    }
    return v ?? '';
  }

  /** `the names of <elements>`: the values, comma-separated, at most as many as a loop may run. */
  protected elementList(n: Extract<Num, { k: 'elist' }>): string {
    const ids = this.idsOf(n.target, 'listed');
    const out: string[] = [];
    for (const gid of ids) {
      if (out.length >= this.lim.maxIterations) {
        this.warn(`The list is cut at ${this.lim.maxIterations} values (the loop limit); ${ids.length} elements match.`, n, 'Narrow the elements with `where`.');
        break;
      }
      const v = fmtVal(this.fact(gid, n.field, n));
      if (v !== '') out.push(v);
    }
    return out.join(',');
  }

  /** A whole number of 1 or more, for a chunk number. */
  protected whole(n: Num, what: string): number {
    const v = this.num(n);
    if (!Number.isInteger(v) || v < 1) throw this.err(`${what} must be a whole number of 1 or more (it is ${fmt(v)}).`, n, 'Counting starts at 1: item 1 of list is the first.');
    return v;
  }

  protected sortChunks(n: Extract<Num, { k: 'sort' }>): Val {
    const base = this.evaluate(n.of);
    if (isList(base)) {
      const by = n.by ? fmtVal(this.evaluate(n.by)) : undefined;
      try {
        return sortList(base, { descending: n.descending, numeric: n.numeric, ...(by !== undefined ? { by } : {}) });
      } catch (e) {
        if (e instanceof FnError) throw this.fnFail(e, n);
        throw e;
      }
    }
    if (n.by) throw this.err('`by` sorts a list of records, and this is not a list.', n.by, 'Make the list with [ ... ] or list(...), then: sort rows by status.');
    const pieces = chunksOf(fmtVal(base), n.unit);
    let sorted: string[];
    if (n.numeric) {
      const keyed = pieces.map((p) => ({ p, v: Number(p.trim()) }));
      const bad = keyed.find((x) => x.p.trim() === '' || Number.isNaN(x.v));
      if (bad) throw this.err(`\`${bad.p}\` is not a number, so the ${n.unit}s cannot be sorted numerically.`, n, `Leave out \`numeric\` to sort as text.`);
      sorted = keyed.sort((a, b) => a.v - b.v).map((x) => x.p);
    } else {
      sorted = [...pieces].sort((a, b) => a.localeCompare(b, 'en', { numeric: true, sensitivity: 'base' }) || (a < b ? -1 : a > b ? 1 : 0));
    }
    if (n.descending) sorted.reverse();
    return sorted.join(CHUNK_JOIN[n.unit]);
  }

  /** A length of time in seconds: not negative, not longer than the limit. */
  protected secs(n: Num | undefined, fallback: number, what: string): number {
    if (!n) return fallback;
    if (n.k === 'num' && n.bare) this.codeWarn('value.time-unit-missing', n, { n: fmt(n.v), sec: n.v === 1 ? 'second' : 'seconds', min: n.v === 1 ? 'minute' : 'minutes' }, { fix: [{ line: n.line, col: n.end, end: n.end, text: n.v === 1 ? ' second' : ' seconds' }] });
    const v = this.num(n);
    if (v < 0) throw this.err(`${what} cannot be negative (it is ${fmt(v)}).`, n);
    if (v > this.lim.maxDuration) throw this.err(`${what} is longer than the limit of ${this.lim.maxDuration} seconds.`, n);
    return v;
  }

  protected text(s: Str): string {
    let out = '';
    for (const p of s.parts) {
      if (p.k === 'text') out += p.v;
      else if (p.k === 'num') out += fmtVal(this.evaluate(p.n));
      else {
        const key = p.name.toLowerCase();
        if (key === 'it') {
          if (!this.ctx) throw this.err('`it` has no meaning here.', p.span, 'Use `it` inside `repeat for each`.');
          if (this.ctx.kind === 'value' && this.mode === 'check') this.touchedUnknown = true;
          out += itText(this.ctx);
        } else {
          if (this.taintedNames.has(key)) this.touchedUnknown = true;
          const v = this.lookup(key) ?? CONSTANTS.get(key);
          if (v === undefined) {
            if (this.poisoned.has(key)) throw new PoisonError();
            const dym = didYouMean(p.name, this.names());
            throw this.err(`I do not know the name \`${p.name}\`.`, p.span, dym || 'Write text in double quotes, like "Pumps".');
          }
          out += fmtVal(v);
        }
      }
    }
    return out;
  }

  // ---- elements

  protected ref(e: Elements): ElementRef {
    switch (e.k) {
      case 'query':
        this.checkNamespaceTypos(e);
        return { query: this.queryText(e) };
      case 'set': {
        const names = this.opts.setNames?.();
        if (names && !names.includes(e.name)) {
          const near = nearest(e.name, names);
          this.warn(`There is no selection set named "${e.name}".`, e, near.length ? `Did you mean ${near.map((n) => `"${n}"`).join(' or ')}?` : names.length ? `The sets are ${names.slice(0, 6).map((n) => `"${n}"`).join(', ')}.` : 'This model has no stored sets.');
        }
        return { set: e.name };
      }
      case 'selection':
        return { selection: true };
      case 'everything':
        return { all: true };
      case 'gids':
        return { globalIds: [...e.ids] };
      case 'it':
        if (!this.ctx) throw this.err('`it` has no meaning here.', e, 'Use `it` inside `repeat for each`.');
        if (this.ctx.kind === 'issue') throw this.err('`it` is an issue here, not elements.', e, 'Use it with an issue statement: walk to issue it, fly to issue it, examine issue it.');
        if (this.ctx.kind === 'row') {
          if (!this.ctx.def.elements) throw this.err(`\`it\` is ${article(this.ctx.def.item)} ${this.ctx.def.item} here, not elements.`, e, `A ${this.ctx.def.item} has no elements to act on; read its fields with \`the ${this.ctx.def.fields[0]?.name ?? 'name'} of it\`.`);
          const ids = this.ctx.ids ?? (this.ctx.ids = this.ctx.def.elements(this.ctx.row, this.facade()));
          return { globalIds: ids };
        }
        if (this.ctx.kind === 'value') return { globalIds: [fmtVal(this.ctx.v)] };
        return this.ctx.kind === 'set' ? { set: this.ctx.name } : { globalIds: [this.ctx.gid] };
      case 'schedule':
        return { schedule: e.set };
      case 'except':
        return { allExcept: this.ref(e.of) };
      case 'ext': {
        const hit = this.extSet(e);
        const how = hit.def.how;
        if ('live' in how) return how.live;
        if ('column' in how) return { query: how.column };
        return { globalIds: this.idsOf(e, 'listed') };
      }
      case 'narrow':
        return { globalIds: this.idsOf(e, 'listed') };
      case 'value':
        return { globalIds: this.elementsOfVal(this.evaluate(e.value), e) };
    }
  }

  /** The query of a `where`, with the bare words that name a variable replaced by its value. */
  protected queryText(e: { query: string; subs?: QuerySub[]; subtypes?: true }): string {
    const q = this.querySubst(e);
    return e.subtypes ? classWithSubtypes(q, this.modelClasses()) : q;
  }

  private classSet: Set<string> | null | undefined;
  /** The classes of the open model, lower case, read once; null when there is no model to ask. */
  private modelClasses(): Set<string> | null {
    if (this.classSet !== undefined) return this.classSet;
    const gids = this.opts.resolve?.({ all: true }) ?? null;
    if (!gids) return (this.classSet = null);
    const out = new Set<string>();
    if (!this.opts.elementField) return (this.classSet = null);
    for (const g of gids) { const c = this.opts.elementField(g, 'class'); if (typeof c === 'string' && c) out.add(c.toLowerCase()); }
    return (this.classSet = out);
  }

  private querySubst(e: { query: string; subs?: QuerySub[] }): string {
    if (!e.subs) return e.query;
    let q = e.query;
    for (const sub of [...e.subs].sort((a, b) => b.at - a.at)) {
      let v: Val | undefined;
      if (sub.fact) {
        // `the name of it` in a criteria: the field of the row of the loop
        if (this.ctx?.kind === 'row') v = this.rowField(this.ctx, sub.fact.field, this.site);
        else if (this.ctx?.kind === 'element') v = this.fact(this.ctx.gid, sub.fact.field, this.site);
        else throw this.err('`it` has no meaning here.', this.site, 'Use `the name of it` inside `repeat for each`.');
      } else v = this.lookup(sub.name.toLowerCase());
      if (v !== undefined) q = q.slice(0, sub.at) + queryLiteral(v) + q.slice(sub.at + sub.len);
    }
    return q;
  }

  /**
   * A dotted name (`fourd.percent`) that no element has. In a namespace of an extension the name must be one of its columns; a
   * namespace that is no extension must still be a property set of the model. `soft`: a one-letter typo of an extension name, which
   * stays a warning in a criteria (the property may exist after all). `exact`: `at` is the word itself, so a fix may replace it.
   */
  qualifiedProblem(full: string, at: Span, exact: boolean): { err: ScriptError; soft: boolean; hard?: ScriptError } | null {
    const m = /^([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_.]*)$/.exec(full);
    if (!m) return null;
    const prefix = m[1]!.toLowerCase();
    const rest = m[2]!;
    const ext = extension(prefix);
    if (ext) {
      const cols = (ext.columns ?? []).map((x) => x.name);
      if (cols.length === 0 || cols.some((x) => x.toLowerCase() === rest.toLowerCase())) return null;
      const near = nearest(rest, cols);
      const best = fixCandidate(rest, near);
      return { soft: false, err: makeError('name.column-unknown', { name: full, ns: ext.ns, list: listText(cols, 12), best: best ? `${ext.ns}.${best}` : '' }, at, { suggestions: near.map((n) => `${ext.ns}.${n}`), ...(best && exact ? { fix: [{ line: at.line, col: at.col, end: at.end, text: `${ext.ns}.${best}` }] } : {}) }) };
    }
    const fields = this.opts.fieldNames?.();
    if (!fields || fields.some((f) => f.toLowerCase().startsWith(`${prefix}.`))) return null;
    const all = this.allIds();
    if (!all || !this.opts.elementField) return null;
    for (let i = 0; i < Math.min(all.length, 4000); i++) if (this.opts.elementField(all[i]!, full) !== null) return null;
    const names = userExtensions().map((x) => x.ns);
    const typo = names.find((n) => n.length > 2 && editDistance(prefix, n) === 1);
    const near = typo ? [typo] : nearest(prefix, names);
    const best = fixCandidate(prefix, near);
    const unknown = makeError('name.namespace-unknown', { name: full, ns: m[1]!, list: listText(names), best: best ?? '' }, at, { suggestions: near, ...(best && exact ? { fix: [{ line: at.line, col: at.col, end: at.col + m[1]!.length, text: best }] } : {}) });
    return typo ? { soft: true, err: makeError('name.namespace-typo', { name: full }, at, { suggestions: [`${typo}.${rest}`] }), hard: unknown } : { soft: false, err: unknown };
  }

  /** `name.column-unknown`, `name.namespace-unknown` (errors) and `name.namespace-typo` (a warning) for the dotted names of a criteria or a fact. */
  protected checkNamespaceTypos(e: { query: string; cols?: QueryCol[] }, only?: Span, exact = false): void {
    const bare = e.query.replace(/'(?:[^']|'')*'/g, "''");
    for (const m of bare.matchAll(/\b([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_.]*)/g)) {
      const full = m[0]!;
      const key = `typo:${full.toLowerCase()}`;
      if (this.causes.has(key)) continue;
      const col = e.cols?.find((x) => x.name.toLowerCase() === full.toLowerCase());
      const found = this.qualifiedProblem(full, only ?? col ?? this.site, only ? exact : !!col);
      if (!found) continue;
      if (found.soft) {
        this.causes.add(key);
        this.report(makeError('name.namespace-typo', { name: full }, this.site, { suggestions: found.err.extras.suggestions ?? [] }), 'warning');
      } else if (this.mode !== 'film') {
        // a task (a check above all) runs on models that may lack a property set: that is what it checks, so the
        // missing set is a warning once and the property reads as empty; a film keeps the error, where it is a typo
        this.causes.add(key);
        const set = full.slice(0, full.indexOf('.'));
        const e0 = found.err;
        const msg = `The model has no property set or extension called \`${set}\`, so \`${full}\` reads as empty.`;
        this.report(new ScriptError(msg, e0.line, e0.col, e0.end, 'A check that needs it fails for each element; if the name is a typo, correct it.', { code: e0.extras.code ?? 'name.namespace-unknown', ...(e0.extras.suggestions?.length ? { suggestions: e0.extras.suggestions } : {}) }), 'warning');
      } else throw found.err;
    }
  }

  // ---- 4D helpers

  protected plan(name: string, at: Span): FourDPlan {
    const found = (this.opts.plans ?? getPlan)(name);
    if (found) return found;
    const known = this.opts.planNames?.();
    const near = known ? nearest(name, known) : [];
    throw this.err(`There is no 4D plan named "${name}".`, at, near.length ? `Did you mean ${near.map((n) => `"${n}"`).join(' or ')}?` : known && known.length ? `The plans are ${known.slice(0, 6).map((n) => `"${n}"`).join(', ')}.` : 'Load the 4D plan first (the 4D tools of the viewer, or the plan file of xray-4d), then run the script again.');
  }

  /** Video second (script time) at which the running schedule reaches plan time `ms`. */
  protected timeAtPlan(r: Running, ms: number): number {
    const span = mapSpan(r.plan);
    return span > 0 ? r.t0 + (secondsAtPlan(r.plan, ms) * r.dur) / span : r.t0;
  }

  protected needSchedule(s: Span, what: string): Running {
    if (!this.running) throw this.err(`\`${what}\` needs a running schedule: there is no \`schedule\` statement before it.`, s, 'Start the plan first: schedule "Plan name" over 90 seconds.');
    return this.running;
  }

  protected colour(c: { v: string } & Span): string {
    const t = c.v.trim().toLowerCase();
    if (/^#[0-9a-f]{6}$/.test(t)) return t;
    const named = COLOUR_NAMES[t];
    if (named) return named;
    throw this.err(`I do not know the colour "${c.v}".`, c, `${didYouMean(c.v, Object.keys(COLOUR_NAMES))} Write #rrggbb (like #e53935) or one of ${Object.keys(COLOUR_NAMES).join(', ')}.`.trim());
  }

  // ---- cues

  protected emit(cue: Cue, at: Span): void {
    if (cue.at + cue.dur > this.lim.maxDuration) {
      this.report(this.err(`The script runs longer than ${this.lim.maxDuration / 3600 === 1 ? '1 hour' : `${this.lim.maxDuration} seconds`}.`, at, 'Shorten the waits and the lengths, or split the script.'));
      throw new Abort();
    }
    if (this.cues.length >= this.lim.maxCues) {
      this.report(this.err(`The script makes more than ${this.lim.maxCues} steps.`, at, 'Use fewer or smaller loops.'));
      throw new Abort();
    }
    cue.line = this.libStack[this.libStack.length - 1]?.at.line ?? at.line;
    this.cues.push(cue);
  }

  // ---- statements

  /** Compile statements one after the other from time `t`; returns the time after the last. */
  seq(stmts: readonly Stmt[], t: number): number {
    for (const s of stmts) t = this.stmt(s, t);
    return t;
  }

  protected stmt(s: Stmt, t: number): number {
    if (++this.steps > this.lim.maxSteps) {
      this.report(this.err(`The script runs more than ${this.lim.maxSteps} statements (loops count each pass).`, s, 'Use smaller loops.'));
      throw new Abort();
    }
    this.site = s;
    this.siteKind = s.kind;
    this.curT = t;
    const outer = this.touchedUnknown;
    this.touchedUnknown = false;
    try {
      const r = this.mode === 'check' ? this.checkFlow(s, t) ?? this.stmt1(s, t) : this.stmt1(s, t);
      if (this.mode === 'check' && this.touchedUnknown) this.taintAssigned(s);
      return r;
    } catch (e) {
      if (e instanceof ScriptError && this.mode === 'check' && this.touchedUnknown) {
        // a value only a run can know (the result of an operator, an answer) made this fail: the editor cannot tell, so it stays quiet
        this.taintAssigned(s);
        return t;
      }
      if (this.tryDepth > 0 && this.catchable(e)) throw e;
      if (e instanceof ScriptError) {
        this.report(e);
        // a `put` or `add` that failed leaves its name unknown: errors that only follow from that are dropped (R3)
        if (s.kind === 'put' || s.kind === 'add') this.poisoned.add(s.name.toLowerCase());
        else if (s.kind === 'change') this.poisoned.add(s.target.name.toLowerCase());
        return t;
      }
      // a bug (anything else that is an Error, but not our own control flow): say so, drop the statement, go on
      if (e instanceof Error && !(e instanceof Abort)) {
        this.bug(e, s, s.kind);
        if (s.kind === 'put' || s.kind === 'add') this.poisoned.add(s.name.toLowerCase());
        return t;
      }
      throw e;
    } finally {
      this.touchedUnknown ||= outer;
    }
  }

  /** The editor's check of a task: names that come from an operator or an answer are unknown until it runs. */
  protected touchedUnknown = false;
  protected readonly taintedNames = new Set<string>();
  protected taintAssigned(s: Stmt): void {
    if (s.kind === 'put' || s.kind === 'add' || s.kind === 'putKey') this.taintedNames.add(s.name.toLowerCase());
    else if (s.kind === 'run' && s.into) this.taintedNames.add(s.into.name.toLowerCase());
    else if (s.kind === 'forEachChunk') this.taintedNames.add(s.name.toLowerCase());
    else if (s.kind === 'change') this.taintedNames.add(s.target.name.toLowerCase());
    else if (s.kind === 'forEachVal') {
      this.taintedNames.add(s.name.toLowerCase());
      if (s.key) this.taintedNames.add(s.key.name.toLowerCase());
    }
  }
  /** `if`, `repeat while` and the loops over text in the check: when what they look at is unknown, the bodies are checked once, whatever is in them. */
  protected checkFlow(s: Stmt, t: number): number | undefined {
    if (s.kind === 'if') {
      for (const br of s.branches) {
        this.touchedUnknown = false;
        let cond = false;
        try {
          cond = this.bool(br.cond);
        } catch (e) {
          if (!(e instanceof ScriptError) || !this.touchedUnknown) throw e;
        }
        if (this.touchedUnknown) {
          for (const b of s.branches) t = this.seq(b.body, t);
          if (s.otherwise) t = this.seq(s.otherwise, t);
          this.touchedUnknown = false;
          return t;
        }
        if (cond) return this.seq(br.body, t);
      }
      return s.otherwise ? this.seq(s.otherwise, t) : t;
    }
    if (s.kind === 'while') {
      this.touchedUnknown = false;
      let go = false;
      try {
        go = this.bool(s.cond) !== s.until;
      } catch (e) {
        if (!(e instanceof ScriptError) || !this.touchedUnknown) throw e;
      }
      if (this.touchedUnknown) {
        this.touchedUnknown = false;
        return this.iterate(s.body, t).t;
      }
      return go ? undefined : t;
    }
    if (s.kind === 'forEachChunk') {
      this.touchedUnknown = false;
      try {
        this.evaluate(s.list);
      } catch (e) {
        if (!(e instanceof ScriptError) || !this.touchedUnknown) throw e;
      }
      if (this.touchedUnknown) {
        const key = s.name.toLowerCase();
        const saved = this.own(key);
        this.assign(key, '');
        this.taintedNames.add(key);
        try {
          return this.iterate(s.body, t).t;
        } finally {
          this.restore(key, saved);
          this.touchedUnknown = false;
        }
      }
      return undefined;
    }
    if (s.kind === 'forEachVal') {
      this.touchedUnknown = false;
      try {
        this.evaluate(s.list);
      } catch (e) {
        if (!(e instanceof ScriptError) || !this.touchedUnknown) throw e;
      }
      if (this.touchedUnknown) {
        const names = [s.name, ...(s.key ? [s.key.name] : [])].map((x) => x.toLowerCase());
        const saved = names.map((k) => this.own(k));
        for (const k of names) {
          this.assign(k, '');
          this.taintedNames.add(k);
        }
        try {
          return this.iterate(s.body, t).t;
        } finally {
          names.forEach((k, i) => this.restore(k, saved[i]));
          this.touchedUnknown = false;
        }
      }
      return undefined;
    }
    if (s.kind === 'repeat') {
      this.touchedUnknown = false;
      try {
        this.evaluate(s.times);
      } catch (e) {
        if (!(e instanceof ScriptError) || !this.touchedUnknown) throw e;
      }
      if (this.touchedUnknown) {
        this.touchedUnknown = false;
        return this.iterate(s.body, t).t;
      }
    }
    return undefined;
  }

  protected ease(e: Ease | undefined, fallback: Ease | undefined): Ease | undefined {
    return e ?? fallback;
  }

  protected stmt1(s: Stmt, t: number): number {
    if (this.mode !== 'film' && (s.kind === 'together' || s.kind === 'schedule' || s.kind === 'at' || s.kind === 'speed' || s.kind === 'cutLevels')) {
      const word = s.kind === 'cutLevels' ? 'cut levels' : s.kind === 'at' ? `at ${s.what}` : s.kind;
      throw this.err(`\`${word}\` is part of a film's timeline, and a task runs one statement after another.`, s, s.kind === 'together' ? 'Write the statements one under the other, or make the script a film (leave out `script task`).' : 'Put it in a film (a script without `script task`).');
    }
    const refused = refusalTarget(s);
    if (refused) this.checkRefused(refused.target, refused.key, refused.stmt);
    switch (s.kind) {
      case 'flyTo': {
        const dur = this.secs(s.over, DEFAULT_SECONDS.fly, 'The time');
        const frame = this.ref(s.target);
        let margin: number | undefined;
        if (s.margin) {
          margin = this.num(s.margin);
          if (margin < 1 || margin > 6) throw this.err(`The margin ${fmt(margin)} is outside 1 to 6.`, s.margin, 'The margin is how much room to leave around the elements: 1 is tight, 2.2 is the default.');
        }
        this.emit({ kind: 'camera', at: t, dur, ease: this.ease(s.ease, 'inOut'), to: { frame: frame, ...(margin !== undefined ? { margin } : {}) } }, s);
        this.warnNoMatch(s.target, 'flown to', 'fly to', 'select.nothing-matched');
        return t + dur;
      }
      case 'flyView': {
        const dur = this.secs(s.over, DEFAULT_SECONDS.fly, 'The time');
        const views = this.opts.views;
        if (views && !views.includes(s.name)) {
          const near = nearest(s.name, views);
          const noun = s.shot ? 'shot' : 'view';
          this.warn(`There is no saved ${noun} named "${s.name}".`, s, near.length ? `Did you mean ${near.map((n) => `"${n}"`).join(' or ')}?` : views.length ? `The ${noun}s are ${views.slice(0, 6).map((n) => `"${n}"`).join(', ')}.` : 'Save a view in the Views tab first.');
        }
        this.emit({ kind: 'camera', at: t, dur, ease: this.ease(s.ease, 'inOut'), to: { view: s.name } }, s);
        return t + dur;
      }
      case 'orbit': {
        const dur = this.secs(s.over, DEFAULT_SECONDS.orbit, 'The time');
        const deg = this.num(s.degrees);
        if (Math.abs(deg) > 36000) throw this.err(`${fmt(deg)} degrees is more than 100 turns.`, s.degrees);
        this.emit({ kind: 'camera', at: t, dur, ease: this.ease(s.ease, 'inOut'), to: { orbitDeg: deg, ...(s.about ? { about: this.ref(s.about) } : {}) } }, s);
        return t + dur;
      }
      case 'set': {
        const dur = this.secs(s.over, 0, 'The time');
        const found = this.opts.settings ? this.settingPath(this.opts.settings, s.path, s.pathSpan) : null;
        const path = found ? found.path : this.checkPath(s.path, s.pathSpan);
        const to = this.value(s.value);
        if (found?.def) {
          const c = checkField(found.def, to);
          if (!c.ok) throw this.err(c.error.replace(/^[^:]+: /, ''), s.pathSpan, `The setting \`${found.def.path}\` is ${fieldTypeText(found.def)}.`);
        }
        const numeric = typeof to === 'number' || Array.isArray(to);
        const ease = this.ease(s.ease, dur > 0 && numeric ? 'inOut' : undefined);
        this.emit({ kind: 'param', at: t, dur, ...(ease ? { ease } : {}), path, to }, s);
        return t + dur;
      }
      case 'mode': {
        const m = s.mode.toLowerCase();
        const id = MODE_PRESETS[m];
        if (!id) throw this.err(`\`${s.mode}\` is not a mode.`, s.modeSpan, `${didYouMean(s.mode, MODE_WORDS)} The modes are ${MODE_WORDS.join(', ')}.`.trim());
        this.emit({ kind: 'preset', at: t, dur: 0, id }, s);
        return t;
      }
      case 'preset': {
        const list = this.opts.presets;
        let id = s.name;
        if (list) {
          const l = s.name.trim().toLowerCase();
          const hit = list.find((p) => p.id.toLowerCase() === l) ?? list.find((p) => p.name.toLowerCase() === l);
          if (!hit) {
            const near = nearest(s.name, list.flatMap((p) => [p.name]));
            throw this.err(`There is no preset "${s.name}".`, s.nameSpan, near.length ? `Did you mean ${near.map((n) => `"${n}"`).join(' or ')}?` : `The presets are ${list.slice(0, 8).map((p) => `"${p.name}"`).join(', ')}.`);
          }
          id = hit.id;
        }
        this.emit({ kind: 'preset', at: t, dur: 0, id }, s);
        return t;
      }
      case 'visibility': {
        const dur = this.secs(s.fading, 0, 'The fading time');
        const base = { kind: 'visibility' as const, at: t, dur };
        const all = s.target.k === 'everything';
        if (s.op === 'show') this.emit(all ? { ...base, showAll: true } : { ...base, show: this.ref(s.target) }, s);
        else if (s.op === 'hide') this.emit({ ...base, hide: this.ref(s.target) }, s);
        else this.emit(all ? { ...base, showAll: true } : { ...base, isolate: this.ref(s.target) }, s);
        return t + dur;
      }
      case 'select':
        this.emit({ kind: 'select', at: t, dur: 0, elements: s.target ? this.ref(s.target) : null }, s);
        if (s.target) this.warnNoMatch(s.target, 'selected', 'select', 'select.nothing-matched');
        return t;
      case 'caption': {
        const dur = this.secs(s.for, DEFAULT_SECONDS.caption, 'The time');
        const title = this.text(s.title);
        const text = s.text ? this.text(s.text) : undefined;
        this.emit({ kind: 'caption', at: t, dur, title, ...(text !== undefined ? { text } : {}) }, s);
        return t + dur;
      }
      case 'label': {
        const dur = this.secs(s.for, DEFAULT_SECONDS.label, 'The time');
        const fields = s.fields.map((f) => (LABEL_FIELDS.includes(f.toLowerCase() as never) ? f.toLowerCase() : f));
        for (const f of fields) {
          if (!f.includes('.') && !(LABEL_FIELDS as readonly string[]).includes(f)) {
            this.warn(`\`${f}\` is not a field I know.`, s, `${didYouMean(f, LABEL_FIELDS)} Fields: ${LABEL_FIELDS.join(', ')}, or a property in double quotes as "Pset_X.Prop".`.trim());
          }
        }
        this.emit({ kind: 'label', at: t, dur, elements: this.ref(s.target), fields }, s);
        return t + dur;
      }
      case 'hover': {
        const dur = this.secs(s.for, DEFAULT_SECONDS.hover, 'The time');
        this.emit({ kind: 'hover', at: t, dur, elements: this.ref(s.target) }, s);
        return t + dur;
      }
      case 'wait': {
        const w = this.secs(s.seconds, 0, 'The wait');
        this.simClock += w;
        return t + w;
      }
      case 'put': {
        const key = s.name.toLowerCase();
        if (RESERVED.has(key)) throw this.err(`\`${s.name}\` is a word of the language and cannot be a name.`, s.nameSpan, 'Choose another name, like pause or gap.');
        this.assign(key, this.evaluate(s.value));
        return t;
      }
      case 'schedule': {
        const plan = this.plan(s.plan.v, s.plan);
        const span = mapSpan(plan);
        const dur = this.secs(s.over, span > 0 ? span : 1, 'The time');
        for (const d of [s.from, s.to]) if (d && parsePlanDate(d.v) === null) throw this.err(`"${d.v}" is not a date.`, d, 'Write dates as "YYYY-MM-DD", like "2027-03-01".');
        this.running = { t0: t, dur, plan };
        const fadeIn = s.fade ? this.secs(s.fade, 0, 'The fade time') : undefined;
        this.emit({ kind: 'schedule4d', at: t, dur, plan: { name: s.plan.v }, ...(s.view ? { view: s.view } : {}), ...(s.from ? { from: s.from.v } : {}), ...(s.to ? { to: s.to.v } : {}), ...(fadeIn !== undefined ? { fadeIn } : {}) }, s);
        return t; // the schedule runs in the background: the next statement starts with it
      }
      case 'at': {
        const r = this.needSchedule(s, `at ${s.what}`);
        let ms: number;
        if (s.what === 'date') {
          const p = parsePlanDate(s.value.v);
          if (p === null) throw this.err(`"${s.value.v}" is not a date.`, s.value, 'Write it as "YYYY-MM-DD", like "2027-03-01", or with a time, "2027-03-01T10:30".');
          ms = p;
          const { from: wFrom, to: wTo } = r.plan.window;
          if (ms < wFrom || ms > wTo) {
            const iso = (x: number): string => new Date(x).toISOString().slice(0, 10);
            this.warn(`The date ${s.value.v} is outside the plan (${iso(wFrom)} to ${iso(wTo)}); it counts as the nearest end.`, s.value);
          }
        } else {
          const names = r.plan.milestones.map((m) => m.name);
          const key = s.value.v.trim().toLowerCase();
          const hit = r.plan.milestones.find((m) => m.name === s.value.v) ?? r.plan.milestones.find((m) => m.name.toLowerCase() === key);
          if (!hit) {
            const near = nearest(s.value.v, names);
            throw this.err(`The plan has no milestone named "${s.value.v}".`, s.value, near.length ? `Did you mean ${near.map((n) => `"${n}"`).join(' or ')}?` : names.length ? `The milestones are ${names.slice(0, 6).map((n) => `"${n}"`).join(', ')}.` : 'This plan has no milestones.');
          }
          ms = hit.at;
        }
        return this.timeAtPlan(r, ms);
      }
      case 'tint': {
        if (s.by) {
          return this.handler('tintBy', 'tint ... by', s.by.fieldSpan)(s, this.facade(), t);
        }
        const dur = this.secs(s.fading, 0, 'The fading time');
        const colour = s.colour ? this.colour(s.colour) : null;
        this.emit({ kind: 'tint', at: t, dur, ease: 'inOut', elements: this.ref(s.target), colour }, s);
        return t + dur;
      }
      case 'explode': {
        const dur = this.secs(s.over, DEFAULT_SECONDS.explode, 'The time');
        let factor: number | undefined;
        if (s.by) {
          factor = this.num(s.by);
          if (!(factor > 0) || factor > 10) throw this.err(`The explode factor ${fmt(factor)} is outside 0 to 10.`, s.by, 'By is how far the storeys move apart: 1 is the normal gap, 2 twice that.');
        }
        this.emit({ kind: 'explode', at: t, dur, ease: 'inOut', mode: s.mode, ...(factor !== undefined ? { factor } : {}) }, s);
        return t + dur;
      }
      case 'collapse': {
        const dur = this.secs(s.over, DEFAULT_SECONDS.collapse, 'The time');
        this.emit({ kind: 'collapse', at: t, dur, ease: 'inOut' }, s);
        return t + dur;
      }
      case 'focus':
        this.emit({ kind: 'focus', at: t, dur: 0, elements: s.target ? this.ref(s.target) : null }, s);
        return t;
      case 'run': {
        if (this.mode === 'check') return this.runCheck(s, t);
        if (s.into) throw this.err('`into` keeps the result of an operator, and a film is worked out before any operator runs.', s.into.span, 'Make the script a task (`script task` as its first line) to use the result of an operator.');
        const params: OpParams = {};
        const seen = new Set<string>();
        for (const a of s.args) {
          if (seen.has(a.name)) throw this.err(`The parameter \`${a.name}\` is given twice.`, a.nameSpan, 'Give each parameter once.');
          seen.add(a.name);
          params[a.name] = paramOfVal(this.evaluate(a.value)) as OpParams[string];
        }
        const cat = this.opts.ops;
        // A short name an extension gives (`picture` -> `film.picture`) when the registry has no operator of that name.
        const opId = cat && !cat.get(s.op) ? (opAlias(s.op) ?? s.op) : s.op;
        if (cat) {
          const op = cat.get(opId);
          if (!op) {
            const near = didYouMean(s.op, cat.list().map((o) => o.id));
            throw this.err(`There is no operator "${s.op}".`, s.opSpan, near || 'Operators are listed in the command palette and by the op_list tool.');
          }
          if (s.export) {
            if (!op.surfaces.includes('script') || op.effect !== 'export') throw this.err(`The operator "${s.op}" does not export a file from a script.`, s.opSpan, op.effect === 'read' || op.effect === 'view' ? `Write run ${s.op}(...): it does not hand out a file.` : 'A script may export with the operators that write a file and change nothing stored, such as issues.overhead.');
          } else if (!op.surfaces.includes('script') || (op.effect !== 'read' && op.effect !== 'view')) {
            throw this.err(`The operator "${s.op}" cannot run from a script.`, s.opSpan, op.effect === 'export' && op.surfaces.includes('script') ? `It hands out a file: write export ${s.op}(...), the explicit statement for an export.` : 'A script may run read and view operators only: it can be scrubbed and restored, a change of stored data cannot.');
          }
          const checked = this.checkRunParams(s, op.params, params);
          const extCheck = opCheck(opId)?.(checked.params);
          if (extCheck) {
            const arg = extCheck.param ? s.args.find((a) => a.name === extCheck.param) : undefined;
            throw this.codeErr(extCheck.code, arg ? arg.nameSpan : s.opSpan, extCheck.args ?? {});
          }
          this.emit({ kind: 'op', at: t, dur: 0, op: opId, params: checked.params, ...(s.export ? { export: true as const } : {}) }, s);
        } else this.emit({ kind: 'op', at: t, dur: 0, op: s.op, params, ...(s.export ? { export: true as const } : {}) }, s);
        return t;
      }
      case 'putKey': {
        const key = s.name.toLowerCase();
        if (RESERVED.has(key)) throw this.err(`\`${s.name}\` is a word of the language and cannot be a name.`, s.nameSpan, 'Choose another name, like row or settings.');
        const cur = this.lookup(key);
        if (cur !== undefined && isRec(cur)) {
          const k = fmtVal(this.evaluate(s.key));
          const rec = new Map(cur);
          rec.set(recKey(cur, k), this.evaluate(s.value));
          this.within(rec, s);
          this.assign(key, rec);
          return t;
        }
        if (cur !== undefined && typeof cur === 'object' && isFromOp(cur)) {
          this.assign(key, kvSet(fmtVal(cur), fmtVal(this.evaluate(s.key)), fmtVal(this.evaluate(s.value))));
          return t;
        }
        if (cur !== undefined && typeof cur !== 'string') throw this.err(`\`${s.name}\` is ${typeName(cur)}, not text with \`key: value\` lines.`, s.nameSpan, `Start it with put "" into ${s.name}.`);
        this.assign(key, kvSet(cur ?? '', fmtVal(this.evaluate(s.key)), fmtVal(this.evaluate(s.value))));
        return t;
      }
      case 'change':
        this.change(s);
        return t;
      case 'forEachVal':
        return this.runLoop(this.prepareValLoop(s), s.body, t);
      case 'global': {
        const frame = this.frames[this.frames.length - 1]!;
        if (this.frames.length === 1) throw this.err('`global` is outside a handler or a function.', s, 'The names of the script itself need no `global` at the top level.');
        for (const n of s.names) {
          const key = n.name.toLowerCase();
          if (RESERVED.has(key)) throw this.err(`\`${n.name}\` is a word of the language and cannot be a name.`, n.span);
          if (frame.has(key)) throw this.err(`\`${n.name}\` is already a name of this ${this.callStack.length ? 'handler' : 'call'} (a parameter, or put above), so it cannot be global too.`, n.span, 'Write `global` before the first use of the name, and use another name for the parameter.');
          this.globalSets[this.globalSets.length - 1]!.add(key);
        }
        return t;
      }
      case 'ask':
      case 'answer':
      case 'confirm':
      case 'stopTask':
      case 'onError':
        return this.taskOnly(s, t);
      case 'add': {
        const key = s.name.toLowerCase();
        const cur = this.lookup(key);
        if (typeof cur !== 'number') throw this.err(cur === undefined ? `I do not know the name \`${s.name}\`.` : `\`${s.name}\` is ${typeName(cur)}, not a number.`, s.nameSpan, `Give it a number first: put 0 into ${s.name}.`);
        this.assign(key, cur + s.sign * this.num(s.value));
        return t;
      }
      case 'log':
        this.emit({ kind: 'log', at: t, dur: 0, text: this.text(s.text), clock: this.simClock }, s);
        return t;
      case 'cutLevels':
        this.cut3d = s.mode as 'on' | 'off' | 'auto';
        return t;
      case 'speed': {
        const f = this.num(s.factor);
        if (!(f >= 0.1 && f <= 100)) throw this.err(`The speed ${fmt(f)} is outside 0.1 to 100 times.`, s.factor, 'Write speed up 4 times; speed up 1 times keeps real time.');
        this.speed = f;
        return t;
      }
      case 'forEachIssue':
        return this.forEachIssue(s, t);
      case 'issueWalk':
        return this.issueWalk(s, t);
      case 'issueFly':
        return this.issueFly(s, t);
      case 'issueExamine':
        return this.issueExamine(s, t);
      case 'issueStatus':
        return this.issueStatus(s, t);
      case 'section': {
        const dur = this.secs(s.over, DEFAULT_SECONDS.section, 'The time');
        const around = s.around === null ? null : 'storey' in s.around ? { storey: s.around.storey.v } : this.ref(s.around);
        this.emit({ kind: 'sectionBox', at: t, dur, ease: 'inOut', around }, s);
        return t + dur;
      }
      case 'together': {
        if (s.body.length === 0) this.warn('This `together` block is empty.', s);
        let end = t;
        for (const b of s.body) {
          try {
            end = Math.max(end, this.stmt(b, t));
          } catch (e) {
            // `exit repeat` / `next repeat` / `exit <handler>` inside: the others have started together, so the time is the longest so far
            if (e instanceof LoopSignal) throw new LoopSignal(e.kind, Math.max(end, e.t));
            if (e instanceof ReturnSignal && e.t !== undefined) throw new ReturnSignal(e.value, Math.max(end, e.t));
            throw e;
          }
        }
        return end;
      }
      case 'repeat': {
        const n = this.num(s.times);
        if (!Number.isInteger(n) || n < 0) throw this.err(`The repeat count must be a whole number of 0 or more (it is ${fmt(n)}).`, s.times);
        if (n > this.lim.maxIterations) throw this.err(`A loop can run at most ${this.lim.maxIterations} times (this one asks for ${n}).`, s.times, 'Use fewer repeats.');
        if (s.body.length === 0) this.warn('This `repeat` block is empty.', s);
        return this.runLoop(this.prepareRepeat(n), s.body, t);
      }
      case 'forEach':
        return this.forEach(s, t);
      case 'if': {
        for (const br of s.branches) if (this.bool(br.cond)) return this.seq(br.body, t);
        return s.otherwise ? this.seq(s.otherwise, t) : t;
      }
      case 'try':
        return this.tryFilm(s, t);
      case 'throw':
        this.throwStmt(s);
        return t;
      case 'while': {
        const word = s.until ? 'until' : 'while';
        for (let n = 0; ; ) {
          if (this.bool(s.cond) === s.until) break;
          if (++n > this.lim.maxIterations) {
            throw this.err(`This \`repeat ${word}\` loop ran ${this.lim.maxIterations} times and was stopped: it does not seem to end.`, s.cond, `Something inside the loop must change what the condition looks at, for example: put n + 1 into n. A loop can run at most ${this.lim.maxIterations} times.`);
          }
          const r = this.iterate(s.body, t);
          t = r.t;
          if (r.stop) break;
        }
        return t;
      }
      case 'repeatWith':
        return this.repeatWith(s, t);
      case 'def':
        return t; // defined when the script starts (hoisted); nothing happens where it stands
      case 'call':
        return this.call(s.name, s.args, s, 'on', t).t;
      case 'return':
        throw new ReturnSignal(s.value ? this.evaluate(s.value) : undefined);
      case 'forEachChunk':
        return this.forEachChunk(s, t);
      case 'exitRepeat':
        throw new LoopSignal('exit', t);
      case 'nextRepeat':
        throw new LoopSignal('next', t);
      case 'exitHandler':
        throw new ReturnSignal(undefined, t);
      case 'seed': {
        const v = this.num(s.value);
        this.rngState = Math.floor(v) >>> 0;
        return t;
      }
      case 'param':
      case 'use':
        return t; // read when the script starts (hoisted)
      case 'overlays':
        this.emit({ kind: 'overlays', at: t, dur: 0, ...(s.issues !== undefined ? { issues: s.issues } : {}), ...(s.drawings !== undefined ? { drawings: s.drawings } : {}) }, s);
        return t;
      case 'fadeDefault':
        this.emit({ kind: 'fadeDefault', at: t, dur: 0, seconds: this.secs(s.seconds, 0, 'The fade time') }, s);
        return t;
      case 'error':
        for (const n of s.defines ?? []) this.poisoned.add(n);
        return t;
      case 'useExt':
        return t; // read when the script starts (hoisted)
      case 'ext': {
        const h = statementByKind(s.stmt);
        if (!h) throw this.err(`I do not know the statement \`${s.stmt}\`.`, s);
        this.what = s.stmt.split('.').pop() ?? s.stmt;
        return h.def.compile(s.node, this.facade(), t);
      }
      case 'look':
        return this.handler('look', s.op === 'clear' ? 'clear look' : s.op, s)(s, this.facade(), t);
      case 'legend':
        return this.handler('legend', 'legend', s)(s, this.facade(), t);
      case 'forEachIn':
        return this.forEachIn(s, t);
      case 'check':
        if (this.mode === 'check') return this.checkBlockCheck(s, t);
        throw this.codeErr('check.film', { line: s.line, col: s.col, end: s.col + 5 });
      case 'where':
      case 'expect':
        this.checkLine(s);
        return t;
    }
  }

  /** `ask`, `answer`, `confirm`, `stop task`, `stop on error`, `on error continue`: a task statement. A film refuses it; the editor's check passes it. */
  protected taskOnly(s: Extract<Stmt, { kind: 'ask' | 'answer' | 'confirm' | 'stopTask' | 'onError' }>, t: number): number {
    const word = s.kind === 'stopTask' ? 'stop task' : s.kind === 'onError' ? (s.stop ? 'stop on error' : 'on error continue') : s.kind;
    if (this.mode !== 'check') throw this.err(`\`${word}\` works only in a task.`, s, 'A film plays from start to end with nobody to ask. Make the script a task with `script task` as its first line.');
    if (s.kind === 'ask') {
      this.text(s.question);
      if (s.default) this.text(s.default);
      this.ctx = { kind: 'value', v: '' };
    } else if (s.kind === 'answer') {
      this.text(s.text);
      for (const b of s.buttons) this.text(b);
      this.ctx = { kind: 'value', v: '' };
    } else if (s.kind === 'confirm') {
      this.text(s.text);
      this.ctx = { kind: 'value', v: false };
    } else if (s.kind === 'stopTask' && s.message) this.text(s.message);
    return t;
  }

  /** The editor's check of a `run` in a task: the operator exists and a task may run it, the parameter names and the literal values are right. Nothing runs. */
  protected runCheck(s: Extract<Stmt, { kind: 'run' }>, t: number): number {
    const seen = new Set<string>();
    for (const a of s.args) {
      if (seen.has(a.name)) throw this.err(`The parameter \`${a.name}\` is given twice.`, a.nameSpan, 'Give each parameter once.');
      seen.add(a.name);
      this.evaluate(a.value);
    }
    if (s.into) {
      const key = s.into.name.toLowerCase();
      if (RESERVED.has(key) || key === 'it') throw this.err(`\`${s.into.name}\` is a word of the language and cannot be a name.`, s.into.span, 'Choose another name, like counts or found.');
      this.assign(key, '');
      this.taintedNames.add(key);
    }
    const cat = this.opts.ops;
    if (!cat) return t;
    const opId = !cat.get(s.op) ? (opAlias(s.op) ?? s.op) : s.op;
    const op = cat.get(opId);
    if (!op) {
      const near = didYouMean(s.op, cat.list().map((o) => o.id));
      throw this.err(`There is no operator "${s.op}".`, s.opSpan, near || 'Operators are listed in the command palette and by the op_list tool.');
    }
    const rule = taskAllows({ id: opId, effect: op.effect as never, surfaces: op.surfaces as never }, !!s.export);
    if (!rule.ok) throw this.err(rule.why!, s.opSpan, op.effect === 'export' ? 'An export hands out a file, so it has its own statement.' : undefined);
    const literal: OpParams = {};
    const props = op.params.properties ?? {};
    for (const a of s.args) {
      if (!props[a.name] && op.params.additionalProperties !== true) {
        const near = nearest(a.name, Object.keys(props));
        throw this.codeErr('op.param-unknown', a.nameSpan, { name: a.name, op: s.op, list: Object.keys(props).length ? `The parameters are ${listText(Object.keys(props))}.` : 'It takes no parameters.', best: near[0] ?? '' }, { suggestions: near });
      }
      if (a.value.k === 'num' || a.value.k === 'str' || a.value.k === 'bool') literal[a.name] = a.value.v;
    }
    for (const k of op.params.required ?? []) {
      if (!seen.has(k)) throw this.codeErr('op.param-missing', s.opSpan, { name: k, op: s.op, others: '' });
    }
    if (Object.keys(literal).length) {
      const { required: _r, ...loose } = op.params as OpSchema & { required?: string[] };
      void _r;
      this.checkRunParams({ ...s, args: s.args.filter((a) => a.name in literal) }, loose as OpSchema, listParams(loose as OpSchema, literal) as OpParams);
    }
    return t;
  }

  /** The compiler of a tree node the kernel parses for the look extension; an error when it is not installed. */
  protected handler<K extends 'look' | 'legend' | 'tintBy'>(k: K, word: string, at: Span): NonNullable<NonNullable<ScriptExtension['handles']>[K]> {
    const ext = extensions().find((x) => x.handles?.[k]);
    if (!ext) throw this.codeErr('ext.not-built', at, { word, ns: 'look' });
    return ext.handles![k]! as never;
  }

  /** A statement that an extension's set refuses (`hide deleted`): the message comes from the extension. */
  protected checkRefused(e: Elements, key: string, stmt: string): void {
    const walk = (x: Elements): void => {
      if (x.k === 'ext') {
        const code = this.extSet(x).def.refuse?.[key];
        if (code) throw this.codeErr(code, x, { stmt, set: x.set });
      } else if (x.k === 'except') walk(x.of);
      else if (x.k === 'narrow' && x.base) walk(x.base);
    };
    walk(e);
  }

  // ---- collections, rows

  /** The narrow facade an extension compiles with (script-extensions.md A.9). */
  protected fac: CompileCtx | null = null;
  protected facade(): CompileCtx {
    if (this.fac) return this.fac;
    const self = this;
    this.fac = {
      num: (n) => self.num(n),
      text: (s) => self.text(s),
      value: (n) => {
        const v = self.evaluate(n);
        return typeof v === 'object' ? showVal(v) : v;
      },
      secs: (n, fallback, what) => self.secs(n, fallback, what),
      metres: (l: Length) => {
        const v = self.num(l.v) * (l.unit === 'm' ? 1 : l.unit === 'cm' ? 0.01 : 0.001);
        if (v < 0) throw self.err('A distance cannot be negative.', l);
        return v;
      },
      ref: (e) => self.ref(e),
      ids: (e, why) => self.idsOf(e, why === 'counted' ? 'counted' : 'listed'),
      data: <T extends ExtData>(ns: string): T | typeof PENDING => {
        const ext = extension(ns);
        if (!ext?.prepare) return {} as T;
        const p = self.opts.prepared?.[ns];
        if (p === undefined) {
          self.pendingHit = true;
          self.pendingNs.add(ns);
          return PENDING;
        }
        if (isUnavailable(p)) throw self.once(`unavail:${ns}`, () => makeError('ext.unavailable', { use: self.what || ns, ns, reason: p.unavailable, help: p.hint ?? '' }, self.site));
        return p as T;
      },
      emit: (cue, at) => self.emit(cue, at),
      err: (code, at, args) => self.codeErr(code, at, args),
      warn: (code, at, args) => self.codeWarn(code, at, args),
      now: () => ({ running: self.running ? { t0: self.running.t0, dur: self.running.dur } : null, t: self.curT }),
      allIds: () => self.allIds(),
      columnNames: () => [...(self.opts.fieldNames?.() ?? [])],
      noMatch: (target, done, stmt) => self.warnNoMatch(target, done, stmt, 'look.nothing-matched'),
      column: (name, at) => {
        const p = self.qualifiedProblem(name, at, true);
        if (p) throw p.hard ?? p.err;
      },
      fact: (gid, field) => self.opts.elementField?.(gid, field) ?? null,
      bounds: (gid) => {
        let b = self.boundsCache.get(gid);
        if (b === undefined) {
          const v = ['xMin', 'yMin', 'zMin', 'xMax', 'yMax', 'zMax'].map((f) => self.opts.elementField?.(gid, f));
          b = v.every((x) => typeof x === 'number') ? (v as [number, number, number, number, number, number]) : null;
          self.boundsCache.set(gid, b);
        }
        return b;
      },
      site: () => self.site,
      options: () => self.opts,
    };
    return this.fac;
  }

  /** `the <field> of it` inside a loop over a collection: a field of the row. */
  protected rowField(c: Extract<NonNullable<Ctx>, { kind: 'row' }>, field: string, at: Span): Val {
    const f = c.def.fields.find((x) => x.name.toLowerCase() === field.trim().toLowerCase());
    if (f) return f.get(c.row) ?? '';
    const names = c.def.fields.map((x) => x.name);
    throw this.codeErr('collection.field-unknown', at, { a: article(c.def.item) === 'an' ? 'An' : 'A', item: c.def.item, name: field.trim(), fields: listText(names, 12) }, { suggestions: nearest(field.trim(), names) });
  }

  /** Elements whose meaning does not change while the script is compiled: no `it`, no variable, no fact of the row of a loop. */
  protected isStatic(e: Elements): boolean {
    switch (e.k) {
      case 'query':
        return !(e.subs ?? []).some((x) => x.fact || this.lookup(x.name.toLowerCase()) !== undefined);
      case 'set':
      case 'everything':
      case 'gids':
        return true;
      case 'except':
        return this.isStatic(e.of);
      case 'narrow':
        return this.ctx === null && (e.base === null || this.isStatic(e.base));
      default:
        return false;
    }
  }

  /**
   * A warning when the elements of a statement match nothing in the open model, so the statement does nothing. Only for elements that
   * are the same in every pass (not `it`, not a variable) and only with a model. A criteria that names a column the model does not have
   * says so (`clas`, did you mean `class`).
   */
  warnNoMatch(target: Elements, done: string, stmt: string, code: string): void {
    if (!this.opts.resolve || !this.isStatic(target)) return;
    let ids: string[];
    try {
      ids = this.idsOf(target, 'listed');
    } catch {
      return;
    }
    if (ids.length > 0) return;
    const q = target.k === 'query' ? target : undefined;
    const known = this.opts.fieldNames?.();
    if (q && known) {
      let cols: Array<{ name: string }> = [];
      try {
        cols = columnsOf(parseQuery(this.queryText(q)));
      } catch {
        cols = [];
      }
      const have = new Set(known.map((n) => n.toLowerCase()));
      const bad = cols.find((c) => !have.has(c.name.toLowerCase()) && !findColumn(c.name) && !c.name.includes('.'));
      if (bad) {
        const at = q.cols?.find((x) => x.name.toLowerCase() === bad.name.toLowerCase()) ?? target;
        const near = nearest(bad.name, known);
        const fix = typoFix(at, bad.name, near);
        this.codeWarn('select.field-unknown', at, { name: bad.name, stmt, best: fix?.[0]?.text ?? '', list: listText(known.filter((n) => !n.includes('.')), 8) }, { suggestions: near, ...(fix ? { fix } : {}) });
        return;
      }
    }
    this.codeWarn(code, target, { done, stmt });
  }

  /** The parameters of a `run` against the schema of the operator: an unknown name first, then a missing one, then a value of the wrong kind. */
  protected checkRunParams(s: Extract<Stmt, { kind: 'run' }>, schema: OpSchema, params: OpParams): { ok: true; params: OpParams } {
    const props = schema.properties ?? {};
    const names = Object.keys(props);
    const list = names.length ? `The parameters are ${listText(names)}.` : 'It takes no parameters.';
    const argSpan = (a: (typeof s.args)[number]): Span => ({ line: a.nameSpan.line, col: a.nameSpan.col, end: Math.max(a.value.end, a.nameSpan.end) });
    if (schema.additionalProperties !== true && (schema.properties || schema.type === 'object')) {
      for (const a of s.args) {
        if (props[a.name]) continue;
        const near = nearest(a.name, names);
        const fix = typoFix(a.nameSpan, a.name, near);
        throw this.codeErr('op.param-unknown', a.nameSpan, { name: a.name, op: s.op, list, best: fix?.[0]?.text ?? '' }, { suggestions: near, ...(fix ? { fix } : {}) }).with({ resolving: { kind: 'operator', schema: '/additionalProperties', keyword: 'additionalProperties' } });
      }
    }
    for (const k of schema.required ?? []) {
      if (params[k] === undefined) throw this.codeErr('op.param-missing', s.opSpan, { name: k, op: s.op, others: names.length > 1 ? ` The parameters are ${listText(names)}.` : '' }).with({ resolving: { kind: 'operator', schema: '/required', keyword: 'required' } });
    }
    const checked = checkParams(schema, params);
    if (checked.ok) return checked;
    // the fault reads `path: what is wrong`; the path starts with the parameter it is about
    const m = /^(.*?): (.*)$/.exec(checked.message);
    const path = m?.[1] ?? '';
    const rest = m?.[2] ?? checked.message;
    const name = /^[^.[]+/.exec(path)?.[0] ?? path;
    const arg = s.args.find((a) => a.name === name);
    const at = arg ? argSpan(arg) : s.opSpan;
    const typed = /^expected (\w+), got (\w+)$/.exec(rest);
    if (typed && path === name) {
      const want = ({ integer: 'a whole number', number: 'a number', string: 'text', boolean: 'yes or no', array: 'a list', object: 'a record', null: 'empty' } as Record<string, string>)[typed[1]!] ?? typed[1]!;
      const v = params[name];
      const got = typeof v === 'string' ? `the text "${v}"` : typeof v === 'number' ? `the number ${fmt(v)}` : typeof v === 'boolean' ? `${v ? 'yes' : 'no'}` : `${typed[2]}`;
      const sample = ({ integer: '3', number: '1.5', string: '"text"', boolean: 'yes' } as Record<string, string>)[typed[1]!] ?? '...';
      throw this.codeErr('op.param-type', at, { name: path, want, got, op: s.op, sample }).with({ resolving: { kind: 'operator', schema: schemaPointer(path), keyword: 'type' } });
    }
    const problem = /^(must|longer|more|not a)/.test(rest) ? (rest.startsWith('not a') ? `is ${rest}` : rest) : `: ${rest}`;
    throw this.codeErr('op.param-invalid', at, { name: path, problem: problem.startsWith(':') ? problem : ` ${problem}`, op: s.op }).with({ resolving: { kind: 'operator', schema: schemaPointer(path), keyword: faultKeyword(rest) } });
  }

  /** The rows whose fields pass the criteria of a `where` (the criteria language over the fields of the collection). */
  protected filterRows<T>(def: CollectionDef, rows: T[], where: Extract<Elements, { k: 'query' }>): T[] {
    const field = (name: string): CollectionDef['fields'][number] | undefined => def.fields.find((f) => f.name.toLowerCase() === name.toLowerCase());
    const fieldNames = def.fields.map((f) => f.name);
    const text = this.queryText(where);
    let comp: { test(row: number): boolean };
    try {
      const expr = parseQuery(text);
      for (const col of columnsOf(expr)) {
        if (field(col.name)) continue;
        const at = where.cols?.find((x) => x.name.toLowerCase() === col.name.toLowerCase()) ?? where;
        throw this.codeErr('collection.field-unknown', at, { a: article(def.item) === 'an' ? 'An' : 'A', item: def.item, name: col.name, fields: listText(fieldNames, 12), best: nearest(col.name, fieldNames)[0] ?? '' }, { suggestions: nearest(col.name, fieldNames), ...(typoFix(at, col.name, nearest(col.name, fieldNames)) ? { fix: typoFix(at, col.name, nearest(col.name, fieldNames))! } : {}) });
      }
      const table: QueryTable = { size: rows.length, accessor: (name) => { const f = field(name); return f ? (r) => f.get(rows[r]) : null; } };
      comp = compileQuery(expr, table);
    } catch (e) {
      if (e instanceof ScriptError) throw e;
      throw this.err(`In the criteria: ${e instanceof Error ? e.message : String(e)}.`, where);
    }
    return rows.filter((_, i) => comp.test(i));
  }

  /** The generic loop over a collection (A.7). */
  protected forEachIn(s: Extract<Stmt, { kind: 'forEachIn' }>, t: number): number {
    return this.runLoop(this.prepareForEachIn(s, t), s.body, t);
  }
  protected prepareForEachIn(s: Extract<Stmt, { kind: 'forEachIn' }>, t: number): LoopPlan {
    const found = findCollection(s.collection);
    if (!found) throw this.err(`I do not know the collection \`${s.collection}\`.`, s);
    const def = found.hit.def;
    const ext = found.hit.ext;
    this.what = `repeat for each ${def.item}`;
    if (def.item === 'issue') {
      return this.prepareForEachIssue({ kind: 'forEachIssue', ...(s.where && 'parts' in s.where ? { where: s.where } : {}), ...(s.where && 'k' in s.where && s.where.k === 'query' ? { criteria: s.where } : {}), ...(s.order ? { order: s.order.by as 'nearest' } : {}), body: s.body, line: s.line, col: s.col, end: s.end }, t);
    }
    const field = (name: string): CollectionDef['fields'][number] | undefined => def.fields.find((f) => f.name.toLowerCase() === name.toLowerCase());
    const fieldNames = def.fields.map((f) => f.name);
    let rows: unknown[];
    if (def.source === 'elements') {
      const ids = this.idsOf(s.source!, 'listed');
      if (ids.length > this.lim.maxIterations) throw this.err(`These elements number ${ids.length}; a loop can run at most ${this.lim.maxIterations} times.`, s.source!, 'Narrow the elements with `where`, for example by storey or by name.');
      rows = ids;
    } else {
      this.pendingHit = false;
      const r = def.rows(this.facade());
      if (isPending(r) || this.pendingHit) {
        this.pendingHit = false;
        this.pendingInfo(ext.ns, def.plural);
        return { count: 0, bind: () => undefined, finish: () => undefined };
      }
      rows = [...r];
    }
    // where: the criteria over the fields of the collection
    if (s.where && 'k' in s.where && s.where.k === 'query') rows = this.filterRows(def, rows, s.where);
    // order
    const orderKey = s.order?.by ?? def.defaultOrder;
    if (orderKey) {
      const named = Object.entries(def.orders).find(([k]) => k.toLowerCase() === orderKey.toLowerCase());
      const f = field(orderKey);
      if (named) rows = named[1](rows, this.facade());
      else if (f) rows = this.sortBy(rows, (r) => f.get(r));
      else if (def.anyField) {
        const keyed = this.sortBy(rows, (r) => this.opts.elementField?.(r as string, orderKey) ?? null);
        if (rows.length > 0 && rows.every((r) => (this.opts.elementField?.(r as string, orderKey) ?? null) === null)) throw this.codeErr('collection.order-unknown', s.order!.span ?? s, { plural: def.plural, name: orderKey, item: def.item, orders: 'any column' }, {});
        rows = keyed;
      } else {
        const names = [...Object.keys(def.orders), ...fieldNames];
        throw this.codeErr('collection.order-unknown', s.order!.span ?? s, { plural: def.plural, name: orderKey, item: def.item, orders: listText(Object.keys(def.orders)) }, { suggestions: nearest(orderKey, names) });
      }
      if (s.order?.desc) rows = [...rows].reverse();
    }
    if (rows.length > this.lim.maxIterations) {
      const tf = def.fields.find((x) => x.kind === 'text');
      throw this.codeErr('collection.too-many', s, { count: rows.length, plural: def.plural, max: this.lim.maxIterations, example: `repeat for each ${def.item} in ${def.plural} where ${tf?.name ?? 'name'} = "..."` });
    }
    if (rows.length === 0) this.warn(`No ${def.item} matches, so the loop does not run.`, s.source ?? s);
    const nameKey = s.name?.toLowerCase();
    if (nameKey && RESERVED.has(nameKey)) throw this.err(`\`${s.name}\` is a word of the language and cannot be a name.`, s.nameSpan ?? s, 'Choose another name, like row or floor.');
    const savedCtx = this.ctx;
    const savedIndex = this.own('index');
    const savedName = nameKey ? this.own(nameKey) : undefined;
    return {
      count: rows.length,
      bind: (i) => {
        const row = rows[i]!;
        this.ctx = def.source === 'elements' ? { kind: 'element', gid: row as string } : { kind: 'row', def, row, ids: null };
        this.assign('index', i + 1);
        if (nameKey) this.assign(nameKey, def.label(row));
      },
      finish: () => {
        this.ctx = savedCtx;
        this.restore('index', savedIndex);
        if (nameKey) this.restore(nameKey, savedName);
      },
    };
  }

  /** Stable sort by a value; text in natural order, NULL last. */
  protected sortBy(rows: unknown[], get: (row: unknown) => string | number | boolean | null): unknown[] {
    return rows
      .map((r, i) => ({ r, i, v: get(r) }))
      .sort((a, b) => {
        if (a.v === null || b.v === null) return a.v === b.v ? a.i - b.i : a.v === null ? 1 : -1;
        if (typeof a.v === 'number' && typeof b.v === 'number') return a.v - b.v || a.i - b.i;
        return String(a.v).localeCompare(String(b.v), 'en', { numeric: true, sensitivity: 'base' }) || a.i - b.i;
      })
      .map((x) => x.r);
  }

  /** One round of a loop body; `exit repeat` stops the loop, `next repeat` goes on with the next round (the time reached is kept). */
  protected prepareRepeat(n: number): LoopPlan {
    const saved = this.own('index');
    return { count: n, bind: (i) => this.assign('index', i + 1), finish: () => this.restore('index', saved) };
  }

  /** A loop worked out, ready to run its body `count` times: `bind(i)` sets the loop's names for pass `i`, `finish` puts them back. The film compiler (`runLoop`) and the task runner (async) share it. */
  protected runLoop(plan: LoopPlan, body: readonly Stmt[], t: number): number {
    try {
      for (let i = 0; i < plan.count; i++) {
        plan.bind(i);
        const r = this.iterate(body, t);
        t = r.t;
        if (r.stop) break;
      }
    } finally {
      plan.finish();
    }
    return t;
  }

  protected iterate(body: readonly Stmt[], t: number): { t: number; stop: boolean } {
    try {
      return { t: this.seq(body, t), stop: false };
    } catch (e) {
      if (e instanceof LoopSignal) return { t: e.t, stop: e.kind === 'exit' };
      throw e;
    }
  }

  protected forEachChunk(s: Extract<Stmt, { kind: 'forEachChunk' }>, t: number): number {
    return this.runLoop(this.prepareChunk(s), s.body, t);
  }
  protected prepareChunk(s: Extract<Stmt, { kind: 'forEachChunk' }>): LoopPlan {
    const key = s.name.toLowerCase();
    if (RESERVED.has(key)) throw this.err(`\`${s.name}\` is a word of the language and cannot be a name.`, s.nameSpan, 'Choose another name, like v or floor.');
    const items = chunksOf(fmtVal(this.evaluate(s.list)), s.unit);
    if (items.length > this.lim.maxIterations) throw this.err(`The text has ${items.length} ${CHUNK_NAME[s.unit]}s; a loop can run at most ${this.lim.maxIterations} times.`, s.list, 'Use a shorter list.');
    if (items.length === 0 && this.mode !== 'check') this.warn(`The text has no ${CHUNK_NAME[s.unit]}s, so the loop does not run.`, s.list);
    const savedName = this.own(key);
    const savedIndex = this.own('index');
    return {
      count: items.length,
      bind: (i) => {
        this.assign(key, items[i]!);
        this.assign('index', i + 1);
      },
      finish: () => {
        this.restore(key, savedName);
        this.restore('index', savedIndex);
      },
    };
  }

  /** `repeat for each v in L` / `repeat for each k, v in R`. */
  protected prepareValLoop(s: Extract<Stmt, { kind: 'forEachVal' }>): LoopPlan {
    for (const nm of [{ name: s.name, span: s.nameSpan }, ...(s.key ? [s.key] : [])]) {
      if (RESERVED.has(nm.name.toLowerCase())) throw this.err(`\`${nm.name}\` is a word of the language and cannot be a name.`, nm.span, 'Choose another name, like v or row.');
    }
    const v = this.evaluate(s.list);
    let entries: Array<[Val, Val]>;
    if (isList(v)) entries = v.map((x, i) => [i + 1, x]);
    else if (isRec(v)) entries = [...v.entries()];
    else throw this.fnFail(new FnError(`\`repeat for each\` needs a list or a record, and this is ${typeName(v)}.`, typeof v === 'string' ? `For the pieces of a text write repeat for each item ${s.name} in ...; to make a list of them: split(text, ",").` : 'Make a list with [1, 2, 3] or list(...).', 'list.not-a-list', { what: '`repeat for each`', got: typeName(v) }), s.list);
    if (entries.length > this.lim.maxIterations) throw this.err(`The list has ${entries.length} ${this.items(entries.length)}; a loop can run at most ${this.lim.maxIterations} times.`, s.list, 'Use `items 1 to 100 of` to take a part of it.');
    if (entries.length === 0 && this.mode !== 'check') this.warn('The list has no items, so the loop does not run.', s.list);
    const key = s.name.toLowerCase();
    const kkey = s.key?.name.toLowerCase();
    const savedName = this.own(key);
    const savedKey = kkey ? this.own(kkey) : undefined;
    const savedIndex = this.own('index');
    return {
      count: entries.length,
      bind: (i) => {
        this.assign(key, entries[i]![1]);
        if (kkey) this.assign(kkey, entries[i]![0]);
        this.assign('index', i + 1);
      },
      finish: () => {
        this.restore(key, savedName);
        if (kkey) this.restore(kkey, savedKey);
        this.restore('index', savedIndex);
      },
    };
  }

  /** `put v into item 3 of L`, `put v into the status of R`, `append`, `prepend`, `insert`, `delete`: a list or record in a name is replaced by a changed copy. */
  protected change(s: Extract<Stmt, { kind: 'change' }>): void {
    const name = s.target.name;
    const key = name.toLowerCase();
    if (RESERVED.has(key)) throw this.err(`\`${name}\` is a word of the language and cannot be a name.`, s.target.nameSpan, 'Choose another name, like ids or row.');
    if (this.lookup(key) === undefined && !CONSTANTS.has(key) && this.simValue(key) === undefined) {
      if (this.poisoned.has(key)) throw new PoisonError();
      const dym = didYouMean(name, this.names());
      throw this.err(`I do not know the name \`${name}\`.`, s.target.nameSpan, dym || `Start it with put [] into ${name} (a list) or put {} into ${name} (a record).`);
    }
    const root = this.evaluate({ k: 'var', name, ...s.target.nameSpan });
    const value = s.value ? this.evaluate(s.value) : undefined;
    const at = s.at ? this.listIndex(s.at) : undefined;
    if (value !== undefined && s.target.steps.length + 1 + depthOf(value) > LIST_LIMITS.depth) throw this.fnFail(new FnError(`Lists and records can be nested at most ${LIST_LIMITS.depth} deep.`, 'Flatten the value: keep the inner list in its own name.', 'list.too-deep', { max: LIST_LIMITS.depth }), s.value!);
    this.assign(key, this.edit(root, s.target.steps, 0, s, value, at, name));
  }

  /** The value `cur` with the change of `s` made `steps[i..]` deep inside it. */
  private edit(cur: Val, steps: readonly PlaceStep[], i: number, s: Extract<Stmt, { kind: 'change' }>, value: Val | undefined, at: number | undefined, name: string): Val {
    const need = (want: 'a list' | 'a record', span: Span): never => {
      throw this.codeErr('list.change-type', span, { name, got: typeName(cur), want });
    };
    if (i === steps.length) {
      // append, prepend and insert act on the list itself
      if (!isList(cur)) return need('a list', s.target.nameSpan);
      if (cur.length + 1 > LIST_LIMITS.items) throw this.fnFail(tooLong(cur.length + 1), s);
      if (s.op === 'append') return [...cur, value!];
      if (s.op === 'prepend') return [value!, ...cur];
      // insert: at 1 is the front, at the length + 1 the end, -1 puts it before the last item
      const n = at!;
      if (n === 0 || n > cur.length + 1 || n < -cur.length) throw this.codeErr('list.index-range', s.at!, { index: n, count: cur.length, items: this.items(cur.length) });
      const p = n < 0 ? cur.length + n : n - 1;
      return [...cur.slice(0, p), value!, ...cur.slice(p)];
    }
    const step = steps[i]!;
    const last = i === steps.length - 1 && (s.op === 'put' || s.op === 'delete');
    if (step.k === 'item') {
      if (!isList(cur)) return need('a list', step);
      const idx = this.listIndex(step.index);
      const p = idx === 0 ? null : placeOf(idx, cur.length);
      if (p === null) throw this.codeErr('list.index-range', step.index, { index: idx, count: cur.length, items: this.items(cur.length) });
      if (last && s.op === 'delete') return cur.filter((_, k) => k !== p);
      return cur.map((x, k) => (k !== p ? x : last ? value! : this.edit(x, steps, i + 1, s, value, at, name)));
    }
    if (!isRec(cur)) return need('a record', step);
    const fname = fmtVal(this.evaluate(step.key));
    const k = recKey(cur, fname);
    const out = new Map(cur);
    if (last && s.op === 'delete') {
      if (!cur.has(k) && this.mode === 'film') this.codeWarn('list.field-missing', step, { name: fname, list: [...cur.keys()].slice(0, 8).join(', ') || '(none)' });
      out.delete(k);
      return out;
    }
    if (last) out.set(k, value!);
    else {
      if (!cur.has(k)) throw this.fnFail(new FnError(`The record has no field \`${fname}\`.`, `Make it first: put [] into the ${fname} of ${name}.`, 'list.field-unknown', { name: fname, list: [...cur.keys()].slice(0, 8).join(', ') || '(none)' }), step);
      out.set(k, this.edit(cur.get(k)!, steps, i + 1, s, value, at, name));
    }
    if (out.size > LIST_LIMITS.keys) throw this.fnFail(new FnError(`A record can hold at most ${LIST_LIMITS.keys} fields (this one has ${out.size}).`, 'Use a list of records instead of one record with a field for each row.', 'list.too-many-keys', { max: LIST_LIMITS.keys, n: out.size }), step);
    return out;
  }

  protected repeatWith(s: Extract<Stmt, { kind: 'repeatWith' }>, t: number): number {
    return this.runLoop(this.prepareRepeatWith(s), s.body, t);
  }
  protected prepareRepeatWith(s: Extract<Stmt, { kind: 'repeatWith' }>): LoopPlan {
    const key = s.name.toLowerCase();
    if (RESERVED.has(key)) throw this.err(`\`${s.name}\` is a word of the language and cannot be a name.`, s.nameSpan, 'Choose another name, like i or floor.');
    const a = this.num(s.from);
    const b = this.num(s.to);
    const step = s.by ? this.num(s.by) : 1;
    if (!(step > 0)) throw this.err(`The step after \`by\` must be more than 0 (it is ${fmt(step)}).`, s.by ?? s, s.down ? 'Counting down is written `down to`; the step is how much to take off each time.' : 'To count down, write `down to`.');
    const count = s.down ? (a >= b ? Math.floor((a - b) / step + 1e-9) + 1 : 0) : a <= b ? Math.floor((b - a) / step + 1e-9) + 1 : 0;
    if (count > this.lim.maxIterations) throw this.err(`A loop can run at most ${this.lim.maxIterations} times (this one would run ${count}).`, s.to, 'Count a smaller range, or use a bigger `by`.');
    if (count === 0) this.warn(`This loop counts ${s.down ? 'down' : 'up'} from ${fmt(a)} to ${fmt(b)}, so it does not run.`, s.to, s.down ? 'Counting down needs the first value to be the larger one.' : 'To count down, write `down to`.');
    const saved = this.own(key);
    return { count, bind: (k) => this.assign(key, s.down ? a - k * step : a + k * step), finish: () => this.restore(key, saved) };
  }

  // ---- handlers and functions

  /** Find the definitions of the script, wherever they stand: a call may come before its definition. */
  hoist(program: Program): void {
    for (const s of program.body) {
      if (s.kind !== 'def') continue;
      const key = s.name.toLowerCase();
      const what = s.form === 'on' ? 'handler' : 'function';
      if (RESERVED.has(key) || STATEMENT_WORDS.includes(key as never)) {
        this.report(this.err(`\`${s.name}\` is a word of the language and cannot name a ${what}.`, s.nameSpan, 'Choose another name, like showFloor or double.'));
        continue;
      }
      const prev = this.defs.get(key);
      if (prev) {
        this.report(this.err(`\`${s.name}\` is already defined on line ${prev.line}.`, s.nameSpan, 'Give each handler and function its own name.'));
        continue;
      }
      const seen = new Set<string>();
      for (const p of s.params) {
        const pk = p.name.toLowerCase();
        if (RESERVED.has(pk)) this.report(this.err(`\`${p.name}\` is a word of the language and cannot be a parameter.`, p.span, 'Choose another name.'));
        else if (seen.has(pk)) this.report(this.err(`The parameter \`${p.name}\` is listed twice.`, p.span));
        seen.add(pk);
      }
      this.defs.set(key, s);
      const shadow = findStatement(key);
      if (shadow && !isAmbiguous(shadow)) this.codeWarn('name.shadows-statement', s.nameSpan, { name: s.name, usage: shadow.def.usage });
    }
    for (const s of program.body) {
      if (s.kind !== 'useExt' || !this.opts.library?.(s.ext)) continue;
      this.codeWarn('ext.use-word-is-library', s.extSpan, { name: s.ext }, { fix: [{ line: s.extSpan.line, col: s.extSpan.col, end: s.extSpan.end, text: `"${s.ext}"` }] });
    }
    for (const s of program.body) {
      if (s.kind !== 'check') continue;
      const key = s.rule.toLowerCase();
      const prev = this.checkDecls.get(key);
      if (prev) this.report(this.codeErr('check.duplicate', s.ruleSpan, { name: s.rule, line: prev.line }));
      else this.checkDecls.set(key, { name: s.rule, line: s.line });
    }
    for (const s of program.body) if (s.kind === 'param') this.declareParam(s);
    this.checkGivenParams();
    for (const s of program.body) {
      if (s.kind !== 'use') continue;
      try {
        this.useLibrary(s.library, s, this.opts.name ? [this.opts.name.trim().toLowerCase()] : []);
      } catch (e) {
        if (!(e instanceof ScriptError)) throw e;
        this.report(e);
      }
    }
  }

  // ---- parameters

  protected given(): Map<string, ParamValue> {
    return new Map(Object.entries(this.opts.params ?? {}).map(([k, v]) => [k.trim().toLowerCase(), v]));
  }
  protected readonly declared = new Set<string>();

  protected declareParam(s: Extract<Stmt, { kind: 'param' }>): void {
    const key = s.name.toLowerCase();
    if (RESERVED.has(key) || key === 'it' || key === 'index') {
      this.report(this.err(`\`${s.name}\` is a word of the language and cannot be a parameter name.`, s.nameSpan, 'Choose another name, like floor or pause.'));
      return;
    }
    if (this.declared.has(key)) {
      this.report(this.err(`The parameter \`${s.name}\` is declared twice.`, s.nameSpan, 'Give each parameter its own name.'));
      return;
    }
    this.declared.add(key);
    const kind = s.default.k === 'str' ? 'text' : s.default.k === 'num' ? 'number' : 'yesno';
    let value: ParamValue = s.default.v;
    const g = this.given().get(key);
    if (g !== undefined) {
      try {
        value = this.coerceParam(s, kind, g);
      } catch (e) {
        if (!(e instanceof ScriptError)) throw e;
        this.report(e);
      }
    }
    this.frames[0]!.set(key, value);
    this.paramInfos.push({ name: s.name, kind, default: s.default.v, value, line: s.line, col: s.col, end: s.end });
  }

  protected coerceParam(s: Extract<Stmt, { kind: 'param' }>, kind: 'text' | 'number' | 'yesno', g: ParamValue): ParamValue {
    const shown = typeof g === 'string' ? `"${g}"` : String(g);
    if (kind === 'text') return typeof g === 'string' ? g : fmtVal(g);
    if (kind === 'number') {
      const v = typeof g === 'number' ? g : typeof g === 'string' && g.trim() !== '' ? Number(g) : NaN;
      if (!Number.isFinite(v)) throw this.err(`The parameter \`${s.name}\` is a number, but the value given is ${shown}.`, s, `Give a number, like ${s.name}=${fmt(s.default.v as number)}.`);
      return v;
    }
    if (typeof g === 'boolean') return g;
    const l = String(g).trim().toLowerCase();
    if (['yes', 'true', 'on', '1'].includes(l)) return true;
    if (['no', 'false', 'off', '0'].includes(l)) return false;
    throw this.err(`The parameter \`${s.name}\` is a yes/no value, but the value given is ${shown}.`, s, `Give yes or no, like ${s.name}=yes.`);
  }

  protected checkGivenParams(): void {
    for (const [k, v] of this.opts.params ? Object.entries(this.opts.params) : []) {
      if (this.declared.has(k.trim().toLowerCase())) continue;
      void v;
      const names = this.paramInfos.map((p) => p.name);
      const dym = didYouMean(k, names);
      this.warn(`The script has no parameter named "${k}", so the value is ignored.`, { line: 1, col: 1, end: 2 }, dym || (names.length ? `It declares: ${names.join(', ')}.` : `It declares none; add a line like: param ${k} default "value".`));
    }
  }

  // ---- libraries (`use "Name"`)

  protected useLibrary(nameText: Text, site: Span, chain: string[]): void {
    const name = nameText.v;
    const key = name.trim().toLowerCase();
    if (chain.includes(key)) {
      throw this.err(`The scripts use each other in a circle: ${[...chain, key].map((n) => `"${n}"`).join(' -> ')}.`, site, 'A library cannot `use` a script that uses it. Move what both need into a third script.');
    }
    if (this.libsDone.has(key)) return;
    const get = this.opts.library;
    if (!get) throw this.err(`\`use "${name}"\` needs the saved scripts, which are not available here.`, site, 'Run the script in the viewer (Script tab), or give the compiler a `library` function; the command line takes --use-dir.');
    const text = get(name);
    if (text === null || text === undefined) {
      const ext = extension(key);
      if (ext && !ext.hidden) {
        const raw = { line: nameText.line, col: nameText.col, end: nameText.end };
        throw this.codeErr('ext.use-string-is-extension', raw, { name: name.trim(), usage: ext.options?.[0]?.usage ?? `use ${ext.ns}` }, { fix: [{ ...raw, text: name.trim() }] });
      }
      const names = this.opts.libraryNames?.() ?? [];
      const near = nearest(name, names);
      throw this.err(`There is no saved script named "${name}" to use.`, site, near.length ? `Did you mean ${near.map((n) => `"${n}"`).join(' or ')}?` : names.length ? `The saved scripts are ${names.slice(0, 6).map((n) => `"${n}"`).join(', ')}.` : 'Save the library script first (Script tab, Save), then run this one.');
    }
    this.libsDone.add(key);
    const parsed = parseScript(text);
    const bad = parsed.errors.find((e) => e.severity === 'error');
    if (bad) throw this.err(`The library "${name}" has an error on line ${bad.line}: ${bad.message}`, site, 'Open that script and fix it first.');
    const next = [...chain, key];
    for (const s of parsed.program.body) if (s.kind === 'use') this.useLibrary(s.library, site, next);
    for (const s of parsed.program.body) {
      if (s.kind !== 'def') continue;
      const dk = s.name.toLowerCase();
      const what = s.form === 'on' ? 'handler' : 'function';
      if (RESERVED.has(dk) || STATEMENT_WORDS.includes(dk as never)) {
        this.report(this.err(`The library "${name}" defines the ${what} \`${s.name}\`, which is a word of the language.`, site));
        continue;
      }
      const prev = this.defs.get(dk);
      if (prev) {
        const from = this.defLib.get(prev);
        this.warn(from ? `The ${what} \`${s.name}\` is in the library "${from.name}" and in "${name}"; the first is used.` : `The ${what} \`${s.name}\` is defined in this script (line ${prev.line}) and in the library "${name}"; the script's own is used.`, site);
        continue;
      }
      this.defs.set(dk, s);
      this.defLib.set(s, { name, site });
    }
  }

  /** Warn about handlers and functions nothing calls (their body is checked only where it runs). */
  finish(): void {
    // A script that uses issues shows their pins, as if it began with `show issues` (a later `hide issues` still works).
    if (this.issuesNow && this.issueUse) this.cues.unshift({ kind: 'overlays', at: 0, dur: 0, issues: true, line: this.issueUse.line });
    for (const [key, d] of this.defs) {
      if (!this.called.has(key) && !this.defLib.has(d)) this.warn(`The ${d.form === 'on' ? 'handler' : 'function'} \`${d.name}\` is never ${d.form === 'on' ? 'called' : 'used'}, so it does nothing (its lines are not checked either).`, d.nameSpan);
    }
  }

  /** Run a handler (its statements from time `t`) or a function (a value). The arguments are worked out in the caller's frame. */
  protected call(name: string, argNodes: Num[], at: Span, want: 'on' | 'function', t: number): { t: number; value: Val | undefined } {
    const { def, errorsBefore } = this.beginCall(name, argNodes, at, want);
    let value: Val | undefined;
    let returned = false;
    try {
      t = this.seq(def.body, t);
    } catch (e) {
      if (!(e instanceof ReturnSignal)) throw e;
      value = e.value;
      returned = true;
      if (e.t !== undefined) t = e.t;
    } finally {
      this.endCall();
    }
    if (want === 'function' && value === undefined) {
      // an error inside already says why there is no value; otherwise the function ran off its end
      if (this.diags.length === errorsBefore && !returned) throw this.err(`The function \`${def.name}\` ended without giving a value back.`, at, `Finish every path of it with \`return <value>\` (line ${def.line} is where it starts).`);
      value = 0;
    }
    return { t, value };
  }

  /** Check a call, work its arguments out in the caller's frame and enter the frame of the handler or function; `endCall` leaves it. */
  protected beginCall(name: string, argNodes: Num[], at: Span, want: 'on' | 'function'): { def: DefStmt; errorsBefore: number } {
    const key = name.toLowerCase();
    const def = this.defs.get(key);
    const word = want === 'on' ? 'handler' : 'function';
    if (!def) {
      const near = didYouMean(name, [...[...this.defs.values()].filter((d) => d.form === want).map((d) => d.name), ...(want === 'function' ? BUILTIN_FUNCTIONS : [])]);
      throw this.err(`I do not know the ${word} \`${name}\`.`, at, near || `Define it with \`${want === 'on' ? 'on' : 'function'} ${name} ... end ${name}\`.`);
    }
    const plist = def.params.map((p) => p.name).join(', ');
    if (def.form !== want) {
      throw this.err(
        want === 'function' ? `\`${def.name}\` is a handler, not a function: it cannot be used in an expression.` : `\`${def.name}\` is a function: it gives back a value, so use it in an expression.`,
        at,
        want === 'function' ? `Call a handler as a statement: ${def.name}${plist ? ` ${plist}` : ''}.` : `For example: put ${def.name}(${plist}) into result.`,
      );
    }
    if (argNodes.length !== def.params.length) {
      const n = def.params.length;
      throw this.err(`\`${def.name}\` takes ${n === 0 ? 'no values' : `${n} value${n === 1 ? '' : 's'} (${plist})`}, but this call gives ${argNodes.length}.`, at, want === 'on' ? `Write: ${def.name}${plist ? ` ${plist}` : ''}.` : `Write: ${def.name}(${plist}).`);
    }
    const args = argNodes.map((a) => this.evaluate(a));
    if (this.callStack.length >= this.lim.maxCallDepth) {
      throw this.err(`\`${def.name}\` is called ${this.lim.maxCallDepth} levels deep and this is one more: it seems to call itself without end.`, at, 'A recursive call needs an `if` that stops it, for example: if n > 0 then ...');
    }
    const frame = new Map<string, Val>();
    def.params.forEach((p, i) => frame.set(p.name.toLowerCase(), args[i]!));
    this.called.add(key);
    const errorsBefore = this.diags.length;
    const lib = this.defLib.get(def);
    const caller = this.libStack[this.libStack.length - 1];
    this.pushFrame(frame);
    this.callStack.push({ name: def.name, line: at.line });
    this.libStack.push(lib ? { name: lib.name, at: caller ? caller.at : at } : null);
    return { def, errorsBefore };
  }
  protected endCall(): void {
    this.popFrame();
    this.callStack.pop();
    this.libStack.pop();
  }

  protected callFunction(n: Extract<Num, { k: 'call' }>): Val {
    const key = n.name.toLowerCase();
    const canon = BUILTIN_LOOKUP.get(key);
    if (!this.defs.has(key) && canon) return this.builtin(canon, n);
    return this.call(n.name, n.args, n, 'function', 0).value!;
  }

  /** The built-in maths functions: they work on numbers and give a number. */
  protected builtin(name: string, n: Extract<Num, { k: 'call' }>): Val {
    const argc = (min: number, max: number, usage: string): void => {
      if (n.args.length < min || n.args.length > max) throw this.err(`\`${name}\` is written ${usage}, but this call gives ${n.args.length} value${n.args.length === 1 ? '' : 's'}.`, n);
    };
    const finite = (v: number, at: Span): number => {
      if (!Number.isFinite(v)) throw this.err('This number is too large.', at);
      return v;
    };
    const arg = (i: number): number => this.num(n.args[i]!);
    const extra = (EXTRA_FUNCTIONS as Record<string, readonly [number, number, string]>)[name];
    if (extra) {
      argc(extra[0], extra[1], extra[2]);
      const args = n.args.map((a) => this.evaluate(a));
      try {
        return callExtra(name, args, () => this.todayValue(n));
      } catch (e) {
        if (e instanceof FnError) throw this.err(e.message, n, e.hint);
        throw e;
      }
    }
    const listFn = (LIST_FUNCTIONS as Record<string, readonly [number, number, string]>)[name];
    if (listFn) {
      argc(listFn[0], listFn[1], listFn[2]);
      const args = n.args.map((a) => this.evaluate(a));
      try {
        return callList(name, args);
      } catch (e) {
        if (e instanceof FnError) throw this.fnFail(e, n);
        throw e;
      }
    }
    switch (name) {
      case 'round': {
        argc(1, 2, 'round(x) or round(x, digits)');
        const x = arg(0);
        const d = n.args.length > 1 ? arg(1) : 0;
        if (!Number.isInteger(d) || d < 0 || d > 10) throw this.err(`The digits of \`round\` must be a whole number from 0 to 10 (it is ${fmt(d)}).`, n.args[1]!);
        const f = 10 ** d;
        return finite(Math.sign(x) * (Math.round(Number((Math.abs(x) * f).toPrecision(15))) / f), n);
      }
      case 'trunc':
        argc(1, 1, 'trunc(x)');
        return Math.trunc(arg(0));
      case 'floor':
        argc(1, 1, 'floor(x)');
        return Math.floor(arg(0));
      case 'ceil':
        argc(1, 1, 'ceil(x)');
        return Math.ceil(arg(0));
      case 'abs':
        argc(1, 1, 'abs(x)');
        return Math.abs(arg(0));
      case 'sqrt': {
        argc(1, 1, 'sqrt(x)');
        const x = arg(0);
        if (x < 0) throw this.err(`The square root of ${fmt(x)} is not a real number.`, n.args[0]!, 'sqrt needs 0 or more.');
        return Math.sqrt(x);
      }
      case 'min':
      case 'max': {
        argc(1, 64, `${name}(a, b, ...)`);
        if (n.args.length === 1) {
          // the smallest or largest of the items of a list
          const v = this.evaluate(n.args[0]!);
          if (isList(v)) {
            if (v.length === 0) throw this.err(`The list is empty, so it has no ${name === 'min' ? 'smallest' : 'largest'} item.`, n.args[0]!, 'Check it first: if count(list) > 0 then ...');
            const xs = v.map((x) => (typeof x === 'number' ? x : typeof x === 'string' && x.trim() !== '' ? Number(x) : NaN));
            const bad = xs.findIndex((x) => Number.isNaN(x));
            if (bad >= 0) throw this.codeErr('list.as-number', n.args[0]!, { what: writeVal(v[bad]!), got: typeName(v[bad]!) });
            return name === 'min' ? Math.min(...xs) : Math.max(...xs);
          }
          return this.numberOf(v, n.args[0]!);
        }
        const vs = n.args.map((_, i) => arg(i));
        return name === 'min' ? Math.min(...vs) : Math.max(...vs);
      }
      case 'number': {
        argc(1, 1, 'number(text)');
        const v = this.evaluate(n.args[0]!);
        const x = typeof v === 'number' ? v : typeof v === 'string' && v.trim() !== '' ? Number(v) : NaN;
        if (!Number.isFinite(x)) throw this.err(`${typeof v === 'string' ? `"${v}"` : typeName(v)} is not a number.`, n.args[0]!);
        return x;
      }
      default: {
        // random
        argc(0, 1, 'random() or random(n)');
        if (n.args.length === 0) return this.nextRandom();
        const top = arg(0);
        if (!Number.isInteger(top) || top < 1) throw this.err(`\`random(n)\` needs a whole number of 1 or more (it is ${fmt(top)}).`, n.args[0]!, 'random(6) gives 1 to 6; random() gives a number from 0 up to (not including) 1.');
        return 1 + Math.floor(this.nextRandom() * top);
      }
    }
  }

  // ---- tasks: what a film refuses and a task answers

  /** `today()`: films must be reproducible, so only a task (and its check) may read the clock. */
  protected todayValue(at: Span): string {
    if (this.mode === 'film') throw this.err('`today()` is not allowed in a film: a film must play the same every time.', at, 'Pass the date in as a parameter (param day default "2027-03-01"), or use a task (script task), which may read the date.');
    return todayText();
  }
  /** How the script is being run: `film` compiles it to a timeline, `check` is the editor's pass over a task, `live` runs it. */
  protected mode: 'film' | 'check' | 'live' = 'film';
  setMode(m: 'film' | 'check' | 'live'): void {
    this.mode = m;
  }
  /** `the result` and `the error`. A film has neither; the check reads empty text; the task runner gives the real ones. */
  protected taskName(key: string, at: Span): Val {
    if (this.mode === 'check') {
      this.touchedUnknown = true;
      return '';
    }
    throw this.err(`\`${key}\` exists only in a task.`, at, 'Make the script a task with `script task` as its first line; a film is worked out before it plays, so an operator has not run yet.');
  }
  /** `the <field> of the result`. */
  protected resultField(n: Extract<Num, { k: 'prop' }>): Val {
    return this.taskName((n.of as Extract<Num, { k: 'var' }>).name, n);
  }
  /** `the <field> of it` after `ask`, `answer` or `confirm`: a JSON text or `key: value` lines. */
  protected valueField(v: Val, field: string, at: Span): Val {
    void at;
    if (this.mode === 'check') this.touchedUnknown = true;
    if (isRec(v)) return this.fieldOf(v, field, at, false);
    return kvGet(fmtVal(v), field);
  }
  /** The result of an operator as the name `the result` reads it (set by the task runner). */
  protected jsonField(root: unknown, field: string): Val {
    return resultVal(jsonPath(root, field));
  }

  /** The next number of the seeded generator (mulberry32), 0 up to 1. The same script text gives the same numbers every time. */
  protected nextRandom(): number {
    this.rngState = (this.rngState + 0x6d2b79f5) >>> 0;
    let t = this.rngState;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }

  // ---- issue rounds

  protected issuesNow = false;
  get usesIssues(): boolean {
    return this.issuesNow;
  }
  protected issueUse: Span | null = null;
  protected issueIdx: { byGuid: Map<string, IssueRef>; byNumber: Map<number, IssueRef> } | null = null;
  protected walker: [number, number] | null = null;
  /** The level of the issue the walker stands at (null: not known yet). */
  protected walkerLevel: string | null = null;
  /** The simulated clock, seconds: real walking time at pace, examining and waiting; and the metres walked. The film itself may be sped up. */
  simClock = 0;
  walkedTotal = 0;
  /** `speed up N times`; null: fit a long round to about 100 seconds. */
  speed: number | null = null;
  /** `cut levels on|off|auto`: the 3D section box follows the level walked. */
  cut3d: 'on' | 'off' | 'auto' = 'auto';
  protected stairCache: Array<{ x: number; y: number; name?: string }> | null = null;
  protected simValue(key: string): Val | undefined {
    if (key === 'elapsed') return Math.round(this.simClock * 100) / 100;
    if (key === 'walked') return Math.round(this.walkedTotal * 100) / 100;
    return undefined;
  }
  protected stairs(): Array<{ x: number; y: number; name?: string }> {
    return (this.stairCache ??= this.opts.issues?.stairs?.() ?? []);
  }
  /** The stair, ramp or ladder passed between two points, the one that makes the way shortest; undefined without any. */
  protected viaStair(from: readonly [number, number], to: readonly [number, number]): [number, number] | undefined {
    let best: [number, number] | undefined;
    let bd = Infinity;
    for (const s of this.stairs()) {
      const d = planDistance(from, [s.x, s.y]) + planDistance([s.x, s.y], to);
      if (d < bd - 1e-9) { bd = d; best = [s.x, s.y]; }
    }
    return best;
  }
  /** The statuses the script has set so far, so that `the status of it` reads what the round has made of it. */
  protected readonly statusNow = new Map<string, string>();

  /** The issue source, or an error that says how to get one. Marks the script as one that shows the issue pins. */
  protected needIssues(at: Span): IssueSource {
    const src = this.opts.issues;
    if (!src) throw this.err('Issue statements need the issues of the open model, and there are none here.', at, 'Open a model with issues (the Issues tab), then run the script again.');
    this.issuesNow = true;
    this.issueUse ??= at;
    return src;
  }

  protected issueIndex(at: Span): NonNullable<Compiler['issueIdx']> {
    if (!this.issueIdx) {
      const list = this.needIssues(at).list();
      this.issueIdx = { byGuid: new Map(list.map((i) => [i.guid, i])), byNumber: new Map(list.map((i) => [i.number, i])) };
    }
    return this.issueIdx;
  }

  protected issueByGuid(guid: string, at: Span): IssueRef {
    const r = this.issueIndex(at).byGuid.get(guid);
    if (!r) throw this.err(`I do not know the issue ${guid}.`, at, 'Use `it` in `repeat for each issue`, or the number of a pin.');
    return r;
  }

  /** The issue an expression names: `it` in an issue loop, a pin number, or the guid as text. */
  protected issueOf(n: Num): IssueRef {
    if (n.k === 'var' && n.name.toLowerCase() === 'it') {
      if (this.ctx?.kind !== 'issue') throw this.err('`it` is not an issue here.', n, 'Use it inside `repeat for each issue`, or name the pin number: walk to issue 12.');
      return this.issueByGuid(this.ctx.guid, n);
    }
    const idx = this.issueIndex(n);
    const v = this.evaluate(n);
    if (typeof v === 'number') {
      const r = idx.byNumber.get(v);
      if (!r) throw this.err(`There is no issue with the pin number ${fmt(v)}.`, n, 'The numbers are the ones on the pins.');
      return r;
    }
    if (typeof v === 'string') {
      const r = idx.byGuid.get(v) ?? (/^\d+$/.test(v.trim()) ? idx.byNumber.get(Number(v)) : undefined);
      if (!r) throw this.err(`I do not know the issue "${v}".`, n, 'Give `it`, the number of a pin, or the guid of an issue.');
      return r;
    }
    throw this.err(`This is ${typeName(v)}, not an issue.`, n, 'Give `it` or the number of a pin.');
  }

  /** One fact of an issue; what the script set for the status wins over the real status. */
  protected issueFact(r: IssueRef, field: string): Val {
    const f = field.trim().toLowerCase();
    switch (f) {
      case 'title':
      case 'name':
        return r.title;
      case 'type':
        return r.type;
      case 'status':
        return this.statusNow.get(r.guid) ?? r.status;
      case 'number':
      case 'pin':
        return r.number;
      case 'priority':
        return r.priority;
      case 'level':
      case 'storey':
        return r.level;
      case 'guid':
      case 'globalid':
        return r.guid;
    }
    const v = this.opts.issues?.field?.(r.guid, field.trim()) ?? '';
    return typeof v === 'number' || typeof v === 'boolean' ? v : String(v);
  }

  protected forEachIssue(s: Extract<Stmt, { kind: 'forEachIssue' }>, t: number): number {
    return this.runLoop(this.prepareForEachIssue(s, t), s.body, t);
  }
  protected prepareForEachIssue(s: Extract<Stmt, { kind: 'forEachIssue' }>, t: number): LoopPlan {
    const src = this.needIssues(s);
    let items = src.list();
    if (s.criteria && s.criteria.k === 'query') items = this.filterRows(findCollection('issues')!.hit.def, items, s.criteria);
    if (s.where) {
      const q = this.text(s.where).trim();
      if (!src.filter) throw this.err('`where` needs the issue filter, which is not available here.', s.where);
      if (q !== '') {
        const r = src.filter(q);
        if (r.error) throw this.err(`The issue filter does not work: ${r.error}`, s.where, `Write it as in the Issues filter, for example "Type = 'Inspection' and Status = 'In progress'".`);
        const keep = new Set(r.guids);
        items = items.filter((i) => keep.has(i.guid));
      }
    }
    const start = this.walker ?? src.start?.() ?? null;
    let ordered: IssueRef[];
    if (s.order === 'route') {
      const pinned = items.filter((i) => i.x !== null && i.y !== null);
      const plan = planRoute(pinned.map((i) => ({ guid: i.guid, number: i.number, x: i.x!, y: i.y!, level: i.level, elevation: i.elevation })), { start, startElevation: src.startElevation?.() ?? null, stairs: this.stairs() });
      const byGuid = new Map(pinned.map((i) => [i.guid, i]));
      ordered = plan.order.map((i) => byGuid.get(i.guid)!);
      if (ordered.length) {
        const mins = Math.round(plan.seconds / 6) / 10;
        this.emit({ kind: 'log', at: t, dur: 0, text: `route: ${ordered.length} issues on ${plan.levels.length} level${plan.levels.length === 1 ? '' : 's'} (${plan.levels.map((l) => l || 'no level').join(', ')}), about ${Math.round(plan.distance)} m, ${mins} min walking at ${WALK_SPEED} m/s`, clock: this.simClock }, s);
      }
    } else ordered = orderIssues(items, (s.order ?? null) as Exclude<RoundOrder, 'route'> | null, start);
    if (ordered.length > this.lim.maxIterations) {
      throw this.err(`These issues number ${ordered.length}; a loop can run at most ${this.lim.maxIterations} times.`, s, 'Narrow them with `where`, for example by type, status or level.');
    }
    if (ordered.length === 0) this.warn('No issue with a pin matches, so the loop does not run.', s);
    const savedCtx = this.ctx;
    const savedIndex = this.own('index');
    return {
      count: ordered.length,
      bind: (i) => {
        this.ctx = { kind: 'issue', guid: ordered[i]!.guid };
        this.assign('index', i + 1);
      },
      finish: () => {
        this.ctx = savedCtx;
        this.restore('index', savedIndex);
      },
    };
  }

  protected pinOf(r: IssueRef, s: Span, what: string): [number, number] | null {
    if (r.x === null || r.y === null) {
      this.warn(`Issue ${r.number} has no pin, so it cannot ${what}.`, s, 'Place the pin of the issue first.');
      return null;
    }
    return [r.x, r.y];
  }

  protected tagOf(r: IssueRef): string {
    return `#${r.number} ${r.type}${r.type ? ' ' : ''}"${r.title}"`;
  }

  protected issueWalk(s: Extract<Stmt, { kind: 'issueWalk' }>, t: number): number {
    const r = this.issueOf(s.issue);
    const to = this.pinOf(r, s, 'be walked to');
    if (!to) return t;
    let speed: number | undefined;
    if (s.speed) {
      speed = this.num(s.speed);
      if (!(speed > 0) || speed > 30) throw this.err(`The pace ${fmt(speed)} metres per second is outside 0 to 30.`, s.speed, `A walking pace is about ${WALK_SPEED} metres per second.`);
    }
    const over = s.over ? this.secs(s.over, 0, 'The time') : undefined;
    const from = this.walker ?? this.opts.issues?.start?.() ?? to;
    // from one level to another the way goes by a stair, ramp or ladder when the model has one
    const via = this.walkerLevel !== null && this.walkerLevel !== r.level ? this.viaStair(from, to) : undefined;
    const metres = via ? planDistance(from, via) + planDistance(via, to) : planDistance(from, to);
    const w = walkTime(metres, { ...(speed !== undefined ? { speed } : {}), ...(over !== undefined ? { seconds: over } : {}) });
    if (t + w.seconds > this.lim.maxDuration) throw this.err(`The walk is longer than the limit of ${this.lim.maxDuration} seconds.`, s, 'Use a faster pace or `over N seconds`.');
    // the clock of the simulation is the real walking time, whatever the film does
    const real = metres < 1e-9 ? 0 : over !== undefined ? over : speed !== undefined ? metres / speed : metres / WALK_SPEED;
    this.emit({ kind: 'issueWalk', at: t, dur: w.seconds, ease: 'linear', guid: r.guid, from: [from[0], from[1]], to, ...(via ? { via } : {}), tag: this.tagOf(r), metres, real, clock: this.simClock, level: r.level, ...(this.walkerLevel !== null ? { levelFrom: this.walkerLevel } : {}), ...(this.cut3d !== 'auto' ? { cut3d: this.cut3d } : {}) }, s);
    this.simClock += real;
    this.walkedTotal += metres;
    this.walker = to;
    this.walkerLevel = r.level;
    this.issuesNow = true;
    return t + w.seconds;
  }

  protected issueFly(s: Extract<Stmt, { kind: 'issueFly' }>, t: number): number {
    const r = this.issueOf(s.issue);
    if (!this.pinOf(r, s, 'be flown to')) return t;
    const dur = this.secs(s.over, DEFAULT_SECONDS.fly, 'The time');
    this.emit({ kind: 'issueFly', at: t, dur, ease: 'inOut', guid: r.guid }, s);
    return t + dur;
  }

  protected issueExamine(s: Extract<Stmt, { kind: 'issueExamine' }>, t: number): number {
    const r = this.issueOf(s.issue);
    if (!this.pinOf(r, s, 'be examined')) return t;
    const dur = this.secs(s.for, DEFAULT_SECONDS.caption, 'The time');
    this.emit({ kind: 'issueExamine', at: t, dur, guid: r.guid, tag: this.tagOf(r), real: dur, clock: this.simClock }, s);
    this.simClock += dur;
    this.emit({ kind: 'caption', at: t, dur, title: `#${r.number} ${r.type}`.trim(), text: r.title }, s);
    return t + dur;
  }

  protected issueStatus(s: Extract<Stmt, { kind: 'issueStatus' }>, t: number): number {
    const r = this.issueOf(s.issue);
    const status = (s.complete ? 'Closed' : this.text(s.status!)).trim();
    if (status === '') throw this.err('The status is empty.', s, 'Write it like set status of issue it to "In progress".');
    this.emit({ kind: 'issueStatus', at: t, dur: 0, guid: r.guid, status, tag: this.tagOf(r), clock: this.simClock }, s);
    this.statusNow.set(r.guid, status);
    return t;
  }

  protected forEach(s: Extract<Stmt, { kind: 'forEach' }>, t: number): number {
    return this.runLoop(this.prepareForEach(s), s.body, t);
  }
  protected prepareForEach(s: Extract<Stmt, { kind: 'forEach' }>): LoopPlan {
    let items: Ctx[];
    if (s.each === 'set') {
      const names = this.opts.setNames?.();
      if (!names) throw this.err('`repeat for each set` needs the stored selection sets, which are not available here.', s, 'Open a model first.');
      items = names.map((name) => ({ kind: 'set' as const, name }));
    } else {
      const ref = this.ref(s.target!);
      const ids = this.opts.resolve?.(ref);
      if (!ids) throw this.err('`repeat for each element` needs the model to find the elements, and none is loaded.', s.target!, 'Open a model, then run the script again.');
      if (ids.length > this.lim.maxIterations) {
        throw this.err(`These elements number ${ids.length}; a loop can run at most ${this.lim.maxIterations} times.`, s.target!, 'Narrow the elements with `where`, for example by storey or by name.');
      }
      items = ids.map((gid) => ({ kind: 'element' as const, gid }));
    }
    if (s.each === 'set' && items.length > this.lim.maxIterations) {
      throw this.err(`There are ${items.length} selection sets; a loop can run at most ${this.lim.maxIterations} times.`, s.target ?? s, 'Delete sets you do not need, or loop over elements with `where` instead.');
    }
    if (items.length === 0) this.warn(s.each === 'set' ? 'There are no selection sets, so the loop does not run.' : 'No element matches, so the loop does not run.', s.target ?? s);
    const savedCtx = this.ctx;
    const savedIndex = this.own('index');
    return {
      count: items.length,
      bind: (i) => {
        this.ctx = items[i]!;
        this.assign('index', i + 1);
      },
      finish: () => {
        this.ctx = savedCtx;
        this.restore('index', savedIndex);
      },
    };
  }

  protected value(v: Value): number | boolean | string | number[] {
    switch (v.k) {
      case 'bool':
        return v.v;
      case 'str':
        return v.v;
      case 'word': {
        const n = this.lookup(v.text.toLowerCase());
        if (n !== undefined && isContainer(n)) {
          if (isList(n) && n.length > 0 && n.every((x) => typeof x === 'number')) return [...n] as number[];
          throw this.err(`\`${v.text}\` is ${typeName(n)}, and a setting takes a number, text, a yes/no or a list of numbers.`, v);
        }
        return n !== undefined ? (isUnknown(n) ? '' : isObj(n) ? n.name : n) : v.text;
      }
      case 'list': {
        const nums = v.items.map((n) => this.num(n));
        return nums.length === 1 ? nums[0]! : nums;
      }
    }
  }

  /** `set <path>` against the settings registry: the path the player gets (the params path of the setting), and the definition to check the value with. */
  protected settingPath(reg: FieldRegistry<SettingDef>, path: string, at: Span): { path: string; def?: SettingDef } {
    const lower = path.toLowerCase();
    const def = reg.get(path) ?? reg.list().find((d) => d.path.toLowerCase() === lower || (d.aliases ?? []).some((a) => a.toLowerCase() === lower));
    if (def) {
      if (!def.film) throw this.err(`\`${def.path}\` is a setting, but a film cannot change it.`, at, 'A film changes what you see while it plays and puts it back afterwards. Settings that are stored, or that belong to the page, are changed with settings.set or in the viewer.');
      const play = def.scriptPath ?? (def.backend.kind === 'params' ? def.backend.path : undefined);
      if (!play) throw this.err(`\`${def.path}\` cannot be set by a film.`, at);
      const given = path.toLowerCase();
      if (given !== def.path.toLowerCase()) {
        this.report(new ScriptError(`\`${path}\` is the old name of \`${def.path}\`.`, at.line, at.col, at.end, `Use \`${def.path}\`; the old name still works.`, { code: 'set.old-path', suggestions: [def.path], fix: { title: `Use ${def.path}`, edits: [{ line: at.line, col: at.col, end: at.end, text: def.path }] } }), 'warning');
      }
      return { path: play, def };
    }
    const known = this.opts.paramPaths;
    if (known?.some((k) => k.toLowerCase() === lower)) return { path: known.find((k) => k.toLowerCase() === lower)! };
    const kids = reg.list(path).filter((d) => d.film);
    if (kids.length > 0) throw this.err(`\`${path}\` is a group of settings, not one setting.`, at, `Settings in it: ${kids.slice(0, 5).map((c) => `\`${c.path}\``).join(', ')}${kids.length > 5 ? ', ...' : ''}.`);
    const near = suggestPaths(reg, path, 3);
    throw this.err(`I do not know the setting \`${path}\`.`, at, near.length ? `Did you mean ${near.map((n) => `\`${n}\``).join(' or ')}?` : 'Settings are named like view.sightlines.alphaMax. The page settings.md lists them.');
  }

  protected checkPath(path: string, at: Span): string {
    const known = this.opts.paramPaths;
    if (!known || known.length === 0) {
      if (!this.warnedParams) {
        this.warnedParams = true;
        this.warn('The setting names cannot be checked now.', at, 'Open a model to check them. A wrong name is skipped when the script runs.');
      }
      return path;
    }
    if (known.includes(path)) return path;
    const lower = path.toLowerCase();
    const ci = known.find((k) => k.toLowerCase() === lower);
    if (ci) return ci;
    const children = known.filter((k) => k.toLowerCase().startsWith(`${lower}.`));
    // A warning, not an error: the list is what this build stores in its parameters document, and the player may know more.
    if (children.length > 0) {
      this.warn(`\`${path}\` is a group of settings, not one setting.`, at, `Settings in it: ${children.slice(0, 5).map((c) => `\`${c}\``).join(', ')}${children.length > 5 ? ', ...' : ''}.`);
      return path;
    }
    const near = nearest(path, known, 4);
    this.warn(`I do not know the setting \`${path}\`; the player skips it if it does not either.`, at, near.length ? `Nearest settings: ${near.map((n) => `\`${n}\``).join(', ')}.` : 'Settings are named as in the parameters document, like cinematic.glowStrength.');
    return path;
  }
}

const article = (word: string): string => (/^[aeiou]/i.test(word) ? 'an' : 'a');

/** What `it` reads as: the name of a set, the guid of an element or of an issue. */
export function itText(c: NonNullable<Ctx>): string {
  return c.kind === 'set' ? c.name : c.kind === 'issue' ? c.guid : c.kind === 'row' ? c.def.label(c.row) : c.kind === 'value' ? fmtVal(c.v) : c.gid;
}

/** The JSON-schema keyword a fault message of `validate` (src/ops/schema.ts) is about. */
function faultKeyword(rest: string): string {
  if (/^expected \w+, got /.test(rest) || /^expected a file reference/.test(rest)) return /file reference/.test(rest) ? 'format' : 'type';
  if (/^must be one of/.test(rest)) return 'enum';
  if (/^must be at least/.test(rest)) return 'minimum';
  if (/^must be at most/.test(rest)) return 'maximum';
  if (/^longer than/.test(rest)) return 'maxLength';
  if (/^more than \d+ items/.test(rest)) return 'maxItems';
  if (/^not a |^the criteria are empty/.test(rest)) return 'format';
  if (/^required$/.test(rest)) return 'required';
  if (/^unknown parameter$/.test(rest)) return 'additionalProperties';
  return 'schema';
}

/** The JSON pointer into the operator's schema for a fault path (`n`, `ids[2]`, `a.b`): `/properties/n`, `/properties/ids/items`, `/properties/a/properties/b`. */
export function schemaPointer(path: string): string {
  const parts = path.match(/[^.[\]]+|\[\d+\]/g) ?? [];
  return parts.map((p) => (p.startsWith('[') ? '/items' : `/properties/${p}`)).join('');
}

/** Does the statement hold an `expect` line, at any depth (an `if` in a check may hold one)? */
export function hasExpect(s: Stmt): boolean {
  if (s.kind === 'expect') return true;
  if (s.kind === 'if') return s.branches.some((b) => b.body.some(hasExpect)) || !!s.otherwise?.some(hasExpect);
  if (s.kind === 'try') return s.body.some(hasExpect) || s.handler.some(hasExpect);
  if (s.kind === 'repeat' || s.kind === 'while' || s.kind === 'repeatWith' || s.kind === 'forEach' || s.kind === 'forEachVal' || s.kind === 'forEachChunk' || s.kind === 'forEachIn' || s.kind === 'forEachIssue' || s.kind === 'together') return s.body.some(hasExpect);
  return false;
}

/** Number as text for captions and messages: 2, 0.5, 1.25. */
export function fmt(n: number): string {
  return Number.isInteger(n) ? String(n) : String(Math.round(n * 1e6) / 1e6);
}

/** Compile a parsed program. Errors come back in the result; the score is null when there is one. */
export function compileProgram(program: Program, parseErrors: ScriptDiagnostic[], text: string, opts: CompileOptions = {}): CompileResult {
  // R2: syntax errors do not stop the compile; the lines that failed are left out (or poison the names they would define) and the
  // compiler runs as a check, so the name and model errors of the other lines show in the same pass.
  // a task is checked with the task's limits (a film loop may run 500 passes, a task loop as many as the task may run statements)
  const c = new Compiler(program.task ? { ...opts, limits: { ...opts.limits, ...taskCompileLimits(opts.taskMaxSteps) } } : opts, text);
  if (program.task) c.setMode('check');
  const syntax = parseErrors.some((e) => e.severity === 'error');
  let end = 0;
  try {
    c.hoist(program);
    end = c.seq(program.body, 0);
    c.finish();
  } catch (e) {
    if (e instanceof Error && !(e instanceof Abort)) c.bug(e);
    else if (!(e instanceof Abort) && !(e instanceof LoopSignal)) throw e;
  }
  const errors = tidy([...parseErrors, ...c.diags]);
  const params = c.paramInfos;
  const pending = c.pendingNs.size ? [...c.pendingNs].sort() : undefined;
  const extra = pending ? { pending } : {};
  if (syntax || errors.some((e) => e.severity === 'error')) return { params, score: null, errors, program, ...(program.task ? { task: true as const } : {}), ...extra };
  if (program.task) return { params, score: null, errors, program, task: true, ...extra };
  const cues = c.cues.map((q, i) => ({ q, i })).sort((a, b) => a.q.at - b.q.at || a.i - b.i).map((x) => x.q);
  // `speed up N times`, or (without it) a long issue round fitted to about 100 seconds: the whole film is scaled, the simulated clock is not
  const long = Math.max(end, scoreEnd(cues));
  const k = c.speed ?? (c.usesIssues && long > AUTO_FIT_OVER ? long / AUTO_FIT_TO : 1);
  if (Math.abs(k - 1) > 1e-9) {
    for (const q of cues) {
      q.at /= k;
      q.dur /= k;
    }
    end /= k;
  }
  const score: Score = {
    schema: SCORE_SCHEMA,
    duration: Math.max(end, scoreEnd(cues)),
    cues,
    source: { kind: 'script', ...(opts.name ? { name: opts.name } : {}), text },
  };
  return { params, score, errors, program, ...extra };
}

/** R5 and R7: sorted by line; one error per line (the leftmost) and no warning on a line that has an error; at most 20 errors, then one line "and N more". */
function tidy(all: ScriptDiagnostic[]): ScriptDiagnostic[] {
  const sorted = [...all].sort((a, b) => a.line - b.line || a.col - b.col);
  const errorLines = new Set(sorted.filter((d) => d.severity === 'error').map((d) => d.line));
  const seenError = new Set<number>();
  const out: ScriptDiagnostic[] = [];
  for (const d of sorted) {
    if (d.severity === 'error') {
      if (seenError.has(d.line)) continue;
      seenError.add(d.line);
    } else if (d.severity === 'warning' && errorLines.has(d.line)) continue;
    out.push(d);
  }
  const errs = out.filter((d) => d.severity === 'error');
  if (errs.length <= MAX_ERRORS) return out;
  const keep = new Set(errs.slice(0, MAX_ERRORS));
  const last = errs[MAX_ERRORS - 1]!;
  const rest = errs.length - MAX_ERRORS;
  const cut = out.filter((d) => d.severity !== 'error' || keep.has(d));
  cut.push({ severity: 'info', line: last.line, col: last.col, end: last.end, message: `and ${rest} more.`, code: 'syntax.more-errors' } as ScriptDiagnostic);
  return cut;
}

const MAX_ERRORS = 20;

/** Parse and compile a script text. Never throws. */
/** The elements a statement acts on, with the key a set lists in its `refuse` table and the word for the message (`hide deleted`). */
function refusalTarget(s: Stmt): { target: Elements; key: string; stmt: string } | null {
  switch (s.kind) {
    case 'visibility':
      return { target: s.target, key: s.op, stmt: s.op };
    case 'flyTo':
      return { target: s.target, key: 'fly', stmt: 'fly to' };
    case 'orbit':
      return s.about ? { target: s.about, key: 'orbit', stmt: 'orbit' } : null;
    case 'select':
      return s.target ? { target: s.target, key: 'select', stmt: 'select' } : null;
    case 'focus':
      return s.target ? { target: s.target, key: 'focus', stmt: 'focus' } : null;
    case 'label':
      return { target: s.target, key: 'label', stmt: 'label' };
    case 'hover':
      return { target: s.target, key: 'hover', stmt: 'hover' };
    case 'section':
      return s.around && 'k' in s.around ? { target: s.around, key: 'section', stmt: 'section box' } : null;
    case 'tint':
      return { target: s.target, key: s.by ? 'tintBy' : 'tint', stmt: 'tint' };
    case 'look':
      return s.target ? { target: s.target, key: s.op, stmt: s.op } : null;
    default:
      return null;
  }
}

export function compileScript(text: string, opts: CompileOptions = {}): CompileResult {
  const { program, errors } = parseScript(text, opts.vars?.keys() ?? []);
  return compileProgram(program, errors, text, opts);
}
