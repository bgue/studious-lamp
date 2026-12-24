// The script that sends updates from an issue page to one address. It is in a page only when `xray responses add` put it there, with that address in the
// security policy of the page: without it a page has no way to send. It reads the marks the page already keeps (the update card, or the field marks of a
// GPS page) and sends on a press, never by itself; what is waiting goes again while the page is open. The words go first, then the pictures one by one.
// Privacy: no name and no position; the selfie goes to the address only, never into a file of the page, and is deleted here when it has arrived. The
// token is in the message and nowhere else. Built by tools/build-field-runtime.mjs to page.gen.ts.

import { el } from '../field/dom';
import { newGuid } from '../field/marks';
import { reencode, thumb } from '../field/photo';
import { getPhoto, getText, putPhoto, putText } from '../field/store';
import '../field/xo';
import type { UpdateEntry } from '../issues/updates';
import { keyOf } from '../issues/updateWords';
import { sha256HexSync } from '../ledger/sha256';
import { LIMITS, PICTURE_FORMAT, RESPONSE_FORMAT, STATEMENT } from './format';
import type { PageConfig, PictureRef, Reply, Response, SentUpdate } from './format';

/** An update card page (overheadUpdates.ts). */
interface UpdateCard { marks(): UpdateEntry[]; shown(): string | null; on(f: () => void): void; file(): void }
declare global { interface Window { XO_UPD?: UpdateCard; XR_CONFIG?: PageConfig } }

interface Picture { ref: PictureRef; selfie: boolean; done: boolean }
interface Waiting { body: Response; pictures: Picture[]; words: boolean; mark: number }
interface State { v: 1; /** When it was written: the newer of the two copies is used. */ t?: number; /** What went out (or waits) of each issue. */ out: Record<string, string>; waiting: Waiting[]; own: Record<string, Array<{ id: string; taken: string }>>; refused?: true; received?: string }

const cfg = window.XR_CONFIG;
const card = window.XO_UPD, field = window.XF_MARKS;
if (cfg && (card || field)) void Promise.race([getText(cfg.release, 'state').catch(() => null), new Promise<null>((r) => { setTimeout(() => r(null), 2000); })]).then((second) => start(cfg, second));

function start(c: PageConfig, second: string | null): void {
  const KEY = `xr:${c.release}`;
  const host = new URL(c.to).host;
  const css = el('style');
  css.textContent = `#xr-pill{position:fixed;${field ? 'top:calc(66px + env(safe-area-inset-top,0px));left:50%;transform:translateX(-50%)' : 'right:12px;bottom:calc(12px + env(safe-area-inset-bottom,0px))'};z-index:60;max-width:92vw;font:600 14px/1.3 system-ui,sans-serif;color:#fff;background:#7a4a00;border:1px solid #fff;border-radius:18px;padding:8px 14px;min-height:36px;cursor:pointer}
#xr-dlg{position:fixed;inset:0;z-index:70;background:rgba(0,0,0,.45);display:grid;place-items:center;padding:12px}
/* one way to report: the file is behind Save file in the dialog */
#xu-save,#xu-psave{display:none!important}
#xr-dlg[hidden],#xr-pill[hidden],#xr-dlg [hidden]{display:none!important}
#xr-box{box-sizing:border-box;width:min(420px,100%);max-height:100%;overflow:auto;background:#fff;color:#10151c;border-radius:12px;padding:16px;font:16px/1.4 system-ui,sans-serif}
#xr-box h2{margin:0 0 8px;font-size:19px}#xr-box p{margin:0 0 10px;overflow-wrap:anywhere}
#xr-box .xr-small{font-size:14px;color:#46505c}
#xr-box input[type=text]{display:block;box-sizing:border-box;width:100%;font:inherit;color:inherit;background:#fff;border:1px solid #6b7682;border-radius:8px;padding:8px 10px;min-height:44px;margin:4px 0 12px}
#xr-box button,.xr-file{display:inline-flex;align-items:center;justify-content:center;font:inherit;color:#10151c;background:#fff;border:1px solid #6b7682;border-radius:8px;padding:8px 14px;min-height:44px;cursor:pointer}
#xr-box button.xr-go{background:#1558b0;border-color:#1558b0;color:#fff;font-weight:600}
#xr-box button:disabled{opacity:.5}
.xr-file,#xr-box button{box-sizing:border-box}
.xr-file{position:relative;overflow:hidden}.xr-file input{position:absolute;inset:0;opacity:0;font-size:40px;cursor:pointer}
.xr-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 10px}
.xr-row img,.xr-ph img{width:56px;height:56px;object-fit:cover;border-radius:6px}
.xr-ph{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:0 0 6px}`;
  document.head.append(css);

  // ---- what is kept on this phone
  let kept = true;
  const read = (text: string | null): State | null => {
    try {
      const s = JSON.parse(text ?? 'null') as State | null;
      if (s && s.v === 1 && Array.isArray(s.waiting) && s.out && s.own) return s;
    } catch { /* not readable */ }
    return null;
  };
  // two copies, as the marks have (src/issues/overheadKeep.ts): localStorage alone can be empty or old
  let one: State | null = null;
  try { one = read(localStorage.getItem(KEY)); } catch { /* storage refused */ }
  const two = read(second);
  const st: State = (two && (two.t ?? 0) > (one?.t ?? -1) ? two : one) ?? { v: 1, out: {}, waiting: [], own: {} };
  // asked again each time the page is opened: the wrong server can answer for a while
  delete st.refused;
  const save = (): void => {
    st.t = Math.max(Date.now(), (st.t ?? 0) + 1);
    const text = JSON.stringify(st);
    try { localStorage.setItem(KEY, text); kept = true; } catch { kept = false; }
    void putText(c.release, 'state', text).then((ok) => { if (ok && !kept) { kept = true; paint(); } });
  };

  // ---- the updates of the page, whichever way it keeps them
  interface Now { e: UpdateEntry; photos: Array<{ id: string; taken: string }> }
  const issues = ((): Array<{ guid: string; n: number; source?: string; externalId?: string }> => {
    try { return (JSON.parse(document.getElementById('xray-issues')!.textContent!) as { issues: Array<{ guid: string; n: number; source?: string; externalId?: string }> }).issues; } catch { return []; }
  })();
  const byGuid = new Map(issues.map((i) => [i.guid.toLowerCase(), i]));
  let unmarked = 0;
  const now = (): Now[] => {
    unmarked = 0;
    if (card) return card.marks().map((e) => ({ e, photos: st.own[e.key] ?? [] }));
    const out: Now[] = [];
    for (const m of field!.list()) {
      const i = byGuid.get(m.guid.toLowerCase());
      if (!i) continue;
      if (!m.status) { unmarked++; continue; }
      const id = { ...(i.source ? { source: i.source } : {}), ...(i.externalId ? { externalId: i.externalId } : {}), guid: i.guid };
      out.push({ e: { key: keyOf(id), ...id, n: i.n, status: m.status, ...(m.status === 'constrained' ? { reason: m.reason ?? 'other' } : {}), ...(m.note ? { note: m.note.slice(0, 500) } : {}), at: m.at }, photos: m.photos });
    }
    return out;
  };
  const sig = (x: Now): string => [x.e.status, x.e.reason ?? '', x.e.note ?? '', x.e.at, ...x.photos.map((p) => p.id)].join('|');
  const fresh = (): Now[] => now().filter((x) => st.out[x.e.key] !== sig(x));
  const picture = (id: string): Promise<ArrayBuffer | null> => (field ? field.photo(id) : getPhoto(c.release, id));

  // ---- sending
  const post = async (body: unknown, seconds: number): Promise<Reply> => {
    const stop = new AbortController();
    const t = setTimeout(() => stop.abort(), seconds * 1000);
    try {
      const r = await fetch(c.to, { method: 'POST', headers: { 'Content-Type': 'text/plain;charset=UTF-8' }, body: JSON.stringify({ ...(body as object), token: c.token }), credentials: 'omit', referrerPolicy: 'no-referrer', cache: 'no-store', redirect: 'error', signal: stop.signal });
      const a = await r.json() as Reply;
      if (a && (a.ok === true || (a.ok === false && typeof a.code === 'string'))) return a;
    } catch { /* no signal, no server, no answer in time, or not our server */ } finally { clearTimeout(t); }
    return { ok: false, code: 'later', message: '' };
  };
  let busy = false, tries = 0, timer: ReturnType<typeof setTimeout> | undefined, said = '';
  const base64 = (b: ArrayBuffer): string => { const u = new Uint8Array(b); let s = ''; for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode(...Array.from(u.subarray(i, i + 0x8000))); return btoa(s); };
  const small = (id: string): string => `sent-${id}`;
  async function flush(): Promise<void> {
    if (busy || st.refused) return;
    busy = true; clearTimeout(timer); paint();
    let again = false;
    while (st.waiting.length && !again && !st.refused) {
      const w = st.waiting[0]!;
      const answer = async (a: Reply): Promise<boolean> => {
        if (a.ok) { st.received = a.received; tries = 0; return true; }
        if (a.code === 'refused') st.refused = true;
        else if (a.code === 'later') again = true;
        else {
          // the office does not take it: it is not waiting any more, and it is shown as not sent
          said = `Not taken: ${a.message}`;
          for (const u of w.body.updates) delete st.out[u.key];
          st.waiting.shift();
          await drop(w);
        }
        save(); paint();
        return false;
      };
      if (!w.words) {
        const a = await post(w.body, 10);
        if (!(await answer(a))) continue;
        // a photo that went with an earlier update of the issue is there already
        if (a.ok) for (const p of w.pictures) if (!a.missing.includes(p.ref.id.toLowerCase())) p.done = true;
        w.words = true; save(); paint();
      }
      let fine = true;
      for (const p of w.pictures) {
        if (p.done) continue;
        const b = await getPhoto(c.release, small(p.ref.id));
        // a phone can throw pictures away: the words are there, the office sees that one is missing
        if (b?.byteLength) {
          const a = await post({ format: PICTURE_FORMAT, response: w.body.id, picture: p.ref.id, data: base64(b) }, 40);
          // a picture that is not taken does not hold up the rest
          if (!(a.ok === false && a.code === 'invalid') && !(await answer(a))) { fine = false; break; }
        }
        p.done = true; save(); paint();
      }
      if (!fine) continue;
      st.waiting.shift();
      await drop(w);
      if (field && w.mark) field.sent(w.mark);
      said = '';
      save(); paint();
    }
    busy = false;
    if (again) { tries++; timer = setTimeout(() => { void flush(); }, Math.min(300, 10 * 2 ** Math.min(5, tries)) * 1000); }
    paint();
  }
  /** The small copies (and the selfie) are of no more use here. */
  async function drop(w: Waiting): Promise<void> { for (const p of w.pictures) await putPhoto(c.release, small(p.ref.id), new ArrayBuffer(0)); }

  async function copyOf(b: ArrayBuffer | Blob, side: number): Promise<ArrayBuffer> {
    const src = b instanceof Blob ? b : new Blob([b], { type: 'image/jpeg' });
    for (const [s, q] of [[side, 0.8], [side, 0.6], [Math.round(side * 0.7), 0.6], [Math.round(side * 0.5), 0.5]] as const) { const r = await reencode(src, s, q); if (r.bytes.byteLength <= LIMITS.pictureBytes) return r.bytes; }
    throw new Error('This picture is too large to send.');
  }
  async function keep(b: ArrayBuffer | Blob, side: number, taken: string, id: string): Promise<PictureRef> {
    const bytes = await copyOf(b, side);
    await putPhoto(c.release, small(id), bytes);
    return { id, taken, sha256: sha256HexSync(new Uint8Array(bytes)), bytes: bytes.byteLength };
  }

  async function send(): Promise<void> {
    const list = fresh();
    const who = initials.value.trim();
    if (!list.length) { if (st.waiting.length) void flush(); return; }
    if (c.signoff !== 'none' && !who) { said = 'Type your initials first.'; paint(); initials.focus(); return; }
    go.disabled = true; said = 'Getting the pictures ready…'; paint();
    try {
      const pictures: Picture[] = [], updates: SentUpdate[] = [];
      // an issue with only a note does not go: then the page goes on counting its changes as not sent
      const mark = field && !unmarked ? field.mark() : 0;
      for (const x of list) {
        const refs: PictureRef[] = [];
        for (const p of x.photos.slice(-LIMITS.photos)) { const b = await picture(p.id); if (b?.byteLength) { const ref = await keep(b, LIMITS.evidenceSide, p.taken, p.id); refs.push(ref); pictures.push({ ref, selfie: false, done: false }); } }
        updates.push({ ...x.e, ...(refs.length ? { photos: refs } : {}) });
      }
      const face = selfie ? await keep(selfie, LIMITS.selfieSide, new Date().toISOString(), newGuid()) : null;
      if (face) pictures.push({ ref: face, selfie: true, done: false });
      const body: Response = { format: RESPONSE_FORMAT, id: newGuid(), release: c.release, sent: new Date().toISOString(), updates, ...(c.signoff === 'none' ? {} : { signoff: { initials: who, statement: STATEMENT, ...(face ? { selfie: face } : {}) } }) };
      for (const x of list) st.out[x.e.key] = sig(x);
      st.waiting.push({ body, pictures, words: false, mark });
      save();
      // asked for every time: phones are shared
      initials.value = ''; selfie = null; faceImg.replaceChildren(); said = '';
    } catch (e) { said = e instanceof Error ? e.message : 'It could not be sent.'; go.disabled = false; paint(); return; }
    paint();
    await flush();
  }

  // ---- the dialog
  let selfie: Blob | null = null;
  const sum = el('p', { id: 'xr-sum' }), more = el('p', { cls: 'xr-small' }), msg = el('p', { id: 'xr-msg', attrs: { role: 'status', 'aria-live': 'polite' } });
  const initials = el('input', { id: 'xr-initials', attrs: { type: 'text', maxlength: String(LIMITS.initials), autocomplete: 'off', autocapitalize: 'characters' } });
  const sign = el('label', {}, [`${STATEMENT}. Your initials:`, initials]);
  const face = el('input', { id: 'xr-selfie', attrs: { type: 'file', accept: 'image/*', capture: 'user', 'aria-label': 'Take a selfie' } });
  const faceBtn = el('span', { cls: 'xr-file' }, ['Take a selfie', face]), faceImg = el('span');
  const faceBox = el('div', {}, [el('p', { cls: 'xr-small', text: `A selfie can go with it. Only the office receives it, and deletes it after ${c.selfieDays} days.` }), el('div', { cls: 'xr-row' }, [faceBtn, faceImg])]);
  const go = el('button', { id: 'xr-go', cls: 'xr-go', attrs: { type: 'button' } }), fileBtn = el('button', { id: 'xr-file', text: 'Save file', attrs: { type: 'button' } }), shut = el('button', { id: 'xr-close', text: 'Close', attrs: { type: 'button' } });
  const box = el('section', { id: 'xr-box', attrs: { role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Send updates' } }, [el('h2', { text: 'Send updates' }), sum, more, sign, faceBox, msg, el('div', { cls: 'xr-row' }, [go, fileBtn, shut])]);
  const dlg = el('div', { id: 'xr-dlg', attrs: { hidden: '' } }, [box]);
  const pill = el('button', { id: 'xr-pill', attrs: { type: 'button', hidden: '' } });
  document.body.append(dlg, pill);
  const n = (k: number, w: string): string => `${k} ${w}${k === 1 ? '' : 's'}`;
  const clock = (iso: string): string => { const d = new Date(iso); return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`; };

  function paint(): void {
    const f = fresh(), photos = f.reduce((a, x) => a + Math.min(LIMITS.photos, x.photos.length), 0);
    const waiting = st.waiting.reduce((a, w) => a + (w.words ? 0 : w.body.updates.length), 0);
    const left = st.waiting.reduce((a, w) => a + w.pictures.filter((p) => !p.done).length, 0);
    const stateText = st.refused ? 'This page can no longer send. Save the file and send it to the office.'
      : waiting ? `${busy ? 'Sending…' : 'Kept on this phone.'} ${n(waiting, 'update')} waiting.`
        : left ? `Sent. ${n(left, 'photo')} still to go.` : '';
    sum.textContent = f.length ? `${n(f.length, 'update')}${photos ? ` and ${n(photos, 'photo')}` : ''} to send to ${host}.` : st.waiting.length ? 'Everything is on its way.' : now().length ? 'Everything is sent.' : 'Nothing to send yet: mark an issue first.';
    more.textContent = [unmarked ? `${n(unmarked, 'issue')} with only a note or photo: mark ${unmarked === 1 ? 'it' : 'them'} to send ${unmarked === 1 ? 'it' : 'them'}.` : '', kept ? '' : 'This browser does not keep the updates: send or save before you close the page.'].filter(Boolean).join(' ');
    more.hidden = !more.textContent;
    sign.hidden = !f.length || !!st.refused || c.signoff === 'none';
    faceBox.hidden = !f.length || !!st.refused || c.signoff !== 'initials+selfie';
    go.hidden = !!st.refused || (!f.length && !st.waiting.length);
    go.disabled = busy;
    go.textContent = f.length ? (c.signoff === 'initials+selfie' && !selfie ? 'Send without a selfie' : 'Send') : 'Try again now';
    msg.textContent = said || stateText || (st.received && !f.length ? `Received ${clock(st.received)}.` : '');
    pill.hidden = !(st.refused ? f.length || st.waiting.length : waiting || left);
    pill.textContent = st.refused ? 'Not sent: save the file' : waiting ? `${n(waiting, 'update')} waiting` : `${n(left, 'photo')} still to go`;
    for (const b of Array.from(document.querySelectorAll<HTMLButtonElement>('.xr-open'))) { b.textContent = f.length ? `Send (${f.length})` : 'Send'; b.disabled = !f.length && !st.waiting.length; }
    photosOfCard();
  }
  const show = (): void => { said = ''; paint(); dlg.hidden = false; shut.focus(); };
  const hide = (): void => { dlg.hidden = true; };
  go.addEventListener('click', () => { if (fresh().length) void send(); else void flush(); });
  shut.addEventListener('click', hide);
  fileBtn.addEventListener('click', () => { hide(); if (card) card.file(); else field!.file(); });
  pill.addEventListener('click', show);
  initials.addEventListener('input', () => { if (said) { said = ''; paint(); } });
  initials.addEventListener('keydown', (e) => { e.stopPropagation(); if (e.key === 'Enter') void send(); });
  face.addEventListener('change', () => {
    const f = face.files?.[0] ?? null;
    face.value = '';
    if (!f) return;
    selfie = f; paint();
    void f.arrayBuffer().then((b) => thumb(b)).then((u) => { faceImg.replaceChildren(el('img', { attrs: { src: u, alt: 'Your selfie' } })); }).catch(() => { selfie = null; said = 'This picture could not be read.'; paint(); });
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !dlg.hidden) { e.stopPropagation(); hide(); } }, true);

  // ---- where Send is: in the update card and its bar, or behind the Send button of a GPS page
  const opener = (): HTMLButtonElement => { const b = el('button', { cls: 'xr-open', text: 'Send', attrs: { type: 'button' } }); b.addEventListener('click', show); return b; };
  const thumbs = new Map<string, string>();
  let drawn = '';
  /** Pictures on the update card (a GPS page with field marks has its own). */
  function photosOfCard(): void {
    const sec = card ? document.getElementById('xu-sec') : null, key = card?.shown() ?? null;
    if (!sec || !key) return;
    let ph = sec.querySelector<HTMLElement>('.xr-ph');
    if (!ph) {
      drawn = '';
      const add = el('input', { attrs: { type: 'file', accept: 'image/*', capture: 'environment', 'aria-label': 'Add photo' } });
      ph = el('div', { cls: 'xr-ph' }, [el('span', { cls: 'xr-file' }, ['Add photo', add])]);
      add.addEventListener('change', () => {
        const f = add.files?.[0], k = card!.shown();
        add.value = '';
        if (!f || !k) return;
        void (async () => {
          const id = newGuid();
          await putPhoto(c.release, id, (await reencode(f, LIMITS.evidenceSide, 0.8)).bytes);
          st.own[k] = [...(st.own[k] ?? []), { id, taken: new Date().toISOString() }].slice(-LIMITS.photos);
          save(); paint();
        })().catch(() => { said = 'This picture could not be added.'; show(); });
      });
      document.getElementById('xu-psave')?.before(ph, opener());
    }
    const list = st.own[key] ?? [], want = `${key}|${list.map((p) => p.id).join()}`;
    if (want === drawn) return;
    drawn = want;
    for (const i of Array.from(ph.querySelectorAll('img'))) i.remove();
    for (const p of list) {
      const img = el('img', { attrs: { alt: 'Photo of this issue' } });
      ph.append(img);
      void (async () => { let u = thumbs.get(p.id); if (!u) { const b = await getPhoto(c.release, p.id); if (b?.byteLength) { u = await thumb(b); thumbs.set(p.id, u); } } if (u) img.src = u; else img.remove(); })().catch(() => img.remove());
    }
  }
  if (card) { document.getElementById('xu-save')?.before(opener()); card.on(paint); } else { field!.send = show; field!.on(paint); }

  window.addEventListener('online', () => { void flush(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) void flush(); });
  paint();
  // what somebody sent before and did not get through goes now; nothing else is sent by opening the page
  if (st.waiting.length) void flush();
}
