// A still of the live view at a size: `still.take` and `still.batch` (src/shots/stillOps.ts) and `export picture(...)` of a film use it.
// The viewer is drawn at the requested pixel size with the renderer's output-size switch (src/anim/record/size.ts), read into a 2D canvas, and
// the renderer goes back to the size of the canvas element, so the screen does not change. The pure parts (size, file names, the matte for
// a transparent background) are tested in tests/shots-still.test.ts.

import { Color } from 'three';
import { getSetting } from '../settings';
import type { ViewerApp } from '../app';
import { withOutputSize } from '../anim/record/size';
import { canvasToPng } from '../anim/record/sinks';
import type { CanvasLike } from '../anim/record/frames';
import { pictureNameFix } from '../anim/record/sidecars';
import type { ShotCaption, ShotOutput } from '../views/model';

export interface StillSpec {
  width: number;
  height: number;
  format: 'png' | 'jpg';
  /** A colour that replaces the background of the view; null keeps it. */
  background: string | null;
  transparent: boolean;
  caption: ShotCaption | null;
}

export interface StillRequest extends ShotOutput {
  /** Draw this caption when `hud` is on (the shot's caption by default). */
  caption?: ShotCaption;
}

/** Most pixels of one side the file accepts, whatever the card can do. */
export const MAX_STILL_SIDE = 16384;

/**
 * The pixel size of a still. A side that is 0 or absent takes the window side times `scale`; when only one side is given the other keeps the
 * aspect of the window. A size over `maxSide` (the card's limit) is scaled down, keeping the aspect.
 */
export function stillSize(o: Pick<ShotOutput, 'width' | 'height' | 'scale'>, window: { width: number; height: number }, maxSide = MAX_STILL_SIDE): { width: number; height: number } {
  const k = o.scale && o.scale > 0 ? o.scale : 1;
  const aspect = window.width / Math.max(1, window.height);
  let w = o.width && o.width > 0 ? o.width : 0;
  let h = o.height && o.height > 0 ? o.height : 0;
  if (w && !h) h = w / aspect;
  else if (h && !w) w = h * aspect;
  else if (!w && !h) {
    w = window.width * k;
    h = window.height * k;
  }
  const f = Math.min(1, maxSide / Math.max(w, h, 1));
  return { width: Math.max(1, Math.round(w * f)), height: Math.max(1, Math.round(h * f)) };
}

/** The spec of a still: the request over the output of the shot over `defaults` (the film.still.* settings; none: the window size). Only the caption of a request with `hud` is drawn. */
export function stillSpec(shot: { output?: ShotOutput; caption?: ShotCaption } | null, req: StillRequest, window: { width: number; height: number }, maxSide = MAX_STILL_SIDE, defaults: ShotOutput = {}): StillSpec {
  // A size given by the request or the shot replaces the default size whole: width 400 alone is 400 wide at the window's aspect, not 400 x 1080.
  const given = { ...(shot?.output ?? {}), ...Object.fromEntries(Object.entries(req).filter(([k, v]) => v !== undefined)) } as ShotOutput;
  const sized = !!(given.width || given.height || given.scale);
  const base: ShotOutput = sized ? { ...defaults, width: undefined, height: undefined, scale: undefined } : defaults;
  const o: ShotOutput = { ...Object.fromEntries(Object.entries(base).filter(([, v]) => v !== undefined)), ...(shot?.output ?? {}), ...Object.fromEntries(Object.entries(req).filter(([k, v]) => v !== undefined && k !== 'caption')) };
  const hud = o.hud === true;
  const cap = req.caption ?? shot?.caption ?? null;
  const size = stillSize(o, window, maxSide);
  return { ...size, format: o.format ?? 'png', background: o.transparent ? null : o.background ?? null, transparent: o.transparent === true && (o.format ?? 'png') === 'png', caption: hud && cap && (cap.title || cap.subtitle) ? cap : null };
}

/** The output options a still starts from: the film.still.* settings (the user's own, else their defaults); `background: scene` keeps the view's. */
export function stillDefaults(app: ViewerApp): ShotOutput {
  const get = (k: string): unknown => { try { const r = getSetting(app, `film.still.${k}`); return r.ok ? r.value : undefined; } catch { return undefined; } };
  const o: ShotOutput = {};
  const num = (k: 'width' | 'height' | 'scale'): void => { const v = get(k); if (typeof v === 'number' && v > 0) o[k] = v; };
  num('width'); num('height'); num('scale');
  const f = get('format'); if (f === 'png' || f === 'jpg') o.format = f;
  const b = get('background'); if (typeof b === 'string' && /^#[0-9a-f]{3,8}$/i.test(b)) o.background = b.toLowerCase();
  const t = get('transparent'); if (typeof t === 'boolean') o.transparent = t;
  const h = get('hud'); if (typeof h === 'boolean') o.hud = h;
  return o;
}
/** `Plant room` -> `Plant room.png`. A name that cannot be a file name is repaired. */
export function stillFileName(name: string, format: 'png' | 'jpg'): string {
  return `${pictureNameFix(name.trim() === '' ? 'still' : name)}.${format === 'jpg' ? 'jpg' : 'png'}`;
}

/** File names for a batch: a name used before gets -2, -3 ... */
export function uniqueStillNames(names: readonly string[], format: 'png' | 'jpg'): string[] {
  const seen = new Map<string, number>();
  return names.map((n) => {
    const base = stillFileName(n, format).replace(/\.(png|jpg)$/, '');
    const k = (seen.get(base.toLowerCase()) ?? 0) + 1;
    seen.set(base.toLowerCase(), k);
    return `${k === 1 ? base : `${base}-${k}`}.${format}`;
  });
}

/**
 * A transparent picture from two draws of the same frame, one over black and one over white (RGBA bytes of equal length). Where the two agree the
 * pixel is opaque; where they differ by the full range it is empty. The colour is un-premultiplied. Returns new bytes.
 */
export function matte(onBlack: Uint8ClampedArray, onWhite: Uint8ClampedArray): Uint8ClampedArray {
  const out = new Uint8ClampedArray(onBlack.length);
  for (let i = 0; i < onBlack.length; i += 4) {
    const dr = onWhite[i]! - onBlack[i]!;
    const dg = onWhite[i + 1]! - onBlack[i + 1]!;
    const db = onWhite[i + 2]! - onBlack[i + 2]!;
    const alpha = Math.min(1, Math.max(0, 1 - (dr + dg + db) / (3 * 255)));
    out[i + 3] = Math.round(alpha * 255);
    if (alpha > 0.002) {
      out[i] = Math.round(onBlack[i]! / alpha);
      out[i + 1] = Math.round(onBlack[i + 1]! / alpha);
      out[i + 2] = Math.round(onBlack[i + 2]! / alpha);
    }
  }
  return out;
}

export interface StillResult {
  bytes: Uint8Array;
  width: number;
  height: number;
  format: 'png' | 'jpg';
  mime: string;
}

function drawCaption(g: CanvasRenderingContext2D, w: number, h: number, c: ShotCaption): void {
  const unit = Math.max(12, Math.round(h / 28));
  const pad = Math.round(unit * 0.9);
  const lines: Array<{ text: string; size: number; weight: string }> = [];
  if (c.title) lines.push({ text: c.title, size: Math.round(unit * 1.5), weight: '600' });
  if (c.subtitle) lines.push({ text: c.subtitle, size: unit, weight: '400' });
  const bandH = lines.reduce((n, l) => n + l.size * 1.35, 0) + pad * 1.4;
  g.save();
  g.fillStyle = 'rgba(15, 20, 28, 0.62)';
  g.fillRect(0, h - bandH, w, bandH);
  g.fillStyle = '#ffffff';
  g.textBaseline = 'alphabetic';
  let y = h - bandH + pad * 0.7;
  for (const l of lines) {
    g.font = `${l.weight} ${l.size}px system-ui, -apple-system, 'Segoe UI', sans-serif`;
    y += l.size;
    g.fillText(l.text, pad, y, w - pad * 2);
    y += l.size * 0.35;
  }
  g.restore();
}

/**
 * Draw one frame at the current output size into `g`, in the same task (the WebGL canvas is only readable right after it is drawn). With `clear`
 * the background of the view is replaced by that colour for the frame, then put back.
 */
function grab(app: ViewerApp, g: CanvasRenderingContext2D, w: number, h: number, clear: string | null): void {
  const r = app.renderer;
  const three = r.renderer;
  const prevBackground = r.scene.background;
  const prevColour = new Color();
  three.getClearColor(prevColour);
  const prevAlpha = three.getClearAlpha();
  try {
    if (clear) {
      r.scene.background = null;
      three.setClearColor(new Color(clear), 1);
    }
    r.markDirty();
    const now = performance.now();
    app.stepFrame(now);
    r.markDirty();
    app.stepFrame(now + 20);
    g.clearRect(0, 0, w, h);
    g.drawImage(app.canvas, 0, 0, w, h);
  } finally {
    r.scene.background = prevBackground;
    three.setClearColor(prevColour, prevAlpha);
    r.markDirty();
  }
}

/**
 * Draw the live view as it is now at the size of `spec` and read it as a file. The camera, cuts and modes are whatever the viewer has: put the
 * shot there first (`views.restore`). The renderer is back at the size of the canvas element when this returns, also when it throws.
 */
export async function renderStill(app: ViewerApp, spec: StillSpec): Promise<StillResult> {
  const size = { width: spec.width, height: spec.height };
  const restoreLoop = app.pauseLoop();
  try {
    return await withOutputSize(app.renderer, size, async () => {
      const c = document.createElement('canvas');
      c.width = size.width;
      c.height = size.height;
      const g = c.getContext('2d', { willReadFrequently: spec.transparent });
      if (!g) throw new Error('No 2D canvas for the still');
      if (spec.transparent) {
        grab(app, g, size.width, size.height, '#000000');
        const black = g.getImageData(0, 0, size.width, size.height);
        grab(app, g, size.width, size.height, '#ffffff');
        const white = g.getImageData(0, 0, size.width, size.height);
        const out = g.createImageData(size.width, size.height);
        out.data.set(matte(black.data, white.data));
        g.clearRect(0, 0, size.width, size.height);
        g.putImageData(out, 0, 0);
      } else {
        grab(app, g, size.width, size.height, spec.background);
        if (spec.format === 'jpg') {
          // a JPEG has no alpha: whatever is not covered is white
          g.globalCompositeOperation = 'destination-over';
          g.fillStyle = '#ffffff';
          g.fillRect(0, 0, size.width, size.height);
          g.globalCompositeOperation = 'source-over';
        }
      }
      if (spec.caption) drawCaption(g, size.width, size.height, spec.caption);
      const bytes = spec.format === 'jpg' ? await canvasToJpeg(c) : await canvasToPng(c as unknown as CanvasLike);
      return { bytes, width: size.width, height: size.height, format: spec.format, mime: spec.format === 'jpg' ? 'image/jpeg' : 'image/png' };
    });
  } finally {
    restoreLoop();
    app.renderer.markDirty();
  }
}

async function canvasToJpeg(c: HTMLCanvasElement): Promise<Uint8Array> {
  const blob: Blob | null = await new Promise((res) => c.toBlob(res, 'image/jpeg', 0.92));
  if (!blob) throw new Error('The still could not be written as JPEG');
  return new Uint8Array(await blob.arrayBuffer());
}
