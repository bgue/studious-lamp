// Checks what arrives at the endpoint. It is untrusted: the levels are closed, sizes are limited, an issue must be on the page of the release, and a
// picture must be one that was announced and really a JPEG. A problem names the place, never the value. Pure; tested in tests/respond.test.ts.

import { UPDATES_FORMAT, parseUpdates } from '../issues/updates';
import type { UpdateEntry } from '../issues/updates';
import { sha256HexSync } from '../ledger/sha256';
import { LIMITS, PICTURE_FORMAT, RESPONSE_FORMAT, STATEMENT, UUID_RE } from './format';
import type { PictureRef, Response, SentUpdate, SignoffMode } from './format';

const isObj = (v: unknown): v is Record<string, unknown> => v !== null && typeof v === 'object' && !Array.isArray(v);
export class Invalid extends Error {}
const no = (why: string): never => { throw new Invalid(why); };

/** The message as an object and its token; null when it is not even that. */
export function openMessage(text: string): { message: Record<string, unknown>; token: string } | null {
  let v: unknown;
  try { v = JSON.parse(text); } catch { return null; }
  if (!isObj(v) || typeof v['token'] !== 'string') return null;
  const { token, ...message } = v;
  return { message, token: token as string };
}

const closed = (o: Record<string, unknown>, keys: readonly string[], what: string): void => { for (const k of Object.keys(o)) if (!keys.includes(k)) no(`${what} has a field that is not known`); };
const TIME = /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,3})?Z$/;
const time = (v: unknown, what: string): string => (typeof v === 'string' && TIME.test(v) && Number.isFinite(Date.parse(v)) ? v : no(`${what} has no proper time`));

function pictureRef(v: unknown, what: string, seen: Set<string>): PictureRef {
  if (!isObj(v)) return no(`${what} has a picture that cannot be read`);
  closed(v, ['id', 'taken', 'sha256', 'bytes'], `a picture of ${what}`);
  const { id, sha256, bytes } = v;
  if (typeof id !== 'string' || !UUID_RE.test(id) || seen.has(id.toLowerCase())) return no(`a picture of ${what} has no proper id`);
  if (typeof sha256 !== 'string' || !/^[0-9a-f]{64}$/.test(sha256)) return no(`a picture of ${what} has no proper hash`);
  if (!Number.isInteger(bytes) || (bytes as number) < 1 || (bytes as number) > LIMITS.pictureBytes) return no(`a picture of ${what} is larger than ${LIMITS.pictureBytes / 1024} KB`);
  seen.add(id.toLowerCase());
  return { id: id.toLowerCase(), taken: time(v['taken'], `a picture of ${what}`), sha256, bytes: bytes as number };
}

/** A checked response. `keys`: the issues on the page of the release. Throws Invalid. */
export function readResponse(m: Record<string, unknown>, o: { release: string; signoff: SignoffMode; keys: ReadonlySet<string> }): Response {
  if (m['format'] !== RESPONSE_FORMAT) no(`the format is not ${RESPONSE_FORMAT}`);
  closed(m, ['format', 'id', 'release', 'sent', 'updates', 'signoff'], 'the message');
  if (typeof m['id'] !== 'string' || !UUID_RE.test(m['id'])) no('the message has no proper id');
  if (m['release'] !== o.release) no('the message is for another page');
  const sent = time(m['sent'], 'the message');
  const list = m['updates'];
  if (!Array.isArray(list) || !list.length) return no('there are no updates in it');
  if (list.length > LIMITS.updates) no(`more than ${LIMITS.updates} updates in one send`);
  const seen = new Set<string>();
  const photos: Array<PictureRef[] | undefined> = [];
  const plain = list.map((u: unknown, i) => {
    if (!isObj(u)) return no(`update ${i + 1} cannot be read`);
    const { photos: ph, ...rest } = u;
    if (ph !== undefined && (!Array.isArray(ph) || ph.length > LIMITS.photos)) no(`update ${i + 1} has more than ${LIMITS.photos} pictures`);
    photos.push(ph === undefined ? undefined : (ph as unknown[]).map((x) => pictureRef(x, `update ${i + 1}`, seen)));
    return rest;
  });
  // the same rules as the updates file a page saves
  const r = parseUpdates(JSON.stringify({ format: UPDATES_FORMAT, page: { title: '', made: sent, model: '', viewer: null }, made: sent, updates: plain }));
  if (!r.ok) return no(`${r.problems[0]!.pointer.replace(/^\/updates\/(\d+)\/?/, (_, i: string) => `update ${Number(i) + 1} `)}: ${r.problems[0]!.problem}`);
  const updates = r.doc.updates.map((u: UpdateEntry, i): SentUpdate => { if (!o.keys.has(u.key)) no(`update ${i + 1} is for an issue that is not on this page`); return { ...u, ...(photos[i]?.length ? { photos: photos[i]! } : {}) }; });
  const s = m['signoff'];
  let signoff: Response['signoff'];
  if (o.signoff === 'none') { if (s !== undefined) no('this page asks for no signature'); } else {
    if (!isObj(s)) return no('the initials are missing');
    closed(s, ['initials', 'statement', 'selfie'], 'the signature');
    const initials = typeof s['initials'] === 'string' ? s['initials'].trim() : '';
    // eslint-disable-next-line no-control-regex
    if (!initials || initials.length > LIMITS.initials || /[\u0000-\u001f\u007f]/.test(initials)) no('the initials are missing');
    if (s['statement'] !== STATEMENT) no('the signature is for another sentence');
    if (s['selfie'] !== undefined && o.signoff !== 'initials+selfie') no('this page asks for no selfie');
    signoff = { initials, statement: STATEMENT, ...(s['selfie'] !== undefined ? { selfie: pictureRef(s['selfie'], 'the signature', seen) } : {}) };
  }
  return { format: RESPONSE_FORMAT, id: (m['id'] as string).toLowerCase(), release: o.release, sent, updates, ...(signoff ? { signoff } : {}) };
}

/** Every picture a response announces. */
export const picturesOf = (r: Response): Array<{ ref: PictureRef; selfie: boolean }> =>
  [...r.updates.flatMap((u) => (u.photos ?? []).map((ref) => ({ ref, selfie: false }))), ...(r.signoff?.selfie ? [{ ref: r.signoff.selfie, selfie: true }] : [])];

/** Which picture a message carries. Throws Invalid. */
export function readPicture(m: Record<string, unknown>): { response: string; picture: string; bytes: Uint8Array } {
  if (m['format'] !== PICTURE_FORMAT) no(`the format is not ${PICTURE_FORMAT}`);
  closed(m, ['format', 'response', 'picture', 'data'], 'the message');
  const { response, picture, data } = m;
  if (typeof response !== 'string' || !UUID_RE.test(response) || typeof picture !== 'string' || !UUID_RE.test(picture)) return no('the message has no proper id');
  if (typeof data !== 'string' || !/^[A-Za-z0-9+/]+={0,2}$/.test(data) || data.length > Math.ceil(LIMITS.pictureBytes / 3) * 4 + 4) return no('the picture cannot be read or is too large');
  let bin: string;
  try { bin = atob(data); } catch { return no('the picture cannot be read'); }
  return { response: response.toLowerCase(), picture: picture.toLowerCase(), bytes: Uint8Array.from(bin, (c) => c.charCodeAt(0)) };
}

/** Only the picture that was announced, and only a JPEG. Throws Invalid. */
export function checkPicture(bytes: Uint8Array, ref: PictureRef): void {
  if (bytes.length !== ref.bytes || sha256HexSync(bytes) !== ref.sha256) no('it is not the picture that was announced');
  if (!(bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff && bytes[bytes.length - 2] === 0xff && bytes[bytes.length - 1] === 0xd9)) no('it is not a JPEG picture');
}
