// Export / import plugin: a top-level lil-gui folder "Export / import" with
//   Export JSON, Copy JSON, Import JSON, Copy share URL, Export Python dict, Reset to defaults.
// The document format (schema `xray-params/1`) and the apply logic live in ui/params.ts.
//
// A share URL carries a compact subset in the fragment: `#p=<base64url JSON>`. On startup the plugin reads it
// and applies it once, after the model has loaded (then removes the fragment so a later reload does not
// override what the user did since). `window.__xrayParams` exposes collect/apply/shareUrl/toPython for scripts.
//
// Nothing is persisted by this plugin. Applying selectionSets writes the existing `xray.sets.<model>` key.

import type { AppPlugin, ViewerApp } from '../app';
import { copyText } from '../ui/dom';
import {
  applyParams,
  collectParams,
  defaultParams,
  shareFromHash,
  shareUrl,
  snapshotSections,
  toPython,
} from '../ui/params';
import type { XrayParams } from '../ui/params';
import { downloadData } from '../tools/download';

declare global {
  interface Window {
    __xrayParams?: {
      collect(): XrayParams;
      apply(params: unknown): string[];
      json(): string;
      python(): string;
      shareUrl(): string;
      reset(): Promise<string[]>;
      /** Download the parameters as a .json file (the Export menu and the Export / import folder). */
      exportJson(): void;
      /** Copy the share link to the clipboard and say so. */
      copyShare(): void;
      /** Download the parameters as a Python dict (.py). */
      exportPython(): void;
    };
  }
}

let pendingShare: Partial<XrayParams> | null = null;
/** Plugin sections as they were after the first model (their factory values), for "Reset to defaults". */
let factorySections: Record<string, unknown> | null = null;
let fileInput: HTMLInputElement | null = null;
let msgTimer: ReturnType<typeof setTimeout> | null = null;

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

function notify(app: ViewerApp, text: string, ms = 4000): void {
  app.showMessage(text);
  if (msgTimer) clearTimeout(msgTimer);
  msgTimer = setTimeout(() => app.showMessage(null), ms);
}

function summary(what: string, bad: string[]): string {
  if (bad.length === 0) return `${what}.`;
  const shown = bad.slice(0, 6).join(', ');
  return `${what}; ${bad.length} key${bad.length === 1 ? '' : 's'} not applied: ${shown}${bad.length > 6 ? ', ...' : ''}`;
}

/** Parsed /xray.config.json (or the embedded copy of the single-file bundle), for "Reset to defaults". */
async function loadConfig(): Promise<unknown> {
  const embedded = (window as unknown as { __xrayEmbeddedConfig?: unknown }).__xrayEmbeddedConfig;
  if (embedded) return embedded;
  try {
    const r = await fetch('/xray.config.json');
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  }
}

async function resetToDefaults(app: ViewerApp): Promise<string[]> {
  const cfg = await loadConfig();
  // defaultParams covers the core sections only; the plugin sections (view modes, imaging, section, ...) go back to
  // the values they had after the first model, and the clearance colouring (not a params field) is switched off.
  const bad = applyParams(app, { ...defaultParams(app, cfg), ...(factorySections ?? {}) });
  (window as unknown as { __xrayClearance?: { setEnabled(on: boolean): void } }).__xrayClearance?.setEnabled(false);
  return bad;
}

function applyShared(app: ViewerApp, share: Partial<XrayParams>): string[] {
  const mismatch = typeof share.model === 'string' && share.model !== app.modelName;
  const bad = applyParams(app, share, { skipCamera: mismatch });
  // `model` is only a hint for which model to open; a mismatch (fallback to the demo model) is reported.
  return mismatch ? [...bad.filter((k) => k !== 'model'), `model (shared: ${share.model}, loaded: ${app.modelName}; camera skipped)`] : bad;
}

export const exportParamsPlugin: AppPlugin = {
  name: 'exportParams',

  install(app) {
    const jsonText = (): string => JSON.stringify(collectParams(app), null, 2) + '\n';
    const base = (): { origin: string; pathname: string } => ({ origin: location.origin, pathname: location.pathname });

    const exportJson = (): void => downloadData(`xray-params-${app.modelName}-${today()}.json`, jsonText(), 'application/json');
    const copyShare = (): void => {
      const url = shareUrl(collectParams(app), base());
      void copyText(url).then((ok) => notify(app, ok ? `Share URL copied (${url.length} characters).` : 'Could not copy to the clipboard.', 2500));
    };
    const exportPython = (): void => downloadData(`xray-params-${app.modelName}-${today()}.py`, toPython(collectParams(app)), 'text/x-python');

    window.__xrayParams = {
      exportJson, copyShare, exportPython,
      collect: () => collectParams(app),
      apply: (p) => applyParams(app, p),
      json: jsonText,
      python: () => toPython(collectParams(app)),
      shareUrl: () => shareUrl(collectParams(app), base()),
      reset: () => resetToDefaults(app),
    };

    pendingShare = shareFromHash(location.hash);
    if (!pendingShare && /(^|[#&])p=/.test(location.hash)) console.warn('exportParams: could not decode the #p= fragment');

    fileInput = document.createElement('input');
    fileInput.type = 'file';
    fileInput.accept = 'application/json,.json';
    fileInput.style.display = 'none';
    fileInput.addEventListener('change', () => {
      const file = fileInput?.files?.[0];
      if (!file) return;
      void file.text().then((text) => {
        let data: unknown;
        try {
          data = JSON.parse(text);
        } catch (e) {
          notify(app, `Import failed: ${e instanceof Error ? e.message : String(e)}`);
          return;
        }
        notify(app, summary('Parameters imported', applyParams(app, data)));
      });
      if (fileInput) fileInput.value = '';
    });
    document.body.appendChild(fileInput);

    const panel = app.panel;
    if (!panel) return;
    const f = panel.addFolder('Export / import');
    f.close();
    const actions = {
      exportJson,
      copyJson: () => {
        void copyText(jsonText()).then((ok) => notify(app, ok ? 'Parameters copied as JSON.' : 'Could not copy to the clipboard.', 2500));
      },
      importJson: () => fileInput?.click(),
      copyShare,
      exportPython,
      reset: () => {
        void resetToDefaults(app).then((bad) => notify(app, summary('Parameters reset to defaults', bad)));
      },
    };
    f.add(actions, 'exportJson').name('Export JSON');
    f.add(actions, 'copyJson').name('Copy JSON');
    f.add(actions, 'importJson').name('Import JSON');
    f.add(actions, 'copyShare').name('Copy share URL');
    f.add(actions, 'exportPython').name('Export Python dict');
    f.add(actions, 'reset').name('Reset to defaults');
  },

  onModel(app) {
    if (!factorySections) factorySections = snapshotSections(collectParams(app));
    const share = pendingShare;
    if (!share) return;
    pendingShare = null;
    const bad = applyShared(app, share);
    try {
      const u = new URL(location.href);
      u.hash = '';
      history.replaceState(null, '', u);
    } catch {
      /* ignore */
    }
    if (bad.length > 0) notify(app, summary('Shared view applied', bad), 6000);
  },
};

