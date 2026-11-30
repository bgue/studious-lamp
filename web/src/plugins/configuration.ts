// Settings -> Configuration (docs/design/configuration.md section 5): Load configuration..., Save configuration..., Reset to defaults and a
// status line (name, version, short hash, "modified"). The logic is the ConfigSession (src/config/session.ts); this plugin
//   - binds the viewer section (class styles, material aliases, the look in the params document, presets) to the controller and params,
//   - builds the folder in the parameter panel, the drop zone and the command-palette actions,
//   - keeps the last loaded configuration in browser storage (a convenience; Restore last configuration brings it back).
// The classify, review, cleanup and 4D sections are bound by their own plugins; the keymap goes through the shared Keymap.
//
//   window.__xrayConfig = { load(files), loadText(text, name?), status(), save(opts?), reset(), collect(), restoreLast(), lastReport }

import type { AppPlugin, ViewerApp } from '../app';
import { configRegistry } from '../config/sections';
import { bindViewerLive } from '../config/sections/viewer';
import { ConfigSession } from '../config/session';
import type { LoadReport, PickedFile, SaveOptions, SaveResult, StatusInfo } from '../config/session';
import type { ConfigIssue } from '../config/registry';
import { registerAction } from '../input/actions';
import { getKeymap } from '../input/keymap';
import { readDrop, readPicked, showLoadReport, showSaveDialog } from '../ui/configUi';
import { applyParams, collectParams } from '../ui/params';

export interface ConfigApi {
  load(files: PickedFile[]): Promise<LoadReport>;
  loadText(text: string, name?: string): Promise<LoadReport>;
  status(): StatusInfo;
  save(opts?: SaveOptions): SaveResult;
  reset(): Promise<ConfigIssue[]>;
  collect(): Record<string, unknown>;
  restoreLast(): Promise<LoadReport | null>;
  readonly lastReport: LoadReport | null;
}

declare global {
  interface Window { __xrayConfig?: ConfigApi }
}

/** The part of the params document a configuration carries: the look and the analysis settings, nothing tied to one model or person. */
const PARAM_KEYS = ['xray', 'classification', 'sightlines', 'farMode', 'tiersMode', 'tiers', 'display', 'rendering', 'cinematic', 'viewModes', 'imaging', 'hoverInfo', 'pointcloud'];

export const pickParams = (p: Record<string, unknown>): Record<string, unknown> => {
  const out: Record<string, unknown> = { schema: p.schema };
  for (const k of PARAM_KEYS) if (p[k] !== undefined) out[k] = p[k];
  return out;
};

const clone = <T>(v: T): T => JSON.parse(JSON.stringify(v)) as T;

function localStore(): Storage | null {
  try { return typeof window !== 'undefined' ? window.localStorage : null; } catch { return null; }
}

let baselined = false;
let markFirst: (() => void) | null = null;

export const configurationPlugin: AppPlugin = {
  name: 'configuration',

  install(app: ViewerApp) {
    let pendingBad: string[] = [];
    let lastReport: LoadReport | null = null;

    bindViewerLive({
      collect: () => {
        const p = clone(collectParams(app)) as unknown as Record<string, unknown>;
        return { classStyles: p.classStyles as never, materialAliases: p.materialAliases as never, params: pickParams(p) };
      },
      apply: (v) => {
        const doc: Record<string, unknown> = { ...(v.params ?? {}) };
        if (v.classStyles) doc.classStyles = v.classStyles;
        if (v.materialAliases) doc.materialAliases = v.materialAliases;
        if (Object.keys(doc).length) pendingBad.push(...applyParams(app, doc));
        if (v.presets && window.__xrayPresets) {
          const r = window.__xrayPresets.importJson(JSON.stringify(v.presets));
          for (const e of r.errors) pendingBad.push(`presets: ${e}`);
        }
      },
    });

    const session = new ConfigSession(configRegistry, {
      storage: localStore(),
      pruneSections: ['viewer'],
      resetSection: {
        viewer: async () => {
          pendingBad.push(...((await window.__xrayParams?.reset()) ?? []));
          getKeymap()?.resetAll();
        },
      },
      extraIssues: () => {
        const bad = pendingBad;
        pendingBad = [];
        return bad.map((b): ConfigIssue => ({ severity: 'warning', path: 'viewer.params', message: `not applied: ${b}` }));
      },
    });

    let refresh: () => void = () => {};
    markFirst = () => { if (!session.status().loaded) session.markBaseline(); refresh(); };
    const done = (r: LoadReport): LoadReport => { lastReport = r; refresh(); showLoadReport(r); return r; };
    const loadFiles = async (files: PickedFile[]): Promise<LoadReport> => done(await session.load(files));

    window.__xrayConfig = {
      load: (files) => loadFiles(files),
      loadText: (text, name) => session.loadText(text, name).then((r) => { lastReport = r; refresh(); return r; }),
      status: () => session.status(),
      save: (o) => session.save(o),
      reset: async () => { const i = await session.reset(); refresh(); return i; },
      collect: () => configRegistry.collect(),
      restoreLast: async () => { const r = await session.restoreLast(); if (r) done(r); return r; },
      get lastReport() { return lastReport; },
    };

    // hidden pickers: files (several) and a folder
    const mkInput = (id: string, folder: boolean): HTMLInputElement => {
      const i = document.createElement('input');
      i.type = 'file';
      i.id = id;
      i.style.display = 'none';
      if (folder) i.setAttribute('webkitdirectory', '');
      else { i.multiple = true; i.accept = '.json,.yaml,.yml,application/json'; }
      i.addEventListener('change', () => {
        const list = i.files;
        if (list && list.length) void readPicked(list).then((f) => loadFiles(f));
        i.value = '';
      });
      document.body.appendChild(i);
      return i;
    };
    const fileInput = mkInput('xray-config-file-input', false);
    const folderInput = mkInput('xray-config-folder-input', true);

    const actions = {
      load: () => fileInput.click(),
      loadFolder: () => folderInput.click(),
      save: () => showSaveDialog(session),
      reset: () => { void session.reset().then((issues) => { refresh(); app.showMessage(issues.length ? `Reset with ${issues.length} problem${issues.length === 1 ? '' : 's'}: ${issues[0]!.path}` : 'Settings reset to the defaults.'); setTimeout(() => app.showMessage(null), 3000); }); },
      restore: () => { void window.__xrayConfig!.restoreLast(); },
    };
    registerAction({ id: 'config.load', label: 'Configuration: load...', group: 'Settings', keys: [], description: 'Load a configuration file, several files or a folder, and apply it', run: actions.load });
    registerAction({ id: 'config.save', label: 'Configuration: save...', group: 'Settings', keys: [], description: 'Save the settings as a configuration file, JSON or YAML', run: actions.save });
    registerAction({ id: 'config.reset', label: 'Configuration: reset to defaults', group: 'Settings', keys: [], description: 'Put the configuration settings back to the defaults', run: actions.reset });
    registerAction({ id: 'config.restore', label: 'Configuration: restore the last loaded', group: 'Settings', keys: [], description: 'Load again the configuration last loaded in this browser', enabled: () => session.lastName() !== null, run: actions.restore });

    const panel = app.panel;
    if (!panel) return;
    const f = panel.addFolder('Configuration');
    f.close();
    const shown = { status: session.status().text };
    const statusCtl = f.add(shown, 'status').name('Status').disable();
    statusCtl.domElement.setAttribute('data-role', 'config-status');
    f.add(actions, 'load').name('Load configuration…');
    f.add(actions, 'loadFolder').name('Load folder…');
    f.add(actions, 'save').name('Save configuration…');
    f.add(actions, 'reset').name('Reset to defaults');
    f.add(actions, 'restore').name('Restore last loaded');
    refresh = (): void => {
      shown.status = session.status().text;
      statusCtl.updateDisplay();
      const input = statusCtl.domElement.querySelector('input');
      if (input) input.title = shown.status;
    };
    const isOpen = (): boolean => !(f as unknown as { _closed?: boolean })._closed;
    f.onOpenClose(() => { if (isOpen()) refresh(); });
    setInterval(() => { if (isOpen() && !document.hidden) refresh(); }, 2000);

    // drop a file, several files or a folder on the folder
    const zone = f.domElement;
    zone.addEventListener('dragover', (e) => { e.preventDefault(); e.stopPropagation(); });
    zone.addEventListener('drop', (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (e.dataTransfer) void readDrop(e.dataTransfer).then((files) => loadFiles(files));
    });
  },

  onModel() {
    // After the first model the settings are what the page started with: "modified" counts changes from here.
    if (!baselined) { baselined = true; markFirst?.(); }
  },
};
