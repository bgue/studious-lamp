// Models list: one row per IFC source file of the open model, at the top of the Model tab of the left sidebar.
// Add model... (also in the Open model folder, and a drop with Shift or the "Add to the open model?" card) re-federates the open sources with
// the new files and keeps the user's state (model/modelSetApp.ts); Remove re-federates without a file. The eye hides all elements of a file
// through the hide layer (settings.overrides.layerHides), not through the user's hides. The swatch is the colour of the file in
// "Colour by: Source file" (classify drawer); clicking it turns that colouring on or off.
//
//   window.__xrayModelSet = { sources(), alignment(), hidden(), add(files), remove(name), setHidden(name, hide), colourBySource(on) }

import type { AppPlugin, ViewerApp } from '../app';
import { cssRgb, sourceColour } from '../model/modelSet';
import type { SourceStat } from '../model/modelSet';
import { alignmentNote, applyLayerHides, checkAlignment, hiddenSources, statsOf } from '../model/modelSetApp';
import { sourcesOf } from '../ifcsave/source';
import { el } from '../ui/dom';
import { openMenu } from '../ui/popupMenu';
import { showExportDialog, windowLedgerUi } from '../ledger/ui';
import { fileLoaderApi } from './fileLoader';
import { addModelPaneBlock } from './sidebar';

export interface ModelSetApi {
  /** Per file: name, schema, element count, bounds, hidden, colour. */
  sources(): Array<SourceStat & { hidden: boolean; colour: string }>;
  /** The alignment findings of the last federation (empty when all is well). */
  alignment(): Array<{ file: string; kind: string; text: string }>;
  hidden(): string[];
  add(files: File[]): Promise<void>;
  remove(name: string): Promise<void>;
  setHidden(name: string, hide: boolean): void;
  colourBySource(on?: boolean): boolean;
}

declare global {
  interface Window {
    __xrayModelSet?: ModelSetApi;
  }
}

const tokens = new WeakMap<object, number>();
let nextToken = 1;
const tokenOf = (o: object | null): number => (o ? tokens.get(o) ?? (tokens.set(o, nextToken), nextToken++) : 0);

const n0 = (n: number): string => n.toLocaleString('en-US');

export const modelSetPlugin: AppPlugin = (() => {
  let appRef: ViewerApp | null = null;
  let root: HTMLElement | null = null;
  let list: HTMLElement | null = null;
  let note: HTMLElement | null = null;
  let addBtn: HTMLButtonElement | null = null;
  let lastKey = '';

  const classify = (): { colourBy(m?: string): string } | undefined => (window as unknown as { __xrayClassify?: { colourBy(m?: string): string } }).__xrayClassify;

  function setHidden(name: string, hide: boolean): void {
    const app = appRef;
    if (!app?.loaded) return;
    if (hide) hiddenSources.add(name);
    else hiddenSources.delete(name);
    applyLayerHides(app);
    render(true);
  }

  function colourBySource(on?: boolean): boolean {
    const c = classify();
    if (!c) return false;
    if (on !== undefined) c.colourBy(on ? 'Source file' : 'Off');
    const now = c.colourBy() === 'Source file';
    render(true);
    return now;
  }

  function render(force = false): void {
    const app = appRef;
    if (!root || !list || !note || !app) return;
    // cheap key first: the frame hook calls this, and the per-file counts walk every element
    const key = `${tokenOf(app.loaded)}#${[...(app.loaded ? sourcesOf.get(app.loaded) ?? [] : [])].map((x) => (x.sha256 ? 1 : 0)).join('')}#${[...hiddenSources].join('|')}#${classify()?.colourBy() === 'Source file'}#${alignmentNote(app)}#${fileLoaderApi?.busy() ? 1 : 0}`;
    if (!force && key === lastKey) return;
    lastKey = key;
    const stats = app.loaded && sourcesOf.get(app.loaded) ? statsOf(app) : [];
    root.style.display = stats.length > 0 ? '' : 'none';
    list.textContent = '';
    const colouring = classify()?.colourBy() === 'Source file';
    stats.forEach((s, i) => {
      const off = hiddenSources.has(s.name);
      const row = el('div', `models-row${off ? ' off' : ''}`, { 'data-role': 'model-row', 'data-file': s.name });
      const sw = el('button', 'models-sw', {
        type: 'button', 'data-role': 'swatch', 'aria-pressed': String(colouring), title: colouring ? 'Colour by source file is on. Click to turn it off' : 'Colour the model by source file',
        'aria-label': `Colour by source file, colour of ${s.name}`, 'data-help-key': 'Sidebar/Source swatch', 'data-help-title': 'Source swatch',
      });
      sw.style.background = cssRgb(sourceColour(i));
      sw.addEventListener('click', () => colourBySource(!colouring));
      const eye = el('button', `eye${off ? ' off' : ''}`, {
        type: 'button', 'data-role': 'toggle', 'aria-pressed': String(!off), title: off ? `Show ${s.name}` : `Hide ${s.name}`,
        'aria-label': `${off ? 'Show' : 'Hide'} ${s.name}`, 'data-help-key': 'Sidebar/Source visibility', 'data-help-title': 'Source visibility',
      }, off ? '✕' : '◉');
      eye.addEventListener('click', () => setHidden(s.name, !off));
      const hash = app.loaded ? sourcesOf.get(app.loaded)?.find((x) => x.fileName === s.name)?.sha256 : undefined;
      const tip = hash ? `${s.name}\nsha256 ${hash}` : s.name;
      const name = el('span', 'models-name', { title: tip, 'data-sha256': hash ?? '' }, s.name);
      const meta = el('span', 'models-meta', { 'data-role': 'meta', title: tip }, `${n0(s.elements)} element${s.elements === 1 ? '' : 's'}${s.schema ? `, ${s.schema}` : ''}`);
      const rm = el('button', 'btn danger', {
        type: 'button', 'data-role': 'remove', title: stats.length > 1 ? `Remove ${s.name} from the model` : 'The last file cannot be removed', 'aria-label': `Remove ${s.name}`,
        'data-help-key': 'Sidebar/Remove model', 'data-help-title': 'Remove model',
      }, 'Remove');
      rm.disabled = stats.length < 2;
      rm.addEventListener('click', () => void fileLoaderApi?.remove(s.name));
      row.append(sw, eye, name, meta, rm);
      list!.append(row);
    });
    note.textContent = alignmentNote(app);
    if (addBtn) addBtn.disabled = !!fileLoaderApi?.busy();
  }

  return {
    name: 'modelSet',

    install(app) {
      appRef = app;
      root = el('div', 'models', { 'data-role': 'models', 'aria-label': 'Models' });
      root.style.display = 'none';
      const head = el('div', 'models-head');
      addBtn = el('button', 'btn', {
        type: 'button', 'data-role': 'add-model', title: 'Add IFC files to the open model', 'data-help-key': 'Sidebar/Add model', 'data-help-title': 'Add model',
      }, 'Add model...');
      addBtn.addEventListener('click', () => fileLoaderApi?.pickAdd());
      const more = el('button', 'btn', {
        type: 'button', 'data-role': 'models-menu', 'aria-haspopup': 'menu', 'aria-expanded': 'false', 'aria-label': 'More actions for the model set', title: 'Export or replay the activity ledger',
        'data-help-key': 'Sidebar/Models menu', 'data-help-title': 'Models menu',
      }, '⋯');
      more.addEventListener('click', () => {
        openMenu({
          at: more, label: 'Model set actions', heading: 'Activity ledger',
          items: [
            { label: 'Export ledger…', act: 'export-ledger', title: 'Save what was done to this model set, in order (xray-activity-ledger/1)' },
            { label: 'Replay ledger…', act: 'replay-ledger', title: 'Apply the settings, runs and decisions of a ledger file to the open model' },
          ],
          onPick: (act) => { if (act === 'export-ledger') showExportDialog(); else if (act === 'replay-ledger') windowLedgerUi.replayPicked(); },
          onClose: () => more.setAttribute('aria-expanded', 'false'),
        });
      });
      head.append(el('span', 'models-title', undefined, 'Models'), addBtn, more);
      list = el('div', 'models-list');
      note = el('div', 'models-note', { 'data-role': 'alignment', role: 'status' });
      root.append(head, list, note);
      addModelPaneBlock(root);
      window.addEventListener('xray-model-set', () => render(true));

      window.__xrayModelSet = {
        sources: () => (appRef?.loaded && sourcesOf.get(appRef.loaded)
          ? statsOf(appRef).map((s, i) => ({ ...s, hidden: hiddenSources.has(s.name), colour: cssRgb(sourceColour(i)) }))
          : []),
        alignment: () => (appRef?.loaded ? checkAlignment(appRef) : []),
        hidden: () => [...hiddenSources],
        add: (files) => fileLoaderApi?.add(files) ?? Promise.resolve(),
        remove: (name) => fileLoaderApi?.remove(name) ?? Promise.resolve(),
        setHidden,
        colourBySource,
      };
    },

    onModel() {
      // a model that is not a re-federation of the open one starts with every file shown (a re-federation sets the hidden files again)
      hiddenSources.clear();
      render(true);
    },

    onStatic() {
      render();
    },

    afterFrame() {
      render();
    },
  };
})();
