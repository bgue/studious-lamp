// The ledger's panels: "Export ledger..." (whole session or classification events only, reviewer names opt-in) shared by the review walk,
// the Classification drawer and the Models menu, and the replay dialogs (the revision question and the report).

import { downloadText } from '../tools/csv';
import { el } from '../ui/dom';
import type { ReplayReport } from './replay';

export interface LedgerUiApi {
  exportFile(o: { filter?: 'classification'; includeReviewerNames?: boolean }): Promise<{ name: string; count: number; head: string }>;
  /** Pick a ledger file and replay it (the revision question, then the report). */
  replayPicked(): void;
}

export interface LedgerPanelOptions {
  cls: { box: string; btn: string; primary: string; row: string };
  done(r: { message?: string; error?: string } | null): void;
}

export function buildLedgerExportPanel(api: LedgerUiApi, o: LedgerPanelOptions): HTMLElement {
  const box = el('div', o.cls.box, { 'data-role': 'ledger-panel', 'aria-label': 'Export ledger' });
  box.appendChild(el('div', undefined, undefined, 'Export ledger: what was done to this model set, in order, with a hash chain so a change to the file is found. No API keys, no tokens, no pictures.'));
  const radio = (v: string, label: string, on: boolean): { l: HTMLElement; i: HTMLInputElement } => {
    const l = el('label');
    const i = el('input', undefined, { type: 'radio', name: 'xrl-scope', value: v, 'data-role': `ledger-${v}` });
    i.checked = on;
    l.append(i, el('span', undefined, undefined, label));
    return { l, i };
  };
  const whole = radio('whole', 'Whole session', true);
  const cls = radio('classification', 'Classification events only (models, runs, review)', false);
  const nameL = el('label');
  nameL.title = 'Adds the name or initials of the reviewer to each commit. A name is personal data. Off by default.';
  const names = el('input', undefined, { type: 'checkbox', 'data-role': 'ledger-reviewer-names' });
  nameL.append(names, el('span', undefined, undefined, 'Include reviewer names'));
  const save = el('button', o.cls.primary, { type: 'button', 'data-act': 'ledger-save' }, 'Save ledger');
  save.addEventListener('click', () => {
    save.setAttribute('disabled', '');
    api.exportFile({ ...(cls.i.checked ? { filter: 'classification' as const } : {}), includeReviewerNames: names.checked }).then(
      (r) => o.done({ message: `Saved the ledger: ${r.count} event${r.count === 1 ? '' : 's'}, head ${r.head.slice(0, 12)}.` }),
      (e) => o.done({ error: e instanceof Error ? e.message : String(e) }),
    ).finally(() => save.removeAttribute('disabled'));
  });
  const cancel = el('button', o.cls.btn, { type: 'button', 'data-act': 'ledger-cancel' }, 'Cancel');
  cancel.addEventListener('click', () => o.done(null));
  const r = el('div', o.cls.row);
  r.append(save, cancel);
  box.append(whole.l, cls.l, nameL, r);
  return box;
}

// ---------------------------------------------------------------- dialogs

const CSS = 'position:fixed;left:50%;top:50%;transform:translate(-50%,-50%);z-index:90;max-width:min(640px,calc(100vw - 32px));max-height:calc(100vh - 48px);overflow:auto;'
  + 'padding:14px 16px;background:#1a202b;color:#dfe6ee;border:1px solid #344055;border-radius:8px;box-shadow:0 10px 32px rgba(0,0,0,.5);font:13px/1.45 system-ui,sans-serif';

function dialog(title: string, role: string): { box: HTMLElement; close(): void } {
  const box = el('div', 'xray-ledger-dialog', { role: 'dialog', 'aria-label': title, 'data-role': role });
  box.style.cssText = CSS;
  const h = el('div', undefined, undefined, title);
  h.style.cssText = 'font-weight:600;margin-bottom:8px';
  box.append(h);
  const onKey = (ev: KeyboardEvent): void => { if (ev.key === 'Escape') { ev.preventDefault(); close(); } };
  const close = (): void => { document.removeEventListener('keydown', onKey, true); box.remove(); };
  document.addEventListener('keydown', onKey, true);
  document.body.appendChild(box);
  return { box, close };
}

const btn = (label: string, act: string, f: () => void): HTMLButtonElement => {
  const b = el('button', 'btn', { type: 'button', 'data-act': act }, label);
  b.style.marginRight = '8px';
  b.addEventListener('click', f);
  return b;
};

/** The question when a file of the ledger differs from the open one. Resolves true to replay as a revision. */
export function askRevision(files: Array<{ file: string; openFile?: string }>): Promise<boolean> {
  return new Promise((resolve) => {
    const d = dialog('Replay on a revision?', 'ledger-revision');
    const names = files.map((f) => f.file).join(', ');
    d.box.append(el('p', undefined, undefined, `${names} ${files.length === 1 ? 'differs' : 'differ'} from the open file (other content). Replay it as a revision? Decisions on elements that are unchanged are applied; those on elements that changed or are gone are reported and not applied.`));
    const row = el('div');
    row.append(btn('Replay as revision', 'ledger-revision-yes', () => { d.close(); resolve(true); }), btn('Cancel', 'ledger-revision-no', () => { d.close(); resolve(false); }));
    d.box.append(row);
  });
}

export function showReport(r: ReplayReport, onSave: () => void): void {
  const d = dialog('Ledger replay', 'ledger-report');
  const p = (t: string, role?: string): HTMLElement => { const x = el('p', undefined, role ? { 'data-role': role } : undefined, t); x.style.margin = '4px 0'; return x; };
  if (r.refused) {
    d.box.append(p(r.refused, 'ledger-refused'));
  } else {
    d.box.append(p(`${r.applied} of ${r.total} events applied, ${r.noted} noted${r.skipped.length ? `, ${r.skipped.reduce((a, s) => a + s.count, 0)} skipped` : ''}, ${r.commits} commit${r.commits === 1 ? '' : 's'} made.`, 'ledger-counts'));
    for (const f of r.files) d.box.append(p(`${f.file}: ${f.status === 'same' ? 'same file (sha256 matches)' : f.status === 'revision' ? `a revision (open file ${f.openFile})` : 'not in the open model'}`, 'ledger-file'));
    if (r.rematched.length) d.box.append(p(`${r.rematched.length} element${r.rematched.length === 1 ? '' : 's'} with a new GlobalId found again by their signature; their decisions were applied.`, 'ledger-rematched'));
    for (const s of r.skipped) d.box.append(p(`Skipped ${s.count}: ${s.reason}`, 'ledger-skip'));
    for (const x of r.differing) d.box.append(p(`Differs (event ${x.seq}, ${x.kind}): ${x.what}`, 'ledger-diff'));
    if (r.settings.problems.length) d.box.append(p(`Settings not applied: ${r.settings.problems.slice(0, 3).join('; ')}`, 'ledger-settings'));
    d.box.append(p(r.digest.recorded === null ? 'The ledger has no review commit or save to compare with.' : r.digest.match ? `Final state matches the ledger's last ${r.digest.source} (digest ${r.digest.final.slice(0, 12)}).` : `Final state differs from the ledger's last ${r.digest.source}: ${r.digest.final.slice(0, 12)} now, ${r.digest.recorded.slice(0, 12)} recorded.`, 'ledger-digest'));
  }
  const row = el('div');
  row.style.marginTop = '8px';
  row.append(btn('Save report', 'ledger-report-save', onSave), btn('Close', 'ledger-report-close', () => d.close()));
  d.box.append(row);
}

export const saveReportFile = (r: ReplayReport): void => downloadText('ledger-replay-report.json', JSON.stringify(r, null, 2), 'application/json');

export function message(text: string, error = false): void {
  const d = dialog(error ? 'Ledger' : 'Ledger', 'ledger-message');
  d.box.append(el('p', undefined, undefined, text));
  d.box.append(btn('Close', 'ledger-message-close', () => d.close()));
}

/** The ui api on top of `window.__xrayLedger` (the plugin). */
export const windowLedgerUi: LedgerUiApi = {
  exportFile: (o) => (window.__xrayLedger ? window.__xrayLedger.exportFile(o) : Promise.reject(new Error('The ledger is not running.'))),
  replayPicked: () => window.__xrayLedger?.replayPicked(),
};

/** The export panel in a dialog of its own (the Models menu). */
export function showExportDialog(api: LedgerUiApi = windowLedgerUi): void {
  const d = dialog('Export ledger', 'ledger-export-dialog');
  const note = el('p', undefined, { 'data-role': 'ledger-export-note' });
  d.box.append(buildLedgerExportPanel(api, {
    cls: { box: '', btn: 'btn', primary: 'btn primary', row: '' },
    done: (r) => { if (r?.error) { note.textContent = r.error; return; } d.close(); },
  }), note);
}
