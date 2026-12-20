// The `OpContext` of the viewer: ports over the live app (docs/design/operators.md section 4). Cheap to build: every port reads the app when
// used, nothing is copied up front.

import type { ViewerApp } from '../app';
import type { BcfTopic } from '../bcf/model';
import { sourcesOf } from '../ifcsave/source';
import { modelSetIdOf } from '../ledger/recorder';
import { runQuery } from '../query';
import { downloadData } from '../tools/download';
import { showToast } from '../ui/keymapView';
import { createServices } from './services';
import type { RenderPort } from '../issues/overheadRender';
import type { IoPort, IssuesPort, ModelPort, OpContext, OpVia, SelectionPort, ServiceRegistry } from './types';

const never = new AbortController().signal;
/** A viewer without `services` (a test double). */
let fallbackServices: ServiceRegistry | undefined;

function modelPort(app: ViewerApp): ModelPort | null {
  const model = app.controller?.model;
  if (!app.loaded || !model) return null;
  const loaded = app.loaded;
  const filesOf = (): Array<{ name: string; sha256: string }> => (sourcesOf.get(loaded) ?? []).map((s) => ({ name: s.fileName, sha256: s.sha256 ?? '' }));
  return {
    // lazy: a palette open builds a context for every poll
    get modelSetId() { return modelSetIdOf(filesOf()); },
    scene: model,
    get files() { return filesOf(); },
    async sourceFiles() {
      const out: Array<{ name: string; bytes: Uint8Array }> = [];
      for (const s of sourcesOf.get(loaded) ?? []) out.push({ name: s.fileName, bytes: new Uint8Array(await s.blob.arrayBuffer()) });
      return out;
    },
    query(criteria) {
      const r = runQuery(model, criteria);
      if (r.error) throw r.error;
      return r.ids.map((id) => model.elements[id]!.globalId);
    },
  };
}

function selectionPort(app: ViewerApp): SelectionPort & { count(): number } {
  return {
    count: () => app.controller?.selection.size ?? 0,
    get() {
      const c = app.controller;
      if (!c) return [];
      const els = c.model.elements;
      const out: string[] = [];
      for (const id of c.selection) { const e = els[id]; if (e) out.push(e.globalId); }
      return out;
    },
    set(globalIds) {
      if (!app.controller) return;
      const by = app.controller.model.byGlobalId;
      const ids: number[] = [];
      for (const g of globalIds) { const id = by.get(g); if (id !== undefined) ids.push(id); }
      app.selectIds(ids);
    },
  };
}

function issuesPort(app: ViewerApp): IssuesPort | null {
  const bcf = app.services?.get('issues')?.controller?.bcf;
  if (!bcf) return null;
  return {
    topics: () => bcf.currentTopics, // the open model's issues only: ops, exports and the HTML pages never take those of other models
    adopt(topics: readonly BcfTopic[]) {
      const have = new Set(bcf.topics.map((t) => t.guid));
      bcf.adoptField(topics.filter((t) => !have.has(t.guid)), topics.filter((t) => have.has(t.guid)));
    },
    remove(guids) { let n = 0; for (const g of guids) if (bcf.deleteTopic(g)) n++; return n; },
  };
}

/** The viewer has no paths: a file reference opens the file picker (an operator that takes a file does not ask for it in a form). */
function pickFile(): Promise<{ name: string; bytes: Uint8Array }> {
  return new Promise((resolve, reject) => {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.csv,.json,.yaml,.yml,.ifc,.ifczip,text/csv,application/json';
    input.style.display = 'none';
    document.body.appendChild(input);
    const done = (): void => input.remove();
    input.addEventListener('change', () => {
      const f = input.files?.[0];
      if (!f) { done(); reject(new Error('No file was chosen.')); return; }
      void f.arrayBuffer().then((b) => { done(); resolve({ name: f.name, bytes: new Uint8Array(b) }); }, (e: unknown) => { done(); reject(e); });
    });
    input.addEventListener('cancel', () => { done(); reject(new Error('No file was chosen.')); });
    input.click();
  });
}

/**
 * The renderer of the viewer: its own canvas, through the field plugin's `renderPack` (the same renderShots as the plan view's HTML export). Null
 * when the field issues are not installed. It draws the pictures inside an HTML page; a PNG screenshot of a page needs a browser to load it
 * (command line), so `screenshot` says so. The camera, selection, hides and look are put back by renderShots and the look session.
 */
export function renderPortOf(app: ViewerApp): RenderPort | undefined {
  const field = app.services?.get('field');
  const pack = field?.overhead?.renderPack;
  if (!field || typeof pack !== 'function') return undefined;
  return {
    pack: (job, progress, signal) => field.overhead.renderPack(job, progress, signal),
    screenshot: () => Promise.reject(new Error('The viewer does not write PNG screenshots of pages (xray run issues.overhead --render does).')),
    async thumbnail(png, width) {
      const bmp = await createImageBitmap(new Blob([png as Uint8Array<ArrayBuffer>], { type: 'image/png' }));
      try {
        const cv = document.createElement('canvas');
        cv.width = width;
        cv.height = Math.max(1, Math.round((bmp.height * width) / bmp.width));
        cv.getContext('2d')!.drawImage(bmp, 0, 0, cv.width, cv.height);
        return cv.toDataURL('image/jpeg', 0.8);
      } finally { bmp.close?.(); }
    },
  };
}

const ioPort: IoPort = {
  read: () => pickFile(),
  async write(name, data, mime) { downloadData(name, data as BlobPart, mime ?? 'application/octet-stream'); },
};

/** `io`: another file port than the browser's (the export dialog keeps what an operator writes and hands it the earlier export it was given). */
export function viewerContext(app: ViewerApp, via: OpVia, signal: AbortSignal = never, progress: OpContext['progress'] = () => undefined, io: IoPort = ioPort): OpContext {
  const render = renderPortOf(app);
  return {
    host: 'viewer',
    via,
    model: modelPort(app),
    selection: selectionPort(app),
    issues: issuesPort(app),
    partitions: app.services?.get('partitions')?.runtime() ?? null,
    services: app.services ?? (fallbackServices ??= createServices()),
    io,
    viewer: { app, say: (t) => showToast(t, 2500) },
    signal,
    progress,
    ...(render ? { render } : {}),
  };
}
