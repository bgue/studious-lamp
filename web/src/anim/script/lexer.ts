// Tokenizer of the animation script language (src/anim/script). Pure: no DOM, no storage, no network.
//
// The language is line based: one statement per line. A comment starts with `--` or `#` and runs to the end of the line.
// Strings are in double quotes (curly quotes from a pasted text work too); a quote doubled inside a string stands for itself.
// A number may carry a time unit right after it (`2s`, `2sec`, `2seconds`, `2min`), a length unit (`2m`, `20mm`, `5cm`) or an area, volume
// or mass unit (`12m2`, `12m²`, `0.5m3`, `30kg`). A `#` followed by exactly six hex digits is a colour
// (`#e53935`, for `tint`); any other `#` starts a comment. Words are letters, digits and underscores, joined by dots
// (`xray.alphaMax`, `Pset_WallCommon.IsExternal`).

import { ScriptError } from './diagnostics';

export type TokType = 'word' | 'string' | 'number' | 'punct' | 'colour';

export interface Tok {
  type: TokType;
  /** The text as written (a string without its quotes). */
  text: string;
  /** Number tokens: the value. */
  num?: number;
  /** Number tokens: the time unit written right after the number (`s` seconds, `min` minutes), if any. */
  unit?: string;
  /** Number tokens: a length unit written right after the number (`2m`, `20mm`, `5cm`), if any. */
  length?: 'm' | 'cm' | 'mm';
  /** Number tokens: an area, volume or mass unit written right after the number (`12m2`, `0.5m3`, `30kg`), if any. Only a full expression takes it. */
  quantity?: 'm2' | 'm3' | 'kg';
  line: number;
  /** 1-based column of the first character. */
  col: number;
  /** Column after the last character. */
  end: number;
}

export interface SourceLine {
  /** 1-based line number. */
  line: number;
  tokens: Tok[];
  /** The line text, for messages. */
  text: string;
}

export interface LexResult {
  lines: SourceLine[];
  errors: ScriptError[];
}

/** Hard caps: a script is a short text. */
export const MAX_SOURCE_CHARS = 200_000;
export const MAX_SOURCE_LINES = 5000;

const isWordStart = (c: string): boolean => /[A-Za-z_À-￿]/.test(c);
const isWordPart = (c: string): boolean => /[A-Za-z0-9_À-￿]/.test(c) && !/[\u2007\u202F]/.test(c); // the no-break spaces in that range are spaces
const isDigit = (c: string): boolean => c >= '0' && c <= '9';
const OPEN_QUOTES = new Set(['"', '“', '”', '„']);
const CLOSE_QUOTES = new Set(['"', '”', '“']);
const NBSP = /[\u00A0\u2007\u202F]/; // no-break spaces pasted from documents count as spaces

/** The lexer's mark on an error: the phase and the grammar rules (section 1 of the grammar) it was in. */
function lexFault(e: ScriptError): ScriptError {
  e.phase = 'lex';
  e.rule = /no closing quote/.test(e.message) ? ['Script', 'Token', 'String'] : /right after the number/.test(e.message) ? ['Script', 'Token', 'Number'] : /too long|more than \d+ lines/.test(e.message) ? ['Script'] : ['Script', 'Token'];
  return e;
}

/** Split a text into lines of tokens. Lines with a lexical error are left out; the errors are collected. */
export function lexScript(source: string): LexResult {
  const errors: ScriptError[] = [];
  const out: SourceLine[] = [];
  if (source.length > MAX_SOURCE_CHARS) {
    errors.push(lexFault(new ScriptError(`The script is too long (more than ${MAX_SOURCE_CHARS} characters).`, 1, 1, 2, 'Split it into several scripts.')));
    return { lines: out, errors };
  }
  const rawLines = source.split(/\r\n|\r|\n/);
  if (rawLines.length > MAX_SOURCE_LINES) {
    errors.push(lexFault(new ScriptError(`The script has more than ${MAX_SOURCE_LINES} lines.`, MAX_SOURCE_LINES, 1, 2, 'Use `repeat` instead of writing the same lines again and again.')));
    return { lines: out, errors };
  }
  rawLines.forEach((text, idx) => {
    const lineNo = idx + 1;
    const r = lexLine(text, lineNo);
    if (r instanceof ScriptError) errors.push(lexFault(r));
    else if (r.length > 0) out.push({ line: lineNo, tokens: r, text });
  });
  return { lines: out, errors };
}

/** Tokens of one line, or the first lexical error of it. */
export function lexLine(text: string, line: number): Tok[] | ScriptError {
  const toks: Tok[] = [];
  const n = text.length;
  let i = 0;
  while (i < n) {
    const c = text[i]!;
    if (c === ' ' || c === '\t' || NBSP.test(c)) {
      i++;
      continue;
    }
    if (c === '#') {
      const cm = /^#[0-9a-fA-F]{6}(?![A-Za-z0-9_])/.exec(text.slice(i));
      if (cm) {
        toks.push({ type: 'colour', text: cm[0].toLowerCase(), line, col: i + 1, end: i + 1 + cm[0].length });
        i += cm[0].length;
        continue;
      }
    }
    if (c === '#' || (c === '-' && text[i + 1] === '-')) break; // a comment
    const start = i;
    if (OPEN_QUOTES.has(c)) {
      let s = '';
      i++;
      for (;;) {
        if (i >= n) return new ScriptError('This text has no closing quote.', line, start + 1, n + 1, 'End it with a double quote ".');
        const d = text[i]!;
        if (CLOSE_QUOTES.has(d)) {
          if (d === '"' && text[i + 1] === '"') {
            s += '"';
            i += 2;
            continue;
          }
          i++;
          break;
        }
        s += d;
        i++;
      }
      toks.push({ type: 'string', text: s, line, col: start + 1, end: i + 1 });
      continue;
    }
    // `3d` (the 3D pictures of `export field ... with 3d`) is a word, not a number with a stray letter
    if (c === '3' && /^3[dD](?![A-Za-z0-9_])/.test(text.slice(i))) {
      toks.push({ type: 'word', text: text.slice(i, i + 2), line, col: start + 1, end: i + 3 });
      i += 2;
      continue;
    }
    if (isDigit(c) || (c === '.' && isDigit(text[i + 1] ?? ''))) {
      const m = /^(?:\d+\.?\d*|\.\d+)/.exec(text.slice(i))!;
      i += m[0].length;
      const tok: Tok = { type: 'number', text: m[0], num: Number(m[0]), line, col: start + 1, end: i + 1 };
      // A unit glued to the number: `2s`. Other letters are a typo.
      if (i < n && isWordPart(text[i]!)) {
        const wm = /^[A-Za-z_]+[A-Za-z0-9_]*[\u00B2\u00B3]?/.exec(text.slice(i));
        const word = wm ? wm[0] : text[i]!;
        if (['s', 'sec', 'secs', 'second', 'seconds'].includes(word.toLowerCase())) {
          tok.unit = 's';
          i += word.length;
          tok.end = i + 1;
        } else if (['min', 'mins', 'minute', 'minutes'].includes(word.toLowerCase())) {
          tok.unit = 'min';
          i += word.length;
          tok.end = i + 1;
        } else if (['mm', 'cm', 'm'].includes(word.toLowerCase())) {
          tok.length = word.toLowerCase() as 'm' | 'cm' | 'mm';
          i += word.length;
          tok.end = i + 1;
        } else if (['m2', 'm\u00B2', 'm3', 'm\u00B3', 'kg'].includes(word.toLowerCase())) {
          const w = word.toLowerCase();
          tok.quantity = w === 'kg' ? 'kg' : w.endsWith('2') || w.endsWith('\u00B2') ? 'm2' : 'm3';
          i += word.length;
          tok.end = i + 1;
        } else {
          return new ScriptError(`Unexpected \`${word}\` right after the number ${m[0]}.`, line, i + 1, i + 1 + word.length, 'Durations are in seconds or minutes: write 2s, 2 seconds or 2 minutes. Write a space between a number and a word.');
        }
      }
      toks.push(tok);
      continue;
    }
    if (isWordStart(c)) {
      i++;
      while (i < n && isWordPart(text[i]!)) i++;
      if (text[i] !== undefined && /[\u00B2\u00B3]/.test(text[i]!) && text.slice(start, i).toLowerCase() === 'm') i++; // `m²`, `m³`
      while (text[i] === '.' && i + 1 < n && isWordPart(text[i + 1]!)) {
        i++;
        while (i < n && isWordPart(text[i]!)) i++;
      }
      toks.push({ type: 'word', text: text.slice(start, i), line, col: start + 1, end: i + 1 });
      continue;
    }
    const two = text.slice(i, i + 2);
    if (two === '!=' || two === '<>' || two === '<=' || two === '>=' || two === '==' || two === '&&') {
      toks.push({ type: 'punct', text: two, line, col: start + 1, end: i + 3 });
      i += 2;
      continue;
    }
    if ('=<>(),+-*/&^[]{}:'.includes(c)) {
      toks.push({ type: 'punct', text: c, line, col: start + 1, end: i + 2 });
      i++;
      continue;
    }
    if (c === "'") return new ScriptError("Use double quotes \" for text, not single quotes '.", line, start + 1, start + 2);
    return new ScriptError(`Unexpected character \`${c}\`.`, line, start + 1, start + 2, 'A script line holds words, numbers, "quoted text" and a few signs: + - * / ^ & && ( ) [ ] { } : , = < >.');
  }
  return toks;
}

/** Lower-case word of a token, or ''. */
export const lowerWord = (t: Tok | undefined): string => (t && t.type === 'word' ? t.text.toLowerCase() : '');
