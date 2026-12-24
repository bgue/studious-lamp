// Overhead view, the viewer part: a panel over the 3D stage that shows the plan of the issues' pins (overheadModel.ts draws it, overheadSvg.ts
// writes the files). Pan with a drag, zoom with the wheel or a pinch; "Draw export area" in the gear menu turns a drag into the export rectangle; Shift-drag selects the pins in a box.
// The region (whole model, a level, a partition cell, the section box), the filter checkbox and the layers are in the bar; the two export
// buttons write the SVG and the HTML of exactly what the view says. DOM only; no three.js. Docs: docs-features/issues.md.

import { cellChoices, levelBands, parseRegion } from './overheadRegion';
import { buildOverhead } from './overheadModel';
import type { OverheadData, OverheadOptions, OverheadSource } from './overheadModel';
import { prepareFootprints } from './overheadFootprints';
import type { Rect } from './overheadFootprints';
import { LOOK_CHOICES, LOOK_LABELS, isDark, lookOfMode, parseLook, resolveLook } from './overheadLook';
import type { Look, LookChoice } from './overheadLook';
import { buildShapes } from './overheadShapes';
import { cutExtent, cutPass, fitView, inInner } from './walkCut';
import { buildOverheadHtml, mapContent, niceScale, northArrow, xml } from './overheadSvg';
import { bubbleRadius, groupPins, pieSvg } from './pinCluster';
import { captionHeight, captionWidth, layoutCaptions } from './issueCaption';
import { activeCaptions, onCaptionPrefs } from './captionPrefs';
import { centreOn } from './splitMath';
import { trailAlpha } from './walkMath';
import type { TrailPoint } from './walkMath';
import { AREA_SETTINGS, SHOT_SETTINGS, estimateShot, sizeText } from './overheadShots';
import type { ShotEnv } from './overheadShotsUi';
import { exportParamsOf, mainFile } from './overheadExportParams';
import type { ExportRun } from './overheadExportParams';
import { captionWords } from './issueCaption';
import type { CameraGlyph, PaneRect } from './splitMath';
import type { PanelMode, Panes } from './overheadDetail';
import { parseNearPin, NEARBY_DEFAULT, NEARBY_HYST, NEARBY_MIN, NEARBY_MAX, bearingOf, centreOn as nearbyCentre, nearbyCount, nearbyDir, nearbyList, nearbyRadii, nearbySameDefault, nearbyStep, parseNearby, planEnu, priorityRank } from './overheadNearby';

export interface OverheadHost {
  /** The element the panel covers (the 3D stage). */
  stage: HTMLElement;
  /** The data of the open model and issues, or null without a model. */
  source(): OverheadSource | null;
  /** Export a subset or one file per group through the operator (where, splitBy: the files come as one zip with an index). Absent: the plain export only. */
  runExport?(params: Record<string, unknown>, o?: { /** Save the files (default true). */ download?: boolean; /** The earlier export's issues-state.json, for `since`. */ since?: { name: string; bytes: Uint8Array } | null; progress?(text: string): void; signal?: AbortSignal }): Promise<ExportRun>;
  /** Compute the partitions (first use); resolves when they are there. */
  ensurePartitions(): Promise<void>;
  /** Property columns the HTML table can show (non-private), `Set.Prop`. */
  propColumns(): string[];
  /** Call back after the issues, the filter or the colouring changed. Returns the unsubscribe. */
  onChange(cb: () => void): () => void;
  say(text: string): void;
  /** Show this issue in the Issues tab and the dock (Nearby flipping): they follow the flip while the anchor stays. */
  selectIssue?(guid: string): void;
  /** The split screen with the 3D view (issues/splitUi.ts): the plan reports what the user does here and takes what happens there. */
  /** The 3D renderer for the pictures of the HTML export. Absent where there is none (the command line): the page is written without pictures. */
  shots?: ShotEnv;
  /** The issues picked in the list (the multi-selection), by guid. Absent: the plan draws no picked pins and has no box-select. */
  picked?(): string[];
  /** Change the picked set: the pins of a Shift-drag box replace it, or join it. */
  pick?(guids: readonly string[], mode: 'replace' | 'add' | 'toggle'): void;
  link?: {
    /** The split is on (the plan is docked beside the 3D view). */
    active(): boolean;
    /** The "Split with 3D" button: turn the split on or off. */
    toggle(on: boolean): void;
    /** A pin was picked on the plan (null: nothing). */
    pinPicked(guid: string | null): void;
    /** The pointer is over a pin of the plan (null: left). */
    pinHover(guid: string | null): void;
    /** Move the 3D camera to this plan point (IFC metres) at eye height, looking at the selected pin. */
    lookFrom(x: number, y: number): void;
    /** The guid of the selected issue, if any. */
    selected(): string | null;
  };
}

/** The inspector of an issue round (walkSim.ts): where the walker is on the plan, and the trail behind it. */
export interface WalkMark {
  x: number;
  y: number;
  headingDeg: number;
  trail: ReadonlyArray<TrailPoint>;
  /** Metres walked in all, for the fade of the trail. */
  walked: number;
  /** The walker moved: keep it in view. */
  follow?: boolean;
}

/** The plan cut at one level while a round walks it (walkCut.ts): only what the cut shows, the pins of other levels dimmed. */
export interface PlanCutMark {
  level: string;
  /** Elevation of the level's floor, IFC z, metres. */
  elevation: number;
  height: number;
  /** The issues that are not on this level: their pins are dimmed. */
  dim: ReadonlySet<string>;
  /** The walker's plan point, so that the view fits it as well. */
  at?: readonly [number, number] | null;
}

/** How a pin looks while its status is simulated (walkMath.ts simColour). */
export type SimLook = ReadonlyMap<string, { colour: string; tick: boolean }>;

export interface OverheadViewState {
  region: string;
  filter: boolean;
  grid: boolean;
  units: boolean;
  cells: boolean;
  props: string[];
  rect: Rect | null;
  /** HTML export: the live map page with "You are here", distance and directions (needs a location). */
  gps: boolean;
  /** HTML export: a 3D picture of the region beside the plan (viewer only). */
  area: boolean;
  /** HTML export: the camera of that picture, a 3/4 view framed on the region or the current view. */
  areaCam: 'frame' | 'current';
  /** HTML export: also a 3D shot per issue, swapped in when a pin is selected (off by default). */
  shots: boolean;
  /** The look of the plan and of the 3D pictures: after the display modes of the viewer. `current`: the mode the viewer is in. */
  look: LookChoice;
  /** HTML export: the starting layout of the page: which panes show (the 2D plan, the 3D picture) and the properties panel. */
  panes: Panes;
  panel: PanelMode;
  /** HTML export: embed the photos of the issues in the panel (flattened, 1024 px). Off by default. */
  photos: boolean;
  /** HTML export: field progress capture for the 4D schedule (the activities near each pin, marks saved as a .progress.json). Off by default. */
  progress: boolean;
  /** HTML export: crews mark issues done or constrained in the panel and save an updates file. Off by default. */
  updates: boolean;
  /** HTML export with GPS: the radius in metres (5 to 500) that the Nearby mode of the page starts with. */
  nearby: number;
  /** HTML export with GPS: the pin number the Nearby mode of the page starts anchored on, or null (it starts with no anchor). */
  nearPin: number | null;
}

/** What an export of the dialog gives back: the page (or the zip, with an empty text) the operator wrote, what it said, and the pictures it drew. */
export interface ExportResult { name: string; text: string; files: ExportRun['files']; message: string; report: { areaBytes: number; shotBytes: number; shots: number } | null; value: Record<string, unknown> }

export interface OverheadView {
  open(o?: Partial<OverheadViewState>): void;
  /** Open the plan in Nearby mode anchored on this issue (the anchor stays locked while flipping). Returns false when the issue has no pin on the plan. */
  workNear(guid: string): boolean;
  close(): void;
  readonly isOpen: boolean;
  readonly state: OverheadViewState;
  /** The data the view shows now (before the dragged rectangle), or null when closed. */
  data(): OverheadData | null;
  /** The data an export would use now (with the rectangle). */
  exportData(o?: { detail?: boolean }): OverheadData | null;
  /** Set the dragged rectangle in plan coordinates (null clears it). */
  setRect(r: Rect | null): void;
  /** Export with the choices of the dialog, through the operator `issues.overhead`, and with `download` save what it writes. Resolves the file (the zip when it wrote several), or null when nothing was written. */
  exportFile(format: 'svg' | 'html', download?: boolean): Promise<ExportResult | null>;
  /** The HTML export with the 3D pictures the options ask for (in a viewer: renders them); the same as exportFile('html'). */
  exportHtml(download?: boolean): Promise<ExportResult | null>;
  /** The earlier export (its issues-state.json) the pages are compared with, or null. The file input of the dialog sets it. */
  setSince(file: { name: string; bytes: Uint8Array } | null): void;
  readonly since: string | null;
  /** The size estimate of the HTML export with the options as they are now. */
  estimate(): { page: number; area: number; shots: number; total: number; text: string } | null;
  /** The pin of an issue in client pixels, or null. */
  pinAt(n: number): { x: number; y: number } | null;
  /** Place the view at this rectangle of the stage (pixels), or null for the whole stage: the split screen docks the plan beside the 3D view. */
  dock(rect: PaneRect | null): void;
  readonly docked: boolean;
  /** Highlight an issue (ring and pulse); `centre`: put it in the middle without changing the zoom (unless it was outside the view). */
  setSelected(guid: string | null, centre?: boolean): void;
  /** Mark the pin an issue has in the other pane (hover). */
  setHover(guid: string | null): void;
  /** The 3D camera as a glyph with its view cone, or null to remove it. */
  setCamera(g: CameraGlyph | null): void;
  /** The inspector marker (a dot with its heading) and the fading trail of an issue round; null removes them. The plan keeps the walker in view. */
  setWalk(w: WalkMark | null): void;
  /** Cut the plan at a level (a cutaway: the elements of that level only) and fit the view to it; null puts the whole plan back. Not part of the export. */
  setCut(c: PlanCutMark | null): void;
  /** Simulated statuses: pins take the colour of the status and the closed ones a tick; null puts the real colours back. */
  setSim(look: SimLook | null): void;
  /** Move the 3D camera to a plan point (the "Look from here" action). */
  lookFrom(x: number, y: number): void;
  /** The pin groups and single pins now on the plan, and the viewport. */
  groups(): { groups: number[][]; singles: number[]; selected: number | null; scale: number; centre: [number, number] };
  /** The selected issue's number, or null. */
  readonly selectedN: number | null;
}

const CSS = `
.xo-view{position:absolute;inset:0 0 22px 0;z-index:30;display:flex;flex-direction:column;background:#141a23;color:#dfe6ee;font:13px/1.35 system-ui,-apple-system,'Segoe UI',sans-serif}
.xo-view[hidden]{display:none}
.xo-bar{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;padding:8px 10px;border-bottom:1px solid #2d3748;background:#1a202b}
.xo-bar h2{font-size:14px;margin:0 6px 0 0;font-weight:600}
.xo-bar label{display:inline-flex;gap:5px;align-items:center;white-space:nowrap}
.xo-bar select,.xo-bar button{font:inherit;color:inherit;background:#232c3b;border:1px solid #3a4558;border-radius:5px;padding:5px 9px;min-height:30px}
.xo-bar select{max-width:min(260px,60vw)}
.xo-bar button{cursor:pointer}
.xo-bar button:hover:not(:disabled){background:#2c384c}
.xo-bar button[aria-pressed=true]{background:#1f4f8f;border-color:#3a7bd5}
.xo-bar button.xo-pri{background:#245fa8;border-color:#3a7bd5}
.xo-bar .xo-sp{flex:1}
.xo-nbn{width:5.5em;min-height:30px;font:inherit;background:#232c3b;color:inherit;border:1px solid #3a4558;border-radius:5px;padding:0 6px}
.xo-nbm{position:absolute;z-index:6;background:#18202b;border:1px solid #3a4558;border-radius:6px;box-shadow:0 4px 14px rgba(0,0,0,.5);padding:4px}
.xo-nbm[hidden]{display:none}
.xo-nbm button{font:inherit;color:inherit;background:#232c3b;border:1px solid #3a4558;border-radius:5px;padding:5px 12px;min-height:44px;max-width:80vw;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.xo-vcaps{position:absolute;inset:0;overflow:hidden;pointer-events:none}
.xo-vcap{position:absolute;font:11px/16px system-ui,sans-serif;white-space:nowrap;color:#e8edf3;background:rgba(18,23,34,.72);border-radius:3px;padding:0 3px}
.xo-map.dk .xo-vcap,.xo-map .xo-vcap{color:#e8edf3}
.xo-nb{position:relative;display:flex;gap:6px;align-items:center;padding:4px 8px;border-bottom:1px solid #2d3748;background:#18202b;touch-action:pan-y}
.xo-nb[hidden]{display:none}
.xo-nb button{font:inherit;color:inherit;background:#232c3b;border:1px solid #3a4558;border-radius:5px;padding:3px 10px;min-height:36px;min-width:36px;cursor:pointer;touch-action:manipulation}
.xo-nb button:hover:not(:disabled){background:#2c384c}
.xo-nb button[aria-pressed=true]{background:#1f4f8f;border-color:#3a7bd5}
.xo-nb button:disabled{opacity:.5;cursor:default}
.xo-nb .xo-flip{display:flex;gap:6px;flex:1 1 0;min-width:0;align-items:center}
.xo-nb .xo-flip button{flex:0 0 auto;font-weight:700}
.xo-nb .xo-nbi{flex:1 1 0;min-width:0;display:flex;flex-direction:row;gap:8px;align-items:center;justify-content:center;line-height:1.3;white-space:nowrap;overflow:hidden}
.xo-nb .xo-nbi span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
.xo-nb .xo-nbi b{font-size:13px;font-variant-numeric:tabular-nums;flex:none}
.xo-nb .xo-nbi span:last-child{flex:none}
.xo-nb .xo-nbchip{flex:0 1 auto;max-width:42%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:600}
.xo-view.compact .xo-nb .xo-nbi span:first-child{display:none}
.xo-nbo{display:none;position:absolute;z-index:7;left:6px;right:6px;top:calc(100% + 2px);flex-wrap:wrap;gap:6px 8px;align-items:center;padding:8px;background:#18202b;border:1px solid #3a4558;border-radius:6px;box-shadow:0 4px 14px rgba(0,0,0,.5)}
.xo-nb.open .xo-nbo{display:flex}
.xo-nbo .xo-nba{flex:1 1 100%;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.xo-nbo .xo-chips{display:flex;gap:6px;flex:1 1 220px}
.xo-nbo .xo-chips button{flex:1 1 0;padding:3px 4px}
.xo-nbo .xo-nbc{font-weight:700;font-variant-numeric:tabular-nums;white-space:nowrap}
.xo-nbo button{font:inherit;color:inherit;background:#232c3b;border:1px solid #3a4558;border-radius:5px;padding:3px 10px;min-height:36px;cursor:pointer}
.xo-nbo button[aria-pressed=true]{background:#1f4f8f;border-color:#3a7bd5}
.xo-nbo button:disabled{opacity:.5;cursor:default}
.xo-bar details{position:relative}
.xo-bar details summary{cursor:pointer;list-style:none;padding:5px 9px;border:1px solid #3a4558;border-radius:5px;background:#232c3b;min-height:30px;box-sizing:border-box;display:inline-flex;align-items:center}
.xo-bar details[open] .xo-cols,.xo-bar details[open] .xo-gpsbox{display:flex}
.xo-gpsbox{display:none;position:absolute;z-index:3;top:34px;left:0;flex-direction:column;gap:6px;padding:10px 12px;background:#1a202b;border:1px solid #3a4558;border-radius:6px;width:min(380px,86vw);font-size:12px}
.xo-gpsbox .xo-warn{color:#f0c36d}.xo-gpsbox .xo-fine{color:#aab5c3}
.xo-cols{display:none;position:absolute;z-index:3;top:34px;left:0;flex-direction:column;gap:4px;padding:8px 10px;background:#1a202b;border:1px solid #3a4558;border-radius:6px;max-height:260px;overflow:auto;min-width:200px}
.xo-status{padding:4px 10px;font-size:12px;color:#aab5c3;border-bottom:1px solid #2d3748;min-height:20px}
.xo-map{position:relative;flex:1;min-height:0;background:#fff;touch-action:none;overflow:hidden;cursor:grab}
.xo-map.area{cursor:crosshair}
.xo-map svg.xo-svg{position:absolute;inset:0;width:100%;height:100%;display:block;user-select:none}
.xo-map .xo-u{transform:scale(var(--u,1))}
.xo-map .xo-pin{cursor:pointer}
.xo-map .xo-pin circle{stroke:#10151c;stroke-width:1.3}
.xo-map.dk{background:#0b1118}
.xo-map.dk .xo-pin circle{stroke:#f4f7fb}
.xo-map.dk .xo-lbl{stroke:#0b1118}
.xo-map.dk .xo-lbl-grid{fill:#8ab8ee}.xo-map.dk .xo-lbl-unit{fill:#e8b266}.xo-map.dk .xo-lbl-cell{fill:#82d1a8}
.xo-map.dk .xo-f{mix-blend-mode:screen}
.xo-map .xo-pin text{font-family:system-ui,sans-serif;font-weight:700;text-anchor:middle;pointer-events:none}
.xo-map .xo-pin.sel circle,.xo-map .xo-pin.hl circle{stroke:#e5322d;stroke-width:3.2}
.xo-map .xo-pin.pk:not(.sel) circle{stroke:#1f7ae0;stroke-width:3}
.xo-map .xo-pin.sel circle:nth-of-type(2){animation:xo-pulse 1.3s ease-in-out infinite}
.xo-map .xo-pin.hl:not(.sel) circle:nth-of-type(2){stroke:#f0a500}
@keyframes xo-pulse{0%,100%{stroke-opacity:1;stroke-width:3.2}50%{stroke-opacity:.35;stroke-width:6}}
@media (prefers-reduced-motion:reduce){.xo-map .xo-pin.sel circle:nth-of-type(2){animation:none}}
.xo-map .xo-pin.cl{display:none}
.xo-map .xo-pin.xo-dim{opacity:.22;pointer-events:none}
.xo-map .xo-cluster{cursor:pointer}
.xo-map .xo-cluster circle.xo-cb{fill:none;stroke:#10151c;stroke-width:1.6}
.xo-map .xo-cluster text{font:700 11px system-ui,sans-serif;text-anchor:middle;fill:#10151c;paint-order:stroke;stroke:#fff;stroke-width:3px;pointer-events:none}
.xo-map .xo-cluster:hover circle.xo-cb{stroke:#e5322d}
.xo-map .xo-camg{pointer-events:none}
.xo-clist{position:absolute;left:10px;right:10px;bottom:10px;max-height:46%;overflow:auto;background:#fff;color:#1c2430;border:1px solid #aeb6c2;border-radius:8px;box-shadow:0 2px 10px rgba(0,0,0,.25);padding:6px;z-index:3}
.xo-clist[hidden]{display:none}
.xo-clist h3{font-size:12px;margin:2px 6px 6px;color:#4a5667;font-weight:600}
.xo-clist button{display:flex;gap:8px;align-items:center;width:100%;text-align:left;font:inherit;color:inherit;background:none;border:0;border-radius:6px;padding:7px 6px;min-height:34px;cursor:pointer}
.xo-clist button:hover{background:#eef3fd}
.xo-clist i{flex:none;width:12px;height:12px;border-radius:50%;border:1px solid #10151c}
.xo-view.docked{inset:auto;border-left:0}
.xo-view .xo-dock-only{display:none}
.xo-view.docked .xo-dock-only{display:inline-flex}
.xo-view.compact .xo-bar h2,.xo-view.compact .xo-bar .xo-sp{display:none}
.xo-view.docked .xo-legend{display:none}
.xo-view.docked .xo-bar select{max-width:140px}
.xo-view.docked .xo-bar{gap:6px}
.xo-gearw{position:relative}
.xo-gearw>button[aria-expanded=true]{background:#1f4f8f;border-color:#3a7bd5}
.xo-pop{position:absolute;z-index:6;top:36px;right:0;width:min(380px,calc(100vw - 24px));max-height:min(70vh,560px);overflow:auto;display:flex;flex-direction:column;gap:6px;padding:10px 12px;background:#1a202b;border:1px solid #3a4558;border-radius:8px;box-shadow:0 6px 20px rgba(0,0,0,.45);font-size:12px}
.xo-pop[hidden]{display:none}
.xo-view:has(.xo-pop:not([hidden])){z-index:32}
.xo-pop h3{font-size:10px;text-transform:uppercase;letter-spacing:.05em;color:#8d99a8;margin:4px 0 0;font-weight:700}
.xo-pop h3:first-child{margin-top:0}
.xo-pop .xo-prow{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.xo-pop details{position:static}
.xo-pop details .xo-cols,.xo-pop details .xo-gpsbox{position:static;width:auto;min-width:0;max-height:200px;margin-top:6px;background:#141a23}
.xo-pop details summary{min-height:28px}
.xo-pop label{white-space:normal}
.xo-pop input[type=text]{font:inherit;color:inherit;background:#232c3b;border:1px solid #3a4558;border-radius:5px;padding:5px 9px;min-height:30px;min-width:0}
.xo-view.compact .xo-status{font-size:11px;padding:3px 8px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.xo-map.has-rect .xo-pin:not(.in){opacity:.3}
.xo-map .xo-lbl{font:600 10px system-ui,sans-serif;paint-order:stroke;stroke:#fff;stroke-width:3px;stroke-linejoin:round}
.xo-map .xo-lbl-grid{fill:#3d6ea8}.xo-map .xo-lbl-unit{fill:#8f5710}.xo-map .xo-lbl-cell{fill:#2c6b4d}
.xo-ov{position:absolute;pointer-events:none;color:#27303b;font:11px system-ui,sans-serif}
.xo-ov.sb{left:12px;bottom:10px;background:rgba(255,255,255,.85);padding:4px 8px 3px;border-radius:4px}
.xo-ov.nr{right:12px;top:10px;background:rgba(255,255,255,.85);border-radius:50%;width:46px;height:46px}
.xo-legend{position:absolute;left:10px;top:10px;display:flex;flex-direction:column;gap:2px;max-width:min(240px,55%);padding:6px 8px;border-radius:6px;background:rgba(255,255,255,.92);border:1px solid #c9ced6;color:#1c2430;font-size:12px}
.xo-legend b{font-size:10px;text-transform:uppercase;letter-spacing:.04em;color:#667283}
.xo-legend span{display:flex;gap:6px;align-items:center}
.xo-legend i{width:11px;height:11px;border-radius:50%;border:1px solid #10151c;flex:none}
.xo-empty{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:#667283;pointer-events:none;text-align:center;padding:20px}
@media (max-width:700px){.xo-nb button{min-height:44px;min-width:44px}.xo-nbn{min-height:44px}.xo-view{font-size:12px}.xo-bar{padding:6px;gap:5px}.xo-bar h2{display:none}.xo-bar select,.xo-bar button,.xo-bar details summary{min-height:36px}.xo-legend{font-size:11px;max-width:46%}.xo-bar .xo-sp{display:none}.xo-pop{position:fixed;left:12px;right:12px;top:auto;width:auto}}
`;

const DEFAULT_STATE: OverheadViewState = { region: 'model', filter: true, grid: true, units: false, cells: false, props: [], rect: null, gps: false, area: true, areaCam: 'frame', shots: false, look: 'current', panes: 'both', panel: 'closed', photos: false, progress: false, updates: false, nearby: NEARBY_DEFAULT, nearPin: null };

const el = <K extends keyof HTMLElementTagNameMap>(tag: K, cls?: string, attrs: Record<string, string> = {}, text?: string): HTMLElementTagNameMap[K] => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
};

export function createOverheadView(host: OverheadHost): OverheadView {
  if (!document.getElementById('xo-style')) {
    const s = document.createElement('style');
    s.id = 'xo-style';
    s.textContent = CSS;
    document.head.appendChild(s);
  }
  const st: OverheadViewState = { ...DEFAULT_STATE, props: [] };
  let root: HTMLElement | null = null;
  let unsub: (() => void) | null = null;
  let data: OverheadData | null = null;
  let sel: OverheadData | null = null;
  let areaMode = false;
  let selN: number | null = null;
  let hoverN: number | null = null;
  let camG: CameraGlyph | null = null;
  let walkM: WalkMark | null = null;
  let simL: SimLook | null = null;
  let cutM: PlanCutMark | null = null;
  let cutKey = '';
  let lookArmed = false;
  // Nearby: flip through the issues within a radius of an anchor issue (the viewer has no device position)
  const nb = { on: false, r: NEARBY_DEFAULT, same: false, touched: false, anchor: null as number | null, list: [] as number[], listD: new Map<number, { d: number; b: number }>(), step: false };
  let nbG: SVGGElement | null = null;
  let nbPending: string | null = null;
  let nbLpFired = false;
  let nbUi: { chip: HTMLButtonElement; box: HTMLElement; btn: HTMLButtonElement; this_: HTMLButtonElement; anchor: HTMLElement; same: HTMLButtonElement; count: HTMLElement; sel: HTMLElement; pos: HTMLElement; dir: HTMLElement; prev: HTMLButtonElement; next: HTMLButtonElement; chips: HTMLButtonElement[] } | null = null;
  /** The issues-state.json of an earlier export the pages are compared with. */
  let sinceFile: { name: string; bytes: Uint8Array } | null = null;
  let subsetWhere: () => string = () => '';
  let subsetSplit: () => string = () => '';
  let subsetDispatch: () => { dispatch?: string; dispatchRadius?: number; dispatchLevels?: 'same' | 'all'; dispatchOrder?: 'walk' | 'distance'; timeBudget?: number } = () => ({});
  let popClose: () => void = () => undefined;
  let popOpen: () => boolean = () => false;
  const gearBtn = (): HTMLElement | null => root?.querySelector('[data-act=overhead-gear]') ?? null;
  let groupKey = '';
  let dockRect: PaneRect | null = null;
  // the viewport: centre in svg coordinates (y down) and metres per pixel
  const vp = { cx: 0, cy: 0, s: 1 };
  let fitted = false;
  let ui: {
    region: HTMLSelectElement; lookSel: HTMLSelectElement; filter: HTMLInputElement; grid: HTMLInputElement; units: HTMLInputElement; cells: HTMLInputElement; area: HTMLButtonElement; clear: HTMLButtonElement;
    cols: HTMLElement; status: HTMLElement; map: HTMLElement; svg: SVGSVGElement; world: SVGGElement; rectEl: SVGRectElement; boxEl: SVGRectElement; legend: HTMLElement; sb: HTMLElement; nr: HTMLElement; empty: HTMLElement;
    svgBtn: HTMLButtonElement; htmlBtn: HTMLButtonElement;
    gpsBox: HTMLElement; gps: HTMLInputElement; geoNote: HTMLElement; estimate: HTMLElement; areaChk: HTMLInputElement; areaCam: HTMLSelectElement; shotsChk: HTMLInputElement;
    cam: SVGGElement; walk: SVGGElement; clusters: SVGGElement; clist: HTMLElement; split: HTMLButtonElement; look: HTMLButtonElement;
  } | null = null;

  /** The look in force: the choice, or the display mode the viewer is in now. */
  const lookNow = (): Look => {
    let mode: string | null = null;
    try { mode = (window as unknown as { __xrayTopBar?: { active(): string | null } }).__xrayTopBar?.active() ?? null; } catch { /* no top bar */ }
    return resolveLook(st.look, lookOfMode(mode));
  };
  const optionsOf = (rect: Rect | null): OverheadOptions => ({ region: parseRegion(st.region), rect, filter: st.filter, grid: st.grid, units: st.units, cells: st.cells, props: st.props, look: lookNow(), ...(activeCaptions() ? { captions: activeCaptions() } : {}) });

  function px(): { w: number; h: number } {
    const r = ui!.map.getBoundingClientRect();
    return { w: Math.max(1, r.width), h: Math.max(1, r.height) };
  }
  function applyView(): void {
    if (!ui) return;
    const { w, h } = px();
    ui.svg.setAttribute('viewBox', `${vp.cx - (vp.s * w) / 2} ${vp.cy - (vp.s * h) / 2} ${vp.s * w} ${vp.s * h}`);
    ui.svg.style.setProperty('--u', String(vp.s));
    const sb = niceScale(vp.s);
    drawCam();
    drawWalk();
    regroup(false);
    drawCaps();
    ui.sb.innerHTML = `<svg width="${Math.ceil(sb.px) + 56}" height="22" style="display:block"><path d="M1 8v7h${sb.px.toFixed(1)}v-7M${(sb.px / 2).toFixed(1)} 11v4" fill="none" stroke="#27303b" stroke-width="1.4"/><text x="1" y="7" font-size="10" fill="#27303b">0</text><text x="${(sb.px + 4).toFixed(1)}" y="14" font-size="10" fill="#27303b">${xml(sb.text)}</text></svg>`;
  }
  /** The captions next to the pins (Issues list menu / View settings): laid out in pixels on every pan and zoom, no overlaps, the lowest ranks hidden. */
  function drawCaps(): void {
    if (!ui || !data) return;
    let box = ui.map.querySelector<HTMLElement>('.xo-vcaps');
    if (!box) { box = el('div', 'xo-vcaps', { 'data-overhead-caps': '' }); ui.map.insertBefore(box, ui.map.children[1] ?? null); }
    const withCap = data.pins.filter((p) => p.caption && !cutM?.dim.has(p.guid));
    if (!withCap.length) { box.textContent = ''; return; }
    const { w, h } = px();
    const at = (p: { x: number; y: number }): { x: number; y: number } => ({ x: w / 2 + (p.x - vp.cx) / vp.s, y: h / 2 + (-p.y - vp.cy) / vp.s });
    const hiddenPin = new Set(Array.from(ui.world.querySelectorAll<SVGGElement>('.xo-pin.cl')).map((e) => Number(e.dataset['n'])));
    const items = withCap.filter((p) => !hiddenPin.has(p.n)).map((p) => { const c = at(p); return { id: p.n, x: c.x, y: c.y, w: captionWidth(p.caption!.length), h: captionHeight(), priority: (p.capRank ?? 0) + (p.n === selN ? 1e6 : 0) }; });
    const vis = items.filter((i) => i.x > -20 && i.y > -20 && i.x < w + 20 && i.y < h + 20);
    const r = layoutCaptions(vis, { pinR: 10, width: w, height: h, obstacles: data.pins.map(at) });
    const byN = new Map(withCap.map((p) => [p.n, p]));
    box.textContent = '';
    for (const pl of r.placed) {
      const d = el('span', 'xo-vcap', { 'data-cap': String(pl.id) }, byN.get(pl.id)!.caption!);
      d.style.left = `${Math.round(pl.x)}px`; d.style.top = `${Math.round(pl.y)}px`;
      box.appendChild(d);
    }
  }
  const pinEl = (n: number): SVGGElement | null => ui?.world.querySelector<SVGGElement>(`#xo-p${n}`) ?? null;
  const pinOfGuid = (guid: string | null): number | null => (guid ? data?.pins.find((p) => p.guid === guid)?.n ?? null : null);

  /** The selected and hovered pins carry their classes; the selected one is on top of every other. */
  function applyMarks(): void {
    if (!ui) return;
    for (const x of Array.from(ui.world.querySelectorAll('.xo-pin.sel, .xo-pin.hl, .xo-pin.pk'))) x.classList.remove('sel', 'hl', 'pk');
    const picked = host.picked?.() ?? [];
    if (picked.length > 1) for (const g of picked) { const n = pinOfGuid(g); if (n !== null) pinEl(n)?.classList.add('pk'); }
    if (hoverN !== null) pinEl(hoverN)?.classList.add('hl');
    const e = selN !== null ? pinEl(selN) : null;
    if (e) { e.classList.add('sel'); e.parentNode?.appendChild(e); }
  }

  /** Pins that overlap at this zoom merge into a count bubble split by colour; the selected pin is never in one. Redrawn only when the groups change. */
  function regroup(force: boolean): void {
    if (!ui || !data) return;
    const g = groupPins(data.pins.filter((p) => !cutM?.dim.has(p.guid)).map((p) => ({ n: p.n, x: p.x, y: p.y, c: simL?.get(p.guid)?.colour ?? p.colour })), 15 * vp.s, selN);
    const key = `${g.groups.map((x) => x.ns.join('.')).join('|')}#${data.pins.length}${cutKey}`;
    if (!force && key === groupKey) { return; }
    groupKey = key;
    const inGroup = new Set(g.groups.flatMap((x) => x.ns));
    for (const e of Array.from(ui.world.querySelectorAll<SVGGElement>('.xo-pin'))) e.classList.toggle('cl', inGroup.has(Number(e.dataset['n'])));
    const colourOf = new Map(data.pins.map((p) => [p.n, simL?.get(p.guid)?.colour ?? p.colour]));
    ui.clusters.innerHTML = g.groups.map((x) => {
      const r = bubbleRadius(x.ns.length);
      return `<g class="xo-cluster" data-ns="${x.ns.join(',')}" data-same="${x.same ? 1 : 0}" transform="translate(${x.x} ${-x.y})"><g class="xo-u"><title>${x.ns.length} issues: ${x.ns.slice(0, 12).map((n) => `#${n}`).join(' ')}${x.ns.length > 12 ? ' ...' : ''}</title>${pieSvg(x.ns.map((n) => colourOf.get(n) ?? '#9aa3af'), r)}<circle class="xo-cb" r="${r}"/><text dy=".35em">${x.ns.length}</text></g></g>`;
    }).join('');
  }

  /** The camera of the 3D view as a dot with its view cone, in pixels (it keeps its size when you zoom the plan). */
  function drawCam(): void {
    if (!ui) return;
    const c = camG;
    if (!c) { ui.cam.innerHTML = ''; return; }
    const L = 78;
    const a = (c.headingDeg * Math.PI) / 180;
    const h = (Math.min(c.hfovDeg, 160) * Math.PI) / 360;
    const pt = (ang: number): string => `${(L * Math.sin(ang)).toFixed(1)} ${(-L * Math.cos(ang)).toFixed(1)}`;
    ui.cam.innerHTML = `<g transform="translate(${c.x} ${-c.y})" data-x="${c.x.toFixed(2)}" data-y="${c.y.toFixed(2)}" data-h="${c.headingDeg.toFixed(1)}"><g class="xo-u"><path d="M0 0L${pt(a - h)}A${L} ${L} 0 0 1 ${pt(a + h)}z" fill="rgba(36,95,168,.2)" stroke="#245fa8" stroke-width="1.2"/><g transform="rotate(${c.headingDeg.toFixed(1)})"><path d="M0 -10L6 5L0 2L-6 5z" fill="#245fa8" stroke="#fff" stroke-width="1.4"/></g><circle r="2.2" fill="#fff"/></g></g>`;
  }

  /** The inspector of a round: the trail (older points fainter) and the marker with its heading, in pixels so that they keep their size. */
  function drawWalk(): void {
    if (!ui) return;
    const w = walkM;
    if (!w) { ui.walk.innerHTML = ''; return; }
    let segs = '';
    const T = w.trail.slice(-160);
    for (let i = 1; i < T.length; i++) {
      const a = trailAlpha((T[i - 1]!.s + T[i]!.s) / 2, w.walked);
      if (a < 0.03) continue;
      segs += `<line x1="${T[i - 1]!.x.toFixed(2)}" y1="${(-T[i - 1]!.y).toFixed(2)}" x2="${T[i]!.x.toFixed(2)}" y2="${(-T[i]!.y).toFixed(2)}" stroke-opacity="${a.toFixed(2)}"/>`;
    }
    ui.walk.innerHTML = `<g class="xo-trail" fill="none" stroke="#d9480f" stroke-width="3.2" stroke-linecap="round" style="vector-effect:non-scaling-stroke">${segs.replace(/<line /g, '<line vector-effect="non-scaling-stroke" ')}</g><g transform="translate(${w.x.toFixed(2)} ${(-w.y).toFixed(2)})" data-walker data-x="${w.x.toFixed(2)}" data-y="${w.y.toFixed(2)}" data-h="${w.headingDeg.toFixed(1)}"><g class="xo-u"><g transform="rotate(${w.headingDeg.toFixed(1)})"><path d="M0 -17L6.5 -7L-6.5 -7z" fill="#d9480f" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></g><circle r="8" fill="#d9480f" stroke="#fff" stroke-width="2.4"/><circle r="3" fill="#fff"/></g></g>`;
  }

  /** Simulated pin looks: the colour of the status on the pin, and a tick on a closed one. Drawn again after every render. */
  function applySim(): void {
    if (!ui || !data) return;
    for (const p of data.pins) {
      const e = pinEl(p.n);
      if (!e) continue;
      const disc = e.querySelector<SVGCircleElement>('circle:nth-of-type(2)');
      if (!disc) continue;
      e.classList.toggle('xo-dim', !!cutM?.dim.has(p.guid));
      const look = simL?.get(p.guid);
      disc.setAttribute('fill', look?.colour ?? p.colour);
      const holder = disc.parentElement!;
      holder.querySelector('.xo-tick')?.remove();
      if (look?.tick) {
        const ns = 'http://www.w3.org/2000/svg';
        const g = document.createElementNS(ns, 'g');
        g.setAttribute('class', 'xo-tick');
        g.innerHTML = '<circle cx="9" cy="-9" r="5.5" fill="#1f7a45" stroke="#fff" stroke-width="1.4"/><path d="M6.3 -9.2L8.4 -7L12 -11.2" fill="none" stroke="#fff" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>';
        holder.appendChild(g);
      }
    }
    regroup(true);
  }

  /** The cutaway of a round (walkCut.ts): the shapes of the level only, drawn over the plan; the pins stay. Fits the view to the level and the walker. */
  function applyCut(refit: boolean): void {
    if (!ui || !data) return;
    const old = ui.world.querySelector('.xo-plan');
    if (!old) return;
    const src = host.source();
    let shapes = data.shapes;
    let box: Rect = data.bounds;
    if (cutM && src) {
      const shift = src.scene.originShift ?? [0, 0, 0];
      const prep = prepareFootprints(src.scene.elements, shift);
      const pass = cutPass(prep, cutM.elevation, cutM.height);
      shapes = buildShapes(prep, src.hulls?.() ?? null, shift, data.bounds, pass).shapes;
      let ext = cutExtent(prep, pass, data.bounds);
      for (const p of data.pins) {
        if (cutM.dim.has(p.guid)) continue;
        ext = ext ? [Math.min(ext[0], p.x), Math.min(ext[1], p.y), Math.max(ext[2], p.x), Math.max(ext[3], p.y)] : [p.x, p.y, p.x, p.y];
      }
      if (ext) box = ext;
    }
    const tmp = document.createElementNS('http://www.w3.org/2000/svg', 'g');
    tmp.innerHTML = mapContent({ ...data, shapes, grid: [], outlines: [], pins: [] }, 0, true);
    const fresh = tmp.querySelector('.xo-plan');
    if (fresh) old.replaceWith(fresh);
    cutKey = cutM ? `|cut:${cutM.level}` : '';
    groupKey = '';
    applySim();
    if (refit && ui) {
      const { w, h } = px();
      const v = fitView(box, cutM?.at ?? null, w, h);
      vp.s = v.s;
      vp.cx = v.cx;
      vp.cy = -v.cy;
      applyView();
    }
  }

  function showList(ns: number[], at: string): void {
    if (!ui || !data) return;
    ui.clist.textContent = '';
    ui.clist.appendChild(el('h3', undefined, undefined, `${ns.length} issues ${at}`));
    for (const n of ns) {
      const p = data.pins.find((q) => q.n === n);
      if (!p) continue;
      const b = el('button', undefined, { type: 'button', 'data-n': String(n) });
      const i = el('i');
      i.style.background = p.colour;
      b.append(i, document.createTextNode(`#${p.n} ${p.title}`));
      b.addEventListener('click', () => { ui!.clist.hidden = true; selectPin(n, true); });
      ui.clist.appendChild(b);
    }
    ui.clist.hidden = false;
  }

  /** Select a pin: ring and pulse, the status line, and (from a tap) the other pane hears of it. */
  function selectPin(n: number | null, fromUser: boolean): void {
    selN = n;
    applyMarks();
    regroup(false);
    nbRefresh(true);
    const p = n === null ? undefined : data?.pins.find((q) => q.n === n);
    if (p && ui) ui.status.textContent = `#${p.n} ${p.title}: ${p.type}, ${p.status}${p.priority ? `, ${p.priority}` : ''}${p.place ? `, ${p.place}` : ''}`;
    if (fromUser) host.link?.pinPicked(p?.guid ?? null);
  }

  function zoomToGroup(ns: number[], same: boolean): void {
    if (!data || !ui) return;
    const m = data.pins.filter((p) => ns.includes(p.n));
    if (!m.length) return;
    if (same) { showList(ns, 'at this point'); return; }
    const cx = m.reduce((s, p) => s + p.x, 0) / m.length;
    const cy = m.reduce((s, p) => s + p.y, 0) / m.length;
    const { w, h } = px();
    const bw = Math.max(...m.map((p) => p.x)) - Math.min(...m.map((p) => p.x));
    const bh = Math.max(...m.map((p) => p.y)) - Math.min(...m.map((p) => p.y));
    // enough zoom that the pins are more than a bubble apart, never less than a third of the span in view
    vp.s = Math.min(vp.s / 2.2, Math.max(bw / (w * 0.6), bh / (h * 0.6), 1e-3));
    vp.cx = cx;
    vp.cy = -cy;
    applyView();
  }

  function fit(): void {
    if (!ui || !data) return;
    const { w, h } = px();
    const bw = data.bounds[2] - data.bounds[0];
    const bh = data.bounds[3] - data.bounds[1];
    vp.s = Math.max(bw / w, bh / h) * 1.02;
    vp.cx = (data.bounds[0] + data.bounds[2]) / 2;
    vp.cy = -(data.bounds[1] + data.bounds[3]) / 2;
    fitted = true;
    applyView();
  }
  const toPlan = (clientX: number, clientY: number): { x: number; y: number } => {
    const r = ui!.map.getBoundingClientRect();
    return { x: vp.cx + (clientX - r.left - r.width / 2) * vp.s, y: -(vp.cy + (clientY - r.top - r.height / 2) * vp.s) };
  };


  // ---- Nearby (the viewer's plan): the issues within a radius of the anchor issue, nearest first, one step at a time. The maths is overheadNearby.ts (the exported GPS page runs its twin).
  const pinOfN = (n: number | null): OverheadData['pins'][number] | undefined => (n === null ? undefined : data?.pins.find((q) => q.n === n));
  function nbFrom(a: OverheadData['pins'][number], p: OverheadData['pins'][number]): { d: number; b: number } {
    const [e, n] = planEnu(data!.northDeg, data!.geo?.scale ?? 1, p.x - a.x, p.y - a.y);
    return { d: Math.hypot(e, n), b: bearingOf(e, n) };
  }
  /** Work out the list again (`live`: the order is kept while it is right within the hysteresis), then draw the controls and the radius. */
  function nbRefresh(live: boolean): void {
    if (!nbUi) return;
    nbUi.box.hidden = !nb.on;
    nbUi.btn.setAttribute('aria-pressed', String(nb.on));
    if (!nb.on) { nbDraw(); return; }
    if (!data || (nb.anchor !== null && !pinOfN(nb.anchor))) { nb.anchor = null; }
    if (nb.anchor === null && selN !== null) {
      nb.anchor = selN;
      if (!nb.touched) nb.same = nearbySameDefault('this', pinOfN(nb.anchor)?.level ?? '');
    }
    const a = pinOfN(nb.anchor);
    nb.listD.clear();
    if (a && data) {
      const items = data.pins.map((p) => { const f = nbFrom(a, p); nb.listD.set(p.n, f); return { n: p.n, d: f.d, p: priorityRank(p.priority), lv: p.level ?? '' }; });
      nb.list = nearbyList(items, { r: nb.r, same: nb.same, lv: a.level ?? '', ex: a.n, prev: live ? nb.list : null, hyst: NEARBY_HYST }).map((x) => x.n);
    } else nb.list = [];
    const u = nbUi;
    const lv = a?.level ?? '';
    u.box.dataset['mode'] = a ? 'this' : '';
    u.anchor.textContent = a ? `Near #${a.n} ${a.title}` : 'Select an issue to see what is near it.';
    u.this_.disabled = selN === null;
    u.this_.textContent = a && selN !== null && selN !== a.n && !nb.list.includes(selN) ? 'Re-centre here' : 'Near this';
    u.this_.setAttribute('aria-pressed', String(!!a && selN === a.n));
    u.chips.forEach((c) => c.setAttribute('aria-pressed', String(Number(c.dataset['r']) === nb.r)));
    u.same.disabled = !lv;
    u.same.setAttribute('aria-pressed', String(!!lv && nb.same));
    u.same.title = a && !lv ? 'This issue has no level, so there is nothing to compare' : 'Only the issues on the level of the anchor issue';
    u.count.textContent = a ? nearbyCount(nb.list.length, nb.r) : '';
    u.chip.textContent = `${a ? `Near #${a.n}` : 'Nearby'} · ${nb.r} m${a ? ` · ${nb.list.length}` : ''} ▾`;
    const at = nb.list.indexOf(selN ?? -1);
    const f = a && selN !== null ? nb.listD.get(selN) : undefined;
    u.sel.textContent = selN !== null ? `#${selN} ${pinOfN(selN)?.title ?? ''}` : 'No issue shown';
    u.pos.textContent = at >= 0 ? `${at + 1} of ${nb.list.length}` : '';
    u.dir.textContent = f ? (selN === a!.n ? 'this issue' : nearbyDir(f.d, f.b)) : '';
    u.prev.disabled = u.next.disabled = !nb.list.length;
    nbDraw();
  }
  /** The radius around the anchor and a dashed ring on the anchor (the selected pin has its own ring and pulse). */
  function nbDraw(): void {
    if (!nbG) return;
    const a = nb.on ? pinOfN(nb.anchor) : undefined;
    if (!a) { nbG.innerHTML = ''; return; }
    const sc = data?.geo?.scale ?? 1;
    nbG.innerHTML = `<circle id="xo-nbr" cx="${a.x}" cy="${-a.y}" r="${nb.r / sc}" fill="rgba(58,123,213,.08)" stroke="#6fa8ff" stroke-width="1.6" stroke-dasharray="7 5" vector-effect="non-scaling-stroke"/><g transform="translate(${a.x} ${-a.y})"><g class="xo-u"><circle r="19" fill="none" stroke="#6fa8ff" stroke-width="2.4" stroke-dasharray="4 3"/><circle r="26" fill="none" stroke="#6fa8ff" stroke-width="1.4"/><path d="M-5 -34h10l-5 7z" fill="#6fa8ff"/></g></g>`;
  }
  /** The anchor chosen directly (long-press or right-click on a pin, the Near # field, "Work near this"): it need not be selected, and it stays locked while flipping. */
  function nbAnchorTo(n: number): boolean {
    if (!data || !pinOfN(n)) { if (ui) ui.status.textContent = `There is no issue #${n} on this plan.`; return false; }
    if (!nb.on) nbToggle(true);
    nb.anchor = n;
    if (!nb.touched) nb.same = nearbySameDefault('this', pinOfN(n)?.level ?? '');
    nbRefresh(false);
    return true;
  }
  /** Put a pin in the middle of the plan (the zoom kept unless it was off the view). */
  function nbCentreOn(n: number): void {
    const p = pinOfN(n);
    if (!p || !ui) return;
    const { w, h } = px();
    const v = nearbyCentre({ cx: vp.cx, cy: vp.cy, s: vp.s }, p.x, p.y, w, h);
    vp.cx = v.cx; vp.cy = v.cy; vp.s = v.s;
    applyView();
  }
  /** One step through the list (wrapping at the ends): select the issue and put it in the middle, the zoom kept unless it was off the view. */
  function nbGo(dir: 1 | -1): void {
    if (!nb.on || !ui) return;
    nbRefresh(true);
    if (!nb.list.length) { ui.status.textContent = nb.anchor === null ? 'Select an issue to see what is near it.' : `Nothing within ${nb.r} m. Try a bigger radius.`; return; }
    const to = nb.list[nearbyStep(nb.list.length, nb.list.indexOf(selN ?? -1), dir)]!;
    selectPin(to, true);
    const g = pinOfN(to)?.guid;
    if (g) host.selectIssue?.(g);
    const p = pinOfN(to);
    if (p) { const { w, h } = px(); const v = nearbyCentre({ cx: vp.cx, cy: vp.cy, s: vp.s }, p.x, p.y, w, h); vp.cx = v.cx; vp.cy = v.cy; vp.s = v.s; applyView(); }
  }
  const nbKeys = (e: KeyboardEvent): void => {
    if (!nb.on || !root || root.hidden || e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey) return;
    const t = e.target as HTMLElement | null;
    if (t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable)) return;
    const dir = e.key === 'ArrowLeft' || e.key === '[' ? -1 : e.key === 'ArrowRight' || e.key === ']' ? 1 : 0;
    if (!dir) return;
    e.preventDefault();
    e.stopPropagation();
    nbGo(dir);
  };
  function nbToggle(on: boolean): void {
    nb.on = on;
    if (on) { nb.anchor = null; nb.touched = false; nb.same = false; nb.r = st.nearby; document.addEventListener('keydown', nbKeys, true); } else document.removeEventListener('keydown', nbKeys, true);
    nbRefresh(false);
  }

  function say(): void {
    if (!ui) return;
    const d = sel ?? data;
    if (!d) { ui.status.textContent = 'No model loaded.'; return; }
    const shown = `${d.pins.length} issue${d.pins.length === 1 ? '' : 's'}`;
    const noPin = d.noPin ? `, ${d.noPin} without a pin` : '';
    ui.status.textContent = `${d.regionLabel}${st.rect ? ' (area)' : ''}: ${shown}${noPin}. ${d.footStats.drawn.toLocaleString('en-US')} shapes from ${d.footStats.input.toLocaleString('en-US')} elements.${st.filter ? '' : ' Filter not applied.'}`;
  }

  function renderRegionOptions(src: OverheadSource | null): void {
    const sel = ui!.region;
    sel.textContent = '';
    const add = (parent: Element, value: string, text: string): void => { const o = el('option', undefined, { value }, text); parent.appendChild(o); };
    add(sel, 'model', 'Whole model');
    const bands = src ? levelBands(src.scene) : [];
    if (bands.length) {
      const g = el('optgroup', undefined, { label: 'Levels' });
      for (const b of bands) add(g, `level:${b.name}`, b.name);
      sel.appendChild(g);
    }
    for (const s of src?.partition?.schemes ?? []) {
      if (s.role === 'facet' || s.kind === 'storey') continue;
      const cells = cellChoices(src!.partition, s.id).slice(0, 200);
      if (!cells.length) continue;
      const g = el('optgroup', undefined, { label: `${s.label}: ${s.id}` });
      for (const c of cells) add(g, `cell:${s.id}/${c.key}`, c.name);
      sel.appendChild(g);
    }
    add(sel, 'box', 'Section box');
    if (!Array.from(sel.options).some((o) => o.value === st.region)) st.region = 'model';
    sel.value = st.region;
  }

  function render(refit: boolean): void {
    if (!ui) return;
    const src = host.source();
    ui.empty.hidden = true;
    data = null;
    sel = null;
    if (!src) {
      ui.world.innerHTML = '';
      ui.empty.hidden = false;
      ui.empty.textContent = 'Open a model to see its issues from above.';
      say();
      return;
    }
    renderRegionOptions(src);
    try {
      data = buildOverhead(src, optionsOf(null));
      sel = st.rect ? buildOverhead(src, optionsOf(st.rect)) : null;
    } catch (e) {
      data = null;
      ui.world.innerHTML = '';
      ui.empty.hidden = false;
      ui.empty.textContent = e instanceof Error ? e.message.replace(/^region: /, '') : String(e);
      if (st.region === 'box') { st.region = 'model'; }
      ui.status.textContent = ui.empty.textContent;
      return;
    }
    ui.world.innerHTML = mapContent(data, 0, true);
    ui.map.classList.toggle('dk', isDark(data.look));
    groupKey = '';
    if (cutM) queueMicrotask(() => applyCut(false));
    if (simL) queueMicrotask(applySim);
    if (selN !== null && !data.pins.some((p) => p.n === selN)) selN = null;
    ui.clist.hidden = true;
    ui.map.classList.toggle('has-rect', !!st.rect);
    if (st.rect && sel) {
      const inSel = new Set(sel.pins.map((p) => p.n));
      for (const p of Array.from(ui.world.querySelectorAll<SVGGElement>('.xo-pin'))) p.classList.toggle('in', inSel.has(Number(p.dataset['n'])));
    }
    updateRectEl();
    // legend of the pins on the plan
    ui.legend.textContent = '';
    ui.legend.hidden = !data.legend.length;
    if (data.legend.length) {
      ui.legend.appendChild(el('b', undefined, undefined, `Pins by ${data.legendBy}`));
      for (const e of data.legend) {
        const row = el('span');
        const i = el('i');
        i.style.background = e.colour;
        row.append(i, document.createTextNode(`${e.label} ${e.count}`));
        ui.legend.appendChild(row);
      }
    }
    // table columns
    renderCols();
    refreshGps();
    ui.nr.innerHTML = `<svg width="46" height="46" viewBox="-23 -28 46 46">${northArrow(data.northDeg)}</svg>`;
    ui.svgBtn.disabled = ui.htmlBtn.disabled = false;
    if (refit || !fitted) fit();
    else applyView();
    regroup(true);
    applyMarks();
    regroup(false);
    if (nbPending) {
      const g = nbPending, p = data.pins.find((q) => q.guid === g);
      nbPending = null;
      if (p && nbAnchorTo(p.n)) nbCentreOn(p.n);
    }
    nbRefresh(false);
    if (selN === null) say();
  }

  function renderCols(): void {
    const cols = host.propColumns();
    ui!.cols.textContent = '';
    if (!cols.length) { ui!.cols.appendChild(el('span', undefined, undefined, 'No properties on the issues.')); return; }
    ui!.cols.appendChild(el('span', undefined, undefined, 'Properties in the HTML table (private ones are never written)'));
    for (const c of cols) {
      const l = el('label');
      const cb = el('input', undefined, { type: 'checkbox', 'data-prop': c }) as HTMLInputElement;
      cb.checked = st.props.includes(c);
      cb.addEventListener('change', () => { st.props = cb.checked ? [...st.props, c] : st.props.filter((x) => x !== c); });
      l.append(cb, document.createTextNode(c));
      ui!.cols.appendChild(l);
    }
  }

  function updateRectEl(): void {
    if (!ui) return;
    const r = st.rect;
    if (!r) { ui.rectEl.setAttribute('width', '0'); ui.rectEl.setAttribute('height', '0'); ui.clear.disabled = true; return; }
    ui.rectEl.setAttribute('x', String(r[0]));
    ui.rectEl.setAttribute('y', String(-r[3]));
    ui.rectEl.setAttribute('width', String(r[2] - r[0]));
    ui.rectEl.setAttribute('height', String(r[3] - r[1]));
    ui.clear.disabled = false;
  }

  function setRect(r: Rect | null): void {
    st.rect = r ? [Math.min(r[0], r[2]), Math.min(r[1], r[3]), Math.max(r[0], r[2]), Math.max(r[1], r[3])] : null;
    render(false);
  }

  /** The GPS option: usable only when the model has a location; otherwise disabled with the reason and where to set one. */
  function refreshGps(): void {
    if (!ui) return;
    const src = host.source();
    const g = src?.georef ?? null;
    ui.gps.disabled = !g;
    ui.gps.checked = !!g && st.gps;
    ui.geoNote.textContent = '';
    if (!g) {
      ui.geoNote.appendChild(el('div', 'xo-warn', undefined, 'Not available: this model has no location on Earth (no IfcMapConversion in a UTM system, no IfcSite latitude and longitude). Set one in Settings > Map > Align manually..., then reopen this list.'));
    } else {
      ui.geoNote.appendChild(el('div', undefined, undefined, `Location: ${src?.geoStatus ?? 'set'} (${g.lat.toFixed(5)}, ${g.lon.toFixed(5)}). The file embeds this and each issue's latitude and longitude.`));
    }
    ui.geoNote.appendChild(el('div', undefined, undefined, 'The device position stays in the page: nothing sends it, no tracking, no analytics. The one calibration offset is kept in the browser for that file.'));
    ui.geoNote.appendChild(el('div', undefined, undefined, 'The file makes no network request: no map tiles, images, fonts or scripts from outside.'));
  }

  // ---- pointer: pan, pinch, zoom, rectangle, pin tap
  function wire(map: HTMLElement): void {
    const ptrs = new Map<number, { x: number; y: number }>();
    let lastHover: number | null = null;
    let drag: { kind: 'pan' | 'rect' | 'box'; sx: number; sy: number; cx: number; cy: number; moved: boolean; start: { x: number; y: number }; target: Element | null } | null = null;
    let pinch: { d: number; s: number } | null = null;
    map.addEventListener('pointerdown', (e) => {
      try { map.setPointerCapture(e.pointerId); } catch { /* a synthetic pointer */ }
      if (e.isPrimary) { ptrs.clear(); pinch = null; } // a lost pointerup must not wedge the pointer map
      ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (ptrs.size === 2) {
        const [a, b] = [...ptrs.values()] as [{ x: number; y: number }, { x: number; y: number }];
        pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), s: vp.s };
        drag = null;
        return;
      }
      if (ptrs.size > 2) return;
      const kind = e.button !== 0 ? 'pan' : areaMode ? 'rect' : e.shiftKey && host.pick ? 'box' : 'pan';
      drag = { kind, sx: e.clientX, sy: e.clientY, cx: vp.cx, cy: vp.cy, moved: false, start: toPlan(e.clientX, e.clientY), target: e.target as Element };
    });
    map.addEventListener('pointermove', (e) => {
      if (!ptrs.has(e.pointerId)) return;
      ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (pinch && ptrs.size >= 2) {
        const [a, b] = [...ptrs.values()] as [{ x: number; y: number }, { x: number; y: number }];
        const d = Math.hypot(a.x - b.x, a.y - b.y);
        const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
        const before = toPlan(mid.x, mid.y);
        vp.s = Math.min(1e5, Math.max(1e-3, pinch.s * (pinch.d / Math.max(d, 1))));
        const after = toPlan(mid.x, mid.y);
        vp.cx += before.x - after.x;
        vp.cy -= before.y - after.y;
        applyView();
        return;
      }
      if (!drag) return;
      const dx = e.clientX - drag.sx;
      const dy = e.clientY - drag.sy;
      if (!drag.moved && Math.hypot(dx, dy) < 4) return;
      drag.moved = true;
      if (drag.kind === 'pan') {
        vp.cx = drag.cx - dx * vp.s;
        vp.cy = drag.cy - dy * vp.s;
        applyView();
      } else {
        const p = toPlan(e.clientX, e.clientY);
        const r: Rect = [Math.min(drag.start.x, p.x), Math.min(drag.start.y, p.y), Math.max(drag.start.x, p.x), Math.max(drag.start.y, p.y)];
        const el = drag.kind === 'box' ? ui!.boxEl : ui!.rectEl;
        el.setAttribute('x', String(r[0]));
        el.setAttribute('y', String(-r[3]));
        el.setAttribute('width', String(r[2] - r[0]));
        el.setAttribute('height', String(r[3] - r[1]));
      }
    });
    const end = (e: PointerEvent): void => {
      ptrs.delete(e.pointerId);
      if (ptrs.size < 2) pinch = null;
      const d = drag;
      if (!d || ptrs.size) return;
      drag = null;
      if (d.kind === 'box' && d.moved) {
        boxSelect(d.start, toPlan(e.clientX, e.clientY), e.ctrlKey || e.metaKey);
      } else if (d.kind === 'rect' && d.moved) {
        const p = toPlan(e.clientX, e.clientY);
        if (Math.abs(p.x - d.start.x) * 1 > vp.s * 6 && Math.abs(p.y - d.start.y) > vp.s * 6) setRect([d.start.x, d.start.y, p.x, p.y]);
        else updateRectEl();
      } else if (!d.moved && nbLpFired) {
        nbLpFired = false; // the long press opened the menu: it must not also select the pin
      } else if (!d.moved) {
        const t = d.target as Element | null;
        const pin = t?.closest?.('.xo-pin') as SVGGElement | null | undefined;
        const cl = t?.closest?.('.xo-cluster') as SVGGElement | null | undefined;
        if (cl) {
          zoomToGroup((cl.dataset['ns'] ?? '').split(',').map(Number), cl.dataset['same'] === '1');
        } else if (pin && (e.ctrlKey || e.metaKey || e.shiftKey)) {
          // Ctrl/Cmd or Shift: toggle the pin in the picked set (the multi-selection)
          const g = data?.pins.find((q) => q.n === Number(pin.dataset['n']))?.guid;
          if (g) document.dispatchEvent(new CustomEvent('xray:pin-pick', { detail: { guid: g, mode: 'toggle' } }));
        } else if (pin) {
          ui!.clist.hidden = true;
          selectPin(Number(pin.dataset['n']), true);
        } else {
          ui!.clist.hidden = true;
          const here = toPlan(e.clientX, e.clientY);
          if (host.link?.active() && (lookArmed || e.altKey || e.ctrlKey || e.metaKey)) {
            api.lookFrom(here.x, here.y);
            setLook(false);
          } else {
            if (selN !== null) selectPin(null, false);
            if (st.rect && !areaMode) say();
          }
        }
      }
    };
    map.addEventListener('pointermove', (e) => {
      if (e.buttons) return;
      const pin = (e.target as Element | null)?.closest?.('.xo-pin') as SVGGElement | null | undefined;
      const n = pin ? Number(pin.dataset['n']) : null;
      if (n === lastHover) return;
      lastHover = n;
      host.link?.pinHover(n === null ? null : data?.pins.find((p) => p.n === n)?.guid ?? null);
    });
    map.addEventListener('pointerleave', () => { if (lastHover !== null) { lastHover = null; host.link?.pinHover(null); } });
    map.addEventListener('pointerup', end);
    map.addEventListener('pointercancel', end);
    map.addEventListener('wheel', (e) => {
      e.preventDefault();
      const before = toPlan(e.clientX, e.clientY);
      vp.s = Math.min(1e5, Math.max(1e-3, vp.s * Math.exp(e.deltaY * 0.0015)));
      const after = toPlan(e.clientX, e.clientY);
      vp.cx += before.x - after.x;
      vp.cy -= before.y - after.y;
      applyView();
    }, { passive: false });
    map.addEventListener('dblclick', () => fit());
  }

  /** Shift-drag: the pins inside the box are the picked set (Ctrl or Cmd with it: they join the set). Pins in a merged count bubble count too. */
  function boxSelect(a: { x: number; y: number }, b: { x: number; y: number }, add: boolean): void {
    if (ui) { for (const k of ['width', 'height'] as const) ui.boxEl.setAttribute(k, '0'); }
    if (!data || !host.pick) return;
    const [x0, x1] = [Math.min(a.x, b.x), Math.max(a.x, b.x)];
    const [y0, y1] = [Math.min(a.y, b.y), Math.max(a.y, b.y)];
    const hit = data.pins.filter((p) => p.x >= x0 && p.x <= x1 && p.y >= y0 && p.y <= y1).map((p) => p.guid);
    host.pick(hit, add ? 'add' : 'replace');
    host.say(`${hit.length} issue${hit.length === 1 ? "" : "s"} selected in the box.`);
  }

  /** The size of the HTML with the options now, for the dialog. */
  function estimateNow(): ReturnType<OverheadView['estimate']> {
    const d = api.exportData({ detail: st.panel !== 'none' });
    if (!d) return null;
    const live = !!d.geo && st.gps;
    const page = buildOverheadHtml(d, { ...(live ? { gps: true, nearby: st.nearby, ...(st.nearPin ? { nearPin: st.nearPin } : {}) } : {}), layout: { panes: st.panes, panel: st.panel } }).length;
    const has = !!host.shots;
    const area = has && st.area ? estimateShot(AREA_SETTINGS) : 0;
    const n = d.pins.length;
    const shots = has && st.shots ? n * estimateShot(SHOT_SETTINGS) : 0;
    const total = page + area + shots;
    const parts = [`Page ${sizeText(page)}`];
    if (area) parts.push(`area picture about ${sizeText(area)}`);
    if (shots) parts.push(`${n} shots at ${SHOT_SETTINGS.w} x ${SHOT_SETTINGS.h} about ${sizeText(shots)}`);
    const text = `${parts.join(' + ')} = about ${sizeText(total)}`;
    return { page, area, shots, total, text };
  }
  function updateEstimate(): void {
    if (!ui || !ui.estimate.closest('details')?.open) return;
    const e = estimateNow();
    ui.estimate.textContent = e ? e.text : 'Nothing to export.';
  }

  function setLook(on: boolean): void {
    lookArmed = on;
    ui?.look.setAttribute('aria-pressed', String(on));
    ui?.map.classList.toggle('look', on);
  }

  async function onPartitionsWanted(): Promise<void> {
    host.say('Computing the partitions...');
    try { await host.ensurePartitions(); host.say('Partitions ready.'); } catch { /* the outlines stay off */ }
  }

  function build(): void {
    root = el('div', 'xo-view', { role: 'dialog', 'aria-label': 'Overhead view of the issues', 'data-overhead': '' });
    const bar = el('div', 'xo-bar');
    bar.appendChild(el('h2', undefined, undefined, 'Overhead view'));
    const region = el('select', undefined, { 'aria-label': 'Region', 'data-field': 'overhead-region', title: 'The part of the model to show' });
    region.addEventListener('change', () => {
      st.region = region.value;
      st.rect = null;
      if (st.region.startsWith('cell:')) void onPartitionsWanted().then(() => render(true)); else render(true);
    });
    const viewRows: HTMLElement[] = [];
    const chk = (label: string, field: 'filter' | 'grid' | 'units' | 'cells', title: string): HTMLInputElement => {
      const l = el('label', undefined, { title });
      const cb = el('input', undefined, { type: 'checkbox', 'data-field': `overhead-${field}` }) as HTMLInputElement;
      cb.checked = st[field];
      cb.addEventListener('change', () => {
        st[field] = cb.checked;
        if ((field === 'units' || field === 'cells') && cb.checked) void onPartitionsWanted().then(() => render(false)); else render(false);
      });
      l.append(cb, document.createTextNode(label));
      viewRows.push(l);
      return cb;
    };
    const lookL = el('label', undefined, { title: 'How the plan and the 3D pictures of the exports look, after the display modes of the viewer. Current: the mode the viewer is in now.' });
    const lookSel = el('select', undefined, { 'data-field': 'overhead-look', 'aria-label': 'Look of the export' }) as HTMLSelectElement;
    for (const c of LOOK_CHOICES) lookSel.appendChild(el('option', undefined, { value: c }, LOOK_LABELS[c]));
    lookSel.value = st.look;
    lookSel.addEventListener('change', () => { st.look = parseLook(lookSel.value); render(false); });
    lookL.append(document.createTextNode('Look '), lookSel);
    const filter = chk('Apply current filter', 'filter', 'On: the Issues filter, pin rules and hidden legend entries decide which pins show. Off: every issue in the region.');
    const grid = chk('Grid', 'grid', 'Grid axes of the model');
    const units = chk('Units', 'units', 'Outline and name the units of the partitions');
    const cells = chk('Cells', 'cells', 'Outline and name the cells (bays, spaces) of the partitions');
    const areaBtn = el('button', undefined, { type: 'button', 'data-act': 'overhead-area', 'aria-pressed': 'false', title: 'Then drag a rectangle on the plan: only its issues are exported. Shift-drag selects the pins in a box instead.' }, 'Draw export area');
    areaBtn.addEventListener('click', () => { areaMode = !areaMode; areaBtn.setAttribute('aria-pressed', String(areaMode)); ui!.map.classList.toggle('area', areaMode); if (areaMode) popClose(); });
    const clear = el('button', undefined, { type: 'button', 'data-act': 'overhead-clear', title: 'Back to the whole region' }, 'Clear area');
    clear.addEventListener('click', () => setRect(null));
    const reset = el('button', undefined, { type: 'button', 'data-act': 'overhead-fit', title: 'Fit the plan (double-click does too)' }, 'Fit');
    reset.addEventListener('click', () => fit());
    const colsBox = el('details');
    colsBox.appendChild(el('summary', undefined, undefined, 'Table columns'));
    const cols = el('div', 'xo-cols', { 'data-overhead-cols': '' });
    colsBox.appendChild(cols);
    const gpsDetails = el('details');
    gpsDetails.appendChild(el('summary', undefined, undefined, 'GPS page (HTML)'));
    const gpsBox = el('div', 'xo-gpsbox', { 'data-overhead-gps': '' });
    const geoNote = el('div', 'xo-fine', { 'data-overhead-geonote': '' });
    const gpsL = el('label', undefined, { title: 'The HTML gets You are here (the device position on the plan, with accuracy, the direction you walk and a trail), a compass rose, Heading up, distance, bearing and a direction funnel to an issue, Next nearest open issue, count bubbles for overlapping pins, a Directions link per issue and a calibration. The position never leaves the page.' });
    const gps = el('input', undefined, { type: 'checkbox', 'data-field': 'overhead-gps' }) as HTMLInputElement;
    gps.addEventListener('change', () => { st.gps = gps.checked; });
    gpsL.append(gps, document.createTextNode('GPS: You are here, compass, walking direction, direction funnel'));
    const nbL = el('label', undefined, { title: 'The radius the Nearby mode of the GPS page starts with (5 to 500 m). The page also has 10, 25, 50 and 100 m chips.' });
    const nbIn = el('input', undefined, { type: 'number', min: String(NEARBY_MIN), max: String(NEARBY_MAX), step: '5', 'data-field': 'overhead-nearby', 'aria-label': 'Nearby radius in metres', style: 'width:5em' }) as HTMLInputElement;
    nbIn.value = String(st.nearby);
    nbIn.addEventListener('change', () => { st.nearby = parseNearby(Number(nbIn.value)) ?? NEARBY_DEFAULT; nbIn.value = String(st.nearby); updateEstimate(); });
    const npIn = el('input', undefined, { type: 'number', min: '1', step: '1', 'data-field': 'overhead-nearpin', 'aria-label': 'Nearby starts near issue number', placeholder: 'none', style: 'width:5em' }) as HTMLInputElement;
    npIn.value = st.nearPin ? String(st.nearPin) : '';
    npIn.addEventListener('change', () => { st.nearPin = parseNearPin(Number(npIn.value)); npIn.value = st.nearPin ? String(st.nearPin) : ''; });
    nbL.append(document.createTextNode('Nearby radius (m) '), nbIn);
    const npL = el('label', undefined, { title: 'The issue number the Nearby mode of the GPS page starts anchored on (empty: no anchor, the page waits for You are here or a selected issue).' });
    npL.append(document.createTextNode('Nearby starts near issue # '), npIn);
    gpsBox.append(gpsL, nbL, npL, geoNote);
    gpsDetails.appendChild(gpsBox);
    gpsDetails.addEventListener('toggle', () => refreshGps());
    const expDetails = el('details');
    expDetails.appendChild(el('summary', undefined, undefined, 'HTML options'));
    const expBox = el('div', 'xo-gpsbox', { 'data-overhead-export': '' });
    const canShots = !!host.shots;
    const areaL = el('label', undefined, { title: 'One 3D render of the region beside the plan, with the pins numbered and coloured as on the plan' });
    const area = el('input', undefined, { type: 'checkbox', 'data-field': 'overhead-area' }) as HTMLInputElement;
    area.checked = st.area && canShots;
    area.disabled = !canShots;
    area.addEventListener('change', () => { st.area = area.checked; updateEstimate(); });
    areaL.append(area, document.createTextNode('3D picture of the area'));
    const camL = el('label', undefined, { title: 'The camera of the area picture' });
    const areaCam = el('select', undefined, { 'data-field': 'overhead-areacam', 'aria-label': 'Camera of the area picture' }) as HTMLSelectElement;
    areaCam.append(el('option', undefined, { value: 'frame' }, '3/4 view framed on the region'), el('option', undefined, { value: 'current' }, 'The current view'));
    areaCam.value = st.areaCam;
    areaCam.disabled = !canShots;
    areaCam.addEventListener('change', () => { st.areaCam = areaCam.value as 'frame' | 'current'; });
    camL.append(document.createTextNode('Camera '), areaCam);
    const shotsL = el('label', undefined, { title: 'A 3D picture of each issue, from its viewpoint or framed on its element, shown in the page when the pin is selected' });
    const shots = el('input', undefined, { type: 'checkbox', 'data-field': 'overhead-shots' }) as HTMLInputElement;
    shots.checked = st.shots && canShots;
    shots.disabled = !canShots;
    shots.addEventListener('change', () => { st.shots = shots.checked; updateEstimate(); });
    shotsL.append(shots, document.createTextNode('Also a 3D shot per issue'));
    const estimate = el('div', 'xo-fine', { 'data-overhead-estimate': '', 'aria-live': 'polite' });
    expBox.append(areaL, camL, shotsL, estimate, el('div', 'xo-fine', undefined, canShots ? 'The pictures show the model in the look chosen above (Current: the display mode you have; the viewer goes back to your mode, settings, selection and camera afterwards), with pin numbers only: no property values, no names. The command line has no renderer and writes the page without them.' : 'There is no 3D renderer here (the command line), so the page is written without pictures.'));
    expDetails.appendChild(expBox);
    expDetails.addEventListener('toggle', () => updateEstimate());
    const svgBtn = el('button', 'xo-pri', { type: 'button', 'data-act': 'overhead-svg', title: 'A standalone SVG with the title block and legend' }, 'Export SVG');
    const whereIn = el('input', undefined, { type: 'text', 'data-field': 'overhead-where', 'aria-label': 'Only the issues where', placeholder: "Only issues where... Priority = 'High'", title: "A query on the issues columns: Type = 'RFI', Status = 'Open' AND Priority = 'High', Level = 'Deck'. Empty: all issues of the region." }) as HTMLInputElement;
    whereIn.addEventListener('keydown', (e) => e.stopPropagation());
    const splitSel = el('select', undefined, { 'data-field': 'overhead-splitby', 'aria-label': 'Split the export by', title: 'One file per level, unit, type, priority or status, with an index page (one zip)' }) as HTMLSelectElement;
    for (const v of ['', 'level', 'unit', 'type', 'priority', 'status', 'task']) splitSel.appendChild(el('option', undefined, { value: v }, v === 'task' ? 'task (one sheet each)' : v ? v : 'one file'));
    const splitL = el('label', undefined, { title: 'One file per value, with an index page: the files come as one zip' });
    splitL.append(document.createTextNode('Split by '), splitSel);
    // the starting layout of the HTML page: the panes and the properties panel (the viewer of the page can change both)
    const layOpts = <T extends string>(field: string, label: string, title: string, list: ReadonlyArray<[T, string]>, now: T, set: (v: T) => void): HTMLElement => {
      const sel = el('select', undefined, { 'data-field': field, 'aria-label': label }) as HTMLSelectElement;
      for (const [v, t] of list) sel.appendChild(el('option', undefined, { value: v }, t));
      sel.value = now;
      sel.addEventListener('change', () => { set(sel.value as T); updateEstimate(); });
      const l = el('label', undefined, { title });
      l.append(document.createTextNode(`${label} `), sel);
      return l;
    };
    const panesL = layOpts<Panes>('overhead-panes', 'HTML page starts with', 'Which panes the exported page shows first. Whoever opens the page can show, hide and resize them from its layout bar.', [['both', '2D plan and 3D picture'], ['plan', '2D plan only'], ['3d', '3D picture only']], st.panes, (v) => { st.panes = v; });
    const panelL = layOpts<PanelMode>('overhead-panel', 'Properties panel', 'The panel on the right of the page with the selected issue\'s details. Closed: an edge tab that opens when an issue is selected. None: no panel and none of its data in the file.', [['closed', 'closed (edge tab)'], ['open', 'open'], ['none', 'none']], st.panel, (v) => { st.panel = v; });
    // the photos of the issues in the panel's Picture group: off by default, nothing of a photo is read or embedded then
    const photosChk = el('input', undefined, { type: 'checkbox', 'data-field': 'overhead-photos' }) as HTMLInputElement;
    photosChk.checked = st.photos;
    photosChk.addEventListener('change', () => { st.photos = photosChk.checked; updateEstimate(); });
    const photosL = el('label', undefined, { title: 'Embed the photos of the issues in the exported page: flattened with their marks, captioned, 1024 px. A tap on a thumbnail in the panel opens a larger one. Off: no picture of a photo is in the file.' });
    photosL.append(photosChk, document.createTextNode(" Include the issues' photos"));
    // field progress capture for 4D: the activities of the 4D tab's plan near each pin; the marks stay in the page and leave as a .progress.json
    const progChk = el('input', undefined, { type: 'checkbox', 'data-field': 'overhead-progress' }) as HTMLInputElement;
    progChk.checked = st.progress;
    progChk.addEventListener('change', () => { st.progress = progChk.checked; updateEstimate(); });
    const progL = el('label', undefined, { title: 'Let people on site mark the work near a pin Started, Installed or N % in the exported page. Needs the plan of the 4D tab (open a schedule, link it, press Play). The marks stay in the page; a button saves them as a .progress.json that the 4D tab reads. Off: nothing of the schedule goes into the page.' });
    progL.append(progChk, document.createTextNode(' Field progress for 4D (mark work near a pin)'));
    // status sync back: Done, Not done, Constrained, Question in the properties panel; the marks leave as an updates file
    const updChk = el('input', undefined, { type: 'checkbox', 'data-field': 'overhead-updates' }) as HTMLInputElement;
    updChk.checked = st.updates;
    updChk.addEventListener('change', () => { st.updates = updChk.checked; updateEstimate(); });
    const updL = el('label', undefined, { title: 'Let people on site mark an issue Done, Not done, Constrained (with a reason) or Question, with a short note, in the exported page (in the properties panel). The marks stay in the page; a button saves them as an updates file to drop back onto the issues list. No names. Needs the properties panel.' });
    updL.append(updChk, document.createTextNode(' Let crews mark issues done or constrained'));
    const sinceIn = el('input', undefined, { type: 'file', accept: '.json,application/json', 'data-field': 'overhead-since', 'aria-label': 'Compare with an earlier export (issues-state.json)' }) as HTMLInputElement;
    sinceIn.addEventListener('change', () => {
      const f = sinceIn.files?.[0];
      if (!f) { sinceFile = null; return; }
      void f.arrayBuffer().then((b) => { sinceFile = { name: f.name, bytes: new Uint8Array(b) }; host.say(`The pages will mark what is new and changed since ${f.name}.`); }, () => { sinceFile = null; host.say('That file could not be read.'); });
    });
    const sinceL = el('label', undefined, { title: 'Choose the issues-state.json that came with an earlier export (it is in the zip of a split export). The pages then mark the issues that are new and changed since, and list those no longer listed. No file: no marks.' });
    sinceL.append(document.createTextNode('Compare with an earlier export (issues-state.json) '), sinceIn);
    // dispatch: the must-do tasks; the issues near them are shown as "if time" and the rest are left off
    const dispIn = el('input', undefined, { type: 'text', 'data-field': 'overhead-dispatch', 'aria-label': 'Tasks to send someone to', placeholder: "Tasks... Type = 'Fire damper', or 12, 15", title: "Dispatch: the issues someone is sent to do, as a query (Type = 'Fire damper' AND Status = 'Open') or pin numbers (12, 15). The issues near a task are shown smaller as \"if time\"; all others are left off. Split by task gives one sheet per task. Empty: no dispatch." }) as HTMLInputElement;
    dispIn.addEventListener('keydown', (e) => e.stopPropagation());
    const dispR = el('input', undefined, { type: 'number', min: '0', max: '5000', step: '1', value: '15', 'data-field': 'overhead-dispatch-radius', 'aria-label': 'If time within (m)' }) as HTMLInputElement;
    dispR.addEventListener('keydown', (e) => e.stopPropagation());
    const dispAll = el('input', undefined, { type: 'checkbox', 'data-field': 'overhead-dispatch-all' }) as HTMLInputElement;
    const dispL = el('label', undefined, { title: 'How far from a task an issue counts as "if time", in metres in plan; on the level of the task unless any level is ticked' });
    dispL.append(document.createTextNode('If time within '), dispR, document.createTextNode(' m '), dispAll, document.createTextNode(' any level'));
    const dispOrder = el('select', undefined, { 'data-field': 'overhead-dispatch-order', 'aria-label': 'Order of the if-time issues' }) as HTMLSelectElement;
    dispOrder.append(el('option', undefined, { value: 'walk' }, 'walking route'), el('option', undefined, { value: 'distance' }, 'by distance'));
    const dispBudget = el('input', undefined, { type: 'number', min: '1', max: '100000', step: '15', 'data-field': 'overhead-dispatch-budget', 'aria-label': 'Time budget (min)', placeholder: 'none' }) as HTMLInputElement;
    dispBudget.addEventListener('keydown', (e) => e.stopPropagation());
    const orderL = el('label', undefined, { title: 'Walking route: a straight-line order from each task (not a path around walls), with work and walking times. By distance: nearest to a task first, no times.' });
    orderL.append(document.createTextNode('Order: '), dispOrder);
    const budgetL = el('label', undefined, { title: 'Minutes available (for example 240). If-time stops that do not fit are marked beyond budget. Walking route only.' });
    budgetL.append(document.createTextNode('Time budget (min) '), dispBudget);
    dispOrder.addEventListener('change', () => { dispBudget.disabled = dispOrder.value !== 'walk'; });
    // one row, shown once there are tasks, so that the export buttons stay in reach on a phone
    const dispRow = el('div', 'xo-prow', { 'data-overhead-dispatch-walk': '' });
    dispRow.append(orderL, budgetL);
    // the dispatch options show once the Tasks box has something: on a phone the export buttons stay on screen
    dispRow.style.display = 'none';
    dispL.style.display = 'none';
    dispIn.addEventListener('input', () => { const on = dispIn.value.trim() ? '' : 'none'; dispRow.style.display = on; dispL.style.display = on; });
    subsetDispatch = () => {
      const d = dispIn.value.trim();
      if (!d) return {};
      const r = Number(dispR.value);
      const b = Number(dispBudget.value);
      return { dispatch: d, ...(dispR.value.trim() !== '' && Number.isFinite(r) ? { dispatchRadius: r } : {}), dispatchLevels: dispAll.checked ? 'all' : 'same', dispatchOrder: dispOrder.value === 'distance' ? 'distance' : 'walk', ...(dispBudget.value.trim() !== '' && b > 0 ? { timeBudget: b } : {}) };
    };
    subsetWhere = () => whereIn.value.trim();
    subsetSplit = () => splitSel.value;
    svgBtn.addEventListener('click', () => { void api.exportFile('svg', true); });
    const htmlBtn = el('button', 'xo-pri', { type: 'button', 'data-act': 'overhead-html', title: 'One HTML file: the plan and a sortable table of the issues. Works offline.' }, 'Export HTML');
    htmlBtn.addEventListener('click', () => { htmlBtn.disabled = true; void api.exportFile('html', true).finally(() => { htmlBtn.disabled = false; }); });
    const close = el('button', undefined, { type: 'button', 'data-act': 'overhead-close', 'aria-label': 'Close the overhead view' }, 'Close');
    close.addEventListener('click', () => { if (host.link?.active()) host.link.toggle(false); else api.close(); });
    const split = el('button', undefined, { type: 'button', 'data-act': 'overhead-split', 'aria-pressed': 'false', title: 'Put the plan beside the live 3D view: pins in both, selecting one frames it in 3D and centres it here' }, 'Split with 3D');
    split.addEventListener('click', () => host.link?.toggle(!host.link.active()));
    const look = el('button', 'xo-dock-only', { type: 'button', 'data-act': 'overhead-look', 'aria-pressed': 'false', title: 'Then click the plan: the 3D camera goes there at eye height and looks at the selected issue (Alt-click does it at once)' }, 'Look from here');
    look.addEventListener('click', () => { setLook(!lookArmed); if (lookArmed) popClose(); });
    // The gear: everything that is not essential, in two groups, one popover (the pattern of the Group by popover).
    const gearW = el('div', 'xo-gearw');
    const gear = el('button', undefined, { type: 'button', 'data-act': 'overhead-gear', 'aria-haspopup': 'dialog', 'aria-expanded': 'false', 'aria-label': 'Plan options: view and export', title: 'View options and export (filter, grid, units, cells, area, columns, SVG, HTML)' }, '\u2699');
    const pop = el('div', 'xo-pop', { role: 'dialog', 'aria-label': 'Overhead options', 'data-overhead-pop': '' });
    pop.hidden = true;
    pop.append(
      el('h3', undefined, undefined, 'View'),
      ...viewRows,
      lookL,
      (() => { const r = el('div', 'xo-prow'); r.append(areaBtn, clear, look); return r; })(),
      colsBox,
      el('h3', undefined, undefined, 'Export'),
      whereIn,
      dispIn,
      dispL,
      dispRow,
      splitL,
      panesL,
      panelL,
      photosL,
      progL,
      updL,
      sinceL,
      (() => { const r = el('div', 'xo-prow'); r.append(svgBtn, htmlBtn); return r; })(),
      gpsDetails,
      expDetails,
    );
    gearW.append(gear, pop);
    const popOutside = (e: Event): void => {
      const t = e.target as Node | null;
      if (t && (pop.contains(t) || gear.contains(t))) return;
      setPop(false);
    };
    function setPop(on: boolean): void {
      if (on === !pop.hidden) return;
      if (!on && pop.contains(document.activeElement)) gear.focus({ preventScroll: true }); // keep the keyboard inside the view (Escape closes it)
      pop.hidden = !on;
      gear.setAttribute('aria-expanded', String(on));
      if (on) { document.addEventListener('pointerdown', popOutside, true); updateEstimate(); }
      else document.removeEventListener('pointerdown', popOutside, true);
    }
    popClose = () => setPop(false);
    popOpen = () => pop.hidden === false;
    gear.addEventListener('click', () => setPop(pop.hidden));
    bar.append(region, split, reset, el('span', 'xo-sp'), gearW, close);
    const status = el('div', 'xo-status', { 'data-overhead-status': '', 'aria-live': 'polite' });
    const map = el('div', 'xo-map', { 'data-overhead-map': '' });
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg') as SVGSVGElement;
    svg.setAttribute('class', 'xo-svg');
    svg.setAttribute('preserveAspectRatio', 'none');
    const world = document.createElementNS(ns, 'g') as SVGGElement;
    const rectEl = document.createElementNS(ns, 'rect') as SVGRectElement;
    rectEl.setAttribute('fill', 'rgba(36,95,168,.12)');
    rectEl.setAttribute('stroke', '#245fa8');
    rectEl.setAttribute('stroke-width', '1.6');
    rectEl.setAttribute('stroke-dasharray', '6 4');
    rectEl.setAttribute('vector-effect', 'non-scaling-stroke');
    rectEl.setAttribute('pointer-events', 'none');
    rectEl.setAttribute('data-overhead-rect', '');
    const boxEl = document.createElementNS(ns, 'rect') as SVGRectElement;
    boxEl.setAttribute('fill', 'rgba(31,122,224,.14)');
    boxEl.setAttribute('stroke', '#1f7ae0');
    boxEl.setAttribute('stroke-width', '1.6');
    boxEl.setAttribute('vector-effect', 'non-scaling-stroke');
    boxEl.setAttribute('pointer-events', 'none');
    boxEl.setAttribute('data-overhead-box', '');
    const clusters = document.createElementNS(ns, 'g') as SVGGElement;
    clusters.setAttribute('class', 'xo-clusters');
    const cam = document.createElementNS(ns, 'g') as SVGGElement;
    cam.setAttribute('class', 'xo-camg');
    cam.setAttribute('data-overhead-cam', '');
    const walk = document.createElementNS(ns, 'g') as SVGGElement;
    walk.setAttribute('class', 'xo-walk');
    walk.setAttribute('pointer-events', 'none');
    nbG = document.createElementNS(ns, 'g') as SVGGElement;
    nbG.setAttribute('class', 'xo-nbg');
    nbG.setAttribute('pointer-events', 'none');
    svg.append(world, nbG, clusters, walk, cam, rectEl, boxEl);
    const legend = el('div', 'xo-legend', { 'data-overhead-legend': '' });
    const sb = el('div', 'xo-ov sb');
    const nr = el('div', 'xo-ov nr');
    const empty = el('div', 'xo-empty');
    empty.hidden = true;
    const clist = el('div', 'xo-clist', { 'data-overhead-list': '' });
    clist.hidden = true;
    map.append(svg, legend, sb, nr, empty, clist);
    // Nearby: Near this (the shown issue becomes the anchor), the radius chips, same level, the count, and big Prev and Next with "3 of 7" and the distance and direction
    const nbBtn = el('button', undefined, { type: 'button', 'data-act': 'overhead-nearby', 'aria-pressed': 'false', title: 'Nearby: flip through the issues within a radius of the selected issue, nearest first. Left and right arrow keys, [ and ], or a swipe step through them.' }, 'Nearby') as HTMLButtonElement;
    nbBtn.addEventListener('click', () => nbToggle(!nb.on));
    reset.after(nbBtn);
    const nbNum = el('input', 'xo-nbn', { type: 'number', min: '1', step: '1', inputmode: 'numeric', 'data-field': 'overhead-nb-pin', 'aria-label': 'Near issue number', placeholder: 'Near #', title: 'Type an issue number to see what is near it' }) as HTMLInputElement;
    nbNum.addEventListener('keydown', (e) => e.stopPropagation());
    nbNum.addEventListener('change', () => { const n = parseNearPin(Number(nbNum.value)); if (n !== null && nbAnchorTo(n)) { nbNum.value = ''; nbCentreOn(n); } });
    nbBtn.after(nbNum);
    const nbMenu = el('div', 'xo-nbm', { 'data-overhead-nb-menu': '', role: 'menu' });
    nbMenu.hidden = true;
    const nbMenuGo = el('button', undefined, { type: 'button', role: 'menuitem', 'data-act': 'overhead-nb-menu-go' }) as HTMLButtonElement;
    nbMenu.appendChild(nbMenuGo);
    const menuHide = (): void => { nbMenu.hidden = true; };
    nbMenuGo.addEventListener('click', () => { const n = Number(nbMenuGo.dataset['n']); menuHide(); if (nbAnchorTo(n)) nbCentreOn(n); });
    const menuAt = (n: number, x: number, y: number): void => {
      const p = pinOfN(n);
      if (!p) return;
      nbMenuGo.textContent = `Work near #${n} ${p.title}`;
      nbMenuGo.dataset['n'] = String(n);
      nbMenu.hidden = false;
      const r = map.getBoundingClientRect();
      nbMenu.style.left = `${Math.max(4, Math.min(x - r.left, r.width - nbMenu.offsetWidth - 4))}px`;
      nbMenu.style.top = `${Math.max(4, Math.min(y - r.top, r.height - nbMenu.offsetHeight - 4))}px`;
      nbMenuGo.focus();
    };
    let lpT: ReturnType<typeof setTimeout> | null = null;
    const lpStop = (): void => { if (lpT) { clearTimeout(lpT); lpT = null; } };
    map.addEventListener('pointerdown', (e) => {
      lpStop();
      if (!(e.target as Element | null)?.closest?.('.xo-nbm')) menuHide();
      const pin = (e.target as Element | null)?.closest?.('.xo-pin') as SVGGElement | null | undefined;
      if (!pin || e.button) return;
      const n = Number(pin.dataset['n']), x = e.clientX, y = e.clientY;
      lpT = setTimeout(() => { lpT = null; nbLpFired = true; menuAt(n, x, y); }, 550);
    }, true);
    map.addEventListener('pointermove', (e) => { if (lpT && e.buttons && (Math.abs(e.movementX) + Math.abs(e.movementY)) > 4) lpStop(); });
    map.addEventListener('pointerup', lpStop, true);
    map.addEventListener('pointercancel', lpStop, true);
    map.addEventListener('contextmenu', (e) => {
      // the plan holds the pointer (capture), so the event target is the plan itself: look at what is under the pointer
      const pin = (document.elementFromPoint(e.clientX, e.clientY) as Element | null)?.closest?.('.xo-pin') as SVGGElement | null | undefined;
      if (!pin) return;
      e.preventDefault();
      lpStop();
      menuAt(Number(pin.dataset['n']), e.clientX, e.clientY);
    });
    map.appendChild(nbMenu);
    nbMenu.addEventListener('pointerdown', (e) => e.stopPropagation()); // the plan's drag must not capture the pointer: the click would miss the button
    nbMenu.addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.stopPropagation(); menuHide(); } });
    const nbBox = el('div', 'xo-nb', { 'data-overhead-nearby': '', 'aria-label': 'Nearby issues' });
    nbBox.hidden = true;
    const nbThis = el('button', undefined, { type: 'button', 'data-act': 'overhead-nb-this', 'aria-pressed': 'false', title: 'Issues near the issue that is shown now' }, 'Near this') as HTMLButtonElement;
    nbThis.addEventListener('click', () => {
      if (selN === null) return;
      nb.anchor = selN;
      if (!nb.touched) nb.same = nearbySameDefault('this', pinOfN(selN)?.level ?? '');
      nbRefresh(false);
    });
    const nbAn = el('div', 'xo-nba', { 'aria-live': 'polite' });
    const nbChips = nearbyRadii(st.nearby).map((r) => {
      const b = el('button', undefined, { type: 'button', 'data-r': String(r), 'aria-pressed': 'false', 'aria-label': `Radius ${r} metres` }, `${r} m`) as HTMLButtonElement;
      b.addEventListener('click', () => { nb.r = r; nbRefresh(false); });
      return b;
    });
    const nbChipBox = el('div', 'xo-chips', { role: 'group', 'aria-label': 'Radius' });
    nbChipBox.append(...nbChips);
    const nbSame = el('button', undefined, { type: 'button', 'data-act': 'overhead-nb-same', 'aria-pressed': 'false' }, 'Same level') as HTMLButtonElement;
    nbSame.addEventListener('click', () => { nb.same = !nb.same; nb.touched = true; nbRefresh(false); });
    const nbCount = el('div', 'xo-nbc', { 'aria-live': 'polite' });
    const nbPrev = el('button', undefined, { type: 'button', 'data-act': 'overhead-nb-prev', 'aria-label': 'Previous nearby issue', title: 'Previous (left arrow or [)' }, '‹ Prev') as HTMLButtonElement;
    const nbNext = el('button', undefined, { type: 'button', 'data-act': 'overhead-nb-next', 'aria-label': 'Next nearby issue', title: 'Next (right arrow or ])' }, 'Next ›') as HTMLButtonElement;
    nbPrev.addEventListener('click', () => nbGo(-1));
    nbNext.addEventListener('click', () => nbGo(1));
    const nbSel = el('span');
    const nbPos = el('b');
    const nbDirEl = el('span');
    const nbInfo = el('div', 'xo-nbi');
    nbInfo.append(nbSel, nbPos, nbDirEl);
    const nbFlip = el('div', 'xo-flip');
    nbFlip.append(nbPrev, nbInfo, nbNext);
    const nbChip = el('button', 'xo-nbchip', { type: 'button', 'data-act': 'overhead-nb-opts', 'aria-expanded': 'false', title: 'Near what, how far, same level: the options of Nearby' }) as HTMLButtonElement;
    nbChip.addEventListener('click', () => { const o = !nbBox.classList.contains('open'); nbBox.classList.toggle('open', o); nbChip.setAttribute('aria-expanded', String(o)); });
    const nbOpts = el('div', 'xo-nbo', { 'data-overhead-nb-opts': '' });
    nbOpts.append(nbThis, nbAn, nbChipBox, nbSame, nbCount);
    nbFlip.insertBefore(nbChip, nbPrev);
    nbBox.append(nbFlip, nbOpts);
    let sw: { x: number; y: number; t: number } | null = null;
    nbBox.addEventListener('pointerdown', (e) => { sw = e.pointerType && e.pointerType !== 'mouse' ? { x: e.clientX, y: e.clientY, t: Date.now() } : null; });
    nbBox.addEventListener('pointerup', (e) => {
      const g = sw; sw = null;
      if (!g) return;
      const dx = e.clientX - g.x, dy = e.clientY - g.y;
      if (Math.abs(dx) >= 50 && Math.abs(dx) > 1.6 * Math.abs(dy) && Date.now() - g.t < 900) nbGo(dx < 0 ? 1 : -1);
    });
    nbBox.addEventListener('pointercancel', () => { sw = null; });
    nbUi = { chip: nbChip, box: nbBox, btn: nbBtn, this_: nbThis, anchor: nbAn, same: nbSame, count: nbCount, sel: nbSel, pos: nbPos, dir: nbDirEl, prev: nbPrev, next: nbNext, chips: nbChips };
    root.append(bar, status, nbBox, map);
    host.stage.appendChild(root);
    ui = { region, lookSel, filter, grid, units, cells, area: areaBtn, clear, cols, status, map, svg, world, rectEl, boxEl, legend, sb, nr, empty, svgBtn, htmlBtn, gpsBox, gps, geoNote, cam, walk, clusters, clist, split, look, estimate, areaCam, areaChk: area, shotsChk: shots };
    refreshGps();
    wire(map);
    onCaptionPrefs(() => { if (ui && root && !root.hidden && data) render(false); });
    root.addEventListener('keydown', (e) => {
      if (e.key !== 'Escape') return;
      e.stopPropagation();
      if (popOpen()) { popClose(); gearBtn()?.focus(); return; }
      if (lookArmed) { setLook(false); return; }
      if (host.link?.active()) host.link.toggle(false); else api.close();
    });
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => { if (fitted) applyView(); root?.classList.toggle('compact', !!dockRect && (dockRect.w < 620 || dockRect.h < 300)); }) : null;
    ro?.observe(map);
  }

  const api: OverheadView = {
    open(o = {}) {
      const keepRect = o.rect !== undefined;
      Object.assign(st, o);
      if (!keepRect && o.region !== undefined) st.rect = null;
      if (!root) build();
      root!.hidden = false;
      ui!.lookSel.value = st.look;
      ui!.filter.checked = st.filter;
      ui!.grid.checked = st.grid;
      ui!.units.checked = st.units;
      ui!.cells.checked = st.cells;
      const nbIn = root!.querySelector<HTMLInputElement>('[data-field=overhead-nearby]');
      if (nbIn) nbIn.value = String(st.nearby);
      const npIn2 = root!.querySelector<HTMLInputElement>('[data-field=overhead-nearpin]');
      if (npIn2) npIn2.value = st.nearPin ? String(st.nearPin) : '';
      ui!.area.setAttribute('aria-pressed', String(areaMode));
      unsub?.();
      let t: ReturnType<typeof setTimeout> | null = null;
      unsub = host.onChange(() => { if (t) clearTimeout(t); t = setTimeout(() => { if (root && !root.hidden) render(false); }, 60); });
      fitted = false;
      const wants = (st.units || st.cells || st.region.startsWith('cell:'));
      if (wants) void onPartitionsWanted().then(() => render(true)); else render(true);
      requestAnimationFrame(() => { if (data) fit(); });
      (ui!.region as HTMLElement).focus?.();
    },
    close() {
      if (nb.on) nbToggle(false);
      setLook(false);
      popClose();
      if (root) root.hidden = true;
      unsub?.();
      unsub = null;
    },
    get isOpen() { return !!root && !root.hidden; },
    state: st,
    data: () => (api.isOpen ? data : null),
    exportData(o) {
      const src = host.source();
      if (!src) return null;
      try { return buildOverhead(src, { ...optionsOf(st.rect), date: new Date(), payload: true, ...(o?.detail ? { detail: true } : {}) }); } catch { return null; }
    },
    workNear(guid) {
      if (!api.isOpen) { nbPending = guid; api.open(); } else if (!data) { nbPending = guid; } else { const p = data?.pins.find((q) => q.guid === guid); if (!p) return false; if (nbAnchorTo(p.n)) nbCentreOn(p.n); return true; }
      return true;
    },
    setRect,
    async exportFile(format, download = true) {
      const d = api.exportData(format === 'html' ? { detail: st.panel !== 'none' } : undefined);
      if (!d) { host.say('Nothing to export: no model, or the region is empty.'); return null; }
      if (!host.runExport) { host.say('Export is not available here.'); return null; }
      const say2 = (t: string): void => { if (ui) ui.status.textContent = t; };
      const src = host.source();
      const ctx = { captions: captionWords(activeCaptions()), geo: !!d.geo, render: !!host.shots, plan: !!src?.progressPlan?.(), where: subsetWhere(), splitBy: subsetSplit(), since: sinceFile?.name ?? null, ...subsetDispatch() };
      let { params, notes } = exportParamsOf({ ...st, rect: st.rect }, ctx, format);
      for (const n of notes) host.say(n);
      const o = { download, since: sinceFile, progress: say2 };
      let r = await host.runExport(params, o);
      if (!r.ok && params['render']) {
        // the pictures could not be drawn: the page is still worth having without them
        host.say(`3D pictures left out: ${r.message}`);
        const { render: _r, area: _a, shots: _s, shotLimit: _l, areaCamera: _c, ...rest } = params;
        params = rest;
        r = await host.runExport(params, o);
      }
      if (!r.ok) { host.say(r.message); say2(r.message); return null; }
      const f = mainFile(r.files);
      if (!f) { say2(r.message); return null; }
      say2(`Saved ${f.name}. ${r.message}`);
      const v = r.value ?? {};
      const pic = v['rendered'] as { areaBytes: number; shotBytes: number; shots: number } | undefined;
      return { name: f.name, text: f.text, files: r.files, message: r.message, report: pic ?? null, value: v };
    },
    dock(rect) {
      dockRect = rect;
      if (!root) return;
      root.classList.toggle('docked', !!rect);
      root.classList.toggle('compact', !!rect && (rect.w < 620 || rect.h < 300));
      if (rect) {
        root.style.left = `${rect.x}px`;
        root.style.top = `${rect.y}px`;
        root.style.width = `${rect.w}px`;
        root.style.height = `${rect.h}px`;
        root.style.right = 'auto';
        root.style.bottom = 'auto';
      } else {
        for (const k of ['left', 'top', 'width', 'height', 'right', 'bottom'] as const) root.style[k] = '';
      }
      ui?.split.setAttribute('aria-pressed', String(!!rect));
      if (ui) ui.split.textContent = rect ? 'Split on' : 'Split with 3D';
      setLook(false);
      if (fitted) applyView();
    },
    get docked() { return !!dockRect; },
    get selectedN() { return selN; },
    setSelected(guid, centre = false) {
      const n = pinOfGuid(guid);
      selN = n;
      if (ui && data) {
        applyMarks();
        regroup(false);
        nbRefresh(true);
        const p = n === null ? undefined : data.pins.find((q) => q.n === n);
        if (p) {
          ui.status.textContent = `#${p.n} ${p.title}: ${p.type}, ${p.status}${p.priority ? `, ${p.priority}` : ''}${p.place ? `, ${p.place}` : ''}`;
          if (centre) {
            const { w, h } = px();
            const v = centreOn({ cx: vp.cx, cy: vp.cy, s: vp.s }, p.x, p.y, w, h);
            vp.cx = v.cx; vp.cy = v.cy; vp.s = v.s;
            applyView();
          }
        }
      }
    },
    setHover(guid) {
      const n = pinOfGuid(guid);
      if (n === hoverN) return;
      hoverN = n;
      applyMarks();
    },
    setCamera(g) {
      camG = g;
      drawCam();
    },
    setWalk(w) {
      walkM = w;
      if (w?.follow && ui && root && !root.hidden) {
        // keep the walker in view: when it leaves the middle of the plan, put it in the middle (the zoom stays)
        const { w: pw, h: ph } = px();
        if (!inInner(w.x, w.y, { cx: vp.cx, cy: -vp.cy, s: vp.s }, pw, ph, 0.7)) { vp.cx = w.x; vp.cy = -w.y; applyView(); return; }
      }
      drawWalk();
    },
    setCut(c) {
      const levelChanged = (c?.level ?? '') !== (cutM?.level ?? '');
      cutM = c;
      if (ui && data) applyCut(levelChanged);
      else cutKey = c ? `|cut:${c.level}` : '';
    },
    setSim(look) {
      simL = look && look.size ? look : null;
      applySim();
    },
    lookFrom(x, y) {
      host.link?.lookFrom(x, y);
    },
    groups() {
      const g = data ? groupPins(data.pins.map((p) => ({ n: p.n, x: p.x, y: p.y })), 15 * vp.s, selN) : { groups: [], singles: [] };
      return { groups: g.groups.map((x) => x.ns), singles: g.singles, selected: selN, scale: vp.s, centre: [vp.cx, -vp.cy] };
    },
    estimate: estimateNow,
    exportHtml: (download = true) => api.exportFile('html', download),
    setSince(file) { sinceFile = file; },
    get since() { return sinceFile?.name ?? null; },
    pinAt(n) {
      const g = ui?.world.querySelector(`#xo-p${n}`);
      if (!g) return null;
      const r = g.getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    },
  };
  return api;
}
