// The export dialog of the plan view (overheadUi.ts) does not build pages: it says what the pages should be, as the parameters of the operator
// `issues.overhead`, and the operator (overheadOpImpl.ts) builds and writes them, the same way on the command line and in the viewer. This file
// holds the two pure parts of that hand-over: the parameters the dialog's choices make, and the file port the operator writes through (it keeps
// the files for the dialog and gives the operator the earlier export the dialog was handed, for `since`). No DOM.

import type { OpFileRef } from '../ops/types';
import type { LookChoice } from './overheadLook';
import type { PanelMode, Panes } from './overheadDetail';

/** What the dialog has chosen: the part of its state that decides an export. */
export interface ExportChoices {
  region: string;
  /** The rectangle dragged on the plan (IFC metres): x0, y0, x1, y1. */
  rect: readonly [number, number, number, number] | null;
  filter: boolean;
  grid: boolean;
  units: boolean;
  cells: boolean;
  props: readonly string[];
  look: LookChoice;
  gps: boolean;
  nearby: number;
  nearPin: number | null;
  panes: Panes;
  panel: PanelMode;
  photos: boolean;
  progress: boolean;
  /** Let crews mark issues done or constrained. */
  updates?: boolean;
  area: boolean;
  areaCam: 'frame' | 'current';
  shots: boolean;
}

/** What the dialog knows beside its choices. */
export interface ExportContext {
  /** The captions in force (the words of the caption choice: number, id, tags, title, a property). Empty: none. */
  captions: readonly string[];
  /** The page can be live: the model has a location. */
  geo: boolean;
  /** The viewer can draw 3D pictures (a renderer is there). */
  render: boolean;
  /** A 4D plan is there to take the activities of the progress capture from. */
  plan: boolean;
  where: string;
  splitBy: string;
  /** The name of the earlier export's issues-state.json the dialog was handed: the pages mark what is new and changed since it. */
  since?: string | null;
  /** Dispatch: the task issues (a where filter or pin numbers); the others within the radius are "if time". Empty: no dispatch. */
  dispatch?: string;
  dispatchRadius?: number;
  dispatchLevels?: 'same' | 'all';
  /** `walk` is the operator's default, so only `distance` is sent; the time budget (minutes) goes with walk. */
  dispatchOrder?: 'walk' | 'distance';
  timeBudget?: number;
}

/** The notes of choices left out: the dialog shows them and goes on. */
export interface ExportParams { params: Record<string, unknown>; notes: string[] }

/** The parameters of `issues.overhead` for the dialog's choices. HTML-only choices are left out of an SVG. */
export function exportParamsOf(c: ExportChoices, x: ExportContext, format: 'svg' | 'html'): ExportParams {
  const notes: string[] = [];
  const p: Record<string, unknown> = { region: c.region, filter: c.filter, format, look: c.look, gridLines: c.grid, units: c.units, cells: c.cells };
  if (c.rect) p['bbox'] = c.rect.join(',');
  if (c.props.length) p['props'] = [...c.props];
  if (x.captions.length) p['captions'] = [...x.captions];
  if (x.where) p['where'] = x.where;
  if (x.splitBy) p['splitBy'] = x.splitBy;
  if (x.since) p['since'] = { $file: x.since };
  if (x.dispatch) {
    p['dispatch'] = x.dispatch;
    if (x.dispatchRadius !== undefined) p['dispatchRadius'] = x.dispatchRadius;
    if (x.dispatchLevels === 'all') p['dispatchLevels'] = 'all';
    if (x.dispatchOrder === 'distance') p['dispatchOrder'] = 'distance';
    else if (x.timeBudget !== undefined) p['timeBudget'] = x.timeBudget;
  }
  if (format === 'html') {
    if (c.gps && x.geo) { p['gps'] = true; p['nearby'] = c.nearby; if (c.nearPin) p['nearPin'] = c.nearPin; }
    p['panes'] = c.panes;
    p['panel'] = c.panel;
    if (c.photos) p['photos'] = true;
    if (c.progress) {
      if (x.plan) p['progress'] = true;
      else notes.push('Field progress left out: the 4D tab has no plan yet (open a schedule, link it, press Play).');
    }
    if (c.updates) {
      if (c.panel !== 'none') p['updates'] = true;
      else notes.push('Field updates left out: they need the properties panel.');
    }
    if (x.render && (c.area || c.shots)) {
      p['render'] = true;
      p['area'] = c.area;
      p['shots'] = c.shots;
      // the dialog has always drawn a picture for every issue; the operator's limit (60 by default) is lifted to its largest
      if (c.shots) p['shotLimit'] = 500;
      p['areaCamera'] = c.areaCam;
    }
  }
  return { params: p, notes };
}

/** A file the operator wrote. */
export interface WrittenFile { name: string; data: Uint8Array | string; mime: string }

/** The result of a run for the dialog. */
export interface ExportRun {
  ok: boolean;
  /** The summary of the operator, or why it refused. */
  message: string;
  files: WrittenFile[];
  /** The value of the operator's outcome (counts, files, rendered, since). */
  value?: Record<string, unknown>;
}

/**
 * The file port of a dialog export: writes are kept in `files` (and given to `save`, which downloads them, unless the caller wants none);
 * a read gives the earlier export (`issues-state.json`) the dialog was handed, as the operator asks for it with `since`.
 */
export function captureIo(files: WrittenFile[], o: { since?: { name: string; bytes: Uint8Array } | null; save?: (f: WrittenFile) => void }): {
  read(ref: OpFileRef): Promise<{ name: string; bytes: Uint8Array }>;
  write(name: string, data: Uint8Array | string, mime?: string): Promise<void>;
} {
  return {
    async read() {
      if (!o.since) throw new Error('No earlier export was chosen (the dialog asks for its issues-state.json).');
      return { name: o.since.name, bytes: o.since.bytes };
    },
    async write(name, data, mime) {
      const f: WrittenFile = { name, data, mime: mime ?? 'application/octet-stream' };
      files.push(f);
      o.save?.(f);
    },
  };
}

/** The file the dialog shows as the result: the page or picture itself when the operator wrote one, else the zip. Its text when it is text. */
export function mainFile(files: readonly WrittenFile[]): { name: string; text: string } | null {
  const f = files.find((x) => /\.(html|svg)$/i.test(x.name)) ?? files[0];
  if (!f) return null;
  return { name: f.name, text: typeof f.data === 'string' ? f.data : /\.zip$/i.test(f.name) ? '' : new TextDecoder().decode(f.data) };
}
