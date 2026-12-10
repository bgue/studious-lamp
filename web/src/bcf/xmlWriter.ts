// The small pure part of the BCF writer: an indented XML writer, dates and blanks. Shared by write.ts (the viewer) and writeField.ts (the
// field page runtime), so the two write the same markup. No imports: it must stay small, it is built into every field page.

import { esc } from './xml';

export const XML_DECL = '<?xml version="1.0" encoding="UTF-8"?>';

export class W {
  private lines: string[] = [XML_DECL];
  private depth = 0;
  private stack: string[] = [];

  private pad(): string {
    return '  '.repeat(this.depth);
  }
  private attrs(a?: Record<string, string | number | boolean | undefined>): string {
    if (!a) return '';
    let s = '';
    for (const [k, v] of Object.entries(a)) if (v !== undefined) s += ` ${k}="${esc(String(v))}"`;
    return s;
  }
  open(name: string, a?: Record<string, string | number | boolean | undefined>): this {
    this.lines.push(`${this.pad()}<${name}${this.attrs(a)}>`);
    this.stack.push(name);
    this.depth++;
    return this;
  }
  close(): this {
    const n = this.stack.pop();
    this.depth--;
    this.lines.push(`${this.pad()}</${n}>`);
    return this;
  }
  leaf(name: string, text: string, a?: Record<string, string | number | boolean | undefined>): this {
    this.lines.push(`${this.pad()}<${name}${this.attrs(a)}>${esc(text)}</${name}>`);
    return this;
  }
  empty(name: string, a?: Record<string, string | number | boolean | undefined>): this {
    this.lines.push(`${this.pad()}<${name}${this.attrs(a)}/>`);
    return this;
  }
  toString(): string {
    return `${this.lines.join('\n')}\n`;
  }
}

export const DATETIME_RE = /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:\d\d)?$/;
export function dateTimeOr(s: string | undefined, now: () => string): string {
  if (s && DATETIME_RE.test(s)) return s;
  if (s) {
    const d = new Date(s);
    if (!Number.isNaN(d.getTime())) return d.toISOString();
  }
  return now();
}

export function blank(s: string | undefined): s is undefined {
  return s === undefined || s.trim() === '';
}
