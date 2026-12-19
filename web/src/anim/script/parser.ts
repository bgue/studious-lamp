// Parser of the animation script language (src/anim/script). Pure: no DOM, no storage, no network, no eval.
//
// Grammar (case-insensitive keywords; one statement per line; `--` and `#` start a comment):
//
//   fly to <elements> [over N [seconds]] [ease E] [margin N]       options in any order
//   fly to view "name" [over N [seconds]] [ease E]          `fly to shot "name"` is the same
//   orbit N [degrees] [about <elements>] [over N [seconds]] [ease E]
//   set <path> to <value> [over N [seconds]] [ease E]               value: number, numbers with commas, on/off, "text" or a word
//   mode ghost|solid|radiograph|glow|cutaway|seethrough   (`see-through` and `see through` also work)
//   apply preset "id or name"
//   show|hide|isolate <elements> [fading [over] N [seconds]]
//   select <elements>   |   select nothing
//   caption "Title" ["More text"] [for N [seconds]]
//   label <elements> with <field>, <field>, ... [for N [seconds]]   field: name, class, storey or "Pset_X.Prop"
//   hover <elements> [for N [seconds]]
//   wait N [seconds]
//   together ... end together
//   repeat N times ... end repeat
//   repeat for each element in <elements> ... end repeat            `it` is the element
//   repeat for each set in sets ... end repeat                      `it` is the set name
//   put <expression> into <name>                                     a number, text (`"a" & b`) or a yes/no
//   if <condition> then ... [else if <condition> then ...] [else ...] end if      or one line: if <condition> then <statement>
//   repeat while <condition> ... end repeat   |   repeat until <condition> ... end repeat
//   repeat with i from A to|down to B [by S] ... end repeat
//   on <name> [param, param] ... end <name>                          a handler; called as a statement: name arg, arg
//   function <name> [param, param] ... return <expression> ... end <name>      called in an expression: name(arg, arg)
//   return [<expression>]                                            inside a function (with a value) or a handler (to stop early)
//   show|hide issues|drawings     |   fade new elements over N [seconds]|instantly
//   <condition> := comparisons (= <> != < > <= >=) of numbers and text, joined by and, or, not, with parentheses;
//                  the count of <elements>, there are|is [no] <elements>
//   schedule "plan" [view planned|actual|variance] [from "date"] [to "date"] [over N [seconds]] [fade N [seconds]]     4D: plays a plan
//   at date "YYYY-MM-DD[THH:MM]"   |   at milestone "name"                    4D: the next statements start at that moment of the schedule
//   tint <elements> <#rrggbb|colour name|off> [fading over N [seconds]]
//   explode storeys|radial [by N] [over N [seconds]]   |   collapse [over N [seconds]]
//   focus <elements>   |   focus nothing
//   section box around <elements> [over N [seconds]]   |   section box around storey "Name" [over N]   |   section box off [over N]
//
//   <elements> := where <criteria> | class A[, B] | set "Name" | the selection | everything | it | elements "gid", "gid"
//                 | active | completed | critical            (the 4D states of the running schedule)
//   <criteria> := the criteria query language of src/query; text values may be bare words or double quoted
//
// parseScript never throws: it returns the tree of the lines that are fine and the errors of the others.

import { QueryError } from '../../query/lexer';
import { parseQuery } from '../../query/parser';
import { KIND_NAME, compilePattern, isPatternFault, unitOf } from './units';
import type { UnitKind } from './units';
import { ScriptError, didYouMean, nearest, typoFix } from './diagnostics';
import { attachTrace, internalDiagnostic, splitSource } from './trace';
import type { ErrorExtras, ScriptDiagnostic } from './diagnostics';
import { lexScript, lowerWord } from './lexer';
import type { SourceLine, Tok } from './lexer';
import type { ChunkUnit, Ease, Elements, ExtUse, Length, Num, Place, PlaceStep, Program, QueryCol, QuerySub, Span, Stmt, Str, StrPart, Text, TintBy, Value } from './ast';
import type { ObjKind } from './values';
import './ext';
import { extension, findCollection, findRelations, findSet, findStatement, isAmbiguous, makeError, relationWords, setStartWords, statementWords, userExtensions, collections as allCollections, listText } from './ext/registry';
import type { Ambiguous } from './ext/registry';
import type { OptionKey as ExtOptionKey, ParseCtx, ParsedOptions, ScriptExtension } from './ext/types';

export * from './ast';

/** The statement words, in the order of the reference. */
export const STATEMENT_WORDS = ['fly', 'orbit', 'set', 'mode', 'apply', 'show', 'hide', 'isolate', 'select', 'caption', 'label', 'hover', 'wait', 'together', 'repeat', 'put', 'schedule', 'at', 'tint', 'explode', 'collapse', 'focus', 'section', 'run', 'export', 'if', 'else', 'on', 'function', 'return', 'fade', 'param', 'use', 'exit', 'next', 'walk', 'examine', 'complete', 'add', 'subtract', 'log', 'speed', 'cut', 'global', 'ask', 'answer', 'confirm', 'stop', 'append', 'prepend', 'insert', 'delete', 'try', 'catch', 'throw', 'check', 'where', 'expect', 'end'] as const;
/** The colour words of `tint` and their colours (#rrggbb). */
export const COLOUR_NAMES: Readonly<Record<string, string>> = {
  red: '#e53935', orange: '#fb8c00', yellow: '#fdd835', green: '#43a047', teal: '#00897b', cyan: '#00acc1', blue: '#1e88e5', indigo: '#3949ab',
  purple: '#8e24aa', magenta: '#d81b60', pink: '#f48fb1', brown: '#6d4c41', grey: '#9e9e9e', gray: '#9e9e9e', white: '#ffffff', black: '#212121',
};
const TINT_OFF = ['off', 'none', 'clear'];
export const MODE_WORDS = ['ghost', 'solid', 'radiograph', 'glow', 'cutaway', 'seethrough'] as const;
export const MAX_NESTING = 8;

/** Words that end a `where` clause (the start of an option) and cannot be a bare column or value there. */
export const STOP_WORDS: ReadonlySet<string> = new Set(['over', 'ease', 'margin', 'fading', 'for', 'with', 'about', 'by', 'then', 'into']);
/** Statements that may stand in a function: it computes, it does not act on the timeline. */
const FUNCTION_KINDS = new Set(['put', 'putKey', 'change', 'forEachVal', 'global', 'add', 'if', 'while', 'repeat', 'repeatWith', 'forEachChunk', 'exitRepeat', 'nextRepeat', 'seed', 'return', 'try', 'throw']);
/** Words that cannot follow `then` on the same line: they open or close a block, or are top-level only (`param`, `use`). */
const BLOCK_WORDS = new Set(['together', 'repeat', 'if', 'on', 'function', 'else', 'end', 'param', 'use', 'try', 'catch', 'check', 'where', 'expect']);
const CMP_OPS = new Map<string, '=' | '<>' | '<' | '>' | '<=' | '>='>([['=', '='], ['==', '='], ['<>', '<>'], ['!=', '<>'], ['≠', '<>'], ['<', '<'], ['>', '>'], ['<=', '<='], ['≤', '<='], ['>=', '>='], ['≥', '>=']]);
const SCHEDULE_VIEWS = ['planned', 'actual', 'variance'] as const;
const SECOND_UNITS = new Set(['s', 'sec', 'secs', 'second', 'seconds']);
const MINUTE_UNITS = new Set(['min', 'mins', 'minute', 'minutes']);
const DEGREE_UNITS = new Set(['degree', 'degrees', 'deg']);
/** Element facts of `the <field> of`, and the lists of `the <plural> of <elements>`. */
const FIELD_WORDS = ['name', 'class', 'storey', 'type', 'globalid', 'material', 'title', 'status', 'number', 'priority', 'level'];
const LIST_WORDS = new Map<string, 'name' | 'globalid' | 'class' | 'storey' | 'type'>([['names', 'name'], ['globalids', 'globalid'], ['classes', 'class'], ['storeys', 'storey'], ['types', 'type']]);
/** `the <word> of`: words that are not a fact (they have their own forms). Any other word is a field of the thing `of` names (C.5). */
const NOT_FIELDS = new Set(['count', 'number', 'names', 'globalids', 'classes', 'storeys', 'types', 'elapsed', 'walked', 'selection', 'first', 'last', 'keys', 'values']);
/** The words that name an object of the model when a name follows them: `storey "Level 2"`, `issue 12` (`the model` has none). */
const OBJ_WORDS = new Map<string, ObjKind>([['element', 'element'], ['storey', 'storey'], ['set', 'set'], ['system', 'system'], ['view', 'view'], ['issue', 'issue'], ['file', 'file'], ['node', 'node']]);
const isFieldWord = (w: string): boolean => /^[a-z_][a-z0-9_.]*$/i.test(w) && !NOT_FIELDS.has(w.toLowerCase());
/** The chunk words: `item 2 of x` (singular) and `the number of items in x` / `repeat for each item` (either). */
const CHUNK_ONE = new Map<string, ChunkUnit>([['item', 'item'], ['word', 'word'], ['line', 'line'], ['char', 'char'], ['character', 'char']]);
const CHUNK_ANY = new Map<string, ChunkUnit>([...CHUNK_ONE, ['items', 'item'], ['words', 'word'], ['lines', 'line'], ['chars', 'char'], ['characters', 'char']]);
const COUNT_HINT = 'For example: the count of class IfcDoor, or with a condition in parentheses: the count of (where class = IfcDoor and storey = "Level 1").';
const QUERY_KEYWORDS = new Set(['AND', 'OR', 'NOT', 'LIKE', 'IN', 'BETWEEN', 'IS', 'NULL', 'TRUE', 'FALSE']);
const BOOL_WORDS = new Map<string, boolean>([['true', true], ['on', true], ['yes', true], ['false', false], ['off', false], ['no', false]]);

const span = (a: Span, b: Span = a): Span => ({ line: a.line, col: a.col, end: b.end });
const tspan = (t: Tok): Span => ({ line: t.line, col: t.col, end: t.end });

/** Reads the tokens of one line. */
class Cursor {
  i = 0;
  /** Reading a full expression (text, comparisons, `there are`) rather than only a number. */
  rich = false;
  /** A number may carry a glued length unit (`2m`): set while a length is read. */
  lengthOk = false;
  /** The trailing word that ends a `where` in the elements being read (a tint colour, `off`), for the elements of a relation too. */
  trailing: 'colour' | 'off' | false = false;
  /** Where the last `parseElements` ended: a word right there that is close to a relation word is a typo of it. */
  elemEnd = -1;
  /** The extensions named by `use` lines and the ones touched so far (shared by the cursors of one script). */
  state: ParseState | null = null;
  constructor(
    readonly toks: Tok[],
    readonly lineNo: number,
  ) {}
  get atEnd(): boolean {
    return this.i >= this.toks.length;
  }
  peek(k = 0): Tok | undefined {
    return this.toks[this.i + k];
  }
  next(): Tok {
    const t = this.toks[this.i++];
    if (!t) throw this.failEnd('The line ends too soon.');
    return t;
  }
  word(k = 0): string {
    return lowerWord(this.peek(k));
  }
  eatWord(...names: string[]): Tok | null {
    const t = this.peek();
    if (t && t.type === 'word' && names.includes(t.text.toLowerCase())) {
      this.i++;
      return t;
    }
    return null;
  }
  eatPunct(p: string): Tok | null {
    const t = this.peek();
    if (t && t.type === 'punct' && t.text === p) {
      this.i++;
      return t;
    }
    return null;
  }
  last(): Tok {
    return this.toks[Math.min(this.i, this.toks.length) - 1] ?? this.toks[0]!;
  }
  /** An error that points just after the last token read. */
  failEnd(message: string, hint?: string): ScriptError {
    const l = this.toks[this.toks.length - 1]!;
    return new ScriptError(message, this.lineNo, l.end, l.end + 1, hint, expectedFor(message));
  }
  /** An error that points at the next token (or the end of the line). */
  fail(message: string, hint?: string, tok: Tok | undefined = this.peek()): ScriptError {
    if (!tok) return this.failEnd(message, hint);
    return new ScriptError(message, tok.line, tok.col, tok.end, hint, expectedFor(message));
  }
}

/** The words that could stand where an `Expected which elements` error stops. */
const expectedFor = (message: string): ErrorExtras => (/^Expected which elements/.test(message) ? { expected: ELEMENT_WORDS } : {});

const describe = (t: Tok | undefined): string => {
  if (!t) return 'the end of the line';
  if (t.type === 'string') return `the text "${t.text}"`;
  return `\`${t.text}\``;
};

// ---------------------------------------------------------------- the rule stack (for the trace of a diagnostic)

/** The grammar productions being read, outermost first (names of docs-features/animation-script-grammar.md). Parsing is synchronous, so one stack serves. */
const ruleStack: string[] = [];

/** The rule path now; an error that is thrown picks it up once, at the innermost rule it passes. */
function markRule(e: unknown): void {
  if (e instanceof ScriptError) {
    if (!e.rule) e.rule = ruleStack.slice();
  } else if (typeof e === 'object' && e !== null && !bugRules.has(e)) bugRules.set(e, ruleStack.slice());
}
/** The rule path at the throw of something that is not a `ScriptError` (a bug). */
const bugRules = new WeakMap<object, string[]>();

/** Every rule name the parser can put in a trace: they are all nonterminals of the grammar page (a test checks that). */
export const TRACE_RULES: Set<string> = new Set(['Script', 'Statement', 'Simple', 'Together', 'If', 'Param', 'Use', 'UseExt', 'Def', 'Handler', 'Function', 'Repeat', 'While', 'RepeatWith', 'ForEach', 'ForEachIssue', 'ForEachIn', 'ForEachValue', 'ExtStmt', 'Relation', 'Elements']);

/** Run `f` inside the rules `names` (pushed in order). */
function inRules<T>(names: readonly string[], f: () => T): T {
  const depth = ruleStack.length;
  ruleStack.push(...names);
  try {
    return f();
  } catch (e) {
    markRule(e);
    throw e;
  } finally {
    ruleStack.length = depth;
  }
}

/** A parse function that stands for the grammar rule `name`: the same function, with the rule on the stack while it runs. */
function traced<A extends unknown[], R>(name: string, f: (...a: A) => R): (...a: A) => R {
  TRACE_RULES.add(name);
  return (...a: A): R => inRules([name], () => f(...a));
}

const SIMPLE_RULES: Readonly<Record<string, string>> = {
  fly: 'Fly', orbit: 'Orbit', set: 'SetStmt', mode: 'ModeStmt', apply: 'ApplyStmt', show: 'Visibility', hide: 'Visibility', isolate: 'Visibility',
  select: 'SelectStmt', caption: 'Caption', label: 'Label', hover: 'Hover', wait: 'Wait', put: 'Put', schedule: 'Schedule', at: 'At', tint: 'Tint',
  explode: 'Explode', collapse: 'Collapse', focus: 'Focus', section: 'Section', run: 'Run', export: 'Export', return: 'Return', fade: 'FadeNew',
  exit: 'ExitRepeat', next: 'NextRepeat', walk: 'WalkTo', examine: 'Examine', complete: 'Complete', add: 'AddStmt', subtract: 'SubtractStmt', log: 'Log',
  append: 'Append', prepend: 'Prepend', insert: 'Insert', delete: 'Delete', speed: 'Speed', cut: 'CutLevels', ghost: 'Ghost', desaturate: 'Desaturate', highlight: 'Highlight', clear: 'ClearLook', legend: 'Legend',
};

for (const r of ['Fly', 'Orbit', 'SetStmt', 'ModeStmt', 'ApplyStmt', 'Visibility', 'SelectStmt', 'Caption', 'Label', 'Hover', 'Wait', 'Put', 'Schedule', 'At', 'Tint', 'Explode', 'Collapse', 'Focus', 'Section', 'Run', 'Export', 'Return', 'FadeNew', 'ExitRepeat', 'NextRepeat', 'WalkTo', 'Examine', 'Complete', 'AddStmt', 'SubtractStmt', 'Log', 'Append', 'Prepend', 'Insert', 'Delete', 'CutLevels', 'Ghost', 'Desaturate', 'Highlight', 'ClearLook', 'Legend']) TRACE_RULES.add(r);

/** The rules below `Statement` for a line, by its first words: `Simple Fly`, `Together`, `Def Handler`. Empty when the line starts with no statement word. */
function statementRules(toks: readonly Tok[]): string[] {
  const w = (k: number): string => lowerWord(toks[k]);
  const first = w(0);
  if (first === 'together' || first === 'if' || first === 'param' || first === 'use' || first === 'try' || first === 'throw' || first === 'check') return [first === 'use' && toks[1]?.type === 'word' ? 'UseExt' : first[0]!.toUpperCase() + first.slice(1)];
  if (first === 'on') return ['Def', 'Handler'];
  if (first === 'function') return ['Def', 'Function'];
  if (first === 'repeat') {
    if (w(1) === 'while' || w(1) === 'until') return ['While'];
    if (w(1) === 'with') return ['RepeatWith'];
    if (w(1) === 'for' && w(2) === 'each') {
      const valueLoop = (w(4) === 'in' || (toks[4]?.text === ',' && w(6) === 'in')) && ((!CHUNK_ANY.has(w(3)) && !['element', 'elements', 'set', 'sets', 'issue', 'issues'].includes(w(3)) && !findCollection(w(3))) || (w(4) === 'in' && w(5) === 'the' && w(6) !== 'selection' && w(7) === 'of' && !['element', 'elements'].includes(w(3)) && !CHUNK_ANY.has(w(3))));
      return [valueLoop ? 'ForEachValue' : w(3) === 'issue' || w(3) === 'issues' ? 'ForEachIssue' : w(3) === 'element' || w(3) === 'elements' || w(3) === 'set' || w(3) === 'sets' ? 'ForEach' : 'ForEachIn'];
    }
    return ['Repeat'];
  }
  const simple = SIMPLE_RULES[first];
  if (simple) return ['Simple', simple];
  return findStatement(first) ? ['Simple', 'ExtStmt'] : [];
}

/** The relation words and `except`: what may follow elements (the typo `withn` is then a `within`). */
const relationStarts = (): string[] => [...[...relationWords()].filter((w) => !w.includes('.')), 'except'];

/** "I did not expect `x` here.", with the words that could stand there as did-you-mean and, for a close match, a fix. */
function unexpected(c: Cursor, t: Tok, candidates: readonly string[], usage: string): ScriptError {
  const afterElements = c.elemEnd === c.i;
  const cand = [...new Set([...candidates, ...(afterElements ? relationStarts() : [])])];
  const near = t.type === 'word' ? nearest(t.text, cand) : [];
  const fix = t.type === 'word' ? typoFix(tspan(t), t.text, near) : undefined;
  const err = makeError('syntax.unexpected', { word: describe(t), usage, best: fix?.[0]?.text ?? '' }, tspan(t), { suggestions: near, expected: afterElements ? [...new Set([...relationStarts(), ...candidates])] : cand, ...(fix ? { fix } : {}) });
  // after elements the parser was looking for a relation (`within`, `connected`, ...) or the end of the statement
  if (afterElements) err.rule = [...ruleStack, 'Elements', 'Relation'];
  return err;
}

// ---------------------------------------------------------------- numbers

const cap = (t: string): string => t.charAt(0).toUpperCase() + t.slice(1);

/** The kind of a number with a unit that is known from the text alone (`2 m`, `-2 m + 50 cm`), or null: a plain number, a name, a property. */
function kindOf(n: Num): UnitKind | null {
  switch (n.k) {
    case 'qty':
      return unitOf(n.unit)?.kind ?? null;
    case 'neg':
      return kindOf(n.a);
    case 'bin':
      return n.op === '+' || n.op === '-' ? (kindOf(n.a) ?? kindOf(n.b)) : null;
    default:
      return null;
  }
}

/** Two numbers with units of different kinds in one comparison or sum are a mistake of the script: found before it runs. */
function checkKinds(a: Num, b: Num, how: 'added to' | 'compared with'): void {
  const ka = kindOf(a);
  const kb = kindOf(b);
  if (ka && kb && ka !== kb) throw makeError('unit.kind-mismatch', { a: cap(KIND_NAME[ka]), b: KIND_NAME[kb], how }, span(a, b));
}

function parseExprImpl(c: Cursor): Num {
  let left = parseTerm(c);
  for (;;) {
    const t = c.peek();
    if (t && t.type === 'punct' && (t.text === '+' || t.text === '-')) {
      c.i++;
      const right = parseTerm(c);
      checkKinds(left, right, 'added to');
      left = { k: 'bin', op: t.text, a: left, b: right, ...span(left, right) };
    } else return left;
  }
}
const parseExpr = traced('Expr', parseExprImpl);

function parseTermImpl(c: Cursor): Num {
  let left = parseUnary(c);
  for (;;) {
    const t = c.peek();
    const op = t && t.type === 'punct' && (t.text === '*' || t.text === '/') ? t.text : t && t.type === 'word' && (t.text.toLowerCase() === 'mod' || t.text.toLowerCase() === 'div') ? (t.text.toLowerCase() as 'mod' | 'div') : null;
    if (t && op) {
      c.i++;
      const right = parseUnary(c);
      left = { k: 'bin', op, a: left, b: right, ...span(left, right) };
    } else return left;
  }
}
const parseTerm = traced('Term', parseTermImpl);

function parseUnaryImpl(c: Cursor): Num {
  const t = c.peek();
  if (t && t.type === 'punct' && t.text === '-') {
    c.i++;
    const a = parseUnary(c);
    return { k: 'neg', a, line: t.line, col: t.col, end: a.end };
  }
  if (t && t.type === 'punct' && t.text === '+') {
    c.i++;
    return parseUnary(c);
  }
  return parsePower(c);
}
const parseUnary = traced('Unary', parseUnaryImpl);

/** `a ^ b`: right to left, and tighter than a minus sign in front (-2 ^ 2 is -4). */
function parsePowerImpl(c: Cursor): Num {
  const base = parsePrimary(c);
  const t = c.peek();
  if (t && t.type === 'punct' && t.text === '^') {
    c.i++;
    const exp = parseUnary(c);
    return { k: 'bin', op: '^', a: base, b: exp, ...span(base, exp) };
  }
  return base;
}
const parsePower = traced('Power', parsePowerImpl);

/** The thing after `of` / `in` of a property, a chunk or a sort: one value (a name, text, a call, `it`, another `the ... of`). */
function parseOperandImpl(c: Cursor): Num {
  const was = c.rich;
  c.rich = true;
  try {
    return parsePrimary(c);
  } finally {
    c.rich = was;
  }
}
const parseOperand = traced('Operand', parseOperandImpl);

/** Does `item`, `word`, `line` or `char` at the cursor start a chunk (`item 2 of x`), rather than being a name? It does when an `of` follows the number. `items 2 to 4 of L` too (a number follows the plural). */
function looksLikeChunk(c: Cursor): boolean {
  const first = c.word();
  if (!CHUNK_ONE.has(first)) {
    const n = c.peek(1);
    if (!(first === 'items' && n && (n.type === 'number' || (n.type === 'punct' && (n.text === '-' || n.text === '('))))) return false;
  }
  let depth = 0;
  for (let j = c.i + 1; j < c.toks.length; j++) {
    const x = c.toks[j]!;
    if (x.type === 'punct') {
      if (x.text === '(' || x.text === '[' || x.text === '{') depth++;
      else if ((x.text === ')' || x.text === ']' || x.text === '}') && --depth < 0) return false;
      else if (depth === 0 && [',', '=', '<', '>', '<>', '<=', '>=', '&', '&&', '==', '!=', ':'].includes(x.text)) return false;
    } else if (x.type === 'word') {
      const w = x.text.toLowerCase();
      if (depth === 0 && w === 'of') return j > c.i + 1;
      if (['then', 'into', 'and', 'or', 'not', 'for', 'over', 'in'].includes(w)) return false;
    } else if (x.type === 'string' && j === c.i + 1) return false;
  }
  return false;
}

/** `value "key" of x` / `value k of x`: the word `value`, one key (text or a name), then `of`. A bare name `value` is still a name. */
function kvKeyAhead(c: Cursor): boolean {
  const k = c.peek(1);
  return !!k && (k.type === 'string' || k.type === 'word') && c.word(2) === 'of';
}

/** Does the cursor start one of the text, list and property values (so a caption reads it as a value, not as a name)? */
function startsValue(c: Cursor): boolean {
  const t = c.peek();
  if (!t || t.type !== 'word') return false;
  const w = lowerWord(t);
  const w1 = c.word(1);
  if (objNameAhead(c) || (w === 'the' && (w1 === 'model' || w1 === 'nodes') && c.word(2) !== 'of')) return true;
  if (checkRefAhead(c) || (w === 'the' && w1 === 'checks' && c.word(2) !== 'of')) return true;
  if (w === 'the' && (w1 === 'result' || w1 === 'error') && c.word(2) !== 'of') return true;
  if (w === 'the' && (w1 === 'keys' || w1 === 'values' || w1 === 'minutes') && c.word(2) === 'of') return true;
  if ((w === 'value' || w === 'field') && kvKeyAhead(c)) return true;
  if (w === 'the') return w1 === 'count' || ((w1 === 'first' || w1 === 'last' || w1 === 'keys' || w1 === 'values') && c.word(2) === 'of') || (w1 === 'elapsed' && c.word(2) === 'time') || (w1 === 'walked' && c.word(2) === 'distance') || (w1 === 'number' && c.word(2) === 'of') || ((FIELD_WORDS.includes(w1) || LIST_WORDS.has(w1) || (c.peek(1)?.type === 'word' && isFieldWord(w1))) && c.word(2) === 'of');
  if (w === 'property') {
    const n = c.peek(1);
    return n?.type === 'string' || (n?.type === 'word' && c.word(2) === 'of');
  }
  if (w === 'sort') return bareSortAhead(c) || (['items', 'words', 'lines'].includes(w1) && c.word(2) === 'of');
  return looksLikeChunk(c);
}

/** Does the expression end after a name: nothing follows, or a sign, or a word that joins conditions? */
function bareNameEnds(n: Tok | undefined): boolean {
  if (!n) return true;
  if (n.type === 'punct') return n.text !== '(' && n.text !== '[' && n.text !== '{';
  return n.type === 'word' && ['then', 'and', 'or', 'is', 'mod', 'div', 'contains', 'begins', 'ends', 'matches', 'has', 'over', 'for', 'in', 'into', 'else'].includes(n.text.toLowerCase());
}

/** At `the results of check "X"` or `failures of check "X"`. */
function checkRefAhead(c: Cursor): boolean {
  const w = c.word();
  return (w === 'failures' && c.word(1) === 'of' && c.word(2) === 'check' && !!c.peek(3)) || (w === 'the' && c.word(1) === 'results' && c.word(2) === 'of' && c.word(3) === 'check' && !!c.peek(4));
}

/** At `storey "Level 2"`, `issue 12`, `element (gid)`: an object word and the name that follows it (a quoted text, a number for an issue, or a parenthesised value). */
function objNameAhead(c: Cursor): boolean {
  const t = c.peek();
  if (!t || t.type !== 'word' || !OBJ_WORDS.has(t.text.toLowerCase())) return false;
  let n = c.peek(1);
  if (!n) return false;
  // `node key "367888"`: the key of a node
  if (t.text.toLowerCase() === 'node' && n.type === 'word' && n.text.toLowerCase() === 'key') n = c.peek(2);
  if (!n) return false;
  if (n.type === 'string') return true;
  if (n.type === 'number') return t.text.toLowerCase() === 'issue' || (t.text.toLowerCase() === 'node' && c.word(1) === 'key');
  return n.type === 'punct' && n.text === '(' && n.col > t.end;
}

function parsePrimaryImpl(c: Cursor): Num {
  const t = c.peek();
  if (!t) throw c.failEnd('Expected a number here.', 'Write a number such as 2, or a name you set with `put`.');
  if (t.type === 'number') {
    if (t.quantity && c.lengthOk) throw makeError('value.length-unit-unknown', { unit: t.quantity }, tspan(t));
    if (t.quantity && !c.rich) throw makeError('unit.not-here', { text: `${t.text}${t.quantity}` }, tspan(t));
    if (t.length && !c.lengthOk && !c.rich) throw makeError('value.length-not-here', { text: `${t.text}${t.length}` }, tspan(t));
    c.i++;
    // a full expression: `900 mm`, `2.1m`, `12 m2`, `30kg` are numbers in SI (m, m2, m3, kg)
    if (c.rich && !c.lengthOk && !t.unit) {
      const glued = t.length ?? t.quantity;
      const word = glued ? undefined : c.peek();
      const spaced = !!word && word.type === 'word' && !!unitOf(word.text);
      if (glued || spaced) {
        const unit = glued ?? unitOf(word!.text)!.name;
        if (spaced) c.i++;
        const num: Num = { k: 'num', v: t.num!, ...tspan(t) };
        return { k: 'qty', a: num, unit, ...span(tspan(t), spaced ? tspan(word!) : tspan(t)) };
      }
    }
    if (t.unit === 'min') return { k: 'bin', op: '*', a: { k: 'num', v: t.num!, ...tspan(t) }, b: { k: 'num', v: 60, ...tspan(t) }, ...tspan(t) };
    return { k: 'num', v: t.num!, ...tspan(t) };
  }
  if (t.type === 'string' && c.rich) {
    c.i++;
    return { k: 'str', v: t.text, ...tspan(t) };
  }
  if (t.type === 'punct' && t.text === '[') return parseListLit(c);
  if (t.type === 'punct' && t.text === '{') return parseRecordLit(c);
  if (t.type === 'word') {
    const w = t.text.toLowerCase();
    const n = c.peek(1);
    if (n && n.type === 'punct' && n.text === '(' && n.col === t.end && !['not', 'and', 'or'].includes(w)) return parseCall(c);
    if (w === 'the' && (c.word(1) === 'count' || (c.word(1) === 'number' && c.word(2) === 'of' && (countedElementsAhead(c, 3) || (c.peek(3)?.text === '(' && countedElementsAhead(c, 4)))))) {
      c.i += 2;
      if (!c.eatWord('of')) throw c.fail(`Expected \`of\` after \`the count\`, found ${describe(c.peek())}.`, 'For example: the count of class IfcDoor.');
      // `the count of clashes` is the number of rows of the collection; with `where` or a relation after it, `clashes` is the set of elements
      const ct = c.peek();
      const coll = ct && ct.type === 'word' ? findCollection(ct.text) : null;
      if (coll && coll.plural && coll.hit.def.source !== 'elements') {
        const nx = c.peek(1);
        const more = nx && nx.type === 'word' && (nx.text.toLowerCase() === 'where' || relationWords().has(nx.text.toLowerCase()));
        if (!more) {
          c.i++;
          touch(c, coll.hit.ext, tspan(ct!));
          return { k: 'countRows', collection: `${coll.hit.ext.ns}.${coll.hit.def.plural}`, ...span(tspan(t), tspan(ct!)) };
        }
      }
      // `the count of doors`: a name that holds a list (nothing but the end of the expression follows it)
      if (ct && ct.type === 'word' && !ELEMENT_WORDS.includes(ct.text.toLowerCase()) && !OBJ_WORDS.has(ct.text.toLowerCase()) && !findSet(wordsAhead(c), usedNs(c)) && bareNameEnds(c.peek(1)) && (!c.state || (c.state.seen.get(ct.text.toLowerCase()) ?? 0) > 1)) {
        c.i++;
        const value: Num = { k: 'var', name: ct.text, ...tspan(ct) };
        return { k: 'count', target: { k: 'value', value, ...tspan(ct) }, ...span(tspan(t), tspan(ct)) };
      }
      const target = parseElementsArg(c);
      return { k: 'count', target, ...span(tspan(t), target) };
    }
    if (w === 'the' && (c.word(1) === 'result' || c.word(1) === 'error') && c.word(2) !== 'of') {
      const word = c.peek(1)!;
      c.i += 2;
      return { k: 'var', name: `the ${word.text.toLowerCase()}`, ...span(tspan(t), tspan(word)) };
    }
    if (w === 'the' && c.word(1) === 'model' && c.word(2) !== 'of') {
      c.i += 2;
      return { k: 'obj', kind: 'model', ...span(tspan(t), tspan(c.last())) };
    }
    if (w === 'the' && c.word(1) === 'nodes' && c.word(2) !== 'of') {
      c.i += 2;
      return { k: 'nodes', ...span(tspan(t), tspan(c.last())) };
    }
    if (objNameAhead(c)) {
      c.i++;
      const byKey = w === 'node' && c.word() === 'key';
      if (byKey) c.i++;
      const of = parseOperand(c);
      return { k: 'obj', kind: OBJ_WORDS.get(w)!, of, ...(byKey ? { by: 'key' as const } : {}), ...span(tspan(t), of) };
    }
    if (w === 'the' && c.word(1) === 'checks' && c.word(2) !== 'of') {
      c.i += 2;
      return { k: 'checkData', what: 'checks', ...span(tspan(t), tspan(c.last())) };
    }
    if (checkRefAhead(c)) {
      const what = w === 'failures' ? 'failures' : 'results';
      c.i += w === 'failures' ? 3 : 4;
      const rule = parseOperand(c);
      return { k: 'checkData', what, rule, ...span(tspan(t), rule) };
    }
    if (w === 'the' && c.word(1) === 'minutes' && c.word(2) === 'of') {
      c.i += 3;
      const of = parseOperand(c);
      return { k: 'minutes', of, ...span(tspan(t), of) };
    }
    if (w === 'the' && c.word(1) === 'keys' && c.word(2) === 'of') {
      c.i += 3;
      const of = parseOperand(c);
      return { k: 'kv', op: 'keys', of, ...span(tspan(t), of) };
    }
    if (w === 'the' && c.word(1) === 'values' && c.word(2) === 'of') {
      c.i += 3;
      const of = parseOperand(c);
      return { k: 'kv', op: 'values', of, ...span(tspan(t), of) };
    }
    if (w === 'the' && (c.word(1) === 'first' || c.word(1) === 'last') && c.word(2) === 'of') {
      const which = c.word(1) as 'first' | 'last';
      c.i += 3;
      const of = parseOperand(c);
      return { k: 'edge', which, of, ...span(tspan(t), of) };
    }
    if ((w === 'value' || w === 'field') && kvKeyAhead(c)) {
      c.i++;
      const kt = c.next();
      const key: Num = kt.type === 'string' ? { k: 'str', v: kt.text, ...tspan(kt) } : { k: 'var', name: kt.text, ...tspan(kt) };
      c.i++; // of
      const of = parseOperand(c);
      return w === 'field' ? { k: 'field', key, of, ...span(tspan(t), of) } : { k: 'kv', op: 'get', key, of, ...span(tspan(t), of) };
    }
    if (w === 'the') {
      const w1 = c.word(1);
      if (w1 === 'number' && c.word(2) === 'of' && CHUNK_ANY.has(c.word(3))) {
        c.i += 3;
        const u = c.peek();
        const unit = CHUNK_ANY.get(lowerWord(u));
        if (!unit) throw c.fail(`Expected \`items\`, \`words\`, \`lines\` or \`chars\` after \`the number of\`, found ${describe(u)}.`, 'For example: the number of items in list.');
        c.i++;
        if (!c.eatWord('in')) throw c.fail(`Expected \`in\` and the text, found ${describe(c.peek())}.`, 'For example: the number of items in list.');
        const of = parseOperand(c);
        return { k: 'number', unit, of, ...span(tspan(t), of) };
      }
      if ((w1 === 'elapsed' && c.word(2) === 'time') || (w1 === 'walked' && c.word(2) === 'distance')) {
        c.i += 3;
        return { k: 'var', name: w1, ...tspan(t) };
      }
      if (LIST_WORDS.has(w1) && c.word(2) === 'of') {
        c.i += 3;
        const target = parseElementsArg(c);
        return { k: 'elist', field: LIST_WORDS.get(w1)!, target, ...span(tspan(t), target) };
      }
      if ((FIELD_WORDS.includes(w1) || (c.peek(1)?.type === 'word' && isFieldWord(w1))) && c.word(2) === 'of') {
        const fieldTok = c.peek(1)!;
        c.i += 3;
        const of = parseOperand(c);
        return { k: 'prop', field: FIELD_WORDS.includes(w1) ? w1 : fieldTok.text, fieldSpan: tspan(fieldTok), of, ...span(tspan(t), of) };
      }
    }
    if (w === 'property' && (n?.type === 'string' || (n?.type === 'word' && c.word(2) === 'of'))) {
      c.i++;
      const f = c.next();
      if (!c.eatWord('of')) throw c.fail(`Expected \`of\` and the element after the property name, found ${describe(c.peek())}.`, 'For example: property "Pset_WallCommon.FireRating" of it.');
      const of = parseOperand(c);
      const fieldNode: Num | undefined = f.type === 'word' ? { k: 'var', name: f.text, ...tspan(f) } : undefined;
      return { k: 'prop', field: f.type === 'string' ? f.text : '', ...(fieldNode ? { fieldNode } : {}), fieldSpan: tspan(f), of, via: 'property', ...span(tspan(t), of) };
    }
    if (w === 'sort' && ['items', 'words', 'lines'].includes(c.word(1)) && c.word(2) === 'of') {
      const unit = CHUNK_ANY.get(c.word(1)) as 'item' | 'word' | 'line';
      c.i += 2;
      if (!c.eatWord('of')) throw c.fail(`Expected \`of\` and the text after \`sort ${unit}s\`, found ${describe(c.peek())}.`, `For example: sort ${unit}s of list descending.`);
      const of = parseOperand(c);
      let descending = false;
      let numeric = false;
      for (;;) {
        const o = c.word();
        if (o === 'descending' || o === 'ascending') descending = o === 'descending';
        else if (o === 'numeric' || o === 'numerically') numeric = true;
        else break;
        c.i++;
      }
      return { k: 'sort', unit, of, descending, numeric, ...span(tspan(t), tspan(c.last())) };
    }
    if (w === 'sort' && bareSortAhead(c)) {
      c.i++;
      const of = parseOperand(c);
      let descending = false;
      let numeric = false;
      let by: Num | undefined;
      for (;;) {
        const o = c.word();
        if (o === 'descending' || o === 'ascending') descending = o === 'descending';
        else if (o === 'numeric' || o === 'numerically') numeric = true;
        else if (o === 'by') {
          const f = c.peek(1);
          if (!f || (f.type !== 'word' && f.type !== 'string')) throw c.fail(`Expected the name of a field after \`by\`, found ${describe(f)}.`, 'For example: sort rows by status descending.');
          c.i++;
          by = { k: 'str', v: f.text, ...tspan(f) };
        } else break;
        c.i++;
      }
      return { k: 'sort', unit: 'item', of, descending, numeric, ...(by ? { by } : {}), ...span(tspan(t), tspan(c.last())) };
    }
    if ((CHUNK_ONE.has(w) || w === 'items') && looksLikeChunk(c)) {
      const unit = CHUNK_ONE.get(w) ?? 'item';
      c.i++;
      const index = parseExpr(c);
      let to: Num | undefined;
      if (c.eatWord('to')) to = parseExpr(c);
      if (!c.eatWord('of')) throw c.fail(`Expected \`of\` and the text after the ${unit} number, found ${describe(c.peek())}.`, `For example: ${unit} 2 of list.`);
      const of = parseOperand(c);
      return { k: 'chunk', unit, index, ...(to ? { to } : {}), of, ...span(tspan(t), of) };
    }
    if (c.rich) {
      if (BOOL_WORDS.has(w)) {
        c.i++;
        return { k: 'bool', v: BOOL_WORDS.get(w)!, ...tspan(t) };
      }
      if (w === 'there') {
        c.i++;
        if (!c.eatWord('is', 'are')) throw c.fail(`Expected \`is\` or \`are\` after \`there\`, found ${describe(c.peek())}.`, 'For example: there are class IfcDoor.');
        const none = !!c.eatWord('no');
        const target = parseElementsArg(c);
        return { k: 'there', target, none, ...span(tspan(t), target) };
      }
    }
    c.i++;
    return { k: 'var', name: t.text, ...tspan(t) };
  }
  if (t.type === 'punct' && t.text === '(') {
    c.i++;
    const e = c.rich ? parseOr(c) : parseExpr(c);
    const close = c.eatPunct(')');
    if (!close) throw c.fail(`Expected \`)\` to close the \`(\` at column ${t.col}, found ${describe(c.peek())}.`);
    return { ...e, line: t.line, col: t.col, end: close.end };
  }
  throw c.fail(`Expected a number, found ${describe(t)}.`, t.type === 'string' ? 'Numbers are written without quotes.' : undefined);
}
const parsePrimary = traced('Primary', parsePrimaryImpl);

/** `name(arg, arg)`: the name and the `(` touch. */
function parseCallImpl(c: Cursor): Num {
  const t = c.next();
  c.i++; // (
  const args: Num[] = [];
  if (!c.eatPunct(')')) {
    for (;;) {
      args.push(parseFull(c));
      if (c.eatPunct(',')) continue;
      break;
    }
    const close = c.eatPunct(')');
    if (!close) throw c.fail(`Expected \`,\` or \`)\` in the call of \`${t.text}\`, found ${describe(c.peek())}.`, `Close the call with \`)\`, like ${t.text}(1, 2).`);
    return { k: 'call', name: t.text, args, ...span(tspan(t), tspan(close)) };
  }
  return { k: 'call', name: t.text, args, ...span(tspan(t), tspan(c.last())) };
}
const parseCall = traced('CallExpr', parseCallImpl);

/** `sort <list> ...` with no `items of`: a word, text, `(` `[` or `{` follows, and it is not a word that ends an expression. */
function bareSortAhead(c: Cursor): boolean {
  if (c.word() !== 'sort') return false;
  const n = c.peek(1);
  if (!n) return false;
  if (n.type === 'punct') return n.text === '[' || n.text === '{' || n.text === '(';
  if (n.type === 'word') return !['is', 'and', 'or', 'then', 'into', 'to', 'contains', 'begins', 'ends', 'in', 'descending', 'ascending', 'numeric', 'numerically', 'by', 'of', 'mod', 'div', 'has'].includes(n.text.toLowerCase());
  return n.type === 'string';
}

/** At `elements where ...`, `elements in class ...`, `elements class ...` or `elements set ...` (k tokens ahead): `elements "id"` is a list of ids and is not this. */
function countedElementsAhead(c: Cursor, k: number): boolean {
  return c.word(k) === 'elements' && ['where', 'in', 'class', 'classes', 'set'].includes(c.word(k + 1));
}

/** `[a, b, c]` or `[]`. */
function parseListLitImpl(c: Cursor): Num {
  const open = c.next();
  const items: Num[] = [];
  if (!c.eatPunct(']')) {
    for (;;) {
      items.push(parseFull(c));
      if (c.eatPunct(',')) continue;
      break;
    }
    const close = c.eatPunct(']');
    if (!close) throw c.fail(`Expected \`,\` or \`]\` in the list that starts at column ${open.col}, found ${describe(c.peek())}.`, 'Write a list like [1, "two", it]; a list stays on one line.');
    return { k: 'list', items, ...span(tspan(open), tspan(close)) };
  }
  return { k: 'list', items, ...span(tspan(open), tspan(c.last())) };
}
const parseListLit = traced('ListLit', parseListLitImpl);

/** `{name: "Wall", height: 3}` or `{}`. A key is a word or quoted text. */
function parseRecordLitImpl(c: Cursor): Num {
  const open = c.next();
  const fields: Array<{ key: string; keySpan: Span; value: Num }> = [];
  if (!c.eatPunct('}')) {
    for (;;) {
      const k = c.peek();
      if (!k || (k.type !== 'word' && k.type !== 'string')) throw c.fail(`Expected a field name (a word or "quoted text") in the record, found ${describe(k)}.`, k?.type === 'number' ? `Write the name in double quotes: {"${k.text}": ...}.` : 'Write a record like {status: "Closed", priority: "High"}.');
      c.i++;
      if (!c.eatPunct(':')) throw c.fail(`Expected \`:\` after the field name \`${k.text}\`, found ${describe(c.peek())}.`, `For example: {${k.text}: "value"}.`);
      if (fields.some((f) => f.key === k.text)) throw c.fail(`The field \`${k.text}\` is given twice in this record.`, 'Give each field once.', k);
      const value = parseFull(c);
      fields.push({ key: k.text, keySpan: tspan(k), value });
      if (c.eatPunct(',')) continue;
      break;
    }
    const close = c.eatPunct('}');
    if (!close) throw c.fail(`Expected \`,\` or \`}\` in the record that starts at column ${open.col}, found ${describe(c.peek())}.`, 'Write a record like {status: "Closed", priority: "High"}; a record stays on one line.');
    return { k: 'record', fields, ...span(tspan(open), tspan(close)) };
  }
  return { k: 'record', fields, ...span(tspan(open), tspan(c.last())) };
}
const parseRecordLit = traced('RecordLit', parseRecordLitImpl);

/** What a change acts on: a name, or `item 2 of`, `the status of`, `field "k" of` in front of it (several, innermost last): `item 2 of the ids of R`. */
function parsePlaceImpl(c: Cursor): Place {
  const first = c.peek();
  const written: PlaceStep[] = [];
  for (;;) {
    const t = c.peek();
    const w = lowerWord(t);
    if (t && t.type === 'word' && w === 'item' && looksLikeChunk(c)) {
      c.i++;
      const index = parseExpr(c);
      if (!c.eatWord('of')) throw c.fail(`Expected \`of\` and the list after the item number, found ${describe(c.peek())}.`, 'For example: put 5 into item 2 of list.');
      written.push({ k: 'item', index, ...span(tspan(t), index) });
      continue;
    }
    if (t && t.type === 'word' && w === 'field' && kvKeyAhead(c)) {
      c.i++;
      const kt = c.next();
      c.i++; // of
      written.push({ k: 'field', key: kt.type === 'string' ? { k: 'str', v: kt.text, ...tspan(kt) } : { k: 'var', name: kt.text, ...tspan(kt) }, ...span(tspan(t), tspan(kt)) });
      continue;
    }
    if (t && t.type === 'word' && w === 'the' && c.peek(1)?.type === 'word' && c.word(2) === 'of') {
      const f = c.peek(1)!;
      c.i += 3;
      written.push({ k: 'field', key: { k: 'str', v: f.text, ...tspan(f) }, ...span(tspan(t), tspan(f)) });
      continue;
    }
    break;
  }
  const n = c.peek();
  if (!n || n.type !== 'word') throw c.fail(`Expected the name of a list or record, found ${describe(n)}.`, 'For example: item 2 of list, the status of row, or just list.');
  c.i++;
  return { name: n.text, nameSpan: tspan(n), steps: written.reverse(), ...span(first!, tspan(n)) };
}
const parsePlace = traced('Place', parsePlaceImpl);

/** Elements after `the count of` / `there are`: as everywhere, or in parentheses (needed when more follows a `where`). */
function parseElementsArgImpl(c: Cursor): Elements {
  try {
    return parseElementsArg1(c);
  } catch (e) {
    if (e instanceof ScriptError && /^Expected which elements/.test(e.message)) throw new ScriptError(e.message, e.line, e.col, e.end, `${e.hint ?? ''} ${COUNT_HINT}`.trim());
    throw e;
  }
}
const parseElementsArg = traced('ElementsArg', parseElementsArgImpl);

function parseElementsArg1(c: Cursor): Elements {
  const t = c.peek();
  if (t && t.type === 'punct' && t.text === '(') {
    let depth = 0;
    let j = c.i;
    for (; j < c.toks.length; j++) {
      const x = c.toks[j]!;
      if (x.type === 'punct' && x.text === '(') depth++;
      else if (x.type === 'punct' && x.text === ')' && --depth === 0) break;
    }
    if (j >= c.toks.length) throw c.fail(`Expected \`)\` to close the \`(\` at column ${t.col}.`, undefined, t);
    const inner = c.toks.slice(c.i + 1, j);
    if (inner.length === 0) throw c.fail('Expected which elements inside the parentheses.', ELEMENT_HELP, t);
    const ic = new Cursor(inner, c.lineNo);
    ic.state = c.state;
    skipElementsWord(ic);
    const e = nameInParens(ic) ?? parseElements(ic);
    if (!ic.atEnd) throw ic.fail(`I did not expect ${describe(ic.peek())} after the elements.`, 'Elements are `where <criteria>`, `class IfcDoor`, `set "Name"`, ... A criteria joins its tests with `and` inside the `where`: where class = IfcDoor and storey = "Level 1".');
    c.i = j + 1;
    return e;
  }
  skipElementsWord(c);
  return parseElements(c);
}

/**
 * In parentheses, one word that is no word of the elements language and no set word of an extension is a name (`select (doors)`): the value
 * of that name, a list of objects or one object. The criteria `(class IfcSlab)` and `(late)` are read as before. Any other value is
 * written as `the <fact> of x` or `element "id"`, which the elements language reads itself (parseElemBase).
 */
function nameInParens(ic: Cursor): Elements | null {
  const t = ic.peek();
  if (!t || t.type !== 'word' || ic.toks.length !== ic.i + 1) return null;
  const w = t.text.toLowerCase();
  if (ELEMENT_WORDS.includes(w) || OBJ_WORDS.has(w) || findSet(wordsAhead(ic), usedNs(ic))) return null;
  ic.i++;
  return { k: 'value', value: { k: 'var', name: t.text, ...tspan(t) }, ...tspan(t) };
}

/** `elements where ...`, `elements in class IfcDoor`: the word `elements` (and `in`) in front of a query is optional, so `the count of elements where ...` reads. */
function skipElementsWord(c: Cursor): void {
  if (!countedElementsAhead(c, 0)) return;
  c.i++;
  c.eatWord('in');
}

// ---- full expressions: or < and < not < comparison < & < arithmetic

/** A full expression: numbers, text, `&`, comparisons, `and` `or` `not`, `there are`, calls. */
export function parseFull(c: Cursor): Num {
  const was = c.rich;
  c.rich = true;
  try {
    return parseOr(c);
  } finally {
    c.rich = was;
  }
}

function parseOrImpl(c: Cursor): Num {
  let left = parseAnd(c);
  for (;;) {
    if (!c.eatWord('or')) return left;
    const right = parseAnd(c);
    left = { k: 'or', a: left, b: right, ...span(left, right) };
  }
}
const parseOr = traced('Cond', parseOrImpl);

function parseAndImpl(c: Cursor): Num {
  let left = parseNot(c);
  for (;;) {
    if (!c.eatWord('and')) return left;
    const right = parseNot(c);
    left = { k: 'and', a: left, b: right, ...span(left, right) };
  }
}
const parseAnd = traced('CAnd', parseAndImpl);

function parseNotImpl(c: Cursor): Num {
  const t = c.peek();
  if (t && t.type === 'word' && t.text.toLowerCase() === 'not') {
    c.i++;
    const a = parseNot(c);
    return { k: 'not', a, line: t.line, col: t.col, end: a.end };
  }
  return parseCmp(c);
}
const parseNot = traced('CNot', parseNotImpl);

/** `x in mm`: a number as that unit. Only when a unit word follows, so `is in`, `for each x in` and `the number of items in` read as before. */
function parseConvImpl(c: Cursor): Num {
  let left = parseExpr(c);
  while (c.word() === 'in' && c.peek(1)?.type === 'word' && unitOf(c.peek(1)!.text)) {
    c.i++;
    const u = c.next();
    const def = unitOf(u.text)!;
    const ka = kindOf(left);
    if (ka && ka !== def.kind) throw makeError('unit.kind-mismatch', { a: cap(KIND_NAME[ka]), b: KIND_NAME[def.kind], how: 'converted to' }, span(left, tspan(u)));
    left = { k: 'inUnit', a: left, unit: def.name, ...span(left, tspan(u)) };
  }
  return left;
}
const parseConv = traced('Conv', parseConvImpl);

function parseCmpImpl(c: Cursor): Num {
  const left = parseCat(c);
  const w = c.word();
  const w1 = c.word(1);
  if (w === 'matches') {
    c.i++;
    const exact = !!c.eatWord('exactly');
    if (c.atEnd) throw c.failEnd(`Expected a pattern after \`matches${exact ? ' exactly' : ''}\`.`, 'For example: name of it matches "D-###".');
    const pattern = parseCat(c);
    if (pattern.k === 'str') {
      const p = compilePattern(pattern.v);
      if (isPatternFault(p)) throw makeError('pattern.bad', { pattern: pattern.v, why: p.why }, pattern);
    }
    const nx = c.peek();
    if (nx && (nx.type === 'punct' || nx.type === 'word') && CMP_OPS.has(nx.text)) throw c.fail('Two comparisons in a row.', 'Join them with `and`: x matches "A*" and y > 1.');
    return { k: 'matches', a: left, pattern, exact, ...span(left, pattern) };
  }
  if (w === 'has' && w1 === 'field') {
    c.i += 2;
    const k = c.peek();
    if (!k || (k.type !== 'string' && k.type !== 'word')) throw c.fail(`Expected the name of a field after \`has field\`, found ${describe(k)}.`, 'For example: row has field "status".');
    c.i++;
    const key: Num = k.type === 'string' ? { k: 'str', v: k.text, ...tspan(k) } : { k: 'var', name: k.text, ...tspan(k) };
    return { k: 'hasField', of: left, key, ...span(left, tspan(k)) };
  }
  const textOp: { op: 'contains' | 'in' | 'notin' | 'begins' | 'ends'; skip: number } | null =
    w === 'contains' ? { op: 'contains', skip: 1 } : (w === 'begins' || w === 'ends') && w1 === 'with' ? { op: w, skip: 2 } : w === 'is' && w1 === 'in' ? { op: 'in', skip: 2 } : w === 'is' && w1 === 'not' && c.word(2) === 'in' ? { op: 'notin', skip: 3 } : null;
  if (textOp) {
    c.i += textOp.skip;
    const right = parseCat(c);
    return { k: 'textTest', op: textOp.op, a: left, b: right, ...span(left, right) };
  }
  if (w === 'is') {
    const is = parseIsTail(c, left);
    if (is) return is;
  }
  const t = c.peek();
  const op = t && (t.type === 'punct' || t.type === 'word') ? CMP_OPS.get(t.text) : undefined;
  if (!t || !op) return left;
  c.i++;
  const right = parseCat(c);
  const n = c.peek();
  if (n && (n.type === 'punct' || n.type === 'word') && CMP_OPS.has(n.text)) throw c.fail('Two comparisons in a row.', 'Join them with `and`: x > 1 and x < 5.');
  checkKinds(left, right, 'compared with');
  return { k: 'cmp', op, a: left, b: right, ...span(left, right) };
}
const parseCmp = traced('Cmp', parseCmpImpl);

/** After `a`, at the word `is`: `is empty`, `is unknown`, `is a number`, `is one of x, y`, `is not ...`, or `is <value>` (the same as `=`). `is in` is the caller's. */
function parseIsTail(c: Cursor, left: Num): Num | null {
  const isTok = c.peek()!;
  let k = 1;
  const not = c.word(1) === 'not';
  if (not) k = 2;
  const w = c.word(k);
  const done = (n: Num): Num => n;
  if (w === 'empty') {
    c.i += k + 1;
    return done({ k: 'isTest', test: 'empty', not, a: left, ...span(left, tspan(c.last())) });
  }
  if (w === 'unknown') {
    c.i += k + 1;
    return done({ k: 'isTest', test: 'unknown', not, a: left, ...span(left, tspan(c.last())) });
  }
  if ((w === 'a' || w === 'an') && c.word(k + 1) === 'number') {
    c.i += k + 2;
    return done({ k: 'isTest', test: 'number', not, a: left, ...span(left, tspan(c.last())) });
  }
  if (w === 'one' && c.word(k + 1) === 'of') {
    c.i += k + 2;
    const options: Num[] = [parseCat(c)];
    while (c.eatPunct(',')) options.push(parseCat(c));
    return done({ k: 'isTest', test: 'oneOf', not, a: left, options, ...span(left, options[options.length - 1]!) });
  }
  if (c.atEnd || !c.peek(k)) throw c.fail(`Expected a value, \`empty\`, \`unknown\`, \`a number\` or \`one of\` after \`${not ? 'is not' : 'is'}\`, found ${describe(c.peek(k))}.`, 'For example: if v is empty then, if v is unknown then, if v is not "A" then, if v is one of "A", "B" then.', isTok);
  c.i += k;
  const right = parseCat(c);
  const n = c.peek();
  if (n && (n.type === 'punct' || n.type === 'word') && CMP_OPS.has(n.text)) throw c.fail('Two comparisons in a row.', 'Join them with `and`: x > 1 and x < 5.');
  checkKinds(left, right, 'compared with');
  return { k: 'cmp', op: not ? '<>' : '=', a: left, b: right, ...span(left, right) };
}

function parseCatImpl(c: Cursor): Num {
  // `in <unit>` binds tighter than `&`: "Width " & w in mm converts w, not the joined text
  let left = parseConv(c);
  for (;;) {
    let space = false;
    if (c.eatPunct('&&')) space = true;
    else if (!c.eatPunct('&')) return left;
    const right = parseConv(c);
    left = { k: 'cat', a: left, b: right, ...(space ? { space: true } : {}), ...span(left, right) };
  }
}
const parseCat = traced('Cat', parseCatImpl);

/** A number with an optional unit word after it. */
function parseQuantityImpl(c: Cursor, units: Set<string>): Num {
  const first = c.peek();
  const n = parseExpr(c);
  const t = c.peek();
  const w = c.word();
  if (units.has(w)) {
    c.i++;
    return n;
  }
  if (units === SECOND_UNITS) {
    if (MINUTE_UNITS.has(w)) {
      c.i++;
      return { k: 'bin', op: '*', a: n, b: { k: 'num', v: 60, ...tspan(t!) }, ...span(n, tspan(t!)) };
    }
    // `minutez`: a word that is not an option or a keyword but is close to a time unit
    if (t && t.type === 'word' && !STOP_WORDS.has(w)) {
      const near = nearest(t.text, ['seconds', 'minutes']);
      if (near.length) throw unexpected(c, t, ['seconds', 'minutes'], 'Write the time with a unit: 2 seconds or 2 minutes.');
    }
    // a plain number, no unit written (`for 3`): kept for a warning
    if (n.k === 'num' && first?.type === 'number' && !first.unit && !first.length) return { ...n, bare: true };
  }
  return n;
}
const parseQuantity = traced('Quantity', parseQuantityImpl);

/** `issue <it|number|text>` after `to` / `examine` / `complete`: the issue a statement acts on. */
function parseIssueRef(c: Cursor, usage: string): Num {
  if (!c.eatWord('issue')) throw c.fail(`Expected \`issue\` and which one, found ${describe(c.peek())}.`, usage);
  if (c.atEnd) throw c.failEnd('Expected which issue after `issue`.', usage);
  return parseOperand(c);
}

type IssueOpt = 'over' | 'for' | 'at';

/** The options of the issue statements: `over N seconds`, `for N seconds`, `at N metres per second`. */
function parseIssueOptions(c: Cursor, allowed: IssueOpt[], usage: string): { over?: Num; for?: Num; at?: Num } {
  const o: { over?: Num; for?: Num; at?: Num } = {};
  while (!c.atEnd) {
    const t = c.peek()!;
    const w = lowerWord(t) as IssueOpt;
    if (t.type !== 'word' || !allowed.includes(w)) {
      throw unexpected(c, t, allowed, usage);
    }
    if (o[w] !== undefined) throw c.fail(`\`${w}\` is given twice in this statement.`);
    c.i++;
    if (w === 'at') {
      o.at = parseExpr(c);
      if (c.eatWord('metres', 'meters', 'metre', 'meter', 'm')) {
        if (c.eatPunct('/')) {
          if (!c.eatWord('s', 'sec')) throw c.fail(`Expected \`s\` after \`m/\`, found ${describe(c.peek())}.`, 'Write at 1.4 metres per second.');
        } else if (!c.eatWord('per') || !c.eatWord('second', 'seconds', 'sec', 's')) throw c.fail(`Expected \`per second\` after the metres, found ${describe(c.peek())}.`, 'Write at 1.4 metres per second.');
      } else if (c.word() === 'per') {
        throw c.fail('Expected `metres` before `per second`.', 'Write at 1.4 metres per second.');
      }
    } else o[w] = parseQuantity(c, SECOND_UNITS);
  }
  return o;
}

// ---------------------------------------------------------------- strings

/** `in <unit>` starts at token `at` from the cursor (`w in mm` inside a text). */
const unitAfter = (c: Cursor, at: number): boolean => c.peek(at)?.type === 'word' && c.peek(at)!.text.toLowerCase() === 'in' && c.peek(at + 1)?.type === 'word' && !!unitOf(c.peek(at + 1)!.text);

/** A value inside a text (`log`, a caption): units and `in <unit>` work as in a full expression (`log "w " & w in mm`). */
function parseStrValue(c: Cursor): Num {
  const was = c.rich;
  c.rich = true;
  try {
    return parseConv(c);
  } finally {
    c.rich = was;
  }
}

function parseStrImpl(c: Cursor, what: string): Str {
  const first = c.peek();
  if (!first) throw c.failEnd(`Expected ${what}.`, 'Write it in double quotes, like "Level 2".');
  const parts: StrPart[] = [];
  let endTok = first;
  for (;;) {
    const t = c.peek();
    if (!t) throw c.failEnd(`Expected ${what} after \`&\`.`);
    if (t.type === 'string') {
      c.i++;
      parts.push({ k: 'text', v: t.text });
    } else if (t.type === 'word' && ((c.peek(1)?.text === '(' && c.peek(1)!.col === t.end) || startsValue(c) || unitAfter(c, 1))) {
      parts.push({ k: 'num', n: parseStrValue(c) });
    } else if (t.type === 'word') {
      c.i++;
      parts.push({ k: 'name', name: t.text, span: tspan(t) });
    } else if (t.type === 'number' || (t.type === 'punct' && (t.text === '(' || t.text === '-' || t.text === '[' || t.text === '{'))) {
      parts.push({ k: 'num', n: parseStrValue(c) });
    } else {
      throw c.fail(`Expected ${what}, found ${describe(t)}.`, 'Write it in double quotes, like "Level 2".');
    }
    endTok = c.last();
    if (c.eatPunct('&&')) parts.push({ k: 'text', v: ' ' });
    else if (!c.eatPunct('&')) break;
  }
  return { parts, ...span(tspan(first), tspan(endTok)) };
}
const parseStr = traced('Str', parseStrImpl);

// ---------------------------------------------------------------- options

type OptionKey = 'over' | 'ease' | 'margin' | 'fading' | 'for' | 'by';
interface Options {
  by?: Num;
  over?: Num;
  ease?: Ease;
  margin?: Num;
  fading?: Num;
  for?: Num;
}

export const SOFT_WORDS = ['ghost', 'desaturate', 'highlight', 'clear', 'legend'] as const;
const OPTION_USAGE: Record<OptionKey, string> = {
  over: 'over N seconds',
  ease: 'ease in, ease out, ease in out or ease linear',
  margin: 'margin N',
  fading: 'fading over N seconds',
  for: 'for N seconds',
  by: 'by N',
};

function parseEaseImpl(c: Cursor): Ease {
  const t = c.peek();
  const w = lowerWord(t);
  if (w === 'linear') {
    c.i++;
    return 'linear';
  }
  if (w === 'inout' || w === 'inoutsine') {
    c.i++;
    return 'inOut';
  }
  if (w === 'in') {
    c.i++;
    if (c.eatWord('out')) return 'inOut';
    return 'in';
  }
  if (w === 'out') {
    c.i++;
    return 'out';
  }
  throw c.fail(`Expected \`in\`, \`out\`, \`in out\` or \`linear\` after \`ease\`, found ${describe(t)}.`, t ? didYouMean(t.text, ['in', 'out', 'linear']) : undefined);
}
const parseEase = traced('Ease', parseEaseImpl);

function parseOptions(c: Cursor, allowed: OptionKey[]): Options {
  const o: Options = {};
  while (!c.atEnd) {
    const t = c.peek()!;
    const w = lowerWord(t) as OptionKey;
    if (t.type !== 'word' || !allowed.includes(w)) {
      const usage = allowed.map((k) => `\`${OPTION_USAGE[k]}\``).join(', ');
      throw unexpected(c, t, allowed, `This statement can end with ${usage}.`);
    }
    if (o[w] !== undefined) throw c.fail(`\`${w}\` is given twice in this statement.`);
    c.i++;
    if (w === 'ease') o.ease = parseEase(c);
    else if (w === 'margin') o.margin = parseExpr(c);
    else if (w === 'by') o.by = parseExpr(c);
    else if (w === 'fading') {
      c.eatWord('over');
      o.fading = parseQuantity(c, SECOND_UNITS);
    } else o[w] = parseQuantity(c, SECOND_UNITS);
  }
  return o;
}

// ---------------------------------------------------------------- elements

/** The query text of a `where` clause, built from script tokens, and where each token starts in it. */
export function buildQuery(toks: readonly Tok[]): { text: string; starts: number[]; subs: QuerySub[]; cols: QueryCol[] } {
  let text = '';
  const starts: number[] = [];
  const subs: QuerySub[] = [];
  const cols: QueryCol[] = [];
  let valuePos = false;
  let betweenPending = false;
  let prevIn = false;
  const parens: boolean[] = [];
  let prev = '';
  let afterOperand = false; // the token before is a column (a word that is not a keyword, or a quoted name)
  for (const t of toks) {
    let piece = t.text;
    let pendingSub = '';
    const operandBefore: boolean = afterOperand;
    const inValue: boolean = valuePos;
    afterOperand = false;
    const wasIn = prevIn;
    prevIn = false;
    if (t.type === 'word') {
      const up = t.text.toUpperCase();
      if (QUERY_KEYWORDS.has(up)) {
        piece = up;
        if (up === 'LIKE') valuePos = true;
        else if (up === 'BETWEEN') {
          valuePos = true;
          betweenPending = true;
        } else if (up === 'AND' && betweenPending) {
          valuePos = true;
          betweenPending = false;
        } else if (up === 'IN') {
          prevIn = true;
          valuePos = false;
        } else if (up === 'TRUE' || up === 'FALSE' || up === 'NULL') valuePos = false;
        else valuePos = false;
      } else {
        piece = valuePos ? `'${t.text.replace(/'/g, "''")}'` : t.text;
        if (valuePos) pendingSub = t.text;
        else cols.push({ name: t.text, line: t.line, col: t.col, end: t.end });
        // `name contains "xd"`: after a column the word `contains` makes the next word or string a value (the query parser reads it as LIKE '%xd%')
        valuePos = !inValue && operandBefore && t.text.toLowerCase() === 'contains';
        afterOperand = !inValue && !valuePos;
      }
    } else if (t.type === 'string') {
      piece = valuePos ? `'${t.text.replace(/'/g, "''")}'` : `"${t.text.replace(/"/g, '""')}"`;
      if (!valuePos) cols.push({ name: t.text, line: t.line, col: t.col, end: t.end });
      valuePos = false;
      afterOperand = !inValue;
    } else if (t.type === 'number') {
      valuePos = false;
    } else if (t.text === '(') {
      parens.push(wasIn);
      valuePos = wasIn;
    } else if (t.text === ')') {
      parens.pop();
      valuePos = false;
    } else if (t.text === ',') {
      valuePos = parens[parens.length - 1] === true;
    } else if (t.text === '-') {
      /* a minus before a number keeps the value position */
    } else {
      valuePos = ['=', '==', '!=', '<>', '<', '<=', '>', '>='].includes(t.text);
    }
    const glue = text.length === 0 || prev === '(' || piece === ')' || piece === ',' || (prev === '-' && t.type === 'number');
    starts.push(text.length + (glue ? 0 : 1));
    if (pendingSub) subs.push({ at: text.length + (glue ? 0 : 1), len: piece.length, name: pendingSub });
    text += (glue ? '' : ' ') + piece;
    prev = piece;
  }
  return { text, starts, subs, cols };
}

/** `by <field> [ramp <name> [reversed]] [colours c, c] [from A to B] [steps N] [as categories|numbers]`, after the elements of a `tint`. */
function parseTintByImpl(c: Cursor): TintBy {
  c.i++; // by
  const f = c.peek();
  if (!f || (f.type !== 'word' && f.type !== 'string')) throw c.fail(`Expected the field to tint by after \`by\`, found ${describe(f)}.`, 'For example: tint everything by class, tint class IfcWall by "Pset_WallCommon.FireRating", or tint everything by fourd.percent ramp traffic.');
  c.i++;
  const out: TintBy = { field: f.text, fieldSpan: tspan(f) };
  const seen = new Set<string>();
  while (!c.atEnd) {
    const t = c.peek()!;
    const w = lowerWord(t);
    if (t.type !== 'word' || w === 'fading') break;
    if (!['ramp', 'colours', 'colors', 'from', 'steps', 'as'].includes(w)) throw unexpected(c, t, ['ramp', 'colours', 'from', 'steps', 'as', 'fading'], 'A tint by a field can have `ramp <name> [reversed]`, `colours c, c, ...`, `from A to B`, `steps N`, `as categories|numbers` and `fading over N`.');
    const key = w === 'colors' ? 'colours' : w;
    if (seen.has(key)) throw c.fail(`\`${w}\` is given twice in this statement.`);
    seen.add(key);
    const keyTok = t;
    c.i++;
    if (key === 'ramp') {
      const r = c.peek();
      if (!r || r.type !== 'word') throw c.fail(`Expected the name of a ramp after \`ramp\`, found ${describe(r)}.`, 'The ramps are viridis, heat, blues, traffic and diverging.');
      c.i++;
      out.ramp = { v: r.text, ...tspan(r) };
      if (c.eatWord('reversed')) out.reversed = true;
      out.rampSpan = span(tspan(keyTok), tspan(c.last()));
    } else if (key === 'colours') {
      const cols: Text[] = [];
      for (;;) {
        const col = c.peek();
        if (!col || !(col.type === 'colour' || col.type === 'word' || col.type === 'string')) throw c.fail(`Expected a colour, found ${describe(col)}.`, 'For example: colours red, green, #1e88e5.');
        c.i++;
        cols.push({ v: col.text, ...tspan(col) });
        if (!c.eatPunct(',')) break;
      }
      out.colours = cols;
    } else if (key === 'from') {
      out.from = parseExpr(c);
      if (!c.eatWord('to')) throw c.fail(`Expected \`to\` and the last value, found ${describe(c.peek())}.`, 'For example: from 0 to 100.');
      out.to = parseExpr(c);
    } else if (key === 'steps') out.steps = parseExpr(c);
    else {
      const a = c.peek();
      const aw = lowerWord(a);
      if (aw !== 'categories' && aw !== 'numbers') throw c.fail(`Expected \`categories\` or \`numbers\` after \`as\`, found ${describe(a)}.`, 'For example: as numbers.');
      c.i++;
      out.as = aw;
    }
  }
  return out;
}
const parseTintBy = traced('TintBy', parseTintByImpl);

const isColourTok = (t: Tok | undefined): boolean => !!t && (t.type === 'colour' || (t.type === 'word' && (t.text.toLowerCase() in COLOUR_NAMES || TINT_OFF.includes(t.text.toLowerCase()))));
const isOffTok = (t: Tok | undefined): boolean => !!t && t.type === 'word' && TINT_OFF.includes(t.text.toLowerCase());

/** Is a value due after this token (a comparison sign, `like`, an opening bracket, `and` ...)? Then the next word is a value, not a stop word. */
function valueDue(prev: Tok): boolean {
  return (prev.type === 'punct' && ['=', '==', '!=', '<>', '<', '<=', '>', '>=', '(', ','].includes(prev.text)) || (prev.type === 'word' && ['like', 'contains', 'between', 'and', 'or', 'not', 'in', 'is'].includes(prev.text.toLowerCase()));
}

/** Does a relation (`within 2 m of`, `connected to`, ...) start at token `i`? Only with its partner word (or number) next (A.6). */
function relationAt(toks: readonly Tok[], i: number): boolean {
  const t = toks[i];
  if (!t || t.type !== 'word') return false;
  const w = t.text.toLowerCase();
  if (!relationWords().has(w)) return false;
  for (const r of findRelations(w)) {
    const [, second] = r.def.words;
    if (second) {
      if (lowerWord(toks[i + 1]) === second) return true;
    } else if (r.def.starts ? r.def.starts(toks[i + 1], toks[i + 2]) : true) return true;
  }
  return false;
}

/** `the name of it` in value position of a criteria becomes one word, a fact of the loop row (read when the script compiles). */
function mergeFacts(toks: Tok[]): Tok[] {
  const out: Tok[] = [];
  for (let j = 0; j < toks.length; j++) {
    const t = toks[j]!;
    const prev = out[out.length - 1];
    if (t.type === 'word' && t.text.toLowerCase() === 'the' && prev && valueDue(prev) && toks[j + 1]?.type === 'word' && lowerWord(toks[j + 2]) === 'of' && lowerWord(toks[j + 3]) === 'it' && isFieldWord(toks[j + 1]!.text)) {
      const last = toks[j + 3]!;
      out.push({ type: 'word', text: `the ${toks[j + 1]!.text} of it`, line: t.line, col: t.col, end: last.end });
      j += 3;
    } else out.push(t);
  }
  return out;
}

function parseWhereImpl(c: Cursor, kw: Tok, trailing: 'colour' | 'off' | false = false): Elements {
  const toks: Tok[] = [];
  let depth = 0;
  while (!c.atEnd) {
    const t = c.peek()!;
    if (trailing && depth <= 0 && toks.length > 0 && (trailing === 'colour' ? isColourTok(t) : isOffTok(t))) {
      // `tint where class = IfcWall red`: the colour is the last word (or comes before `fading`), unless a value is due
      const n = c.peek(1);
      if (!valueDue(toks[toks.length - 1]!) && (!n || lowerWord(n) === 'fading' || (trailing === 'colour' && ['for'].includes(lowerWord(n))))) break;
    }
    if (t.type === 'punct' && t.text === '(') depth++;
    else if (t.type === 'punct' && t.text === ')') depth--;
    else if (depth <= 0 && t.type === 'word' && STOP_WORDS.has(t.text.toLowerCase())) break;
    else if (depth <= 0 && toks.length > 0 && t.type === 'word' && !valueDue(toks[toks.length - 1]!) && (relationAt(c.toks, c.i) || (t.text.toLowerCase() === 'in' && c.word(1) === 'order' && c.word(2) === 'of'))) break;
    else if (t.type === 'punct' && (t.text === '+' || t.text === '*' || t.text === '/' || t.text === '&')) {
      throw c.fail(`\`${t.text}\` cannot be used in a criteria query.`);
    }
    toks.push(t);
    c.i++;
  }
  if (toks.length === 0) {
    throw c.fail('Expected a condition after `where`.', 'For example: where class = IfcPump and storey = "Level 2".', kw);
  }
  const merged = mergeFacts(toks);
  const { text, starts, subs, cols } = buildQuery(merged);
  try {
    parseQuery(text);
  } catch (e) {
    if (e instanceof QueryError) {
      let k = 0;
      for (let j = 0; j < starts.length; j++) if (starts[j]! <= e.pos) k = j;
      const bad = merged[k]!;
      const hint = /expected AND, OR/i.test(e.bare) ? 'Put text values with spaces in double quotes, like storey = "Level 2".' : undefined;
      throw new ScriptError(`In the criteria: ${e.bare}.`, bad.line, bad.col, bad.end, hint);
    }
    throw e;
  }
  for (const sub of subs) {
    const m = /^the (\S+) of it$/.exec(sub.name);
    if (m) sub.fact = { field: m[1]! };
  }
  return { k: 'query', query: text, ...(subs.length ? { subs } : {}), ...(cols.length ? { cols } : {}), ...span(tspan(kw), tspan(toks[toks.length - 1]!)) };
}
const parseWhere = traced('Criteria', parseWhereImpl);

const ELEMENT_HELP = 'Write `where <criteria>`, `class IfcPump`, `set "Name"`, `the selection`, `everything`, `it`, `elements "id", "id"`, or `active`, `completed`, `critical`.';
const ELEMENT_WORDS = ['where', 'class', 'set', 'the', 'selection', 'everything', 'it', 'elements', 'active', 'completed', 'critical'];

/** Elements: a base narrowed by relations, left to right; or relations alone (everything, narrowed). */
function parseElementsImpl(c: Cursor, trailing: boolean | 'colour' | 'off' = false): Elements {
  const tr: 'colour' | 'off' | false = trailing === true ? 'colour' : trailing;
  const was = c.trailing;
  c.trailing = tr;
  try {
    const first = c.peek();
    if (!first) throw c.failEnd('Expected which elements.', ELEMENT_HELP);
    const start = tspan(first);
    const base: Elements | null = relationAt(c.toks, c.i) ? null : parseElemBase(c, tr);
    const relations: Array<{ ext: string; rel: string; node: unknown } & Span> = [];
    while (relationAt(c.toks, c.i)) relations.push(parseRelation(c));
    if (relations.length === 0) return base!;
    const end = relations[relations.length - 1]!;
    return { k: 'narrow', base, relations, ...span(start, end) };
  } finally {
    c.trailing = was;
    c.elemEnd = c.i;
  }
}
const parseElements = traced('Elements', parseElementsImpl);

function parseRelationImpl(c: Cursor): { ext: string; rel: string; node: unknown } & Span {
  const t = c.peek()!;
  const w = lowerWord(t);
  const hits = findRelations(w).filter((r) => {
    const [, second] = r.def.words;
    return second ? lowerWord(c.peek(1)) === second : r.def.starts ? r.def.starts(c.peek(1), c.peek(2)) : true;
  });
  const hit = hits[0]!;
  c.i += hit.def.words.length;
  const node = hit.def.parse(makeCtx(c, null));
  return { ext: hit.ext.ns, rel: hit.def.words.join(' '), node, ...span(tspan(t), tspan(c.last())) };
}
const parseRelation = traced('Relation', parseRelationImpl);

/** The word list of the tokens ahead (lower case words only, cut at the first other token), for set word lookup. */
function wordsAhead(c: Cursor, n = 4): string[] {
  const out: string[] = [];
  for (let k = 0; k < n; k++) {
    const x = c.peek(k);
    if (!x || x.type !== 'word') break;
    out.push(x.text.toLowerCase());
  }
  return out;
}

/** One base of an element expression. */
function parseElemBaseImpl(c: Cursor, trailing: 'colour' | 'off' | false = false): Elements {
  const t = c.peek();
  if (!t) throw c.failEnd('Expected which elements.', ELEMENT_HELP);
  const w = lowerWord(t);
  if (t.type === 'punct' && t.text === '(') {
    let depth = 0;
    let j = c.i;
    for (; j < c.toks.length; j++) {
      const x = c.toks[j]!;
      if (x.type === 'punct' && x.text === '(') depth++;
      else if (x.type === 'punct' && x.text === ')' && --depth === 0) break;
    }
    if (j >= c.toks.length) throw c.fail(`Expected \`)\` to close the \`(\` at column ${t.col}.`, undefined, t);
    const inner = c.toks.slice(c.i + 1, j);
    if (inner.length === 0) throw c.fail('Expected which elements inside the parentheses.', ELEMENT_HELP, t);
    const ic = new Cursor(inner, c.lineNo);
    ic.lengthOk = c.lengthOk;
    ic.state = c.state;
    const e = nameInParens(ic) ?? parseElements(ic);
    if (!ic.atEnd) throw ic.fail(`I did not expect ${describe(ic.peek())} after the elements.`, 'Elements are `where <criteria>`, `class IfcDoor`, `set "Name"`, ... A criteria joins its tests with `and` inside the `where`: where class = IfcDoor and storey = "Level 1".');
    c.i = j + 1;
    return { ...e, line: t.line, col: t.col, end: c.last().end };
  }
  if (t.type === 'word') {
    // a set word of an extension (`late`, `not started`, `clashes`): the longest match
    const ahead = wordsAhead(c);
    const sw = findSet(ahead, usedNs(c));
    // `active`, `completed` and `critical` are core words (live sets); only their dated form `active at date "..."` is read here
    if (sw && (!['where', 'class', 'classes', 'set', 'the', 'selection', 'everything', 'it', 'elements', 'active', 'completed', 'critical'].includes(w) || (['active', 'completed', 'critical'].includes(w) && sw.length > 1))) {
      if (isAmbiguous(sw.hit)) throw ambiguousError(sw.hit, ahead.slice(0, sw.length).join(' '), tspan(t));
      const hit = sw.hit;
      touch(c, hit.ext, tspan(t));
      const how = hit.def.how;
      if ('parse' in how) {
        c.i += sw.length; // the words are read; `parse` reads what follows them
        const node = how.parse(makeCtx(c, null));
        return { k: 'ext', ext: hit.ext.ns, set: hit.def.words.join(' '), node, ...span(tspan(t), tspan(c.last())) };
      }
      c.i += sw.length;
      return { k: 'ext', ext: hit.ext.ns, set: hit.def.words.join(' '), node: undefined, ...span(tspan(t), tspan(c.last())) };
    }
    if ((w !== 'set' && objNameAhead(c)) || (w === 'failures' && checkRefAhead(c))) {
      const value = parseOperand(c);
      return { k: 'value', value, ...span(tspan(t), value) };
    }
    switch (w) {
      case 'where':
        c.i++;
        return parseWhere(c, t, trailing);
      case 'active':
      case 'completed':
      case 'critical':
        c.i++;
        return { k: 'schedule', set: w, ...tspan(t) };
      case 'class':
      case 'classes': {
        c.i++;
        const names: Tok[] = [];
        for (;;) {
          const n = c.peek();
          if (!n || (n.type !== 'word' && n.type !== 'string')) throw c.fail(`Expected a class name after \`${t.text}\`, found ${describe(n)}.`, 'For example: class IfcPump, or class IfcPump, IfcPipeSegment.');
          c.i++;
          names.push(n);
          if (!c.eatPunct(',')) break;
        }
        const q = (n: Tok): string => `'${n.text.replace(/'/g, "''")}'`;
        const query = names.length === 1 ? `class = ${q(names[0]!)}` : `class IN (${names.map(q).join(', ')})`;
        // bare class names may be variables (`show class kind`): where each quoted name sits in the query
        const subs: QuerySub[] = [];
        let from = 0;
        for (const n of names) {
          const piece = q(n);
          const at = query.indexOf(piece, from);
          from = at + piece.length;
          if (n.type === 'word') subs.push({ at, len: piece.length, name: n.text });
        }
        return { k: 'query', query, subtypes: true, ...(subs.length ? { subs } : {}), ...span(tspan(t), tspan(names[names.length - 1]!)) };
      }
      case 'set': {
        c.i++;
        const n = c.peek();
        if (!n || n.type !== 'string') throw c.fail(`Expected the name of a selection set in double quotes after \`set\`, found ${describe(n)}.`, 'For example: set "Pumps".');
        c.i++;
        return { k: 'set', name: n.text, ...span(tspan(t), tspan(n)) };
      }
      case 'the':
        if (c.word(1) === 'selection') {
          c.i += 2;
          return { k: 'selection', ...span(tspan(t), tspan(c.last())) };
        }
        // `the fillers of it`, `the host of it`: a value of objects (a fact the elements language does not know)
        if (c.word(2) === 'of' && c.peek(1)?.type === 'word' && isFieldWord(c.word(1))) {
          const value = parseOperand(c);
          return { k: 'value', value, ...span(tspan(t), value) };
        }
        break;
      case 'selection':
        c.i++;
        return { k: 'selection', ...tspan(t) };
      case 'everything': {
        c.i++;
        if (c.word() === 'except') {
          c.i++;
          if (c.atEnd) throw c.failEnd('Expected which elements after `except`.', 'For example: everything except class IfcWall.');
          const of = parseElemBase(c, trailing);
          return { k: 'except', of, ...span(tspan(t), of) };
        }
        return { k: 'everything', ...tspan(t) };
      }
      case 'it':
        c.i++;
        return { k: 'it', ...tspan(t) };
      case 'elements': {
        c.i++;
        const ids: string[] = [];
        let endTok = t;
        for (;;) {
          const n = c.peek();
          if (!n || n.type !== 'string') throw c.fail(`Expected a GlobalId in double quotes, found ${describe(n)}.`, 'For example: elements "2O2Fr$t4X7Zf8NOew3FLOH", "0Ib9fvY1X9u8wNBF1eRZkH".');
          c.i++;
          ids.push(n.text);
          endTok = n;
          if (!c.eatPunct(',')) break;
        }
        return { k: 'gids', ids, ...span(tspan(t), tspan(endTok)) };
      }
      default:
        break;
    }
  }
  const dym = t.type === 'word' ? didYouMean(t.text, [...ELEMENT_WORDS, ...setStartWords()]) : '';
  throw c.fail(`Expected which elements, found ${describe(t)}.`, `${dym ? `${dym} ` : ''}${ELEMENT_HELP}`);
}
const parseElemBase = traced('ElemBase', parseElemBaseImpl);

// ---------------------------------------------------------------- extension plumbing

/** Per-parse state the free functions read through the cursor (the extensions named with `use`, and the ones touched). */
interface ParseState {
  used: ReadonlySet<string>;
  /** How often each word occurs in the script: a name that stands alone cannot be a variable that was set elsewhere. */
  seen: ReadonlyMap<string, number>;
  exts: Record<string, ExtUse>;
}
const NO_USED: ReadonlySet<string> = new Set();
function usedNs(c: Cursor): ReadonlySet<string> {
  return c.state?.used ?? NO_USED;
}
function touch(c: Cursor, ext: ScriptExtension, at: Span): void {
  const st = c.state;
  if (st && !st.exts[ext.ns] && !ext.hidden) st.exts[ext.ns] = { ns: ext.ns, options: [], at, explicit: false };
}
function ambiguousError(a: Ambiguous, name: string, at: Span): ScriptError {
  const [x, y] = a.ambiguous;
  return makeError('name.ambiguous', { name, a: x!.written, b: y!.written, ns: x!.ext.ns }, at);
}

/** The narrow facade an extension parses with. */
function makeCtx(c: Cursor, parser: Parser | null): ParseCtx {
  const here = (): Tok | undefined => c.peek();
  return {
    cursor: c,
    elements: (o) => parseElements(c, o?.trailing ?? false),
    elementBase: () => parseElemBase(c, c.trailing),
    expr: () => parseExpr(c),
    full: () => parseFull(c),
    str: (what) => parseStr(c, what),
    length: () => parseLength(c),
    quantity: () => parseQuantity(c, SECOND_UNITS),
    options: (allowed) => parseOptions(c, allowed as OptionKey[]) as ParsedOptions,
    end: (hintWords, usage) => endOfStatement(c, hintWords, usage),
    fail: (code, args = {}, at) => {
      const tok = at ?? here() ?? c.last();
      const sp: Span = 'type' in tok ? tspan(tok as Tok) : (tok as Span);
      return makeError(code, args, sp);
    },
  };
  void parser;
}

/** `20 mm`, `2m`, `0.5 metres`: a number and its unit; the unit is required. */
function parseLengthImpl(c: Cursor): Length {
  const first = c.peek();
  if (!first) throw c.failEnd('Expected a distance.', 'Write a number and a unit: 20 mm, 2 cm or 0.02 m.');
  const was = c.lengthOk;
  c.lengthOk = true;
  let v: Num;
  try {
    v = parseExpr(c);
  } finally {
    c.lengthOk = was;
  }
  const lastTok = c.last();
  if (lastTok.type === 'number' && lastTok.length && v.end === lastTok.end && (v.k === 'num' || v.k === 'neg')) return { v, unit: lastTok.length, ...span(tspan(first), tspan(lastTok)) };
  const w = c.peek();
  const lw = lowerWord(w);
  const UNITS: Record<string, 'm' | 'cm' | 'mm'> = { m: 'm', metre: 'm', metres: 'm', meter: 'm', meters: 'm', cm: 'cm', mm: 'mm' };
  if (w && w.type === 'word' && UNITS[lw]) {
    c.i++;
    return { v, unit: UNITS[lw]!, ...span(tspan(first), tspan(w)) };
  }
  const shown = first.type === 'number' ? first.text : v.k === 'var' ? v.name : 'it';
  if (w && w.type === 'word' && !['of', 'then', 'and', 'for', 'over', 'fading', 'with', 'by', 'ease', 'margin', 'around', 'to', 'from', 'colour', 'color', 'height', 'inner', 'radius', 'swing', 'width'].includes(lw)) throw makeError('value.length-unit-unknown', { unit: w.text }, tspan(w));
  throw makeError('value.length-unit-missing', { n: shown }, span(tspan(first), tspan(lastTok)));
}
const parseLength = traced('Length', parseLengthImpl);

// ---------------------------------------------------------------- statements

function endOfStatement(c: Cursor, hintWords: string[], usage: string): void {
  if (c.atEnd) return;
  throw unexpected(c, c.peek()!, hintWords, usage);
}

/** `collection.unknown`: the word after `in` is not a collection. */
function unknownCollection(w: Tok): ScriptError {
  const plurals = allCollections().map((x) => x.def.plural);
  const near = nearest(w.text, plurals);
  const fix = typoFix(tspan(w), w.text, near);
  return makeError('collection.unknown', { name: w.text, list: listText(plurals), best: fix?.[0]?.text ?? '' }, tspan(w), { suggestions: near, ...(fix ? { fix } : {}) });
}

/** `collection.item-mismatch`: the word after `each` is not what the collection after `in` holds. */
function collectionMismatch(given: Tok, def: { item: string; plural: string }): ScriptError {
  const at = tspan(given);
  return makeError('collection.item-mismatch', { plural: def.plural, item: def.item, given: given.text }, at, { fix: [{ line: at.line, col: at.col, end: at.end, text: def.item }] });
}

function parseValueImpl(c: Cursor): Value {
  const t = c.peek();
  if (!t) throw c.failEnd('Expected a value after `to`.', 'A number, on or off, or text in double quotes.');
  if (t.type === 'string') {
    c.i++;
    return { k: 'str', v: t.text, ...tspan(t) };
  }
  if (t.type === 'word') {
    const w = t.text.toLowerCase();
    const n = c.peek(1);
    const alone = !n || (n.type === 'word' && (STOP_WORDS.has(n.text.toLowerCase()) || n.text.toLowerCase() === 'over'));
    if (BOOL_WORDS.has(w) && alone) {
      c.i++;
      return { k: 'bool', v: BOOL_WORDS.get(w)!, ...tspan(t) };
    }
    if (alone) {
      c.i++;
      return { k: 'word', text: t.text, ...tspan(t) };
    }
  }
  const items: Num[] = [parseExpr(c)];
  while (c.eatPunct(',')) items.push(parseExpr(c));
  return { k: 'list', items, ...span(items[0]!, items[items.length - 1]!) };
}
const parseValue = traced('Value', parseValueImpl);

/** What closes the block being read: the word after `end`, and how messages call the block. */
interface Closer {
  /** The word `end` must be followed by. */
  word: string;
  /** What the block is called in messages: `if`, `repeat`, `on showFloor`. */
  kind: string;
  /** `if` blocks: an `else` was already read, so another one is a mistake. `try` blocks: the `catch` was read. */
  afterElse?: boolean;
  /** A block of the new forms (the generic loop): its messages come from the catalogue (`block.unclosed`, `block.wrong-end`); older blocks keep their wording. */
  v2?: boolean;
}
const blk = (kind: 'together' | 'repeat' | 'if'): Closer => ({ word: kind, kind });

/** The names a line that failed to parse would have defined (`put ... into n`, a loop variable, a handler): they are poisoned, so no follow-on error appears. */
function definesOf(toks: readonly Tok[]): { defines?: string[] } {
  const w = lowerWord(toks[0]);
  const names: string[] = [];
  if (w === 'put') {
    const i = toks.findIndex((t, j) => j > 0 && t.type === 'word' && t.text.toLowerCase() === 'into');
    const last = toks[toks.length - 1]!;
    if (i > 0 && last.type === 'word' && toks.length > i + 1) names.push(last.text.toLowerCase());
  } else if (w === 'repeat' && lowerWord(toks[1]) === 'with' && toks[2]?.type === 'word') names.push(toks[2]!.text.toLowerCase());
  else if (w === 'repeat' && lowerWord(toks[1]) === 'for') {
    const i = toks.findIndex((t, j) => j > 2 && t.type === 'word' && t.text.toLowerCase() === 'in');
    if (i === 4 && toks[3]?.type === 'word') names.push(toks[3].text.toLowerCase());
    else if (i === 6 && toks[3]?.type === 'word' && toks[5]?.type === 'word') names.push(toks[3].text.toLowerCase(), toks[5].text.toLowerCase());
  } else if ((w === 'on' || w === 'function') && toks[1]?.type === 'word') names.push(toks[1].text.toLowerCase());
  return names.length ? { defines: names } : {};
}
const article = (kind: string): string => (/^[aeiou]/.test(kind) ? 'an' : 'a');

class Parser {
  readonly errors: ScriptError[] = [];
  /** Bugs found while reading (anything thrown that is not a `ScriptError`), already as diagnostics. */
  readonly bugs: ScriptDiagnostic[] = [];
  /** The source lines, for the excerpt of a bug. */
  sourceLines: string[] = [];
  /** An error that is recorded and not thrown: it gets the rule path of the place it is recorded at. */
  private addError(e: ScriptError): void {
    markRule(e);
    this.errors.push(e);
  }
  /** A bug: something that is not a `ScriptError` was thrown while reading a line. The line is dropped; the others still parse. */
  private bug(e: unknown, sl: SourceLine): void {
    const t0 = sl.tokens[0]!;
    const d = internalDiagnostic(e, { line: sl.line, col: t0.col, end: sl.tokens[sl.tokens.length - 1]!.end }, 'parse', this.sourceLines);
    const rule = typeof e === 'object' && e !== null ? bugRules.get(e) : undefined;
    if (rule?.length && d.trace) d.trace.rule = rule;
    this.bugs.push(d);
  }
  private idx = 0;
  /** Set by parseBlock when an `else` line ended an `if` branch (the line is kept, the block goes on with the next branch). */
  private elseLine: SourceLine | null = null;
  /** Inside the body of a `function` or an `on` handler. */
  private defKind: 'function' | 'on' | null = null;
  /** The (lower case) name of the handler or function being read, for `exit <name>`. */
  private defName = '';
  /** How many `catch` parts enclose the line being read (a bare `throw` is allowed inside). */
  private catching = 0;
  /** Reading the body of a `check` block: `where` and `expect` lines are allowed. */
  private inCheck = false;
  /** How many `repeat` loops enclose the line being read. */
  private loops = 0;
  /** The handlers and functions the script defines (their lines are read first, so a call may come before the definition). */
  private readonly defNames = new Set<string>();
  /** The script has a `use "Name"` line: a statement it does not know may be a handler of that library (the compiler checks the name). */
  private readonly hasUse: boolean;
  /** The extensions named by `use` lines, and the ones the script touches. */
  private readonly state: ParseState;
  /** Open blocks, outermost first, for `end` words that name an outer block. */
  private readonly open: Array<{ closer: Closer; line: number }> = [];
  /** An `end` closed an outer block: the index in `open` the unwinding stops at. */
  private unwindTo: number | null = null;
  /** `use <ext>` lines seen: the options each had, to find a second line with other options. */
  private readonly useSeen = new Map<string, { line: number; shown: string; key: string }>();
  constructor(private readonly lines: SourceLine[], known: Iterable<string> = []) {
    const used = new Set<string>();
    for (const sl of lines) if (lowerWord(sl.tokens[0]) === 'use' && sl.tokens[1]?.type === 'word' && extension(lowerWord(sl.tokens[1]))) used.add(lowerWord(sl.tokens[1]));
    const seen = new Map<string, number>();
    for (const sl of lines) for (const t of sl.tokens) if (t.type === 'word') seen.set(t.text.toLowerCase(), (seen.get(t.text.toLowerCase()) ?? 0) + 1);
    // names the script starts with (the xray live session's names) were set elsewhere: they count as seen twice
    for (const k of known) seen.set(k.toLowerCase(), (seen.get(k.toLowerCase()) ?? 0) + 2);
    this.state = { used, seen, exts: {} };
    this.hasUse = lines.some((sl) => lowerWord(sl.tokens[0]) === 'use' && sl.tokens[1]?.type === 'string');
    for (const sl of lines) {
      const f = lowerWord(sl.tokens[0]);
      const n = sl.tokens[1];
      if ((f === 'on' || f === 'function') && n && n.type === 'word') this.defNames.add(n.text.toLowerCase());
    }
  }

  private cur(toks: Tok[], line: number): Cursor {
    const c = new Cursor(toks, line);
    c.state = this.state;
    return c;
  }

  parseProgram(): Program {
    const body = this.parseBlock(null, 0, 0);
    return { body, ...(Object.keys(this.state.exts).length ? { exts: this.state.exts } : {}) };
  }

  /** The error of a block that was never closed, at its opener. */
  private unclosedError(b: { closer: Closer; line: number }, lastLine: number): ScriptError {
    const l = this.lines.find((x) => x.line === b.line);
    const t = l?.tokens[0];
    const at: Span = { line: b.line, col: t?.col ?? 1, end: t?.end ?? 2 };
    if (b.closer.v2) {
      const text = this.lines.find((x) => x.line === lastLine)?.text ?? '';
      const indent = /^\s*/.exec(l?.text ?? '')![0];
      return makeError('block.unclosed', { kind: b.closer.kind, word: b.closer.word, last: lastLine }, at, { fix: [{ line: lastLine, col: text.length + 1, end: text.length + 1, text: `\n${indent}end ${b.closer.word}` }] });
    }
    return new ScriptError(`The \`${b.closer.kind}\` on line ${b.line} has no \`end ${b.closer.word}\`.`, b.line, at.col, at.end, `Add a line \`end ${b.closer.word}\` after its last statement.`);
  }

  /** Statements until the `end` of the block (or the end of the script). Returns at the line after `end`. */
  private parseBlock(closer: Closer | null, openLine: number, depth: number): Stmt[] {
    return inRules(['Script'], () => this.parseBlockImpl(closer, openLine, depth));
  }
  private parseBlockImpl(closer: Closer | null, openLine: number, depth: number): Stmt[] {
    const body: Stmt[] = [];
    if (closer) this.open.push({ closer, line: openLine });
    const myIdx = this.open.length - 1;
    let lastLine = openLine;
    try {
      while (this.idx < this.lines.length) {
        const sl = this.lines[this.idx]!;
        const c = this.cur(sl.tokens, sl.line);
        const first = c.word();
        if (first === 'else') {
          this.idx++;
          if (closer && closer.word === 'if' && !closer.afterElse) {
            this.elseLine = sl;
            return body;
          }
          const t = c.peek()!;
          let msg: string;
          let hint: string;
          if (!closer) {
            msg = '`else` has no `if` before it.';
            hint = '`else` goes between the branches of an `if ... end if`.';
          } else if (closer.word === 'if') {
            msg = `\`else\` comes after the \`else\` of the \`if\` on line ${openLine}; an \`if\` has one \`else\`, last.`;
            hint = 'Use `else if <condition> then` for another branch before it.';
          } else {
            msg = `\`else\` is inside ${article(closer.kind)} \`${closer.kind}\` (line ${openLine}), not directly in an \`if\`.`;
            hint = `Close the \`${closer.kind}\` with \`end ${closer.word}\` before \`else\`.`;
          }
          this.addError(new ScriptError(msg, t.line, t.col, t.end, hint));
          continue;
        }
        if (first === 'catch') {
          this.idx++;
          if (closer && closer.word === 'try' && !closer.afterElse) {
            this.elseLine = sl;
            return body;
          }
          const t = c.peek()!;
          const what = !closer ? '`catch` has no `try` before it.' : closer.word === 'try' ? `\`catch\` comes after the \`catch\` of the \`try\` on line ${openLine}; a \`try\` has one \`catch\`.` : `\`catch\` is inside ${article(closer.kind)} \`${closer.kind}\` (line ${openLine}), not directly in a \`try\`.`;
          this.addError(makeError('block.catch-misplaced', { what }, tspan(t)));
          continue;
        }
        if (first === 'end') {
          this.idx++;
          const what = c.word(1);
          const endTok = c.peek(1);
          if (closer === null) {
            this.addError(c.fail(`\`end${what ? ` ${what}` : ''}\` has no block to close.`, 'Every `end` closes a block above it: `end together`, `end repeat`, `end if`, or `end <name>` for a handler or a function.', c.peek()));
            continue;
          }
          if (!endTok || what !== closer.word) {
            // `end` names a block further out: the blocks in between were never closed (reported at their openers), and it closes that one
            let k = -1;
            if (endTok) for (let i = myIdx - 1; i >= 0; i--) if (this.open[i]!.closer.word === what) { k = i; break; }
            if (k >= 0) {
              for (let i = myIdx; i > k; i--) this.addError(this.unclosedError(this.open[i]!, sl.line - 1));
              this.unwindTo = k;
              return body;
            }
            if (closer.v2) {
              this.addError(makeError('block.wrong-end', { given: endTok?.text ?? '', kind: closer.kind, line: openLine, word: closer.word }, endTok ? tspan(endTok) : tspan(c.peek()!)));
            } else {
              this.addError(
                c.fail(
                  endTok ? `\`end ${endTok.text}\` does not match: the open block (line ${openLine}) is ${article(closer.kind)} \`${closer.kind}\`.` : `\`end\` needs the block name: \`end ${closer.word}\`.`,
                  `Write \`end ${closer.word}\` to close the \`${closer.kind}\` of line ${openLine}.`,
                  endTok ?? c.peek(),
                ),
              );
            }
            return body;
          }
          if (c.peek(2)) this.addError(c.fail(`I did not expect ${describe(c.peek(2))} after \`end ${closer.word}\`.`, undefined, c.peek(2)));
          return body;
        }
        this.idx++;
        lastLine = sl.line;
        try {
          const stmt = this.parseStatement(c, sl, depth);
          if (stmt && !(stmt.kind === 'error' && !stmt.defines?.length)) body.push(stmt);
        } catch (e) {
          if (e instanceof ScriptError) {
            this.addError(e);
            const node: Stmt = { kind: 'error', ...definesOf(sl.tokens), line: sl.line, col: sl.tokens[0]!.col, end: sl.tokens[sl.tokens.length - 1]!.end };
            // only a failed line that would have defined a name stays in the tree (it poisons the name, R3)
            if (node.kind === 'error' && node.defines?.length) body.push(node);
          } else this.bug(e, sl);
        }
        if (this.unwindTo !== null) {
          if (this.unwindTo === myIdx) this.unwindTo = null;
          return body;
        }
      }
      if (closer !== null) this.addError(this.unclosedError({ closer, line: openLine }, this.lines.length ? this.lines[this.lines.length - 1]!.line : openLine));
      return body;
    } finally {
      if (closer) this.open.pop();
    }
  }

  /** The body of a `repeat` loop: `exit repeat` and `next repeat` are allowed inside. */
  private loopBody(sl: SourceLine, depth: number, v2 = false): Stmt[] {
    this.loops++;
    try {
      return this.parseBlock(v2 ? { ...blk('repeat'), v2: true } : blk('repeat'), sl.line, depth + 1);
    } finally {
      this.loops--;
    }
  }

  /** A statement, checked against where it stands: a function only computes. */
  private parseStatement(c: Cursor, sl: SourceLine, depth: number): Stmt | null {
    return inRules(['Statement', ...statementRules(sl.tokens)], () => this.parseStatementChecked(c, sl, depth));
  }
  private parseStatementChecked(c: Cursor, sl: SourceLine, depth: number): Stmt | null {
    const stmt = this.parseStatement1(c, sl, depth);
    if (stmt && this.defKind === 'function' && !FUNCTION_KINDS.has(stmt.kind)) {
      throw new ScriptError(`A function cannot do this: it only computes a value.`, stmt.line, stmt.col, stmt.end, 'Use `put`, `if`, `repeat` and `return` in a function; a handler (`on name ... end name`) can move the camera, show and hide, and wait.');
    }
    return stmt;
  }

  private parseStatement1(c: Cursor, sl: SourceLine, depth: number): Stmt | null {
    const t0 = c.peek()!;
    const first = lowerWord(t0);
    const lineSpan = (): Span => span(tspan(t0), tspan(sl.tokens[sl.tokens.length - 1]!));
    if (t0.type !== 'word') throw c.fail(`A statement starts with a word, not ${describe(t0)}.`, `Statements: ${STATEMENT_WORDS.filter((w) => w !== 'end').join(', ')}.`);
    c.i++;
    // a handler of the script wins over the soft words and the words of the extensions (`on highlight` keeps calling the handler)
    if (this.defNames.has(first) && !(STATEMENT_WORDS as readonly string[]).includes(first)) return this.parseCallStmt(c, t0, lineSpan());
    switch (first) {
      case 'fly': {
        if (!c.eatWord('to')) throw c.fail(`Expected \`to\` after \`fly\`, found ${describe(c.peek())}.`, 'For example: fly to class IfcPump over 3 seconds.');
        if ((c.word() === 'view' || c.word() === 'shot') && c.peek(1)?.type === 'string') {
          const shot = c.word() === 'shot';
          c.i++;
          const name = c.next();
          const o = parseOptions(c, ['over', 'ease']);
          return { kind: 'flyView', name: name.text, ...(shot ? { shot: true } : {}), ...o, ...lineSpan() } as Stmt;
        }
        if (c.word() === 'issue') {
          const usage = 'For example: fly to issue it over 3 seconds.';
          c.i++;
          if (c.atEnd) throw c.failEnd('Expected which issue after `issue`.', usage);
          const issue = parseOperand(c);
          const o = parseIssueOptions(c, ['over'], usage);
          return { kind: 'issueFly', issue, ...(o.over ? { over: o.over } : {}), ...lineSpan() };
        }
        const target = parseElements(c);
        const o = parseOptions(c, ['over', 'ease', 'margin']);
        return { kind: 'flyTo', target, ...o, ...lineSpan() } as Stmt;
      }
      case 'add':
      case 'subtract': {
        const value = parseExpr(c);
        const word = first === 'add' ? 'to' : 'from';
        if (!c.eatWord(word)) throw c.fail(`Expected \`${word}\` and a name after the number, found ${describe(c.peek())}.`, first === 'add' ? 'For example: add 1 to count.' : 'For example: subtract 1 from count.');
        const n = c.peek();
        if (!n || n.type !== 'word') throw c.fail(`Expected the name of a number you put, found ${describe(n)}.`);
        c.i++;
        endOfStatement(c, [], first === 'add' ? 'An add statement is `add <number> to <name>`.' : 'A subtract statement is `subtract <number> from <name>`.');
        return { kind: 'add', value, name: n.text, nameSpan: tspan(n), sign: first === 'add' ? 1 : -1, ...lineSpan() };
      }
      case 'global': {
        if (!this.defKind) throw new ScriptError('`global` is outside a handler or a function.', t0.line, t0.col, t0.end, 'Write it inside `on name ... end name` or `function name ... end name`, to use the names of the script there.');
        const names: Array<{ name: string; span: Span }> = [];
        for (;;) {
          const n = c.peek();
          if (!n || n.type !== 'word') throw c.fail(`Expected the name of a script-level name after \`global\`, found ${describe(n)}.`, 'For example: global total, count.');
          c.i++;
          names.push({ name: n.text, span: tspan(n) });
          if (!c.eatPunct(',')) break;
        }
        endOfStatement(c, [], 'A global line is `global name` or `global name, name`.');
        return { kind: 'global', names, ...lineSpan() };
      }
      case 'ask': {
        const question = parseStr(c, 'the question');
        let def: Str | undefined;
        if (c.eatWord('default')) def = parseStr(c, 'the default answer');
        endOfStatement(c, ['default'], 'An ask statement is `ask "Question"` or `ask "Question" default "x"`; the answer is `it`.');
        return { kind: 'ask', question, ...(def ? { default: def } : {}), ...lineSpan() };
      }
      case 'answer': {
        const text = parseStr(c, 'the text to show');
        const buttons: Str[] = [];
        if (c.eatWord('with')) {
          for (;;) {
            buttons.push(parseStr(c, 'a button label'));
            if (!c.eatPunct(',')) break;
          }
        }
        endOfStatement(c, ['with'], 'An answer statement is `answer "Text"` or `answer "Text" with "A", "B"`; the button chosen is `it`.');
        return { kind: 'answer', text, buttons, ...lineSpan() };
      }
      case 'confirm': {
        const text = parseStr(c, 'the question to confirm');
        endOfStatement(c, [], 'A confirm statement is `confirm "Text"`; `it` is yes or no.');
        return { kind: 'confirm', text, ...lineSpan() };
      }
      case 'stop': {
        if (c.word() === 'task') {
          c.i++;
          let message: Str | undefined;
          if (!c.atEnd) message = parseStr(c, 'the message');
          endOfStatement(c, [], 'A stop statement is `stop task` or `stop task "message"`.');
          return { kind: 'stopTask', ...(message ? { message } : {}), ...lineSpan() };
        }
        if (c.word() === 'on' && c.word(1) === 'error') {
          c.i += 2;
          endOfStatement(c, [], 'Write `stop on error`.');
          return { kind: 'onError', stop: true, ...lineSpan() };
        }
        throw c.fail(`Expected \`task\` or \`on error\` after \`stop\`, found ${describe(c.peek())}.`, 'Write `stop task` to end a task, or `stop on error` to stop at the first refused operator.');
      }
      case 'script':
        throw new ScriptError('`script task` is only the first line of a script.', t0.line, t0.col, t0.end, 'Put `script task` on the first line (comments may come before it) to make the script a task.');
      case 'log': {
        const text = parseStr(c, 'the text to log');
        endOfStatement(c, [], 'A log statement is `log "text"`, or `log "text " & the title of it`.');
        return { kind: 'log', text, ...lineSpan() };
      }
      case 'cut': {
        if (!c.eatWord('levels')) throw c.fail(`Expected \`levels\` after \`cut\`, found ${describe(c.peek())}.`, 'For example: cut levels auto.');
        const m = c.eatWord('on', 'off', 'auto');
        if (!m) throw c.fail(`Expected on, off or auto after \`cut levels\`, found ${describe(c.peek())}.`, 'For example: cut levels off.');
        endOfStatement(c, [], 'A cut statement is `cut levels on`, `cut levels off` or `cut levels auto`.');
        return { kind: 'cutLevels', mode: m.text.toLowerCase(), ...lineSpan() };
      }
      case 'speed': {
        if (!c.eatWord('up')) throw c.fail(`Expected \`up\` after \`speed\`, found ${describe(c.peek())}.`, 'For example: speed up 4 times.');
        const factor = parseExpr(c);
        c.eatWord('times', 'time', 'x');
        endOfStatement(c, [], 'A speed statement is `speed up N times`.');
        return { kind: 'speed', factor, ...lineSpan() };
      }
      case 'walk': {
        const usage = 'For example: walk to issue it at 1.4 metres per second, or walk to issue it over 6 seconds.';
        if (!c.eatWord('to')) throw c.fail(`Expected \`to\` after \`walk\`, found ${describe(c.peek())}.`, usage);
        const issue = parseIssueRef(c, usage);
        const o = parseIssueOptions(c, ['at', 'over'], usage);
        if (o.at && o.over) throw c.fail('A walk takes either `at` a pace or `over` a time, not both.', usage);
        return { kind: 'issueWalk', issue, ...(o.at ? { speed: o.at } : {}), ...(o.over ? { over: o.over } : {}), ...lineSpan() };
      }
      case 'examine': {
        const usage = 'For example: examine issue it for 4 seconds.';
        const issue = parseIssueRef(c, usage);
        const o = parseIssueOptions(c, ['for'], usage);
        return { kind: 'issueExamine', issue, ...(o.for ? { for: o.for } : {}), ...lineSpan() };
      }
      case 'complete': {
        const usage = 'For example: complete issue it.';
        const issue = parseIssueRef(c, usage);
        endOfStatement(c, [], usage);
        return { kind: 'issueStatus', issue, complete: true, ...lineSpan() };
      }
      case 'orbit': {
        const degrees = parseQuantity(c, DEGREE_UNITS);
        let about: Elements | undefined;
        if (c.eatWord('about')) about = parseElements(c);
        const o = parseOptions(c, ['over', 'ease']);
        return { kind: 'orbit', degrees, ...(about ? { about } : {}), ...o, ...lineSpan() };
      }
      case 'set': {
        if (c.word() === 'status' && c.word(1) === 'of') {
          const usage = 'For example: set status of issue it to "Closed".';
          c.i += 2;
          const issue = parseIssueRef(c, usage);
          if (!c.eatWord('to')) throw c.fail(`Expected \`to\` and the new status, found ${describe(c.peek())}.`, usage);
          const status = parseStr(c, 'the new status');
          endOfStatement(c, [], usage);
          return { kind: 'issueStatus', issue, status, ...lineSpan() };
        }
        if (c.word() === 'the' && c.word(1) === 'random' && c.word(2) === 'seed') {
          c.i += 3;
          if (!c.eatWord('to')) throw c.fail(`Expected \`to\` and a number after \`set the random seed\`, found ${describe(c.peek())}.`, 'For example: set the random seed to 7.');
          const value = parseExpr(c);
          endOfStatement(c, [], 'A seed statement is `set the random seed to N`.');
          return { kind: 'seed', value, ...lineSpan() };
        }
        const p = c.peek();
        if (!p || p.type !== 'word') throw c.fail(`Expected the setting to change, found ${describe(p)}.`, 'For example: set xray.alphaMax to 0.3 over 2 seconds.');
        c.i++;
        if (!c.eatWord('to')) throw c.fail(`Expected \`to\` after the setting \`${p.text}\`, found ${describe(c.peek())}.`, `For example: set ${p.text} to 0.5.`);
        const value = parseValue(c);
        const o = parseOptions(c, ['over', 'ease']);
        return { kind: 'set', path: p.text, pathSpan: tspan(p), value, ...o, ...lineSpan() } as Stmt;
      }
      case 'mode': {
        const m = c.peek();
        if (!m || m.type !== 'word') throw c.fail(`Expected a mode name, found ${describe(m)}.`, `The modes are ${MODE_WORDS.join(', ')}.`);
        c.i++;
        let name = m.text;
        let last = m;
        if (name.toLowerCase() === 'see') {
          // `see-through` and `see through` are the See-through mode (the lexer splits the hyphen)
          const dash = c.peek();
          if (dash && dash.type === 'punct' && dash.text === '-') c.i++;
          const th = c.peek();
          if (th && th.type === 'word' && th.text.toLowerCase() === 'through') {
            c.i++;
            name = 'seethrough';
            last = th;
          }
        }
        endOfStatement(c, [], 'A mode statement is just `mode <name>`.');
        return { kind: 'mode', mode: name, modeSpan: name === m.text ? tspan(m) : { ...tspan(m), end: tspan(last).end }, ...lineSpan() };
      }
      case 'apply': {
        if (!c.eatWord('preset')) throw c.fail(`Expected \`preset\` after \`apply\`, found ${describe(c.peek())}.`, 'For example: apply preset "Peelback".');
        const n = c.peek();
        if (!n || n.type !== 'string') throw c.fail(`Expected the preset id or name in double quotes, found ${describe(n)}.`, 'For example: apply preset "Peelback".');
        c.i++;
        endOfStatement(c, [], 'An apply statement is just `apply preset "name"`.');
        return { kind: 'preset', name: n.text, nameSpan: tspan(n), ...lineSpan() };
      }
      case 'show':
      case 'hide':
      case 'isolate': {
        if (first !== 'isolate' && ['issues', 'drawings'].includes(c.word())) {
          const o: { issues?: boolean; drawings?: boolean } = {};
          for (;;) {
            const w = c.word();
            if (w !== 'issues' && w !== 'drawings') throw c.fail(`Expected \`issues\` or \`drawings\`, found ${describe(c.peek())}.`, `For example: ${first} issues, or ${first} issues and drawings.`);
            if (o[w] !== undefined) throw c.fail(`\`${w}\` is given twice in this statement.`);
            c.i++;
            o[w] = first === 'show';
            if (!c.eatPunct(',') && !c.eatWord('and')) break;
          }
          endOfStatement(c, [], `Write ${first} issues, ${first} drawings, or ${first} issues and drawings.`);
          return { kind: 'overlays', ...o, ...lineSpan() };
        }
        const target = parseElements(c);
        const o = parseOptions(c, ['fading']);
        return { kind: 'visibility', op: first, target, ...(o.fading ? { fading: o.fading } : {}), ...lineSpan() };
      }
      case 'select': {
        if (c.word() === 'issues' || c.word() === 'issue' || (c.word() === 'all' && c.word(1) === 'issues')) return this.parseIssuesExt(c, t0, first, lineSpan());
        if (c.word() === 'nothing' || c.word() === 'none') {
          c.i++;
          endOfStatement(c, [], '`select nothing` takes nothing after it.');
          return { kind: 'select', target: null, ...lineSpan() };
        }
        const target = parseElements(c);
        endOfStatement(c, [], 'A select statement is `select <elements>` or `select nothing`.');
        return { kind: 'select', target, ...lineSpan() };
      }
      case 'caption': {
        const title = parseStr(c, 'the caption text');
        let text: Str | undefined;
        const n = c.peek();
        // `over` and `ease` belong to moves; a caption only lasts `for N`. Say so instead of reading them as caption text.
        if (n && n.type === 'word' && ['over', 'ease', 'fading'].includes(n.text.toLowerCase())) {
          throw new ScriptError(`A caption does not take \`${n.text}\`.`, n.line, n.col, n.end, 'Write `for N seconds` to say how long the caption shows.');
        }
        if (n && (n.type === 'string' || (n.type === 'word' && n.text.toLowerCase() !== 'for'))) text = parseStr(c, 'the caption text');
        const o = parseOptions(c, ['for']);
        return { kind: 'caption', title, ...(text ? { text } : {}), ...(o.for ? { for: o.for } : {}), ...lineSpan() };
      }
      case 'label': {
        const target = parseElements(c);
        if (!c.eatWord('with')) throw c.fail(`Expected \`with\` and the fields to show, found ${describe(c.peek())}.`, 'For example: label class IfcPump with name, storey for 4 seconds.');
        const fields: string[] = [];
        for (;;) {
          const f = c.peek();
          if (!f || (f.type !== 'word' && f.type !== 'string')) throw c.fail(`Expected a field name, found ${describe(f)}.`, 'Fields: name, class, storey, or a property as "Pset_X.Prop".');
          if (f.type === 'word' && f.text.toLowerCase() === 'for') throw c.fail('Expected a field name before `for`.', 'Fields: name, class, storey, or a property as "Pset_X.Prop".');
          c.i++;
          fields.push(f.text);
          if (!c.eatPunct(',')) break;
        }
        const o = parseOptions(c, ['for']);
        return { kind: 'label', target, fields, ...(o.for ? { for: o.for } : {}), ...lineSpan() };
      }
      case 'hover': {
        const target = parseElements(c);
        const o = parseOptions(c, ['for']);
        return { kind: 'hover', target, ...(o.for ? { for: o.for } : {}), ...lineSpan() };
      }
      case 'wait': {
        const seconds = parseQuantity(c, SECOND_UNITS);
        endOfStatement(c, [], 'A wait statement is `wait N seconds`.');
        return { kind: 'wait', seconds, ...lineSpan() };
      }
      case 'put': {
        const value = parseFull(c);
        if (!c.eatWord('into')) throw c.fail(`Expected \`into\` and a name after the value, found ${describe(c.peek())}.`, 'For example: put 2 * 3 into pause, or put "Level " & 2 into name.');
        if (c.word() === 'value' && kvKeyAhead(c)) {
          c.i++;
          const kt = c.next();
          const key: Num = kt.type === 'string' ? { k: 'str', v: kt.text, ...tspan(kt) } : { k: 'var', name: kt.text, ...tspan(kt) };
          c.i++; // of
          const target = c.peek();
          if (!target || target.type !== 'word') throw c.fail(`Expected the name of the text to change after \`of\`, found ${describe(target)}.`, 'For example: put "Open" into value "status" of row.');
          c.i++;
          endOfStatement(c, [], 'A put statement is `put <value> into value "key" of <name>`.');
          return { kind: 'putKey', value, key, name: target.text, nameSpan: tspan(target), ...lineSpan() };
        }
        const n = c.peek();
        if (!n || n.type !== 'word') throw c.fail(`Expected a name to put the number into, found ${describe(n)}.`);
        const place = parsePlace(c);
        endOfStatement(c, [], 'A put statement is `put <value> into <name>`, `put <value> into item 2 of <list>` or `put <value> into the <field> of <record>`.');
        if (place.steps.length === 0) return { kind: 'put', value, name: place.name, nameSpan: place.nameSpan, ...lineSpan() };
        return { kind: 'change', op: 'put', value, target: place, ...lineSpan() };
      }
      case 'append':
      case 'prepend': {
        const value = parseFull(c);
        if (!c.eatWord('to')) throw c.fail(`Expected \`to\` and the list after the value, found ${describe(c.peek())}.`, `For example: ${first} 5 to ids.`);
        const target = parsePlace(c);
        endOfStatement(c, [], `A ${first} statement is \`${first} <value> to <list>\`.`);
        return { kind: 'change', op: first, value, target, ...lineSpan() };
      }
      case 'insert': {
        const value = parseFull(c);
        if (!c.eatWord('into')) throw c.fail(`Expected \`into\` and the list after the value, found ${describe(c.peek())}.`, 'For example: insert "x" into names at 2.');
        const target = parsePlace(c);
        if (!c.eatWord('at')) throw c.fail(`Expected \`at\` and the place after the list, found ${describe(c.peek())}.`, 'For example: insert "x" into names at 2.');
        const at = parseExpr(c);
        endOfStatement(c, [], 'An insert statement is `insert <value> into <list> at <place>`.');
        return { kind: 'change', op: 'insert', value, at, target, ...lineSpan() };
      }
      case 'delete': {
        const target = parsePlace(c);
        endOfStatement(c, [], 'A delete statement is `delete item 2 of <list>` or `delete field "k" of <record>`.');
        if (target.steps.length === 0) throw new ScriptError('`delete` needs the item or field to remove.', target.line, target.col, target.end, 'Write delete item 2 of list, or delete field "status" of row.');
        return { kind: 'change', op: 'delete', target, ...lineSpan() };
      }
      case 'schedule': {
        const n = c.peek();
        if (!n || n.type !== 'string') throw c.fail(`Expected the name of a 4D plan in double quotes after \`schedule\`, found ${describe(n)}.`, 'For example: schedule "Tower A" over 90 seconds.');
        c.i++;
        const out: Extract<Stmt, { kind: 'schedule' }> = { kind: 'schedule', plan: { v: n.text, ...tspan(n) }, ...lineSpan() };
        const textOpt = (what: string): Text => {
          const v = c.peek();
          if (!v || v.type !== 'string') throw c.fail(`Expected a date in double quotes after \`${what}\`, found ${describe(v)}.`, `For example: ${what} "2027-03-01".`);
          c.i++;
          return { v: v.text, ...tspan(v) };
        };
        while (!c.atEnd) {
          const o = c.peek()!;
          const w = lowerWord(o);
          if (o.type !== 'word' || !['view', 'from', 'to', 'over', 'fade'].includes(w)) {
            throw unexpected(c, o, ['view', 'from', 'to', 'over', 'fade'], 'A schedule statement can end with `view planned|actual|variance`, `from "date"`, `to "date"`, `over N seconds` and `fade N seconds`.');
          }
          if ((out as unknown as Record<string, unknown>)[w] !== undefined) throw c.fail(`\`${w}\` is given twice in this statement.`);
          c.i++;
          if (w === 'view') {
            const v = c.peek();
            const vw = lowerWord(v);
            if (!v || v.type !== 'word' || !(SCHEDULE_VIEWS as readonly string[]).includes(vw)) throw c.fail(`Expected \`planned\`, \`actual\` or \`variance\` after \`view\`, found ${describe(v)}.`, v?.type === 'word' ? didYouMean(v.text, SCHEDULE_VIEWS) : undefined);
            c.i++;
            out.view = vw as 'planned' | 'actual' | 'variance';
          } else if (w === 'from') out.from = textOpt('from');
          else if (w === 'to') out.to = textOpt('to');
          else if (w === 'fade') out.fade = parseQuantity(c, SECOND_UNITS);
          else out.over = parseQuantity(c, SECOND_UNITS);
        }
        return out;
      }
      case 'at': {
        const k = c.peek();
        const kw = lowerWord(k);
        if (!k || (kw !== 'date' && kw !== 'milestone')) throw c.fail(`Expected \`date\` or \`milestone\` after \`at\`, found ${describe(k)}.`, k?.type === 'word' ? didYouMean(k.text, ['date', 'milestone']) || 'For example: at date "2027-03-01", or at milestone "Roof complete".' : 'For example: at date "2027-03-01", or at milestone "Roof complete".');
        c.i++;
        const v = c.peek();
        if (!v || v.type !== 'string') throw c.fail(`Expected the ${kw} in double quotes, found ${describe(v)}.`, kw === 'date' ? 'Write the date in double quotes, like at date "2027-03-01".' : 'Write the milestone name in double quotes, like at milestone "Roof complete".');
        c.i++;
        endOfStatement(c, [], `An \`at ${kw}\` line holds only the ${kw}; the statements that start then follow below it.`);
        return { kind: 'at', what: kw, value: { v: v.text, ...tspan(v) }, ...lineSpan() };
      }
      case 'tint': {
        const target = parseElements(c, true);
        if (c.word() === 'by') {
          const by = parseTintBy(c);
          const o = parseOptions(c, ['fading']);
          return { kind: 'tint', target, colour: null, by, ...(o.fading ? { fading: o.fading } : {}), ...lineSpan() };
        }
        const col = c.peek();
        let colour: Text | null;
        if (col && col.type === 'colour') {
          c.i++;
          colour = { v: col.text, ...tspan(col) };
        } else if (col && col.type === 'string') {
          c.i++;
          colour = { v: col.text, ...tspan(col) };
        } else if (col && col.type === 'word' && TINT_OFF.includes(col.text.toLowerCase())) {
          c.i++;
          colour = null;
        } else if (col && col.type === 'word') {
          c.i++;
          colour = { v: col.text, ...tspan(col) };
        } else throw c.fail(`Expected a colour after the elements, found ${describe(col)}.`, `A colour is #rrggbb or a name (${Object.keys(COLOUR_NAMES).slice(0, 6).join(', ')}, ...); \`off\` takes the tint away.`);
        const o = parseOptions(c, ['fading']);
        return { kind: 'tint', target, colour, ...(o.fading ? { fading: o.fading } : {}), ...lineSpan() };
      }
      case 'explode': {
        const m = c.peek();
        const mw = lowerWord(m);
        if (!m || (mw !== 'storeys' && mw !== 'radial')) throw c.fail(`Expected \`storeys\` or \`radial\` after \`explode\`, found ${describe(m)}.`, m?.type === 'word' ? didYouMean(m.text, ['storeys', 'radial']) || 'For example: explode storeys by 1.5 over 2 seconds.' : 'For example: explode storeys by 1.5 over 2 seconds.');
        c.i++;
        const o = parseOptions(c, ['by', 'over']);
        return { kind: 'explode', mode: mw, ...(o.by ? { by: o.by } : {}), ...(o.over ? { over: o.over } : {}), ...lineSpan() };
      }
      case 'collapse': {
        const o = parseOptions(c, ['over']);
        return { kind: 'collapse', ...(o.over ? { over: o.over } : {}), ...lineSpan() };
      }
      case 'focus': {
        if (c.word() === 'nothing' || c.word() === 'none') {
          c.i++;
          endOfStatement(c, [], '`focus nothing` takes nothing after it.');
          return { kind: 'focus', target: null, ...lineSpan() };
        }
        const target = parseElements(c);
        endOfStatement(c, [], 'A focus statement is `focus <elements>` or `focus nothing`.');
        return { kind: 'focus', target, ...lineSpan() };
      }
      case 'section': {
        if (!c.eatWord('box')) throw c.fail(`Expected \`box\` after \`section\`, found ${describe(c.peek())}.`, 'For example: section box around storey "Level 3" over 1.5 seconds, or section box off.');
        if (c.eatWord('off')) {
          const o = parseOptions(c, ['over']);
          return { kind: 'section', around: null, ...(o.over ? { over: o.over } : {}), ...lineSpan() };
        }
        if (!c.eatWord('around')) throw c.fail(`Expected \`around\` or \`off\` after \`section box\`, found ${describe(c.peek())}.`, 'For example: section box around active, or section box off.');
        let around: Elements | { storey: Text };
        if (c.word() === 'storey' && c.peek(1)?.type === 'string') {
          c.i++;
          const n = c.next();
          around = { storey: { v: n.text, ...tspan(n) } };
        } else around = parseElements(c);
        const o = parseOptions(c, ['over']);
        return { kind: 'section', around, ...(o.over ? { over: o.over } : {}), ...lineSpan() };
      }
      case 'run':
      case 'export': {
        if (first === 'export' && c.word() === 'field') return this.parseIssuesExt(c, t0, first, lineSpan());
        const exporting = first === 'export';
        const id = c.peek();
        if (!id || id.type !== 'word') throw c.fail(`Expected the id of an operator after \`${first}\`, found ${describe(id)}.`, exporting ? 'For example: export issues.overhead(format = "html", where = "Priority = \'High\'").' : 'For example: run model.info, or run select.where(criteria = "class = IfcWall").');
        c.i++;
        const args: Array<{ name: string; nameSpan: Span; value: Num }> = [];
        if (c.eatPunct('(')) {
          if (!c.eatPunct(')')) {
            for (;;) {
              const n = c.peek();
              if (!n || n.type !== 'word') throw c.fail(`Expected the name of a parameter, found ${describe(n)}.`, 'Write name = value, separated by commas: run select.where(criteria = "class = IfcWall").');
              c.i++;
              if (!c.eatPunct('=')) throw c.fail(`Expected \`=\` and a value after \`${n.text}\`, found ${describe(c.peek())}.`, `For example: ${n.text} = "text" or ${n.text} = 3.`);
              args.push({ name: n.text, nameSpan: tspan(n), value: parseFull(c) });
              if (c.eatPunct(',')) continue;
              if (c.eatPunct(')')) break;
              throw c.fail(`Expected \`,\` or \`)\`, found ${describe(c.peek())}.`, 'Separate the parameters with commas and close the list with a bracket.');
            }
          }
        }
        let into: { name: string; span: Span } | undefined;
        if (!exporting && c.eatWord('into')) {
          const n = c.peek();
          if (!n || n.type !== 'word') throw c.fail(`Expected a name to keep the result in after \`into\`, found ${describe(n)}.`, 'For example: run issues.summary into counts.');
          c.i++;
          into = { name: n.text, span: tspan(n) };
        }
        endOfStatement(c, [], exporting ? 'An export statement is `export <operator id>(name = value, ...)`.' : 'A run statement is `run <operator id>` or `run <operator id>(name = value, ...) [into <name>]`.');
        return { kind: 'run', op: id.text, opSpan: tspan(id), args, ...(exporting ? { export: true as const } : {}), ...(into ? { into } : {}), ...lineSpan() };
      }
      case 'fade': {
        if (!(c.eatWord('new') && c.eatWord('elements'))) throw c.fail(`Expected \`new elements\` after \`fade\`, found ${describe(c.peek())}.`, 'For example: fade new elements over 1.5 seconds, or fade new elements instantly.');
        if (c.eatWord('instantly', 'instant')) {
          endOfStatement(c, [], 'Nothing follows `instantly`.');
          return { kind: 'fadeDefault', ...lineSpan() };
        }
        if (!c.eatWord('over')) throw c.fail(`Expected \`over N seconds\` or \`instantly\`, found ${describe(c.peek())}.`, 'For example: fade new elements over 1.5 seconds.');
        const seconds = parseQuantity(c, SECOND_UNITS);
        endOfStatement(c, [], 'A fade statement is `fade new elements over N seconds` or `fade new elements instantly`.');
        return { kind: 'fadeDefault', seconds, ...lineSpan() };
      }
      case 'param': {
        if (depth > 0 || this.defKind) throw new ScriptError('`param` goes at the top level of the script, not inside a block.', t0.line, t0.col, t0.end, 'Declare parameters first, before the statements that use them.');
        const n = c.peek();
        if (!n || n.type !== 'word') throw c.fail(`Expected the name of the parameter after \`param\`, found ${describe(n)}.`, 'For example: param floor default "Level 1".');
        c.i++;
        if (!c.eatWord('default')) throw c.fail(`Expected \`default\` and the value after \`param ${n.text}\`, found ${describe(c.peek())}.`, `For example: param ${n.text} default "Level 1", param seconds default 3, or param details default yes.`);
        const v = c.peek();
        let def: { k: 'str'; v: string } | { k: 'num'; v: number } | { k: 'bool'; v: boolean };
        if (v && v.type === 'string') {
          c.i++;
          def = { k: 'str', v: v.text };
        } else if (v && v.type === 'number') {
          c.i++;
          def = { k: 'num', v: v.num! };
        } else if (v && v.type === 'punct' && v.text === '-' && c.peek(1)?.type === 'number') {
          c.i += 2;
          def = { k: 'num', v: -c.last().num! };
        } else if (v && v.type === 'word' && BOOL_WORDS.has(v.text.toLowerCase())) {
          c.i++;
          def = { k: 'bool', v: BOOL_WORDS.get(v.text.toLowerCase())! };
        } else throw c.fail(`Expected the default value (text in double quotes, a number, or yes/no), found ${describe(v)}.`, `For example: param ${n.text} default "Level 1".`);
        endOfStatement(c, [], 'A parameter line is `param name default value`.');
        return { kind: 'param', name: n.text, nameSpan: tspan(n), default: def, ...lineSpan() };
      }
      case 'use': {
        if (depth > 0 || this.defKind) throw new ScriptError('`use` goes at the top level of the script, not inside a block.', t0.line, t0.col, t0.end, 'Write the `use "Name"` lines first.');
        const n = c.peek();
        if (n && n.type === 'word') return this.parseUseExt(c, t0, lineSpan());
        if (!n || n.type !== 'string') throw c.fail(`Expected the name of a saved script in double quotes after \`use\`, found ${describe(n)}.`, 'For example: use "Floor helpers", or use clash.');
        c.i++;
        endOfStatement(c, [], 'A use line is `use "Name"`.');
        return { kind: 'use', library: { v: n.text, ...tspan(n) }, ...lineSpan() };
      }
      case 'exit':
      case 'next': {
        const w = c.peek();
        const word = lowerWord(w);
        if (first === 'next') {
          if (word !== 'repeat') throw c.fail(`Expected \`repeat\` after \`next\`, found ${describe(w)}.`, 'Write `next repeat` to go on with the next round of the loop.');
          c.i++;
          endOfStatement(c, [], '`next repeat` stands alone.');
          if (this.loops === 0) throw new ScriptError('`next repeat` is outside a loop.', t0.line, t0.col, w!.end, 'Use it inside `repeat ... end repeat`.');
          return { kind: 'nextRepeat', ...lineSpan() };
        }
        if (!w || w.type !== 'word') throw c.fail(`Expected \`repeat\` or the name of a handler after \`exit\`, found ${describe(w)}.`, 'Write `exit repeat` to leave a loop, or `exit <handler name>` to leave a handler.');
        c.i++;
        endOfStatement(c, [], `\`exit ${w.text}\` stands alone.`);
        if (word === 'repeat') {
          if (this.loops === 0) throw new ScriptError('`exit repeat` is outside a loop.', t0.line, t0.col, w.end, 'Use it inside `repeat ... end repeat`; to leave a handler write `exit <handler name>`.');
          return { kind: 'exitRepeat', ...lineSpan() };
        }
        if (this.defKind === 'on' && word === this.defName) return { kind: 'exitHandler', name: w.text, ...lineSpan() };
        const known = this.defNames.has(word);
        throw new ScriptError(
          this.defKind === 'function' && word === this.defName ? `\`exit ${w.text}\`: a function ends with \`return <value>\`.` : known && this.defKind === 'on' ? `\`exit ${w.text}\` is outside the handler \`${w.text}\`: you are in \`${this.defName}\`.` : known ? `\`exit ${w.text}\` is outside the handler \`${w.text}\`.` : `I do not know what to exit: \`${w.text}\` is not \`repeat\` or a handler.`,
          t0.line,
          t0.col,
          w.end,
          this.defKind === 'on' ? `Inside this handler write \`exit ${this.defName}\`.` : 'Write `exit repeat` inside a loop, or `exit <name>` inside the handler of that name.',
        );
      }
      case 'return': {
        if (!this.defKind) throw new ScriptError('`return` is outside a function or a handler.', t0.line, t0.col, t0.end, '`return <value>` gives back the value of a `function`; `return` alone ends an `on` handler early.');
        if (this.defKind === 'function') {
          if (c.atEnd) throw c.failEnd('A function returns a value: `return` needs one.', 'For example: return n * 2.');
          const value = parseFull(c);
          endOfStatement(c, [], 'A return statement is `return <value>`.');
          return { kind: 'return', value, ...lineSpan() };
        }
        if (!c.atEnd) throw c.fail('A handler does not return a value.', 'Write just `return` to end the handler early, or use a `function` to give a value back.');
        return { kind: 'return', ...lineSpan() };
      }
      case 'if':
        return this.parseIf(c, sl, t0, depth);
      case 'try':
        return this.parseTry(c, sl, t0, depth);
      case 'throw': {
        if (c.atEnd) {
          if (this.catching === 0) throw makeError('syntax.throw-bare', {}, tspan(t0));
          return { kind: 'throw', ...lineSpan() };
        }
        const text = parseFull(c);
        endOfStatement(c, [], 'A throw statement is `throw "text"`.');
        return { kind: 'throw', text, ...lineSpan() };
      }
      case 'check':
        return this.parseCheck(c, sl, t0, depth);
      case 'where':
      case 'expect':
        return this.parseCheckLine(c, sl, t0, first);
      case 'catch':
        throw makeError('block.catch-misplaced', { what: '`catch` has no `try` before it.' }, tspan(t0));
      case 'on':
      case 'function':
        if (first === 'on' && c.word() === 'error' && c.word(1) === 'continue') {
          c.i += 2;
          endOfStatement(c, [], 'Write `on error continue`.');
          return { kind: 'onError', stop: false, ...lineSpan() };
        }
        return this.parseDef(c, sl, t0, first, depth);
      case 'together': {
        endOfStatement(c, [], '`together` stands alone on its line; the statements follow below it.');
        if (depth >= MAX_NESTING) throw new ScriptError(`Blocks are nested more than ${MAX_NESTING} deep.`, sl.line, t0.col, t0.end, 'Flatten the script.');
        const body = this.parseBlock(blk('together'), sl.line, depth + 1);
        return { kind: 'together', body, ...lineSpan() };
      }
      case 'repeat': {
        if (depth >= MAX_NESTING) throw new ScriptError(`Blocks are nested more than ${MAX_NESTING} deep.`, sl.line, t0.col, t0.end, 'Flatten the script.');
        // the header is read under a guard: when it fails the block is still opened, its body is read for syntax only and its `end` is consumed (R1)
        let built: { build: (body: Stmt[]) => Stmt; v2: boolean } | null = null;
        try {
          built = this.repeatHeader(c, sl, lineSpan());
        } catch (e) {
          if (!(e instanceof ScriptError)) throw e;
          this.addError(e);
        }
        const body = this.loopBody(sl, depth, built?.v2 ?? false);
        return built ? built.build(body) : { kind: 'error', ...definesOf(sl.tokens), ...lineSpan() };
      }
      case 'ghost':
      case 'desaturate':
      case 'highlight':
      case 'clear':
      case 'legend':
        return this.parseLook(c, t0, first, lineSpan());
      default: {
        const found = findStatement(first, this.state.used);
        if (found && isAmbiguous(found)) throw ambiguousError(found, first, tspan(t0));
        if (found) {
          if (this.defKind === 'function' && !found.def.pure) throw new ScriptError('A function cannot do this: it only computes a value.', t0.line, t0.col, tspan(sl.tokens[sl.tokens.length - 1]!).end, 'Use `put`, `if`, `repeat` and `return` in a function; a handler (`on name ... end name`) can move the camera, show and hide, and wait.');
          touch(c, found.ext, tspan(t0));
          const node = found.def.parse(makeCtx(c, this));
          return { kind: 'ext', ext: found.ext.ns, stmt: found.def.kind, node, ...lineSpan() };
        }
        if (this.hasUse) return this.parseCallStmt(c, t0, lineSpan());
        const cands = [...STATEMENT_WORDS.filter((w) => w !== 'end'), ...SOFT_WORDS, ...statementWords(), ...this.defNames];
        const near = nearest(first, cands);
        const fix = typoFix(tspan(t0), t0.text, near);
        const e = makeError('syntax.unknown-statement', { word: t0.text, best: fix?.[0]?.text ?? near[0] ?? '' }, tspan(t0), { suggestions: near, ...(fix ? { fix } : {}) });
        throw near.length ? e : new ScriptError(e.message, e.line, e.col, e.end, `Statements start with ${STATEMENT_WORDS.filter((w) => w !== 'end').join(', ')}${this.defNames.size ? `, or the name of a handler (${[...this.defNames].join(', ')})` : ''}.`, e.extras);
      }
    }
  }

  /** `select issues ...` and `export field ...`: the statements of the issues extension, which share their first word with core statements. */
  private parseIssuesExt(c: Cursor, t0: Tok, first: string, span: Span): Stmt {
    const found = findStatement(first, this.state.used);
    const hit = found && !isAmbiguous(found) ? found : null;
    const mine = hit && hit.ext.ns === 'issues' ? hit : null;
    if (!mine) throw new ScriptError(`\`${first}\` does not take this here.`, t0.line, t0.col, tspan(t0).end);
    touch(c, mine.ext, tspan(t0));
    const node = mine.def.parse(makeCtx(c, this));
    return { kind: 'ext', ext: 'issues', stmt: mine.def.kind, node, ...span };
  }

  /** The header of a `repeat` line (after the word `repeat`): returns how to build the statement once its body is read. */
  private repeatHeader(c: Cursor, sl: SourceLine, at: Span): { build: (body: Stmt[]) => Stmt; v2: boolean } {
    const ok = (build: (body: Stmt[]) => Stmt, v2 = false): { build: (body: Stmt[]) => Stmt; v2: boolean } => ({ build, v2 });
    if (c.eatWord('for')) {
      if (!c.eatWord('each')) throw c.fail(`Expected \`each\` after \`repeat for\`, found ${describe(c.peek())}.`, 'For example: repeat for each element in class IfcPump.');
      const kind = c.peek();
      const kw = lowerWord(kind);
      // `repeat for each door in the fillers of it`: the items of a list of objects, whatever the word is (a word like `system` or `issue` is no collection here)
      const valueSrc = kind?.type === 'word' && !CHUNK_ANY.has(kw) && kw !== 'element' && kw !== 'elements' && c.word(1) === 'in' && c.word(2) === 'the' && c.word(3) !== 'selection' && c.word(4) === 'of';
      /** An optional name for the row, then `in`. */
      const nameThenIn = (what: string): Tok | null => {
        const n = c.peek();
        let name: Tok | null = null;
        if (n && n.type === 'word' && n.text.toLowerCase() !== 'in') {
          name = n;
          c.i++;
        }
        if (!c.eatWord('in')) throw c.fail(`Expected \`in\` and ${what}, found ${describe(c.peek())}.`, name ? `For example: repeat for each ${kw} ${name.text} in ...` : `For example: repeat for each ${kw} in ...`);
        return name;
      };
      /** `in order of <field> [descending|ascending]`, when it is next. */
      const orderTail = (): { by: string; desc?: boolean; span: Span } | undefined => {
        if (!(c.word() === 'in' && c.word(1) === 'order')) return undefined;
        c.i += 2;
        if (!c.eatWord('of')) throw c.fail(`Expected \`of\` after \`in order\`, found ${describe(c.peek())}.`, 'For example: in order of elevation.');
        const f = c.peek();
        if (!f || (f.type !== 'word' && f.type !== 'string')) throw c.fail(`Expected the name of a field after \`in order of\`, found ${describe(f)}.`, 'For example: in order of elevation descending.');
        c.i++;
        const dir = c.eatWord('descending', 'ascending');
        return { by: f.text, ...(dir?.text.toLowerCase() === 'descending' ? { desc: true } : {}), span: tspan(f) };
      };
      if (kw === 'element' || kw === 'elements') {
        c.i++;
        const name = nameThenIn('the elements');
        const target = parseElements(c);
        const order = orderTail();
        endOfStatement(c, [], 'Nothing follows the elements on a `repeat for each` line, except `in order of <column>`.');
        if (!name && !order) return ok((body) => ({ kind: 'forEach', each: 'element', target, body, ...at }));
        touch(c, extension('core')!, at);
        return ok((body) => ({ kind: 'forEachIn', item: 'element', collection: 'core.elements', ...(name ? { name: name.text, nameSpan: tspan(name) } : {}), source: target, ...(order ? { order } : {}), body, ...at }), true);
      }
      if (!valueSrc && (kw === 'issue' || kw === 'issues')) {
        const usage = 'For example: repeat for each issue in issues where status = "open" in order of nearest.';
        const issuesDef = findCollection('issues')!.hit.def;
        c.i++;
        // `in issues` (a misspelt word is reported with the collections), but `in order of` has no source word
        if (c.word() === 'in' && c.word(1) !== 'order' && c.peek(1)?.type === 'word') {
          const src = c.peek(1)!;
          const sh = findCollection(src.text);
          if (!sh || !sh.plural) throw unknownCollection(src);
          if (sh.hit.def !== issuesDef) throw collectionMismatch(kind!, sh.hit.def);
          c.i += 2;
        }
        let where: Str | undefined;
        let criteria: Elements | undefined;
        let order: 'nearest' | 'priority' | 'number' | 'route' | undefined;
        while (!c.atEnd) {
          if (c.eatWord('where')) {
            if (where || criteria) throw c.fail('`where` is given twice in this statement.');
            const kwTok = c.toks[c.i - 1]!;
            const a = c.peek();
            // the old form is one quoted Issues filter; a quoted word followed by an operator is a column of the criteria
            const quotedFilter = a?.type === 'string' && (c.peek(1) === undefined || c.word(1) === 'in');
            if (quotedFilter) where = parseStr(c, 'the filter');
            else if (!a) throw c.failEnd('Expected the filter after `where`.', usage);
            else criteria = parseWhere(c, kwTok);
          } else if (c.word() === 'in' && c.word(1) === 'order') {
            if (order) throw c.fail('`in order of` is given twice in this statement.');
            c.i += 2;
            if (!c.eatWord('of')) throw c.fail(`Expected \`of\` after \`in order\`, found ${describe(c.peek())}.`, usage);
            const o = c.peek();
            const ow = lowerWord(o);
            if (ow !== 'nearest' && ow !== 'priority' && ow !== 'number' && ow !== 'route') throw c.fail(`Expected \`nearest\`, \`priority\`, \`number\` or \`route\` after \`in order of\`, found ${describe(o)}.`, `${o?.type === 'word' ? didYouMean(o.text, ['nearest', 'priority', 'number', 'route']) : ''} ${usage}`.trim());
            c.i++;
            order = ow;
          } else throw unexpected(c, c.peek()!, ['where', 'in'], usage);
        }
        return ok((body) => ({ kind: 'forEachIssue', ...(where ? { where } : {}), ...(criteria ? { criteria } : {}), ...(order ? { order } : {}), body, ...at }));
      }
      const unit = CHUNK_ANY.get(kw);
      if (unit && !valueSrc) {
        c.i++;
        const n = c.peek();
        if (!n || n.type !== 'word' || n.text.toLowerCase() === 'in') throw c.fail(`Expected a name for each ${unit} after \`repeat for each ${kind!.text}\`, found ${describe(n)}.`, `For example: repeat for each ${unit} v in list.`);
        c.i++;
        if (!c.eatWord('in')) throw c.fail(`Expected \`in\` and the text, found ${describe(c.peek())}.`, `For example: repeat for each ${unit} ${n.text} in list.`);
        const list = parseFull(c);
        endOfStatement(c, [], 'Nothing follows the text on a `repeat for each` line.');
        return ok((body) => ({ kind: 'forEachChunk', unit, name: n.text, nameSpan: tspan(n), list, body, ...at }));
      }
      if (!valueSrc && (kw === 'set' || kw === 'sets')) {
        // the old form `repeat for each set in sets` keeps its own tree; a name or a tail makes it the generic loop
        const save = c.i;
        c.i++;
        const name = nameThenIn('`sets`');
        if (!name && c.word() === 'sets' && c.atEnd === false && c.peek(1) === undefined) {
          c.i++;
          return ok((body) => ({ kind: 'forEach', each: 'set', body, ...at }));
        }
        c.i = save;
      }
      const found = kind && kind.type === 'word' ? findCollection(kind.text) : null;
      if (found && kind && !valueSrc) {
        const def = found.hit.def;
        c.i++;
        const name = nameThenIn(`\`${def.plural}\``);
        let source: Elements | undefined;
        if (def.source === 'elements') source = parseElements(c);
        else {
          const w = c.peek();
          if (!w || w.type !== 'word') throw c.fail(`Expected \`${def.plural}\` after \`in\`, found ${describe(w)}.`, `For example: repeat for each ${def.item} in ${def.plural}.`);
          const sh = findCollection(w.text);
          if (!sh || !sh.plural) throw unknownCollection(w);
          if (sh.hit.def !== def) throw collectionMismatch(kind, sh.hit.def);
          c.i++;
        }
        touch(c, found.hit.ext, at);
        let where: Elements | Str | undefined;
        let order: { by: string; desc?: boolean; span: Span } | undefined;
        while (!c.atEnd) {
          if (c.word() === 'where') {
            if (where) throw c.fail('`where` is given twice in this statement.');
            const kwTok = c.next();
            if (def.filter === 'text') {
              if (c.peek()?.type !== 'string') throw c.fail(`Expected the filter in double quotes after \`where\`, found ${describe(c.peek())}.`, 'The filter is the text of the Issues filter, for example: where "Type = \'Inspection\'".');
              where = parseStr(c, 'the filter');
            } else where = parseWhere(c, kwTok);
          } else if (c.word() === 'in' && c.word(1) === 'order') {
            if (order) throw c.fail('`in order of` is given twice in this statement.');
            order = orderTail();
          } else throw unexpected(c, c.peek()!, ['where', 'in'], `A loop over ${def.plural} can end with \`where <filter>\` and \`in order of <field> [descending]\`.`);
        }
        const collection = `${found.hit.ext.ns}.${def.plural}`;
        return ok((body) => ({ kind: 'forEachIn', item: def.item, collection, ...(name ? { name: name.text, nameSpan: tspan(name) } : {}), ...(source ? { source } : {}), ...(where ? { where } : {}), ...(order ? { order } : {}), body, ...at }), true);
      }
      // `repeat for each x in issues`: the word after `each` names the thing in the collection, it is not a variable of your own
      if (kind && kind.type === 'word' && c.word(1) === 'in' && c.peek(2)?.type === 'word') {
        const sh = findCollection(c.peek(2)!.text);
        if (sh?.plural) throw collectionMismatch(kind, sh.hit.def);
      }
      // `repeat for each v in L` / `repeat for each k, v in R`: the items of a list, the fields of a record
      if (kind && kind.type === 'word') {
        const pair = c.peek(1)?.type === 'punct' && c.peek(1)!.text === ',' && c.peek(2)?.type === 'word' && c.word(3) === 'in';
        const afterIn = pair ? c.word(4) : c.word(2);
        const elementWord = ['everything', 'where', 'class', 'classes', 'selection', 'set', 'elements', 'active', 'completed', 'critical'].includes(afterIn) || (afterIn === 'the' && c.word(pair ? 5 : 3) === 'selection');
        if ((pair || c.word(1) === 'in') && !elementWord) {
          let keyTok: Tok | null = null;
          if (pair) {
            keyTok = kind;
            c.i += 2;
          }
          const nameTok = c.next();
          c.i++; // in
          if (c.atEnd) throw c.failEnd('Expected the list or record after `in`.', 'For example: repeat for each v in list.');
          const list = parseFull(c);
          endOfStatement(c, [], 'Nothing follows the list on a `repeat for each` line.');
          return ok((body) => ({ kind: 'forEachVal', ...(keyTok ? { key: { name: keyTok.text, span: tspan(keyTok) } } : {}), name: nameTok.text, nameSpan: tspan(nameTok), list, body, ...at }), true);
        }
      }
      const items = ['element', 'set', 'item', 'word', 'line', 'char', ...allCollections().map((x) => x.def.item)];
      throw c.fail(`Expected \`element\` or \`set\` after \`repeat for each\`, found ${describe(kind)}.`, `${kind?.type === 'word' ? didYouMean(kind.text, items) : ''} For the pieces of a text write \`repeat for each item v in list\` (also word, line, char); for the items of a list write \`repeat for each v in list\`.`.trim());
    }
    if (c.eatWord('with')) {
      const n = c.peek();
      if (!n || n.type !== 'word') throw c.fail(`Expected a name for the counter after \`repeat with\`, found ${describe(n)}.`, 'For example: repeat with i from 1 to 5.');
      c.i++;
      if (!c.eatWord('from')) throw c.fail(`Expected \`from\` after \`repeat with ${n.text}\`, found ${describe(c.peek())}.`, `For example: repeat with ${n.text} from 1 to 5.`);
      const from = parseExpr(c);
      const down = !!c.eatWord('down');
      if (!c.eatWord('to')) throw c.fail(`Expected \`${down ? 'down to' : 'to'}\` and the last value, found ${describe(c.peek())}.`, `For example: repeat with ${n.text} from 5 down to 1.`);
      const to = parseExpr(c);
      let by: Num | undefined;
      if (c.eatWord('by')) by = parseExpr(c);
      endOfStatement(c, ['by'], 'A counting loop is `repeat with i from A to B [by S]`.');
      return ok((body) => ({ kind: 'repeatWith', name: n.text, nameSpan: tspan(n), from, to, down, ...(by ? { by } : {}), body, ...at }));
    }
    if (c.word() === 'while' || c.word() === 'until') {
      const until = c.word() === 'until';
      c.i++;
      const cond = this.header(() => parseFull(c), c);
      return ok((body) => ({ kind: 'while', until, cond, body, ...at }));
    }
    const times = parseExpr(c);
    if (!c.eatWord('times', 'time')) throw c.fail(`Expected \`times\` after the count, found ${describe(c.peek())}.`, 'For example: repeat 3 times, repeat while n < 5, or repeat with i from 1 to 5.');
    endOfStatement(c, [], 'Nothing follows `times`.');
    return ok((body) => ({ kind: 'repeat', times, body, ...at }));
    void sl;
  }

  /** `use <extension> [options]` (A.3): options are read by the extension. */
  private parseUseExt(c: Cursor, t0: Tok, at: Span): Stmt {
    const n = c.next();
    const ns = n.text.toLowerCase();
    const ext = extension(ns);
    if (!ext || ext.hidden) {
      const names = userExtensions().map((e) => e.ns);
      const near = nearest(ns, names);
      throw makeError('ext.unknown', { name: n.text, list: listText(names) }, tspan(n), { suggestions: near });
    }
    const options: Array<{ name: string; nameSpan: Span; value: unknown }> = [];
    const defs = ext.options ?? [];
    const usage = defs[0]?.usage ?? `use ${ns}`;
    while (!c.atEnd) {
      const t = c.peek()!;
      let def = t.type === 'word' ? defs.find((d) => d.name === t.text.toLowerCase()) : undefined;
      let nameSpan = tspan(t);
      if (def) c.i++;
      else {
        def = t.type !== 'word' ? defs.find((d) => d.name === '') : undefined;
        if (!def) throw makeError('ext.option-unknown', { ns, name: t.text, usage }, tspan(t), { suggestions: t.type === 'word' ? nearest(t.text, defs.map((d) => d.name).filter(Boolean)) : [] });
        nameSpan = { line: t.line, col: t.col, end: t.col };
      }
      options.push({ name: def.name, nameSpan, value: def.parse(makeCtx(c, this)) });
    }
    const key = JSON.stringify(options.map((o) => [o.name, o.value]));
    const shown = options.map((o) => (typeof o.value === 'string' ? `"${o.value}"` : typeof o.value === 'object' ? JSON.stringify(o.value) : String(o.value))).join(' ');
    const prev = this.useSeen.get(ns);
    if (prev && prev.key !== key) {
      const d = defs.find((x) => options.some((o) => o.name === x.name)) ?? defs[0];
      throw makeError('ext.use-twice', { ns, what: d?.plural ?? 'options', first: prev.shown, line: prev.line, second: shown, once: d?.once ?? `uses ${ns} with one setting` }, at);
    }
    if (!prev) this.useSeen.set(ns, { line: t0.line, shown, key });
    const known = this.state.exts[ns];
    this.state.exts[ns] = { ns, options: options.map((o) => ({ name: o.name, value: o.value })), at: known?.at ?? at, explicit: true };
    return { kind: 'useExt', ext: ns, extSpan: tspan(n), options, ...at };
  }

  /** A call of a handler as a statement: `name arg, arg`. */
  private parseCallStmt(c: Cursor, t0: Tok, at: Span): Stmt {
    const args: Num[] = [];
    if (!c.atEnd) {
      for (;;) {
        args.push(parseFull(c));
        if (!c.eatPunct(',')) break;
      }
      endOfStatement(c, [], `Give the values of the call separated by commas: ${t0.text} 1, 2.`);
    }
    return { kind: 'call', name: t0.text, nameSpan: tspan(t0), args, ...at };
  }

  /** `ghost`, `desaturate`, `highlight`, `clear look`, `legend`: parsed here (core grammar, C.3); the look extension compiles them. */
  private parseLook(c: Cursor, t0: Tok, first: string, at: Span): Stmt {
    if (first === 'legend') {
      if (c.eatWord('off')) {
        endOfStatement(c, [], '`legend off` takes nothing after it.');
        return { kind: 'legend', off: true, ...at };
      }
      let title: Str | undefined;
      if (c.peek()?.type === 'string') title = parseStr(c, 'the legend title');
      const entries: Array<{ colour: Text; label: Str }> = [];
      if (c.eatWord('with')) {
        for (;;) {
          const col = c.peek();
          if (!col || !(col.type === 'colour' || col.type === 'word' || col.type === 'string')) throw c.fail(`Expected a colour and a label, found ${describe(col)}.`, 'For example: legend "Status" with red "Late", green "On time".');
          c.i++;
          const label = parseStr(c, 'the label');
          entries.push({ colour: { v: col.text, ...tspan(col) }, label });
          if (!c.eatPunct(',')) break;
        }
      }
      const o = parseOptions(c, ['for']);
      return { kind: 'legend', ...(title ? { title } : {}), ...(entries.length ? { entries } : {}), ...(o.for ? { for: o.for } : {}), ...at };
    }
    if (first === 'clear') {
      if (!c.eatWord('look')) throw c.fail(`Expected \`look\` after \`clear\`, found ${describe(c.peek())}.`, 'For example: clear look, or clear look of class IfcWall fading over 1 seconds.');
      let target: Elements | null = null;
      if (c.eatWord('of')) target = parseElements(c);
      const o = parseOptions(c, ['fading']);
      return { kind: 'look', op: 'clear', target, ...(o.fading ? { fading: o.fading } : {}), ...at };
    }
    const op = first as 'ghost' | 'desaturate' | 'highlight';
    const target = parseElements(c, op === 'highlight' ? 'colour' : 'off');
    let off = false;
    let colour: Text | undefined;
    let amount: Num | undefined;
    const n = c.peek();
    if (op === 'highlight') {
      if (n && (n.type === 'colour' || n.type === 'string' || (n.type === 'word' && !['fading', 'for'].includes(n.text.toLowerCase())))) {
        c.i++;
        if (TINT_OFF.includes(n.text.toLowerCase()) && n.type === 'word') off = true;
        else colour = { v: n.text, ...tspan(n) };
      }
    } else if (n && n.type === 'word' && TINT_OFF.includes(n.text.toLowerCase())) {
      c.i++;
      off = true;
    } else if (n && n.type === 'word' && n.text.toLowerCase() === 'by') {
      c.i++;
      amount = parseExpr(c);
      c.eatWord('percent');
    }
    const o = parseOptions(c, op === 'highlight' ? ['fading', 'for'] : ['fading']);
    return { kind: 'look', op, target, ...(amount ? { amount } : {}), ...(off ? { off: true } : {}), ...(colour ? { colour } : {}), ...(o.fading ? { fading: o.fading } : {}), ...(o.for ? { for: o.for } : {}), ...at };
  }

  /** Parse a block header (a condition): on an error, record it and carry on with a condition that is never true, so the lines of
   *  the block are not read as statements of the outer level. */
  private header(f: () => Num, c: Cursor): Num {
    try {
      return f();
    } catch (e) {
      if (!(e instanceof ScriptError)) throw e;
      this.addError(e);
      c.i = c.toks.length;
      return { k: 'bool', v: false, line: c.lineNo, col: 1, end: 2 };
    }
  }

  private parseIf(c: Cursor, sl: SourceLine, t0: Tok, depth: number): Stmt | null {
    if (depth >= MAX_NESTING) throw new ScriptError(`Blocks are nested more than ${MAX_NESTING} deep.`, sl.line, t0.col, t0.end, 'Flatten the script.');
    const lineSpan = (): Span => span(tspan(t0), tspan(sl.tokens[sl.tokens.length - 1]!));
    const thenAt = (cc: Cursor): number => cc.toks.findIndex((t, j) => j >= cc.i && t.type === 'word' && t.text.toLowerCase() === 'then');
    let cond: Num;
    let oneLine = false;
    try {
      cond = parseFull(c);
      if (!c.eatWord('then')) throw c.fail(`Expected \`then\` after the condition, found ${describe(c.peek())}.`, 'Write: if <condition> then. For example: if there are class IfcPump then.');
      oneLine = !c.atEnd;
    } catch (e) {
      if (!(e instanceof ScriptError)) throw e;
      this.addError(e);
      cond = { k: 'bool', v: false, line: sl.line, col: 1, end: 2 };
      const k = thenAt(this.cur(sl.tokens, sl.line));
      if (k >= 0 && k < sl.tokens.length - 1) return null; // a one-line `if` with a broken condition: nothing to build on
      c.i = c.toks.length;
    }
    if (oneLine) {
      const rest = sl.tokens.slice(c.i);
      const w = lowerWord(rest[0]);
      if (BLOCK_WORDS.has(w)) throw new ScriptError(`A one-line \`if\` holds one plain statement, not \`${rest[0]!.text}\`.`, rest[0]!.line, rest[0]!.col, rest[0]!.end, w === 'param' || w === 'use' ? `\`${w}\` goes at the top level of the script, not after \`then\`.` : 'Put the statement on its own lines: end the `if` line with `then` and close with `end if`.');
      const rc = this.cur(rest, sl.line);
      const stmt = this.parseStatement(rc, { ...sl, tokens: rest }, depth);
      if (!stmt) return null;
      return { kind: 'if', branches: [{ cond, body: [stmt], ...lineSpan() }], ...lineSpan() };
    }
    const branches: Array<{ cond: Num; body: Stmt[] } & Span> = [];
    let otherwise: Stmt[] | undefined;
    let cur: { cond: Num; body: Stmt[] } & Span = { cond, body: [], ...lineSpan() };
    branches.push(cur);
    let afterElse = false;
    let openLine = sl.line;
    for (;;) {
      this.elseLine = null;
      const body = this.parseBlock({ word: 'if', kind: 'if', afterElse }, openLine, depth + 1);
      if (afterElse) otherwise = body;
      else cur.body = body;
      const el = this.elseLine as SourceLine | null;
      if (!el) break;
      openLine = el.line;
      const ec = this.cur(el.tokens, el.line);
      ec.i = 1;
      if (ec.eatWord('if')) {
        let c2: Num;
        try {
          c2 = parseFull(ec);
          if (!ec.eatWord('then')) throw ec.fail(`Expected \`then\` after the condition, found ${describe(ec.peek())}.`, 'Write: else if <condition> then.');
          if (!ec.atEnd) throw ec.fail('Put the statements of an `else if` on the lines below it.', 'A one-line form exists only for a plain `if`.');
        } catch (e) {
          if (!(e instanceof ScriptError)) throw e;
          this.addError(e);
          c2 = { k: 'bool', v: false, line: el.line, col: 1, end: 2 };
        }
        cur = { cond: c2, body: [], line: el.line, col: el.tokens[0]!.col, end: el.tokens[el.tokens.length - 1]!.end };
        branches.push(cur);
      } else {
        if (!ec.atEnd) this.addError(ec.fail('Put the statements of an `else` on the lines below it.', 'Write `else` alone on its line; for another test use `else if <condition> then`.'));
        afterElse = true;
      }
    }
    return { kind: 'if', branches, ...(otherwise ? { otherwise } : {}), ...lineSpan() };
  }

  /** `try` / `catch [name]` / `end try`. */
  private parseTry(c: Cursor, sl: SourceLine, t0: Tok, depth: number): Stmt | null {
    if (depth >= MAX_NESTING) throw new ScriptError(`Blocks are nested more than ${MAX_NESTING} deep.`, sl.line, t0.col, t0.end, 'Flatten the script.');
    const lineSpan = (): Span => span(tspan(t0), tspan(sl.tokens[sl.tokens.length - 1]!));
    if (!c.atEnd) this.addError(c.fail('`try` stands alone on its line; the statements follow below it.', 'Write `try`, the statements, `catch`, the statements for a failure, `end try`.'));
    this.elseLine = null;
    const body = this.parseBlock({ word: 'try', kind: 'try' }, sl.line, depth + 1);
    const el = this.elseLine as SourceLine | null;
    this.elseLine = null;
    if (!el) {
      // no `catch`: the block ended at its `end try` (or the script ended and the unclosed error is already reported)
      if (!this.errors.some((e) => e.line === sl.line && /has no `end try`/.test(e.message))) this.addError(makeError('block.try-no-catch', {}, tspan(t0)));
      return null;
    }
    const ec = this.cur(el.tokens, el.line);
    ec.i = 1;
    let catchName: { name: string; span: Span } | undefined;
    const nt = ec.peek();
    if (nt) {
      if (nt.type !== 'word') this.addError(ec.fail(`Expected a name after \`catch\`, found ${describe(nt)}.`, 'Write `catch problem` to keep the error in the name `problem`, or `catch` alone.', nt));
      else {
        ec.i++;
        catchName = { name: nt.text, span: tspan(nt) };
        if (!ec.atEnd) this.addError(ec.fail(`I did not expect ${describe(ec.peek())} after the name.`, 'Write `catch problem` alone on its line.'));
      }
    }
    this.catching++;
    let handler: Stmt[];
    try {
      handler = this.parseBlock({ word: 'try', kind: 'try', afterElse: true }, sl.line, depth + 1);
    } finally {
      this.catching--;
    }
    return { kind: 'try', body, ...(catchName ? { catchName } : {}), handler, ...lineSpan() };
  }

  /** `check "rule" for each door in class IfcDoor [as warning]` / `where` and `expect` lines / `end check`. */
  private parseCheck(c: Cursor, sl: SourceLine, t0: Tok, depth: number): Stmt | null {
    if (depth >= MAX_NESTING) throw new ScriptError(`Blocks are nested more than ${MAX_NESTING} deep.`, sl.line, t0.col, t0.end, 'Flatten the script.');
    const lineSpan = (): Span => span(tspan(t0), tspan(sl.tokens[sl.tokens.length - 1]!));
    let head: { rule: string; ruleSpan: Span; word: string; wordSpan: Span; target: Elements; severity: 'error' | 'warning'; nodes?: { where?: Num } } | null = null;
    try {
      if (depth > 0 || this.defKind || this.inCheck) throw makeError('check.not-top-level', {}, tspan(t0));
      const nameTok = c.peek();
      const usage = 'For example: check "Doors are rated" for each door in class IfcDoor.';
      if (!nameTok || nameTok.type !== 'string') throw c.fail(`Expected the name of the rule in double quotes after \`check\`, found ${describe(nameTok)}.`, usage);
      if (nameTok.text.trim() === '') throw c.fail('The name of the rule is empty.', usage, nameTok);
      c.i++;
      if (!(c.eatWord('for') && c.eatWord('each'))) throw c.fail(`Expected \`for each\` and a name for the element after the rule name, found ${describe(c.peek())}.`, usage);
      const wordTok = c.peek();
      if (!wordTok || wordTok.type !== 'word' || lowerWord(wordTok) === 'in') throw c.fail(`Expected a name for each element (like \`door\`) after \`for each\`, found ${describe(wordTok)}.`, usage);
      c.i++;
      if (!c.eatWord('in')) throw c.fail(`Expected \`in\` and the elements after \`${wordTok.text}\`, found ${describe(c.peek())}.`, usage);
      // `as warning` / `as error` ends the line: cut it off before the elements are read
      let severity: 'error' | 'warning' = 'error';
      let ic = c;
      const n = c.toks.length;
      if (n - c.i >= 3 && lowerWord(c.toks[n - 2]) === 'as' && ['warning', 'error'].includes(lowerWord(c.toks[n - 1]))) {
        severity = lowerWord(c.toks[n - 1]) as 'error' | 'warning';
        ic = new Cursor(c.toks.slice(0, n - 2), c.lineNo);
        ic.i = c.i;
        ic.state = c.state;
      }
      if (ic.word() === 'the' && ic.word(1) === 'nodes' && ic.word(2) !== 'of') {
        // `for each n in the nodes [where <condition>]`: the nodes of the source trees; the condition reads kind, name, id, key and path as bare names
        const first = ic.peek()!;
        ic.i += 2;
        const target: Elements = { k: 'everything', ...span(tspan(first), tspan(ic.last())) };
        let where: Num | undefined;
        if (ic.eatWord('where')) {
          if (ic.atEnd) throw ic.failEnd('Expected a condition after `where`.', 'For example: where kind = "instance".');
          where = parseFull(ic);
        }
        endOfStatement(ic, ['as'], 'Nothing follows the nodes on a `check` line, except `where` and `as warning`.');
        head = { rule: nameTok.text.trim(), ruleSpan: tspan(nameTok), word: wordTok.text, wordSpan: tspan(wordTok), target, severity, nodes: where ? { where } : {} };
      } else {
        const target = parseElements(ic);
        endOfStatement(ic, ['as'], 'Nothing follows the elements on a `check` line, except `as warning`.');
        head = { rule: nameTok.text.trim(), ruleSpan: tspan(nameTok), word: wordTok.text, wordSpan: tspan(wordTok), target, severity };
      }
    } catch (e) {
      if (!(e instanceof ScriptError)) throw e;
      this.addError(e);
    }
    const was = this.inCheck;
    this.inCheck = true;
    let body: Stmt[];
    try {
      body = this.parseBlock({ word: 'check', kind: 'check', v2: true }, sl.line, depth + 1);
    } finally {
      this.inCheck = was;
    }
    if (!head) return null;
    return { kind: 'check', ...head, body, ...lineSpan() };
  }

  /** `where <condition>` / `expect <condition> [else "reason"]` inside a `check`. */
  private parseCheckLine(c: Cursor, sl: SourceLine, t0: Tok, word: 'where' | 'expect'): Stmt | null {
    const lineSpan = (): Span => span(tspan(t0), tspan(sl.tokens[sl.tokens.length - 1]!));
    if (!this.inCheck) throw makeError('check.outside', { word }, tspan(t0));
    const usage = word === 'where' ? 'For example: where property "Pset_DoorCommon.IsExternal" of it = true.' : 'For example: expect property "Pset_DoorCommon.FireRating" of it is not empty else "No fire rating".';
    if (c.atEnd) throw c.failEnd(`Expected a condition after \`${word}\`.`, usage);
    const first = c.peek()!;
    const cond = parseFull(c);
    const text = sl.text.slice(first.col - 1, c.last().end - 1).replace(/\s+/g, ' ').trim();
    if (word === 'where') {
      endOfStatement(c, [], usage);
      return { kind: 'where', cond, text, ...lineSpan() };
    }
    let reason: Str | undefined;
    if (c.eatWord('else')) reason = parseStr(c, 'the reason');
    endOfStatement(c, ['else'], usage);
    return { kind: 'expect', cond, text, ...(reason ? { reason } : {}), ...lineSpan() };
  }

  private parseDef(c: Cursor, sl: SourceLine, t0: Tok, form: string, depth: number): Stmt | null {
    const f = form as 'on' | 'function';
    const lineSpan = (): Span => span(tspan(t0), tspan(sl.tokens[sl.tokens.length - 1]!));
    if (depth > 0 || this.defKind) throw new ScriptError(`\`${f}\` defines a ${f === 'on' ? 'handler' : 'function'} and goes at the top level of the script, not inside another block.`, t0.line, t0.col, t0.end, `Move the \`${f}\` ... \`end\` lines out of the block; they may stand anywhere at the top level, before or after the lines that use them.`);
    const nameTok = c.peek();
    let name = '';
    let nameSpan: Span = tspan(t0);
    const params: Array<{ name: string; span: Span }> = [];
    let headerOk = true;
    try {
      if (!nameTok || nameTok.type !== 'word') throw c.fail(`Expected the name of the ${f === 'on' ? 'handler' : 'function'} after \`${f}\`, found ${describe(nameTok)}.`, `For example: ${f === 'on' ? 'on showFloor name' : 'function double x'}.`);
      c.i++;
      name = nameTok.text;
      nameSpan = tspan(nameTok);
      if (!c.atEnd) {
        for (;;) {
          const p = c.peek();
          if (!p || p.type !== 'word') throw c.fail(`Expected a parameter name, found ${describe(p)}.`, 'Parameters are names separated by commas: on showFloor name, seconds.');
          c.i++;
          params.push({ name: p.text, span: tspan(p) });
          if (!c.eatPunct(',')) break;
        }
        endOfStatement(c, [], 'Separate the parameters with commas.');
      }
    } catch (e) {
      if (!(e instanceof ScriptError)) throw e;
      this.addError(e);
      headerOk = false;
    }
    const was = this.defKind;
    const wasName = this.defName;
    this.defKind = f;
    this.defName = name.toLowerCase();
    let body: Stmt[];
    try {
      body = this.parseBlock({ word: name.toLowerCase() || f, kind: name ? `${f} ${name}` : f }, sl.line, depth + 1);
    } finally {
      this.defKind = was;
      this.defName = wasName;
    }
    if (!headerOk) return null;
    return { kind: 'def', form: f, name, nameSpan, params, body, ...lineSpan() };
  }
}

export interface ParseResult {
  program: Program;
  errors: ScriptDiagnostic[];
}

/** Parse a script text. Never throws: a bug inside the parser comes back as an `internal.error` diagnostic. */
/** `known`: names the script starts with (CompileOptions.vars), so `the count of doors` reads a list carried from an earlier chunk. */
export function parseScript(source: string, known: Iterable<string> = []): ParseResult {
  const lines = splitSource(source);
  ruleStack.length = 0;
  let lex: ReturnType<typeof lexScript> = { lines: [], errors: [] };
  let program: Program = { body: [] };
  let isTask = false;
  const found: ScriptError[] = [];
  const bugs: ScriptDiagnostic[] = [];
  try {
    lex = lexScript(source);
    // `script task` as the first line that is not a comment: the script is a task
    const head = lex.lines[0];
    if (head && head.tokens.length === 2 && lowerWord(head.tokens[0]) === 'script' && lowerWord(head.tokens[1]) === 'task') {
      lex = { ...lex, lines: lex.lines.slice(1) };
      isTask = true;
    }
    const parser = new Parser(lex.lines, known);
    parser.sourceLines = lines;
    try {
      program = parser.parseProgram();
    } catch (e) {
      bugs.push(internalDiagnostic(e, { line: 1 }, 'parse', lines));
    }
    found.push(...parser.errors);
    bugs.push(...parser.bugs);
  } catch (e) {
    bugs.push(internalDiagnostic(e, { line: 1 }, 'lex', lines));
  } finally {
    ruleStack.length = 0;
  }
  if (isTask) program = { ...program, task: true };
  // one error per line (R2): the first one found stays
  const seen = new Set<number>();
  const errors = [...lex.errors, ...found]
    .map((e) => attachTrace(e.toDiagnostic(), lines, { phase: e.phase ?? 'parse', ...(e.rule?.length ? { rule: e.rule } : { rule: ['Script'] }) }))
    .concat(bugs)
    .filter((d) => (seen.has(d.line) ? false : (seen.add(d.line), true)));
  errors.sort((a, b) => a.line - b.line || a.col - b.col);
  return { program, errors };
}

/** A parameter a script declares with `param name default value`. */
export interface ParamDecl {
  name: string;
  kind: 'text' | 'number' | 'yesno';
  default: string | number | boolean;
  line: number;
  col: number;
  end: number;
}

/** The parameters declared at the top level of a parsed script (the form of the Script tab is built from them). */
export function paramDecls(program: Program): ParamDecl[] {
  const out: ParamDecl[] = [];
  for (const s of program.body) {
    if (s.kind !== 'param') continue;
    out.push({ name: s.name, kind: s.default.k === 'str' ? 'text' : s.default.k === 'num' ? 'number' : 'yesno', default: s.default.v, line: s.line, col: s.col, end: s.end });
  }
  return out;
}
