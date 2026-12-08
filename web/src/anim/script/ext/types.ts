// The extension API of the animation script language (docs/design/script-extensions.md A.9). Types only: an extension imports this
// file and never parser.ts or compiler.ts; the parser and the compiler hand it the narrow facades `ParseCtx` and `CompileCtx`.

import type { Cue, ElementRef } from '../../score';
import type { Elements, Length, Num, Span, Stmt, Str } from '../ast';
import type { CompileOptions } from '../compiler';
import type { ScriptError } from '../diagnostics';
import type { Tok } from '../lexer';

export type { Elements, Length, Num, Span, Str, Tok, Cue, ElementRef };

/** What an extension's `prepare` gives back when it cannot work here (no model, no cloud, no earlier model): one message, once per extension. */
export interface Unavailable {
  /** Why, in a few words, for `{reason}` of `ext.unavailable`: "no model is open". */
  unavailable: string;
  /** What to do about it: the hint of the message. */
  hint?: string;
}
/** A value that is worked out when the script runs (the editor check does not compute heavy data). */
export interface Pending {
  pending: true;
}
export const PENDING: Pending = Object.freeze({ pending: true }) as Pending;
export const isPending = (v: unknown): v is Pending => typeof v === 'object' && v !== null && (v as Pending).pending === true;
export const isUnavailable = (v: unknown): v is Unavailable => typeof v === 'object' && v !== null && typeof (v as Unavailable).unavailable === 'string';

/** Whatever `prepare` computed for an extension: opaque to the kernel, read through `CompileCtx.data` and the columns. */
export type ExtData = object;

/** What the compiler needs before it runs, per extension (collected by the parser). */
export interface ExtNeed {
  ns: string;
  /** The options of the `use <ns> ...` line, by option name (empty: none given). */
  options: Record<string, unknown>;
  /** Words of this extension the script uses (statements, sets, relations, collections, columns), for the lazy ones. */
  used: string[];
}

/** The model as an extension may look at it (a narrow port; src/ops/types.ts ModelPort fits). */
export type { ModelPort, IoPort, ServiceRegistry, OpValue } from '../../../ops/types';
import type { IoPort, ModelPort, ServiceRegistry } from '../../../ops/types';

export type ParamValue = string | number | boolean;

/** The host side of `prepare` (the viewer and the CLI page). */
export interface ExtHost {
  model: ModelPort | null;
  services: ServiceRegistry;
  io: IoPort;
  params: Record<string, ParamValue>;
  signal: AbortSignal;
  progress(done: number, total: number, what: string): void;
  /** Identity of the open model, for the per-extension data cache key (a text; absent: the cache is not kept across runs). */
  modelKey?: string;
}

export interface UseOptionDef {
  /** What the options are called in `ext.use-twice` ("earlier models"), and the rule in one clause ("compares with one earlier model"). */
  plural?: string;
  once?: string;
  /** The word of the option (`check`, `plan`); '' for a value that stands without a word (`use revision "a.ifc"`). */
  name: string;
  /** One line shown in the message of an unknown option: `use clash check penetration, clearance`. */
  usage: string;
  parse(p: ParseCtx): unknown;
}

export interface StatementDef<T = unknown> {
  /** First word; `<ns>.<word>` is accepted too. */
  word: string;
  /** Tree kind, `<ns>.<name>`; listed in the grammar-structure test. */
  kind: string;
  usage: string;
  /** May stand in a function body? Default false. */
  pure?: boolean;
  /** Throws `p.fail(...)`. */
  parse(p: ParseCtx): T;
  /** Returns the time after the statement. */
  compile(node: T, c: CompileCtx, t: number): number;
}

export interface SetDef {
  /** `['not', 'started']` or `['late']`. */
  words: string[];
  /** column: sugar for a boolean column. live: a run-time ElementRef. custom: its own parse and resolve. */
  how: { column: string } | { live: ElementRef } | { parse(p: ParseCtx): unknown; resolve(node: unknown, c: CompileCtx): string[] };
  /** Statement kinds that may not take this set, with the message code (`deleted` + `hide`). */
  refuse?: Record<string, string>;
}

export interface RelationDef {
  /** `['downstream', 'of']`, `['within']`. */
  words: [string, string?];
  /** Needed when there is no second word: does the token after the first word start this relation? (`within` + a number). Default: true. */
  starts?(next: Tok | undefined, next2: Tok | undefined): boolean;
  /** After the words; reads its own base with `p.elementBase()`. */
  parse(p: ParseCtx): unknown;
  resolve(node: unknown, c: CompileCtx): Set<string> | ((gid: string) => boolean);
}

export interface FieldDef<Row> {
  name: string;
  kind: 'text' | 'number' | 'yesno' | 'date' | 'element';
  describe: string;
  get(row: Row): string | number | boolean | null;
}

export interface CollectionDef<Row = unknown> {
  item: string;
  plural: string;
  fields: FieldDef<Row>[];
  /** `text` for issues (the quoted Issues filter), `criteria` over the fields otherwise. */
  filter: 'criteria' | 'text';
  orders: Record<string, (rows: Row[], c: CompileCtx) => Row[]>;
  defaultOrder: string;
  rows(c: CompileCtx): Row[] | Pending;
  /** `<ns>:<id>` */
  key(row: Row): string;
  /** The elements `it` stands for in an element position. */
  elements?(row: Row, c: CompileCtx): string[];
  /** `element`: the loop source is an element expression and the rows are GlobalIds; every column of the model is a field. */
  source?: 'elements';
  /** Any column of the model may be read with `the <field> of it` (the elements collection). */
  anyField?: boolean;
  /** For messages and `log`; also what `it` reads as in text. */
  label(row: Row): string;
}

import type { ExtColumnDef as ColumnDef } from '../../../query/table';
export type { ColumnDef };

export interface DiagnosticTemplate {
  severity: 'error' | 'warning' | 'info';
  /** `{name}` placeholders. */
  message: string;
  /** May hold `{dym}`: the did-you-mean sentence of the `suggestions` (empty when there are none). */
  hint?: string;
  /** Title of the fix; the edit itself is built at the call site. */
  fix?: string;
}

export interface HelpEntry {
  id: string;
  group: string;
  syntax: string;
  summary: string;
  example: string;
}

export interface ScriptExtension {
  /** Namespace: lower case, one word. Also the word after `use`. */
  ns: string;
  /** Not a name after `use` and not in the lists of messages (the kernel's own `core` and `look`). */
  hidden?: boolean;
  title: string;
  /** One line, for help and the "belongs to" hint. */
  summary: string;
  /** fourd, issues: on in every script, no mention needed. */
  implicit?: boolean;
  options?: UseOptionDef[];
  statements?: StatementDef[];
  sets?: SetDef[];
  relations?: RelationDef[];
  collections?: CollectionDef[];
  columns?: ColumnDef[];
  /** Short operator names: `picture` -> `film.picture`. */
  opAliases?: Record<string, string>;
  /**
   * Compile-time checks of an operator's arguments, by full operator id. Run after the registry's schema check; return null when the
   * arguments are fine, or a code of this extension's `diagnostics` with its arguments (and the parameter to point at).
   */
  opChecks?: Record<string, (params: Readonly<Record<string, unknown>>) => { code: string; args?: Record<string, string | number>; param?: string } | null>;
  /** Every message this extension can give. Keys are the stable codes. */
  diagnostics: Record<string, DiagnosticTemplate>;
  /** The group of each entry is the extension title. */
  help: HelpEntry[];
  examples?: Array<{ name: string; text: string; model?: string }>;
  grammar: { ebnf: string; keywords: string[]; notes?: string[] };
  /**
   * Compilers of the tree nodes the kernel parses for the core look statements (kernel notes): `look` (ghost, desaturate, highlight,
   * clear look), `legend`, `tintBy` (`tint ... by`). Only the look extension sets them.
   */
  handles?: {
    look?(node: Extract<Stmt, { kind: 'look' }>, c: CompileCtx, t: number): number;
    legend?(node: Extract<Stmt, { kind: 'legend' }>, c: CompileCtx, t: number): number;
    tintBy?(node: Extract<Stmt, { kind: 'tint' }>, c: CompileCtx, t: number): number;
  };
  /** What the compiler needs before it runs. Absent: nothing to prepare. */
  prepare?(need: ExtNeed, host: ExtHost): Promise<ExtData | Unavailable> | ExtData | Unavailable;
}

// ---------------------------------------------------------------- the facades

/** The cursor over the tokens of one line. */
export interface TokCursor {
  readonly atEnd: boolean;
  peek(k?: number): Tok | undefined;
  next(): Tok;
  /** Lower case word at the offset, or ''. */
  word(k?: number): string;
  eatWord(...names: string[]): Tok | null;
  eatPunct(p: string): Tok | null;
  last(): Tok;
}

export type OptionKey = 'over' | 'ease' | 'margin' | 'fading' | 'for' | 'by';
export interface ParsedOptions {
  by?: Num;
  over?: Num;
  ease?: 'linear' | 'in' | 'out' | 'inOut';
  margin?: Num;
  fading?: Num;
  for?: Num;
}

export interface ParseCtx {
  cursor: TokCursor;
  elements(opts?: { trailing?: 'colour' | 'off' }): Elements;
  elementBase(): Elements;
  expr(): Num;
  full(): Num;
  str(what: string): Str;
  length(): Length;
  quantity(): Num;
  options<K extends OptionKey>(allowed: K[]): ParsedOptions;
  end(hintWords: string[], usage: string): void;
  /** An error from a catalogue code; `at` is a token or a span (default: the next token). */
  fail(code: string, args?: Record<string, string | number>, at?: Tok | Span): ScriptError;
}

export interface CompileCtx {
  num(n: Num): number;
  text(s: Str): string;
  value(n: Num): string | number | boolean;
  secs(n: Num | undefined, fallback: number, what: string): number;
  metres(l: Length): number;
  ref(e: Elements): ElementRef;
  ids(e: Elements, why: string): string[];
  /** Prepared data of an extension; `PENDING` in the editor check (the loop then runs zero times, silently). Throws the extension's `unavailable` error, once. */
  data<T extends ExtData>(ns: string): T | Pending;
  emit(cue: Cue, at: Span): void;
  err(code: string, at: Span, args?: Record<string, string | number>): ScriptError;
  warn(code: string, at: Span, args?: Record<string, string | number>): void;
  now(): { running: { t0: number; dur: number } | null; t: number };
  // ---- kernel additions (see "Kernel notes" in the design page)
  /** Every element's GlobalId of the open model (null: no model). */
  allIds(): string[] | null;
  /** Names of the columns and property keys of the open model (for did-you-mean); empty without a model. */
  columnNames(): string[];
  /** The warning `look.nothing-matched` when the elements match nothing in the open model (see the kernel's `select` and `fly to`). */
  noMatch(target: Elements, done: string, stmt: string): void;
  /** Throws when `name` is a dotted column (`fourd.percnt`) that cannot exist: a column an extension does not have, or an unknown namespace. `at` is the word. */
  column(name: string, at: Span): void;
  /** A fact of an element (core columns and property keys); null when missing. */
  fact(gid: string, field: string): string | number | boolean | null;
  /** Bounds [xMin, yMin, zMin, xMax, yMax, zMax] of an element in viewer metres; null when unknown. */
  bounds(gid: string): [number, number, number, number, number, number] | null;
  /** The span of the statement being compiled (for errors raised from `rows`). */
  site(): Span;
  /** The compile options the script runs with (read-only): the host's services reach extensions through here. */
  options(): Readonly<CompileOptions>;
}
