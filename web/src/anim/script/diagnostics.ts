// Errors and warnings of the animation script language: a message with line and column and, where one helps, a hint.
// Pure module. Lines and columns are 1-based; `end` is the column after the last character of the marked text.

export type Severity = 'error' | 'warning' | 'info';

/** One edit of a fix: replace the columns `col`..`end` of `line` with `text` (an insert has col = end). */
export interface FixEdit {
  line: number;
  col: number;
  end: number;
  text: string;
}

/** All fields after `hint` are optional and additive (docs/design/script-extensions.md B.1): `formatDiagnostic` ignores them. */
export interface ScriptDiagnostic {
  severity: Severity;
  line: number;
  col: number;
  end: number;
  /** What is wrong, in one sentence, with the offending text in backticks. */
  message: string;
  /** Assembled from the parts: did-you-mean, what is expected, the extension line. */
  hint?: string;
  /** Stable code: `syntax.unknown-statement`, `clash.pending`. */
  code?: string;
  /** What could stand here, at most 8, most likely first. */
  expected?: string[];
  /** Did-you-mean candidates, best first, at most 3. */
  suggestions?: string[];
  /** Applying it removes this diagnostic. */
  fix?: { title: string; edits: FixEdit[] };
  /** The extension a message belongs to (`clash`): the editor links the help group. */
  extension?: string;
  related?: Array<{ line: number; col: number; end: number; message: string }>;
}

/** The v2 parts of a diagnostic that an error carries along until it becomes a diagnostic. */
export interface ErrorExtras {
  code?: string;
  expected?: string[];
  suggestions?: string[];
  fix?: ScriptDiagnostic['fix'];
  extension?: string;
  related?: ScriptDiagnostic['related'];
}

/** An error that stops the statement being read; the parser collects it and goes on with the next line. */
export class ScriptError extends Error {
  constructor(
    message: string,
    readonly line: number,
    readonly col: number,
    readonly end: number,
    readonly hint?: string,
    readonly extras: ErrorExtras = {},
  ) {
    super(message);
    this.name = 'ScriptError';
  }
  /** The same error with v2 parts added. */
  with(extras: ErrorExtras): ScriptError {
    return new ScriptError(this.message, this.line, this.col, this.end, this.hint, { ...this.extras, ...extras });
  }
  toDiagnostic(severity: Severity = 'error'): ScriptDiagnostic {
    const d: ScriptDiagnostic = { severity, line: this.line, col: this.col, end: Math.max(this.end, this.col + 1), message: this.message };
    if (this.hint) d.hint = this.hint;
    const x = this.extras;
    d.code = x.code ?? inferCode(this.message, severity);
    if (x.expected?.length) d.expected = x.expected.slice(0, 8);
    if (x.suggestions?.length) d.suggestions = x.suggestions.slice(0, 3);
    if (x.fix) d.fix = x.fix;
    if (x.extension) d.extension = x.extension;
    if (x.related?.length) d.related = x.related;
    return d;
  }
}

/** "Line 3, column 5: message. Hint." for a log or a plain list. */
export function formatDiagnostic(d: ScriptDiagnostic): string {
  const where = d.line > 0 ? `Line ${d.line}, column ${d.col}: ` : '';
  const hint = d.hint ? ` ${d.hint}` : '';
  return `${where}${d.message}${hint}`;
}

/** Edit distance (Levenshtein) of two short words. */
export function editDistance(a: string, b: string): number {
  if (a === b) return 0;
  const m = a.length;
  const n = b.length;
  if (m === 0) return n;
  if (n === 0) return m;
  let prev = Array.from({ length: n + 1 }, (_, j) => j);
  for (let i = 1; i <= m; i++) {
    const cur = [i];
    for (let j = 1; j <= n; j++) {
      cur[j] = Math.min(prev[j]! + 1, cur[j - 1]! + 1, prev[j - 1]! + (a[i - 1] === b[j - 1] ? 0 : 1));
    }
    prev = cur;
  }
  return prev[n]!;
}

/** The candidates closest to `word`, best first: a prefix or a small edit distance. Case-insensitive. */
export function nearest(word: string, candidates: Iterable<string>, max = 3): string[] {
  const w = word.toLowerCase();
  const scored: Array<{ c: string; s: number }> = [];
  for (const c of candidates) {
    const l = c.toLowerCase();
    let s: number;
    if (l === w) s = 0;
    else if (w.length >= 2 && (l.startsWith(w) || w.startsWith(l))) s = 0.5;
    else if (w.length >= 3 && l.slice(0, 3) === w.slice(0, 3)) s = 1;
    else {
      // dotted paths: compare the last segment as well, so `alphamax` finds `xray.alphaMax`
      const d = editDistance(w, l);
      const last = l.includes('.') ? editDistance(w, l.slice(l.lastIndexOf('.') + 1)) : d;
      s = Math.min(d, last + 0.25);
    }
    const limit = w.length <= 3 ? 1 : Math.max(2, Math.floor(w.length / 3) + 1);
    if (s <= limit) scored.push({ c, s });
  }
  scored.sort((a, b) => a.s - b.s || a.c.length - b.c.length || (a.c < b.c ? -1 : 1));
  return scored.slice(0, max).map((x) => x.c);
}

/** "Did you mean `fading`?" or "Did you mean `a`, `b` or `c`?"; empty when nothing is close. */
export function didYouMean(word: string, candidates: Iterable<string>, max = 3): string {
  const near = nearest(word, candidates, max);
  if (near.length === 0) return '';
  const q = near.map((n) => `\`${n}\``);
  return `Did you mean ${q.length === 1 ? q[0] : `${q.slice(0, -1).join(', ')} or ${q[q.length - 1]}`}?`;
}

// ---------------------------------------------------------------- one-click fixes and codes, decided in one place

/** How far a written word may be from a candidate for a one-click fix: 1 edit for words of up to 5 letters, 2 for longer ones. */
export const fixDistance = (word: string): number => (word.length <= 5 ? 1 : 2);

/** Edit distance where swapping two neighbouring letters (`shwo`, `show`) costs one edit. */
function typoDistance(a: string, b: string): number {
  const m = a.length;
  const n = b.length;
  const d: number[][] = Array.from({ length: m + 1 }, (_, i) => [i, ...Array<number>(n).fill(0)]);
  for (let j = 0; j <= n; j++) d[0]![j] = j;
  for (let i = 1; i <= m; i++) {
    for (let j = 1; j <= n; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      d[i]![j] = Math.min(d[i - 1]![j]! + 1, d[i]![j - 1]! + 1, d[i - 1]![j - 1]! + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i]![j] = Math.min(d[i]![j]!, d[i - 2]![j - 2]! + 1);
    }
  }
  return d[m]![n]!;
}

/**
 * The candidate a fix may put in place of `word`: the best one, when it is within the bar of `fixDistance` and no other candidate
 * is as close (an ambiguous typo gets the "did you mean" text and no fix). Case is ignored. Null: no fix.
 */
export function fixCandidate(word: string, near: readonly string[]): string | null {
  const w = word.toLowerCase();
  const bar = fixDistance(w);
  const ds = near.map((c) => typoDistance(w, c.toLowerCase()));
  const best = Math.min(...ds);
  if (!(best <= bar) || ds.filter((d) => d === best).length > 1) return null;
  return near[ds.indexOf(best)]!;
}

/** The fix edit for a typo: replace the span of `word` by the candidate, or none when the match is not close (see `fixCandidate`). */
export function typoFix(at: { line: number; col: number; end: number }, word: string, near: readonly string[]): FixEdit[] | undefined {
  const best = fixCandidate(word, near);
  return best ? [{ line: at.line, col: at.col, end: at.end, text: best }] : undefined;
}

/** A stable code for a message that was written without one (the older messages): by the way it starts. The first rule that fits wins. */
const CODE_RULES: Array<[RegExp, string]> = [
  [/^I did not expect/, 'syntax.unexpected'],
  [/^Expected /, 'syntax.expected'],
  [/is given twice in this statement/, 'syntax.repeated'],
  [/^Unexpected character|no closing quote|^Use double quotes|^Unexpected `.*` right after the number/, 'syntax.character'],
  [/^Blocks are nested/, 'block.too-deep'],
  [/^The `.*` on line \d+ has no `end/, 'block.unclosed-plain'],
  [/^`end .*` does not match: the open block/, 'block.wrong-end-plain'],
  [/has no block to close|block is empty/, 'block.unmatched'],
  [/is never called/, 'name.unused'],
  [/goes at the top level|is outside a (loop|function|handler)|^`return` is outside|^A one-line `if`/, 'block.misplaced'],
  [/^A function cannot do this|^The function `|^A function returns/, 'block.function'],
  [/^In the criteria|^Two comparisons in a row|cannot be used in a criteria/, 'syntax.criteria'],
  [/^The line ends too soon|^A statement starts with a word|^A caption does not take|^A walk takes either/, 'syntax.unexpected'],
  [/^Put the statements of an `else/, 'block.misplaced'],
  [/known only while the schedule plays|running schedule are known only/, 'plan.live-only'],
  [/takes (no|\d+) value|but this call gives|ended without giving a value|does not return a value/, 'call.values'],
  [/^The parameter `.*` is a/, 'value.type'],
  [/^I do not know the name/, 'name.unknown'],
  [/is a word of the language and cannot/, 'name.reserved'],
  [/is already defined|is declared twice|is listed twice|^The parameter `.*` is given twice|^The library ".*" defines/, 'name.duplicate'],
  [/^`it` /, 'name.it-misplaced'],
  [/^I do not know /, 'name.unknown'],
  [/^There is no operator/, 'op.unknown'],
  [/^The operator ".*" (does not export|cannot run)/, 'op.not-allowed'],
  [/^The operator "/, 'op.params'],
  [/^There is no (saved script|preset|4D plan|issue)|^There is no saved view|^The plan has no milestone|^The library ".*" has an error|^The scripts use each other/, 'name.not-found'],
  [/selection set/, 'select.set'],
  [/divides by zero|square root|not a real number/, 'value.math'],
  [/is not a number|is not a mode|is not a date|is not a field|^This is .*, not|cannot be compared|can only be compared|yes\/no value/, 'value.type'],
  [/outside|must be a whole number|needs a whole number|must be more than|cannot be negative|too large|more than \d+ turns|is empty/, 'value.range'],
  [/more than \d+ (steps|statements|lines|characters)|^The script is too long|runs longer|loop can run at most|^This `repeat .*` loop ran|longer than the limit|is called \d+ levels deep/, 'limit.exceeded'],
  [/does not run\.|^The text has no/, 'loop.empty'],
  [/^The list is cut at/, 'limit.cut'],
  [/names cannot be checked now/, 'name.unchecked'],
  [/is a group of settings/, 'name.not-setting'],
  [/^The script has no parameter/, 'name.param-unknown'],
  [/needs the (model|issues|stored|issue filter|saved scripts)|needs a running schedule|^Issue statements need|^Reading element properties/, 'ext.needs-data'],
  [/issue|pin/i, 'issue.problem'],
];

/** The inferred code of an uncoded message; every diagnostic carries a code (the generic `script.*` ones when no rule fits). */
export function inferCode(message: string, severity: Severity = 'error'): string {
  for (const [re, code] of CODE_RULES) if (re.test(message)) return code;
  return severity === 'error' ? 'script.error' : severity === 'warning' ? 'script.warning' : 'script.info';
}
