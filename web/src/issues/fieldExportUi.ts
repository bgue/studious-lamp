// The "Export for the field" dialog. The first screen is what a coordinator decides, in the order they decide it: the title and who the export is
// for (a page for the phone, sheets to print, or both), which issues, and what it shows (pictures, GPS, photos, captions). Everything else is under
// "More options", closed. Controls that cannot work are switched off with the reason under them; the summary line says how many issues, how big and
// how long; a plan thumbnail shows the look; Stop ends a running export. The choices are remembered per project (options and a plain title, never
// an issue or a name). The export itself runs the operator issues.exportField (the same call a script makes). Pure choice logic: fieldExport.ts.

import { readStored, writeStored } from '../settings/stored';
import type { ViewerApp } from '../app';
import { el } from '../ui/dom';
import { runOp } from '../ops/actionBridge';
import { sizeText, model3dBytes } from './overheadShots';
import { CHOICE_PATH, MODEL3D_RADII, NO_LOCATION_NOTE, WHICH_LABELS, applyReasons, buildPlan, defaultTitle, estimate, exportParams, planSummary, preconditions, projectChoicePath, projectStorable, restoreChoice, storable } from './fieldExport';
import type { FieldChoice, FieldIssue, FieldLook, Format, Gated, Which } from './fieldExport';
import { chooseIssues, fieldIssueOf } from './fieldExportOpImpl';
import { nearIssueError, subsetTopicsMessage } from './fieldExportMsg';
import { previewSvg, preparePreview } from './fieldExportPreview';
import { isOpenIssue } from './overheadGps';

type Field = NonNullable<Window['__xrayField']>;

export interface FieldExportOpen {
  app: ViewerApp;
  field: Field;
  say(text: string): void;
  which?: Which;
  /** Start in "near" mode on this issue number. */
  near?: number;
}

export const FX_CSS = `
.fx-back{position:fixed;inset:0;z-index:2100;background:rgba(0,0,0,.5);display:grid;place-items:center;padding:8px}
.fx{background:var(--panel,#1b1f24);color:var(--fg,#e8edf2);border:1px solid var(--border,#4a525c);border-radius:10px;width:min(780px,100%);max-height:calc(100vh - 16px);overflow:auto;box-shadow:0 8px 30px rgba(0,0,0,.5);font:13px/1.4 system-ui,sans-serif}
.fx h2{margin:0;padding:12px 16px 2px;font-size:16px}
.fx .fx-sub{padding:0 16px 6px;opacity:.75;font-size:12px}
.fx .fx-body{display:grid;grid-template-columns:minmax(0,1fr) 280px;gap:0 12px;padding:0 16px}
.fx .fx-main{min-width:0}
.fx .fx-side{padding-top:6px}
.fx .fx-h{font-weight:600;padding:6px 0 3px}
.fx label{display:flex;gap:8px;align-items:center;padding:2px 0;min-height:26px}
.fx label.fx-ind{padding-left:22px}
.fx label.fx-ind2{padding-left:44px}
.fx label.fx-off{opacity:.55}
.fx .fx-why{padding:0 0 2px 46px;font-size:12px;opacity:.8}
.fx .fx-why.fx-why0{padding-left:24px}
.fx input[type=checkbox]{flex:none;width:16px;height:16px;margin:0;padding:0}
.fx input[type=number]{width:70px;flex:none}
.fx select{flex:none;width:auto;max-width:100%}
.fx input[type=text]{width:100%;box-sizing:border-box}
.fx label input[type=text]{flex:1 1 auto;min-width:0;width:auto}
.fx input,.fx select{font:inherit;color:inherit;background:var(--bg,#12151a);border:1px solid var(--border,#4a525c);border-radius:5px;padding:3px 6px}
.fx .fx-cards{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.fx .fx-card{display:block;text-align:left;padding:8px 10px;min-height:0;border-radius:8px;line-height:1.3}
.fx .fx-card b{display:block;font-size:13px}
.fx .fx-card span{display:block;font-size:11.5px;opacity:.75;margin-top:1px}
.fx .fx-card[aria-checked=true]{border-color:#1a73e8;background:rgba(26,115,232,.18);box-shadow:inset 0 0 0 1px #1a73e8}
.fx .fx-count{padding:6px 0 0;font-weight:600}
.fx .fx-prev{padding:0 0 4px;font-size:12px;opacity:.8;overflow-wrap:anywhere}
.fx .fx-note{padding:0 0 4px;font-size:12px;color:#e0a030}
.fx .fx-warn{padding:0 0 4px;font-size:12px;color:#e0a030;font-weight:600}
.fx .fx-thumb{display:block;box-sizing:border-box;width:280px;height:200px;border:1px solid var(--border,#3b424b);border-radius:6px;background:#fbfbfc;object-fit:contain}
.fx .fx-thumbnote{font-size:11.5px;opacity:.7;padding-top:3px}
.fx details{border-top:1px solid var(--border,#3b424b);margin:4px 16px 0;padding:6px 0 2px}
.fx summary{cursor:pointer;font-weight:600;padding:2px 0;min-height:24px}
.fx .fx-cols{display:grid;grid-template-columns:1fr 1fr;gap:0 16px}
.fx .fx-bar{display:flex;gap:8px;align-items:center;justify-content:flex-end;padding:10px 16px;border-top:1px solid var(--border,#3b424b);position:sticky;bottom:0;background:var(--panel,#1b1f24);margin-top:6px}
.fx .fx-bar progress{flex:0 0 160px;height:10px}
.fx .fx-msg{flex:1 1 auto;min-width:0;font-size:12px;overflow-wrap:anywhere}
.fx button{font:inherit;color:inherit;background:var(--bg,#12151a);border:1px solid var(--border,#4a525c);border-radius:6px;padding:7px 14px;min-height:36px;cursor:pointer}
.fx button.fx-go{background:#1a73e8;border-color:#1a73e8;color:#fff;font-weight:600}
.fx button:disabled{opacity:.5;cursor:default}
.fx [hidden]{display:none!important}
@media (max-width:700px){.fx .fx-body{grid-template-columns:1fr}.fx .fx-side{display:none}.fx .fx-cols{grid-template-columns:1fr}.fx{border-radius:0;max-height:100vh}}
`;

/** The choices of this project: its own, else the last ones of any project (without the title). */
export function readChoice(modelName = ''): FieldChoice {
  const own = modelName ? readStored(projectChoicePath(modelName)) : undefined;
  return restoreChoice(own ?? readStored(CHOICE_PATH) ?? null);
}
export function writeChoice(c: FieldChoice, modelName = ''): void {
  writeStored(CHOICE_PATH, storable(c)); // a private window: the choice is not kept
  if (modelName) writeStored(projectChoicePath(modelName), projectStorable(c));
}

const FOR: ReadonlyArray<{ f: Format; id: string; head: string; sub: string }> = [
  { f: 'html', id: 'for-phone', head: 'Phone walk', sub: 'A page that works offline: plan, 3D, GPS' },
  { f: 'pdf', id: 'for-print', head: 'Print pack', sub: 'PDF sheets, one per issue' },
  { f: 'both', id: 'for-both', head: 'Both', sub: 'The page and the sheets in one zip' },
];

type CapMode = 'none' | 'number' | 'numtitle' | 'custom';
const sameWords = (a: readonly string[], b: readonly string[]): boolean => a.length === b.length && b.every((w) => a.includes(w));
const capModeOf = (c: FieldChoice): CapMode => (!c.captions.on ? 'none' : sameWords(c.captions.words, ['number']) ? 'number' : sameWords(c.captions.words, ['number', 'title']) ? 'numtitle' : 'custom');

let open: HTMLElement | null = null;

export function openFieldExport(o: FieldExportOpen): void {
  if (open) { open.remove(); open = null; }
  const src = o.field.overhead.source();
  if (!src) { o.say('Load a model with issues first.'); return; }
  const modelName = src.modelName;
  const choice = readChoice(modelName);
  if (choice.name === 'Field issues') choice.name = defaultTitle(modelName, new Date());
  const nPicked = o.field.picked().length;
  choice.which = o.which ?? (nPicked > 0 ? 'selection' : 'filter');
  if (o.near !== undefined) { choice.which = 'near'; choice.nearIssue = o.near; }
  // "near" starts on the issue that is open, when there is one
  if (choice.nearIssue === null) {
    const g = o.field.split.selected();
    const t = g ? src.issues(false).topics.find((x) => x.guid === g) : undefined;
    const n = t ? src.numberOf(t as never) : 0;
    if (n > 0) choice.nearIssue = n;
  }

  if (!document.getElementById('fx-css')) { const st = el('style', undefined, { id: 'fx-css' }); st.textContent = FX_CSS; document.head.append(st); }
  const back = el('div', 'fx-back', { 'data-fx': 'backdrop' });
  const box = el('form', 'fx', { role: 'dialog', 'aria-label': 'Export for the field', 'aria-modal': 'true', 'data-fx': 'dialog' });
  back.append(box);
  open = back;

  const allTopics = src.issues(false).topics;
  const numbers = allTopics.map((t) => src.numberOf(t as never)).filter((n) => n > 0);
  const has4d = !!src.progressPlan?.();
  const located = !!src.georef;
  const elements = src.scene.elements.length;
  // what the estimate of the interactive 3D needs: the triangles of the model, the plan area it covers and its storeys
  const m3facts = ((): { triangles: number; area: number; storeys: number } => {
    const g = src.geometry?.() ?? null;
    let x0 = Infinity, x1 = -Infinity, z0 = Infinity, z1 = -Infinity;
    for (const e of src.scene.elements) { const b = e.bounds; if (b[0] < x0) x0 = b[0]; if (b[3] > x1) x1 = b[3]; if (b[2] < z0) z0 = b[2]; if (b[5] > z1) z1 = b[5]; }
    return { triangles: g ? g.ranges.reduce((a, r) => a + r.count / 3, 0) : 0, area: Number.isFinite(x0) ? Math.max(1, (x1 - x0) * (z1 - z0)) : 1, storeys: Math.max(1, src.scene.storeys.length) };
  })();
  let capMode: CapMode = capModeOf(choice);
  let running: AbortController | null = null;

  const issuesNow = (): { list: FieldIssue[]; text: string; error: string } => {
    const near = (sameLevel: boolean): ReturnType<typeof chooseIssues> => chooseIssues(src, o.field, { near: `#${choice.nearIssue}`, radius: choice.radius, sameLevel });
    try {
      if (choice.which === 'near' && choice.nearIssue === null) return { list: [], text: '', error: 'Give the number of the issue to start from.' };
      if (choice.which === 'near' && !numbers.includes(choice.nearIssue!)) return { list: [], text: '', error: nearIssueError(choice.nearIssue!, numbers) };
      let ctr;
      if (choice.which === 'near') {
        // an issue without a level cannot say "same level": then every level counts
        try { ctr = near(choice.sameLevel); } catch (e) { if (choice.sameLevel && /has no level/.test(String((e as Error).message))) ctr = near(false); else throw e; }
      } else ctr = chooseIssues(src, o.field, { which: choice.which });
      return { list: ctr.topics.map((t) => fieldIssueOf(t, src)), text: ctr.text, error: '' };
    } catch (e) { return { list: [], text: '', error: subsetTopicsMessage(e) }; }
  };

  // ---- the parts the summary writes into
  const countEl = el('div', 'fx-count', { 'data-fx': 'count', 'aria-live': 'polite' });
  const prevEl = el('div', 'fx-prev', { 'data-fx': 'preview' });
  const noteEl = el('div', 'fx-note', { 'data-fx': 'notes' });
  const warnEl = el('div', 'fx-warn', { 'data-fx': 'warn' });
  warnEl.hidden = true;
  const noPinBtn = el('button', undefined, { type: 'button', 'data-fx': 'select-nopin' }, 'Select them');
  noPinBtn.hidden = true;
  let noPinGuids: string[] = [];
  const msgEl = el('div', 'fx-msg', { 'data-fx': 'message', role: 'status', 'aria-live': 'polite' });
  const bar = el('progress', undefined, { 'data-fx': 'progress', max: '1', value: '0' });
  bar.hidden = true;
  const goBtn = el('button', 'fx-go', { type: 'submit', 'data-fx': 'export' }, 'Export');
  const stopBtn = el('button', undefined, { type: 'button', 'data-fx': 'stop' }, 'Stop');
  stopBtn.hidden = true;
  const cancel = el('button', undefined, { type: 'button', 'data-fx': 'cancel' }, 'Cancel');
  const thumb = el('img', 'fx-thumb', { 'data-fx': 'thumb', alt: 'The plan of the chosen issues', width: '280', height: '200' });
  thumb.hidden = true;
  const thumbNote = el('div', 'fx-thumbnote', { 'data-fx': 'thumb-note' });

  const m3Text = document.createTextNode('Interactive 3D');

  /** The controls that can be switched off, with the line that says why. */
  const gates: Array<{ keys: Gated[]; input: HTMLInputElement; label: HTMLElement; why: HTMLElement; get(): boolean }> = [];
  let reasons: ReturnType<typeof preconditions> = {};
  const effective = (): FieldChoice => applyReasons(choice, reasons);

  // the plan thumbnail: made after a short pause, so typing in a number field does not draw for every key
  let prep: ReturnType<typeof preparePreview> | null = null;
  let thumbTimer = 0;
  let thumbKey = '';
  const drawThumb = (guids: string[], eff: FieldChoice): void => {
    const key = JSON.stringify([guids, eff.html.look, eff.captions]);
    if (key === thumbKey) return;
    thumbKey = key;
    window.clearTimeout(thumbTimer);
    thumbTimer = window.setTimeout(() => {
      try { prep ??= preparePreview(src); } catch { prep = null; }
      const words = eff.captions.on ? eff.captions.words : undefined;
      const svg = prep ? previewSvg(src, prep, guids, { look: eff.html.look, captions: words, width: 280, height: 200 }) : null;
      thumb.hidden = !svg;
      if (svg) thumb.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
      thumbNote.textContent = svg ? 'The plan, as the page starts.' : 'No plan: none of these issues has a pin.';
    }, 120);
  };

  const refresh = (): void => {
    const r = issuesNow();
    const photoCount = r.list.reduce((a, i) => a + Math.min(12, i.photos ?? 0), 0);
    reasons = preconditions(choice, r.list, { located, has4d });
    for (const g of gates) {
      const why = g.keys.map((k) => reasons[k]).find((x) => !!x) ?? '';
      g.input.disabled = !!why;
      g.input.checked = g.get() && !why;
      g.why.textContent = why;
      g.why.hidden = !why;
      g.label.classList.toggle('fx-off', !!why);
    }
    const eff = effective();
    const plan = buildPlan(eff, r.list, { located });
    const est = estimate(plan, { elements, photos: photoCount, ...m3facts });
    const m3add = model3dBytes(m3facts, plan.pinned, choice.html.model3dRadius);
    if (m3Text.data !== `Interactive 3D (adds about ${sizeText(m3add)})`) m3Text.data = `Interactive 3D (adds about ${sizeText(m3add)})`;
    const lead = r.list.length ? `${r.list.length} issue${r.list.length === 1 ? '' : 's'} - ${planSummary(plan, eff).replace(/^\d+ issues?: /, '')}` : '';
    countEl.textContent = r.error ? r.error : lead ? `${lead}, ${est.text}` : '0 issues';
    countEl.setAttribute('data-fx-count', String(r.list.length));
    countEl.setAttribute('data-fx-bytes', String(est.bytes));
    countEl.setAttribute('data-fx-seconds', String(Math.round(est.seconds)));
    prevEl.textContent = r.list.length ? `${r.list.slice(0, 6).map((i) => `#${i.n ?? '-'} ${i.title.length > 28 ? `${i.title.slice(0, 27)}...` : i.title}`).join('; ')}${r.list.length > 6 ? `; and ${r.list.length - 6} more` : ''}` : '';
    noteEl.textContent = plan.notes.filter((n) => n !== NO_LOCATION_NOTE).join(' ');
    noPinGuids = eff.format !== 'pdf' ? r.list.filter((i) => !i.pin).map((i) => i.guid) : [];
    noPinBtn.hidden = noPinGuids.length === 0;
    goBtn.disabled = r.list.length === 0 || (eff.format === 'html' && plan.pinned === 0);
    drawThumb(r.list.filter((i) => i.pin).map((i) => i.guid), eff);
    writeChoice(choice, modelName);
  };

  // ---- small builders
  const opt = (label: string, input: HTMLElement, cls = ''): HTMLLabelElement => { const l = el('label', cls); l.append(input, document.createTextNode(label)); return l; };
  const check = (checked: boolean, on: (v: boolean) => void, data: string): HTMLInputElement => {
    const i = el('input', undefined, { type: 'checkbox', 'data-fx': data }); i.checked = checked; i.addEventListener('change', () => { on(i.checked); refresh(); }); return i;
  };
  /** A checkbox that a precondition can switch off: the reason shows on its own line under it. */
  const gate = (keys: Gated[], label: string, get: () => boolean, set: (v: boolean) => void, data: string, cls = ''): HTMLElement => {
    const input = check(get(), set, data);
    const l = opt(label, input, cls);
    const why = el('div', cls === 'fx-ind2' ? 'fx-why' : 'fx-why fx-why0', { 'data-fx-why': data });
    why.hidden = true;
    gates.push({ keys, input, label: l, why, get });
    const w = el('div'); w.append(l, why); return w;
  };
  const select = <T extends string>(values: readonly (readonly [T, string])[], cur: T, on: (v: T) => void, data: string, label: string): HTMLSelectElement => {
    const s = el('select', undefined, { 'data-fx': data, 'aria-label': label });
    for (const [v, l] of values) { const op = el('option', undefined, { value: v }, l); s.append(op); }
    s.value = cur; s.addEventListener('change', () => { on(s.value as T); refresh(); }); return s;
  };
  const labelled = (text: string, ctl: HTMLElement, cls = ''): HTMLLabelElement => { const l = el('label', cls); l.append(document.createTextNode(`${text} `), ctl); return l; };

  box.append(el('h2', undefined, undefined, 'Export for the field'), el('div', 'fx-sub', undefined, 'A page or sheets for people on site.'));
  const bodyEl = el('div', 'fx-body');
  const main = el('div', 'fx-main');
  const side = el('div', 'fx-side');
  bodyEl.append(main, side);

  // ---- 1. the title, and who it is for
  const nm = el('input', undefined, { type: 'text', 'aria-label': 'Title and file name', maxlength: '120', 'data-fx': 'name' });
  nm.value = choice.name;
  nm.addEventListener('input', () => { choice.name = nm.value; writeChoice(choice, modelName); });
  const forBox = el('div', 'fx-cards', { role: 'radiogroup', 'aria-label': 'Who is it for', 'data-fx': 'for' });
  const cards: HTMLButtonElement[] = [];
  const phoneBox = el('div', undefined, { 'data-fx': 'html-options' });
  const printBox = el('div', undefined, { 'data-fx': 'pdf-options' });
  const gpsRow = el('div');
  const showFmt = (): void => {
    for (const [i, f] of FOR.entries()) { cards[i]!.setAttribute('aria-checked', String(choice.format === f.f)); cards[i]!.tabIndex = choice.format === f.f ? 0 : -1; }
    phoneBox.hidden = choice.format === 'pdf';
    printBox.hidden = choice.format === 'html';
    gpsRow.hidden = choice.format === 'pdf';
  };
  for (const f of FOR) {
    const b = el('button', 'fx-card', { type: 'button', role: 'radio', 'data-fx': f.id });
    b.append(el('b', undefined, undefined, f.head), el('span', undefined, undefined, f.sub));
    b.addEventListener('click', () => { choice.format = f.f; showFmt(); refresh(); });
    b.addEventListener('keydown', (e) => {
      const k = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0;
      if (!k) return;
      e.preventDefault();
      const next = FOR[(FOR.indexOf(f) + k + FOR.length) % FOR.length]!;
      choice.format = next.f; showFmt(); refresh(); cards[FOR.indexOf(next)]!.focus();
    });
    cards.push(b); forBox.append(b);
  }
  const titleRow = el('div'); titleRow.append(el('div', 'fx-h', undefined, 'Title (also the file name)'), nm);
  main.append(titleRow, el('div', 'fx-h', undefined, 'For'), forBox);

  // ---- 2. which issues
  const sel = o.field.picked().length;
  const nums: Record<Which, number> = { selection: sel, filter: o.field.visible().length, open: allTopics.filter((t) => isOpenIssue(t.topicStatus)).length, all: allTopics.length, near: 0 };
  const whichSel = select<Which>([
    ['selection', `${WHICH_LABELS.selection} (${nums.selection})`], ['filter', `${WHICH_LABELS.filter} (${nums.filter})`], ['open', `${WHICH_LABELS.open} (${nums.open})`],
    ['all', `${WHICH_LABELS.all} (${nums.all})`], ['near', WHICH_LABELS.near],
  ], choice.which, (v) => { choice.which = v; syncNear(); }, 'which', 'Which issues');
  const selWhy = el('div', 'fx-why fx-why0', { 'data-fx-why': 'which-selection' }, 'No issue is selected: select issues in the list first.');
  const nearRow = el('label', 'fx-ind');
  const nearIn = el('input', undefined, { type: 'number', min: '1', step: '1', 'aria-label': 'Issue number', 'data-fx': 'near-issue' });
  nearIn.value = choice.nearIssue === null ? '' : String(choice.nearIssue);
  nearIn.addEventListener('input', () => { const n = Math.floor(Number(nearIn.value)); choice.nearIssue = n >= 1 ? n : null; choice.which = 'near'; whichSel.value = 'near'; syncNear(); refresh(); });
  const radIn = el('input', undefined, { type: 'number', min: '1', max: '1000', step: '1', 'aria-label': 'Radius in metres', 'data-fx': 'near-radius' });
  radIn.value = String(choice.radius);
  radIn.addEventListener('input', () => { const r = Number(radIn.value); if (r >= 1 && r <= 1000) { choice.radius = r; choice.which = 'near'; whichSel.value = 'near'; syncNear(); refresh(); } });
  const same = check(choice.sameLevel, (v) => { choice.sameLevel = v; }, 'near-same');
  nearRow.append(same, document.createTextNode('Same level, within '), radIn, document.createTextNode(' m of issue #'), nearIn);
  const syncNear = (): void => { nearRow.hidden = choice.which !== 'near'; };
  const syncSel = (): void => {
    const n = o.field.picked().length;
    const op = Array.from(whichSel.options).find((x) => x.value === 'selection')!;
    op.textContent = `${WHICH_LABELS.selection} (${n})`; op.disabled = n === 0; selWhy.hidden = n > 0;
    if (n === 0 && choice.which === 'selection') choice.which = 'filter';
    whichSel.value = choice.which;
  };
  noPinBtn.addEventListener('click', () => { o.field.pick(noPinGuids, 'replace'); choice.which = 'selection'; syncSel(); syncNear(); refresh(); });
  const whichBox = el('div'); whichBox.append(el('div', 'fx-h', undefined, 'Which issues'), whichSel, selWhy, nearRow);
  const firstText = document.createTextNode('Priority 1 first, the rest if time');
  const firstRow = gate(['priorityFirst'], '', () => choice.priorityFirst, (v) => { choice.priorityFirst = v; }, 'priority-first');
  firstRow.querySelector('label')!.append(firstText);
  firstRow.title = 'The open priority 1 issues (1, immediate, critical, urgent) are listed first as Do now, with large pins. Every other issue is If time, by priority and then by the shortest walk.';
  main.append(whichBox, countEl, warnEl, prevEl, noteEl, noPinBtn);

  // ---- 3. what it shows
  gpsRow.append(gate(['gps'], 'GPS: You are here and walking directions', () => choice.html.gps, (v) => { choice.html.gps = v; }, 'html-gps'));
  const pics = gate([], '3D pictures', () => (choice.format === 'pdf' ? choice.pdf.modelViews : choice.html.area || choice.html.perIssue), (v) => { choice.html.area = v; choice.html.perIssue = v; choice.pdf.modelViews = v; }, 'pictures');
  const photos = gate(['photos', 'pdfPhotos'], 'Photos', () => choice.html.photos && choice.pdf.photos, (v) => { choice.html.photos = v; choice.pdf.photos = v; }, 'photos');
  const links = opt('Links', check(choice.links, (v) => { choice.links = v; }, 'links'));
  links.title = 'The links of each issue (the record in its own system, documents): clickable on the page and the sheets. Only https, http and mailto links are ever kept.';
  const capSel = select<CapMode>([['none', 'None'], ['number', 'Number'], ['numtitle', 'Number and title'], ['custom', 'Custom...']], capMode, (v) => { capMode = v; setCaptions(); }, 'captions', 'Captions next to the pins');
  const capBox = el('div'); capBox.hidden = capMode !== 'custom';
  const words = new Set(choice.captions.words);
  const fieldWord = [...words].find((w) => !['number', 'id', 'tags', 'title'].includes(w)) ?? '';
  const syncWords = (): void => { choice.captions.words = [...words]; };
  for (const [w, t] of [['number', 'Number (#12)'], ['id', 'Identifier, serial or element tag'], ['tags', 'Tags'], ['title', 'Title (cut at 24 characters)']] as const) {
    capBox.append(opt(t, check(words.has(w), (v) => { if (v) words.add(w); else words.delete(w); syncWords(); }, `caption-${w}`), 'fx-ind'));
  }
  const fieldIn = el('input', undefined, { type: 'text', placeholder: 'Property, such as Field.Area (optional)', 'aria-label': 'Caption property', maxlength: '80', 'data-fx': 'caption-field' });
  fieldIn.value = fieldWord;
  fieldIn.addEventListener('input', () => {
    for (const w of [...words]) if (!['number', 'id', 'tags', 'title'].includes(w)) words.delete(w);
    const v = fieldIn.value.trim();
    if (v && /^[\w .-]{1,80}$/.test(v)) words.add(v);
    syncWords(); refresh();
  });
  const fl = el('label', 'fx-ind'); fl.append(fieldIn);
  capBox.append(fl, el('div', 'fx-sub', undefined, 'People are never named unless you pick a person property here.'));
  const setCaptions = (): void => {
    capBox.hidden = capMode !== 'custom';
    if (capMode === 'none') choice.captions.on = false;
    else {
      choice.captions.on = true;
      if (capMode === 'number') choice.captions.words = ['number'];
      else if (capMode === 'numtitle') choice.captions.words = ['number', 'title'];
      else if (!choice.captions.words.length) choice.captions.words = ['number'];
      words.clear(); for (const w of choice.captions.words) words.add(w);
      for (const w of ['number', 'id', 'tags', 'title']) { const c = capBox.querySelector<HTMLInputElement>(`[data-fx=caption-${w}]`); if (c) c.checked = words.has(w); }
    }
  };
  const showsBox = el('div'); showsBox.append(el('div', 'fx-h', undefined, 'What it shows'), pics, gpsRow, photos, links, labelled('Captions next to the pins', capSel), capBox);
  main.append(showsBox);

  // ---- the thumbnail
  side.append(el('div', 'fx-h', undefined, 'Preview'), thumb, thumbNote);

  // ---- 4. more options, closed
  const more = el('details', undefined, { 'data-fx': 'more' });
  more.append(el('summary', undefined, undefined, 'More options'), firstRow);
  const lookSel = select<FieldLook>([['cutaway', 'Cutaway: roofs and upper floors off'], ['current', 'As on screen'], ['solid', 'Solid'], ['ghost', 'Ghost'], ['xray', 'X-ray'], ['glow', 'Glow'], ['seethrough', 'See-through: outer walls faded']], choice.html.look, (v) => { choice.html.look = v; }, 'html-look', 'Look of the plan and pictures');
  // Interactive 3D: the parts near each issue, packed into the page (off by default); the label says what it adds
  const m3Row = el('div');
  {
    const w = gate(['model3d'], '', () => choice.html.model3d, (v) => { choice.html.model3d = v; }, 'html-model3d');
    const lab = w.querySelector('label')!;
    const inp = w.querySelector('input')!;
    lab.textContent = '';
    lab.append(inp, m3Text);
    const rad = select<string>(MODEL3D_RADII.map((r) => [String(r), `${r} m`] as const), String(choice.html.model3dRadius), (v) => { choice.html.model3dRadius = Number(v); }, 'html-model3d-radius', 'Metres round each issue');
    m3Row.append(w, labelled('Radius round each issue', rad, 'fx-ind'), el('div', 'fx-why fx-why0', undefined, 'Turn, cut and look round the parts near each issue. It opens from the 3D picture and works offline.'));
  }
  phoneBox.append(
    el('div', 'fx-h', undefined, 'Page for the phone'),
    labelled('Starts with', select([['both', 'Plan and 3D'], ['plan', 'Plan only'], ['3d', '3D only']] as const, choice.html.panes, (v) => { choice.html.panes = v; }, 'html-panes', 'The panes the page starts with')),
    labelled('Details panel', select([['closed', 'Closed'], ['open', 'Open'], ['none', 'None']] as const, choice.html.panel, (v) => { choice.html.panel = v; }, 'html-panel', 'The details panel')),
    gate(['compass'], 'Compass rose', () => choice.html.compass, (v) => { choice.html.compass = v; }, 'html-compass'),
    gate([], 'People on site can mark and send back', () => choice.html.marks, (v) => { choice.html.marks = v; }, 'html-marks'),
    gate(['headingUp'], 'Turn the map the way I face', () => choice.html.headingUp, (v) => { choice.html.headingUp = v; }, 'html-headingup'),
    gate(['nearby'], 'Next / Previous issue bar', () => choice.html.nearby, (v) => { choice.html.nearby = v; }, 'html-nearby'),
    m3Row,
    gate(['progress'], 'Site progress marks', () => choice.html.progress, (v) => { choice.html.progress = v; }, 'html-progress'),
    gate(['perLevel'], 'One page per level (a zip with an index)', () => choice.perLevel, (v) => { choice.perLevel = v; }, 'per-level'),
  );
  printBox.append(
    el('div', 'fx-h', undefined, 'Sheets to print'),
    labelled('Page size', select([['A4', 'A4'], ['Letter', 'Letter']] as const, choice.pdf.page, (v) => { choice.pdf.page = v; }, 'pdf-page', 'Page size')),
    opt('Summary page first', check(choice.pdf.summary, (v) => { choice.pdf.summary = v; }, 'pdf-summary')),
    opt('Plan of the pins around each issue', check(choice.pdf.sitePlan, (v) => { choice.pdf.sitePlan = v; }, 'pdf-siteplan')),
  );
  const cols = el('div', 'fx-cols'); cols.append(phoneBox, printBox);
  more.append(labelled('Look of the plan and pictures', lookSel), cols);

  box.append(bodyEl, more);

  // ---- the bar: progress, Stop, Cancel, Export
  const barRow = el('div', 'fx-bar');
  barRow.append(msgEl, bar, cancel, stopBtn, goBtn);
  box.append(barRow);

  const close = (): void => { running?.abort(); window.clearTimeout(thumbTimer); back.remove(); document.removeEventListener('keydown', onKey, true); open = null; };
  const onKey = (e: KeyboardEvent): void => { if (e.key === 'Escape') { e.stopPropagation(); e.preventDefault(); close(); } };
  document.addEventListener('keydown', onKey, true);
  cancel.addEventListener('click', close);
  stopBtn.addEventListener('click', () => { stopBtn.disabled = true; msgEl.textContent = 'Stopping...'; running?.abort(); });
  back.addEventListener('pointerdown', (e) => { if (e.target === back && !running) close(); });

  const setRunning = (on: boolean): void => {
    bodyEl.toggleAttribute('inert', on); more.toggleAttribute('inert', on);
    goBtn.hidden = on; stopBtn.hidden = !on; stopBtn.disabled = false; cancel.hidden = on; bar.hidden = !on;
    if (on) bar.removeAttribute('value'); else bar.value = 0;
  };
  box.addEventListener('submit', (e) => {
    e.preventDefault();
    if (running) return;
    const r = issuesNow();
    if (!r.list.length) return;
    running = new AbortController();
    const ac = running;
    setRunning(true);
    msgEl.textContent = 'Making the files...';
    writeChoice(choice, modelName);
    const progress = (done: number, total: number, what?: string): void => {
      if (total > 0) { bar.max = total; bar.value = Math.min(done, total); } else bar.removeAttribute('value');
      if (what) msgEl.textContent = what;
    };
    void runOp(o.app, 'issues.exportField', exportParams(effective(), r.list) as never, 'ui', { progress, signal: ac.signal }).then((res) => {
      running = null;
      if (!document.body.contains(back)) return;
      setRunning(false);
      if (res.ok) { o.say(res.summary ?? 'Exported'); close(); }
      else if (res.error.code === 'cancelled') msgEl.textContent = 'Stopped. Nothing was saved, and the view is as it was.';
      else msgEl.textContent = res.error.message;
    });
  });

  syncSel(); syncNear(); showFmt(); setCaptions(); refresh();
  document.body.append(back);
  nm.focus({ preventScroll: true });
  nm.select();
  box.scrollTop = 0;
}
