// A small reader for the ```ebnf blocks of the grammar pages (W3C-style `Name ::= ...`; comments `(* *)` and `/* */`).
// It is not a parser of the notation: it finds the rules, the names they define and the names their bodies use.

export interface EbnfRule {
  name: string;
  /** The body with comments removed (strings, classes and hex codes left in). */
  body: string;
  /** Rule names the body uses, in order, with repeats. */
  uses: string[];
  /** The quoted terms of the body, as written without the quotes. */
  terms: string[];
}

/** The text of the ```ebnf blocks of a page, joined. */
export function ebnfBlocks(text: string): string {
  return [...text.matchAll(/^```ebnf\n([\s\S]*?)^```$/gm)].map((m) => m[1]).join('\n');
}

/** Walks a rule body once: yields names, terms and the cleaned text. Comments, classes and hex codes are skipped. */
function scan(src: string): { clean: string; names: string[]; terms: string[] } {
  let clean = '';
  const names: string[] = [];
  const terms: string[] = [];
  let i = 0;
  const n = src.length;
  while (i < n) {
    const c = src[i]!;
    const two = src.slice(i, i + 2);
    if (two === '(*') {
      const e = src.indexOf('*)', i + 2);
      const end = e < 0 ? n : e + 2;
      clean += src.slice(i, end).replace(/[^\n]/g, ' ');
      i = end;
    } else if (two === '/*') {
      const e = src.indexOf('*/', i + 2);
      const end = e < 0 ? n : e + 2;
      clean += src.slice(i, end).replace(/[^\n]/g, ' ');
      i = end;
    } else if (c === '"' || c === "'") {
      const e = src.indexOf(c, i + 1);
      if (e < 0) throw new Error(`unterminated ${c} term: ${src.slice(i, i + 40)}`);
      terms.push(src.slice(i + 1, e));
      clean += src.slice(i, e + 1);
      i = e + 1;
    } else if (c === '[') {
      const e = src.indexOf(']', i + 1);
      if (e < 0) throw new Error(`unterminated class: ${src.slice(i, i + 40)}`);
      clean += src.slice(i, e + 1);
      i = e + 1;
    } else if (two === '#x') {
      const m = /^#x[0-9A-Fa-f]+/.exec(src.slice(i))!;
      clean += m[0];
      i += m[0].length;
    } else if (/[A-Za-z]/.test(c)) {
      const m = /^[A-Za-z][A-Za-z0-9]*/.exec(src.slice(i))!;
      names.push(m[0]);
      clean += m[0];
      i += m[0].length;
    } else {
      clean += c;
      i++;
    }
  }
  return { clean, names, terms };
}

/** Every rule of the ebnf text, in order (a name defined twice appears twice). */
export function readRules(ebnf: string): EbnfRule[] {
  const lines = ebnf.split('\n');
  // Comments may span lines, so find the starts of rules on the text with comments blanked, line by line.
  const { clean } = scan(ebnf);
  const cleanLines = clean.split('\n');
  const starts: Array<{ at: number; name: string; col: number }> = [];
  cleanLines.forEach((l, k) => {
    const m = /^([A-Za-z][A-Za-z0-9]*)\s*::=/.exec(l);
    if (m && lines[k]!.startsWith(m[1]!)) starts.push({ at: k, name: m[1]!, col: m[0].length });
  });
  return starts.map((s, k) => {
    const end = k + 1 < starts.length ? starts[k + 1]!.at : cleanLines.length;
    const raw = [lines[s.at]!.slice(s.col), ...lines.slice(s.at + 1, end)].join('\n');
    const sc = scan(raw);
    return { name: s.name, body: sc.clean, uses: sc.names, terms: sc.terms };
  });
}

/** The quoted terms of one rule (case as written). */
export function termsOf(rules: EbnfRule[], name: string): string[] {
  const r = rules.filter((x) => x.name === name);
  if (r.length !== 1) throw new Error(`rule ${name}: ${r.length} definitions`);
  return r[0]!.terms;
}

export interface LintResult {
  duplicates: string[];
  undefinedNames: string[];
  unused: string[];
}

/** Structure lint: names defined twice, used but never defined, defined but never used. `external` names count as defined, `roots` as used. */
export function lintRules(rules: EbnfRule[], external: Iterable<string> = [], roots: Iterable<string> = []): LintResult {
  const defined = new Map<string, number>();
  for (const r of rules) defined.set(r.name, (defined.get(r.name) ?? 0) + 1);
  const ext = new Set(external);
  const used = new Set<string>(roots);
  for (const r of rules) for (const u of r.uses) if (u !== r.name) used.add(u);
  return {
    duplicates: [...defined].filter(([, c]) => c > 1).map(([n]) => n),
    undefinedNames: [...used].filter((u) => !defined.has(u) && !ext.has(u)).sort(),
    unused: [...defined.keys()].filter((d) => !used.has(d)).sort(),
  };
}
