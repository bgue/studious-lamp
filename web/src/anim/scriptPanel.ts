// The Script tab: an editor for animation scripts (src/anim/script) with line numbers, light syntax colouring, a live list of
// problems, Run / Pause / Stop through the score player, the line being played, examples, a statement reference, named scripts
// saved per model and .xrayanim export and import. Plain DOM: a transparent textarea over a coloured copy of its text.
// Phone: the right sidebar is a bottom sheet there, so the panel has one column, 16 px text and large buttons.

import { copyText, el } from '../ui/dom';
import { openMenu } from '../ui/popupMenu';
import type { ScorePlayerApi } from './score';
import { compileScript } from './script/compiler';
import type { CompileOptions, CompileResult, ParamValue } from './script/compiler';
import { formatDiagnostic, formatDiagnosticDetail, formatDiagnosticsText } from './script/diagnostics';
import type { ScriptDiagnostic } from './script/diagnostics';
import { allExamples } from './script/examples';
import { getPlan, registerPlan } from './fourd/plans';
import type { FourDPlan } from '../schedule/types';
import { highlightLine, markPieces } from './script/highlight';
import { paramDecls, parseScript } from './script/parser';
import type { ParamDecl } from './script/parser';
import { runScript } from './script/runner';
import { collectNeeds, prepareScript } from './script/prepare';
import type { ExtData, ExtHost, Unavailable } from './script/ext/types';
import type { RunResult } from './script/runner';
import { ELEMENT_HELP, EXPRESSION_HELP, STATEMENT_HELP, TIMING_NOTES, extensionHelp } from './script/scriptHelp';
import { cleanName, emptyDoc, exportFileName, exportText, findScript, importText, loadDoc, removeScript, saveDoc, uniqueScriptName, upsertScript } from './scriptStore';
import type { ScriptDoc, ScriptStorage } from './scriptStore';
import { downloadData } from '../tools/download';
import { failureIds } from '../checks/results';
import type { CheckRow, CheckSummary } from '../checks/results';

export interface ScriptPanelDeps {
  /** Fresh options for each compile (the model, the sets and the settings may have changed). */
  compileOptions(): CompileOptions;
  /** What extensions prepare with (the model, services, files). Absent or null: nothing is prepared and extension data stays pending. */
  prepareHost?(): ExtHost | null;
  player(): ScorePlayerApi | null;
  /** The identity key of the loaded model (scripts are kept per model). */
  modelKey(): string;
  storage: ScriptStorage | null;
  /** The mark on the tab button: the number of problems. */
  setBadge?(text: string): void;
  toast?(text: string, ms?: number): void;
  /** Give a text file to the person (a download). */
  download?(fileName: string, text: string): void;
  /** Open the video export (options dialog) for the compiled script. */
  record?(text: string, name: string, params?: Record<string, ParamValue>): void;
  /** Run a task script (`script task`) on the viewer. Absent: a task cannot run here. */
  runTask?(text: string, o: TaskRunRequest): Promise<TaskRunOutcome>;
  /** The lines of the checks: select these elements (GlobalIds). */
  selectElements?(gids: string[]): void;
  /** The lines of the checks: tint these elements red, or take the tint off again. */
  tintElements?(gids: string[], on: boolean): void | Promise<void>;
}

export interface TaskRunRequest {
  params: Record<string, ParamValue>;
  signal: AbortSignal;
  onProgress(p: { line: number; what: string; step: number; ops: number }): void;
  onLog(line: string): void;
  /** The task waits for the full property index: the text to show, then null. */
  onWait?(text: string | null): void;
}

export interface TaskRunOutcome {
  ok: boolean;
  stopped: string;
  message: string;
  steps: number;
  diagnostics: ScriptDiagnostic[];
  log: string[];
  ops: Array<{ op: string; ok: boolean; line: number; message?: string }>;
  line?: number;
  undoable: boolean;
  notUndone: string[];
  /** The counts of each `check` block that ran and every result (absent when no check ran). */
  checks?: CheckSummary[];
  results?: CheckRow[];
}

export interface ScriptPanelState {
  name: string;
  dirty: boolean;
  errors: number;
  warnings: number;
  cues: number | null;
  duration: number | null;
  playingLine: number | null;
  status: string;
  running: boolean;
  paused: boolean;
  /** The parameters the script declares, with the value in the Parameters form. */
  params: Array<{ name: string; kind: 'text' | 'number' | 'yesno'; value: ParamValue }>;
  /** The script is a task (`script task`). */
  task: boolean;
  /** The log lines of the last task run, and how it ended. */
  taskLog: string[];
  taskResult: TaskRunOutcome | null;
  /** The lines of the checks of the last run: rule, severity and counts (empty when it had no check). */
  checks: CheckSummary[];
  /** The rule whose failures are tinted now, or null. */
  tintedRule: string | null;
}

const STYLE_ID = 'xray-script-style';
const LINE_H = 20;
const COMPILE_MS = 120;
const DRAFT_MS = 600;

const CSS = `
.as-root { --as-fs: 13px; display: flex; flex-direction: column; gap: 8px; padding: 8px 10px 14px; min-width: 0; color: var(--sb-fg, #dfe6ee); font: 12px/1.4 system-ui, -apple-system, 'Segoe UI', sans-serif; }
.as-row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; min-width: 0; }
.as-btn { background: #1f2735; color: inherit; border: 1px solid #344055; border-radius: 4px; padding: 4px 9px; font: inherit; cursor: pointer; min-height: 26px; }
.as-btn:hover:not(:disabled) { background: #28344a; }
.as-btn:focus-visible, .as-name:focus-visible, .as-saved:focus-visible { outline: 2px solid var(--sb-accent, #3b9cff); outline-offset: 1px; }
.as-btn:disabled { opacity: 0.45; cursor: default; }
.as-btn.primary { background: #1d4f86; border-color: #3b9cff; color: #fff; }
.as-btn.primary:hover:not(:disabled) { background: #2461a3; }
.as-btn.armed { background: #5a2a2a; color: #fff; }
.as-name { flex: 1 1 120px; min-width: 0; background: #11161f; color: inherit; border: 1px solid #344055; border-radius: 4px; padding: 4px 7px; font: inherit; min-height: 26px; }
.as-saved { flex: 0 1 150px; min-width: 0; background: #11161f; color: inherit; border: 1px solid #344055; border-radius: 4px; padding: 3px 4px; font: inherit; min-height: 26px; }
.as-grow { flex: 1 1 auto; }
.as-params { display: flex; flex-direction: column; gap: 6px; border: 1px solid #2a3344; border-radius: 4px; padding: 6px 8px; background: #11161f; }
.as-params[hidden] { display: none; }
.as-params h4 { margin: 0; font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--sb-dim, #8d99a8); font-weight: 600; }
.as-param { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.as-param label { flex: 0 1 38%; min-width: 80px; overflow-wrap: anywhere; }
.as-param input[type=text], .as-param input[type=number] { flex: 1 1 100px; min-width: 0; background: #0e131b; color: inherit; border: 1px solid #344055; border-radius: 4px; padding: 4px 7px; font: inherit; min-height: 26px; }
.as-param input:focus-visible { outline: 2px solid var(--sb-accent, #3b9cff); outline-offset: 1px; }
.as-msg { flex: 1 1 140px; min-width: 0; color: var(--sb-dim, #8d99a8); overflow-wrap: anywhere; }
.as-msg.bad { color: #ff9a8f; }
.as-msg.good { color: #8fd69a; }
.as-editor { position: relative; display: flex; height: 300px; min-height: 160px; resize: vertical; overflow: hidden; background: #0e131b; border: 1px solid #2d3748; border-radius: 4px;
  font: var(--as-fs)/${LINE_H}px ui-monospace, SFMono-Regular, Menlo, Consolas, 'Liberation Mono', monospace; tab-size: 2; }
.as-editor:focus-within { border-color: var(--sb-accent, #3b9cff); }
.as-gutter { position: relative; flex: 0 0 auto; width: 3.6ch; overflow: hidden; background: #121823; border-right: 1px solid #232c3b; color: #5d6b7e; text-align: right; user-select: none; }
.as-gutter-in { position: absolute; left: 0; right: 0; top: 0; padding: 6px 6px 6px 0; will-change: transform; }
.as-gn { height: ${LINE_H}px; line-height: ${LINE_H}px; cursor: pointer; padding-right: 2px; border-right: 3px solid transparent; }
.as-gn.error { color: #ff8a80; border-right-color: #ff5b4d; }
.as-gn.warning { color: #e0b252; border-right-color: #e0b252; }
.as-gn.play { color: #fff; background: #1d4f86; }
.as-code { position: relative; flex: 1 1 auto; min-width: 0; overflow: hidden; }
.as-hl { position: absolute; left: 0; top: 0; min-width: 100%; margin: 0; padding: 6px 8px; white-space: pre; pointer-events: none; will-change: transform; font: inherit; color: #d6dee9; }
.as-hl .as-l { height: ${LINE_H}px; }
.as-hl .as-l.play { background: rgba(59, 156, 255, 0.22); box-shadow: inset 3px 0 0 #3b9cff; }
.as-ta { position: absolute; inset: 0; width: 100%; height: 100%; margin: 0; padding: 6px 8px; resize: none; border: 0; outline: 0; background: transparent; color: transparent; caret-color: #fff;
  white-space: pre; overflow: auto; font: inherit; tab-size: 2; -webkit-text-fill-color: transparent; }
.as-ta::selection { background: rgba(59, 156, 255, 0.4); }
.as-ta::placeholder { color: #5d6b7e; -webkit-text-fill-color: #5d6b7e; }
.as-kw { color: #7cc0ff; font-weight: 600; } .as-opt { color: #c4a5ff; } .as-str { color: #9fdc8f; } .as-num { color: #f0b27a; }
.as-com { color: #6b7a8e; font-style: italic; } .as-op { color: #9aa7b8; } .as-el { color: #6fd6d0; }
.as-mark-error { text-decoration: underline wavy #ff5b4d; text-underline-offset: 3px; } .as-mark-warning { text-decoration: underline wavy #e0b252; text-underline-offset: 3px; }
.as-errors { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 3px; max-height: 170px; overflow-y: auto; }
.as-err { display: block; width: 100%; text-align: left; background: #161d29; color: inherit; border: 1px solid #2a3344; border-left: 3px solid #ff5b4d; border-radius: 3px; padding: 4px 7px; font: inherit; cursor: pointer; }
.as-err.warning { border-left-color: #e0b252; }
.as-err:hover { background: #1d2636; } .as-err:focus-visible { outline: 2px solid var(--sb-accent, #3b9cff); outline-offset: 1px; }
.as-err b { color: #fff; font-weight: 600; } .as-err .as-hint { display: block; color: var(--sb-dim, #8d99a8); margin-top: 1px; }
.as-tasklog { margin: 0; padding: 4px 8px 4px 26px; max-height: 160px; overflow-y: auto; background: #0b1017; border: 1px solid #1e2634; border-radius: 3px; font: 12px/1.4 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; color: #bcd6f2; }
.as-tasklog[hidden] { display: none; }
.as-checks { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 3px; }
.as-checks[hidden] { display: none; }
.as-check { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; background: #161d29; border: 1px solid #2a3344; border-left: 3px solid #43a047; border-radius: 3px; padding: 4px 7px; }
.as-check.bad { border-left-color: #ff5b4d; } .as-check.warn { border-left-color: #e0b252; }
.as-check button { background: none; border: 0; padding: 0; margin: 0; font: inherit; color: inherit; cursor: pointer; }
.as-check .as-rule { font-weight: 600; color: #fff; text-align: left; overflow-wrap: anywhere; text-decoration: underline dotted; text-underline-offset: 3px; }
.as-check .as-sev { color: var(--sb-dim, #8d99a8); font-size: 11px; }
.as-check .as-n { color: var(--sb-dim, #8d99a8); white-space: nowrap; } .as-check .as-n.on { color: #dfe6ee; }
.as-check .as-n.fail.on { color: #ff9a8f; } .as-check .as-n.warning.on { color: #e0b252; } .as-check .as-n.pass.on { color: #8fd69a; }
.as-check button.as-n.on { text-decoration: underline dotted; text-underline-offset: 3px; }
.as-check button.as-n.tinted { background: #5a2a2a; border-radius: 3px; padding: 0 3px; }
.as-check button:focus-visible { outline: 2px solid var(--sb-accent, #3b9cff); outline-offset: 1px; }
.as-tools { display: flex; align-items: center; gap: 8px; margin-top: 4px; }
.as-tools[hidden] { display: none; }
.as-details { margin: 2px 0 0 3px; min-width: 0; }
.as-details summary { cursor: pointer; color: var(--sb-dim, #8d99a8); font-size: 11px; padding: 2px 0; }
.as-details pre { margin: 2px 0 4px; padding: 5px 7px; background: #0b1017; border: 1px solid #1e2634; border-radius: 3px; max-width: 100%; overflow-x: auto; white-space: pre; font: 12px/1.4 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; color: #bcd6f2; }
.as-ref { border: 1px solid #2a3344; border-radius: 4px; padding: 4px 8px; background: #11161f; }
.as-ref summary { cursor: pointer; font-weight: 600; padding: 3px 0; }
.as-ref h4 { margin: 10px 0 4px; font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--sb-dim, #8d99a8); }
.as-ref .as-item { padding: 5px 0; border-top: 1px solid #1e2634; }
.as-ref code, .as-ref pre { font: 12px/1.4 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; color: #bcd6f2; }
.as-ref pre { margin: 3px 0; padding: 4px 6px; background: #0b1017; border-radius: 3px; overflow-x: auto; white-space: pre; }
.as-ref p { margin: 2px 0; } .as-ref ul { margin: 4px 0 0; padding-left: 16px; }
@media (max-width: 700px) {
  .as-root { --as-fs: 16px; padding: 8px 8px 16px; }
  .as-btn, .as-name, .as-saved, .as-param input[type=text], .as-param input[type=number] { min-height: 40px; font-size: 14px; padding: 6px 10px; }
  .as-editor { height: 240px; }
  .as-err { padding: 8px 9px; }
}
`;

function ensureStyle(): void {
  if (document.getElementById(STYLE_ID)) return;
  const st = document.createElement('style');
  st.id = STYLE_ID;
  st.textContent = CSS;
  document.head.appendChild(st);
}

const HELP = (name: string): Record<string, string> => ({ 'data-help-key': `Script tab/${name}`, 'data-help-title': name });

export class ScriptPanel {
  private root!: HTMLElement;
  private ta!: HTMLTextAreaElement;
  private hl!: HTMLElement;
  private gutterIn!: HTMLElement;
  private gutter!: HTMLElement;
  private errList!: HTMLElement;
  private copyBtn!: HTMLButtonElement;
  private toolsRow!: HTMLElement;
  private msg!: HTMLElement;
  private nameIn!: HTMLInputElement;
  private savedSel!: HTMLSelectElement;
  private runBtn!: HTMLButtonElement;
  private checkBtn!: HTMLButtonElement;
  /** What `prepareScript` worked out (by extension); read by every compile until the next prepare. */
  private prepared: Record<string, ExtData | Unavailable> = {};
  private preparedFor = '';
  private pauseBtn!: HTMLButtonElement;
  private stopBtn!: HTMLButtonElement;
  private recBtn!: HTMLButtonElement;
  private delBtn!: HTMLButtonElement;
  private fileIn!: HTMLInputElement;
  private examplesBtn!: HTMLButtonElement;

  private doc: ScriptDoc = emptyDoc();
  private docKey = '';
  private diags: ScriptDiagnostic[] = [];
  private last: CompileResult | null = null;
  private playingLine: number | null = null;
  private running = false;
  private status = '';
  private statusKind: '' | 'bad' | 'good' = '';
  private savedText: string | null = null;
  private visible = true;
  private compileTimer: ReturnType<typeof setTimeout> | null = null;
  private draftTimer: ReturnType<typeof setTimeout> | null = null;
  private pollTimer: ReturnType<typeof setInterval> | null = null;
  private delTimer: ReturnType<typeof setTimeout> | null = null;
  private mounted = false;
  /** The Parameters form: what the person typed for each `param` of the script. In memory only (per viewer): never stored, never in a share link. */
  private paramBox!: HTMLElement;
  private paramSig = '';
  private paramValues: Record<string, ParamValue> = {};
  private taskCtl: AbortController | null = null;
  private taskLog: string[] = [];
  private taskResult: TaskRunOutcome | null = null;
  private logBox!: HTMLElement;
  /** The checks of the last run: one line per rule (hidden when the script had none). */
  private checkBox!: HTMLElement;
  private checkRun: { checks: CheckSummary[]; results: CheckRow[] } | null = null;
  private tintedRule: string | null = null;
  private tintedIds: string[] = [];

  constructor(private readonly deps: ScriptPanelDeps) {}

  // ---------------------------------------------------------------- build

  mount(pane: HTMLElement): () => void {
    ensureStyle();
    this.mounted = true;
    const root = el('div', 'as-root', { 'data-script-panel': '1' });
    this.root = root;

    // run row
    this.runBtn = el('button', 'as-btn primary', { type: 'button', ...HELP('Run'), 'data-act': 'run' }, 'Run') as HTMLButtonElement;
    this.pauseBtn = el('button', 'as-btn', { type: 'button', ...HELP('Pause'), 'data-act': 'pause' }, 'Pause') as HTMLButtonElement;
    this.stopBtn = el('button', 'as-btn', { type: 'button', ...HELP('Stop'), 'data-act': 'stop' }, 'Stop') as HTMLButtonElement;
    this.recBtn = el('button', 'as-btn', { type: 'button', title: 'Record the script as a video', ...HELP('Record'), 'data-act': 'record' }, 'Record') as HTMLButtonElement;
    this.msg = el('div', 'as-msg', { role: 'status', 'aria-live': 'polite', 'data-script-status': '1' });
    const runRow = el('div', 'as-row');
    this.checkBtn = el('button', 'as-btn', { type: 'button', ...HELP('Run'), 'data-act': 'check-data', hidden: '', title: 'Work out the data the script needs (clashes, changes, ...) and check it with that data' }, 'Check with data') as HTMLButtonElement;
    runRow.append(this.runBtn, this.checkBtn, this.pauseBtn, this.stopBtn);
    if (this.deps.record) runRow.append(this.recBtn);
    runRow.append(this.msg);

    // file row
    this.nameIn = el('input', 'as-name', { type: 'text', 'aria-label': 'Script name', placeholder: 'Script name', maxlength: '60', spellcheck: 'false', autocomplete: 'off', ...HELP('Name') }) as HTMLInputElement;
    const saveBtn = el('button', 'as-btn', { type: 'button', ...HELP('Save'), 'data-act': 'save' }, 'Save');
    this.delBtn = el('button', 'as-btn', { type: 'button', ...HELP('Delete'), 'data-act': 'delete' }, 'Delete') as HTMLButtonElement;
    this.savedSel = el('select', 'as-saved', { 'aria-label': 'Saved scripts of this model', ...HELP('Saved scripts') }) as HTMLSelectElement;
    this.examplesBtn = el('button', 'as-btn', { type: 'button', 'aria-haspopup': 'menu', ...HELP('Examples'), 'data-act': 'examples' }, 'Examples') as HTMLButtonElement;
    const exportBtn = el('button', 'as-btn', { type: 'button', ...HELP('Export'), 'data-act': 'export' }, 'Export');
    const importBtn = el('button', 'as-btn', { type: 'button', ...HELP('Import'), 'data-act': 'import' }, 'Import');
    this.fileIn = el('input', '', { type: 'file', accept: '.xrayanim,.txt,text/plain', hidden: '', 'aria-label': 'Import a script file', 'data-script-file': '1' }) as HTMLInputElement;
    const fileRow = el('div', 'as-row');
    fileRow.append(this.nameIn, saveBtn, this.delBtn);
    const fileRow2 = el('div', 'as-row');
    fileRow2.append(this.savedSel, this.examplesBtn, exportBtn, importBtn, this.fileIn);

    // editor
    const ed = el('div', 'as-editor', { ...HELP('Editor') });
    this.gutter = el('div', 'as-gutter', { 'aria-hidden': 'true' });
    this.gutterIn = el('div', 'as-gutter-in');
    this.gutter.append(this.gutterIn);
    const code = el('div', 'as-code');
    this.hl = el('pre', 'as-hl', { 'aria-hidden': 'true' });
    this.ta = el('textarea', 'as-ta', {
      'aria-label': 'Animation script',
      spellcheck: 'false',
      autocomplete: 'off',
      autocapitalize: 'off',
      autocorrect: 'off',
      wrap: 'off',
      placeholder: '-- Write a script here, or pick an example.\nfly to everything over 3 seconds',
      'data-script-text': '1',
    }) as HTMLTextAreaElement;
    code.append(this.hl, this.ta);
    ed.append(this.gutter, code);

    this.errList = el('ul', 'as-errors', { 'aria-label': 'Problems in the script', ...HELP('Problems'), 'data-script-errors': '1' });

    this.paramBox = el('div', 'as-params', { 'data-script-params': '1', ...HELP('Parameters'), hidden: '' });

    this.copyBtn = el('button', 'as-btn', { type: 'button', ...HELP('Problems'), 'data-act': 'copy-details', title: 'Copy every problem with its technical details: for a bug report, or to give to an agent' }, 'Copy details') as HTMLButtonElement;
    this.logBox = el('ol', 'as-tasklog', { 'aria-label': 'What the task did', 'data-task-log': '1', hidden: '' });
    this.checkBox = el('ul', 'as-checks', { 'aria-label': 'Results of the checks', ...HELP('Checks'), 'data-script-checks': '1', hidden: '' });
    this.toolsRow = el('div', 'as-tools', { hidden: '' });
    this.toolsRow.append(this.copyBtn);
    root.append(this.paramBox, runRow, fileRow, fileRow2, ed, this.errList, this.checkBox, this.logBox, this.toolsRow, this.buildReference());
    pane.append(root);

    // events
    this.runBtn.addEventListener('click', () => void this.runPrepared());
    this.checkBtn.addEventListener('click', () => void this.checkWithData());
    this.pauseBtn.addEventListener('click', () => this.togglePause());
    this.stopBtn.addEventListener('click', () => this.stop());
    this.recBtn.addEventListener('click', () => this.record());
    saveBtn.addEventListener('click', () => this.save());
    this.delBtn.addEventListener('click', () => this.armDelete());
    this.examplesBtn.addEventListener('click', () => this.openExamples());
    exportBtn.addEventListener('click', () => this.exportFile());
    importBtn.addEventListener('click', () => this.fileIn.click());
    this.fileIn.addEventListener('change', () => void this.importFile());
    this.savedSel.addEventListener('change', () => {
      const n = this.savedSel.value;
      if (n) this.load(n);
    });
    this.nameIn.addEventListener('input', () => this.updateButtons());
    this.ta.addEventListener('input', () => this.onInput());
    this.ta.addEventListener('scroll', () => this.syncScroll());
    this.ta.addEventListener('keydown', (e) => this.onKey(e));
    this.gutter.addEventListener('click', (e) => {
      const n = (e.target as HTMLElement).closest<HTMLElement>('[data-line]');
      if (n) this.selectLine(Number(n.dataset['line']));
    });
    this.checkBox.addEventListener('click', (e) => {
      const b = (e.target as HTMLElement).closest<HTMLElement>('button[data-check]');
      const rule = b?.dataset['check'];
      if (!b || rule === undefined) return;
      if (b.dataset['act'] === 'check-select') this.selectFailures(rule);
      else if (b.dataset['act'] === 'check-tint') void this.tintFailures(rule);
    });
    this.copyBtn.addEventListener('click', () => void this.copyDetails());
    this.errList.addEventListener('click', (e) => {
      const b = (e.target as HTMLElement).closest<HTMLElement>('button[data-i]');
      const d = b ? this.diags[Number(b.dataset['i'])] : undefined;
      if (d) this.jumpTo(d);
    });

    this.reloadDoc(true);
    this.render();
    this.recompile();
    return () => this.dispose();
  }

  private buildReference(): HTMLElement {
    const d = el('details', 'as-ref', { ...HELP('Reference'), 'data-script-reference': '1' });
    d.append(el('summary', '', {}, 'Statement reference'));
    const ul = el('ul');
    for (const t of TIMING_NOTES) ul.append(el('li', '', {}, t));
    d.append(ul);
    let group = '';
    for (const s of STATEMENT_HELP) {
      if (s.group !== group) {
        group = s.group;
        d.append(el('h4', '', {}, group));
      }
      const item = el('div', 'as-item', { 'data-statement': s.id });
      item.append(el('code', '', {}, s.syntax), el('p', '', {}, s.summary), el('pre', '', {}, s.example));
      const ins = el('button', 'as-btn', { type: 'button', 'data-insert': s.id, 'aria-label': `Insert the example of ${s.id}` }, 'Insert example');
      ins.addEventListener('click', () => this.insert(s.example));
      item.append(ins);
      d.append(item);
    }
    // The statements of the extensions (look, clash, zones, film, ...): grouped by extension, after the core.
    for (const s of extensionHelp()) {
      if (s.group !== group) {
        group = s.group;
        d.append(el('h4', '', {}, group));
      }
      const item = el('div', 'as-item', { 'data-ext-statement': s.id, 'data-ext': s.ns });
      item.append(el('code', '', {}, s.syntax), el('p', '', {}, s.summary), el('pre', '', {}, s.example));
      const ins = el('button', 'as-btn', { type: 'button', 'data-insert': s.id, 'aria-label': `Insert the example of ${s.id}` }, 'Insert example');
      ins.addEventListener('click', () => this.insert(s.example));
      item.append(ins);
      d.append(item);
    }
    d.append(el('h4', '', {}, 'Values and text'));
    for (const e of EXPRESSION_HELP) {
      const item = el('div', 'as-item', { 'data-expression': e.id });
      item.append(el('code', '', {}, e.syntax), el('p', '', {}, e.summary), el('pre', '', {}, e.example));
      d.append(item);
    }
    d.append(el('h4', '', {}, 'Elements'));
    for (const e of ELEMENT_HELP) {
      const item = el('div', 'as-item');
      item.append(el('code', '', {}, e.syntax), el('p', '', {}, e.summary), el('pre', '', {}, e.example));
      d.append(item);
    }
    return d;
  }

  private dispose(): void {
    for (const t of [this.compileTimer, this.draftTimer, this.delTimer]) if (t) clearTimeout(t);
    if (this.pollTimer) clearInterval(this.pollTimer);
    this.pollTimer = null;
    this.root?.remove();
    this.mounted = false;
  }

  /** The loaded model changed: read its scripts. */
  refreshModel(): void {
    if (!this.mounted) return;
    this.reloadDoc(false);
    this.recompile();
  }

  /** The tab is shown or hidden. */
  setVisible(v: boolean): void {
    this.visible = v;
    if (v && this.mounted) {
      this.reloadDoc(false);
      this.recompile();
      this.syncScroll();
    }
    this.managePoll();
  }

  // ---------------------------------------------------------------- text

  get text(): string {
    return this.mounted ? this.ta.value : '';
  }

  /** Put a text into the editor (keeps the browser's undo when it can). */
  setText(text: string, name?: string): void {
    if (!this.mounted) return;
    this.ta.focus({ preventScroll: true });
    this.ta.select();
    let done = false;
    try {
      done = document.execCommand('insertText', false, text);
    } catch {
      done = false;
    }
    if (!done || this.ta.value !== text) this.ta.value = text;
    if (name !== undefined) this.nameIn.value = name;
    this.ta.setSelectionRange(0, 0);
    this.ta.scrollTop = 0;
    this.ta.scrollLeft = 0;
    this.onInput();
  }

  private insert(text: string): void {
    const cur = this.ta.value;
    const sep = cur.length === 0 || cur.endsWith('\n') ? '' : '\n';
    this.ta.focus({ preventScroll: true });
    this.ta.setSelectionRange(cur.length, cur.length);
    let done = false;
    try {
      done = document.execCommand('insertText', false, `${sep}${text}\n`);
    } catch {
      done = false;
    }
    if (!done) this.ta.value = `${cur}${sep}${text}\n`;
    this.onInput();
    this.ta.scrollTop = this.ta.scrollHeight;
  }

  private onInput(): void {
    this.render();
    this.updateButtons();
    if (this.compileTimer) clearTimeout(this.compileTimer);
    this.compileTimer = setTimeout(() => this.recompile(), COMPILE_MS);
    if (this.draftTimer) clearTimeout(this.draftTimer);
    this.draftTimer = setTimeout(() => this.saveDraft(), DRAFT_MS);
  }

  private onKey(e: KeyboardEvent): void {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault();
      void this.runPrepared();
      return;
    }
    if (e.key === 'Enter' && !e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey && !e.isComposing) {
      // keep the indentation of the line; one more level after a line that opens a block
      const v = this.ta.value;
      const pos = this.ta.selectionStart;
      if (pos !== this.ta.selectionEnd) return;
      const lineStart = v.lastIndexOf('\n', pos - 1) + 1;
      const before = v.slice(lineStart, pos);
      const indent = /^[ \t]*/.exec(before)![0];
      const opens = /^\s*(together|repeat\b.*)\s*(--.*|#.*)?$/i.test(before) && !/^\s*end\b/i.test(before);
      e.preventDefault();
      const ins = `\n${indent}${opens ? '  ' : ''}`;
      let done = false;
      try {
        done = document.execCommand('insertText', false, ins);
      } catch {
        done = false;
      }
      if (!done) {
        this.ta.setRangeText(ins, pos, pos, 'end');
        this.onInput();
      }
    }
  }

  // ---------------------------------------------------------------- drawing

  private lines(): string[] {
    return this.ta.value.split('\n');
  }

  /** Redraw the coloured copy and the line numbers. */
  private render(): void {
    const lines = this.lines();
    const byLine = new Map<number, ScriptDiagnostic[]>();
    for (const d of this.diags) {
      const a = byLine.get(d.line) ?? [];
      a.push(d);
      byLine.set(d.line, a);
    }
    const frag = document.createDocumentFragment();
    lines.forEach((text, i) => {
      const n = i + 1;
      const row = el('div', n === this.playingLine ? 'as-l play' : 'as-l');
      const pieces = markPieces(highlightLine(text), byLine.get(n) ?? []);
      for (const p of pieces) {
        const cls = [p.cls ? `as-${p.cls}` : '', p.mark ? `as-mark-${p.mark}` : ''].filter(Boolean).join(' ');
        if (cls) row.append(el('span', cls, {}, p.text));
        else row.append(document.createTextNode(p.text));
      }
      if (text.length === 0) row.append(document.createTextNode('​'));
      frag.append(row);
    });
    this.hl.textContent = '';
    this.hl.append(frag);

    {
      const g = document.createDocumentFragment();
      for (let n = 1; n <= lines.length; n++) {
        const ds = byLine.get(n);
        const sev = ds?.some((d) => d.severity === 'error') ? 'error' : ds ? 'warning' : '';
        const cls = ['as-gn', sev, n === this.playingLine ? 'play' : ''].filter(Boolean).join(' ');
        g.append(el('div', cls, { 'data-line': String(n), ...(sev ? { title: ds!.map((d) => d.message).join(' ') } : {}) }, String(n)));
      }
      this.gutterIn.textContent = '';
      this.gutterIn.append(g);
    }
    this.syncScroll();
  }

  private syncScroll(): void {
    if (!this.mounted) return;
    const t = `translate(${-this.ta.scrollLeft}px, ${-this.ta.scrollTop}px)`;
    this.hl.style.transform = t;
    this.gutterIn.style.transform = `translateY(${-this.ta.scrollTop}px)`;
  }

  private renderProblems(): void {
    this.errList.textContent = '';
    this.diags.forEach((d, i) => {
      const li = el('li');
      const b = el('button', `as-err ${d.severity}`, { type: 'button', 'data-i': String(i), 'data-line': String(d.line), 'aria-label': `${d.severity} ${formatDiagnostic(d)}` });
      b.append(el('b', '', {}, `Line ${d.line}, column ${d.col}: `), document.createTextNode(d.message));
      if (d.hint) b.append(el('span', 'as-hint', {}, d.hint));
      li.append(b);
      // the technical part: collapsed, monospace, scrolls sideways (not part of the button, so a click on it does not jump)
      if (d.trace) {
        const det = el('details', 'as-details', { 'data-script-details': String(i) });
        det.append(el('summary', '', {}, 'Details'), el('pre', '', { tabindex: '0', 'aria-label': 'Technical details' }, formatDiagnosticDetail(d)));
        li.append(det);
      }
      this.errList.append(li);
    });
    this.toolsRow.hidden = this.diags.length === 0;
  }

  /** Copy every problem as text: the human line and the technical block of each. */
  private async copyDetails(): Promise<void> {
    const ok = await copyText(formatDiagnosticsText(this.diags));
    this.copyBtn.textContent = ok ? 'Copied' : 'Copy failed';
    setTimeout(() => {
      this.copyBtn.textContent = 'Copy details';
    }, 1500);
  }

  private updateButtons(): void {
    const p = this.deps.player();
    const playing = this.running && (p?.playing ?? false);
    const task = !!this.last?.task;
    const tasking = this.taskCtl !== null;
    this.pauseBtn.disabled = !playing || tasking;
    this.pauseBtn.textContent = playing && p?.paused ? 'Resume' : 'Pause';
    this.stopBtn.disabled = !tasking && !playing && this.playingLine === null;
    this.recBtn.disabled = task;
    this.runBtn.textContent = task ? 'Run task' : 'Run';
    const name = cleanName(this.nameIn.value);
    this.delBtn.disabled = !name || !findScript(this.doc, name);
    this.delBtn.textContent = 'Delete';
    this.delBtn.classList.remove('armed');
    this.runBtn.disabled = tasking;
  }

  private setStatus(text: string, kind: '' | 'bad' | 'good' = ''): void {
    this.status = text;
    this.statusKind = kind;
    this.msg.textContent = text;
    this.msg.className = `as-msg${kind ? ` ${kind}` : ''}`;
  }

  // ---------------------------------------------------------------- compile

  /** Compile the text now; refresh the list of problems, the marks and the badge. */
  recompile(): CompileResult {
    if (this.compileTimer) {
      clearTimeout(this.compileTimer);
      this.compileTimer = null;
    }
    const text = this.text;
    const decls = paramDecls(parseScript(text).program);
    this.renderParams(decls);
    const r = compileScript(text, this.optionsFor(decls));
    this.last = r;
    this.diags = r.errors;
    const errs = r.errors.filter((e) => e.severity === 'error').length;
    const warns = r.errors.length - errs;
    this.deps.setBadge?.(errs > 0 ? String(errs) : '');
    this.renderProblems();
    this.render();
    if (!this.running) {
      if (errs > 0) this.setStatus(`${errs} error${errs === 1 ? '' : 's'}${warns ? `, ${warns} warning${warns === 1 ? '' : 's'}` : ''}. Click one to jump to it.`, 'bad');
      else if (text.trim().length === 0) this.setStatus('');
      else if (r.task) this.setStatus(`No errors: a task of ${text.split('\n').length} lines. Run task does each statement now.${warns ? ` ${warns} warning${warns === 1 ? '' : 's'}.` : ''}`, 'good');
      else this.setStatus(`No errors: ${r.score!.cues.length} step${r.score!.cues.length === 1 ? '' : 's'}, ${Math.round(r.score!.duration * 10) / 10} seconds${warns ? `, ${warns} warning${warns === 1 ? '' : 's'}` : ''}.`, 'good');
    }
    this.checkBtn.hidden = !(r.pending && r.pending.length > 0);
    this.updateButtons();
    return r;
  }

  /** Compile options with the name of the script and the values of the Parameters form (only for names the script declares). */
  private optionsFor(decls: readonly ParamDecl[]): CompileOptions {
    const params: Record<string, ParamValue> = {};
    for (const d of decls) {
      const v = this.paramValues[d.name];
      if (v !== undefined) params[d.name] = v;
    }
    return { ...this.deps.compileOptions(), prepared: this.prepared, name: cleanName(this.nameIn?.value ?? '') || undefined, ...(Object.keys(params).length ? { params } : {}) };
  }

  /** The name typed in the name box. */
  nameText(): string {
    return this.mounted ? this.nameIn.value : '';
  }

  /** The values the form gives now, for each declared parameter. */
  params(): Record<string, ParamValue> {
    return (this.optionsFor(paramDecls(parseScript(this.text).program)).params ?? {}) as Record<string, ParamValue>;
  }

  /** Set values of the form (by name; names the script does not declare are kept for when it does). */
  setParams(values: Record<string, ParamValue>): void {
    Object.assign(this.paramValues, values);
    this.paramSig = '';
    this.recompile();
  }

  /** Build the Parameters form when the script declares parameters; leave it alone (keeping focus) while they stay the same. */
  private renderParams(decls: readonly ParamDecl[]): void {
    if (!this.mounted) return;
    const sig = JSON.stringify(decls.map((d) => [d.name, d.kind, d.default]));
    if (sig === this.paramSig) return;
    this.paramSig = sig;
    this.paramBox.textContent = '';
    this.paramBox.hidden = decls.length === 0;
    if (decls.length === 0) return;
    this.paramBox.append(el('h4', '', {}, 'Parameters'));
    for (const d of decls) {
      const cur = this.paramValues[d.name];
      const id = `as-param-${d.name}`;
      const row = el('div', 'as-param');
      row.append(el('label', '', { for: id }, d.name));
      let input: HTMLInputElement;
      if (d.kind === 'yesno') {
        input = el('input', '', { type: 'checkbox', id, 'data-param': d.name }) as HTMLInputElement;
        input.checked = typeof cur === 'boolean' ? cur : (d.default as boolean);
        input.addEventListener('change', () => this.onParam(d.name, input.checked));
      } else if (d.kind === 'number') {
        input = el('input', '', { type: 'number', step: 'any', id, 'data-param': d.name }) as HTMLInputElement;
        input.value = String(typeof cur === 'number' ? cur : d.default);
        input.addEventListener('input', () => this.onParam(d.name, input.value === '' ? String(d.default) : Number(input.value)));
      } else {
        input = el('input', '', { type: 'text', id, spellcheck: 'false', autocomplete: 'off', 'data-param': d.name }) as HTMLInputElement;
        input.value = typeof cur === 'string' ? cur : String(d.default);
        input.addEventListener('input', () => this.onParam(d.name, input.value));
      }
      row.append(input);
      this.paramBox.append(row);
    }
    const reset = el('button', 'as-btn', { type: 'button', 'data-act': 'params-reset' }, 'Reset to defaults');
    reset.addEventListener('click', () => {
      this.paramValues = {};
      this.paramSig = '';
      this.recompile();
    });
    const resetRow = el('div', 'as-row');
    resetRow.append(reset);
    this.paramBox.append(resetRow);
  }

  private onParam(name: string, value: ParamValue): void {
    this.paramValues[name] = value;
    if (this.compileTimer) clearTimeout(this.compileTimer);
    this.compileTimer = setTimeout(() => this.recompile(), COMPILE_MS);
  }

  private jumpTo(d: ScriptDiagnostic): void {
    const lines = this.lines();
    let off = 0;
    for (let i = 0; i < d.line - 1 && i < lines.length; i++) off += lines[i]!.length + 1;
    const lineLen = lines[d.line - 1]?.length ?? 0;
    const a = off + Math.min(Math.max(d.col - 1, 0), lineLen);
    const b = off + Math.min(Math.max(d.end - 1, d.col), lineLen);
    this.ta.focus();
    this.ta.setSelectionRange(a, Math.max(a, b));
    this.revealLine(d.line);
  }

  private selectLine(line: number): void {
    const lines = this.lines();
    let off = 0;
    for (let i = 0; i < line - 1 && i < lines.length; i++) off += lines[i]!.length + 1;
    this.ta.focus();
    this.ta.setSelectionRange(off, off + (lines[line - 1]?.length ?? 0));
  }

  private revealLine(line: number): void {
    const top = (line - 1) * LINE_H;
    const h = this.ta.clientHeight;
    if (top < this.ta.scrollTop + LINE_H || top > this.ta.scrollTop + h - 2 * LINE_H) this.ta.scrollTop = Math.max(0, top - h / 2);
    this.syncScroll();
  }

  // ---------------------------------------------------------------- run

  /** Work out what the extensions the script uses need; the model they were worked out for is remembered. False when nothing could be prepared. */
  private async prepare(): Promise<boolean> {
    const host = this.deps.prepareHost?.() ?? null;
    if (!host) return false;
    const program = parseScript(this.text).program;
    if (collectNeeds(program).length === 0) return false;
    if (this.preparedFor !== host.modelKey) this.prepared = {};
    this.setStatus('Working out the data the script needs...', '');
    this.prepared = { ...this.prepared, ...(await prepareScript(program, host)) };
    this.preparedFor = host.modelKey ?? '';
    return true;
  }

  /** Check with data: prepare, then compile, so the loops over extension data are checked for real. */
  async checkWithData(): Promise<CompileResult> {
    await this.prepare();
    return this.recompile();
  }

  /** Run always prepares first, then compiles and plays. */
  async runPrepared(): Promise<RunResult> {
    if (!parseScript(this.text).program.task) await this.prepare();
    return this.run();
  }

  run(): RunResult {
    this.recompile();
    const text = this.text;
    if (this.last?.task) return this.runTask(text);
    const res = runScript(text, this.optionsFor(paramDecls(parseScript(text).program)), this.deps.player(), {
      onLine: (line) => this.setPlaying(line),
      onEnd: () => {
        this.running = false;
        this.setPlaying(null);
        this.setStatus('Finished.', 'good');
        this.updateButtons();
        this.managePoll();
      },
    });
    this.running = res.ok;
    if (res.ok) this.setStatus(res.message, 'good');
    else {
      const first = res.errors.find((e) => e.severity === 'error');
      if (first) this.jumpTo(first);
      this.setStatus(res.message, 'bad');
    }
    this.updateButtons();
    this.managePoll();
    return res;
  }

  /** Run the text as a task: statement by statement on the live viewer. Resolves at once; the end shows in the status line and the log. */
  private runTask(text: string): RunResult {
    const first = this.diags.find((e) => e.severity === 'error');
    if (first) {
      this.jumpTo(first);
      this.setStatus(formatDiagnostic(first), 'bad');
      return { ok: false, message: formatDiagnostic(first), errors: this.diags, score: null };
    }
    const run = this.deps.runTask;
    if (!run) {
      const m = 'A task cannot run here: this build has no task host.';
      this.setStatus(m, 'bad');
      return { ok: false, message: m, errors: this.diags, score: null };
    }
    if (this.taskCtl) return { ok: false, message: 'A task is already running.', errors: this.diags, score: null };
    const ctl = new AbortController();
    this.taskCtl = ctl;
    this.running = true;
    this.taskLog = [];
    this.taskResult = null;
    this.logBox.textContent = '';
    this.logBox.hidden = true;
    void this.clearTint();
    this.showChecks(null);
    const compileDiags = this.diags;
    this.setStatus('The task is starting...', '');
    this.updateButtons();
    const addLog = (line: string): void => {
      this.taskLog.push(line);
      this.logBox.hidden = false;
      this.logBox.append(el('li', '', {}, line));
      this.logBox.scrollTop = this.logBox.scrollHeight;
    };
    void run(text, {
      params: this.params(),
      signal: ctl.signal,
      onProgress: (p) => {
        this.setPlaying(p.line);
        this.setStatus(`Line ${p.line}: ${p.what} (step ${p.step}, ${p.ops} operator${p.ops === 1 ? '' : 's'} so far)`, '');
      },
      onLog: addLog,
      onWait: (t) => { this.setStatus(t ?? 'The task is starting...', ''); },
    }).then((res) => {
      this.taskResult = res;
      this.showChecks(res.checks && res.results ? { checks: res.checks, results: res.results } : null);
      this.diags = [...compileDiags.filter((d) => d.severity !== 'error'), ...res.diagnostics];
      this.renderProblems();
      const tail = res.undoable ? ' Undo takes it all back in one step.' : '';
      const notUndone = res.notUndone.length ? ` Not undoable: ${res.notUndone.join(', ')}.` : '';
      this.setStatus(`${res.message}${tail}${notUndone}`, res.ok ? 'good' : 'bad');
      if (!res.ok && res.line) this.revealLine(res.line);
    }, (e: unknown) => {
      this.setStatus(`The task failed: ${e instanceof Error ? e.message : 'unknown error'}.`, 'bad');
    }).finally(() => {
      this.taskCtl = null;
      this.running = false;
      this.setPlaying(null);
      this.render();
      this.updateButtons();
    });
    return { ok: true, message: 'The task is running.', errors: compileDiags, score: null };
  }

  // ---------------------------------------------------------------- checks

  /** One line for each rule of the last run: its name (a click selects its failures), the severity and the counts (a click on the failed count tints them). Texts only: textContent, never markup. */
  private showChecks(run: { checks: CheckSummary[]; results: CheckRow[] } | null): void {
    this.checkRun = run;
    this.checkBox.textContent = '';
    this.checkBox.hidden = !run || run.checks.length === 0;
    if (!run) return;
    for (const c of run.checks) {
      const bad = c.fail > 0;
      const li = el('li', `as-check${bad ? ' bad' : c.warning > 0 || c.error > 0 ? ' warn' : ''}`, { 'data-check-rule': c.rule });
      const wrong = bad || c.warning > 0;
      const name = wrong && this.deps.selectElements
        ? el('button', 'as-rule', { type: 'button', 'data-act': 'check-select', 'data-check': c.rule, title: 'Select the elements that failed' }, c.rule)
        : el('span', 'as-rule', {}, c.rule);
      li.append(name, el('span', 'as-sev', {}, c.severity === 'warning' ? 'warning rule' : 'rule'));
      const n = (cls: string, count: number, label: string): HTMLElement => el('span', `as-n ${cls}${count > 0 ? ' on' : ''}`, { 'data-count': cls }, `${count} ${label}`);
      li.append(n('pass', c.pass, 'passed'));
      const failEl = bad && this.deps.tintElements
        ? el('button', `as-n fail on${this.tintedRule === c.rule ? ' tinted' : ''}`, { type: 'button', 'data-act': 'check-tint', 'data-check': c.rule, 'data-count': 'fail', title: this.tintedRule === c.rule ? 'Take the tint off' : 'Tint the elements that failed red' }, `${c.fail} failed`)
        : n('fail', c.fail, 'failed');
      li.append(failEl, n('warning', c.warning, c.warning === 1 ? 'warning' : 'warnings'), n('notchecked', c.notChecked, 'not checked'), n('error', c.error, c.error === 1 ? 'error' : 'errors'));
      this.checkBox.append(li);
    }
  }

  /** The elements of a rule that failed or have a warning. */
  private failuresOf(rule: string): string[] {
    return this.checkRun ? failureIds(this.checkRun, rule) : [];
  }

  selectFailures(rule: string): void {
    const ids = this.failuresOf(rule);
    if (ids.length === 0) {
      this.setStatus(`"${rule}" has no failures to select.`, '');
      return;
    }
    this.deps.selectElements?.(ids);
    this.setStatus(`Selected the ${ids.length} element${ids.length === 1 ? '' : 's'} of "${rule}" that failed.`, 'good');
  }

  /** Tint the failures of a rule red; a second click on the same rule takes the tint off. One rule is tinted at a time. */
  async tintFailures(rule: string): Promise<void> {
    const tint = this.deps.tintElements;
    if (!tint) return;
    const was = this.tintedRule;
    await this.clearTint();
    if (was === rule) {
      this.setStatus(`Took the tint of "${rule}" off.`, '');
      return;
    }
    const ids = this.failuresOf(rule);
    if (ids.length === 0) return;
    this.tintedRule = rule;
    this.tintedIds = ids;
    await tint(ids, true);
    this.showChecks(this.checkRun);
    this.setStatus(`Tinted the ${ids.length} element${ids.length === 1 ? '' : 's'} of "${rule}" that failed. Click the count again to take the tint off.`, 'good');
  }

  private async clearTint(): Promise<void> {
    if (this.tintedRule === null) return;
    const ids = this.tintedIds;
    this.tintedRule = null;
    this.tintedIds = [];
    await this.deps.tintElements?.(ids, false);
    if (this.checkRun) this.showChecks(this.checkRun);
  }

  /** Compile the text and open the video export for it. */
  record(): void {
    this.recompile();
    const name = cleanName(this.nameIn.value) || 'script';
    const first = this.diags.find((e) => e.severity === 'error');
    if (first) {
      this.jumpTo(first);
      this.setStatus(formatDiagnostic(first), 'bad');
      return;
    }
    this.deps.record?.(this.text, name, this.params());
  }

  private togglePause(): void {
    const p = this.deps.player();
    if (!p || !p.playing) return;
    if (p.paused) p.resume();
    else p.pause();
    this.setStatus(p.paused ? 'Paused.' : 'Playing.', '');
    this.updateButtons();
  }

  stop(): void {
    if (this.taskCtl) {
      this.taskCtl.abort();
      this.setStatus('Stopping the task after this statement...', '');
      return;
    }
    const p = this.deps.player();
    try {
      p?.stop();
    } catch {
      /* a player that fails to stop is already stopped */
    }
    const was = this.running;
    this.running = false;
    this.setPlaying(null);
    if (was) this.setStatus('Stopped.', '');
    this.updateButtons();
    this.managePoll();
  }

  private setPlaying(line: number | null): void {
    if (line === this.playingLine) return;
    this.playingLine = line;
    this.render();
    if (line !== null && this.mounted && document.activeElement !== this.ta) this.revealLine(line);
    this.updateButtons();
  }

  /** Poll the player while a script plays: it may stop from elsewhere (the Escape key, another feature). */
  private managePoll(): void {
    const need = this.running && this.visible;
    if (need && !this.pollTimer) {
      this.pollTimer = setInterval(() => {
        const p = this.deps.player();
        if (this.running && p && !p.playing) {
          this.running = false;
          this.setPlaying(null);
          this.setStatus('Finished.', 'good');
        }
        this.updateButtons();
        if (!this.running) this.managePoll();
      }, 400);
    } else if (!need && this.pollTimer) {
      clearInterval(this.pollTimer);
      this.pollTimer = null;
    }
  }

  // ---------------------------------------------------------------- saved scripts

  private reloadDoc(first: boolean): void {
    const key = this.deps.modelKey();
    if (!first && key === this.docKey) return;
    this.docKey = key;
    this.doc = loadDoc(this.deps.storage, key);
    this.fillSaved();
    if (this.doc.draft && (first || this.ta.value.trim() === '')) {
      this.ta.value = this.doc.draft.text;
      this.nameIn.value = this.doc.draft.name;
      const saved = findScript(this.doc, this.doc.draft.name);
      this.savedText = saved ? saved.text : null;
    }
    this.updateButtons();
  }

  private fillSaved(): void {
    const sel = this.savedSel;
    sel.textContent = '';
    sel.append(el('option', '', { value: '' }, this.doc.scripts.length ? `Saved (${this.doc.scripts.length})` : 'No saved scripts'));
    for (const s of this.doc.scripts) sel.append(el('option', '', { value: s.name }, s.name));
    const cur = findScript(this.doc, this.nameIn?.value ?? '');
    sel.value = cur ? cur.name : '';
  }

  private saveDraft(): void {
    this.draftTimer = null;
    if (!this.mounted) return;
    this.doc = { ...this.doc, draft: { name: cleanName(this.nameIn.value), text: this.ta.value } };
    saveDoc(this.deps.storage, this.docKey, this.doc);
  }

  /** Save the text under the name in the name box (a new name if it is empty). Returns the name. */
  save(name?: string): string {
    const wanted = cleanName(name ?? this.nameIn.value);
    const n = wanted || uniqueScriptName(this.doc, 'Script');
    this.nameIn.value = n;
    this.doc = upsertScript({ ...this.doc, draft: { name: n, text: this.ta.value } }, n, this.ta.value);
    const ok = saveDoc(this.deps.storage, this.docKey, this.doc);
    this.savedText = this.ta.value;
    this.fillSaved();
    this.updateButtons();
    if (ok) this.deps.toast?.(`Saved "${n}"`);
    this.setStatus(ok ? `Saved "${n}" for this model.` : 'The browser refused to store the script. Export it to keep it.', ok ? 'good' : 'bad');
    return n;
  }

  /** Load a saved script into the editor. False when there is none of that name. */
  load(name: string): boolean {
    const s = findScript(this.doc, name);
    if (!s) return false;
    this.setText(s.text, s.name);
    this.savedText = s.text;
    this.fillSaved();
    this.setStatus(`Loaded "${s.name}".`, '');
    this.recompile();
    return true;
  }

  private armDelete(): void {
    const name = cleanName(this.nameIn.value);
    if (!name || !findScript(this.doc, name)) return;
    if (!this.delBtn.classList.contains('armed')) {
      this.delBtn.classList.add('armed');
      this.delBtn.textContent = 'Click again to delete';
      if (this.delTimer) clearTimeout(this.delTimer);
      this.delTimer = setTimeout(() => this.updateButtons(), 3000);
      return;
    }
    this.remove(name);
  }

  remove(name: string): boolean {
    if (!findScript(this.doc, name)) return false;
    this.doc = removeScript(this.doc, name);
    saveDoc(this.deps.storage, this.docKey, this.doc);
    this.fillSaved();
    this.savedText = null;
    this.updateButtons();
    this.setStatus(`Deleted "${name}". The text stays in the editor.`, '');
    return true;
  }

  /** The saved scripts of this model. */
  list(): Array<{ name: string; chars: number }> {
    return this.doc.scripts.map((s) => ({ name: s.name, chars: s.text.length }));
  }

  // ---------------------------------------------------------------- examples, files

  private openExamples(): void {
    openMenu({
      at: this.examplesBtn,
      label: 'Example scripts',
      heading: 'Examples',
      items: allExamples().map((e) => ({ label: e.title, act: e.id, title: e.about, help: 'Script tab/Example' })),
      onPick: (id) => this.loadExample(id),
      returnFocus: this.examplesBtn,
    });
  }

  /** Put a text made by the viewer (the 4D film) into the editor under a name, unsaved; the status line says what it is. */
  loadGenerated(text: string, name: string, status: string): void {
    this.setText(text, name);
    this.savedText = null;
    const r = this.recompile();
    if (!r.errors.some((e) => e.severity === 'error')) this.setStatus(status, 'good');
  }

  loadExample(id: string): boolean {
    const ex = allExamples().find((e) => e.id === id);
    if (!ex) return false;
    // the 4D example plays the plan "Demo": build the demo plan of the model on screen when there is none yet
    if (/schedule\s+"Demo"/.test(ex.text) && !getPlan('Demo')) {
      try {
        const demo = (window as unknown as { __xray4d?: { demoPlan(): FourDPlan } }).__xray4d?.demoPlan();
        if (demo) registerPlan('Demo', demo);
      } catch { /* no model: the example then reports the unknown plan */ }
    }
    // an example that `use`s a library: save the library with it, unless a script of that name exists
    if (ex.library && !findScript(this.doc, ex.library.name)) {
      this.doc = upsertScript(this.doc, ex.library.name, ex.library.text);
      saveDoc(this.deps.storage, this.docKey, this.doc);
      this.fillSaved();
    }
    this.setText(ex.text, ex.title);
    this.savedText = null;
    this.setStatus(`Loaded the example "${ex.title}". ${ex.about}`, '');
    this.recompile();
    return true;
  }

  exportFile(): string {
    const name = cleanName(this.nameIn.value) || 'script';
    const file = exportFileName(name);
    const text = exportText(this.ta.value);
    (this.deps.download ?? downloadScript)(file, text);
    this.setStatus(`Exported ${file}.`, '');
    return file;
  }

  private async importFile(): Promise<void> {
    const f = this.fileIn.files?.[0];
    this.fileIn.value = '';
    if (!f) return;
    try {
      const content = await f.text();
      const r = importText(f.name, content);
      if ('error' in r) {
        this.setStatus(r.error, 'bad');
        return;
      }
      this.setText(r.text, r.name);
      this.savedText = null;
      this.setStatus(`Imported ${f.name}.`, 'good');
      this.recompile();
    } catch {
      this.setStatus('The file could not be read.', 'bad');
    }
  }

  // ---------------------------------------------------------------- for smokes

  state(): ScriptPanelState {
    const sc = this.last?.score ?? null;
    const errs = this.diags.filter((d) => d.severity === 'error').length;
    const p = this.deps.player();
    return {
      name: this.mounted ? cleanName(this.nameIn.value) : '',
      dirty: this.mounted ? this.savedText !== this.ta.value : false,
      errors: errs,
      warnings: this.diags.length - errs,
      cues: sc ? sc.cues.length : null,
      duration: sc ? sc.duration : null,
      playingLine: this.playingLine,
      status: this.status,
      running: this.running,
      paused: p?.paused ?? false,
      params: (this.last?.params ?? []).map((d) => ({ name: d.name, kind: d.kind, value: d.value })),
      task: !!this.last?.task,
      taskLog: [...this.taskLog],
      taskResult: this.taskResult,
      checks: this.checkRun?.checks ?? [],
      tintedRule: this.tintedRule,
    };
  }
}


const downloadScript = (fileName: string, text: string): void => downloadData(fileName, text, 'text/plain;charset=utf-8');
