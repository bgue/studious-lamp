// Overhead export, command-line rendering (`xray run issues.overhead --render`): the contract between the operator and the headless browser that
// owns a renderer, and the pages the PNG files are made from. Pure strings and types, no DOM; tested in tests/overhead-render.test.ts.
//
// The command line has no renderer. With --render the CLI starts Chromium once, opens the viewer, loads the model and, for each output file,
// asks the page for the pictures (the same renderShots of the viewer's HTML export, so the pictures match). The operator then builds the HTML
// with them, and the PNG files:
//   <base>-3d.png        the area picture (3/4 view framed on the region) with the numbered pins burned into the pixels
//   <base>-split.png     plan and 3D side by side, the pins in both, the legend once, a title strip (this file's `buildSplitHtml`, screenshot)
//   <base>-shots/<n>.png the picture of each issue (shots=true), pins burned in

import type { OverheadData } from './overheadModel';
import type { ShotsData } from './overheadShotsPage';
import type { Look } from './overheadLook';
import { LOOK_LABELS, themeOf } from './overheadLook';
import { buildPlanPaneSvg, xml } from './overheadSvg';
import type { Rect } from './overheadFootprints';

/** One extra picture of the area, drawn from the same 3/4 direction at its own size (PNG, pins burned in). */
export interface RenderPicture { key: string; w: number; h: number }

export interface RenderPin { n: number; guid: string; x: number; y: number; colour: string; /** IfcGuid of the element the issue is anchored to. */ element?: string }

/** What the page needs to draw the pictures of one output file. */
export interface RenderJob {
  look: Look;
  regionLabel: string;
  /** The plan rectangle and the IFC z range of what it holds: the 3D picture frames them. */
  bounds: Rect;
  zRange: [number, number] | null;
  /** The pin point height of each pin (IFC metres) by pin number. */
  pinZ: Record<number, number>;
  /** The floor elevation (IFC metres) of the level of each pin that has one, by pin number: where the cutaway pictures cut. */
  pinLevelZ?: Record<number, number>;
  pins: RenderPin[];
  /** Bytes of the HTML without pictures (for the log; nothing is sized by it). */
  base: number;
  /** The HTML's own area picture (WebP): wanted when the file is HTML. */
  area: boolean;
  /** One picture per issue for the HTML (WebP), and as PNG when `shotPng` is set. */
  shots: boolean;
  shotLimit: number;
  shotPng?: { w: number; h: number };
  pictures: RenderPicture[];
  /** The camera of the area picture (viewer only): framed on the region (default) or the view as it is. */
  areaCamera?: 'frame' | 'current';
  /** The look was `current` in the viewer: the pictures are drawn in the display mode it is in, nothing is applied or put back. */
  lookCurrent?: boolean;
}

export interface RenderResult {
  shots: ShotsData;
  /** PNG data URLs with the pins burned in, by `RenderPicture.key`. */
  pictures: Record<string, { src: string; w: number; h: number }>;
  /** PNG data URLs of the per-issue pictures, by pin number. */
  shotPngs: Record<number, string>;
  report: { areaBytes: number; shotBytes: number; shots: number };
}

/** The renderer of `ctx.render`: on the command line a headless browser around the viewer, in the viewer its own renderer (pack and thumbnail only). */
export interface RenderPort {
  /** Draw the pictures of one output file. */
  pack(job: RenderJob, progress?: (text: string) => void, signal?: AbortSignal): Promise<RenderResult>;
  /** Screenshot an HTML page of `width` x `height` CSS pixels at `scale` device pixels per CSS pixel; PNG bytes. The viewer cannot: it throws. */
  screenshot(html: string, o: { width: number; height: number; scale: number }): Promise<Uint8Array>;
  /** A small JPEG data URL of a PNG, `width` pixels wide (the thumbnails of the index). */
  thumbnail(png: Uint8Array, width: number): Promise<string>;
}

export interface RenderSettings { /** The HTML's own overview picture of the region (default true). */ area: boolean; png: boolean; width: number; height: number; scale: 1 | 2; shots: boolean; shotLimit: number }

export const RENDER_DEFAULTS: RenderSettings = { area: true, png: true, width: 1600, height: 1000, scale: 1, shots: false, shotLimit: 60 };
export const RENDER_LIMITS = { minSize: 320, maxSize: 4096, maxShotLimit: 500 } as const;

/** The size of a per-issue PNG (CSS pixels, before the scale). */
export const SHOT_PNG_SIZE = { w: 960, h: 600 } as const;

/** Check and complete the render parameters of a job (the operator's `area`, `png`, `width`, `height`, `scale`, `shots`, `shotLimit`). Throws a message. */
export function renderSettings(p: Partial<Record<keyof RenderSettings, unknown>>): RenderSettings {
  const num = (k: 'width' | 'height' | 'shotLimit', lo: number, hi: number): number => {
    const v = p[k];
    if (v === undefined) return RENDER_DEFAULTS[k];
    if (typeof v !== 'number' || !Number.isInteger(v) || v < lo || v > hi) throw new Error(`${k}: a whole number from ${lo} to ${hi}`);
    return v;
  };
  const bool = (k: 'area' | 'png' | 'shots'): boolean => {
    const v = p[k];
    if (v === undefined) return RENDER_DEFAULTS[k];
    if (typeof v !== 'boolean') throw new Error(`${k}: true or false`);
    return v;
  };
  const sc = p.scale === undefined ? 1 : p.scale;
  if (sc !== 1 && sc !== 2) throw new Error('scale: 1 or 2');
  return { area: bool('area'), png: bool('png'), width: num('width', RENDER_LIMITS.minSize, RENDER_LIMITS.maxSize), height: num('height', RENDER_LIMITS.minSize, RENDER_LIMITS.maxSize), scale: sc, shots: bool('shots'), shotLimit: num('shotLimit', 1, RENDER_LIMITS.maxShotLimit) };
}

/** The names of the pictures that go with an output file: `<base>-3d.png`, `<base>-split.png`, `<base>-shots/<n>.png`. */
export function pngNames(fileName: string): { base: string; three: string; split: string; shotsDir: string; shot: (n: number) => string } {
  const base = fileName.replace(/\.(svg|html)$/i, '');
  return { base, three: `${base}-3d.png`, split: `${base}-split.png`, shotsDir: `${base}-shots`, shot: (n) => `${base}-shots/${n}.png` };
}

/** The geometry of the split picture (CSS pixels): a title strip, two panes side by side, the legend. */
export function splitLayout(w: number, h: number): { pad: number; gap: number; strip: number; legend: number; pane: { w: number; h: number } } {
  const pad = Math.round(Math.min(w, h) * 0.015);
  const gap = pad;
  const strip = Math.round(Math.max(64, h * 0.075));
  const legend = Math.round(Math.max(34, h * 0.04));
  return { pad, gap, strip, legend, pane: { w: Math.floor((w - 2 * pad - gap) / 2), h: h - strip - legend - 2 * pad - gap } };
}

/** What the render job of an output file is. `pinElements`: guid of an issue to the IfcGuid of its element. */
export function renderJobOf(d: OverheadData, o: { settings: RenderSettings; html: boolean; base: number; areaCamera?: 'frame' | 'current'; lookCurrent?: boolean; pinElements: ReadonlyMap<string, string> }): RenderJob {
  const { settings: s } = o;
  const lay = splitLayout(s.width, s.height);
  const pictures: RenderPicture[] = [];
  if (s.png) {
    pictures.push({ key: '3d', w: s.width * s.scale, h: s.height * s.scale });
    pictures.push({ key: 'split', w: lay.pane.w * s.scale, h: lay.pane.h * s.scale });
  }
  return {
    look: d.look ?? 'solid',
    regionLabel: d.regionLabel,
    bounds: d.bounds,
    zRange: d.zRange,
    pinZ: d.pinZ,
    ...(d.pinLevelZ && Object.keys(d.pinLevelZ).length ? { pinLevelZ: d.pinLevelZ } : {}),
    pins: d.pins.map((p) => ({ n: p.n, guid: p.guid, x: p.x, y: p.y, colour: p.colour, ...(o.pinElements.get(p.guid) ? { element: o.pinElements.get(p.guid)! } : {}) })),
    base: o.base,
    area: o.html && s.area,
    shots: s.shots,
    shotLimit: s.shotLimit,
    ...(s.shots && s.png ? { shotPng: { w: SHOT_PNG_SIZE.w * s.scale, h: SHOT_PNG_SIZE.h * s.scale } } : {}),
    pictures,
    ...(o.areaCamera ? { areaCamera: o.areaCamera } : {}),
    ...(o.lookCurrent ? { lookCurrent: true } : {}),
  };
}

const FONT = "system-ui,-apple-system,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif";

/** The line under the title of the split picture: model, region, subset, date, look, count. */
export function splitSubtitle(d: OverheadData): string {
  const look = d.look ?? 'solid';
  return [d.modelName, d.regionLabel, d.subsetText, d.date.toISOString().slice(0, 10), `${LOOK_LABELS[look]} look`, `${d.pins.length} issue${d.pins.length === 1 ? '' : 's'}`].filter(Boolean).join(' · ');
}

/**
 * The page of the split picture: plan beside the 3D picture (already drawn with its pins), a title strip above and the legend once below.
 * `threeSrc` is the data URL of the 3D picture of `splitLayout(w, h).pane` size. Screenshot it at `w` x `h`.
 */
export function buildSplitHtml(d: OverheadData, o: { width: number; height: number; threeSrc: string }): string {
  const th = themeOf(d.look ?? 'solid');
  const lay = splitLayout(o.width, o.height);
  const title = d.title ?? `${d.modelName}: issues, ${d.regionLabel}`;
  const chips = d.legend.map((e) => `<span class="c"><i style="background:${xml(e.colour)}"></i>${xml(e.label)} <b>${e.count}</b></span>`).join('');
  const css = `*{box-sizing:border-box}html,body{margin:0}body{width:${o.width}px;height:${o.height}px;background:${th.bg};font:14px/1.3 ${FONT};color:${th.title};overflow:hidden;padding:${lay.pad}px;display:grid;grid-template-rows:${lay.strip}px ${lay.pane.h}px ${lay.legend}px;row-gap:${lay.gap / 2}px}
h1{margin:0;font-size:${Math.round(lay.strip * 0.34)}px;font-weight:700;color:${th.title};white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sub{margin:3px 0 0;font-size:${Math.round(lay.strip * 0.2)}px;color:${th.meta};white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.panes{display:grid;grid-template-columns:${lay.pane.w}px ${lay.pane.w}px;column-gap:${lay.gap}px}
.panes>div{position:relative;width:${lay.pane.w}px;height:${lay.pane.h}px;overflow:hidden;border:1px solid ${th.frameStroke};border-radius:4px;background:${th.frame}}
.panes svg,.panes img{display:block;width:${lay.pane.w}px;height:${lay.pane.h}px}
.tag{position:absolute;left:8px;top:6px;font:600 ${Math.round(lay.strip * 0.18)}px ${FONT};text-transform:uppercase;letter-spacing:.05em;color:${th.key};text-shadow:0 0 4px ${th.bg}}
.leg{display:flex;flex-wrap:nowrap;gap:6px 18px;align-items:center;overflow:hidden;font-size:${Math.round(lay.legend * 0.4)}px;color:${th.leg}}
.leg .k{font:600 ${Math.round(lay.legend * 0.32)}px ${FONT};text-transform:uppercase;letter-spacing:.05em;color:${th.key}}
.c{white-space:nowrap}.c i{display:inline-block;width:${Math.round(lay.legend * 0.38)}px;height:${Math.round(lay.legend * 0.38)}px;border-radius:50%;border:1px solid ${th.pinStroke};margin-right:6px;vertical-align:-1px}.c b{font-weight:600}`;
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><title>${xml(title)}</title><style>${css}</style></head><body>
<header><h1>${xml(title)}</h1><p class="sub">${xml(splitSubtitle(d))}</p></header>
<section class="panes"><div>${buildPlanPaneSvg(d, lay.pane.w, lay.pane.h)}<span class="tag">Plan</span></div><div><img alt="3D view" src="${o.threeSrc}"><span class="tag">3D</span></div></section>
<footer class="leg"><span class="k">Pins by ${xml(d.legendBy)}</span>${chips || '<span class="c">No pins</span>'}</footer>
</body></html>`;
}

/** The bytes of a PNG data URL. */
export function bytesOfDataUrl(src: string): Uint8Array {
  const i = src.indexOf(',');
  if (i < 0 || !/^data:/.test(src)) throw new Error('not a data URL');
  const bin = atob(src.slice(i + 1));
  const out = new Uint8Array(bin.length);
  for (let k = 0; k < bin.length; k++) out[k] = bin.charCodeAt(k);
  return out;
}
