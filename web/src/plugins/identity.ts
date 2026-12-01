// Element ids and the rebar mapping round trip: the runtime, the params section `identity`, the dialogs (Export for rebar mapping…, Import
// rebar mapping…), the coverage panel in the Concrete tool and window.__xrayIdentity for scripts and the smoke test.
// Core: src/identity/*; docs: manual 18B, docs/design/concrete-v2.md, concrete-export.md.
//
//   window.__xrayIdentity = { resolution(), setResolution(mm), concreteCount(), compute(), checks(), typedSets(), exportRebar(opts), lastOutputs(),
//                             importText(name, text, manifestText?), coverage(), markNone(uids, reason), select(status), tint(on), openExport(), openImport() }

import type { AppPlugin, ViewerApp } from '../app';
import { registerAction } from '../input/actions';
import { downloadBlob } from '../cinematic/flythrough';
import { registerParamSection } from '../ui/params';
import { el } from '../ui/dom';
import { button, check, note, row, section } from '../tools/ui';
import type { Computed } from '../identity/compute';
import type { Finding } from '../identity/checks';
import { needsConfirmation } from '../identity/checks';
import type { ConcreteManifest } from '../identity/manifest';
import { ImportRefused, STATUSES, STATUS_LABEL } from '../identity/mapping';
import type { Coverage, CoverageItem, MapStatus } from '../identity/mapping';
import { IdentityRuntime } from '../identity/runtime';
import type { ClassifyLike } from '../identity/runtime';
import { IDENTITY_SECTION, identityResolution, onIdentityResolution, paramSection, resolutionWarning, setIdentityResolution } from '../identity/settings';
import { validateManifest } from '../identity/manifest';
import { DEFAULT_REFERENCE_NAMES } from '../identity/returned';
import { createMappingPersistence } from '../identity/mappingStore';
import type { ImportRecord } from '../identity/mappingStore';
import { startSave } from '../ifcsave/client';
import type { ExportOutput } from '../identity/export';

declare global {
  interface Window { __xrayIdentity?: IdentityApi }
}

export interface IdentityApi {
  resolution(): number;
  setResolution(v: unknown): number;
  concreteCount(): number;
  compute(): Promise<Computed>;
  checks(): Promise<Finding[]>;
  typedSets: IdentityRuntime['typedSets'];
  exportRebar(o?: { confirmed?: boolean; target?: 'download' | 'none'; previousManifestText?: string }): Promise<{ exportId: string; elements: number; files: Array<{ name: string; bytes: number }>; manifestName: string; findings: Finding[]; manifest: ConcreteManifest }>;
  lastOutputs(): Array<{ name: string; blob: Blob }>;
  importText(name: string, text: string, manifestText?: string): Promise<Coverage>;
  coverage(): Coverage | null;
  markNone(uids: string[], reason: string): void;
  select(status: MapStatus | 'all'): number;
  tint(on: boolean): void;
  openExport(): void;
  openImport(): void;
  runtime(): IdentityRuntime;
}

let runtime: IdentityRuntime | null = null;
const hosts: HTMLElement[] = [];
/** What to undo when a block host leaves the page (the Concrete tool's drawer closes). */
let refreshHook: (() => void) | null = null;
const disposers = new WeakMap<HTMLElement, () => void>();
let builder: (() => HTMLElement) | null = null;
export const identityRuntime = (): IdentityRuntime | null => runtime;

const STATUS_RGB: Record<MapStatus, [number, number, number]> = {
  mapped: [0.23, 0.65, 0.33], unmapped: [0.88, 0.63, 0.19], stale: [0.9, 0.4, 0.15], conflict: [0.84, 0.27, 0.27], orphan: [0.61, 0.35, 0.82], none: [0.29, 0.56, 0.85],
};
const STATUS_CSS: Record<MapStatus, string> = { mapped: '#3aa655', unmapped: '#e0a030', stale: '#e6661f', conflict: '#d64545', orphan: '#9b59d0', none: '#4a90d9' };

const STYLE_ID = 'xid-style';
const CSS = `
.xid-back{position:fixed;inset:0;background:rgba(0,0,0,.45);z-index:2000;display:flex;align-items:center;justify-content:center;padding:16px}
.xid-back[hidden]{display:none}
.xid-box{background:var(--xr-panel,#1e2126);color:var(--xr-fg,#e6e8eb);border:1px solid #4a505a;border-radius:8px;max-width:640px;width:100%;max-height:90vh;overflow:auto;padding:16px;font:13px/1.45 system-ui,sans-serif}
.xid-box h2{margin:0 0 8px;font-size:16px}
.xid-dim{opacity:.75}.xid-warn{color:#e0a030}.xid-err{color:#e06060}
.xid-row{display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap;margin-top:10px}
.xid-find{margin:4px 0;padding:6px 8px;border-left:3px solid #8a8f98;background:rgba(255,255,255,.04)}
.xid-find.confirm{border-left-color:#e0a030}
.xid-btn{padding:5px 12px;border-radius:5px;border:1px solid #5a606a;background:#2b3038;color:inherit;cursor:pointer}
.xid-btn.primary{background:#2f6fd0;border-color:#2f6fd0;color:#fff}.xid-btn:disabled{opacity:.5;cursor:default}
.xid-btn:focus-visible,.xid-box input:focus-visible,.xid-box summary:focus-visible{outline:2px solid #3b9cff;outline-offset:1px}
.xid-cov table{border-collapse:collapse;width:100%;font-size:11px;table-layout:fixed}.xid-cov td:first-child,.xid-cov th:first-child{width:24%}.xid-cov td:nth-child(2),.xid-cov th:nth-child(2){width:26%}.xid-cov td,.xid-cov th{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.xid-cov td,.xid-cov th{padding:2px 4px;text-align:right;border-bottom:1px solid #3a3f47}
.xid-cov td:first-child,.xid-cov th:first-child,.xid-cov td:nth-child(2),.xid-cov th:nth-child(2){text-align:left}
.xid-chip{display:inline-block;padding:1px 7px;border-radius:9px;margin:1px 3px 1px 0;font-size:11px;color:#111}
.xid-list{max-height:180px;overflow:auto;font-size:12px}.xid-item{display:flex;gap:6px;align-items:center;padding:1px 0}
.xid-item span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
`;
function ensureStyle(): void {
  if (document.getElementById(STYLE_ID)) return;
  const st = document.createElement('style');
  st.id = STYLE_ID;
  st.textContent = CSS;
  document.head.appendChild(st);
}

const plural = (n: number, w: string): string => `${n} ${w}${n === 1 ? '' : 's'}`;
const readText = (f: File): Promise<string> => (typeof f.text === 'function' ? f.text() : new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(String(r.result)); r.onerror = () => rej(r.error); r.readAsText(f, 'latin1'); }));

// ---------------------------------------------------------------- dialogs

class Modal {
  readonly back = el('div', 'xid-back', { hidden: '' });
  readonly box = el('div', 'xid-box', { role: 'dialog', 'aria-modal': 'true' });
  body: HTMLElement = el('div');
  private readonly onKey = (ev: KeyboardEvent): void => { if (ev.key === 'Escape') { ev.stopPropagation(); this.hide(); } };
  constructor(title: string, id: string) {
    ensureStyle();
    this.box.setAttribute('aria-labelledby', id);
    this.box.append(el('h2', undefined, { id }, title), this.body);
    this.back.append(this.box);
    this.back.addEventListener('mousedown', (ev) => { if (ev.target === this.back) this.hide(); });
    document.body.appendChild(this.back);
  }
  get visible(): boolean { return !this.back.hidden; }
  show(): void { this.back.hidden = false; document.addEventListener('keydown', this.onKey, true); }
  hide(): void { this.back.hidden = true; document.removeEventListener('keydown', this.onKey, true); }
  set(body: HTMLElement): void { this.body.replaceWith(body); this.body = body; }
}

const btn = (label: string, onClick: () => void, o: { primary?: boolean; disabled?: boolean; testid?: string; help?: string } = {}): HTMLButtonElement => {
  const b = el('button', `xid-btn${o.primary ? ' primary' : ''}`, { type: 'button', ...(o.testid ? { 'data-testid': o.testid } : {}), ...(o.help ? { 'data-help-key': o.help } : {}) }, label);
  b.disabled = o.disabled === true;
  b.addEventListener('click', onClick);
  return b;
};

export const identityPlugin: AppPlugin = (() => {
  let app: ViewerApp | null = null;
  let exportDlg: ExportDialog | null = null;
  let importDlg: ImportDialog | null = null;
  let lastBlobs: Array<{ name: string; blob: Blob }> = [];
  let tintSaved: Map<number, [number, number, number]> | null = null;
  const listeners = new Set<() => void>();
  const changed = (): void => { for (const l of listeners) l(); };
  const rt = (): IdentityRuntime => { if (!runtime) throw new Error('The identity runtime is not installed.'); return runtime; };

  const classify = (): ClassifyLike | undefined => (window as unknown as { __xrayClassify?: ClassifyLike }).__xrayClassify;

  async function writeOut(out: ExportOutput, target: 'download' | 'none'): Promise<Array<{ name: string; blob: Blob }>> {
    const blobs = [
      ...out.files.map((f) => ({ name: f.outName, blob: new Blob(f.parts, { type: 'application/octet-stream' }) })),
      { name: out.manifestName, blob: new Blob([out.manifestText], { type: 'application/json' }) },
    ];
    lastBlobs = blobs;
    if (target === 'download') for (const [i, b] of blobs.entries()) { if (i > 0) await new Promise((r) => setTimeout(r, 300)); downloadBlob(b.blob, b.name); }
    return blobs;
  }

  async function runExport(o: { confirmed?: boolean; target?: 'download' | 'none'; previous?: ConcreteManifest; onProgress?(d: number, t: number): void } = {}): Promise<{ out: ExportOutput; findings: Finding[] }> {
    const r = await rt().exportRebar({ ...(o.confirmed !== undefined ? { confirmed: o.confirmed } : {}), ...(o.previous ? { previous: o.previous } : {}), ...(o.onProgress ? { onProgress: o.onProgress } : {}) });
    const blobs = await writeOut(r, o.target ?? 'download');
    await rt().recordExport(r, blobs, r.findings);
    changed();
    return { out: r, findings: r.findings };
  }

  const clearTint = (): void => {
    if (!tintSaved || !app) return;
    const color = app.renderer.state.color;
    for (const [id, c] of tintSaved) { color[id * 3] = c[0]; color[id * 3 + 1] = c[1]; color[id * 3 + 2] = c[2]; }
    tintSaved = null;
    app.renderer.markDirty();
  };
  const tint = (on: boolean): void => {
    clearTint();
    const cov = runtime?.coverage;
    if (!on || !cov || !app) return;
    const color = app.renderer.state.color;
    const saved = new Map<number, [number, number, number]>();
    for (const it of cov.items) {
      if (it.index === undefined) continue;
      const o = it.index * 3;
      saved.set(it.index, [color[o]!, color[o + 1]!, color[o + 2]!]);
      const c = STATUS_RGB[it.status];
      color[o] = c[0]; color[o + 1] = c[1]; color[o + 2] = c[2];
    }
    tintSaved = saved;
    app.renderer.markDirty();
  };
  const selectStatus = (status: MapStatus | 'all'): number => {
    const cov = runtime?.coverage;
    if (!cov || !app) return 0;
    const ids = cov.items.filter((i) => (status === 'all' || i.status === status) && i.index !== undefined).map((i) => i.index!);
    app.selectIds(ids);
    return ids.length;
  };

  // ------------------------------------------------------------ export dialog
  class ExportDialog extends Modal {
    private state: { computed?: Computed; findings: Finding[]; msg: string; err: string; busy: boolean; confirmed: boolean; previous?: ConcreteManifest; progress: number } = { findings: [], msg: '', err: '', busy: false, confirmed: false, progress: 0 };
    constructor() { super('Export for rebar mapping', 'xid-export-title'); this.box.dataset['testid'] = 'identity-export-dialog'; }
    async open(): Promise<void> {
      this.state = { findings: [], msg: '', err: '', busy: true, confirmed: false, progress: 0 };
      this.show();
      this.render();
      try {
        const c = await rt().compute({ ...(this.state.previous ? { previous: this.state.previous } : {}), onProgress: (d, t) => { this.state.progress = t ? d / t : 1; } });
        this.state.computed = c;
        this.state.findings = rt().checks(c);
      } catch (e) { this.state.err = e instanceof Error ? e.message : String(e); }
      this.state.busy = false;
      this.render();
    }
    private render(): void {
      const s = this.state;
      const body = el('div');
      body.style.cssText = 'display:flex;flex-direction:column;gap:8px';
      const n = s.computed?.records.length ?? 0;
      const srcs = rt().sources();
      body.append(el('p', 'xid-dim', undefined, 'The file is written as a copy: your original bytes stay as they are, and one block with the element ids (XR_Identity) and the concrete sets is added. A sidecar file lists every id with its exact box, so the import never has to recompute one. Nothing leaves your computer.'));
      if (s.busy) body.append(el('p', undefined, undefined, `Measuring the elements... ${Math.round(s.progress * 100)}%`));
      else if (!s.err) {
        body.append(el('p', undefined, { 'data-role': 'summary' }, `${plural(n, 'element')} get an id at ${identityResolution()} mm (scheme xr-uid/1). ${plural(srcs.length, 'source file')}: ${srcs.map((x) => x.fileName).join(', ') || 'none'}.`));
        for (const f of s.findings) {
          const d = el('div', `xid-find${f.confirm ? ' confirm' : ''}`, { 'data-kind': f.kind });
          d.append(el('strong', undefined, undefined, `${plural(f.count, 'element')}: `), document.createTextNode(f.message));
          body.append(d);
        }
        if (s.findings.length === 0) body.append(el('p', 'xid-dim', undefined, 'The pre-export checks found nothing to report.'));
        if (needsConfirmation(s.findings)) {
          const lab = el('label', undefined, { 'data-role': 'confirm' });
          const cb = el('input', undefined, { type: 'checkbox' });
          cb.checked = s.confirmed;
          cb.addEventListener('change', () => { s.confirmed = cb.checked; this.render(); });
          lab.append(cb, document.createTextNode(' I have read these findings. Export anyway; they are written into the manifest.'));
          body.append(lab);
        }
        const prev = el('label', 'xid-dim');
        const input = el('input', undefined, { type: 'file', accept: '.json', 'data-role': 'previous' });
        input.addEventListener('change', () => {
          const f = input.files?.[0];
          if (!f) return;
          void readText(f).then((t) => {
            try { const m = JSON.parse(t) as ConcreteManifest; const bad = validateManifest(m); if (bad.length) throw new Error(bad[0]); s.previous = m; s.msg = `Earlier export ${m.exportId} loaded: moved elements get PreviousUid.`; void this.open2(); } catch (e) { s.err = `That is not a manifest: ${e instanceof Error ? e.message : String(e)}`; this.render(); }
          });
        });
        prev.append('Earlier export (optional, its .xray-concrete.json) for PreviousUid: ', input);
        body.append(prev);
      }
      if (s.err) body.append(el('p', 'xid-err', { role: 'alert' }, s.err));
      if (s.msg) body.append(el('p', 'xid-dim', { role: 'status', 'data-role': 'message' }, s.msg));
      const rowEl = el('div', 'xid-row');
      const can = !s.busy && !s.err && n > 0 && (!needsConfirmation(s.findings) || s.confirmed);
      rowEl.append(btn('Close', () => this.hide()), btn('Export', () => void this.go(), { primary: true, disabled: !can, testid: 'identity-export-go' }));
      body.append(rowEl);
      this.set(body);
    }
    private async open2(): Promise<void> { await this.open(); }
    private async go(): Promise<void> {
      const s = this.state;
      s.busy = true; s.err = ''; this.render();
      try {
        const { out, findings } = await runExport({ confirmed: s.confirmed, ...(s.previous ? { previous: s.previous } : {}) });
        s.msg = `Exported ${out.files.map((f) => f.outName).join(', ')} and ${out.manifestName}: ${plural(out.manifest.elements.length, 'element')}, export ${out.manifest.exportId}${findings.length ? `, ${plural(findings.filter((f) => f.confirm).length, 'confirmed finding')}` : ''}.`;
      } catch (e) { s.err = e instanceof Error ? e.message : String(e); }
      s.busy = false;
      this.render();
    }
  }

  // ------------------------------------------------------------ import dialog
  class ImportDialog extends Modal {
    private msg = ''; private err = ''; private busy = false; private manifest: ConcreteManifest | null = null; private refNames = DEFAULT_REFERENCE_NAMES.join(', ');
    constructor() { super('Import rebar mapping', 'xid-import-title'); this.box.dataset['testid'] = 'identity-import-dialog'; }
    open(): void { this.msg = ''; this.err = ''; this.busy = false; this.show(); this.render(); }
    private render(): void {
      const body = el('div');
      body.style.cssText = 'display:flex;flex-direction:column;gap:8px';
      const r = runtime;
      const have = this.manifest ?? r?.lastExport ?? null;
      body.append(el('p', 'xid-dim', undefined, 'Pick the IFC the rebar tool returned, or a CSV with the columns Uid, DetailRef and ExportId. Only the pairs of id and rebar detail are read. Matching is an exact lookup in the manifest of that export.'));
      body.append(el('p', have ? undefined : 'xid-warn', { 'data-role': 'against' }, have ? `Matched against export ${have.exportId} (${plural(have.elements.length, 'element')}, ${have.identity.resolutionMm} mm).` : 'No export in this session: open the manifest (.xray-concrete.json) of the export first.'));
      const mf = el('label', 'xid-dim');
      const mi = el('input', undefined, { type: 'file', accept: '.json', 'data-role': 'manifest' });
      mi.addEventListener('change', () => {
        const f = mi.files?.[0];
        if (!f) return;
        void readText(f).then((t) => { try { const m = JSON.parse(t) as ConcreteManifest; const bad = validateManifest(m); if (bad.length) throw new Error(bad[0]); this.manifest = m; this.err = ''; } catch (e) { this.err = `That is not a manifest: ${e instanceof Error ? e.message : String(e)}`; } this.render(); });
      });
      mf.append('Manifest of the export (optional): ', mi);
      const rl = el('label', 'xid-dim');
      const ri = el('input', undefined, { type: 'text', value: this.refNames, 'aria-label': 'Property names that carry the rebar reference', 'data-role': 'ref-names', size: '34' });
      ri.addEventListener('change', () => { this.refNames = ri.value; });
      rl.append('Reference property names: ', ri);
      const fl = el('label');
      const fi = el('input', undefined, { type: 'file', accept: '.ifc,.csv,.txt', 'data-role': 'returned', 'data-testid': 'identity-import-file' });
      fl.append('Returned file: ', fi);
      fi.addEventListener('change', () => {
        const f = fi.files?.[0];
        if (!f || !runtime) return;
        runtime.referenceNames = ri.value.split(',').map((x) => x.trim()).filter(Boolean);
        this.busy = true; this.err = ''; this.msg = ''; this.render();
        void runtime!.importMapping({ name: f.name, blob: f }, this.manifest ?? undefined).then((cov) => {
          this.msg = `${f.name}: ${STATUSES.map((st) => `${cov.counts[st]} ${STATUS_LABEL[st].toLowerCase()}`).join(', ')}.`;
          changed();
        }).catch((e) => { this.err = e instanceof ImportRefused ? e.message : `Could not read the file: ${e instanceof Error ? e.message : String(e)}`; }).finally(() => { this.busy = false; this.render(); });
      });
      body.append(mf, rl, fl);
      if (this.busy) body.append(el('p', undefined, undefined, 'Reading...'));
      if (this.err) body.append(el('p', 'xid-err', { role: 'alert', 'data-role': 'error' }, this.err));
      if (this.msg) body.append(el('p', undefined, { role: 'status', 'data-role': 'message' }, this.msg));
      const rowEl = el('div', 'xid-row');
      rowEl.append(btn('Close', () => this.hide()));
      body.append(rowEl);
      this.set(body);
    }
  }

  const openExport = (): void => { void (exportDlg ??= new ExportDialog()).open(); };
  const openImport = (): void => (importDlg ??= new ImportDialog()).open();

  // ------------------------------------------------------------ the block in the Concrete tool
  const block = { root: null as HTMLElement | null };
  function buildBlock(): HTMLElement {
    ensureStyle();
    const root = el('details', 'xc-identity', { 'data-testid': 'classify-identity' }) as HTMLDetailsElement;
    root.open = true;
    root.append(el('summary', undefined, undefined, 'Concrete element ids'));
    root.setAttribute('data-help-key', 'Concrete tool/Concrete element ids');
    const msg = el('div', 'xt-note', { role: 'status', 'data-role': 'identity-message' });
    const resLabel = el('label', 'xt-slider', { 'data-help-key': 'Concrete tool/Element id resolution (mm)' });
    const input = el('input', 'xt-num', { type: 'number', min: '1', max: '1000', step: '1', 'aria-label': 'Element id resolution in millimetres', 'data-role': 'identity-resolution' }) as HTMLInputElement;
    input.value = String(identityResolution());
    input.style.width = '5em';
    input.addEventListener('change', () => {
      try { msg.textContent = ''; setIdentityResolution(input.value); } catch (e) { msg.textContent = e instanceof Error ? e.message : String(e); input.value = String(identityResolution()); }
    });
    resLabel.append(el('span', 'xt-lbl', undefined, 'Element id resolution (mm)'), input);
    const exp = button('Export for rebar mapping…', openExport, { title: 'Write the IFC with element ids and the concrete sets, and the sidecar manifest' });
    const imp = button('Import rebar mapping…', openImport, { title: 'Read the rebar details that came back (IFC or CSV) and show the coverage' });
    exp.setAttribute('data-testid', 'identity-export');
    imp.setAttribute('data-testid', 'identity-import');
    const cov = el('div', 'xid-cov', { 'data-testid': 'identity-coverage' });
    root.append(resLabel, row(exp, imp), msg, cov);
    const paint = (): void => {
      const n = runtime?.concreteCount() ?? 0;
      exp.setDisabled(n === 0 ? 'No element has a concrete role yet. Classify with the Concrete switch on first.' : false);
      imp.setDisabled(false);
      input.value = String(identityResolution());
      cov.replaceChildren();
      const c = runtime?.coverage;
      if (!c) return;
      cov.append(section('Coverage'));
      const counts = el('div', undefined, { 'data-role': 'coverage-counts' });
      for (const st of STATUSES) { const chip = el('span', 'xid-chip', { 'data-status': st, style: `background:${STATUS_CSS[st]}` }, `${STATUS_LABEL[st]} ${c.counts[st]}`); counts.append(chip); }
      if (c.counts.recheck) counts.append(el('span', 'xid-chip', { style: 'background:#ccc' }, `Recheck ${c.counts.recheck}`));
      cov.append(counts);
      cov.append(row(
        button('Select unmapped', () => { msg.textContent = `${plural(selectStatus('unmapped'), 'element')} selected.`; }),
        button('Select stale', () => { msg.textContent = `${plural(selectStatus('stale'), 'element')} selected.`; }),
        button('Select conflicts', () => { msg.textContent = `${plural(selectStatus('conflict'), 'element')} selected.`; }),
      ));
      const tintBox = check('Colour by mapping status', () => tintSaved !== null, (v) => tint(v));
      tintBox.update();
      cov.append(tintBox.root);
      const table = el('table', undefined, { 'data-role': 'coverage-table' });
      const head = el('tr');
      head.append(el('th', undefined, undefined, 'Level'), el('th', undefined, undefined, 'Role'), ...STATUSES.map((st) => el('th', undefined, { title: STATUS_LABEL[st] }, ({ mapped: 'Map', unmapped: 'Unm', stale: 'Stale', conflict: 'Cnf', orphan: 'Orp', none: 'None' } as const)[st])));
      table.append(head);
      for (const [lv, roles] of [...c.byLevelRole].sort((a, b) => a[0].localeCompare(b[0], 'en'))) {
        for (const [role, k] of [...roles].sort((a, b) => a[0].localeCompare(b[0], 'en'))) {
          const tr = el('tr');
          tr.append(el('td', undefined, undefined, lv), el('td', undefined, undefined, role), ...STATUSES.map((st) => el('td', undefined, undefined, String(k[st]))));
          table.append(tr);
        }
      }
      cov.append(table);
      const list = (title: string, st: MapStatus): void => {
        const items = c.items.filter((i) => i.status === st);
        if (items.length === 0) return;
        const d = el('details', undefined, { 'data-status': st }) as HTMLDetailsElement;
        d.append(el('summary', undefined, undefined, `${title} (${items.length})`));
        const box = el('div', 'xid-list');
        for (const it of items.slice(0, 300)) box.append(itemRow(it));
        if (items.length > 300) box.append(el('div', 'xt-note', undefined, `${items.length - 300} more not shown. Use Select to pick them all.`));
        d.append(box);
        if (st === 'unmapped') {
          const reason = el('input', 'xt-num', { type: 'text', placeholder: 'Reason, for example precast, detailed elsewhere', 'aria-label': 'Reason for no rebar', size: '34', 'data-role': 'none-reason' }) as HTMLInputElement;
          d.append(reason, button('Mark selected as intentionally none', () => {
            const sel = new Set(app?.selection ?? []);
            const uids = c.items.filter((i) => i.status === 'unmapped' && i.index !== undefined && sel.has(i.index)).map((i) => i.uid);
            if (uids.length === 0) { msg.textContent = 'Select unmapped elements in the model first.'; return; }
            runtime?.markNone(uids, reason.value.trim());
            changed();
          }, { title: 'The selected unmapped elements will not be counted as missing' }));
        }
        cov.append(d);
      };
      const itemRow = (it: CoverageItem): HTMLElement => {
        const r = el('div', 'xid-item');
        const b = el('button', 'xid-btn', { type: 'button', 'aria-label': `Select ${it.uid} in the model` }, 'Select');
        b.addEventListener('click', () => { if (it.index !== undefined) app?.selectIds([it.index]); });
        r.append(b, el('span', undefined, { title: `${it.uid} ${it.reason}` }, `${it.uid}  ${it.role} ${it.level}${it.details.length ? `: ${it.details.join('; ')}` : ''}${it.reason ? ` (${it.reason})` : ''}`));
        return r;
      };
      list('Unmapped', 'unmapped'); list('Stale', 'stale'); list('Conflicts', 'conflict'); list('Intentionally none', 'none');
      if (c.orphans.length) {
        const d = el('details', undefined, { 'data-status': 'orphan' }) as HTMLDetailsElement;
        d.append(el('summary', undefined, undefined, `Orphans (${c.orphans.length})`));
        const box = el('div', 'xid-list');
        for (const o of c.orphans.slice(0, 300)) box.append(el('div', 'xid-item', undefined, `${o.uid || o.globalId || '?'}: ${o.detail} (${o.reason})`));
        d.append(box);
        cov.append(d);
      }
    };
    listeners.add(paint);
    const offRes = onIdentityResolution((r, p) => { msg.textContent = resolutionWarning(r, p); paint(); });
    paint();
    disposers.set(root, () => { listeners.delete(paint); offRes(); });
    block.root = root;
    return root;
  }

  const localOrNull = (): Storage | null => {
    try {
      return typeof localStorage !== 'undefined' ? localStorage : null;
    } catch {
      return null; // blocked storage
    }
  };
  const mappingStore = createMappingPersistence({ indexedDB: typeof indexedDB !== 'undefined' ? indexedDB : null, local: localOrNull() });

  /** After a model loads, bring back the saved status of the latest import that still matches it (stale where it no longer does). */
  async function restoreLatest(): Promise<void> {
    const r = runtime;
    const store = mappingStore;
    if (!r) return;
    try {
      const imports = (await store.loadAll()).filter((x): x is ImportRecord => x.kind === 'import').sort((x, y) => (x.savedAt < y.savedAt ? 1 : -1));
      for (const imp of imports) {
        if (r.coverage) return; // an import happened meanwhile
        if (await r.restoreMapping(imp.exportId)) {
          changed();
          return;
        }
      }
    } catch {
      /* nothing saved, or storage is blocked: start without */
    }
  }

  return {
    name: 'identity',
    install(a: ViewerApp): void {
      app = a;
      runtime = new IdentityRuntime({
        loaded: () => a.loaded,
        classify,
        revisionPairs: () => {
          const diff = (window as unknown as { __xrayRevision?: { controller?: { diff?: { entries: Array<{ head?: string; base?: string }> } | null } } }).__xrayRevision?.controller?.diff;
          if (!diff) return undefined;
          const m = new Map<string, string>();
          for (const e of diff.entries) if (e.head && e.base) m.set(e.head, e.base);
          return m;
        },
        ledgerHead: async () => (await (window as unknown as { __xrayLedger?: { summary(): Promise<{ head: string } | null> } }).__xrayLedger?.summary())?.head ?? '',
        save: (jobs, schema, o) => startSave(jobs, schema, o).promise.then((r) => r.files),
        // The mapping status is kept per element (GlobalId and file) with the review decisions, so it survives a reload.
        mappings: mappingStore,
      });
      registerParamSection(IDENTITY_SECTION, paramSection);
      registerAction({ id: 'identity.export', label: 'Concrete: export for rebar mapping…', group: 'Tools', keys: [], enabled: () => !!a.loaded && (runtime?.concreteCount() ?? 0) > 0, run: openExport });
      registerAction({ id: 'identity.import', label: 'Concrete: import rebar mapping…', group: 'Tools', keys: [], enabled: () => !!a.loaded, run: openImport });
      const api: IdentityApi = {
        resolution: identityResolution,
        setResolution: (v) => setIdentityResolution(v),
        concreteCount: () => rt().concreteCount(),
        compute: () => rt().compute(),
        checks: async () => rt().checks(await rt().compute()),
        typedSets: (o) => rt().typedSets(o),
        exportRebar: async (o = {}) => {
          const previous = o.previousManifestText ? (JSON.parse(o.previousManifestText) as ConcreteManifest) : undefined;
          const { out, findings } = await runExport({ ...(o.confirmed !== undefined ? { confirmed: o.confirmed } : {}), target: o.target ?? 'download', ...(previous ? { previous } : {}) });
          return { exportId: out.manifest.exportId, elements: out.manifest.elements.length, files: lastBlobs.map((b) => ({ name: b.name, bytes: b.blob.size })), manifestName: out.manifestName, findings, manifest: out.manifest };
        },
        lastOutputs: () => lastBlobs,
        importText: async (name, text, manifestText) => { const c = await rt().importMapping({ name, text }, manifestText ? (JSON.parse(manifestText) as ConcreteManifest) : undefined); changed(); return c; },
        coverage: () => runtime?.coverage ?? null,
        markNone: (u, r) => { rt().markNone(u, r); changed(); },
        select: selectStatus,
        tint,
        openExport,
        openImport,
        runtime: rt,
      };
      window.__xrayIdentity = api;
      refreshHook = changed;
      builder = buildBlock;
      for (const h of hosts) if (!h.firstChild) h.append(buildBlock());
    },
    onModel(): void {
      if (!runtime) return;
      clearTint();
      runtime.coverage = null;
      runtime.lastExport = null;
      changed();
      void restoreLatest();
    },
  };
})();

/**
 * The block of the Classification tab: resolution, the two buttons and the coverage panel. The Classification tab is built before this
 * plugin installs, so the block is a host element that the plugin fills (at once when it is installed already).
 */
export function buildIdentityBlock(): HTMLElement {
  const host = el('div', 'xc-identity-host');
  hosts.push(host);
  if (builder) host.append(builder());
  return host;
}

/** Repaint the blocks (the Concrete tool calls this after a run: the export button needs the new count of concrete elements). */
export function refreshIdentityBlocks(): void { refreshHook?.(); }

/** Drop a block made by buildIdentityBlock: its listeners and its place in the host list. Call it when the panel that holds it closes. */
export function disposeIdentityBlock(host: HTMLElement): void {
  const i = hosts.indexOf(host);
  if (i >= 0) hosts.splice(i, 1);
  for (const c of Array.from(host.children)) disposers.get(c as HTMLElement)?.();
}
