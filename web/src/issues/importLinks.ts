// Links of an issue (import format 2). Pure: no DOM. One place decides what a link may be, for the validator, the planner, the BCF export,
// the field page and the panels: `checkLinkUrl` at import, `safeHref` before any `<a>` is made.
// Allowed: https, http and mailto. Refused: every other scheme, a user name or password in the URL, and query parameters named like a secret.
// The problems are fixed phrases; they never carry the URL (a signed URL is a secret).

import type { FieldTopic, IssueLink, RawLink } from './fieldTypes';

export const LINK_LIMITS = { urlChars: 2000, labelChars: 200, perIssue: 50, kindChars: 40 } as const;

/** Query parameter names that mark a URL as carrying a secret (case-insensitive, whole name). */
export const SECRET_PARAMS: readonly string[] = ['token', 'access_token', 'key', 'apikey', 'sig', 'signature', 'password', 'auth', 'code'];
const SECRET = new Set(SECRET_PARAMS);

export const LINK_SCHEMES: readonly string[] = ['https:', 'http:', 'mailto:'];

export type LinkCheck = { ok: true; href: string; host: string } | { ok: false; problem: string };

/**
 * Parse and check a URL. `href` is the normalised form to store and to put in an anchor. The `mailto:` form is checked for the same
 * secret parameters (`?subject=` is fine).
 */
export function checkLinkUrl(raw: string): LinkCheck {
  const s = raw.trim();
  if (!s) return { ok: false, problem: 'the link is empty' };
  if (s.length > LINK_LIMITS.urlChars) return { ok: false, problem: `the link is longer than ${LINK_LIMITS.urlChars} characters` };
  if (/[\u0000-\u001f\u007f\s]/.test(s)) return { ok: false, problem: 'the link has a space or a control character' };
  let u: URL;
  try { u = new URL(s); } catch { return { ok: false, problem: 'the link is not a complete address (https://...)' }; }
  if (!LINK_SCHEMES.includes(u.protocol)) return { ok: false, problem: 'the link must start with https:, http: or mailto:' };
  if (u.protocol !== 'mailto:') {
    if (!u.hostname) return { ok: false, problem: 'the link has no host' };
    if (u.username || u.password) return { ok: false, problem: 'the link has a user name or password in it' };
  }
  let secret = false;
  u.searchParams.forEach((_v, k) => { if (SECRET.has(k.toLowerCase())) secret = true; });
  if (secret) return { ok: false, problem: 'the link has a secret in its query (a token, key or signature): link to the page, not to a signed download' };
  // a secret hidden in the fragment of a single page app
  if (u.hash.length > 1 && u.hash.includes('=')) {
    for (const part of u.hash.slice(1).split('&')) {
      const k = part.split('=')[0]!;
      if (part.includes('=') && SECRET.has(decodeURIComponentSafe(k).toLowerCase())) return { ok: false, problem: 'the link has a secret in its fragment (a token, key or signature): link to the page, not to a signed download' };
    }
  }
  return { ok: true, href: u.href, host: u.protocol === 'mailto:' ? 'mailto' : u.host };
}

function decodeURIComponentSafe(s: string): string {
  try { return decodeURIComponent(s); } catch { return s; }
}

/** The address for an `<a href>`, or null: parses again and checks the scheme, whatever came from storage. */
export function safeHref(url: string | undefined): string | null {
  if (typeof url !== 'string') return null;
  const c = checkLinkUrl(url);
  return c.ok ? c.href : null;
}

/** The default label of a URL: the host and the last part of its path (`docs.example.com/A-201.pdf`); a mailto gives the address. */
export function defaultLabel(href: string): string {
  try {
    const u = new URL(href);
    if (u.protocol === 'mailto:') return decodeURIComponentSafe(u.pathname).slice(0, LINK_LIMITS.labelChars);
    const last = u.pathname.split('/').filter(Boolean).pop();
    return `${u.host}${last ? `/${decodeURIComponentSafe(last)}` : ''}`.slice(0, LINK_LIMITS.labelChars);
  } catch { return ''; }
}

/**
 * `source.recordUrl`: `{externalId}` and `{<field>}` of any core field are replaced by the URL-encoded value. A placeholder with no
 * value, or that is not a core field, gives null (no record link for this issue).
 */
export function expandRecordUrl(template: string, fields: Readonly<Record<string, string | undefined>>): string | null {
  let missing = false;
  const out = template.replace(/\{([A-Za-z][A-Za-z0-9]*)\}/g, (_m, name: string) => {
    const v = fields[name];
    if (v === undefined || v === '') { missing = true; return ''; }
    return encodeURIComponent(v);
  });
  return missing ? null : out;
}

/** The names a record URL may use (a person is not one: a name must not go into an address). */
export const RECORD_FIELDS: readonly string[] = ['externalId', 'title', 'type', 'status', 'priority', 'description', 'due', 'level', 'tag', 'globalId', 'upstreamId', 'space', 'source', 'x', 'y', 'z', 'lat', 'lon', 'elevation', 'labels'];

/** A stored link, as a plain object with only the known keys, or null when it is not a usable link. */
export function cleanLink(v: unknown): IssueLink | null {
  if (!v || typeof v !== 'object' || Array.isArray(v)) return null;
  const o = v as Record<string, unknown>;
  const kind = typeof o['kind'] === 'string' && o['kind'].trim() ? o['kind'].trim().slice(0, LINK_LIMITS.kindChars) : 'other';
  const origin = o['origin'] === 'user' ? 'user' : 'import';
  const label = typeof o['label'] === 'string' && o['label'].trim() ? o['label'].trim().slice(0, LINK_LIMITS.labelChars) : undefined;
  if (typeof o['url'] === 'string') {
    const c = checkLinkUrl(o['url']);
    if (!c.ok) return null;
    return { url: c.href, ...(label ? { label } : {}), kind, origin };
  }
  const t = o['issue'];
  if (t && typeof t === 'object' && !Array.isArray(t)) {
    const s = (t as Record<string, unknown>)['source'], e = (t as Record<string, unknown>)['externalId'];
    if (typeof s === 'string' && s.trim() && typeof e === 'string' && e.trim()) return { issue: { source: s.trim().slice(0, 200), externalId: e.trim().slice(0, 200) }, ...(label ? { label } : {}), kind, origin };
  }
  return null;
}

/** A link of a file as a stored link; the problem is a fixed phrase. */
export function linkOfRaw(l: RawLink): { link: IssueLink } | { problem: string } {
  const kind = (l.kind ?? '').trim().slice(0, LINK_LIMITS.kindChars);
  const label = (l.label ?? '').trim().slice(0, LINK_LIMITS.labelChars);
  if (l.url !== undefined) {
    const c = checkLinkUrl(l.url);
    if (!c.ok) return { problem: c.problem };
    return { link: { url: c.href, ...(label ? { label } : {}), kind: kind || 'other', origin: 'import' } };
  }
  if (l.issue) {
    const source = l.issue.source.trim(), externalId = l.issue.externalId.trim();
    if (!source || !externalId) return { problem: 'an issue link needs a source and an externalId' };
    return { link: { issue: { source, externalId }, ...(label ? { label } : {}), kind: kind || 'related', origin: 'import' } };
  }
  return { problem: 'a link needs a url or an issue' };
}

/** Two links are the same when they point at the same place. */
export const sameTarget = (a: IssueLink, b: IssueLink): boolean =>
  a.url !== undefined ? a.url === b.url : !!b.issue && a.issue!.source.trim().toLowerCase() === b.issue.source.trim().toLowerCase() && a.issue!.externalId.trim().toLowerCase() === b.issue.externalId.trim().toLowerCase();

/** The links a BCF topic gets from its `ReferenceLink`s: those that pass the checks and are not links of the side file yet, kind `other`. */
export function linksFromReferences(refs: readonly string[], have: readonly IssueLink[] | undefined): IssueLink[] {
  const out: IssueLink[] = [...(have ?? [])];
  const added: IssueLink[] = [];
  for (const r of refs) {
    const c = checkLinkUrl(r);
    if (!c.ok) continue;
    const l: IssueLink = { url: c.href, kind: 'other', origin: 'import' };
    if (out.some((x) => sameTarget(x, l)) || added.some((x) => sameTarget(x, l))) continue;
    added.push(l);
  }
  return added.length ? [...out, ...added].slice(0, LINK_LIMITS.perIssue) : out;
}

/** What a BCF export writes for the links of an issue: `ReferenceLink` texts for every url link, and `DocumentReference`s (external, the label as description) for `document` links. */
export function bcfLinksOf(links: readonly IssueLink[] | undefined): { references: string[]; documents: Array<{ url: string; label?: string }> } {
  const references: string[] = [];
  const documents: Array<{ url: string; label?: string }> = [];
  for (const l of links ?? []) {
    const href = safeHref(l.url);
    if (!href) continue;
    if (!references.includes(href)) references.push(href);
    if (l.kind === 'document' && !documents.some((d) => d.url === href)) documents.push({ url: href, ...(l.label ? { label: l.label } : {}) });
  }
  return { references, documents };
}

/** The issue an issue link points at, by its dedupe key (source and externalId, trimmed and case-folded), or undefined: not imported yet. */
export function resolveIssueLink(l: IssueLink, topics: readonly FieldTopic[]): FieldTopic | undefined {
  if (!l.issue) return undefined;
  const s = l.issue.source.trim().toLowerCase(), e = l.issue.externalId.trim().toLowerCase();
  return topics.find((t) => t.field?.externalId !== undefined && t.field.source?.trim().toLowerCase() === s && t.field.externalId.trim().toLowerCase() === e);
}

/** The label of a link: its own, else the host and last path part of a URL, else the target's `#n title` (or its id while it is not imported). */
export function labelOfLink(l: IssueLink, target?: FieldTopic): string {
  if (l.label) return l.label;
  if (l.url) return defaultLabel(l.url) || 'link';
  if (target) return `${target.pinNumber !== undefined ? `#${target.pinNumber} ` : ''}${target.title}`.slice(0, LINK_LIMITS.labelChars);
  return l.issue ? `${l.issue.source}:${l.issue.externalId}`.slice(0, LINK_LIMITS.labelChars) : 'link';
}

/** The host of the `record` link of an issue (the hover card names it; the link itself is in the Properties panel), or null. */
export function recordHost(links: readonly IssueLink[] | undefined): string | null {
  for (const l of links ?? []) {
    if (l.kind !== 'record') continue;
    const h = safeHref(l.url);
    if (h) { try { return new URL(h).host || null; } catch { /* next */ } }
  }
  return null;
}
