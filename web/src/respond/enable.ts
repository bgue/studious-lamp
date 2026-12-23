// Gives an exported issue page an address to send its updates to: the address in its security policy (that one, and nothing else), the script that sends
// (page.gen.ts) and the token of its release. A page that did not go through here cannot send. Works on any page with the update card (`updates`) or the
// marks of a GPS page, from the viewer or the command line. Pure: text in, text out.

import { safeJson } from '../issues/overheadPayload';
import type { PageConfig } from './format';
import { RESPOND_JS } from './page.gen';

export class RespondError extends Error {}

export interface PageIssue { key: string; guid: string; n: number; title: string; status: string }
export interface PageFacts { title: string; made: string; model: string; issues: PageIssue[] }

const CLOSED_POLICY = "connect-src 'none'";
const POLICY = /<meta http-equiv="Content-Security-Policy" content="([^"]*)">/;

/** What a page says about itself: its title, when it was made, its model and its issues. Throws RespondError when it cannot send. */
export function pageFacts(html: string): PageFacts {
  const m = /<script\b[^>]*\bid="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(html);
  if (!m) throw new RespondError('it is not an issue page of X-ray');
  let d: { page?: Record<string, unknown>; model?: Record<string, unknown>; made?: unknown; issues?: Array<Record<string, unknown>> };
  try { d = JSON.parse(m[1]!) as typeof d; } catch { throw new RespondError('its data cannot be read'); }
  const card = /<script type="application\/json" id="xo-upd-data">/.test(html), marks = /<script type="application\/json" id="xo-geo">[^<]*"mk":1/.test(html);
  if (!card && !marks) throw new RespondError('it has no buttons to mark an issue; make it with updates=true, or as a GPS page with marks');
  if (/<script id="xr-send">/.test(html)) throw new RespondError('it can send already');
  const policy = POLICY.exec(html)?.[1];
  if (!policy || policy.split(CLOSED_POLICY).length !== 2) throw new RespondError('its security policy is not the one X-ray writes');
  const text = (v: unknown): string => (typeof v === 'string' ? v : '');
  const issues = (d.issues ?? []).map((i) => ({ key: text(i['key']), guid: text(i['guid']), n: Number(i['n']) || 0, title: text(i['title']), status: text(i['status']) })).filter((i) => i.key && i.guid);
  if (!issues.length) throw new RespondError('it has no issues');
  return { title: text(d.page?.['title']), made: text(d.made), model: text(d.model?.['name']), issues };
}

/** The address updates go to: https, or http on this computer only. The path of the release is added to it. */
export function sendAddress(base: string, release: string): string {
  let u: URL;
  try { u = new URL(base); } catch { throw new RespondError(`"${base}" is not a web address`); }
  const local = /^(localhost|127\.0\.0\.1|\[::1\])$/.test(u.hostname);
  if (u.protocol !== 'https:' && !(u.protocol === 'http:' && local)) throw new RespondError('the address must start with https:// (http:// only for localhost)');
  if (u.username || u.password || u.search || u.hash) throw new RespondError('the address must have no user, password, ? or #');
  // these would end the address inside the security policy
  if (/[;,'"\s]/.test(u.pathname)) throw new RespondError('the address must have no ; , or quote in it');
  return `${u.origin}${u.pathname.replace(/\/+$/, '')}/r/${release}`;
}

export function enablePage(html: string, c: PageConfig): string {
  pageFacts(html);
  const at = html.lastIndexOf('</body>');
  if (at < 0) throw new RespondError('it has no end');
  // functions, so that nothing in the text is read as a replacement pattern
  const script = `<script id="xr-send">window.XR_CONFIG=${safeJson(c)};${RESPOND_JS}</script>`;
  return (html.slice(0, at) + script + html.slice(at)).replace(POLICY, (tag) => tag.replace(CLOSED_POLICY, () => `connect-src ${c.to}`));
}
