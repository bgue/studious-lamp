// Soft keywords and relation words (docs/design/script-extensions.md A.4, A.5, C.4): a relation word ends a criteria only at depth 0,
// only when no value is due, and only with its partner word. Everything that parsed as a criteria before still does.
import { describe, expect, it } from 'vitest';
import { parseScript } from '../src/anim/script/parser';
import type { Elements, Stmt } from '../src/anim/script/ast';
import { BUILTIN_EXTENSIONS } from '../src/anim/script/ext';
import { withRegistry } from '../src/anim/script/ext/registry';
import type { ScriptExtension } from '../src/anim/script/ext/types';

const first = (text: string): { stmt: Stmt | undefined; errors: string[] } => {
  const r = parseScript(text);
  return { stmt: r.program.body[0], errors: r.errors.filter((e) => e.severity === 'error').map((e) => e.message) };
};
const targetOf = (s: Stmt | undefined): Elements | undefined => (s && 'target' in s ? (s.target as Elements) : undefined);
/** The query text, quotes dropped and case ignored (the parser normalises words to quoted values). */
const norm = (q: string | undefined): string | undefined => q?.replace(/'/g, '').toLowerCase();
const queryOf = (e: Elements | undefined): string | undefined => norm(e && e.k === 'query' ? e.query : e && e.k === 'narrow' && e.base?.k === 'query' ? e.base.query : undefined);

/** A relation of another extension, for the partner-word rules. */
const PARTNERS: ScriptExtension = {
  ns: 'toyp',
  title: 'Toy',
  summary: 'Toy.',
  relations: [
    { words: ['connected', 'to'], parse: (p) => p.elementBase(), resolve: () => new Set<string>() },
    { words: ['inside', 'zone'], parse: (p) => p.str('the zone'), resolve: () => new Set<string>() },
  ],
  diagnostics: {},
  help: [],
  grammar: { ebnf: '', keywords: [] },
};

describe('relation words stay words in criteria', () => {
  it('`where connected = true` is a criteria', () => {
    const { stmt, errors } = first('select where connected = true');
    expect(errors).toEqual([]);
    expect(queryOf(targetOf(stmt))).toBe('connected = true');
  });

  it('`where name = within` keeps `within` as a value', () => {
    const { stmt, errors } = first('select where name = within');
    expect(errors).toEqual([]);
    expect(queryOf(targetOf(stmt))).toBe('name = within');
  });

  it('`within` before a number does not end a criteria while a value is due', () => {
    const { errors } = first('select where name = within 5');
    expect(errors.join(' ')).not.toMatch(/distance/);
  });

  it('`within N m of X` ends a criteria at depth 0 and narrows it', () => {
    const { stmt, errors } = first('select where class = IfcSlab within 1 m of class IfcStair');
    expect(errors).toEqual([]);
    const t = targetOf(stmt)!;
    expect(t.k).toBe('narrow');
    expect(queryOf(t)).toBe('class = ifcslab');
  });

  it('inside parentheses a relation word is an ordinary word', () => {
    const { stmt, errors } = first('select where (name = within or name = near)');
    expect(errors).toEqual([]);
    expect(targetOf(stmt)?.k).toBe('query');
  });

  it('a glued length (`2m`, `20mm`) counts as a distance with its unit', () => {
    expect(first('select class IfcSlab within 2m of class IfcStair').errors).toEqual([]);
    expect(first('select class IfcSlab within 20mm of class IfcStair').errors).toEqual([]);
  });

  it('`near X within N m` is the same relation, the other way round', () => {
    expect(first('select class IfcSlab near class IfcStair within 1 m').errors).toEqual([]);
  });

  it('a seconds unit stays seconds: `wait 2s` is not a length', () => {
    expect(first('wait 2s').errors).toEqual([]);
  });

  it('`everything except` and parentheses build the new nodes', () => {
    expect(targetOf(first('hide everything except class IfcSlab').stmt)?.k).toBe('except');
    expect(first('hide (class IfcSlab) within 1 m of class IfcStair').errors).toEqual([]);
  });
});

describe('partner words of other extensions', () => {
  const parse = (text: string) => withRegistry([...BUILTIN_EXTENSIONS, PARTNERS], () => first(text));

  it('`connected` is a word of the criteria without its partner `to`', () => {
    const { stmt, errors } = parse('select where connected = true');
    expect(errors).toEqual([]);
    expect(queryOf(targetOf(stmt))).toBe('connected = true');
  });

  it('`connected to X` ends the criteria with its partner', () => {
    const { stmt, errors } = parse('select where class = IfcPipeSegment connected to class IfcPump');
    expect(errors).toEqual([]);
    expect(targetOf(stmt)?.k).toBe('narrow');
    expect(queryOf(targetOf(stmt))).toBe('class = ifcpipesegment');
  });

  it('`inside` without `zone` stays a word', () => {
    const { stmt, errors } = parse('select where inside = true');
    expect(errors).toEqual([]);
    expect(queryOf(targetOf(stmt))).toBe('inside = true');
  });
});
