// The grammar page, read as a grammar: structure lint of its ebnf blocks (no rule defined twice, none used but undefined, none
// defined but unused), and a table that ties every kind of the syntax tree (src/anim/script/ast.ts) to a rule of the page.
import { readFileSync, readdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { WEB } from './revision-helpers';
import { ebnfBlocks, lintRules, readRules } from './ebnf-helpers';

const read = (f: string): string => readFileSync(resolve(WEB, f), 'utf8');
const EXT_PAGES = readdirSync(resolve(WEB, 'docs-features')).filter((f) => /^animation-script-ext-.*\.md$/.test(f)).sort();
// the main page and the pages of the extensions are one grammar
const GRAMMAR = [read('docs-features/animation-script-grammar.md'), ...EXT_PAGES.map((f) => read(`docs-features/${f}`))].join('\n');

/** The text of a numbered section of the page: from its `## n.` heading to the next `## ` heading. */
function section(n: number): string {
  const m = new RegExp(`^## ${n}\\. [^\\n]*\\n([\\s\\S]*?)(?=^## \\d+\\. |(?![\\s\\S]))`, 'm').exec(GRAMMAR);
  if (!m) throw new Error(`no section ${n}`);
  return m[0];
}

/** Rules that are not used by another rule on purpose: the start rule, and rules that describe words of the language for the
 *  reader or for a test that compares them with the code (the reserved names, the loop names). */
const START_OR_PROSE_ONLY = ['Script', 'TaskScript', 'Token', 'Query', 'Summary', 'ReservedName', 'LoopVar', 'RelationStop', 'FilmOp',
  // roots of the zones and film pages: the Simple rule that lists them is written by the kernel on the main page
  'Zone', 'Route', 'RemoveZone', 'InsideZone', 'Subtitle', 'Chapter'];

describe('grammar page: structure of the ebnf blocks', () => {
  const rules = readRules(ebnfBlocks(GRAMMAR));

  it('reads a plausible number of rules', () => {
    expect(rules.length).toBeGreaterThan(120);
    for (const r of rules) expect(r.body.trim(), r.name).not.toBe('');
  });

  it('defines no rule twice', () => {
    expect(lintRules(rules).duplicates).toEqual([]);
  });

  it('uses no rule that is not defined', () => {
    expect(lintRules(rules, [], START_OR_PROSE_ONLY).undefinedNames).toEqual([]);
  });

  it('defines no rule that nothing uses (except the start and prose-only rules, and the rules the extension pages define)', () => {
    // An extension page defines its own words (ClashSet, PlantRelation, ...); the main page reaches them only through ExtSet and ExtRelation.
    const ofExtensions = readRules(ebnfBlocks(EXT_PAGES.map((f) => read(`docs-features/${f}`)).join('\n'))).map((r) => r.name);
    expect(lintRules(rules, [], [...START_OR_PROSE_ONLY, ...ofExtensions]).unused).toEqual([]);
  });

  it('the allowed list holds only rules that exist', () => {
    const names = new Set(rules.map((r) => r.name));
    expect(START_OR_PROSE_ONLY.filter((n) => !names.has(n))).toEqual([]);
  });

  it('the query grammar (section 8) stands on its own: it uses only its own rules and the lexical rules of section 1', () => {
    const lexical = new Set(readRules(ebnfBlocks(section(1))).map((r) => r.name));
    const query = readRules(ebnfBlocks(section(8)));
    expect(query.map((r) => r.name)).toEqual(expect.arrayContaining(['Query', 'QOperand', 'QNumber', 'Summary', 'SumBy']));
    const lint = lintRules(query, lexical, ['Query', 'Summary']);
    expect(lint.duplicates).toEqual([]);
    expect(lint.undefinedNames).toEqual([]);
    expect(lint.unused).toEqual([]);
  });

  it('the lint reader catches the faults it is for', () => {
    const bad = readRules('A ::= B C\nB ::= "x"\nB ::= "y"\nD ::= "z" /* A ::= nothing */\n(* E ::= "e" *)\n');
    expect(bad.map((r) => r.name)).toEqual(['A', 'B', 'B', 'D']);
    expect(lintRules(bad, [], ['A'])).toEqual({ duplicates: ['B'], undefinedNames: ['C'], unused: ['D'] });
  });
});

// ---- the syntax tree

/** The text of a type declaration of ast.ts, from `export type <name> =` to the first blank line or the next `export`. */
function declaration(src: string, name: string): string {
  const i = src.indexOf(`export type ${name} =`);
  if (i < 0) throw new Error(`no type ${name}`);
  const rest = src.slice(i + 1);
  const j = rest.search(/\n(?:export |\/\*\* Every statement|type Base)/);
  return src.slice(i, j < 0 ? undefined : i + 1 + j);
}

/** The values of a discriminant (`kind` or `k`) in a declaration: `k: 'a'` and `k: 'a' | 'b'`. */
function discriminants(decl: string, key: 'k' | 'kind'): string[] {
  const out: string[] = [];
  for (const m of decl.matchAll(new RegExp(`\\b${key}: ((?:'[A-Za-z]+'\\s*\\|?\\s*)+)`, 'g'))) for (const v of m[1]!.matchAll(/'([A-Za-z]+)'/g)) out.push(v[1]!);
  return out;
}

/** Statement kind -> the rule of the page that reads it. */
const STMT_RULE: Record<string, string | string[]> = {
  flyTo: 'Fly',
  flyView: 'FlyView',
  orbit: 'Orbit',
  set: 'SetStmt',
  mode: 'ModeStmt',
  preset: 'ApplyStmt',
  visibility: 'Visibility',
  select: 'SelectStmt',
  caption: 'Caption',
  label: 'Label',
  hover: 'Hover',
  wait: 'Wait',
  together: 'Together',
  repeat: 'Repeat',
  forEach: 'ForEach',
  put: 'Put',
  change: ['Put', 'Append', 'Prepend', 'Insert', 'Delete'],
  forEachVal: 'ForEachValue',
  if: 'If',
  try: 'Try',
  throw: 'Throw',
  check: 'Check',
  where: 'CheckWhere',
  expect: 'CheckExpect',
  while: 'While',
  repeatWith: 'RepeatWith',
  def: ['Def', 'Handler', 'Function'],
  call: 'CallStmt',
  return: 'Return',
  forEachChunk: 'ForEachChunk',
  exitRepeat: 'ExitRepeat',
  nextRepeat: 'NextRepeat',
  exitHandler: 'ExitHandler',
  seed: 'Seed',
  param: 'Param',
  use: 'Use',
  overlays: 'Overlays',
  fadeDefault: 'FadeNew',
  schedule: 'Schedule',
  at: 'At',
  tint: 'Tint',
  explode: 'Explode',
  collapse: 'Collapse',
  focus: 'Focus',
  section: 'Section',
  run: 'Run',
  forEachIssue: 'ForEachIssue',
  issueWalk: 'WalkTo',
  issueFly: 'FlyIssue',
  issueExamine: 'Examine',
  issueStatus: ['IssueStatus', 'Complete'],
  add: ['AddStmt', 'SubtractStmt'],
  log: 'Log',
  speed: 'Speed',
  cutLevels: 'CutLevels',
  forEachIn: 'ForEachIn',
  useExt: 'UseExt',
  ext: 'ExtStmt',
  look: ['Ghost', 'Desaturate', 'Highlight', 'ClearLook'],
  legend: 'Legend',
  putKey: 'PutKey',
  global: 'Global',
  ask: 'Ask',
  answer: 'Answer',
  confirm: 'Confirm',
  stopTask: 'StopTask',
  onError: 'OnError',
  error: 'Statement', // a line that did not parse: kept in the tree only to poison the names it would define
};

/** Expression kind (`k` of `Num`) -> the rule that reads it. */
const EXPR_RULE: Record<string, string | string[]> = {
  num: 'Number',
  var: 'Primary',
  neg: 'Unary',
  bin: ['Expr', 'Term', 'Power'],
  str: 'String',
  bool: 'BoolWord',
  cat: 'Cat',
  textTest: 'TextOp',
  prop: ['Fact', 'Property'],
  elist: 'EList',
  chunk: 'Chunk',
  number: 'NumberOf',
  sort: 'Sort',
  cmp: 'Cmp',
  and: 'CAnd',
  or: 'Cond',
  not: 'CNot',
  call: 'CallExpr',
  count: 'Count',
  countRows: 'Count',
  there: 'There',
  kv: 'KeyValue',
  list: 'ListLit',
  record: 'RecordLit',
  field: 'FieldOf',
  edge: 'Edge',
  hasField: 'HasField',
  isTest: 'IsOp',
  qty: 'UnitNumber',
  inUnit: 'Conv',
  matches: 'MatchOp',
  minutes: 'MinutesOf',
  obj: 'ObjectValue',
  nodes: 'NodeList',
  checkData: 'CheckData',
};

/** Kinds of `Elements` -> the rule that reads them. */
const ELEMENTS_RULE: Record<string, string | string[]> = {
  query: ['Criteria', 'ClassName'],
  set: 'Elements',
  selection: 'Elements',
  everything: 'Elements',
  it: 'Elements',
  gids: 'Elements',
  schedule: 'Elements',
  ext: 'ExtSet',
  except: 'ElemBase',
  narrow: 'Relation',
  value: 'ElemBase',
};

describe('grammar page: every kind of the syntax tree has a rule', () => {
  const ast = read('src/anim/script/ast.ts');
  const ruleNames = new Set(readRules(ebnfBlocks(GRAMMAR)).map((r) => r.name));
  const names = (v: string | string[]): string[] => (Array.isArray(v) ? v : [v]);

  const cases: Array<[string, string[], Record<string, string | string[]>]> = [
    ['Stmt (kind)', discriminants(declaration(ast, 'Stmt'), 'kind'), STMT_RULE],
    ['Num (k)', discriminants(declaration(ast, 'Num'), 'k'), EXPR_RULE],
    ['Elements (k)', discriminants(declaration(ast, 'Elements'), 'k'), ELEMENTS_RULE],
  ];

  for (const [label, kinds, table] of cases) {
    it(`${label}: the source lists kinds and the table covers each`, () => {
      expect(kinds.length, 'kinds read from ast.ts').toBeGreaterThan(5);
      expect(new Set(kinds).size, 'no kind twice').toBe(kinds.length);
      expect(kinds.filter((k) => !(k in table)), 'kinds missing from the table').toEqual([]);
    });
    it(`${label}: the table names no kind the source does not have`, () => {
      expect(Object.keys(table).filter((k) => !kinds.includes(k))).toEqual([]);
    });
    it(`${label}: each named rule is in the grammar page`, () => {
      const missing = Object.entries(table).flatMap(([k, v]) => names(v).filter((r) => !ruleNames.has(r)).map((r) => `${k} -> ${r}`));
      expect(missing).toEqual([]);
    });
  }

  it('the declaration reader finds the whole of a union (spot checks)', () => {
    expect(discriminants(declaration(ast, 'Stmt'), 'kind')).toEqual(expect.arrayContaining(['flyTo', 'section', 'forEachChunk', 'exitHandler']));
    expect(discriminants(declaration(ast, 'Num'), 'k')).toEqual(expect.arrayContaining(['num', 'and', 'or', 'there', 'count']));
    expect(discriminants(declaration(ast, 'Elements'), 'k')).toEqual(expect.arrayContaining(['query', 'schedule']));
  });
});
