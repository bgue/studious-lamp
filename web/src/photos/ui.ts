// The photo interface: capture (camera, gallery, file pick, drop, paste), the one-tap markup, the thumbnail strip of an issue, the "add to which
// issue" chooser of the phone toolbar, the offers made from what the camera knew (a pin where the photo was taken, the photo time) and the
// full-screen viewer. DOM only; the logic is in service.ts. The issue details (Properties tab), the dock and the quick-create form all use `PhotoUi.strip`
// and `PhotoUi.collect`. Docs: docs-features/issues.md, "Photos".

import { el } from '../ui/dom';
import type { BcfTopic } from '../bcf/model';
import { attachZoom, fitInto } from './gesture';
import { ensureEditorStyles, openMarkupEditor } from './editor';
import { byTaken, PHOTO_CAPTION_MAX } from './model';
import type { IssuePhoto, PhotoShape } from './model';
import type { PhotoService, Prepared } from './service';
import { formatBytes, quotaWarning } from './store';

/** What the interface needs of the viewer (plugins/photos.ts fills it). */
export interface PhotoUiCtx {
  service: PhotoService;
  /** The issues of the loaded model, in list order. */
  topics(): readonly BcfTopic[];
  topic(guid: string): BcfTopic | undefined;
  selected(): string | null;
  /** The issues nearest to where the camera looks, nearest first. */
  nearest(): readonly BcfTopic[];
  /** A new issue for a photo (no snapshot, the pin where the view looks); null when no model is open. */
  newIssue(title: string): BcfTopic | null;
  /** Move the pin of an issue to a latitude and longitude; false when the model has no map location. */
  placePin(topicGuid: string, lat: number, lon: number): boolean;
  hasGeoref(): boolean;
  /** Show an issue in the Properties tab (a phone: the Issues sheet). */
  open(topicGuid: string): void;
  say(text: string): void;
  pushUndo(label: string, undo: () => void | Promise<void>): void;
  isPhone(): boolean;
}

/** A picture ready to attach: processed, with its marks and what the camera knew. */
export interface Collected {
  prepared: Prepared;
  markup: PhotoShape[];
  origin: 'camera' | 'gallery' | 'file' | 'paste' | 'drop';
}

export type Source = 'camera' | 'gallery' | 'file';

const CSS = `
.ph-strip { display: flex; flex-direction: column; gap: 6px; }
.ph-row { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 2px; }
.ph-th { position: relative; flex: 0 0 auto; width: 80px; min-height: 72px; border: 1px solid var(--is-line, #262d3a); border-radius: 6px; padding: 0; background: #0e1218; color: inherit; cursor: pointer; overflow: hidden; display: flex; flex-direction: column; font: inherit; text-align: left; }
.ph-th img { width: 100%; height: 72px; object-fit: cover; display: block; background: #1b2230; }
.ph-th span { font-size: 10px; color: var(--is-dim, #8d99a8); padding: 2px 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-height: 15px; }
.ph-th:focus-visible { outline: 2px solid var(--is-accent, #3b9cff); }
.ph-add { display: flex; gap: 6px; flex-wrap: wrap; flex: 0 0 auto; }
.ph-row .ph-add { flex-direction: column; flex-wrap: nowrap; justify-content: center; }
.ph-add button, .ph-undo { min-height: 44px; min-width: 44px; white-space: nowrap; }
@media (max-width: 700px) { .ph-th { width: 92px; } .ph-th img { height: 76px; } }
.ph-store { font-size: 10.5px; color: var(--is-dim, #8d99a8); }
.ph-store.warn { color: #ffd37a; }
.ph-drop { outline: 2px dashed var(--is-accent, #3b9cff); outline-offset: -2px; }
.ph-sheet-bg { position: fixed; inset: 0; z-index: 1900; background: rgba(0,0,0,.5); display: flex; align-items: flex-end; justify-content: center; }
.ph-sheet { width: min(520px, 100%); max-height: 80dvh; overflow-y: auto; background: #121722; color: #e8edf3; border-radius: 14px 14px 0 0; padding: 12px 12px max(12px, env(safe-area-inset-bottom)); font: 14px/1.35 system-ui, sans-serif; display: flex; flex-direction: column; gap: 8px; }
.ph-sheet h3 { margin: 0; font-size: 15px; }
.ph-sheet .ph-opt { min-height: 48px; border-radius: 10px; border: 1px solid #2b3446; background: #1b2332; color: inherit; font: inherit; text-align: left; padding: 6px 12px; cursor: pointer; display: flex; flex-direction: column; justify-content: center; }
.ph-sheet .ph-opt small { color: #9aa7b8; }
.ph-sheet .ph-lab { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: #9aa7b8; }
.ph-sheet .ph-dd, .ph-sheet .ph-title { min-height: 44px; border-radius: 10px; border: 1px solid #2b3446; background: #1b2332; color: #e8edf3; font: 14px system-ui, sans-serif; padding: 6px 10px; }
.ph-instead { position: fixed; left: 50%; bottom: 74px; transform: translateX(-50%); z-index: 1800; background: #121722; border: 1px solid #2b3446; border-radius: 22px; padding: 4px; }
.ph-instead button { min-height: 40px; border: 0; background: transparent; color: #8fc4ff; font: 600 14px system-ui, sans-serif; padding: 0 16px; cursor: pointer; }
.ph-sheet .ph-opt.first { border-color: #3b9cff; }
.ph-sheet .ph-seg { display: flex; gap: 6px; }
.ph-sheet .ph-seg button { flex: 1 1 0; min-height: 44px; border-radius: 10px; border: 1px solid #2b3446; background: #1b2332; color: inherit; font: inherit; font-weight: 600; cursor: pointer; }
.ph-sheet .ph-seg button[aria-pressed=true] { background: #1f4a7a; border-color: #3b9cff; }
.ph-sheet label.ph-chk { display: flex; gap: 10px; align-items: center; min-height: 44px; }
.ph-sheet label.ph-chk input { width: 22px; height: 22px; }
.ph-sheet .ph-go { min-height: 48px; border-radius: 10px; border: 0; background: #2f7de1; color: #fff; font: inherit; font-weight: 700; cursor: pointer; }
.ph-sheet .ph-cancel { min-height: 44px; border-radius: 10px; border: 1px solid #2b3446; background: transparent; color: inherit; font: inherit; cursor: pointer; }
.ph-vw .ph-cap { flex: 1 1 200px; min-width: 0; font: inherit; font-size: 16px; padding: 10px; border-radius: 8px; border: 1px solid #2b3446; background: #0b0e13; color: inherit; }
.ph-vw .ph-loc { color: #9ad0a8; font-size: 12px; border: 1px solid #3f6b4d; border-radius: 10px; padding: 1px 8px; margin: 0 auto; }
.ph-vw .ph-when { color: #9aa7b8; font-size: 12px; flex: 1 1 100%; text-align: center; }
.ph-vw .ph-nav { position: absolute; top: 50%; transform: translateY(-50%); z-index: 2; opacity: .85; }
.ph-vw .ph-prev { left: 8px; } .ph-vw .ph-next { right: 8px; }
.ph-toast { position: fixed; left: 50%; bottom: 16px; transform: translateX(-50%); background: #1b2332; color: #e8edf3; border: 1px solid #2b3446; border-radius: 10px; padding: 8px 12px; z-index: 2100; display: flex; gap: 10px; align-items: center; font: 14px system-ui, sans-serif; }
.ph-toast button { min-height: 40px; border-radius: 8px; border: 1px solid #3b9cff; background: transparent; color: #8cc4ff; font: inherit; font-weight: 700; padding: 0 12px; cursor: pointer; }
.ph-busy { position: fixed; inset: 0; z-index: 2050; background: rgba(0,0,0,.55); color: #fff; display: flex; align-items: center; justify-content: center; font: 15px system-ui, sans-serif; }
`;

function ensureStyles(): void {
  ensureEditorStyles();
  if (document.getElementById('photo-ui-styles')) return;
  const s = document.createElement('style');
  s.id = 'photo-ui-styles';
  s.textContent = CSS;
  document.head.appendChild(s);
}

const isImage = (f: File): boolean => f.type.startsWith('image/') || /\.(jpe?g|png|webp|gif|bmp|heic|heif|avif)$/i.test(f.name);
const stop = (e: Event): void => e.stopPropagation();

export const whenText = (iso: string): string => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? iso : d.toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }); };

export class PhotoUi {
  /** What the next file input change belongs to. */
  private pending: ((files: File[]) => void) | null = null;
  private readonly inputs = new Map<Source, HTMLInputElement>();
  private undoOffer: { topic: string; label: string; undo: () => void | Promise<void> } | null = null;
  private storeLine = '';
  private storeWarn = '';
  private readonly redraw = new Set<() => void>();

  constructor(readonly ctx: PhotoUiCtx) {
    ensureStyles();
    this.makeInputs();
    ctx.service.onChange(() => { void this.refreshStorage(); for (const r of this.redraw) r(); });
    void this.refreshStorage();
  }

  /** Called when the strips should be drawn again (the plugin ties it to the Issues panel). */
  onRedraw(cb: () => void): () => void { this.redraw.add(cb); return () => this.redraw.delete(cb); }

  // ---------------------------------------------------------------- the file inputs

  private makeInputs(): void {
    const mk = (s: Source): void => {
      const i = el('input', undefined, { type: 'file', accept: 'image/*', 'data-photo-input': s, hidden: '', tabindex: '-1', 'aria-hidden': 'true' });
      if (s === 'camera') i.setAttribute('capture', 'environment');
      if (s !== 'camera') i.multiple = true;
      i.style.display = 'none';
      i.addEventListener('change', () => {
        const files = Array.from(i.files ?? []).filter(isImage);
        i.value = '';
        const cb = this.pending;
        this.pending = null;
        if (cb && files.length) cb(files);
      });
      i.addEventListener('cancel', () => { this.pending = null; });
      document.body.appendChild(i);
      this.inputs.set(s, i);
    };
    (['camera', 'gallery', 'file'] as const).forEach(mk);
  }

  /** Open the camera, the gallery or the file picker. `then` gets the chosen picture files. */
  pick(source: Source, then: (files: File[]) => void): void {
    this.pending = then;
    this.inputs.get(source)?.click();
  }

  // ---------------------------------------------------------------- collect: read, mark up

  /** Read the files and mark each one up (one tap, full screen): Done keeps the marks, Skip none. Resolves with what to attach. */
  async collect(files: readonly File[], origin: Collected['origin']): Promise<Collected[]> {
    const out: Collected[] = [];
    const busy = el('div', 'ph-busy', { role: 'status', 'data-photo-busy': '' }, 'Preparing the photo…');
    document.body.appendChild(busy);
    const prepared: Array<Prepared | null> = [];
    try {
      for (const f of files) {
        try { prepared.push(await this.ctx.service.prepare(f, f.name)); } catch (e) { prepared.push(null); this.ctx.say(`${f.name || 'A file'}: ${e instanceof Error ? e.message : 'could not be read'}`); }
      }
    } finally {
      busy.remove();
    }
    const ok = prepared.filter((p): p is Prepared => !!p);
    for (const [i, p] of ok.entries()) {
      const url = URL.createObjectURL(new Blob([p.base as Uint8Array<ArrayBuffer>], { type: 'image/jpeg' }));
      try {
        const shapes = await openMarkupEditor({ url, width: p.width, height: p.height, title: ok.length > 1 ? `Photo ${i + 1} of ${ok.length}` : 'Mark up the photo', skipLabel: 'Skip' });
        out.push({ prepared: p, markup: shapes ?? [], origin });
      } finally {
        URL.revokeObjectURL(url);
      }
    }
    return out;
  }

  // ---------------------------------------------------------------- attach

  /**
   * Attach collected pictures to an issue. A photo keeps its own time and position (its record, and the EXIF block of its JPEG). When the
   * camera wrote a position and the model has a map location, the person is asked: "Place the pin where the photo was taken" (off by default).
   * Returns the new records.
   */
  async attach(topicGuid: string, items: readonly Collected[]): Promise<IssuePhoto[]> {
    if (!items.length) return [];
    const gps = items.find((c) => c.prepared.hints.gps)?.prepared.hints.gps;
    const wantPin = !!gps && this.ctx.hasGeoref();
    let usePin = false;
    if (wantPin) {
      const r = await this.offers();
      if (!r) return [];
      usePin = r.pin;
    }
    const first = this.ctx.service;
    let all: IssuePhoto[] = [];
    // one add per picture: each has its own time
    const undos: Array<() => void> = [];
    for (const c of items) {
      const r = await first.add(topicGuid, [c.prepared], { origin: c.origin, markups: [c.markup] });
      all = all.concat(r.photos);
      undos.push(r.undo);
    }
    if (usePin && gps) this.ctx.placePin(topicGuid, gps.lat, gps.lon);
    const n = all.length;
    this.ctx.pushUndo(`Add ${n} photo${n === 1 ? '' : 's'}`, () => { for (const u of undos) u(); });
    this.ctx.say(`${n} photo${n === 1 ? '' : 's'} added`);
    return all;
  }

  /** The offer made from the position the camera wrote: off by default. Null: cancelled. */
  private offers(): Promise<{ pin: boolean } | null> {
    return new Promise((resolve) => {
      const bg = el('div', 'ph-sheet-bg', { 'data-photo-offers': '' });
      const sh = el('div', 'ph-sheet', { role: 'dialog', 'aria-label': 'The photo knows where it was taken' });
      sh.appendChild(el('h3', undefined, undefined, 'The photo knows where it was taken'));
      sh.appendChild(el('div', undefined, undefined, 'The place and time stay with the photo. This only moves the issue pin.')).setAttribute('style', 'color:#9aa7b8;font-size:12px');
      const l = el('label', 'ph-chk');
      const cp = el('input', undefined, { type: 'checkbox', 'data-field': 'photo-use-pin' });
      l.append(cp, document.createTextNode('Place the pin where the photo was taken'));
      sh.appendChild(l);
      const go = el('button', 'ph-go', { type: 'button', 'data-act': 'photo-offers-go' }, 'Add photo');
      const cancel = el('button', 'ph-cancel', { type: 'button', 'data-act': 'photo-offers-cancel' }, 'Cancel');
      go.addEventListener('click', () => { bg.remove(); resolve({ pin: cp.checked }); });
      cancel.addEventListener('click', () => { bg.remove(); resolve(null); });
      sh.append(go, cancel);
      bg.appendChild(sh);
      document.body.appendChild(bg);
    });
  }

  // ---------------------------------------------------------------- the quick create form: pictures first, the issue after

  private draftPhotos: Collected[] = [];
  /** What the quick create form of the Issues panel uses (fieldPanel `PanelActions.photos`): pictures wait here until the issue is made. */
  readonly quick = {
    pick: (source: Source, then: () => void): void => {
      this.pick(source, (files) => void this.collect(files, source === 'camera' ? 'camera' : source === 'gallery' ? 'gallery' : 'file').then((got) => { this.draftPhotos.push(...got); then(); }));
    },
    attach: async (guid: string): Promise<void> => { const items = this.draftPhotos; this.draftPhotos = []; await this.attach(guid, items); },
    discard: (): void => { this.draftPhotos = []; },
    count: (): number => this.draftPhotos.length,
  };

  // ---------------------------------------------------------------- flows

  /** Pick pictures and add them to an issue. */
  addTo(topicGuid: string, source: Source): void {
    this.pick(source, (files) => void this.addFiles(topicGuid, files, source === 'camera' ? 'camera' : source === 'gallery' ? 'gallery' : 'file'));
  }

  async addFiles(topicGuid: string, files: readonly File[], origin: Collected['origin']): Promise<IssuePhoto[]> {
    const list = files.filter(isImage);
    if (!list.length) return [];
    const got = await this.collect(list, origin);
    const r = await this.attach(topicGuid, got);
    if (r.length) this.ctx.open(topicGuid);
    return r;
  }

  /** A new issue from pictures: the issue is made, the photos attached. Returns its guid, or null. */
  async newIssueFrom(files: readonly File[], origin: Collected['origin'], title = 'Photo'): Promise<string | null> {
    const got = await this.collect(files.filter(isImage), origin);
    if (!got.length) return null;
    const t = this.ctx.newIssue(title);
    if (!t) { this.ctx.say('Open a model first: an issue needs one.'); return null; }
    await this.attach(t.guid, got);
    this.ctx.open(t.guid);
    return t.guid;
  }

  /**
   * The camera button (toolbar, Issues list): on a phone it opens the camera (`capture`) with a "Choose a file instead" bar, elsewhere the file
   * picker. The photo is marked up (existing editor), then `picker` asks where it goes.
   */
  chooser(): void {
    if (document.querySelector('[data-photo-chooser]')) return;
    const phone = this.ctx.isPhone();
    const source: Source = phone ? 'camera' : 'file';
    const go = (files: File[], src: Source): void => {
      bar?.remove();
      const origin: Collected['origin'] = src === 'camera' ? 'camera' : src === 'gallery' ? 'gallery' : 'file';
      void this.collect(files.filter(isImage), origin).then((got) => { if (got.length) this.picker(got); });
    };
    let bar: HTMLElement | null = null;
    if (phone) {
      bar = el('div', 'ph-instead', { 'data-photo-instead': '' });
      const b = el('button', undefined, { type: 'button', 'data-act': 'photo-instead' }, 'Choose a file instead');
      b.addEventListener('click', () => { bar?.remove(); this.pick('gallery', (f) => go(f, 'gallery')); });
      bar.appendChild(b);
      document.body.appendChild(bar);
      window.setTimeout(() => bar?.remove(), 20000);
    }
    this.pick(source, (f) => go(f, source));
  }

  /** After the capture: "Add to issue" with a dropdown (the selected issue first, then the nearest) or "Create new issue" with the photo attached. */
  picker(got: Collected[]): void {
    this.closeChooser();
    const bg = el('div', 'ph-sheet-bg', { 'data-photo-chooser': '' });
    const sh = el('div', 'ph-sheet', { role: 'dialog', 'aria-label': 'Add the photo to an issue' });
    sh.appendChild(el('h3', undefined, undefined, got.length > 1 ? `Add ${got.length} photos to an issue` : 'Add the photo to an issue'));
    const sel = this.ctx.selected();
    const seen = new Set<string>();
    const order: Array<{ t: BcfTopic; note: string }> = [];
    const selT = sel ? this.ctx.topic(sel) : undefined;
    if (selT) { seen.add(selT.guid); order.push({ t: selT, note: 'selected' }); }
    for (const t of this.ctx.nearest()) { if (!seen.has(t.guid) && order.length < 30) { seen.add(t.guid); order.push({ t, note: order.length === 0 ? 'nearest' : 'near' }); } }
    const lab = el('label', 'ph-lab', undefined, 'Add to issue');
    const dd = el('select', 'ph-dd', { 'data-photo-issue': '', 'aria-label': 'Add to issue' }) as HTMLSelectElement;
    for (const o of order) {
      const opt = el('option', undefined, { value: o.t.guid }, `${o.t.pinNumber ? `#${o.t.pinNumber} ` : ''}${o.t.title}${o.note ? ` (${o.note})` : ''}`);
      dd.appendChild(opt);
    }
    dd.appendChild(el('option', undefined, { value: 'new' }, 'Create new issue'));
    dd.value = order.length ? order[0]!.t.guid : 'new';
    lab.appendChild(dd);
    sh.appendChild(lab);
    const title = el('input', 'ph-title', { type: 'text', 'data-photo-newtitle': '', placeholder: 'Title of the new issue (optional)', 'aria-label': 'Title of the new issue' }) as HTMLInputElement;
    sh.appendChild(title);
    const sync = (): void => { title.style.display = dd.value === 'new' ? '' : 'none'; };
    dd.addEventListener('change', sync); sync();
    const add = el('button', 'ph-go', { type: 'button', 'data-act': 'photo-picker-add' }, 'Add photo');
    add.addEventListener('click', () => {
      const target = dd.value;
      bg.remove();
      void (async () => {
        let guid = target;
        if (target === 'new') {
          const t = this.ctx.newIssue(title.value.trim() || 'Photo');
          if (!t) { this.ctx.say('Open a model first: an issue needs one.'); return; }
          guid = t.guid;
        }
        const r = await this.attach(guid, got);
        if (r.length) this.ctx.open(guid);
      })();
    });
    const instead = el('button', 'ph-cancel', { type: 'button', 'data-act': 'photo-picker-other' }, 'Choose a file instead');
    instead.addEventListener('click', () => { bg.remove(); this.pick('file', (f) => void this.collect(f.filter(isImage), 'file').then((g) => { if (g.length) this.picker(g); })); });
    const cancel = el('button', 'ph-cancel', { type: 'button', 'data-act': 'photo-chooser-cancel' }, 'Cancel');
    cancel.addEventListener('click', () => bg.remove());
    sh.append(add, instead, cancel);
    bg.appendChild(sh);
    bg.addEventListener('keydown', (e) => { if (e.key === 'Escape') bg.remove(); });
    document.body.appendChild(bg);
    dd.focus();
  }

  /** Is the chooser open? */
  get chooserOpen(): boolean { return !!document.querySelector('[data-photo-chooser]'); }
  closeChooser(): void { document.querySelector('[data-photo-chooser]')?.remove(); }

  // ---------------------------------------------------------------- the strip

  private async refreshStorage(): Promise<void> {
    try {
      const u = await this.ctx.service.usage();
      this.storeLine = u.count ? `Photos on this device: ${u.count} (${formatBytes(u.bytes)})${u.origin ? `, browser storage ${Math.round((u.origin.usage / u.origin.quota) * 100)}% used` : ''}` : '';
      this.storeWarn = quotaWarning(u.origin);
      for (const n of Array.from(document.querySelectorAll('[data-photo-storage]'))) { n.textContent = [this.storeLine, this.storeWarn].filter(Boolean).join('. '); n.classList.toggle('warn', !!this.storeWarn); }
    } catch { /* no estimate */ }
  }

  /** The "Photos" block of an issue: Photo (and From gallery on a phone), the thumbnails, the storage line. Also a drop target. */
  strip(t: BcfTopic): HTMLElement {
    const phone = this.ctx.isPhone();
    const root = el('div', 'ph-strip', { 'data-photo-strip': t.guid });
    const photos = byTaken(t.photos);
    root.setAttribute('role', 'group');
    root.setAttribute('aria-label', `Photos (${photos.length})`);
    const add = el('div', 'ph-add');
    const mkBtn = (label: string, act: string, title: string, run: () => void): HTMLButtonElement => {
      const b = el('button', 'is-hbtn', { type: 'button', 'data-act': act, title }, label);
      b.addEventListener('click', run);
      return b;
    };
    add.appendChild(mkBtn('\u{1F4F7} Photo', 'photo-add', phone ? 'Take a photo with the camera and add it to this issue' : 'Choose picture files for this issue. You can also drop them here or paste.', () => this.addTo(t.guid, phone ? 'camera' : 'file')));
    if (phone) add.appendChild(mkBtn('From gallery', 'photo-gallery', 'Choose pictures from the gallery', () => this.addTo(t.guid, 'gallery')));
    if (this.undoOffer && this.undoOffer.topic === t.guid) {
      const u = el('button', 'is-hbtn ph-undo', { type: 'button', 'data-act': 'photo-undo-delete' }, `Undo: ${this.undoOffer.label}`);
      u.addEventListener('click', () => { const o = this.undoOffer; this.undoOffer = null; void Promise.resolve(o?.undo()).then(() => this.ctx.say('Photo back')); });
      add.appendChild(u);
    }
    // no photos yet: the two buttons only. With photos: one horizontal row, the add buttons first, then the newest photo first.
    if (!photos.length) root.appendChild(add);
    else {
      const row = el('div', 'ph-row');
      row.appendChild(add);
      [...photos].reverse().forEach((p) => {
        const i = photos.indexOf(p);
        const b = el('button', 'ph-th', { type: 'button', 'data-photo': p.id, 'aria-label': `Photo ${i + 1}${p.caption ? `: ${p.caption}` : ''}`, title: `${p.caption || 'Photo'} · ${whenText(p.takenAt)}` });
        const img = el('img', undefined, { alt: p.caption || `Photo ${i + 1}`, draggable: 'false', 'data-photo-thumb': p.id });
        b.append(img, el('span', undefined, undefined, p.caption));
        void this.ctx.service.url(p.id, 'thumb').then((u) => { if (u) img.src = u; });
        b.addEventListener('click', () => this.viewer(t.guid, p.id));
        row.appendChild(b);
      });
      root.appendChild(row);
    }
    const store = el('div', 'ph-store', { 'data-photo-storage': '' }, [this.storeLine, this.storeWarn].filter(Boolean).join('. '));
    if (this.storeWarn) store.classList.add('warn');
    if (photos.length || this.storeWarn) root.appendChild(store);
    // drop pictures on the issue
    let depth = 0;
    root.addEventListener('dragenter', (e) => { if (hasFiles(e)) { depth++; root.classList.add('ph-drop'); } });
    root.addEventListener('dragleave', () => { depth = Math.max(0, depth - 1); if (!depth) root.classList.remove('ph-drop'); });
    root.addEventListener('dragover', (e) => { if (hasFiles(e)) e.preventDefault(); });
    root.addEventListener('drop', (e) => {
      depth = 0;
      root.classList.remove('ph-drop');
      const files = Array.from(e.dataTransfer?.files ?? []).filter(isImage);
      if (!files.length) return;
      e.preventDefault();
      e.stopPropagation();
      void this.addFiles(t.guid, files, 'drop');
    });
    return root;
  }

  /** Paste pictures onto the selected issue (the plugin calls it from a document paste listener). Returns true when it took the paste. */
  paste(e: ClipboardEvent, topicGuid: string): boolean {
    const files = Array.from(e.clipboardData?.files ?? []).filter(isImage);
    if (!files.length) return false;
    e.preventDefault();
    void this.addFiles(topicGuid, files, 'paste');
    return true;
  }

  // ---------------------------------------------------------------- the viewer

  /** Full screen: swipe, pinch-zoom, caption, marks on or off, edit marks, delete. */
  viewer(topicGuid: string, startId: string): void {
    if (document.querySelector('[data-photo-viewer]')) return;
    const svc = this.ctx.service;
    let idx = Math.max(0, svc.photosOf(topicGuid).findIndex((p) => p.id === startId));
    let marks = true;
    const root = el('div', 'ph-vw', { role: 'dialog', 'aria-label': 'Photo', 'data-photo-viewer': '' });
    const top = el('div', 'ph-top');
    const closeB = el('button', 'ph-b', { type: 'button', 'data-act': 'photo-close' }, 'Close');
    const count = el('div', undefined, { 'data-photo-count': '' });
    count.style.fontWeight = '700';
    const marksB = el('button', 'ph-b', { type: 'button', 'data-act': 'photo-marks', 'aria-pressed': 'true', title: 'Show or hide the marks' }, 'Markup');
    top.append(closeB, count, marksB);
    const stage = el('div', 'ph-stage', { 'data-photo-stage': '' });
    const zoomEl = el('div', 'ph-zoom');
    const img = el('img', undefined, { alt: 'Photo', draggable: 'false', 'data-photo-image': '' });
    zoomEl.appendChild(img);
    stage.appendChild(zoomEl);
    const prev = el('button', 'ph-b ph-nav ph-prev', { type: 'button', 'aria-label': 'Previous photo', 'data-act': 'photo-prev' }, '‹');
    const next = el('button', 'ph-b ph-nav ph-next', { type: 'button', 'aria-label': 'Next photo', 'data-act': 'photo-next' }, '›');
    stage.append(prev, next);
    const bot = el('div', 'ph-bot');
    const cap = el('input', 'ph-cap', { type: 'text', placeholder: 'Caption', 'aria-label': 'Caption', maxlength: String(PHOTO_CAPTION_MAX), 'data-field': 'photo-caption' });
    const edit = el('button', 'ph-b', { type: 'button', 'data-act': 'photo-edit' }, 'Edit markup');
    const del = el('button', 'ph-b dan', { type: 'button', 'data-act': 'photo-delete' }, 'Delete');
    const when = el('div', 'ph-when', { 'data-photo-when': '' });
    const located = el('span', 'ph-loc', { 'data-photo-located': '' }, 'Located');
    located.hidden = true;
    bot.append(cap, edit, del, when, located);
    root.append(top, stage, bot);
    let stopFit: () => void = () => undefined;
    const zoom = attachZoom(stage, zoomEl, { panWith1: () => true });
    const cur = (): IssuePhoto | undefined => svc.photosOf(topicGuid)[idx];
    let shownId = '';
    const show = async (): Promise<void> => {
      const list = svc.photosOf(topicGuid);
      if (!list.length) { close(); return; }
      idx = Math.min(Math.max(0, idx), list.length - 1);
      const p = list[idx]!;
      shownId = p.id;
      count.textContent = `${idx + 1} / ${list.length}`;
      cap.value = p.caption;
      when.textContent = `Taken ${whenText(p.takenAt)}`;
      located.hidden = p.lat === undefined;
      located.title = p.lat === undefined ? '' : `Located: ${p.lat.toFixed(5)}, ${p.lon!.toFixed(5)}${p.alt !== undefined ? `, ${Math.round(p.alt)} m` : ''}${p.heading !== undefined ? `, facing ${Math.round(p.heading)}\u00b0` : ''}`;
      const marked = !!p.markup?.length;
      marksB.disabled = !marked;
      marksB.setAttribute('aria-pressed', String(marked && marks));
      zoom.reset();
      stopFit();
      stopFit = fitInto(stage, zoomEl, p.width, p.height);
      const u = await svc.url(p.id, marked && marks ? 'flat' : 'base');
      if (shownId === p.id && u) img.src = u;
      prev.hidden = list.length < 2;
      next.hidden = list.length < 2;
      root.setAttribute('data-photo-id', p.id);
    };
    const go = (d: number): void => { const n = svc.photosOf(topicGuid).length; if (n < 2) return; idx = (idx + d + n) % n; void show(); };
    prev.addEventListener('click', () => go(-1));
    next.addEventListener('click', () => go(1));
    marksB.addEventListener('click', () => { marks = !marks; void show(); });
    const saveCaption = (): void => { const p = cur(); if (p) svc.setCaption(topicGuid, p.id, cap.value); };
    cap.addEventListener('change', saveCaption);
    cap.addEventListener('blur', saveCaption);
    cap.addEventListener('keydown', (e) => { stop(e); if (e.key === 'Enter') { saveCaption(); cap.blur(); } });
    edit.addEventListener('click', async () => {
      const p = cur();
      if (!p) return;
      saveCaption();
      const base = await svc.url(p.id, 'base');
      if (!base) return;
      const shapes = await openMarkupEditor({ url: base, width: p.width, height: p.height, shapes: p.markup ?? [], title: 'Edit the markup', doneLabel: 'Save', skipLabel: 'Cancel' });
      if (shapes) { await svc.setMarkup(topicGuid, p.id, shapes); marks = true; void show(); }
    });
    del.addEventListener('click', async () => {
      const p = cur();
      if (!p) return;
      const undo = await svc.remove(topicGuid, p.id);
      if (!undo) return;
      this.offerUndo(topicGuid, 'photo deleted', undo);
      void show();
    });
    // swipe: a horizontal drag at scale 1
    let sx = 0, sy = 0, down = false;
    stage.addEventListener('pointerdown', (e) => { if (e.pointerType === 'mouse' && e.button !== 0) return; down = !zoom.gesturing && zoom.state.scale <= 1; sx = e.clientX; sy = e.clientY; });
    stage.addEventListener('pointerup', (e) => {
      if (!down) return;
      down = false;
      const dx = e.clientX - sx;
      const dy = e.clientY - sy;
      if (!zoom.gesturing && zoom.state.scale <= 1 && Math.abs(dx) > 50 && Math.abs(dx) > Math.abs(dy) * 1.5) go(dx < 0 ? 1 : -1);
    });
    stage.addEventListener('dblclick', () => { if (zoom.state.scale > 1) zoom.reset(); else zoom.zoomBy(2.5); });
    const key = (e: KeyboardEvent): void => {
      if ((e.target as HTMLElement).tagName === 'INPUT') return;
      if (e.key === 'Escape') { e.stopPropagation(); close(); }
      else if (e.key === 'ArrowLeft') go(-1);
      else if (e.key === 'ArrowRight') go(1);
    };
    const close = (): void => { stopFit(); zoom.dispose(); document.removeEventListener('keydown', key, true); root.remove(); for (const r of this.redraw) r(); };
    closeB.addEventListener('click', () => { saveCaption(); close(); });
    document.addEventListener('keydown', key, true);
    document.body.appendChild(root);
    void show();
  }

  /** "Photo deleted · Undo": a toast, and an Undo button in the strip, until the next change. */
  private offerUndo(topicGuid: string, label: string, undo: () => Promise<void>): void {
    const run = async (): Promise<void> => { this.undoOffer = null; toast.remove(); await undo(); };
    this.ctx.pushUndo('Delete photo', run);
    this.undoOffer = { topic: topicGuid, label, undo: run };
    document.querySelector('.ph-toast')?.remove();
    const toast = el('div', 'ph-toast', { role: 'status', 'data-photo-toast': '' });
    toast.appendChild(el('span', undefined, undefined, 'Photo deleted'));
    const b = el('button', undefined, { type: 'button', 'data-act': 'photo-toast-undo' }, 'Undo');
    b.addEventListener('click', () => { void run().then(() => { for (const r of this.redraw) r(); }); });
    toast.appendChild(b);
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 8000);
  }
}

function hasFiles(e: DragEvent): boolean {
  return Array.from(e.dataTransfer?.types ?? []).includes('Files');
}

/** The first thumbnail of an issue as an object URL (the pin hover card), or null. */
export async function firstThumb(service: PhotoService, t: BcfTopic): Promise<string | null> {
  const p = byTaken(t.photos)[0];
  return p ? service.url(p.id, 'thumb') : null;
}
