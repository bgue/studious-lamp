// The marks on the page: four big buttons, a note, a photo, "7 of 20 done", the To do / All filter, and Send. State in marks.ts, storage in store.ts,
// the file in send.ts. Everything the person types goes in with textContent / value; nothing leaves the page until Send hands over a file.

import { $, button, el } from './dom';
import { REASONS, isReason } from '../issues/updateWords';
import type { Reason } from '../issues/updateWords';
import { MARKS, addEvent, counts, mergeStores, doneText, lastMark, markOf, markText, marksAsText, newGuid, noteOf, offerSend, photosOf, sendSummary, unsentText } from './marks';
import type { MarkKind, Store } from './marks';
import { reencode, thumb } from './photo';
import { dayOf } from './text';
import { buildReturn, canShareFile, downloadFile, shareFile } from './send';
import { INSIDE_TEXT, insideApp } from './inside';
import { getPhoto, loadStore, putPhoto, saveStore, secondStore } from './store';
import type { Shell } from './shell';
import type { XoApi } from './xo';

export function mountMarks(xo: XoApi, shell: Shell): void {
  const page = xo.page;
  let store: Store = loadStore(page.id);
  let todoOnly = false;
  const bytes = new Map<string, Uint8Array>();
  const thumbs = new Map<string, string>();
  const info = { id: page.id, exported: page.ex, title: page.title || document.title, pins: xo.pins.map((p) => ({ g: p.g ?? '', t: p.t, s: p.s ?? '' })) };
  const pinOf = (n: number | null) => (n === null ? undefined : xo.pins.find((p) => p.n === n));

  // ---- the block in the sheet / panel
  const btns = MARKS.map((m) => button(`xf-m-${m.k}`, m.label, `Mark this issue: ${m.label}`, () => mark(m.k), `xf-mk xf-mk-${m.k}`));
  const row = el('div', { cls: 'xf-mrow', attrs: { role: 'group', 'aria-label': 'Mark this issue' } }, btns);
  // why, for Constrained: the mark is made when a reason is chosen
  const why = el('select', { id: 'xf-why', attrs: { 'aria-label': 'Why is it constrained?' } }, [el('option', { text: 'Why? Choose a reason', attrs: { value: '' } }), ...REASONS.map(([k, label]) => el('option', { text: label, attrs: { value: k } }))]);
  let asking: string | null = null;
  const stat = el('p', { id: 'xf-mstat', attrs: { 'aria-live': 'polite' } });
  const note = el('textarea', { id: 'xf-note', attrs: { rows: '2', maxlength: '500', 'aria-label': 'Note on this issue', placeholder: 'Note (type, or use the microphone on the keyboard)' } });
  const noteSave = button('xf-note-save', 'Save note', null, () => saveNote());
  const file = el('input', { id: 'xf-photo', attrs: { type: 'file', accept: 'image/*', capture: 'environment', 'aria-label': 'Add photo' } });
  const addPhoto = el('label', { cls: 'xf-photo-btn', attrs: { for: 'xf-photo' } }, ['Add photo', file]);
  const thumbsEl = el('div', { id: 'xf-thumbs' });
  const more = el('div', { id: 'xf-more' }, [note, el('div', { cls: 'xf-nrow' }, [noteSave, addPhoto]), thumbsEl]);
  const root = el('div', { id: 'xf-marks' }, [row, why, stat, more]);
  shell.placeMarks(root);

  function persist(): void {
    if (!saveStore(page.id, store, () => stat.removeAttribute('data-nostore'))) stat.setAttribute('data-nostore', '1');
  }
  function apply(e: { id: string; g: string; k: 'mark' | 'note' | 'photo'; v: string; r?: Reason }): void {
    const next = addEvent(store, { ...e, t: new Date().toISOString() });
    if (next === store) return;
    store = next;
    persist();
    refresh();
    if (offerSend(counts(store).unsent)) sendBtn.classList.add('xf-attn');
  }
  function mark(k: MarkKind): void {
    const p = pinOf(xo.sel());
    if (!p?.g) return;
    asking = k === 'constrained' && markOf(store.ev, p.g) !== k ? p.g : null;
    if (k === 'constrained') { void paintSel(); why.focus(); return; }
    apply({ id: newGuid(), g: p.g, k: 'mark', v: k });
    void paintSel();
  }
  why.addEventListener('keydown', (e) => e.stopPropagation());
  why.addEventListener('change', () => {
    const p = pinOf(xo.sel());
    if (!p?.g || !isReason(why.value)) return;
    asking = null;
    apply({ id: newGuid(), g: p.g, k: 'mark', v: 'constrained', r: why.value });
  });
  function saveNote(): void {
    const p = pinOf(xo.sel());
    if (p?.g) apply({ id: newGuid(), g: p.g, k: 'note', v: note.value.trim() });
  }
  note.addEventListener('blur', saveNote);
  note.addEventListener('keydown', (e) => e.stopPropagation());
  file.addEventListener('change', async () => {
    const p = pinOf(xo.sel());
    const f = file.files && file.files[0];
    file.value = '';
    if (!p?.g || !f) return;
    stat.textContent = 'Saving the photo...';
    try {
      const r = await reencode(f);
      const id = newGuid();
      bytes.set(id, new Uint8Array(r.bytes));
      await putPhoto(page.id, id, r.bytes);
      apply({ id, g: p.g, k: 'photo', v: '' });
    } catch (e) { stat.textContent = e instanceof Error ? e.message : 'This picture could not be added.'; }
  });

  // ---- the bar, the list, the plan
  const sendBtn = button('xf-send-btn', 'Send', 'Send the marks back as a file', () => { if (window.XF_MARKS?.send) window.XF_MARKS.send(); else openSend(); }, 'xf-send');
  const filter = button('xf-filter', 'To do', 'Show only the issues still to do', () => { todoOnly = !todoOnly; refresh(); }, 'xf-filter');
  filter.setAttribute('aria-pressed', 'false');
  shell.addTop(sendBtn);
  shell.addList(el('div', { id: 'xf-lf' }, [filter]));
  const hidden = (n: number): boolean => { const p = pinOf(n); return todoOnly && !!p?.g && markOf(store.ev, p.g) === 'done'; };
  shell.nav.setFilter((n) => !hidden(n));

  const heard: Array<() => void> = [];
  function refresh(): void {
    for (const f of heard) f();
    const c = counts(store);
    shell.setCount(doneText(c.done, xo.pins.length), unsentText(c.unsent));
    sendBtn.textContent = c.unsent > 0 ? `Send ${c.unsent}` : 'Send';
    sendBtn.setAttribute('aria-label', c.unsent > 0 ? `Send the marks back as a file (${unsentText(c.unsent)})` : 'Send the marks back as a file');
    filter.setAttribute('aria-pressed', String(todoOnly));
    filter.textContent = todoOnly ? 'To do only' : 'All issues';
    for (const p of xo.pins) {
      const k = p.g ? markOf(store.ev, p.g) : null;
      const pe = $(`xo-p${p.n}`), re = $(`xo-r${p.n}`);
      for (const e of [pe as Element | null, re]) {
        if (!e) continue;
        for (const m of MARKS) e.classList.remove(`xf-m-${m.k}`);
        if (k) e.classList.add(`xf-m-${k}`);
        e.classList.toggle('xf-dim', hidden(p.n));
      }
      if (pe && !pe.querySelector('.xf-badge')) {
        const host = pe.querySelector('.xo-u') || pe;
        const g = document.createElementNS('http://www.w3.org/2000/svg', 'g');
        g.setAttribute('class', 'xf-badge');
        g.setAttribute('transform', 'translate(11 -11)');
        const c0 = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
        c0.setAttribute('r', '8');
        const t = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        t.setAttribute('dy', '.35em');
        g.append(c0, t);
        host.append(g);
      }
      const t = pe?.querySelector('.xf-badge text');
      if (t) t.textContent = k === 'done' ? '✓' : k === 'constrained' ? '–' : k === 'question' ? '?' : k === 'notdone' ? '○' : '';
    }
    shell.nav.update();
    paintSel();
  }
  async function paintSel(): Promise<void> {
    const p = pinOf(xo.sel());
    root.hidden = !p?.g;
    if (!p?.g) return;
    const last = lastMark(store.ev, p.g);
    if (asking !== p.g) asking = null;
    const k = asking ? 'constrained' : last?.v;
    for (const m of MARKS) $(`xf-m-${m.k}`)?.setAttribute('aria-pressed', String(k === m.k));
    why.hidden = k !== 'constrained';
    why.value = asking ? '' : last?.r ?? '';
    stat.textContent = asking ? 'Choose why. It is not marked yet.' : last ? `${markText(last)} · ${last.t.slice(11, 16)}` : 'Not marked yet';
    if (document.activeElement !== note) note.value = noteOf(store.ev, p.g);
    const ph = photosOf(store.ev, p.g);
    thumbsEl.textContent = '';
    for (const e of ph) {
      let u = thumbs.get(e.id);
      if (!u) {
        const b = await getPhoto(page.id, e.id);
        if (b) { bytes.set(e.id, new Uint8Array(b)); try { u = await thumb(b); thumbs.set(e.id, u); } catch { /* unreadable */ } }
      }
      if (u) thumbsEl.append(el('img', { cls: 'xf-thumb', attrs: { src: u, alt: 'Photo of this issue', width: '56', height: '56' } }));
    }
  }
  xo.on(() => { void paintSel(); });

  // ---- the Send sheet
  const sum = el('p', { id: 'xf-send-sum' });
  const nameBox = el('input', { id: 'xf-name', attrs: { type: 'checkbox' } });
  const nameIn = el('input', { id: 'xf-name-in', attrs: { type: 'text', maxlength: '60', 'aria-label': 'Your name', placeholder: 'Your name' } });
  const msg = el('p', { id: 'xf-send-msg', attrs: { 'aria-live': 'polite' } });
  const share = button('xf-send-share', 'Share...', 'Share the file by mail or chat', () => { void doShare(); });
  const dl = button('xf-send-dl', 'Download', 'Save the file on this phone', () => { void doDownload(); });
  const close = button('xf-send-x', 'Close', 'Close', () => { dlg.hidden = true; });
  let built: Awaited<ReturnType<typeof buildReturn>> | null = null;
  // inside the preview of an app a download can arrive nowhere: nothing counts as sent before the person has seen the file
  const inside = insideApp();
  const there = el('div', { cls: 'xf-srow', id: 'xf-there', attrs: { hidden: '' } }, [
    button('xf-there-yes', 'It is there', 'The file is on this phone', () => { there.hidden = true; sent(); }),
    button('xf-there-no', 'It is not there', 'The file is not on this phone', () => { there.hidden = true; textRow.hidden = false; msg.textContent = `${INSIDE_TEXT} It lets no file out. Open the page in a browser, Safari or Chrome, and mark there. Or copy your marks and notes as text and send that; photos do not go with it.`; }),
  ]);
  const textRow = el('div', { cls: 'xf-srow', attrs: { hidden: '' } }, [button('xf-copy', 'Copy as text', 'Copy the marks and notes as text', () => { void copyText(); })]);
  async function copyText(): Promise<void> {
    const t = marksAsText(page.title || document.title, dayOf(new Date().toISOString()), store.ev, xo.pins.map((p) => ({ g: p.g ?? '', n: p.n, t: p.t })));
    let ok = false;
    try { await navigator.clipboard.writeText(t); ok = true; } catch {
      const a = el('textarea', {}); a.value = t; a.style.position = 'fixed'; a.style.opacity = '0'; dlg.append(a); a.select();
      try { ok = document.execCommand('copy'); } catch { /* told below */ }
      a.remove();
    }
    msg.textContent = ok ? 'Copied. Paste it in a message to the office. The marks stay on this page as not sent.' : 'This app does not let the page copy either. Open the page in a browser, Safari or Chrome.';
  }
  const dlg = el('section', { id: 'xf-send', attrs: { role: 'dialog', 'aria-label': 'Send the marks back', hidden: '' } }, [
    el('h2', { text: 'Send the marks back' }), sum,
    el('p', { cls: 'xf-fine', text: 'The file holds your marks, notes and photos. It holds no position and, unless you add one below, no name. Nothing leaves this phone until you share or save the file.' }),
    el('label', { cls: 'xf-nm' }, [nameBox, ' Add my name (kept only in this page on this device)']), nameIn, msg, there, textRow,
    el('div', { cls: 'xf-srow' }, [share, dl, close]),
  ]);
  document.body.append(dlg);
  let seq = 0;
  let busy = false;
  let pending: Promise<void> = Promise.resolve();
  async function rebuild(): Promise<void> {
    const mine = ++seq;
    busy = true;
    for (const e of store.ev) if (e.k === 'photo' && !bytes.has(e.id)) { const b = await getPhoto(page.id, e.id); if (b) bytes.set(e.id, new Uint8Array(b)); }
    const b = await buildReturn(store, info, (id) => bytes.get(id) ?? null);
    if (mine !== seq) return;
    built = b;
    busy = false;
    share.hidden = !canShareFile(b.file);
    share.disabled = dl.disabled = false;
    const c = counts(store);
    sum.textContent = `${sendSummary(c)}. ${built.file.name}`;
  }
  function openSend(): void {
    dlg.hidden = false;
    there.hidden = textRow.hidden = true;
    sendBtn.classList.remove('xf-attn');
    nameBox.checked = !!store.name;
    nameIn.value = store.name ?? '';
    nameIn.hidden = !nameBox.checked;
    msg.textContent = counts(store).topics ? '' : 'Nothing to send yet: mark an issue first.';
    share.disabled = dl.disabled = true;
    built = null;
    pending = rebuild();
    dl.focus();
  }
  function setName(): void {
    const v = nameBox.checked ? nameIn.value.trim() : '';
    store = { ...store };
    if (v) store.name = v.slice(0, 60); else delete store.name;
    nameIn.hidden = !nameBox.checked;
    persist();
    pending = rebuild();
  }
  nameBox.addEventListener('change', setName);
  nameIn.addEventListener('input', setName);
  nameIn.addEventListener('keydown', (e) => e.stopPropagation());
  function sent(): void {
    store = { ...store, sent: store.ev.length, sentAt: new Date().toISOString() };
    persist();
    refresh();
    msg.textContent = 'Done. Send the file to the office; it can be opened there with Issues > Open BCF.';
  }
  async function doShare(): Promise<void> {
    if (busy) await pending;
    if (!built) return;
    if (await shareFile(built.file, page.title)) sent(); else msg.textContent = 'Not shared. You can still download the file.';
  }
  async function doDownload(): Promise<void> {
    if (busy) await pending;
    if (!built) return;
    downloadFile(built.file);
    if (inside) { msg.textContent = `${INSIDE_TEXT} Look for ${built.file.name} on this phone: is it there?`; textRow.hidden = true; there.hidden = false; } else sent();
  }
  // the second copy: the first was lost or old when it has more, and is written again
  void secondStore(page.id).then((s) => {
    const m = mergeStores(store, s ?? store);
    const same = m.ev.length === store.ev.length && m.sent === store.sent;
    if (same && (s || !store.ev.length)) return;
    store = m;
    persist();
    if (!same) { refresh(); void paintSel(); }
  });
  // for the sender of a page that has one (src/respond/page.ts); nothing on this page uses it
  window.XF_MARKS = {
    list: () => [...new Set(store.ev.map((e) => e.g))].map((g) => { const m = lastMark(store.ev, g), last = store.ev.filter((e) => e.g === g).pop()!; return { guid: g, status: (m?.v ?? null) as MarkKind | null, ...(m?.r ? { reason: m.r } : {}), note: noteOf(store.ev, g), at: last.t, photos: photosOf(store.ev, g).map((e) => ({ id: e.id, taken: e.t })) }; }),
    photo: (id) => getPhoto(page.id, id),
    on: (f) => { heard.push(f); },
    mark: () => store.ev.length,
    sent: (n) => { store = { ...store, sent: Math.max(store.sent, Math.min(n, store.ev.length)), sentAt: new Date().toISOString() }; persist(); refresh(); },
    file: () => openSend(),
  };
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !dlg.hidden) dlg.hidden = true; });
  window.addEventListener('beforeunload', (e) => { if (counts(store).unsent > 0) { e.preventDefault(); e.returnValue = ''; } });
  refresh();
}
