// The "Export for the field" dialog: which issues, what format, captions, output. Its choices are remembered in localStorage (options only: never
// names, keys or issue references). The export itself runs the operator issues.exportField (the same call a script makes), so the ledger sees
// one event and the files are the ones the operators write. Pure choice logic is in fieldExport.ts; this file is the DOM.

import { readStored, writeStored } from '../settings/stored';
import type { ViewerApp } from '../app';
import { el } from '../ui/dom';
import { runOp } from '../ops/actionBridge';
import { CHOICE_PATH, SHOT_LIMIT, NO_LOCATION_NOTE, applyReasons, buildPlan, exportParams, planSummary, preconditions, restoreChoice, storable, WHICH_LABELS } from './fieldExport';
import type { Gated } from './fieldExport';
import type { FieldChoice, FieldIssue, Which } from './fieldExport';
import { chooseIssues, fieldIssueOf } from './fieldExportOpImpl';
import { nearIssueError, subsetTopicsMessage } from './fieldExportMsg';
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

const CSS = `
.fx-back{position:fixed;inset:0;z-index:2100;background:rgba(0,0,0,.5);display:grid;place-items:center;padding:8px}
.fx{background:var(--panel,#1b1f24);color:var(--fg,#e8edf2);border:1px solid var(--border,#4a525c);border-radius:10px;width:min(560px,100%);max-height:calc(100vh - 16px);overflow:auto;box-shadow:0 8px 30px rgba(0,0,0,.5);font:13px/1.4 system-ui,sans-serif}
.fx h2{margin:0;padding:14px 16px 4px;font-size:16px}
.fx .fx-sub{padding:0 16px 8px;opacity:.75;font-size:12px}
.fx fieldset{border:0;border-top:1px solid var(--border,#3b424b);margin:0;padding:10px 16px}
.fx legend{font-weight:600;padding:0 6px 0 0;float:left;width:100%;margin-bottom:6px}
.fx legend + *{clear:both}
.fx label{display:flex;gap:8px;align-items:center;padding:3px 0;min-height:28px}
.fx label.fx-ind{padding-left:22px}
.fx label.fx-ind2{padding-left:44px}
.fx .fx-why{padding:0 0 2px 46px;font-size:12px;opacity:.75}
.fx label.fx-off{opacity:.55}
.fx input[type=radio],.fx input[type=checkbox]{flex:none;width:16px;height:16px;margin:0;padding:0}
.fx input[type=number]{width:70px;flex:none}
.fx select{flex:none;width:auto}
.fx input[type=text]{flex:1 1 auto;min-width:0}
.fx input,.fx select{font:inherit;color:inherit;background:var(--bg,#12151a);border:1px solid var(--border,#4a525c);border-radius:5px;padding:3px 6px}
.fx .fx-count{padding:6px 16px;font-weight:600}
.fx .fx-prev{padding:0 16px 8px;font-size:12px;opacity:.8;overflow-wrap:anywhere}
.fx .fx-note{padding:0 16px 6px;font-size:12px;color:#e0a030}
.fx .fx-bar{display:flex;gap:8px;justify-content:flex-end;padding:12px 16px;border-top:1px solid var(--border,#3b424b);position:sticky;bottom:0;background:var(--panel,#1b1f24)}
.fx button{font:inherit;color:inherit;background:var(--bg,#12151a);border:1px solid var(--border,#4a525c);border-radius:6px;padding:7px 14px;min-height:36px;cursor:pointer}
.fx button.fx-go{background:#1a73e8;border-color:#1a73e8;color:#fff;font-weight:600}
.fx button:disabled{opacity:.5;cursor:default}
.fx .fx-msg{padding:0 16px 8px;font-size:12px}
@media (max-width:600px){.fx{border-radius:0;max-height:100vh}}
`;

export function readChoice(): FieldChoice {
  return restoreChoice(readStored(CHOICE_PATH) ?? null);
}
export function writeChoice(c: FieldChoice): void {
  writeStored(CHOICE_PATH, storable(c)); // a private window: the choice is not kept
}

let open: HTMLElement | null = null;

export function openFieldExport(o: FieldExportOpen): void {
  if (open) { open.remove(); open = null; }
  const src = o.field.overhead.source();
  if (!src) { o.say('Load a model with issues first.'); return; }
  const choice = readChoice();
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

  if (!document.getElementById('fx-css')) { const st = el('style', undefined, { id: 'fx-css' }); st.textContent = CSS; document.head.append(st); }
  const back = el('div', 'fx-back', { 'data-fx': 'backdrop' });
  const box = el('form', 'fx', { role: 'dialog', 'aria-label': 'Export for the field', 'aria-modal': 'true', 'data-fx': 'dialog' });
  back.append(box);
  open = back;

  const allTopics = src.issues(false).topics;
  const numbers = allTopics.map((t) => src.numberOf(t as never)).filter((n) => n > 0);
  const has4d = !!src.progressPlan?.();
  const located = !!src.georef;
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

  const countEl = el('div', 'fx-count', { 'data-fx': 'count', 'aria-live': 'polite' });
  const prevEl = el('div', 'fx-prev', { 'data-fx': 'preview' });
  const noteEl = el('div', 'fx-note', { 'data-fx': 'notes' });
  const noPinBtn = el('button', undefined, { type: 'button', 'data-fx': 'select-nopin' }, 'Select them');
  noPinBtn.hidden = true;
  let noPinGuids: string[] = [];
  noPinBtn.addEventListener('click', () => { o.field.pick(noPinGuids, 'replace'); choice.which = 'selection'; syncSel(); syncRadios(); refresh(); });
  const msgEl = el('div', 'fx-msg', { 'data-fx': 'message', role: 'status', 'aria-live': 'polite' });
  const goBtn = el('button', 'fx-go', { type: 'submit', 'data-fx': 'export' }, 'Export');
  const cancel = el('button', undefined, { type: 'button', 'data-fx': 'cancel' }, 'Cancel');

  /** The controls that can be switched off, with the line that says why. */
  const gates: Array<{ key: Gated; input: HTMLInputElement; label: HTMLElement; why: HTMLElement; get(): boolean }> = [];
  let reasons: ReturnType<typeof preconditions> = {};
  const effective = (): FieldChoice => applyReasons(choice, reasons);

  const refresh = (): void => {
    const r = issuesNow();
    reasons = preconditions(choice, r.list, { located, has4d });
    for (const g of gates) {
      const why = reasons[g.key] ?? '';
      g.input.disabled = !!why;
      g.input.checked = g.get() && !why;
      g.why.textContent = why;
      g.why.hidden = !why;
      g.label.classList.toggle('fx-off', !!why);
    }
    const eff = effective();
    const plan = buildPlan(eff, r.list, { located });
    countEl.textContent = r.error ? r.error : `${r.list.length} issue${r.list.length === 1 ? '' : 's'}${r.list.length ? ` - ${planSummary(plan, eff).replace(/^\d+ issues?: /, '')}` : ''}`;
    countEl.setAttribute('data-fx-count', String(r.list.length));
    prevEl.textContent = r.list.length ? `${r.list.slice(0, 6).map((i) => `#${i.n ?? '-'} ${i.title.length > 28 ? `${i.title.slice(0, 27)}...` : i.title}`).join('; ')}${r.list.length > 6 ? `; and ${r.list.length - 6} more` : ''}` : '';
    noteEl.textContent = plan.notes.filter((n) => n !== NO_LOCATION_NOTE).join(' ');
    noPinGuids = eff.format !== 'pdf' ? r.list.filter((i) => !i.pin).map((i) => i.guid) : [];
    noPinBtn.hidden = noPinGuids.length === 0;
    goBtn.disabled = r.list.length === 0 || (eff.format === 'html' && plan.pinned === 0);
    writeChoice(choice);
  };

  const opt = (label: string, input: HTMLElement, cls = ''): HTMLLabelElement => { const l = el('label', cls); l.append(input, document.createTextNode(label)); return l; };
  const radio = (name: string, value: string, checked: boolean, on: () => void, data: string): HTMLInputElement => {
    const i = el('input', undefined, { type: 'radio', name, value, 'data-fx': data }); i.checked = checked; i.addEventListener('change', () => { if (i.checked) { on(); refresh(); } }); return i;
  };
  const check = (checked: boolean, on: (v: boolean) => void, data: string): HTMLInputElement => {
    const i = el('input', undefined, { type: 'checkbox', 'data-fx': data }); i.checked = checked; i.addEventListener('change', () => { on(i.checked); refresh(); }); return i;
  };
  /** A checkbox that a precondition can switch off: the reason shows on its own line under it. */
  const gate = (key: Gated, label: string, get: () => boolean, set: (v: boolean) => void, data: string, cls = 'fx-ind'): HTMLElement => {
    const input = check(get(), set, data);
    const l = opt(label, input, cls);
    const why = el('div', 'fx-why', { 'data-fx-why': data });
    why.hidden = true;
    gates.push({ key, input, label: l, why, get });
    const w = el('div'); w.append(l, why); return w;
  };
  const select = <T extends string>(values: readonly (readonly [T, string])[], cur: T, on: (v: T) => void, data: string): HTMLSelectElement => {
    const s = el('select', undefined, { 'data-fx': data });
    for (const [v, l] of values) { const op = el('option', undefined, { value: v }, l); s.append(op); }
    s.value = cur; s.addEventListener('change', () => { on(s.value as T); refresh(); }); return s;
  };

  box.append(el('h2', undefined, undefined, 'Export for the field'), el('div', 'fx-sub', undefined, 'A page or sheets for people on site: plan, 3D, photos, GPS and compass.'));

  // ---- which issues
  const which = el('fieldset', undefined, { 'data-fx': 'which' });
  which.append(el('legend', undefined, undefined, 'Which issues'));
  const sel = o.field.picked().length;
  const nums: Record<Which, number> = { selection: sel, filter: o.field.visible().length, open: allTopics.filter((t) => isOpenIssue(t.topicStatus)).length, all: allTopics.length, near: 0 };
  const row = (w: Which, text: string): HTMLLabelElement => opt(text, radio('fx-which', w, choice.which === w, () => { choice.which = w; }, `which-${w}`));
  const selRow = row('selection', `${WHICH_LABELS.selection} (${nums.selection})`);
  const selWhy = el('div', 'fx-why', { 'data-fx-why': 'which-selection' }, 'Select issues in the list first.');
  const selIn = selRow.querySelector('input')!;
  const syncSel = (): void => {
    const n = o.field.picked().length;
    selRow.lastChild!.textContent = `${WHICH_LABELS.selection} (${n})`;
    selIn.disabled = n === 0; selRow.classList.toggle('fx-off', n === 0); selWhy.hidden = n > 0;
    if (n === 0 && choice.which === 'selection') { choice.which = 'filter'; syncRadios(); }
  };
  syncSel();
  which.append(selRow, selWhy, row('filter', `${WHICH_LABELS.filter} (${nums.filter})`), row('open', `${WHICH_LABELS.open} (${nums.open})`), row('all', `${WHICH_LABELS.all} (${nums.all})`));
  const nearRow = el('label', 'fx-ind');
  const nearIn = el('input', undefined, { type: 'number', min: '1', step: '1', 'aria-label': 'Issue number', 'data-fx': 'near-issue' });
  nearIn.value = choice.nearIssue === null ? '' : String(choice.nearIssue);
  nearIn.addEventListener('input', () => { const n = Math.floor(Number(nearIn.value)); choice.nearIssue = n >= 1 ? n : null; choice.which = 'near'; syncRadios(); refresh(); });
  const radIn = el('input', undefined, { type: 'number', min: '1', max: '1000', step: '1', 'aria-label': 'Radius in metres', 'data-fx': 'near-radius' });
  radIn.value = String(choice.radius);
  radIn.addEventListener('input', () => { const r = Number(radIn.value); if (r >= 1 && r <= 1000) { choice.radius = r; choice.which = 'near'; syncRadios(); refresh(); } });
  const same = check(choice.sameLevel, (v) => { choice.sameLevel = v; choice.which = 'near'; syncRadios(); }, 'near-same');
  nearRow.append(same, document.createTextNode('Same level, within '), radIn, document.createTextNode(' m of issue #'), nearIn);
  const nearRadio = radio('fx-which', 'near', choice.which === 'near', () => { choice.which = 'near'; }, 'which-near');
  const nearHead = el('label'); nearHead.append(nearRadio, document.createTextNode(WHICH_LABELS.near));
  which.append(nearHead, nearRow);
  const syncRadios = (): void => { for (const i of Array.from(which.querySelectorAll<HTMLInputElement>('input[type=radio]'))) i.checked = i.value === choice.which; };
  box.append(which, countEl, prevEl, noteEl, noPinBtn);

  // ---- format
  const fmt = el('fieldset', undefined, { 'data-fx': 'format' });
  fmt.append(el('legend', undefined, undefined, 'Format'));
  const fmtRow = (v: FieldChoice['format'], t: string): HTMLLabelElement => opt(t, radio('fx-format', v, choice.format === v, () => { choice.format = v; showFmt(); }, `format-${v}`));
  fmt.append(fmtRow('html', 'Interactive HTML page (works offline on a phone)'), fmtRow('pdf', 'PDF sheets (one per issue, with a summary)'), fmtRow('both', 'Both, in one zip'));
  const htmlBox = el('div', undefined, { 'data-fx': 'html-options' });
  htmlBox.append(
    opt('3D picture of the whole area', check(choice.html.area, (v) => { choice.html.area = v; }, 'html-area'), 'fx-ind'),
    opt(`3D picture of each issue (shown on its pin; the first ${SHOT_LIMIT} of a page)`, check(choice.html.perIssue, (v) => { choice.html.perIssue = v; }, 'html-perissue'), 'fx-ind'),
    opt('Look of the plan and pictures', select([['cutaway', 'Cutaway (roofs and upper floors off)'], ['current', 'As on screen'], ['solid', 'Solid'], ['ghost', 'Ghost'], ['xray', 'X-ray'], ['glow', 'Glow']] as const, choice.html.look, (v) => { choice.html.look = v; }, 'html-look'), 'fx-ind'),
    gate('gps', 'GPS: You are here and walking directions', () => choice.html.gps, (v) => { choice.html.gps = v; }, 'html-gps'),
    gate('compass', 'Compass rose', () => choice.html.compass, (v) => { choice.html.compass = v; }, 'html-compass', 'fx-ind2'),
    gate('headingUp', 'Start heading-up (map turns the way you face)', () => choice.html.headingUp, (v) => { choice.html.headingUp = v; }, 'html-headingup', 'fx-ind2'),
    gate('nearby', 'Nearby row (previous, next, radius)', () => choice.html.nearby, (v) => { choice.html.nearby = v; }, 'html-nearby', 'fx-ind2'),
    gate('photos', 'Photos', () => choice.html.photos, (v) => { choice.html.photos = v; }, 'html-photos'),
    gate('progress', 'Site progress marks', () => choice.html.progress, (v) => { choice.html.progress = v; }, 'html-progress'),
  );
  const lay = el('label', 'fx-ind'); lay.append(document.createTextNode('Layout '), select([['both', 'Plan and 3D'], ['plan', 'Plan only'], ['3d', '3D only']] as const, choice.html.panes, (v) => { choice.html.panes = v; }, 'html-panes'), select([['closed', 'panel closed'], ['open', 'panel open'], ['none', 'no panel']] as const, choice.html.panel, (v) => { choice.html.panel = v; }, 'html-panel'));
  htmlBox.append(lay);
  const pdfBox = el('div', undefined, { 'data-fx': 'pdf-options' });
  pdfBox.append(
    opt('3D picture of the model where an issue has no snapshot', check(choice.pdf.modelViews, (v) => { choice.pdf.modelViews = v; }, 'pdf-modelviews'), 'fx-ind'),
    opt('Summary page first', check(choice.pdf.summary, (v) => { choice.pdf.summary = v; }, 'pdf-summary'), 'fx-ind'),
    gate('pdfPhotos', 'Photos', () => choice.pdf.photos, (v) => { choice.pdf.photos = v; }, 'pdf-photos'),
    opt('Plan of the pins around each issue', check(choice.pdf.sitePlan, (v) => { choice.pdf.sitePlan = v; }, 'pdf-siteplan'), 'fx-ind'),
  );
  const pg = el('label', 'fx-ind'); pg.append(document.createTextNode('Page '), select([['A4', 'A4'], ['Letter', 'Letter']] as const, choice.pdf.page, (v) => { choice.pdf.page = v; }, 'pdf-page')); pdfBox.append(pg);
  fmt.append(htmlBox, pdfBox);
  const showFmt = (): void => { htmlBox.hidden = choice.format === 'pdf'; pdfBox.hidden = choice.format === 'html'; };
  box.append(fmt);

  // ---- captions
  const cap = el('fieldset', undefined, { 'data-fx': 'captions' });
  cap.append(el('legend', undefined, undefined, 'Captions next to the pins'));
  const words = new Set(choice.captions.words);
  const fieldWord = [...words].find((w) => !['number', 'id', 'tags', 'title'].includes(w)) ?? '';
  const capOn = check(choice.captions.on, (v) => { choice.captions.on = v; capBox.hidden = !v; }, 'captions-on');
  cap.append(opt('Show a short text beside each pin (plan, 3D and the pages)', capOn));
  const capBox = el('div'); capBox.hidden = !choice.captions.on;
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
  const fl = el('label', 'fx-ind'); fl.append(fieldIn); capBox.append(fl, el('div', 'fx-sub', undefined, 'People are never named unless you pick a person property here.'));
  cap.append(capBox);
  box.append(cap);

  // ---- output
  const out = el('fieldset', undefined, { 'data-fx': 'output' });
  out.append(el('legend', undefined, undefined, 'Output'));
  const nm = el('input', undefined, { type: 'text', 'aria-label': 'Title and file name', maxlength: '120', 'data-fx': 'name' });
  nm.value = choice.name;
  nm.addEventListener('input', () => { choice.name = nm.value; });
  const nl = el('label'); nl.append(document.createTextNode('Title '), nm);
  out.append(nl, gate('perLevel', 'One page per level (a zip with an index)', () => choice.perLevel, (v) => { choice.perLevel = v; }, 'per-level', ''));
  box.append(out, msgEl);

  const bar = el('div', 'fx-bar');
  bar.append(cancel, goBtn);
  box.append(bar);

  const close = (): void => { back.remove(); document.removeEventListener('keydown', onKey, true); open = null; };
  const onKey = (e: KeyboardEvent): void => { if (e.key === 'Escape') { e.stopPropagation(); e.preventDefault(); close(); } };
  document.addEventListener('keydown', onKey, true);
  cancel.addEventListener('click', close);
  back.addEventListener('pointerdown', (e) => { if (e.target === back) close(); });
  box.addEventListener('submit', (e) => {
    e.preventDefault();
    const r = issuesNow();
    if (!r.list.length) return;
    goBtn.disabled = true;
    msgEl.textContent = 'Making the files...';
    writeChoice(choice);
    void runOp(o.app, 'issues.exportField', exportParams(effective(), r.list) as never, 'ui', { progress: (_done, _total, what) => { if (what) msgEl.textContent = what; } }).then((res) => {
      if (res.ok) { o.say(res.summary ?? 'Exported'); close(); }
      else { msgEl.textContent = res.error.message; goBtn.disabled = false; }
    });
  });

  showFmt(); refresh();
  document.body.append(back);
  (box.querySelector<HTMLInputElement>('input[type=radio]:checked') ?? box.querySelector('input'))?.focus({ preventScroll: true });
  box.scrollTop = 0;
}
