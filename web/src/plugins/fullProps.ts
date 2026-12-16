// The full property index (src/fullprops, docs-features/properties-full.md): after a model with source files has loaded, a worker reads every
// property of the files in the background. This plugin starts it, shows its progress in the status bar, and tells the Properties panel and the
// query table when it is ready. The setting `model.properties.full` (default on) turns it off; it is read when a model opens.
// Failures are a quiet note in the status bar, never an error.

import type { AppPlugin, ViewerApp } from '../app';
import { describeFullProps, ensureFullProps, fullPropsOf, onFullProps, progressText, whenFullPropsDone } from '../fullprops/host';
import { modelTable } from '../query/table';
import { readStored } from '../settings/stored';
import { refreshPropsViews } from '../ui/propsView';

/** The setting `model.properties.full`. */
export const fullPropsEnabled = (): boolean => readStored('model.properties.full') !== false;

const NOTE_MS = 12000;

declare global {
  interface Window {
    /** Smokes and tools: the state of the full property index of the open model. */
    __xrayFullProps?: {
      state(): { status: string; progress: number; note: string; keys: number; entries: number; ms: number };
      /** Property columns of the query table (the keys a `where` can name). */
      columns(): number;
      whenDone(): Promise<void>;
    };
  }
}

export const fullPropsPlugin: AppPlugin = (() => {
  let appRef: ViewerApp | null = null;
  let noteTimer: ReturnType<typeof setTimeout> | null = null;

  const show = (app: ViewerApp): void => {
    const model = app.loaded?.model;
    if (noteTimer) { clearTimeout(noteTimer); noteTimer = null; }
    const s = fullPropsOf(model);
    if (s.status === 'building') { app.status.setWork(progressText(model)); return; }
    app.status.setWork(null);
    if (s.status === 'failed' || (s.status === 'ready' && s.note)) {
      app.status.setWork(describeFullProps(model).slice(0, 200));
      noteTimer = setTimeout(() => { if (appRef) appRef.status.setWork(null); }, NOTE_MS);
    }
  };

  const start = (app: ViewerApp): void => {
    if (!app.loaded) return;
    try {
      ensureFullProps(app.loaded, fullPropsEnabled());
    } catch (e) {
      console.info('[full-props] could not start:', e instanceof Error ? e.message : String(e));
    }
    show(app);
    refreshPropsViews();
  };

  return {
    name: 'fullProps',
    install(app) {
      appRef = app;
      window.__xrayFullProps = {
        state: () => {
          const s = fullPropsOf(app.loaded?.model);
          return { status: s.status, progress: s.progress, note: s.note, keys: s.stats?.keys ?? 0, entries: s.stats?.entries ?? 0, ms: s.stats?.ms ?? 0 };
        },
        columns: () => (app.loaded ? modelTable(app.loaded.model).columns().filter((c) => !c.core).length : 0),
        whenDone: () => (app.loaded ? whenFullPropsDone(app.loaded.model) : Promise.resolve()),
      };
      onFullProps((model) => {
        if (app.loaded?.model === model) show(app);
        refreshPropsViews();
        window.dispatchEvent(new CustomEvent('xray-fullprops', { detail: { status: fullPropsOf(model).status } }));
      });
      // a source attached later (Save IFC > attach the original) gives an older model its properties
      window.addEventListener('xray-sources-changed', () => start(app));
    },
    onModel(app) {
      start(app);
    },
  };
})();

