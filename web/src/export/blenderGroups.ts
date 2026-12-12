// Settings groups of "Export to Blender": a group is a name, a match (a rule over facts of the element, a list of GlobalIds, a saved set, or the
// selection at export time), and the Blender settings its elements get (colour, opacity, emission, visibility, collection, pass index ...).
// An ordered list; the FIRST enabled group that matches an element wins; an element no group matches keeps the look of the export.
// Pure (no DOM, no app): the exporter collects the facts (blenderExport.ts), this module matches, parses and prints.
//
// The rule text is small and readable:  view.occluded = true      view.focus = true and ifc.class = IfcWall*      ifc.Pset_WallCommon.IsExternal = true
//   Every name has a namespace:  view.* (what the viewer shows), model.* (what the model is), issue.* (what the issues say), ifc.* (what the IFC file says).
//   facts:   view.focus view.occluded view.context view.normal view.hidden view.selected view.tinted view.seeThrough model.exterior issue.anchored
//            (= true, = false, or the bare name)
//   ifc.class = IfcWall*, IfcSlab     (a list; * and ? are wildcards; != to exclude)         ifc.storey = "Level 1"  (also contains)
//   a property:  ifc.Pset.Prop = value | != value | contains value | exists | missing     (ifc.Prop matches the property of any set)
//   an attribute: ifc.attr.Name | ObjectType | Tag | Description | PredefinedType
//   conditions are joined with `and`, or all with `or` (not both in one rule).
//   The old bare names (focus, occluded, ifcClass, storey, Pset.Prop ...) are still read; the printer and the built-in groups write the namespaced form.

import { editDistance, nearest } from '../registry/nearest';

export const GROUP_FACTS = ['focus', 'occluded', 'context', 'normal', 'hidden', 'selected', 'tinted', 'exterior', 'seeThrough', 'issueAnchored'] as const;
export type GroupFact = (typeof GROUP_FACTS)[number];

/** The namespaced name of each yes-or-no fact: what rules print and the dialog shows. */
export const FACT_NS: Readonly<Record<GroupFact, string>> = {
  focus: 'view.focus', occluded: 'view.occluded', context: 'view.context', normal: 'view.normal', hidden: 'view.hidden', selected: 'view.selected', tinted: 'view.tinted',
  seeThrough: 'view.seeThrough', exterior: 'model.exterior', issueAnchored: 'issue.anchored',
};
export const FACT_NAMES: readonly string[] = GROUP_FACTS.map((f) => FACT_NS[f]);
/** The attributes of an element a rule can read: `ifc.attr.<Name>`. */
export const IFC_ATTRS = ['Name', 'ObjectType', 'Tag', 'Description', 'PredefinedType'] as const;

/** What each name of a rule means, by its namespaced name (the dialog lists them). */
export const FACT_HELP: Readonly<Record<string, string>> = {
  'view.focus': 'the elements in focus (the selection and what it names)',
  'view.occluded': 'ghosted occluders: elements in the way of the focus for the camera',
  'view.context': 'the host and near context of the focus',
  'view.normal': 'drawn as they are (not focus, not ghosted, not hidden)',
  'view.hidden': 'hidden in the viewer',
  'view.selected': 'selected now',
  'view.tinted': 'coloured differently from the model (for example colour by discipline)',
  'model.exterior': 'part of the outside of the building (outer walls, roofs, outer slabs and openings)',
  'view.seeThrough': 'ghosted by the See-through mode (when it is on)',
  'issue.anchored': 'named by an issue (BCF topic)',
  'ifc.class': 'the IFC class; a list, with * and ? as wildcards: ifc.class = IfcWall*, IfcSlab',
  'ifc.storey': 'the name of the storey: ifc.storey = "Level 1" (also contains)',
  'ifc.<Pset>.<Prop>': 'a property of the element: ifc.Pset_WallCommon.IsExternal = true (also !=, contains, exists, missing; ifc.<Prop> reads any set)',
  'ifc.attr.<Name>': 'an attribute: ifc.attr.Name, ObjectType, Tag, Description or PredefinedType',
};

// ---------------------------------------------------------------- the data

/** What a group does to its elements in Blender. A key that is absent keeps what the export gives the element. */
export interface GroupSettings {
  /** #rrggbb: replaces the colour of the elements. */
  colour?: string;
  /** 0..1: replaces the opacity. */
  opacity?: number;
  /** 0..1: how far the colour goes toward grey. */
  desaturate?: number;
  /** #rrggbb of the emission; the element colour when absent and the strength is above 0. */
  emissionColour?: string;
  emissionStrength?: number;
  roughness?: number;
  metallic?: number;
  /** Show the elements as wire frames (viewport) and draw an outline (Freestyle line set on the collection). */
  wireframe?: boolean;
  castShadows?: boolean;
  /** A holdout object: cuts a hole in the picture, for compositing. */
  holdout?: boolean;
  visibleInRender?: boolean;
  visibleInViewport?: boolean;
  showInFront?: boolean;
  /** Blender collection name; XRAY_<group name> when absent. */
  collection?: string;
  /** Object pass index (the Object Index pass, for compositing masks). */
  passIndex?: number;
}

export type GroupMatch =
  | { kind: 'rule'; text: string }
  | { kind: 'list'; ids: string[] }
  | { kind: 'set'; name: string }
  /** The selection at the moment of the export; `ids` when the list was captured earlier (the same as a list). */
  | { kind: 'selection' };

export interface BlenderGroup {
  name: string;
  match: GroupMatch;
  settings: GroupSettings;
  enabled: boolean;
}

export const SETTING_KEYS = ['colour', 'opacity', 'desaturate', 'emissionColour', 'emissionStrength', 'roughness', 'metallic', 'wireframe', 'castShadows', 'holdout', 'visibleInRender', 'visibleInViewport', 'showInFront', 'collection', 'passIndex'] as const satisfies ReadonlyArray<keyof GroupSettings>;
const NUM_RANGE: Readonly<Record<string, readonly [number, number]>> = { opacity: [0, 1], desaturate: [0, 1], emissionStrength: [0, 1000], roughness: [0, 1], metallic: [0, 1], passIndex: [0, 32767] };
const BOOL_KEYS = ['wireframe', 'castShadows', 'holdout', 'visibleInRender', 'visibleInViewport', 'showInFront'] as const;
const HEX = /^#[0-9a-fA-F]{6}$/;
export const MAX_GROUPS = 40;
export const MAX_LIST_IDS = 20000;
const MAX_NAME = 60;

/** Settings that change the material (so a group gets a node group and its own materials). */
export const MATERIAL_KEYS = ['colour', 'opacity', 'desaturate', 'emissionColour', 'emissionStrength', 'roughness', 'metallic'] as const;
export const hasMaterialSettings = (s: GroupSettings): boolean => MATERIAL_KEYS.some((k) => s[k] !== undefined);

// ---------------------------------------------------------------- rules: parse and print

export interface RuleError {
  /** For a person: what is wrong and how to write it. */
  message: string;
  /** For a log: where in the text and what the parser saw. */
  detail: string;
  /** Character offset in the text. */
  at: number;
}

export type Condition =
  | { t: 'fact'; fact: GroupFact; value: boolean }
  | { t: 'class'; values: string[]; neg: boolean }
  | { t: 'storey'; op: '=' | 'contains'; value: string; neg: boolean }
  /** `path`: `Pset.Prop`, a bare `Prop` (any set) or `Attr.<Name>` (an attribute); the text form has `ifc.` in front. */
  | { t: 'prop'; path: string; op: '=' | 'contains' | 'exists'; value?: string; neg: boolean };

export interface ParsedRule {
  any: boolean;
  conditions: Condition[];
}

export type RuleResult = { ok: true; rule: ParsedRule } | { ok: false; error: RuleError };

const fail = (message: string, detail: string, at: number): { ok: false; error: RuleError } => ({ ok: false, error: { message, detail, at } });
const canonKey = (s: string): string => s.toLowerCase().replace(/[-_ ]/g, '');
/** Names (without - _ space, any case) to facts: the namespaced names and the old bare ones. */
const FACT_BY_KEY = new Map<string, GroupFact>();
for (const f of GROUP_FACTS) { FACT_BY_KEY.set(canonKey(FACT_NS[f]), f); FACT_BY_KEY.set(canonKey(f), f); }
for (const [k, f] of [['see-through', 'seeThrough'], ['issue', 'issueAnchored'], ['occluder', 'occluded'], ['ghosted', 'occluded'], ['view.occluder', 'occluded'], ['view.ghosted', 'occluded'], ['issue.anchor', 'issueAnchored']] as const) FACT_BY_KEY.set(canonKey(k), f);
const NAMESPACES = new Set(['view', 'model', 'issue']);
/** The candidate closest to a typed name by edit distance (the whole name; a bare word also against the part after the namespace), or null when none is close. */
function closest(word: string, candidates: readonly string[]): string | null {
  const w = word.toLowerCase();
  let best: string | null = null;
  let bestD = Infinity;
  for (const c of candidates) {
    const l = c.toLowerCase();
    const d = Math.min(editDistance(w, l), w.includes('.') ? Infinity : editDistance(w, l.slice(l.indexOf('.') + 1)));
    if (d < bestD) { best = c; bestD = d; }
  }
  return best !== null && bestD <= Math.max(2, Math.floor(w.length / 4)) ? best : null;
}
const didYouMean = (key: string): string => {
  const near = closest(key, FACT_NAMES.concat(['ifc.class', 'ifc.storey']));
  return near ? ` Did you mean ${near}?` : ` The names are ${FACT_NAMES.join(', ')}, ifc.class and ifc.storey.`;
};

const TRUE_WORDS = new Set(['true', 'yes', 'on', '1']);
const FALSE_WORDS = new Set(['false', 'no', 'off', '0']);

interface Piece { text: string; at: number }

/** Split at `and` / `or` words outside quotes. Returns the pieces and the joiner words seen. */
function splitConditions(text: string): { pieces: Piece[]; joiners: Set<string> } | RuleError {
  const pieces: Piece[] = [];
  const joiners = new Set<string>();
  let cur = '';
  let curAt = 0;
  let q = false;
  let i = 0;
  const push = (): void => { pieces.push({ text: cur, at: curAt }); cur = ''; };
  while (i < text.length) {
    const ch = text[i]!;
    if (ch === '"') { q = !q; cur += ch; i++; continue; }
    if (!q && /\s/.test(ch)) {
      const m = /^\s+(and|or)(?:\s+|$)/i.exec(text.slice(i));
      if (m) { joiners.add(m[1]!.toLowerCase()); push(); i += m[0].length; curAt = i; continue; }
    }
    cur += ch;
    i++;
  }
  if (q) return { message: 'A quote is not closed. Close the text in quotes with a second ".', detail: `unterminated string starting in "${text.slice(0, 40)}"`, at: text.indexOf('"') };
  push();
  return { pieces, joiners };
}

function unquote(s: string): string {
  const t = s.trim();
  return t.length >= 2 && t.startsWith('"') && t.endsWith('"') ? t.slice(1, -1) : t;
}

/** Split a value at commas outside quotes. */
function splitList(s: string): string[] {
  const out: string[] = [];
  let cur = '';
  let q = false;
  for (const ch of s) {
    if (ch === '"') q = !q;
    if (ch === ',' && !q) { out.push(cur); cur = ''; } else cur += ch;
  }
  out.push(cur);
  return out.map(unquote).filter((x) => x.length > 0);
}

function parseCondition(piece: Piece): { ok: true; c: Condition } | { ok: false; error: RuleError } {
  const raw = piece.text.trim();
  const at = piece.at + (piece.text.length - piece.text.trimStart().length);
  if (!raw) return fail('A condition is empty. Write for example "view.focus = true", and put "and" or "or" between conditions.', 'empty condition', at);
  const m = /^(not\s+)?("[^"]+"|[^\s=!~"]+)\s*(!=|=|\b(?:contains|exists|missing|in|is\s+not|is)\b)?\s*(.*)$/i.exec(raw);
  if (!m) return fail(`Could not read "${raw}". A condition is a name, an operator and a value, such as view.occluded = true.`, `no match for "${raw}"`, at);
  const neg0 = !!m[1];
  const key = unquote(m[2]!);
  let op = (m[3] ?? '').trim().toLowerCase().replace(/\s+/g, ' ');
  let rest = (m[4] ?? '').trim();
  const kk = canonKey(key);
  const fact = FACT_BY_KEY.get(kk);
  const head = kk.includes('.') ? kk.slice(0, kk.indexOf('.')) : '';
  const factName = fact ? FACT_NS[fact] : '';
  if (!fact && NAMESPACES.has(head)) return fail(`"${key}" is not a name of a rule.${didYouMean(key)}`, `unknown name "${key}" in the ${head} namespace`, at);
  if (!op) {
    if (fact && !rest) return { ok: true, c: { t: 'fact', fact, value: !neg0 } };
    if (rest.startsWith('=') || rest.startsWith('!')) return fail(`Could not read the operator in "${raw}". Use =, != , contains, exists, missing or in.`, `operator "${rest.slice(0, 3)}"`, at);
    const near = !fact && !key.includes('.') ? closest(key, FACT_NAMES) : null;
    return fail(`"${raw}" is missing an operator. Write "${key} = value"${fact ? ` or just "${factName}"` : near ? ` or just "${near}"` : ''}.`, `no operator after "${key}"`, at);
  }
  if (neg0) return fail(`"not" can only stand in front of a fact name (not ${factName || 'view.focus'}). Use != for "${key}".`, 'not before a comparison', at);
  if (op === 'is') op = '=';
  if (op === 'is not') op = '!=';
  if (fact) {
    if (op !== '=' && op !== '!=') return fail(`"${factName}" is a yes-or-no fact: write ${factName} = true or ${factName} = false.`, `operator ${op} on fact ${fact}`, at);
    const w = unquote(rest).toLowerCase();
    const v = TRUE_WORDS.has(w) ? true : FALSE_WORDS.has(w) ? false : null;
    if (v === null) return fail(`"${factName}" needs true or false, not "${rest}". Write ${factName} = true.`, `bad boolean "${rest}"`, at);
    return { ok: true, c: { t: 'fact', fact, value: op === '=' ? v : !v } };
  }
  if (kk === 'ifc.class' || kk === 'ifcclass' || kk === 'class') {
    if (op !== '=' && op !== '!=' && op !== 'in' && op !== 'contains') return fail('ifc.class takes = (or in) with a list, != to leave classes out, or contains. For example ifc.class = IfcWall*, IfcSlab.', `operator ${op} on ifc.class`, at);
    const values = splitList(rest);
    if (values.length === 0) return fail('ifc.class needs at least one class, for example ifc.class = IfcWall*.', 'empty class list', at);
    return { ok: true, c: { t: 'class', values: op === 'contains' ? values.map((v) => `*${v}*`) : values, neg: op === '!=' } };
  }
  if (kk === 'ifc.storey' || kk === 'storey' || kk === 'level') {
    if (op !== '=' && op !== '!=' && op !== 'contains') return fail('ifc.storey takes =, != or contains, for example ifc.storey = "Level 1".', `operator ${op} on ifc.storey`, at);
    const value = unquote(rest);
    if (!value) return fail('ifc.storey needs a name, for example ifc.storey = "Level 1".', 'empty storey', at);
    return { ok: true, c: { t: 'storey', op: op === 'contains' ? 'contains' : '=', value, neg: op === '!=' } };
  }
  // a bare word that is almost a fact name (a typo), with a yes-or-no value: a mistake, not a property
  if (!key.includes('.') && (op === '=' || op === '!=') && (TRUE_WORDS.has(unquote(rest).toLowerCase()) || FALSE_WORDS.has(unquote(rest).toLowerCase()))) {
    const near = closest(key, FACT_NAMES);
    if (near) return fail(`"${key}" is not a name of a rule. Did you mean ${near}? (A property of any set is written ifc.${key}.)`, `unknown name "${key}", nearest ${near}`, at);
  }
  // a property or an attribute: `ifc.` in front (the old text form has none)
  let path = key;
  if (head === 'ifc') path = key.slice(4);
  if (head === 'ifc' && /^attr\./i.test(path)) {
    const an = path.slice(5);
    const known = IFC_ATTRS.find((x) => x.toLowerCase() === an.toLowerCase());
    if (!known) return fail(`"${an}" is not an attribute I read.${nearest(an, IFC_ATTRS, 2).length ? ` Did you mean ifc.attr.${nearest(an, IFC_ATTRS, 1)[0]}?` : ''} The attributes are ${IFC_ATTRS.join(', ')}.`, `unknown attribute "${an}"`, at);
    path = `Attr.${known}`;
  }
  if (!path || !/^[A-Za-z0-9_.:\- ]+$/.test(path)) return fail(`"${key}" is not a property name. A property is ifc.Pset.Prop (or ifc.Prop), such as ifc.Pset_WallCommon.IsExternal.`, `bad property path "${key}"`, at);
  if (op === 'exists' || op === 'missing') {
    if (rest) return fail(`"${op}" takes no value. Write ${key} ${op}.`, `value after ${op}`, at);
    return { ok: true, c: { t: 'prop', path, op: 'exists', neg: op === 'missing' } };
  }
  if (op === 'in') return fail('"in" is for ifc.class. A property takes = value or contains value.', 'in on a property', at);
  if (!rest) return fail(`${key} ${op} needs a value. Write ${key} ${op} something, or ${key} exists.`, `no value after ${op}`, at);
  rest = unquote(rest);
  return { ok: true, c: { t: 'prop', path, op: op === 'contains' ? 'contains' : '=', value: rest, neg: op === '!=' } };
}

export function parseRule(text: string): RuleResult {
  const t = text.trim();
  if (!t) return fail('The rule is empty. Write for example "occluded = true".', 'empty rule', 0);
  const sp = splitConditions(text);
  if ('message' in sp) return { ok: false, error: sp };
  if (sp.joiners.size > 1) return fail('A rule can join its conditions with "and" or with "or", not both. Make two groups instead.', 'mixed and/or', Math.max(0, text.search(/\s(and|or)\s/i)));
  const conditions: Condition[] = [];
  for (const p of sp.pieces) {
    const r = parseCondition(p);
    if (!r.ok) return r;
    conditions.push(r.c);
  }
  return { ok: true, rule: { any: sp.joiners.has('or'), conditions } };
}

const needsQuote = (s: string): boolean => /[\s,"=]/.test(s) || /^(and|or|not)$/i.test(s);
const q = (s: string): string => (needsQuote(s) ? `"${s.replace(/"/g, "'")}"` : s);

export function printCondition(c: Condition): string {
  switch (c.t) {
    case 'fact': return `${FACT_NS[c.fact]} = ${c.value ? 'true' : 'false'}`;
    case 'class': return `ifc.class ${c.neg ? '!=' : '='} ${c.values.map(q).join(', ')}`;
    case 'storey': return `ifc.storey ${c.neg ? '!=' : c.op === 'contains' ? 'contains' : '='} ${q(c.value)}`;
    case 'prop': {
      const name = q(/^Attr\./.test(c.path) ? `ifc.attr.${c.path.slice(5)}` : `ifc.${c.path}`);
      if (c.op === 'exists') return `${name} ${c.neg ? 'missing' : 'exists'}`;
      return `${name} ${c.op === 'contains' ? 'contains' : c.neg ? '!=' : '='} ${q(c.value ?? '')}`;
    }
  }
}

export const printRule = (r: ParsedRule): string => r.conditions.map(printCondition).join(r.any ? ' or ' : ' and ');

/** The text of a rule in its one canonical spelling (the text itself when it does not parse). */
export function canonicalRule(text: string): string {
  const r = parseRule(text);
  return r.ok ? printRule(r.rule) : text.trim();
}

// ---------------------------------------------------------------- matching

/** What the matcher knows about one element. `flags` are the yes-or-no facts. */
export interface ElementFacts {
  gid: string;
  ifcClass: string;
  storey: string;
  /** The Name attribute (`ifc.attr.Name`). */
  name?: string;
  props?: Readonly<Record<string, string | number | boolean>>;
  flags: Readonly<Record<GroupFact, boolean>>;
}

export interface MatchContext {
  /** Saved sets by name (any case): GlobalIds. Absent: no sets are known (a run with no viewer). */
  sets?: ReadonlyMap<string, readonly string[]> | null;
  /** The GlobalIds selected at export time. */
  selection?: readonly string[] | null;
}

const wildRe = new Map<string, RegExp>();
/** `*` any run, `?` one character, the rest literal, case-insensitive; the whole text must match. */
export function wildcard(pattern: string, text: string): boolean {
  let re = wildRe.get(pattern);
  if (!re) {
    re = new RegExp('^' + pattern.replace(/[.+^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '.*').replace(/\?/g, '.') + '$', 'i');
    wildRe.set(pattern, re);
  }
  return re.test(text);
}

const eqText = (a: string, b: string): boolean => {
  if (a.toLowerCase() === b.toLowerCase()) return true;
  const x = Number(a);
  const y = Number(b);
  return a.trim() !== '' && b.trim() !== '' && Number.isFinite(x) && Number.isFinite(y) && Math.abs(x - y) < 1e-9;
};

/** The values of the properties a path names: `Pset.Prop` exactly (any case), or a bare `Prop` in any set. */
function propValues(f: ElementFacts, path: string): Array<string | number | boolean> {
  const props = f.props;
  const want = path.toLowerCase();
  if (want === 'attr.name') return f.name ? [f.name] : [];
  if (!props) return [];
  const out: Array<string | number | boolean> = [];
  const dotted = want.includes('.');
  for (const [k, v] of Object.entries(props)) {
    const lk = k.toLowerCase();
    if (dotted ? lk === want : lk === want || lk.endsWith('.' + want)) out.push(v);
  }
  return out;
}

export function conditionHolds(c: Condition, f: ElementFacts): boolean {
  switch (c.t) {
    case 'fact': return f.flags[c.fact] === c.value;
    case 'class': return c.values.some((p) => wildcard(p, f.ifcClass)) !== c.neg;
    case 'storey': {
      const hit = c.op === 'contains' ? f.storey.toLowerCase().includes(c.value.toLowerCase()) : wildcard(c.value, f.storey);
      return hit !== c.neg;
    }
    case 'prop': {
      const vs = propValues(f, c.path);
      if (c.op === 'exists') return (vs.length > 0) !== c.neg;
      const want = c.value ?? '';
      const hit = vs.some((v) => (c.op === 'contains' ? String(v).toLowerCase().includes(want.toLowerCase()) : eqText(String(v), want)));
      return hit !== c.neg;
    }
  }
}

export const ruleHolds = (r: ParsedRule, f: ElementFacts): boolean => (r.any ? r.conditions.some((c) => conditionHolds(c, f)) : r.conditions.every((c) => conditionHolds(c, f)));

/** The facts a rule asks for (so the exporter computes only those). */
export function factsUsed(groups: readonly BlenderGroup[]): Set<GroupFact> {
  const out = new Set<GroupFact>();
  for (const g of groups) {
    if (!g.enabled || g.match.kind !== 'rule') continue;
    const r = parseRule(g.match.text);
    if (r.ok) for (const c of r.rule.conditions) if (c.t === 'fact') out.add(c.fact);
  }
  return out;
}

export interface GroupResult {
  group: BlenderGroup;
  /** The elements the group takes: matched and not taken by an earlier group. In scene order. */
  ids: string[];
  /** Elements the match alone gives, whatever came before. */
  matched: number;
  /** A rule that does not parse, or a set that does not exist. The group takes nothing. */
  error: RuleError | null;
  /** Something to look at: a rule of the user that matches nothing, all taken by earlier groups, GlobalIds that are not in the model. */
  warning: string | null;
  /** A neutral remark, not a problem: a built-in group that matches nothing in this view. */
  note: string | null;
  /** The match as one line of text. */
  label: string;
}

export function matchLabel(m: GroupMatch): string {
  switch (m.kind) {
    case 'rule': return canonicalRule(m.text);
    case 'list': return `list: ${m.ids.length} element${m.ids.length === 1 ? '' : 's'}`;
    case 'set': return `set: ${m.name}`;
    case 'selection': return 'the selection at export';
  }
}

/** Match every group in order. The first enabled group that matches an element takes it; a disabled group takes nothing. */
export function matchGroups(groups: readonly BlenderGroup[], facts: readonly ElementFacts[], ctx: MatchContext = {}): GroupResult[] {
  const taken = new Set<string>();
  const known = new Set(facts.map((f) => f.gid));
  const results: GroupResult[] = [];
  for (const g of groups) {
    const res: GroupResult = { group: g, ids: [], matched: 0, error: null, warning: null, note: null, label: matchLabel(g.match) };
    results.push(res);
    let hit: (f: ElementFacts) => boolean = () => false;
    const m = g.match;
    let unknown = 0;
    if (m.kind === 'rule') {
      const r = parseRule(m.text);
      if (!r.ok) res.error = r.error;
      else hit = (f) => ruleHolds(r.rule, f);
    } else {
      let ids: readonly string[] | null | undefined;
      if (m.kind === 'list') ids = m.ids;
      else if (m.kind === 'selection') {
        ids = ctx.selection;
        if (!ids || ids.length === 0) res.warning = 'Nothing is selected, so this group takes nothing.';
      } else {
        const key = m.name.trim().toLowerCase();
        const found = ctx.sets ? [...ctx.sets.entries()].find(([n]) => n.trim().toLowerCase() === key) : undefined;
        if (!found) res.error = { message: ctx.sets ? `There is no saved set named "${m.name}".` : 'Saved sets are only known in the viewer. Use a list of GlobalIds here.', detail: `set "${m.name}" not found among ${ctx.sets ? ctx.sets.size : 0} sets`, at: 0 };
        else ids = found[1];
      }
      if (ids) {
        const s = new Set(ids);
        unknown = [...s].filter((x) => !known.has(x)).length;
        hit = (f) => s.has(f.gid);
      }
    }
    if (g.enabled && !res.error) {
      for (const f of facts) {
        if (!hit(f)) continue;
        res.matched++;
        if (taken.has(f.gid)) continue;
        taken.add(f.gid);
        res.ids.push(f.gid);
      }
    } else if (!res.error) {
      for (const f of facts) if (hit(f)) res.matched++;
    }
    if (!res.warning && !res.error) {
      if (res.matched === 0 && isBuiltInGroup(g)) res.note = '0 now';
      else if (res.matched === 0) res.warning = m.kind === 'rule' ? 'This rule matches no element of the model.' : m.kind === 'set' ? 'This set has no element in the model.' : 'None of these elements is in the model.';
      else if (g.enabled && res.ids.length === 0) res.warning = 'Every matching element is taken by a group above it.';
      else if (unknown > 0) res.warning = `${unknown} GlobalId${unknown === 1 ? '' : 's'} not in the model.`;
    }
  }
  return results;
}

// ---------------------------------------------------------------- validation of the stored form

export interface GroupProblem { path: string; message: string }

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);

function cleanSettings(raw: unknown, path: string, bad: GroupProblem[]): GroupSettings {
  const out: GroupSettings = {};
  if (raw === undefined || raw === null) return out;
  if (!isObj(raw)) { bad.push({ path, message: 'settings must be a map' }); return out; }
  const o = out as Record<string, unknown>;
  for (const [k, v] of Object.entries(raw)) {
    if (v === null || v === undefined) continue;
    if (!(SETTING_KEYS as readonly string[]).includes(k)) { bad.push({ path: `${path}.${k}`, message: `unknown setting (known: ${SETTING_KEYS.join(', ')})` }); continue; }
    if (k === 'colour' || k === 'emissionColour') {
      if (typeof v === 'string' && HEX.test(v)) o[k] = v.toLowerCase();
      else bad.push({ path: `${path}.${k}`, message: 'must be a colour like #aabbcc' });
    } else if (k === 'collection') {
      if (typeof v === 'string' && v.trim().length > 0 && v.length <= 63) o[k] = v.trim();
      else bad.push({ path: `${path}.${k}`, message: 'must be a collection name of 1 to 63 characters' });
    } else if ((BOOL_KEYS as readonly string[]).includes(k)) {
      if (typeof v === 'boolean') o[k] = v;
      else bad.push({ path: `${path}.${k}`, message: 'must be true or false' });
    } else {
      const [lo, hi] = NUM_RANGE[k]!;
      if (typeof v === 'number' && Number.isFinite(v) && v >= lo && v <= hi && (k !== 'passIndex' || Number.isInteger(v))) o[k] = v;
      else bad.push({ path: `${path}.${k}`, message: `must be ${k === 'passIndex' ? 'a whole number' : 'a number'} from ${lo} to ${hi}` });
    }
  }
  return out;
}

/** A stored rule in the namespaced form (the old bare names are rewritten); text that does not parse is kept as it is, for the person to fix. */
function migrateRule(text: string): string {
  return canonicalRule(text.trim().slice(0, 600));
}

function cleanMatch(raw: unknown, path: string, bad: GroupProblem[]): GroupMatch | null {
  if (typeof raw === 'string') return { kind: 'rule', text: migrateRule(raw) };
  if (!isObj(raw)) { bad.push({ path, message: 'match must be a rule text or a map with a kind' }); return null; }
  const kind = raw['kind'] ?? (typeof raw['rule'] === 'string' || typeof raw['text'] === 'string' ? 'rule' : Array.isArray(raw['ids']) ? 'list' : typeof raw['set'] === 'string' ? 'set' : undefined);
  if (kind === 'rule') {
    const t = raw['text'] ?? raw['rule'];
    if (typeof t === 'string') return { kind: 'rule', text: migrateRule(t) };
    bad.push({ path: `${path}.text`, message: 'a rule needs its text' });
  } else if (kind === 'list') {
    const ids = raw['ids'];
    if (Array.isArray(ids) && ids.every((x) => typeof x === 'string')) {
      if (ids.length > MAX_LIST_IDS) bad.push({ path: `${path}.ids`, message: `at most ${MAX_LIST_IDS} GlobalIds` });
      return { kind: 'list', ids: [...new Set((ids as string[]).map((x) => x.trim()).filter(Boolean))].slice(0, MAX_LIST_IDS) };
    }
    bad.push({ path: `${path}.ids`, message: 'must be a list of GlobalIds' });
  } else if (kind === 'set') {
    const n = raw['name'] ?? raw['set'];
    if (typeof n === 'string' && n.trim()) return { kind: 'set', name: n.trim() };
    bad.push({ path: `${path}.name`, message: 'a set needs its name' });
  } else if (kind === 'selection') return { kind: 'selection' };
  else bad.push({ path: `${path}.kind`, message: 'must be rule, list, set or selection' });
  return null;
}

/** Check and clean a stored list of groups: bad entries are dropped and named in `problems`. */
export function cleanGroups(raw: unknown, path = 'groups'): { groups: BlenderGroup[]; problems: GroupProblem[] } {
  const bad: GroupProblem[] = [];
  const out: BlenderGroup[] = [];
  if (!Array.isArray(raw)) return { groups: [], problems: [{ path, message: 'must be a list of groups' }] };
  if (raw.length > MAX_GROUPS) bad.push({ path, message: `at most ${MAX_GROUPS} groups` });
  raw.slice(0, MAX_GROUPS).forEach((g, i) => {
    const p = `${path}[${i}]`;
    if (!isObj(g)) { bad.push({ path: p, message: 'a group is a map with name, match and settings' }); return; }
    const name = typeof g['name'] === 'string' ? g['name'].trim().slice(0, MAX_NAME) : '';
    if (!name) { bad.push({ path: `${p}.name`, message: 'a group needs a name' }); return; }
    const match = cleanMatch(g['match'], `${p}.match`, bad);
    if (!match) return;
    if (g['enabled'] !== undefined && typeof g['enabled'] !== 'boolean') bad.push({ path: `${p}.enabled`, message: 'must be true or false' });
    for (const k of Object.keys(g)) if (!['name', 'match', 'settings', 'enabled'].includes(k)) bad.push({ path: `${p}.${k}`, message: 'unknown key (known: name, match, settings, enabled)' });
    out.push({ name, match, settings: cleanSettings(g['settings'], `${p}.settings`, bad), enabled: g['enabled'] !== false });
  });
  return { groups: out, problems: bad };
}

// ---------------------------------------------------------------- defaults

const rule = (name: string, text: string): BlenderGroup => ({ name, match: { kind: 'rule', text }, settings: {}, enabled: true });

/** The groups that mirror today's look: they change nothing in Blender, they sort the elements into collections you can switch on and off. */
export function defaultGroups(): BlenderGroup[] {
  return [rule('Focus', 'view.focus = true'), rule('Occluders', 'view.occluded = true'), rule('Context', 'view.context = true'), rule('Hidden', 'view.hidden = true')];
}

export const SEE_THROUGH_GROUP_NAME = 'See-through';

/** A group the viewer ships (Focus, Occluders, Context, Hidden, See-through) with its own rule: it may match nothing in a view, and that is no problem. */
export function isBuiltInGroup(g: Pick<BlenderGroup, 'name' | 'match'>): boolean {
  if (g.match.kind !== 'rule') return false;
  const text = canonicalRule(g.match.text);
  return [...defaultGroups(), rule(SEE_THROUGH_GROUP_NAME, 'view.seeThrough = true')].some((b) => b.name === g.name && b.match.kind === 'rule' && b.match.text === text);
}

export const groupsEqual = (a: readonly BlenderGroup[], b: readonly BlenderGroup[]): boolean => JSON.stringify(a) === JSON.stringify(b);

/** The list to export: the See-through group goes first while the mode is on (and the list is still the built-in one, or has no rule on seeThrough). */
export function effectiveGroups(list: readonly BlenderGroup[], seeThroughOn: boolean): BlenderGroup[] {
  const out = list.map((g) => ({ ...g, settings: { ...g.settings } }));
  if (!seeThroughOn) return out;
  const uses = out.some((g) => g.match.kind === 'rule' && /see-?through/i.test(g.match.text));
  if (uses || !groupsEqual(list, defaultGroups())) return out;
  return [rule(SEE_THROUGH_GROUP_NAME, 'view.seeThrough = true'), ...out];
}

/** The collection a group's elements go to: its own name, else XRAY_<name>; never one of the script's role collections, and unique in the list. */
export function collectionNames(groups: readonly BlenderGroup[]): string[] {
  const reserved = new Set(['xray_focus', 'xray_context', 'xray_other', 'xray_focuslayer']);
  const used = new Set<string>();
  return groups.map((g) => {
    let base = (g.settings.collection ?? `XRAY_${g.name}`).replace(/[\r\n]/g, ' ').slice(0, 55);
    if (reserved.has(base.toLowerCase())) base += ' group';
    let name = base;
    for (let n = 2; used.has(name.toLowerCase()); n++) name = `${base} ${n}`;
    used.add(name.toLowerCase());
    return name;
  });
}

// ---------------------------------------------------------------- the text form of a list of groups

/**
 * One group per line:   [off] Name: <match> -> key value, key value
 * <match>: a rule (occluded = true) | list GID, GID | set "Name" | selection.   Lines starting with # are comments.
 */
const SETTING_ALIASES: Readonly<Record<string, keyof GroupSettings>> = {
  color: 'colour', colour: 'colour', opacity: 'opacity', alpha: 'opacity', desaturate: 'desaturate', emission: 'emissionStrength', emissionstrength: 'emissionStrength', emissioncolour: 'emissionColour', emissioncolor: 'emissionColour',
  roughness: 'roughness', metallic: 'metallic', wireframe: 'wireframe', outline: 'wireframe', castshadows: 'castShadows', shadows: 'castShadows', holdout: 'holdout', render: 'visibleInRender', visibleinrender: 'visibleInRender',
  viewport: 'visibleInViewport', visibleinviewport: 'visibleInViewport', infront: 'showInFront', showinfront: 'showInFront', collection: 'collection', passindex: 'passIndex', pass: 'passIndex',
};

export interface TextProblem { line: number; message: string; detail: string }

export function parseGroupsText(text: string): { groups: BlenderGroup[]; problems: TextProblem[] } {
  const groups: BlenderGroup[] = [];
  const problems: TextProblem[] = [];
  text.split(/\r?\n|;/).forEach((raw, i) => {
    const line = i + 1;
    let s = raw.trim();
    if (!s || s.startsWith('#')) return;
    let enabled = true;
    const off = /^\[off\]\s*/i.exec(s);
    if (off) { enabled = false; s = s.slice(off[0].length); }
    const colon = s.indexOf(':');
    if (colon <= 0) { problems.push({ line, message: `Line ${line}: write "Name: rule" (and optionally "-> setting value, ...").`, detail: `no colon in "${s.slice(0, 40)}"` }); return; }
    const name = unquote(s.slice(0, colon));
    s = s.slice(colon + 1).trim();
    const arrow = s.search(/\s->\s|\s->$/);
    const matchText = (arrow >= 0 ? s.slice(0, arrow) : s).trim();
    const setText = arrow >= 0 ? s.slice(arrow).replace(/^\s*->\s*/, '') : '';
    let match: unknown;
    const lw = /^(list|ids)\s+(.*)$/i.exec(matchText);
    const sw = /^set\s+(.*)$/i.exec(matchText);
    if (lw) match = { kind: 'list', ids: splitList(lw[2]!) };
    else if (sw) match = { kind: 'set', name: unquote(sw[1]!) };
    else if (/^selection$/i.test(matchText)) match = { kind: 'selection' };
    else match = { kind: 'rule', text: matchText };
    const settings: Record<string, unknown> = {};
    for (const part of splitList(setText)) {
      const m = /^([A-Za-z]+)\s*[= ]\s*(.+)$/.exec(part.trim());
      const key = m ? SETTING_ALIASES[m[1]!.toLowerCase()] : undefined;
      if (!m || !key) { problems.push({ line, message: `Line ${line}: "${part.trim()}" is not a setting. Known: ${SETTING_KEYS.join(', ')}.`, detail: `unknown setting "${part.trim()}"` }); continue; }
      const v = unquote(m[2]!);
      if ((BOOL_KEYS as readonly string[]).includes(key)) settings[key] = TRUE_WORDS.has(v.toLowerCase()) ? true : FALSE_WORDS.has(v.toLowerCase()) ? false : v;
      else if (key === 'colour' || key === 'emissionColour' || key === 'collection') settings[key] = v;
      else settings[key] = Number(v);
    }
    const c = cleanGroups([{ name, match, settings, enabled }], `line ${line}`);
    for (const p of c.problems) problems.push({ line, message: `Line ${line}: ${p.path.replace(/^line \d+\[0\]\.?/, '')} ${p.message}.`, detail: `${p.path}: ${p.message}` });
    groups.push(...c.groups);
  });
  if (groups.length > MAX_GROUPS) problems.push({ line: 0, message: `At most ${MAX_GROUPS} groups.`, detail: `${groups.length} groups` });
  return { groups: groups.slice(0, MAX_GROUPS), problems };
}

const settingText = (k: keyof GroupSettings, v: unknown): string => {
  const label = k === 'visibleInRender' ? 'render' : k === 'visibleInViewport' ? 'viewport' : k === 'showInFront' ? 'inFront' : k === 'emissionStrength' ? 'emission' : k;
  return typeof v === 'boolean' ? `${label} ${v ? 'on' : 'off'}` : typeof v === 'string' ? `${label} ${q(v)}` : `${label} ${v}`;
};

export function printGroups(groups: readonly BlenderGroup[]): string {
  return groups.map((g) => {
    const m = g.match;
    const mt = m.kind === 'rule' ? canonicalRule(m.text) : m.kind === 'list' ? `list ${m.ids.map(q).join(', ')}` : m.kind === 'set' ? `set ${q(m.name)}` : 'selection';
    const sets = SETTING_KEYS.filter((k) => g.settings[k] !== undefined).map((k) => settingText(k, g.settings[k]));
    return `${g.enabled ? '' : '[off] '}${q(g.name)}: ${mt}${sets.length ? ` -> ${sets.join(', ')}` : ''}`;
  }).join('\n');
}

/** A value given to the operator, a script or a file: a list of groups, or the text form (a JSON list inside text is read too). */
export function readGroups(v: unknown): { groups: BlenderGroup[]; problems: string[] } {
  if (typeof v === 'string') {
    const t = v.trim();
    if (t.startsWith('[')) {
      try { return readGroups(JSON.parse(t)); } catch (e) { return { groups: [], problems: [`The groups are not valid JSON: ${e instanceof Error ? e.message : String(e)}`] }; }
    }
    const r = parseGroupsText(t);
    return { groups: r.groups, problems: r.problems.map((p) => p.message) };
  }
  const c = cleanGroups(v);
  return { groups: c.groups, problems: c.problems.map((p) => `${p.path}: ${p.message}`) };
}
