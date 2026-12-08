// The "Site progress" section of the 4D tab: mark the elements selected in 3D, or an activity, as Started, Installed or N % on a date, list
// the records with Remove and Undo, switch "Apply site progress", and read or write a `.progress.json`. Draws the progress controller
// (progressController.ts). Help keys `4D tab/Site progress <name>` (src/ui/helpText.ts). Manual: docs/manual/27b-4d-site-progress.md.

import { downloadData } from '../tools/download';
import { describeRecord } from '../schedule/progress';
import type { ProgressState } from '../schedule/progress';
import { el } from '../ui/dom';
import type { ScheduleController } from './scheduleController';

const KEY = '4D tab/Site progress ';
function help<T extends HTMLElement>(e: T, key: string): T { e.setAttribute('data-help-key', KEY + key); return e; }

export interface ProgressSectionHandle { render(): void }

export function buildProgressSection(body: HTMLElement, sc: ScheduleController): ProgressSectionHandle {
  const pc = sc.progress;
  const intro = el('div', 'x4-dim', undefined, 'Record what is built on site. Select elements in 3D or pick an activity, then mark them. The film, the variance view and the S-curve use the records over the P6 schedule until the next P6 export.');
  const msg = el('div', 'x4-msg', { 'data-x4': 'progress-msg', role: 'status' });
  const say = (t: string, err = false): void => { msg.textContent = t; msg.classList.toggle('err', err); };

  const applyWrap = el('label', 'x4-check');
  const apply = help(el('input', '', { type: 'checkbox', 'aria-label': 'Apply site progress', 'data-x4': 'progress-apply' }), 'apply');
  apply.addEventListener('change', () => { pc.setApplying(apply.checked); render(); });
  applyWrap.append(apply, el('span', '', undefined, 'Apply site progress'));
  const status = el('div', 'x4-dim', { 'data-x4': 'progress-status' });

  const grid = el('div', 'x4-grid');
  const target = help(el('select', '', { 'aria-label': 'Progress target', 'data-x4': 'progress-target' }), 'target');
  target.addEventListener('change', () => say(''));
  const date = help(el('input', '', { type: 'date', 'aria-label': 'Progress date', 'data-x4': 'progress-date' }), 'date');
  const pctIn = help(el('input', '', { type: 'number', min: '0', max: '100', step: '5', placeholder: '50', 'aria-label': 'Percent complete', 'data-x4': 'progress-percent' }), 'percent');
  const note = help(el('input', '', { type: 'text', 'aria-label': 'Progress note', placeholder: 'optional', maxlength: '500', 'data-x4': 'progress-note' }), 'note');
  const by = help(el('input', '', { type: 'text', 'aria-label': 'Recorded by', placeholder: 'optional, goes into the file', maxlength: '100', 'data-x4': 'progress-by' }), 'by');
  const f = (label: string, c: HTMLElement): void => { grid.append(el('label', '', undefined, label), c); };
  f('Mark', target); f('Date', date); f('Percent', pctIn); f('Note', note); f('Recorded by', by);

  const mark = (state: ProgressState): void => {
    const activity = target.value || undefined;
    const percent = Number(pctIn.value);
    if (state === 'percent' && (pctIn.value.trim() === '' || !Number.isFinite(percent))) { say('Type a percent from 0 to 100.', true); return; }
    const r = pc.mark({ state, ...(state === 'percent' ? { percent } : {}), ...(date.value ? { date: date.value } : {}), ...(note.value.trim() ? { note: note.value } : {}), ...(by.value.trim() ? { by: by.value } : {}), ...(activity ? { activity } : {}) });
    say(r.message, !r.ok);
    if (r.ok) note.value = '';
    render();
  };
  const mk = (text: string, key: string, state: ProgressState): HTMLButtonElement => {
    const b = help(el('button', '', { type: 'button', 'data-x4': `progress-${state}` }, text), key);
    b.addEventListener('click', () => mark(state));
    return b;
  };
  const markRow = el('div', 'x4-row');
  const btns = [mk('Started', 'started', 'started'), mk('Installed', 'installed', 'installed'), mk('Set percent', 'set percent', 'percent'), mk('Not started', 'not started', 'not-started')];
  markRow.append(...btns);

  const list = el('div', 'x4-list', { 'data-x4': 'progress-list' });
  const undoBtn = help(el('button', '', { type: 'button', 'data-x4': 'progress-undo' }, 'Undo last'), 'undo');
  undoBtn.addEventListener('click', () => { const r = pc.undo(); say(r ? `Took back the marking of ${r.label ?? r.target.id}.` : 'Nothing to undo.', !r); render(); });
  const clearBtn = help(el('button', '', { type: 'button', 'data-x4': 'progress-clear' }, 'Remove all'), 'remove all');
  clearBtn.addEventListener('click', () => { if (pc.records.length && window.confirm(`Remove all ${pc.records.length} site progress records?`)) { pc.clear(); say('Removed all records.'); render(); } });
  const exportBtn = help(el('button', '', { type: 'button', 'data-x4': 'progress-export' }, 'Save .progress.json'), 'save file');
  exportBtn.addEventListener('click', () => { if (!pc.records.length) { say('No records to save.', true); return; } downloadData(pc.fileName(), pc.exportText(), 'application/json'); say('Saved the progress file.'); });
  const fileIn = help(el('input', '', { type: 'file', accept: '.json,.progress.json,application/json', 'data-x4': 'progress-file', multiple: 'multiple' }), 'open file');
  fileIn.style.display = 'none';
  fileIn.addEventListener('change', () => {
    const files = Array.from(fileIn.files ?? []);
    fileIn.value = '';
    void (async () => {
      await pc.sync();
      for (const file of files) { const r = pc.importText(await file.text(), file.name); say(r.message, !r.ok); }
      render();
    })();
  });
  const openBtn = help(el('button', '', { type: 'button', 'data-x4': 'progress-open' }, 'Open .progress.json'), 'open file');
  openBtn.addEventListener('click', () => fileIn.click());
  const fileRow = el('div', 'x4-row');
  fileRow.append(undoBtn, clearBtn, exportBtn, openBtn, fileIn);
  const detail = el('div', 'x4-dim', { 'data-x4': 'progress-detail' });

  body.append(intro, applyWrap, status, grid, markRow, msg, list, fileRow, detail);
  body.addEventListener('dragover', (e) => { if (e.dataTransfer?.types.includes('Files')) e.preventDefault(); });
  body.addEventListener('drop', (e) => {
    const fs = Array.from(e.dataTransfer?.files ?? []).filter((x) => /\.json$/i.test(x.name));
    if (!fs.length) return;
    e.preventDefault();
    void (async () => { await pc.sync(); for (const file of fs) { const r = pc.importText(await file.text(), file.name); say(r.message, !r.ok); } render(); })();
  });

  let lastSel = -1;
  const selLabel = (): string => { const n = sc.map.resolve({ selection: true }).globalIds.length; return `Elements selected in 3D (${n})`; };

  function render(): void {
    const ready = !!sc.schedule && !!pc.key();
    if (!ready) {
      for (const c of [applyWrap, grid, markRow, list, fileRow, detail]) c.style.display = 'none';
      status.textContent = 'Open a model and a schedule to record progress.';
      return;
    }
    for (const c of [applyWrap, grid, markRow, list, fileRow, detail]) c.style.display = '';
    apply.checked = pc.applying;
    apply.disabled = pc.records.length === 0;
    if (!date.value) date.value = pc.today();
    const keep = target.value;
    target.replaceChildren(el('option', '', { value: '' }, selLabel()), ...pc.activities().map((a) => el('option', '', { value: a.code }, `${a.code} ${a.name}${a.elements ? '' : ' (no elements)'}`)));
    target.value = Array.from(target.options).some((o) => o.value === keep) ? keep : '';
    lastSel = sc.map.resolve({ selection: true }).globalIds.length;
    const o = pc.overlay();
    status.textContent = pc.records.length ? `${pc.records.length} record${pc.records.length === 1 ? '' : 's'}. ${pc.applying ? pc.summary() : 'Not applied.'}${pc.persistent ? '' : ' (Not kept after this tab closes: save a .progress.json.)'}` : 'No records yet.';
    list.replaceChildren();
    const recs = [...pc.records].reverse();
    for (const r of recs.slice(0, 60)) {
      const row = el('div', 'x4-item', { 'data-record': r.id });
      const text = el('span', 'grow', undefined, `${r.target.kind === 'activity' ? r.target.id : r.label ?? r.target.id}: ${describeRecord(r)}${r.note ? ` – ${r.note}` : ''}${r.origin === 'field' ? ' (field page)' : ''}`);
      const del = help(el('button', '', { type: 'button', 'aria-label': `Remove record ${r.id}` }, 'Remove'), 'remove');
      del.addEventListener('click', () => { pc.remove(r.id); render(); });
      row.append(text, del);
      list.append(row);
    }
    if (recs.length > 60) list.append(el('div', 'x4-dim', undefined, `${recs.length - 60} older records are not listed.`));
    detail.replaceChildren();
    if (o) {
      for (const c of o.conflicts) detail.append(el('div', 'x4-warn', { 'data-x4': 'progress-conflict' }, c.message));
      if (o.applied.length) detail.append(el('div', '', undefined, `Changed: ${o.applied.slice(0, 8).map((a) => `${a.code} ${a.to.percent ?? ''}${a.to.status === 'complete' ? ' complete' : ' %'}`.replace(/\s+%$/, ' %')).join(', ')}${o.applied.length > 8 ? ', ...' : ''}`));
    }
  }
  // the 3D selection changes the count in the first option
  const poll = setInterval(() => { if (body.isConnected && body.offsetParent !== null && sc.schedule && sc.map.resolve({ selection: true }).globalIds.length !== lastSel) render(); }, 700);
  void poll;
  render();
  return { render };
}
