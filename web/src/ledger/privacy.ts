// What never goes into a ledger: key-like fields (the same name test as the classifier settings), pictures and data URLs, endpoint
// credentials. Reviewer names are left out unless the existing opt-in is on (the caller decides; this file only has the field names).
// Pure.

/** Same pattern as classify/settings.ts SECRET_NAME. Kept here so the ledger does not import the classifier. */
export const SECRET_NAME = /key|token|secret|password|authorization|bearer|credential/i;
/** Fields that carry a picture or a person. */
const PICTURE_NAME = /^(snapshots?|thumbs?|thumbnails?|image|pictures?|png|jpeg|dataurl|imagedata)$/i;
const PERSON_NAME = /^(reviewer|author|reviewedby|confirmedby|modifiedauthor|assignedto)$/i;

export interface ScrubOptions {
  /** The existing reviewer opt-in. */
  includeReviewers?: boolean;
  /** Paths whose key-like names are allowed (e.g. `config.viewer.keymap`, from the config sections' `secretAllowPaths`); the path and below. */
  allowPaths?: readonly string[];
}

const allowedPath = (p: string, o: ScrubOptions): boolean => !!o.allowPaths?.some((a) => p === a || p.startsWith(`${a}.`) || p.startsWith(`${a}[`));

export interface ScrubReport {
  droppedKeys: string[];
  droppedValues: number;
}

const DATA_URL = /^\s*data:/i;
const LONG_B64 = /^[A-Za-z0-9+/=_-]{2000,}$/;

/** An http(s) URL without user info, query or fragment. Other text stays as it is. */
export function cleanUrl(s: string): string {
  if (!/^https?:\/\//i.test(s)) return s;
  try {
    const u = new URL(s);
    return `${u.protocol}//${u.host}${u.pathname === '/' ? '' : u.pathname}`;
  } catch { return s; }
}

/** A copy of `v` without key-like fields, picture fields, data URLs and (unless opted in) person fields. Arrays and objects are walked. */
export function scrub<T>(v: T, o: ScrubOptions = {}, report?: ScrubReport, path = ''): T {
  const rep = report ?? { droppedKeys: [], droppedValues: 0 };
  const walk = (x: unknown, p: string, depth: number): unknown => {
    if (depth > 12) return undefined;
    if (typeof x === 'string') {
      if (DATA_URL.test(x) || LONG_B64.test(x)) { rep.droppedValues++; return undefined; }
      return cleanUrl(x);
    }
    if (typeof x === 'function' || typeof x === 'symbol' || typeof x === 'bigint') return undefined;
    if (Array.isArray(x)) return x.map((y, i) => walk(y, `${p}[${i}]`, depth + 1)).filter((y) => y !== undefined);
    if (x && typeof x === 'object') {
      const out: Record<string, unknown> = {};
      for (const [k, y] of Object.entries(x as Record<string, unknown>)) {
        if (SECRET_NAME.test(k) || PICTURE_NAME.test(k) || (!o.includeReviewers && PERSON_NAME.test(k))) { rep.droppedKeys.push(p ? `${p}.${k}` : k); continue; }
        const w = walk(y, p ? `${p}.${k}` : k, depth + 1);
        if (w !== undefined) out[k] = w;
      }
      return out;
    }
    return x;
  };
  return walk(v, path, 0) as T;
}

/** Problems found in a ledger text: a key-like field name, a data URL, or a reviewer field (when not allowed). For the tests and the export check. */
export function privacyProblems(text: string, o: ScrubOptions = {}): string[] {
  const out: string[] = [];
  const lines = text.split('\n').filter(Boolean);
  lines.forEach((line, i) => {
    let v: unknown;
    try { v = JSON.parse(line); } catch { out.push(`line ${i + 1}: not JSON`); return; }
    const visit = (x: unknown, p: string): void => {
      if (typeof x === 'string') { if (DATA_URL.test(x)) out.push(`line ${i + 1}: data URL at ${p}`); return; }
      if (Array.isArray(x)) { x.forEach((y, j) => visit(y, `${p}[${j}]`)); return; }
      if (x && typeof x === 'object') {
        for (const [k, y] of Object.entries(x as Record<string, unknown>)) {
          if (SECRET_NAME.test(k) && !allowedPath(p ? `${p}.${k}` : k, o)) out.push(`line ${i + 1}: key-like field ${p ? `${p}.` : ''}${k}`);
          if (PICTURE_NAME.test(k)) out.push(`line ${i + 1}: picture field ${p ? `${p}.` : ''}${k}`);
          if (!o.includeReviewers && PERSON_NAME.test(k)) out.push(`line ${i + 1}: person field ${p ? `${p}.` : ''}${k}`);
          visit(y, p ? `${p}.${k}` : k);
        }
      }
    };
    visit(v, '');
  });
  return out;
}
