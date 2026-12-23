// The Issues panel (mode `issues`): the list of issues (filter, search, status chips) and the detail of the
// chosen issue in the same column. It lives in the sidebar tab "Issues" (and in a bottom sheet on a phone, src/plugins/issues.ts).
// The same builder makes the drawings part of the Views tab (mode `views`): the detail of a view that has a drawing layer, the sheets
// pane, "Open file" and "Other models (n)". DOM only; the logic is in controller.ts.

import { el } from '../ui/dom';
import { button, row, select } from '../tools/ui';
import { DEFAULT_PRIORITIES, DEFAULT_STATUSES, DEFAULT_TYPES } from '../bcf/controller';
import { COLOURS, KIND_LABEL, hasLegacyReview } from '../markup/model';
import type { Markup, MarkupSet } from '../markup/model';
import { PDF_RESOLUTIONS } from '../markup/controller';
import type { PdfResolution } from '../markup/controller';
import type { PageSize } from '../markup/report';
import { buildAttachChip } from '../markup/attachUi';
import { buildViewSwitch } from './viewSwitchUi';
import { openTopicDialog, pickBcfFile } from '../bcf/ui';
import { pickMarkupFile } from '../markup/ui';
import type { BcfTopic, BcfViewpointRef } from '../bcf/model';
import type { FieldSlots, IssuesController, StatusFilter } from './controller';
import { openMenu } from '../ui/popupMenu';
import type { MenuItem } from '../ui/popupMenu';
import { isOpenStatus } from './controller';
import { buildReportBlock } from './reportUi';
import { captionPrefs, setCaptionPrefs } from './captionPrefs';
import { captionOn } from './issueCaption';
import { topicTargets } from './reportModel';
import { propRowsOf } from '../ui/propsView';
import { buildMultiSummary, FIELD_NAME } from './multiSummary';
import type { SummaryKey } from './multiSummary';
import { optionOf, typeLabel, typeOptions } from './typeWords';

const STYLE_ID = 'issues-styles';
const CSS = `
.is-root { --is-fg: var(--sb-fg, #dfe6ee); --is-dim: var(--sb-dim, #8d99a8); --is-line: var(--sb-line, #262d3a); --is-hover: var(--sb-hover, #1c2230); --is-sel: var(--sb-sel, #1f4a7a); --is-accent: var(--sb-accent, #3b9cff);
  color: var(--is-fg); font: 12px/1.4 system-ui, sans-serif; display: flex; flex-direction: column; gap: 4px; box-sizing: border-box; padding: 6px; min-height: 0; flex: 1 1 auto; overflow-y: auto; }
.is-root * { box-sizing: border-box; }
.is-root.is-embedded { flex: 0 0 auto; overflow: visible; }
.is-vthumb { width: 56px; height: 35px; object-fit: cover; border-radius: 3px; background: #1b2230; flex: 0 0 auto; }
.is-seg { display: flex; border: 1px solid var(--is-line); border-radius: 6px; overflow: hidden; flex: 0 0 auto; }
.is-seg button { flex: 1 1 0; background: transparent; color: var(--is-dim); border: 0; padding: 6px 4px; font: inherit; font-weight: 600; cursor: pointer; min-height: 30px; }
.is-seg button[aria-selected=true] { background: var(--is-sel); color: #fff; }
.is-seg button + button { border-left: 1px solid var(--is-line); }
.is-in { background: #0e1218; color: var(--is-fg); border: 1px solid var(--is-line); border-radius: 4px; padding: 4px 6px; font: inherit; min-width: 0; width: 100%; }
.is-in:focus { outline: 1px solid var(--is-accent); }
textarea.is-in { resize: vertical; }
.is-chips { display: flex; gap: 4px; flex-wrap: wrap; }
.is-fchip { font: inherit; font-size: 11px; padding: 0 9px; line-height: 20px; border-radius: 10px; border: 1px solid var(--is-line); background: transparent; color: var(--is-fg); cursor: pointer; }
.is-fchip[aria-pressed=true] { background: var(--is-sel); border-color: var(--is-accent); }
.is-hdr { display: flex; gap: 4px; align-items: center; flex: 0 0 auto; }
.is-hdr .is-in { flex: 1 1 90px; min-width: 0; height: 26px; padding: 2px 6px; }
.is-hbtn { position: relative; font: inherit; font-size: 12px; height: 26px; min-width: 26px; padding: 0 8px; border-radius: 4px; border: 1px solid var(--is-line); background: transparent; color: var(--is-fg); cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 5px; flex: 0 0 auto; }
.is-hbtn:hover { background: var(--is-hover); }
.is-hbtn[aria-expanded=true] { border-color: var(--is-accent); }
.is-hbtn.is-fx { width: 100%; margin: 2px 0 4px; border-color: var(--is-accent); font-weight: 600; }
.is-hbtn.is-icon { font-weight: 700; font-size: 15px; line-height: 1; }
.is-badge { background: var(--is-accent); color: #fff; border-radius: 8px; min-width: 16px; height: 16px; line-height: 16px; font-size: 10.5px; text-align: center; padding: 0 4px; font-weight: 700; }
.is-filter { flex: 0 0 auto; }
@media (max-width: 700px) { .is-hdr .is-in, .is-hbtn { height: 40px; } .is-hbtn { min-width: 40px; } .is-fchip { line-height: 30px; padding: 0 12px; } }
.is-list { display: flex; flex-direction: column; border: 1px solid var(--is-line); border-radius: 4px; }
.is-item { padding: 6px 8px; border-bottom: 1px solid var(--is-line); display: flex; flex-direction: column; gap: 3px; cursor: pointer; background: transparent; color: inherit; font: inherit; text-align: left; border-left: 0; border-right: 0; border-top: 0; width: 100%; }
.is-item:last-child { border-bottom: 0; }
.is-item:hover { background: var(--is-hover); }
.is-item.sel { background: var(--is-sel); }
.is-item { position: relative; }
.is-t { font-weight: 600; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.is-meta { color: var(--is-dim); font-size: 11px; }
.is-tags { display: flex; gap: 4px; flex-wrap: wrap; }
.is-tag { display: inline-block; padding: 0 7px; border-radius: 9px; font-size: 10.5px; line-height: 16px; border: 1px solid transparent; white-space: nowrap; background: #2a303c; color: #c3ccd8; }
.is-tag.open { background: #4a3a12; color: #ffd37a; } .is-tag.progress { background: #14365c; color: #8cc4ff; } .is-tag.done { background: #16401f; color: #8fe0a0; }
.is-tag.typ { display: inline-flex; align-items: center; gap: 4px; border-color: var(--is-line); background: transparent; color: var(--is-fg); font-weight: 600; }
.is-tag.typ i { width: 9px; height: 9px; border-radius: 50%; border: 1px solid rgba(0,0,0,.5); flex: none; background: #7f7f7f; }
.is-desc { min-height: 54px; resize: vertical; font: inherit; width: 100%; }
.is-tag.high { background: #5a1f1f; color: #ffa5a5; } .is-tag.link { background: #14365c; color: #8cc4ff; } .is-tag.lbl { border-color: var(--is-line); background: transparent; color: var(--is-dim); }
.is-prop { cursor: pointer; }
.is-prop-act { display: flex; gap: 6px; flex-wrap: wrap; }
.is-prop-act button { min-height: 26px; }
.is-prop-snap { width: 100%; max-height: 90px; object-fit: cover; border-radius: 3px; border: 1px solid var(--is-line); background: #0e1218; display: block; }
.is-multi-row { display: flex; flex-direction: column; gap: 3px; padding: 6px 0; border-bottom: 1px solid var(--is-line); }
.is-multi-row .is-h { margin-top: 0; }
.is-multi-val { font-weight: 700; }
.is-multi-val.mixed { color: #ffd37a; font-style: italic; }
.is-empty { color: var(--is-dim); padding: 10px; text-align: center; }
.is-banner { border: 1px solid #8a6a1c; background: #3a2e10; color: #ffe2a0; border-radius: 6px; padding: 8px; display: flex; flex-direction: column; gap: 6px; }
.is-head { display: flex; align-items: center; gap: 6px; }
.is-head .is-title { flex: 1 1 auto; min-width: 0; font-weight: 700; font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.is-h { color: var(--is-dim); font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.04em; margin-top: 4px; }
.is-snap { width: 100%; max-height: 190px; object-fit: contain; border-radius: 4px; border: 1px solid var(--is-line); display: block; background: #0e1218; }
.is-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(112px, 1fr)); gap: 6px; }
.is-card { border: 1px solid var(--is-line); border-radius: 5px; padding: 4px; cursor: pointer; display: flex; flex-direction: column; gap: 3px; background: transparent; color: inherit; font: inherit; text-align: left; }
.is-card:hover { background: var(--is-hover); } .is-card.sel { border-color: var(--is-accent); background: var(--is-sel); }
.is-card img, .is-card .is-nothumb { width: 100%; aspect-ratio: 16 / 10; object-fit: cover; border-radius: 3px; background: #0e1218; display: flex; align-items: center; justify-content: center; color: var(--is-dim); font-size: 10px; }
.is-vp { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; border: 1px solid var(--is-line); border-radius: 4px; padding: 4px 6px; }
.is-comment { border-left: 2px solid var(--is-line); padding: 1px 0 1px 7px; }
.is-comment .who { color: var(--is-dim); font-size: 10.5px; }
.is-mk { padding: 4px 6px; border-bottom: 1px solid var(--is-line); display: flex; flex-direction: column; gap: 3px; cursor: pointer; }
.is-mk:last-child { border-bottom: 0; } .is-mk:hover { background: var(--is-hover); } .is-mk.sel { background: var(--is-sel); }
.is-mk-h { display: flex; gap: 6px; align-items: center; }
.is-num { min-width: 22px; height: 22px; border-radius: 11px; display: inline-flex; align-items: center; justify-content: center; font-weight: 700; font-size: 11px; color: #fff; padding: 0 4px; flex: none; }
.is-x { border: 0; background: transparent; color: var(--is-dim); cursor: pointer; font-size: 16px; line-height: 1; padding: 0 4px; margin-left: auto; }
.is-x:hover { color: #ff8a8a; }
.is-legacy { border: 1px dashed var(--is-line); border-radius: 5px; padding: 6px; display: flex; flex-direction: column; gap: 4px; color: var(--is-dim); }
.is-confirm { border: 1px solid #8a3a3a; background: #3a1a1a; border-radius: 6px; padding: 8px; display: flex; flex-direction: column; gap: 6px; }
.is-other { border: 1px solid var(--is-line); border-radius: 5px; } .is-other > summary { cursor: pointer; padding: 6px 8px; font-weight: 600; color: var(--is-dim); }
.is-other[open] > summary { border-bottom: 1px solid var(--is-line); }
.is-other-model { padding: 6px 8px; display: flex; flex-direction: column; gap: 4px; border-bottom: 1px solid var(--is-line); } .is-other-model:last-child { border-bottom: 0; }
.is-linked { border: 1px solid var(--is-line); border-radius: 5px; } .is-linked > summary { cursor: pointer; padding: 6px 8px; font-weight: 600; color: var(--is-dim); }
.is-linked[open] > summary { border-bottom: 1px solid var(--is-line); }
.is-linked-el { padding: 4px 8px; border-bottom: 1px solid var(--is-line); } .is-linked-el:last-child { border-bottom: 0; }
.is-linked-el > summary { cursor: pointer; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.is-linked-rows { display: grid; grid-template-columns: minmax(60px, 40%) 1fr; gap: 1px 8px; margin: 3px 0; max-height: 150px; overflow-y: auto; }
.is-linked-rows dt { color: var(--is-dim); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .is-linked-rows dd { margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.is-status { color: var(--is-dim); font-size: 11px; min-height: 14px; }
.is-two { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
.is-two.is-three { grid-template-columns: repeat(3, minmax(0, 1fr)); }
@media (max-width: 700px) { .is-two.is-three { grid-template-columns: 1fr 1fr; } }
.is-lbl { color: var(--is-dim); font-size: 10.5px; display: flex; flex-direction: column; gap: 2px; }
.is-root.is-drop::after { content: 'Drop a BCF, PDF or JSON file to open'; position: absolute; inset: 0; background: rgba(31,74,122,0.85); display: flex; align-items: center; justify-content: center; font-size: 14px; border: 2px dashed var(--is-accent); text-align: center; padding: 12px; }
`;

function ensureStyles(): void {
  if (document.getElementById(STYLE_ID)) return;
  const s = document.createElement('style');
  s.id = STYLE_ID;
  s.textContent = CSS;
  document.head.appendChild(s);
}

function when(s: string | undefined): string {
  if (!s) return '';
  const d = new Date(s);
  return Number.isNaN(d.getTime()) ? s : d.toLocaleString();
}

function statusClass(s: string): string {
  if (!isOpenStatus(s)) return 'done';
  return /progress|review|active/i.test(s) ? 'progress' : 'open';
}

function priorityClass(p: string): string {
  return /high|critical|urgent|major/i.test(p) ? 'high' : '';
}

const tag = (text: string, cls = ''): HTMLSpanElement => el('span', `is-tag ${cls}`.trim(), undefined, text);

export interface IssuesPanel {
  root: HTMLElement;
  render(): void;
  dispose(): void;
}

/** Build the panel into `host`. */
export function buildIssuesPanel(host: HTMLElement, c: IssuesController, mode: 'issues' | 'views' | 'detail' = 'issues', opts: { active?: () => boolean } = {}): IssuesPanel {
  ensureStyles();
  const root = el('div', 'is-root');
  root.id = mode === 'issues' ? 'issues-panel' : mode === 'detail' ? 'issue-detail-panel' : 'views-drawings';
  root.setAttribute('data-help-key', mode === 'issues' ? 'Issues panel' : mode === 'detail' ? 'Right sidebar/Issue details' : 'Views panel/Drawings');
  if (mode === 'views') root.classList.add('is-embedded');
  host.appendChild(root);
  const urls = new Map<string, { sig: string; url: string }>();
  const drafts = new Map<string, string>();
  let otherOpen = false;
  let linkedOpen = false; // the Linked elements group of an issue
  let stale = false; // detail mode: a change came while the panel was not on screen
  let raiseTarget = ''; // '' = a new issue
  let bannerDismissed = false;
  let filterOpen = false; // the Filter section under the header
  let includePrivate = false; // opt-in for the next BCF export; not kept
  let addingType = ''; // the guid of the issue whose "Add type…" box is open
  const ADD_TYPE = '\u0000add-type';
  let page: PageSize = 'A4';
  const bcf = c.bcf;
  const mk = c.markup;
  // A text box that commits on blur (title, assignee, due date, author) must not rebuild the panel under the click that moves the
  // focus away from it: its change runs `silently`, and the panel only refreshes the status line.
  let hold = 0;
  const silently = (fn: () => void): void => {
    hold++;
    try { fn(); } finally { hold--; }
  };
  const arm = (b: HTMLButtonElement, label: string, run: () => void): void => {
    b.addEventListener('click', () => {
      if (b.dataset['arm'] === '1') run();
      else {
        b.dataset['arm'] = '1';
        b.textContent = 'Click again to confirm';
        setTimeout(() => { b.dataset['arm'] = ''; b.textContent = label; }, 2500);
      }
    });
  };
  const act = (b: HTMLButtonElement, name: string): HTMLButtonElement => {
    b.setAttribute('data-act', name);
    return b;
  };
  const fail = (e: unknown): void => mk.setStatus(e instanceof Error ? e.message : String(e));
  const input = (cls: string, attrs: Record<string, string>, value = ''): HTMLInputElement => {
    const i = el('input', cls, attrs);
    i.value = value;
    i.addEventListener('keydown', (e) => e.stopPropagation());
    return i;
  };
  const draft = (key: string, e: HTMLInputElement | HTMLTextAreaElement): void => {
    e.setAttribute('data-keep', key);
    const have = drafts.get(key);
    if (have !== undefined) e.value = have;
    e.addEventListener('input', () => drafts.set(key, e.value));
  };

  // ---------------------------------------------------------------- the burned snapshot of an issue viewpoint
  async function markedSnapshot(t: BcfTopic, ref: BcfViewpointRef, img: HTMLImageElement): Promise<void> {
    const sig = JSON.stringify([t.pin, ref.annotations, bcf.pinNumber(t), bcf.units]);
    const have = urls.get(ref.guid);
    if (have?.sig === sig) { img.src = have.url; return; }
    const bytes = await bcf.composeSnapshot(t, ref);
    if (!bytes || !img.isConnected) return;
    if (have) URL.revokeObjectURL(have.url);
    const url = URL.createObjectURL(new Blob([bytes as Uint8Array<ArrayBuffer>], { type: ref.snapshotMime ?? 'image/png' }));
    urls.set(ref.guid, { sig, url });
    img.src = url;
  }
  const rawSnapshot = (ref: BcfViewpointRef): string => {
    const k = `raw-${ref.guid}`;
    let u = urls.get(k);
    if (!u) {
      u = { sig: '', url: URL.createObjectURL(new Blob([ref.snapshot as Uint8Array<ArrayBuffer>], { type: ref.snapshotMime ?? 'image/png' })) };
      urls.set(k, u);
    }
    return u.url;
  };

  // ---------------------------------------------------------------- pieces

  function banner(): HTMLElement | null {
    const n = c.legacy().length;
    if (!n || bannerDismissed) return null;
    const b = el('div', 'is-banner', { 'data-banner': 'migrate', role: 'status' });
    b.appendChild(el('div', undefined, { 'data-banner-text': '' }, `${n} view${n === 1 ? ' has' : 's have'} comments or a status. Make ${n === 1 ? 'an issue of it' : 'issues of them'}?`));
    const yes = act(button('Yes, make issues', () => { void c.migrateLegacy(); }, { primary: true, title: 'Make an issue of each view, moving its comments and status. The issue points at the view.' }), 'migrate');
    const no = act(button('Not now', () => { bannerDismissed = true; c.emit(); }, { title: 'Keep the comments and status on the views, read-only' }), 'migrate-later');
    b.appendChild(row(yes, no));
    return b;
  }

  function filterRow(withChips: boolean): HTMLElement[] {
    const out: HTMLElement[] = [];
    const q = input('is-in', { type: 'search', placeholder: 'Search title, description, comments', 'aria-label': 'Search', 'data-keep': 'query', 'data-field': 'query' }, c.query);
    q.addEventListener('input', () => { c.query = q.value; c.emit(); });
    out.push(q);
    if (withChips) {
      const chips = el('div', 'is-chips', { 'data-chips': 'status', role: 'group', 'aria-label': 'Status' });
      const n = (f: StatusFilter): number => (f === 'all' ? bcf.currentTopics.length : bcf.currentTopics.filter((t) => isOpenStatus(t.topicStatus) === (f === 'open')).length);
      for (const [f, label] of [['all', 'All'], ['open', 'Open'], ['closed', 'Closed']] as const) {
        const b = el('button', 'is-fchip', { type: 'button', 'data-status-filter': f, 'aria-pressed': String(c.statusFilter === f) }, `${label} ${n(f)}`);
        b.addEventListener('click', () => { c.statusFilter = f; c.emit(); });
        chips.appendChild(b);
      }
      const np = c.pendingProposals().length;
      if (np > 0) {
        const b = el('button', 'is-fchip', { type: 'button', 'data-proposed-filter': '', 'aria-pressed': String(c.showProposed), 'data-help-key': 'Issues panel/Agent proposals' }, `Proposed by agent (${np})`);
        b.addEventListener('click', () => { c.showProposed = !c.showProposed; c.emit(); });
        chips.appendChild(b);
      }
      out.push(chips);
    }
    return out;
  }

  function otherGroup<T>(groups: Array<{ label: string; key: string; items: T[] }>, line: (item: T) => HTMLElement): HTMLElement | null {
    if (!groups.length) return null;
    const n = groups.reduce((a, g) => a + g.items.length, 0);
    const det = el('details', 'is-other', { 'data-other-models': String(n) });
    det.open = otherOpen;
    det.addEventListener('toggle', () => { otherOpen = det.open; });
    det.appendChild(el('summary', undefined, undefined, `Other models (${n})`));
    for (const g of groups) {
      const box = el('div', 'is-other-model', { 'data-model': g.key });
      box.appendChild(el('div', 'is-meta', undefined, `Made on ${g.label}. Hidden on this model.`));
      for (const it of g.items) box.appendChild(line(it));
      det.appendChild(box);
    }
    return det;
  }

  // ---------------------------------------------------------------- issues list

  /** The "Proposed by agent" segment: the staged proposals with Accept and Discard each, and for all. */
  function proposalsList(): HTMLElement[] {
    const out: HTMLElement[] = [];
    const svc = c.proposals;
    const list = c.pendingProposals();
    if (!svc || !list.length) return out;
    out.push(el('div', 'is-meta', undefined, 'The agent proposed these. They are not issues of the project until you accept them.'));
    const bar = row(
      act(button('Accept all', () => { svc.acceptAll(); }, { primary: true, title: 'Make an issue of every proposal (label agent, status Draft)' }), 'proposal-accept-all'),
      act(button('Discard all', () => { svc.discardAll(); }, { title: 'Drop every proposal' }), 'proposal-discard-all'),
    );
    out.push(bar);
    const box = el('div', 'is-list', { 'data-proposal-list': '' });
    for (const p of [...list].reverse()) {
      const t = p.topic;
      const item = el('div', 'is-item is-prop', { role: 'button', tabindex: '0', 'data-proposal': p.id, 'data-help-key': 'Issues panel/Agent proposals' });
      item.appendChild(el('div', 'is-t', undefined, t.title));
      const ref = t.viewpoints.find((v) => v.snapshot);
      if (ref) item.appendChild(el('img', 'is-prop-snap', { alt: '', src: rawSnapshot(ref) }));
      if (t.description) item.appendChild(el('div', 'is-meta', undefined, t.description.length > 160 ? `${t.description.slice(0, 160)}...` : t.description));
      const tags = el('div', 'is-tags');
      tags.appendChild(tag('Draft', 'open'));
      if (t.priority) tags.appendChild(tag(t.priority, priorityClass(t.priority)));
      if (p.globalIds.length) tags.appendChild(tag(`${p.globalIds.length} element${p.globalIds.length === 1 ? '' : 's'}`, 'lbl'));
      item.appendChild(tags);
      const acts = el('div', 'is-prop-act');
      const yes = act(button('Accept', () => undefined, { primary: true, title: 'Make this an issue of the project' }), 'proposal-accept');
      yes.addEventListener('click', (e) => { e.stopPropagation(); const g = svc.accept(p.id); if (g) c.bcf.select(g); });
      const no = act(button('Discard', () => undefined, { title: 'Drop this proposal' }), 'proposal-discard');
      no.addEventListener('click', (e) => { e.stopPropagation(); svc.discard(p.id); });
      acts.append(yes, no);
      item.appendChild(acts);
      const open = (): void => {
        const vp = t.viewpoints.find((v) => v.data);
        if (vp) c.bcf.applyViewpoint(t.guid, vp.guid);
        c.markup.emit();
      };
      item.addEventListener('click', open);
      item.addEventListener('keydown', (e) => { if (e.target === item && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); open(); } });
      box.appendChild(item);
    }
    out.push(box);
    return out;
  }

  /** The type of an issue as a badge with the colour its pin has now (the colouring of the pins, by type unless it was changed). */
  function typeBadge(t: BcfTopic): HTMLElement {
    const b = el('span', 'is-tag typ', { 'data-type-badge': t.topicType, title: `Type: ${typeLabel(t.topicType)}` });
    const dot = el('i');
    b.append(dot, document.createTextNode(typeLabel(t.topicType)));
    return b;
  }

  // ---- the compact header: search, Filter, "+" and "⋯"

  /** All / Open / Closed chips of the Filter section. */
  function statusChips(): HTMLElement {
    const chips = el('div', 'is-chips', { 'data-chips': 'status', role: 'group', 'aria-label': 'Status' });
    const n = (f: StatusFilter): number => (f === 'all' ? bcf.currentTopics.length : bcf.currentTopics.filter((t) => isOpenStatus(t.topicStatus) === (f === 'open')).length);
    for (const [f, label] of [['all', 'All'], ['open', 'Open'], ['closed', 'Closed']] as const) {
      const b = el('button', 'is-fchip', { type: 'button', 'data-status-filter': f, 'aria-pressed': String(c.statusFilter === f) }, `${label} ${n(f)}`);
      b.addEventListener('click', () => { c.statusFilter = f; c.emit(); });
      chips.appendChild(b);
    }
    return chips;
  }

  interface MenuEntry { menu: 'plus' | 'more'; order: number; item: MenuItem; run: () => void }

  /** The items of the "+" and "⋯" menus: this file's own and those the field issues plugin adds, in order. */
  function menuEntries(f: FieldSlots): MenuEntry[] {
    const out: MenuEntry[] = [
      { menu: 'plus', order: 0, item: { label: 'New issue', act: 'new', title: 'Capture the current view and make an issue of it' }, run: () => openTopicDialog(bcf, (t) => { c.adoptNewIssue(t); }) },
      { menu: 'more', order: 25, item: { label: 'Open BCF…', act: 'open', title: 'Open a BCF 2.1 or 3.0 file. You can also drop it on the page.' }, run: () => pickBcfFile(bcf) },
    ];
    const exp = (v: '2.1' | '3.0'): MenuEntry => ({ menu: 'more', order: 28, item: { label: `BCF ${v}`, act: `export-list-${v}`, title: `Download every issue as BCF ${v}` }, run: () => { bcf.includePrivate = false; void bcf.download(v); } });
    out.push(exp('2.1'), exp('3.0'));
    const cp = captionPrefs();
    const part = (label: string, key: 'number' | 'id' | 'tags' | 'title'): MenuEntry => ({ menu: 'more', order: 31, item: { label: `Caption: ${label} ${cp.spec[key] ? '✓' : '–'}`, act: `caption-${key}`, title: `Include the ${label.toLowerCase()} in the pin captions` }, run: () => { const spec = { ...cp.spec, [key]: !cp.spec[key] }; setCaptionPrefs({ on: cp.on || captionOn(spec), spec }); c.emit(); } });
    out.push({ menu: 'more', order: 30, item: { label: cp.on ? 'Pin captions: on' : 'Pin captions: off', act: 'caption-toggle', sepBefore: true, title: 'Short text next to the pins in the 3D view and on the plan (number, identifier, tags, title). Never a person.' }, run: () => { setCaptionPrefs({ on: !cp.on && captionOn(cp.spec), spec: cp.spec }); c.emit(); } });
    if (cp.on) out.push(part('Number', 'number'), part('Identifier', 'id'), part('Tags', 'tags'), part('Title', 'title'));
    const n = c.work?.counts();
    const some = !!n && (n.sketches > 0 || n.issues > 0);
    out.push({
      menu: 'more', order: 99,
      item: {
        label: 'Clear all…', act: 'clear-all', danger: true, sepBefore: true, disabled: !some,
        ...(some ? { confirm: `Click again to delete ${n!.sketches} view${n!.sketches === 1 ? '' : 's'} with drawings and ${n!.issues} issue${n!.issues === 1 ? '' : 's'}` } : {}),
        title: 'Delete the drawings of the 3D views and the issues of this model, here and in the copy this browser keeps. The saved views and the sheet drawings stay.',
      },
      run: () => { void c.work?.clear().then(() => c.emit()); },
    });
    for (const k of f.commands()) out.push({ menu: k.menu, order: k.order, item: { label: k.label, act: k.act, ...(k.title ? { title: k.title } : {}), ...(k.disabled ? { disabled: true, title: k.disabled } : {}) }, run: k.run });
    return out.sort((a, b) => a.order - b.order);
  }

  function showMenu(anchor: HTMLElement, which: 'plus' | 'more', f: FieldSlots): void {
    const all = menuEntries(f).filter((e) => e.menu === which);
    const items: MenuItem[] = [];
    const exports = all.filter((e) => e.item.act.startsWith('export-list-'));
    for (const e of all) {
      if (e.item.act.startsWith('export-list-')) {
        if (e === exports[0]) items.push({ label: 'Export BCF ▸', act: '', sub: exports.map((x) => x.item) });
        continue;
      }
      items.push(e.item);
    }
    openMenu({
      at: anchor, items, label: which === 'plus' ? 'Add issues' : 'More', returnFocus: anchor,
      onPick: (act) => { all.find((e) => e.item.act === act)?.run(); },
    });
  }

  function header(f: FieldSlots): HTMLElement {
    const hdr = el('div', 'is-hdr', { 'data-issues-header': '', 'data-field-bar': '' });
    const q = input('is-in', { type: 'search', placeholder: 'Search issues', 'aria-label': 'Search', 'data-keep': 'query', 'data-field': 'query' }, c.query);
    q.addEventListener('input', () => { c.query = q.value; c.emit(); });
    const nf = f.filterCount() + (c.statusFilter !== 'all' ? 1 : 0);
    const fb = el('button', 'is-hbtn', { type: 'button', 'data-act': 'fi-filter', 'aria-expanded': String(filterOpen), 'aria-label': nf ? `Filter, ${nf} active` : 'Filter', title: 'Filter by status, type, level, properties or a query', 'data-keep': 'fi-filter-btn' }, 'Filter');
    if (nf) fb.appendChild(el('span', 'is-badge', { 'data-fi-filter-count': String(nf) }, String(nf)));
    fb.addEventListener('click', () => { filterOpen = !filterOpen; c.emit(); });
    const plus = el('button', 'is-hbtn is-icon', { type: 'button', 'data-act': 'fi-menu-plus', 'aria-haspopup': 'menu', 'aria-label': 'Add issues', title: 'New issue, Quick create, Bulk create, Import issues', 'data-keep': 'fi-plus-btn' }, '+');
    plus.addEventListener('click', () => showMenu(plus, 'plus', f));
    const more = el('button', 'is-hbtn is-icon', { type: 'button', 'data-act': 'fi-menu-more', 'aria-haspopup': 'menu', 'aria-label': 'More', title: 'Templates, Partitions, exports, select issues, save the filter, clear all', 'data-keep': 'fi-more-btn' }, '⋯');
    more.addEventListener('click', () => showMenu(more, 'more', f));
    const cam = el('button', 'is-hbtn is-icon', { type: 'button', 'data-act': 'fi-camera', 'aria-label': 'Take a photo', title: 'Take or choose a photo, then add it to an issue or start a new one', 'data-keep': 'fi-camera-btn' }, '\u{1F4F7}');
    cam.addEventListener('click', () => { (window as unknown as { __xrayPhotos?: { ui?: { chooser(): void } } }).__xrayPhotos?.ui?.chooser(); });
    hdr.append(q, fb, plus, cam, more);
    return hdr;
  }

  /** The way to the field export, in the list header area: always one tap away, and says how many issues are selected. */
  function exportRow(): HTMLElement {
    const n = window.__xrayField?.picked().length ?? 0;
    const b = el('button', 'is-hbtn is-fx', { type: 'button', 'data-act': 'fi-export-field-btn', 'data-keep': 'fi-export-btn', title: 'An interactive page (plan, 3D, GPS, compass) or PDF sheets of the selected or shown issues, for people on site' }, n ? `Export ${n} selected for the field…` : 'Export for the field…');
    b.addEventListener('click', () => { void window.__xrayField?.exportField(); });
    return b;
  }

  function issuesList(): HTMLElement[] {
    const f = c.field;
    if (!f) return plainList();
    const out: HTMLElement[] = [header(f), exportRow()];
    const np = c.pendingProposals().length;
    if (np > 0) {
      const b = el('button', 'is-fchip', { type: 'button', 'data-proposed-filter': '', 'aria-pressed': String(c.showProposed), 'data-help-key': 'Issues panel/Agent proposals' }, `Proposed by agent (${np})`);
      b.addEventListener('click', () => { c.showProposed = !c.showProposed; c.emit(); });
      out.push(b);
    }
    if (filterOpen) {
      const sec = el('div', 'fi-form is-filter', { 'data-fi-filter-section': '' });
      sec.append(statusChips(), ...f.filterBody());
      out.push(sec);
    }
    out.push(...f.forms(), ...f.notes());
    const gb = f.groupBar();
    if (gb) out.push(gb);
    const pins = f.pinsRow();
    if (pins) out.push(pins);
    if (c.showProposed && !np) c.showProposed = false;
    if (c.showProposed) {
      out.push(...proposalsList());
      return out;
    }
    out.push(f.tree(c.visibleIssues({ hidden: true }), bcf.currentTopics.length ? 'No issue matches the filter.' : 'No issues for this model. Press + to make one or import a list.'));
    out.push(...listFoot());
    return out;
  }

  /** The report block under the list. Issues of other models are not listed: they come back when that model is open. */
  function listFoot(): HTMLElement[] {
    return [buildReportBlock(c)];
  }

  /** The list without the field issues plugin: two buttons, search, status chips and one line per issue. */
  function plainList(): HTMLElement[] {
    const out: HTMLElement[] = [];
    out.push(row(
      act(button('New issue', () => openTopicDialog(bcf, (t) => { c.adoptNewIssue(t); }), { primary: true, title: 'Capture the current view and make an issue of it' }), 'new'),
      act(button('Open BCF', () => pickBcfFile(bcf), { title: 'Open a BCF 2.1 or 3.0 file. You can also drop it on the page.' }), 'open'),
    ));
    out.push(...filterRow(true));
    if (c.showProposed && !c.pendingProposals().length) c.showProposed = false;
    if (c.showProposed) {
      out.push(...proposalsList());
      return out;
    }
    const shown = c.visibleIssues();
    if (!shown.length) out.push(el('div', 'is-empty', undefined, bcf.currentTopics.length ? 'No issue matches the filter.' : 'No issues for this model. Open a BCF file, press New issue, or make an issue of a view in the Views tab.'));
    else {
      const list = el('div', 'is-list', { 'data-issue-list': '' });
      for (const t of shown) {
        const it = el('button', `is-item${(c.detail?.kind === 'issue' && c.detail.id === t.guid) || bcf.selectedTopic === t.guid ? ' sel' : ''}`, { type: 'button', 'data-issue': t.guid });
        it.appendChild(el('div', 'is-t', undefined, t.title));
        const tags = el('div', 'is-tags');
        if (t.topicType) tags.appendChild(typeBadge(t));
        if (t.topicStatus) tags.appendChild(tag(t.topicStatus, statusClass(t.topicStatus)));
        if (t.priority) tags.appendChild(tag(t.priority, priorityClass(t.priority)));
        it.appendChild(tags);
        it.addEventListener('click', () => c.openIssue(t.guid));
        list.appendChild(it);
      }
      out.push(list);
    }
    out.push(...listFoot());
    return out;
  }

  // ---------------------------------------------------------------- issue detail

  /** Several issues picked: the shared values, and one control per field to set it on all of them. */
  function multiSummary(topics: BcfTopic[]): HTMLElement[] {
    const ext = bcf.project.extensions;
    const uniq = (...l: Array<Array<string | undefined>>): string[] => [...new Set(l.flat().filter((x): x is string => !!x))];
    const options: Record<SummaryKey, string[]> = {
      status: uniq(DEFAULT_STATUSES, ext.topicStatuses, bcf.currentTopics.map((x) => x.topicStatus)),
      priority: uniq(DEFAULT_PRIORITIES, ext.priorities, bcf.currentTopics.map((x) => x.priority)),
      type: uniq(DEFAULT_TYPES, ext.topicTypes, bcf.currentTopics.map((x) => x.topicType)),
      assignee: uniq(ext.users, bcf.currentTopics.map((x) => x.assignedTo)),
    };
    const guids = topics.map((t) => t.guid);
    return buildMultiSummary(topics, {
      options: (k) => options[k],
      set: (k, v) => { void window.__xrayField?.setFields(guids, { [FIELD_NAME[k]]: v }); },
      clear: () => { window.__xrayField?.pick([], 'replace'); },
    });
  }

  function issueDetail(t: BcfTopic): HTMLElement[] {
    const out: HTMLElement[] = [];
    const docked = mode === 'detail';
    const back = docked ? null : act(button('‹ Issues', () => { c.detail = null; c.emit(); }, { title: 'Back to the list' }), 'back');
    const head = el('div', 'is-head');
    if (back) head.appendChild(back);
    head.appendChild(el('div', 'is-title', { 'data-issue-title': '' }, t.title));
    out.push(head);
    const first = t.viewpoints.find((v) => v.snapshot);
    if (first?.snapshot) {
      const img = el('img', 'is-snap', { alt: 'Snapshot of the issue view', draggable: 'false' });
      img.src = rawSnapshot(first);
      out.push(img);
      if (first.annotations?.length) void markedSnapshot(t, first, img);
    }
    // status, priority
    const stSel = el('select', 'is-in', { 'aria-label': 'Status', 'data-field': 'status' });
    const statuses = [...new Set([...DEFAULT_STATUSES, ...bcf.project.extensions.topicStatuses, ...bcf.currentTopics.map((x) => x.topicStatus), t.topicStatus].filter(Boolean))];
    for (const s of statuses) stSel.appendChild(el('option', undefined, { value: s }, s));
    stSel.value = t.topicStatus;
    stSel.addEventListener('change', () => bcf.setTopicStatus(t.guid, stSel.value));
    const prSel = el('select', 'is-in', { 'aria-label': 'Priority', 'data-field': 'priority' });
    prSel.appendChild(el('option', undefined, { value: '' }, 'No priority'));
    for (const p of [...new Set([...DEFAULT_PRIORITIES, ...bcf.project.extensions.priorities, t.priority ?? ''].filter(Boolean))]) prSel.appendChild(el('option', undefined, { value: p }, p));
    prSel.value = t.priority ?? '';
    prSel.addEventListener('change', () => bcf.setTopicFields(t.guid, { priority: prSel.value }));
    const typeSel = el('select', 'is-in', { 'aria-label': 'Type', 'data-field': 'type' });
    const types = [...new Set([...DEFAULT_TYPES, ...bcf.project.extensions.topicTypes, ...bcf.currentTopics.map((x) => x.topicType), t.topicType].filter(Boolean))];
    for (const [ty, text] of typeOptions(types)) typeSel.appendChild(el('option', undefined, { value: ty }, text));
    typeSel.appendChild(el('option', undefined, { value: ADD_TYPE }, 'Add type…'));
    typeSel.value = optionOf(types, t.topicType) || types[0] || '';
    typeSel.addEventListener('change', () => {
      if (typeSel.value === ADD_TYPE) { addingType = t.guid; c.emit(); }
      else bcf.setTopicFields(t.guid, { topicType: typeSel.value });
    });
    const three = el('div', 'is-two is-three');
    three.append(labelled('Type', typeSel), labelled('Status', stSel), labelled('Priority', prSel));
    out.push(three);
    // the photos sit right under the title, type, status and priority: on a phone they must not be a long scroll away
    if (c.photos) out.push(c.photos.strip(t));
    if (addingType === t.guid) {
      const nt = input('is-in', { type: 'text', placeholder: 'New type, such as Snag', 'aria-label': 'New type', 'data-keep': `newtype-${t.guid}`, 'data-field': 'new-type', maxlength: '80' });
      const addIt = act(button('Add type', () => { if (nt.value.trim()) { addingType = ''; bcf.setTopicFields(t.guid, { topicType: nt.value }); } }, { primary: true }), 'type-add');
      nt.addEventListener('keydown', (e) => { if (e.key === 'Enter' && nt.value.trim()) addIt.click(); });
      out.push(row(nt, addIt, act(button('Cancel', () => { addingType = ''; c.emit(); }), 'type-cancel')));
    }
    const descBox = el('textarea', 'is-in is-desc', { rows: '3', placeholder: 'Description', 'aria-label': 'Description', 'data-keep': `desc-${t.guid}`, 'data-field': 'description' });
    descBox.value = t.description ?? '';
    descBox.addEventListener('keydown', (e) => e.stopPropagation());
    descBox.addEventListener('change', () => silently(() => bcf.setTopicFields(t.guid, { description: descBox.value })));
    out.push(labelled('Description', descBox));
    const asg = input('is-in', { type: 'text', placeholder: 'Assigned to', 'aria-label': 'Assignee', 'data-field': 'assignee' }, t.assignedTo ?? '');
    asg.addEventListener('change', () => silently(() => bcf.setTopicFields(t.guid, { assignedTo: asg.value })));
    const due = input('is-in', { type: 'date', 'aria-label': 'Due date', 'data-field': 'due' }, (t.dueDate ?? '').slice(0, 10));
    due.addEventListener('change', () => silently(() => bcf.setTopicFields(t.guid, { dueDate: due.value })));
    const two2 = el('div', 'is-two');
    two2.append(labelled('Assignee', asg), labelled('Due', due));
    out.push(two2);
    const tags = el('div', 'is-tags');
    for (const l of t.labels) tags.appendChild(tag(l, 'lbl'));
    out.push(tags);
    if (c.field) out.push(...c.field.detail(t));
    const linked = linkedElements(t);
    if (linked) out.push(linked);

    // views = viewpoints
    out.push(el('div', 'is-h', undefined, `Views (${t.viewpoints.filter((v) => !v.derived).length})`));
    t.viewpoints.forEach((v, i) => {
      if (v.derived) {
        // A Plan or Section written beside the viewpoint of a view: a version of that view, so no drawings of its own.
        const d = el('div', 'is-vp', { 'data-viewpoint': v.guid, 'data-derived': v.derived.kind });
        d.appendChild(el('span', 'is-t', undefined, v.derived.kind === 'plan' ? 'Plan (derived)' : 'Section (derived)'));
        d.appendChild(act(button('Apply', () => { c.applyViewpoint(t, v); }, { title: 'Apply this derived view: an orthographic camera with its clip planes' }), 'apply'));
        const dc = act(button('Clear', () => { bcf.clearViewpoint(); }, { title: 'Undo what the viewpoint changed' }), 'clear');
        dc.disabled = bcf.applied?.viewpoint !== v.guid;
        d.appendChild(dc);
        out.push(d);
        return;
      }
      const s = c.viewpointSketch(v);
      const r = el('div', 'is-vp', { 'data-viewpoint': v.guid });
      const pic = s?.thumb ?? (v.snapshot ? rawSnapshot(v) : '');
      if (pic) r.appendChild(el('img', 'is-vthumb', { src: pic, alt: '', draggable: 'false' }));
      r.appendChild(el('span', 'is-t', undefined, s ? s.title : `View ${i + 1}`));
      const apply = act(button('Apply', () => { c.applyViewpoint(t, v); }, { title: 'Apply this view' }), 'apply');
      apply.disabled = !v.data && !s;
      r.appendChild(apply);
      const clr = act(button('Clear', () => { bcf.clearViewpoint(); }, { title: 'Undo what the view changed: the elements it hid, its colours and its clip planes' }), 'clear');
      clr.disabled = bcf.applied?.viewpoint !== v.guid;
      r.appendChild(clr);
      const canDraw = !!s || !!bcf.shapeView(v);
      const edit = act(button('Edit drawings', () => { c.editViewpoint(t, v); }, { primary: true, title: s ? 'Apply the view and draw on it' : 'Apply the view and draw on it: it joins the Views list' }), 'edit-drawing');
      edit.disabled = !canDraw;
      r.appendChild(edit);
      if (s) r.appendChild(act(button('Open in Views', () => { c.openView(s.id); }, { title: 'Show the view in the Views tab' }), 'open-sketch'));
      else if (v.annotations?.length) r.appendChild(el('span', 'is-meta', undefined, `${v.annotations.length} drawing${v.annotations.length === 1 ? '' : 's'} not editable`));
      r.appendChild(el('span', 'is-meta', { 'data-vp-count': '' }, s ? `${s.markups.length} drawing${s.markups.length === 1 ? '' : 's'}` : v.problem ?? ''));
      out.push(r);
      if (s && c.views.tied(s)) out.push(viewSwitchRow(s));
    });
    const addVp = act(button('Add current view', () => {
      void (async () => {
        try {
          const s = c.viewsHost ? await c.viewsHost.saveCurrent(`${t.title} (view ${t.viewpoints.length + 1})`) : mk.newSet(`${t.title} (view ${t.viewpoints.length + 1})`);
          await c.raise(s.id, { topic: t.guid });
        } catch (e) { fail(e); }
      })();
    }, { title: 'Save the current view and add it to this issue' }), 'add-sketch');
    addVp.disabled = !mk.loaded;
    const pin = act(button('Place pin', () => { window.__xrayBcf?.startPlacement('pin', t.guid); }, { title: 'Click the model to pin this issue' }), 'place-pin');
    const rmPin = t.pin ? act(button('Remove pin', () => bcf.setPin(t.guid, null), { title: 'Remove the pin of this issue' }), 'remove-pin') : null;
    out.push(row(addVp, pin, rmPin));

    // comments and history
    out.push(el('div', 'is-h', undefined, `Comments (${t.comments.length})`));
    for (const cm of t.comments) {
      const box = el('div', 'is-comment', { 'data-comment': cm.guid });
      box.appendChild(el('div', 'who', undefined, `${cm.author || 'unknown'} · ${when(cm.date)}`));
      box.appendChild(el('div', undefined, undefined, cm.text));
      out.push(box);
    }
    const ta = el('textarea', 'is-in', { rows: '2', placeholder: 'Add a comment', 'aria-label': 'Comment', 'data-bcf-comment': '', 'data-field': 'comment' });
    ta.addEventListener('keydown', (e) => e.stopPropagation());
    draft(`comment-${t.guid}`, ta);
    out.push(ta);
    out.push(row(act(button('Add comment', () => {
      if (!ta.value.trim()) return;
      bcf.addComment(t.guid, ta.value);
      drafts.delete(`comment-${t.guid}`);
    }, { title: 'Add the comment, as the author named below' }), 'comment')));
    out.push(el('div', 'is-h', undefined, 'History'));
    const hist = el('div', 'is-meta', { 'data-history': '' });
    const lines = [`Created by ${t.creationAuthor || 'unknown'}, ${when(t.creationDate)}`];
    for (const cm of t.comments) lines.push(`${cm.author || 'unknown'} commented, ${when(cm.date)}`);
    if (t.modifiedDate) lines.push(`Last changed by ${t.modifiedAuthor || 'unknown'}, ${when(t.modifiedDate)}`);
    for (const l of lines) hist.appendChild(el('div', undefined, undefined, l));
    out.push(hist);

    // export
    out.push(el('div', 'is-h', undefined, 'Export'));
    const del = act(button('Delete issue', () => undefined, { title: 'Remove this issue. Its views stay.' }), 'delete-issue');
    arm(del, 'Delete issue', () => c.deleteIssue(t.guid));
    const incl = el('input', undefined, { type: 'checkbox', 'data-field': 'include-private' });
    incl.checked = includePrivate;
    incl.addEventListener('change', () => { includePrivate = incl.checked; });
    const exportBcf = (v: '2.1' | '3.0'): void => {
      bcf.includePrivate = includePrivate;
      void bcf.download(v).finally(() => { bcf.includePrivate = false; });
    };
    out.push(row(
      act(button('Export BCF 2.1', () => exportBcf('2.1'), { title: 'Download every issue as BCF 2.1' }), 'export-2.1'),
      act(button('Export BCF 3.0', () => exportBcf('3.0'), { title: 'Download every issue as BCF 3.0' }), 'export-3.0'),
      del,
    ));
    const lbl = el('label', 'is-meta');
    lbl.append(incl, document.createTextNode(' Include private properties'));
    out.push(lbl, el('div', 'is-meta', undefined, 'Off by default. When on, private values leave the viewer in the exported zip.'));
    return out;
  }

  /** "Linked elements (n)": the elements the issue points at, each with its properties and a Select button. Null when none is in the model. */
  function linkedElements(t: BcfTopic): HTMLElement | null {
    const model = c.app.loaded ? c.app.controller.model : null;
    if (!model) return null;
    const found: Array<{ id: number; guid: string }> = [];
    for (const g of topicTargets(t)) {
      const id = model.byGlobalId.get(g) ?? model.byGlobalId.get(g.replace(/~\d+$/, ''));
      if (id !== undefined && model.elements[id]) found.push({ id, guid: g });
    }
    if (!found.length) return null;
    const det = el('details', 'is-linked', { 'data-linked-elements': String(found.length) });
    det.open = linkedOpen;
    det.addEventListener('toggle', () => { linkedOpen = det.open; });
    det.appendChild(el('summary', undefined, undefined, `Linked elements (${found.length})`));
    for (const f of found.slice(0, 12)) {
      const e = model.elements[f.id]!;
      const one = el('details', 'is-linked-el', { 'data-linked-element': f.guid });
      one.appendChild(el('summary', undefined, undefined, `${e.name?.trim() || e.ifcClass} (${e.ifcClass})`));
      one.addEventListener('toggle', () => {
        if (!one.open || one.querySelector('.is-linked-rows')) return;
        const dl = el('dl', 'is-linked-rows');
        const rows = propRowsOf(e.globalId)?.rows ?? [['GlobalId', e.globalId], ['Class', e.ifcClass]];
        for (const [k, v] of rows.slice(0, 30)) {
          dl.appendChild(el('dt', undefined, { title: k }, k));
          dl.appendChild(el('dd', undefined, { title: String(v) }, String(v)));
        }
        one.appendChild(dl);
        one.appendChild(row(act(button('Select', () => { c.app.selectIds([f.id]); }, { title: 'Select this element: the Properties tab shows its properties' }), 'select-linked')));
      });
      det.appendChild(one);
    }
    if (found.length > 12) det.appendChild(el('div', 'is-meta', undefined, `${found.length - 12} more not shown`));
    return det;
  }

  /** `View: 3D · Plan · Section` for a view whose drawings are tied to a 3D construct. */
  function viewSwitchRow(set: MarkupSet): HTMLElement {
    const row = buildViewSwitch({ mode: () => c.views.mode(set), apply: (m) => { if (!c.views.apply(set.id, m)) mk.setStatus('This view needs the model its drawings are tied to'); } }, { labelled: true, helpKey: 'Issues panel/View switch' });
    row.setAttribute('data-view-switch-row', set.id);
    return row;
  }

  function labelled(label: string, control: HTMLElement): HTMLElement {
    const l = el('label', 'is-lbl');
    l.append(el('span', undefined, undefined, label), control);
    return l;
  }

  // ---------------------------------------------------------------- the drawings part of the Views tab

  /** `Open file` and "Other models (n)": what the Views list does not hold. */
  function viewsExtras(): HTMLElement[] {
    const out: HTMLElement[] = [];
    out.push(row(
      act(button('Open file', () => pickMarkupFile(mk), { title: 'Open a PDF or JSON file with views and drawings. You can also drop it on the page.' }), 'open-file'),
    ));
    const other = otherGroup(
      mk.otherModels().map((g) => ({ label: g.label, key: g.key, items: g.items })),
      (s) => {
        const line = el('div', 'is-other-set', { 'data-other-set': s.id });
        line.appendChild(el('div', 'is-t', undefined, `${s.title} (${s.markups.length} drawing${s.markups.length === 1 ? '' : 's'})`));
        const del = act(button('Delete view', () => undefined, { title: 'Remove this view from the session' }), 'other-delete');
        arm(del, 'Delete view', () => mk.deleteSet(s.id));
        line.appendChild(row(
          act(button('Open', () => { mk.openOther(s.id); }, { title: 'Show this view on this model. It may not fit: its targets are not here.' }), 'other-open'),
          act(button('Move to this model', () => { mk.moveToModel(s.id); }, { title: 'Make this view belong to the loaded model and attach its drawings again' }), 'other-move'),
          del,
        ));
        return line;
      },
    );
    if (other) out.push(other);
    return out;
  }

  // ---------------------------------------------------------------- view detail (a view that has a drawing layer)

  function viewDetail(set: MarkupSet): HTMLElement[] {
    const out: HTMLElement[] = [];
    const head = el('div', 'is-head');
    head.append(act(button('‹ Views', () => { c.detail = null; c.emit(); }, { title: 'Back to the list' }), 'back'));
    out.push(head);
    if (set.thumb) out.push(el('img', 'is-snap', { src: set.thumb, alt: 'Thumbnail of the view', draggable: 'false' }));
    const title = input('is-in', { type: 'text', 'aria-label': 'View title', 'data-keep': 'title', 'data-field': 'title' }, set.title);
    title.addEventListener('change', () => silently(() => { mk.renameSet(set.id, title.value); c.viewsHost?.renamed(set.id, set.title); }));
    out.push(title);
    if (c.views.tied(set)) out.push(viewSwitchRow(set)); // near the top: the sheet of a phone scrolls
    const note = input('is-in', { type: 'text', maxlength: '400', placeholder: 'One-line note', 'aria-label': 'View note', 'data-keep': 'note', 'data-field': 'note' }, set.note ?? '');
    note.addEventListener('input', () => mk.setNote(set.id, note.value, { quiet: true }));
    out.push(note);

    // The issue link, both ways.
    const ref = c.issueOf(set.id);
    if (ref) {
      const line = el('div', 'is-vp', { 'data-issue-link': ref.topic.guid });
      line.append(el('span', 'is-meta', undefined, 'In issue:'), el('span', 'is-t', undefined, ref.topic.title), tag(ref.topic.topicStatus, statusClass(ref.topic.topicStatus)));
      line.appendChild(act(button('Open issue', () => { c.openIssue(ref.topic.guid, { apply: false }); }, { title: 'Open the issue this view is in' }), 'open-issue'));
      out.push(line);
    } else {
      const sel = el('select', 'is-in', { 'aria-label': 'Make issue', 'data-field': 'raise-target' });
      sel.appendChild(el('option', undefined, { value: '' }, 'New issue'));
      for (const t of bcf.currentTopics) sel.appendChild(el('option', undefined, { value: t.guid }, `Add to: ${t.title}`));
      sel.value = bcf.currentTopics.some((t) => t.guid === raiseTarget) ? raiseTarget : '';
      sel.addEventListener('change', () => { raiseTarget = sel.value; });
      const raise = act(button('Make issue', () => { void c.raise(set.id, raiseTarget ? { topic: raiseTarget } : {}).catch(fail); }, { primary: true, title: 'Make an issue of this view, or add it to an existing issue. The issue points at the view: it is not a copy.' }), 'raise');
      raise.disabled = !mk.loaded || !c.bcf;
      out.push(row(sel, raise));
    }

    // Edit, restore, update, export.
    const fileBtn = (label: string, fn: () => Promise<unknown> | unknown, o: { title: string; primary?: boolean }, name: string): HTMLButtonElement => {
      const b = act(button(label, () => {
        b.disabled = true;
        Promise.resolve().then(fn).catch(fail).finally(() => { b.disabled = false; });
      }, o), name);
      return b;
    };
    out.push(row(
      act(button(mk.editing && mk.activeId === set.id ? 'Editing…' : set.markups.length ? 'Edit drawings' : 'Draw on this view', () => { c.editSketch(set.id); }, { primary: true, title: 'Show the drawing toolbar and draw on this view' }), 'edit-drawing'),
      act(button('Restore view', () => { void mk.select(set.id, { restore: true }); }, { title: 'Bring back the camera, section, hidden elements and look of this view' }), 'restore'),
      act(button('Update view', () => { try { mk.updateView(set.id); c.viewsHost?.updated(set.id); } catch (e) { fail(e); } }, { title: 'Capture this view again from the current camera. You can undo it.' }), 'update-view'),
    ));
    const pageSel = select<PageSize>('Page size', ['A4', 'Letter'], () => mk.page, (v) => { mk.page = v; page = v; });
    pageSel.update();
    const resLabel = (r: PdfResolution): string => (r === 'screen' ? 'screen' : `${r} dpi`);
    const resSel = select<string>('Picture quality', PDF_RESOLUTIONS.map(resLabel), () => resLabel(mk.pdfResolution), (v) => { mk.pdfResolution = PDF_RESOLUTIONS.find((r) => resLabel(r) === v) ?? 200; });
    resSel.update();
    void page;
    out.push(row(
      fileBtn('Export PDF', () => mk.downloadPdf({ ids: [set.id] }), { title: 'A PDF with the clean view, the marked view and the table of drawings. The JSON is attached.' }, 'export-pdf'),
      fileBtn('Export JSON', () => mk.downloadJson([set.id]), { title: 'The view and its drawings as a JSON file. Drop it on the viewer to restore them.' }, 'export-json'),
    ));
    out.push(row(pageSel.root, resSel.root));

    // Removing.
    if (c.confirmRemove === set.id && ref) {
      const box = el('div', 'is-confirm', { 'data-confirm-remove': set.id, role: 'alertdialog' });
      box.appendChild(el('div', undefined, undefined, `"${set.title}" is a view of the issue "${ref.topic.title}". Delete it? The issue keeps the camera view and loses these drawings.`));
      box.appendChild(row(act(button('Delete view', () => { c.removeSketch(set.id, true); }, { title: 'Delete the view and cut the link' }), 'remove-confirm'), act(button('Keep it', () => c.cancelRemove()), 'remove-cancel')));
      out.push(box);
    } else {
      const del = act(button('Delete view', () => undefined, { title: ref ? 'Delete this view. It is in an issue, so you are asked first.' : 'Delete this view and its drawings' }), 'delete');
      if (ref) del.addEventListener('click', () => { c.removeSketch(set.id); });
      else arm(del, 'Delete view', () => { c.removeSketch(set.id, true); });
      out.push(row(del));
    }

    // Legacy review data: read-only.
    if (hasLegacyReview(set)) {
      const box = el('div', 'is-legacy', { 'data-legacy': set.id });
      box.appendChild(el('div', undefined, undefined, 'Earlier comments and status (read-only). Make an issue of the view to move them.'));
      for (const m of set.markups) {
        if (!m.comments.length && m.status === 'open' && !m.assignee && !m.due) continue;
        const bits = [m.status === 'resolved' ? 'resolved' : '', m.assignee ? `assigned to ${m.assignee}` : '', m.due ? `due ${m.due}` : ''].filter(Boolean).join(', ');
        box.appendChild(el('div', undefined, undefined, `${m.number}. ${KIND_LABEL[m.kind]}${bits ? `: ${bits}` : ''}`));
        for (const cm of m.comments) box.appendChild(el('div', 'is-comment', { 'data-legacy-comment': cm.id }, `${cm.author}, ${when(cm.date)}: ${cm.text}`));
      }
      out.push(box);
    }

    // Link a measurement, then the drawings.
    const meas = mk.measurements();
    if (meas.length) {
      const sel = el('select', 'is-in', { 'aria-label': 'Link a measurement', 'data-field': 'measurement' });
      sel.appendChild(el('option', undefined, { value: '' }, 'Link a measurement...'));
      for (const m of meas) sel.appendChild(el('option', undefined, { value: String(m.id) }, `Measurement ${m.id}: ${m.distance.toFixed(3)} m`));
      sel.addEventListener('change', () => { if (sel.value) mk.linkMeasurement(Number(sel.value), mk.text); });
      out.push(sel);
    }
    out.push(el('div', 'is-h', undefined, `Drawings (${set.markups.length})`));
    if (!set.markups.length) out.push(el('div', 'is-empty', undefined, 'Press Draw on this view, pick a tool and draw.'));
    else {
      const list = el('div', 'is-list');
      for (const m of set.markups) list.appendChild(drawingItem(set, m));
      out.push(list);
    }
    return out;
  }

  function drawingItem(set: MarkupSet, m: Markup): HTMLElement {
    const sel = mk.selected === m.id;
    const item = el('div', `is-mk${sel ? ' sel' : ''}`, { 'data-mk-item': m.id });
    const h = el('div', 'is-mk-h');
    const num = el('span', 'is-num', undefined, String(m.number));
    num.style.background = COLOURS[m.colour];
    if (m.colour === 'yellow') num.style.color = '#111';
    h.append(num, el('span', 'is-meta', undefined, KIND_LABEL[m.kind]));
    const x = el('button', 'is-x', { type: 'button', 'aria-label': `Delete drawing ${m.number}`, title: 'Delete', 'data-act': 'delete-drawing' }, '×');
    x.addEventListener('click', (e) => { e.stopPropagation(); mk.remove(m.id); });
    h.appendChild(x);
    item.appendChild(h);
    if (mk.detached(m, set)) item.appendChild(el('div', 'is-meta', { 'data-detached': '1' }, 'Detached: an element it was attached to is missing or changed in this model. Shown view-locked.'));
    const text = input('is-in', { type: 'text', placeholder: 'Text', 'aria-label': `Text of drawing ${m.number}`, 'data-keep': `t-${m.id}`, 'data-field': 'text' }, m.text);
    text.addEventListener('click', (e) => e.stopPropagation());
    let recorded = false;
    text.addEventListener('focus', () => { recorded = false; });
    text.addEventListener('input', () => {
      if (!recorded) { mk.record(set); recorded = true; }
      mk.patch(m.id, { text: text.value }, { quiet: true });
    });
    item.appendChild(text);
    if (sel) {
      const d = el('div', 'is-mk-h');
      d.addEventListener('click', (e) => e.stopPropagation());
      d.appendChild(buildAttachChip(mk, m, 'panel'));
      item.appendChild(d);
    }
    item.addEventListener('click', () => mk.selectMarkup(sel ? null : m.id));
    return item;
  }

  /** "Clear all drawings and issues for this model": two clicks, the second names what goes. */
  const CLEAR_ARM_MS = 8000;
  let clearArmedAt = 0; // kept here, not on the button: the panel is drawn again on every change
  function clearAll(): HTMLElement | null {
    if (!c.work) return null;
    const n = c.work.counts();
    if (!n.sketches && !n.issues) return null;
    const label = 'Clear all drawings and issues for this model';
    const armed = Date.now() - clearArmedAt < CLEAR_ARM_MS;
    const b = act(button(armed ? `Click again to delete ${n.sketches} view${n.sketches === 1 ? '' : 's'} with drawings and ${n.issues} issue${n.issues === 1 ? '' : 's'}` : label, () => undefined, { title: 'Delete the drawings of the 3D views and the issues of this model, here and in the copy this browser keeps. The saved views and the sheet drawings stay.' }), 'clear-all');
    b.setAttribute('data-help-key', 'Issues panel/Clear everything');
    b.addEventListener('click', () => {
      if (Date.now() - clearArmedAt < CLEAR_ARM_MS) {
        clearArmedAt = 0;
        void c.work?.clear().then(() => c.emit());
      } else {
        clearArmedAt = Date.now();
        c.emit();
        setTimeout(() => c.emit(), CLEAR_ARM_MS + 100);
      }
    });
    return row(b);
  }

  // ---------------------------------------------------------------- render

  const statusText = (): string => (mode !== 'views' ? bcf.status : c.viewFilter === 'sheets' && c.sheetsPane ? c.sheetsPane.status() : mk.status);
  const render = (): void => {
    if (mode === 'detail' && opts.active && !opts.active()) { stale = true; return; }
    stale = false;
    const focus = document.activeElement as HTMLElement | null;
    const keep = focus && root.contains(focus) ? focus.getAttribute('data-keep') : null;
    const pos = focus && root.contains(focus) && 'selectionStart' in focus ? (focus as HTMLInputElement).selectionStart : null;
    const top = root.scrollTop;
    const treeFocus = mode === 'issues' && !!c.field?.treeHasFocus();
    root.textContent = '';
    const kids: HTMLElement[] = [];
    const d = c.detail;
    if (mode === 'detail') {
      // The Properties tab of the right sidebar: the selected issue (a click in the tree, the plan or a pin), else the open detail.
      const sel = bcf.selectedTopic ? bcf.topic(bcf.selectedTopic) : undefined;
      const topic = sel ?? (d?.kind === 'issue' ? bcf.topic(d.id) : undefined);
      const many = c.multi().map((g) => bcf.topic(g)).filter((t): t is BcfTopic => !!t);
      if (many.length > 1) kids.push(...multiSummary(many));
      else if (topic) kids.push(...issueDetail(topic));
      else kids.push(el('div', 'is-meta', { 'data-issue-hint': '' }, 'Select an issue in the Issues list, on the plan or in the 3D view: its details show here.'));
    } else if (mode === 'issues') {
      const topic = d?.kind === 'issue' && !c.detailInProps ? bcf.topic(d.id) : undefined;
      kids.push(...(topic ? issueDetail(topic) : issuesList()));
    } else {
      const b = banner();
      if (b) kids.push(b);
      const view = d?.kind === 'view' ? mk.get(d.id) : undefined;
      if (view) kids.push(...viewDetail(view));
      else if (c.viewFilter === 'sheets' && c.sheetsPane) kids.push(...c.sheetsPane.render());
      else kids.push(...viewsExtras());
    }
    for (const k of kids) root.appendChild(k);
    const clear = mode === 'detail' || (mode === 'issues' && c.field) ? null : clearAll(); // in the Issues tab "Clear all…" is in the ⋯ menu
    if (clear) root.appendChild(clear);
    root.appendChild(el('div', 'is-status', { role: 'status', 'data-issues-status': '' }, statusText()));
    const au = input('is-in', { type: 'text', placeholder: 'Your name (author of drawings and comments)', 'aria-label': 'Author', 'data-keep': 'author' }, mk.author);
    au.addEventListener('change', () => silently(() => mk.setAuthor(au.value)));
    root.appendChild(au);
    root.scrollTop = top;
    if (treeFocus) c.field?.focusTree();
    if (keep) {
      const f = root.querySelector<HTMLInputElement>(`[data-keep="${keep}"]`);
      if (f) {
        f.focus();
        if (pos !== null && 'setSelectionRange' in f) { try { f.setSelectionRange(pos, pos); } catch { /* not a text field */ } }
      }
    }
  };

  const off = c.onChange(() => {
    if (hold) {
      const st = root.querySelector('[data-issues-status]');
      if (st) st.textContent = statusText();
      return;
    }
    // While a text box of the panel has the keyboard, redraw only when the list changed under it (typing must not lose focus).
    const f = document.activeElement;
    if (f instanceof HTMLElement && root.contains(f) && f.matches('input[data-keep]:not([data-keep=query]), textarea') && (c.detail || mode === 'detail')) {
      const st = root.querySelector('[data-issues-status]');
      if (st) st.textContent = statusText();
      return;
    }
    render();
  });
  // Drop a BCF, PDF or JSON file on the panel (the page-level drop does the work).
  const dragOn = (e: DragEvent): void => { if (e.dataTransfer?.types.includes('Files')) root.classList.add('is-drop'); };
  const dragOff = (): void => root.classList.remove('is-drop');
  root.addEventListener('dragover', dragOn);
  root.addEventListener('dragleave', dragOff);
  root.addEventListener('drop', dragOff);
  render();
  return {
    root,
    render,
    dispose: () => {
      off();
      for (const u of urls.values()) URL.revokeObjectURL(u.url);
      urls.clear();
      root.remove();
    },
  };
}
