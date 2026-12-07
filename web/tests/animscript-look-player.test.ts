// The look extension, play side: the cue runner on a fake target, the viewer sink's ghost, saturation and highlight channels on a fake
// viewer (also next to the visibility fades of the host), and the legend on the HUD layer (a pixel test).
import { describe, expect, it } from 'vitest';
import { PerspectiveCamera } from 'three';
import type { ViewerApp } from '../src/app';
import { ViewerLookSink } from '../src/anim/fourd/viewerSink';
import { ghostFactor, lookRunner } from '../src/anim/look/runner';
import type { LookTarget } from '../src/anim/look/runner';
import { composeColour, desaturate, ghostAlpha, HIGHLIGHT_AMOUNT } from '../src/anim/look/mix';
import { legendAt } from '../src/anim/look/legend';
import type { HudFrame } from '../src/anim/hud';
import { ScoreHudLayer } from '../src/anim/hud/layer';
import type { HudSource } from '../src/anim/hud/layer';
import { makeProjector } from '../src/anim/hud/project';
import { DEFAULT_HUD } from '../src/anim/hud/settings';
import type { HudSettings } from '../src/anim/hud/settings';
import type { Cue, Score } from '../src/anim/score';
import { SCORE_SCHEMA } from '../src/anim/score';
import { compileScript } from '../src/anim/script/compiler';
import { fzkModel, modelOptions } from './scriptk-helpers';

type LookCue = Extract<Cue, { kind: 'look' }>;
const look = (c: Partial<LookCue>): LookCue => ({ kind: 'look', at: 0, dur: 1, ease: 'linear', elements: { all: true }, ...c }) as LookCue;

// ---------------------------------------------------------------- the arithmetic

describe('look arithmetic', () => {
  it('desaturate pulls toward the luma grey; level 1 is the colour, 0 is grey', () => {
    expect(desaturate([1, 0, 0], 1)).toEqual([1, 0, 0]);
    const g = desaturate([1, 0, 0], 0);
    expect(g[0]).toBeCloseTo(0.2126);
    expect(g[1]).toBeCloseTo(0.2126);
    expect(g[2]).toBeCloseTo(0.2126);
    expect(desaturate([0.5, 0.5, 0.5], 0)).toEqual([0.5, 0.5, 0.5]);
  });
  it('the tint comes after the desaturation, the highlight after the tint', () => {
    const red: [number, number, number] = [1, 0, 0];
    const own: [number, number, number] = [0.2, 0.6, 0.9];
    const c = composeColour(own, 0, { rgb: red, amount: 1 }, null);
    expect(c).toEqual(red);
    const h = composeColour(own, 0, { rgb: red, amount: 1 }, { rgb: [0, 0, 1], amount: HIGHLIGHT_AMOUNT });
    expect(h[2]).toBeCloseTo(HIGHLIGHT_AMOUNT);
    expect(composeColour(own, 1, null, null)).toEqual(own);
  });
  it('ghost alpha: a product on an absolute alpha, a ceiling on a read-back one', () => {
    expect(ghostAlpha(0.5, 0.2, true)).toBeCloseTo(0.1);
    expect(ghostAlpha(1, 0.15, false)).toBe(0.15);
    expect(ghostAlpha(0.05, 0.15, false)).toBe(0.05);
  });
  it('the factor of a ghost amount', () => {
    expect(ghostFactor(0.85)).toBeCloseTo(0.15);
    expect(ghostFactor(null)).toBe(1);
    expect(ghostFactor(undefined)).toBe(1);
    expect(ghostFactor(2)).toBe(0);
  });
});

// ---------------------------------------------------------------- the runner

class FakeTarget implements LookTarget {
  ghost = new Map<number, number>();
  sat = new Map<number, number>();
  high = new Map<number, { rgb: readonly [number, number, number]; amount: number }>();
  tint = new Map<number, { rgb: readonly [number, number, number]; amount: number }>();
  commits = 0;
  getGhost = (id: number): number => this.ghost.get(id) ?? 1;
  setGhost = (id: number, f: number): void => void (f >= 1 ? this.ghost.delete(id) : this.ghost.set(id, f));
  getSaturation = (id: number): number => this.sat.get(id) ?? 1;
  setSaturation = (id: number, s: number): void => void (s >= 1 ? this.sat.delete(id) : this.sat.set(id, s));
  getHighlight = (id: number) => this.high.get(id) ?? null;
  setHighlight = (id: number, rgb: readonly [number, number, number] | null, amount: number): void => void (rgb === null || amount <= 0.001 ? this.high.delete(id) : this.high.set(id, { rgb, amount }));
  getTint = (id: number) => this.tint.get(id) ?? null;
  setTint = (id: number, rgb: readonly [number, number, number] | null, amount: number): void => void (rgb === null || amount <= 0.001 ? this.tint.delete(id) : this.tint.set(id, { rgb, amount }));
  commit(): void {
    this.commits++;
  }
}
const env = (ids: number[]) => ({ resolve: () => ids });

describe('the look cue runner', () => {
  it('ghost fades the alpha factor from 1 to 1 - amount and lands exactly on it', () => {
    const t = new FakeTarget();
    const r = lookRunner(look({ ghost: 0.6, dur: 2 }), 0, env([1, 2]), t);
    r.update(0);
    expect(t.getGhost(1)).toBe(1);
    r.update(0.5);
    expect(t.getGhost(1)).toBeCloseTo(0.7);
    r.update(1);
    expect(t.getGhost(1)).toBeCloseTo(0.4);
    expect(t.getGhost(2)).toBeCloseTo(0.4);
    expect(t.commits).toBe(3);
  });
  it('a ghost off fades back from where it was', () => {
    const t = new FakeTarget();
    t.setGhost(1, 0.2);
    const r = lookRunner(look({ ghost: null }), 0, env([1]), t);
    r.update(0.5);
    expect(t.getGhost(1)).toBeCloseTo(0.6);
    r.update(1);
    expect(t.ghost.has(1)).toBe(false);
  });
  it('desaturate takes the saturation level to its target; instant when the cue has no duration', () => {
    const t = new FakeTarget();
    lookRunner(look({ saturation: 0.25, dur: 0 }), 0, env([3]), t).update(1);
    expect(t.getSaturation(3)).toBe(0.25);
  });
  it('highlight fades in toward its colour and out again', () => {
    const t = new FakeTarget();
    lookRunner(look({ highlight: '#ff0000', dur: 1 }), 0, env([5]), t).update(0.5);
    expect(t.getHighlight(5)!.amount).toBeCloseTo(HIGHLIGHT_AMOUNT / 2);
    lookRunner(look({ highlight: '#ff0000', dur: 0 }), 0, env([5]), t).update(1);
    expect(t.getHighlight(5)).toMatchObject({ rgb: [1, 0, 0], amount: HIGHLIGHT_AMOUNT });
    lookRunner(look({ highlight: null, dur: 0 }), 0, env([5]), t).update(1);
    expect(t.getHighlight(5)).toBeNull();
  });
  it('clear takes ghost, saturation, highlight and tint away', () => {
    const t = new FakeTarget();
    t.setGhost(1, 0.2);
    t.setSaturation(1, 0);
    t.setHighlight(1, [1, 1, 0], 0.9);
    t.setTint(1, [0, 0, 1], 0.8);
    const r = lookRunner(look({ clear: true, elements: null, dur: 1 }), 0, env([1]), t);
    r.update(0.5);
    expect(t.getGhost(1)).toBeCloseTo(0.6);
    expect(t.getTint(1)!.amount).toBeCloseTo(0.4);
    r.update(1);
    expect([t.ghost.size, t.sat.size, t.high.size, t.tint.size]).toEqual([0, 0, 0, 0]);
  });
  it('a cue that resolves to no element does nothing', () => {
    const t = new FakeTarget();
    lookRunner(look({ ghost: 0.5 }), 0, env([]), t).update(1);
    expect(t.commits).toBe(0);
  });
  it('a compiled script plays through the runner', () => {
    const r = compileScript('ghost class IfcWall by 60 percent fading over 2 seconds', modelOptions(fzkModel()));
    const cue = r.score!.cues[0] as LookCue;
    const t = new FakeTarget();
    lookRunner(cue, 0, env([7]), t).update(1);
    expect(t.getGhost(7)).toBeCloseTo(0.4);
  });
});

// ---------------------------------------------------------------- the sink on a fake viewer

function fakeApp(n: number) {
  const alpha = new Float32Array(n).fill(1);
  const color = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) color.set([0.8, 0.4, 0.2], i * 3);
  const touched = { n: 0 };
  const app = {
    renderer: { state: { alpha, color }, markDirty: () => undefined, setEdgeGlow: () => undefined },
    settings: { overrides: { userHides: new Set<number>(), userPins: new Set<number>() } },
    controller: { refreshOverrides: () => undefined, touch: () => void touched.n++ },
  } as unknown as ViewerApp;
  return { app, alpha, color, touched };
}
const sinkOn = (n = 4) => {
  const f = fakeApp(n);
  const sink = new ViewerLookSink(f.app, { sightlinesDirty: () => undefined, select: () => undefined });
  sink.begin();
  return { ...f, sink };
};

describe('the viewer sink: look channels', () => {
  it('a ghost lowers the alpha every frame, even when something else writes 1 again', () => {
    const { sink, alpha } = sinkOn();
    sink.setGhost(1, 0.15);
    sink.applyFrame();
    expect(alpha[1]).toBeCloseTo(0.15);
    alpha[1] = 1; // the x-ray smoothing writes the alpha of every element each frame
    sink.applyFrame();
    expect(alpha[1]).toBeCloseTo(0.15);
    expect(alpha[0]).toBe(1);
    expect(sink.stats().ghosted).toBe(1);
  });
  it('ghost, then hide with a fade, then show: the element is back at the ghost alpha, not at 1', () => {
    const { sink, alpha } = sinkOn();
    sink.setGhost(2, 0.15);
    sink.applyFrame();
    // hide ... fading: the host fades from the alpha the element has now (the ghost alpha) to nothing
    const base = alpha[2]!;
    for (const f of [0, 0.25, 0.5, 0.75, 1]) {
      alpha[2] = Math.max(0.02, base * (1 - f));
      sink.applyFrame();
      expect(alpha[2]).toBeLessThanOrEqual(0.15 + 1e-6);
    }
    expect(alpha[2]).toBeCloseTo(0.02);
    // show ... fading: the controller tick gives the shown element alpha 1, the host fades it from 0 up to its base 1
    alpha[2] = 1;
    const seen: number[] = [];
    for (const f of [0, 0.25, 0.5, 0.75, 1]) {
      alpha[2] = Math.max(0.02, 1 * f);
      sink.applyFrame();
      seen.push(alpha[2]!);
    }
    expect(seen[seen.length - 1]).toBeCloseTo(0.15);
    expect(Math.max(...seen)).toBeLessThanOrEqual(0.15 + 1e-6);
    // the same without a fade: the alpha was reset to 1 by the controller
    alpha[2] = 1;
    sink.applyFrame();
    expect(alpha[2]).toBeCloseTo(0.15);
  });
  it('a ghost multiplies the alpha of the 4D look, and ends when the factor is 1 again', () => {
    const { sink, alpha } = sinkOn();
    sink.setAlpha(0, 0.5);
    sink.setGhost(0, 0.2);
    sink.applyFrame();
    expect(alpha[0]).toBeCloseTo(0.1);
    sink.setGhost(0, 1);
    sink.applyFrame();
    expect(alpha[0]).toBeCloseTo(0.5);
    sink.setAlpha(0, 1);
    sink.applyFrame();
    expect(alpha[0]).toBe(1);
  });
  it('desaturate moves the colour toward grey and clearing gives it back; the tint goes over the grey', () => {
    const { sink, color } = sinkOn();
    sink.setSaturation(1, 0);
    sink.applyFrame();
    const grey = 0.2126 * 0.8 + 0.7152 * 0.4 + 0.0722 * 0.2;
    expect(color[3]).toBeCloseTo(grey);
    expect(color[4]).toBeCloseTo(grey);
    expect(color[0]).toBeCloseTo(0.8); // another element is not touched
    sink.setTint(1, [1, 0, 0], 1);
    sink.applyFrame();
    expect([color[3], color[4], color[5]]).toEqual([1, 0, 0]);
    sink.setTint(1, null, 0);
    sink.applyFrame();
    expect(color[3]).toBeCloseTo(grey);
    sink.setSaturation(1, 1);
    expect([color[3], color[4], color[5]].map((v) => +(v ?? 0).toFixed(4))).toEqual([0.8, 0.4, 0.2]);
  });
  it('highlight colours above a tint and restores the colour when it ends', () => {
    const { sink, color } = sinkOn();
    sink.setTint(2, [0, 0, 1], 0.8);
    sink.setHighlight(2, [1, 1, 0], HIGHLIGHT_AMOUNT);
    sink.applyFrame();
    expect(color[6]).toBeGreaterThan(0.85);
    expect(color[7]).toBeGreaterThan(0.85);
    expect(sink.stats().highlighted).toBe(1);
    sink.setHighlight(2, null, 0);
    sink.setTint(2, null, 0);
    expect([color[6], color[7], color[8]].map((v) => +(v ?? 0).toFixed(4))).toEqual([0.8, 0.4, 0.2]);
  });
  it('reset puts alpha and colour back for every channel', () => {
    const { sink, alpha, color } = sinkOn();
    sink.setGhost(0, 0.2);
    sink.setSaturation(1, 0);
    sink.setHighlight(2, [1, 0, 0], 0.9);
    sink.applyFrame();
    sink.reset();
    expect(alpha[0]).toBe(1);
    expect([color[3], color[4], color[5]].map((v) => +(v ?? 0).toFixed(4))).toEqual([0.8, 0.4, 0.2]);
    expect([color[6], color[7], color[8]].map((v) => +(v ?? 0).toFixed(4))).toEqual([0.8, 0.4, 0.2]);
    expect(sink.stats()).toMatchObject({ ghosted: 0, desaturated: 0, highlighted: 0 });
  });
  it('a plain tint still works as it did (4D tint cue)', () => {
    const { sink, color } = sinkOn();
    sink.setTint(0, [0, 1, 0], 0.5);
    sink.applyFrame();
    expect(color[1]).toBeCloseTo(0.4 + (1 - 0.4) * 0.5);
    sink.setTint(0, null, 0);
    expect(color[1]).toBeCloseTo(0.4);
  });
});

// ---------------------------------------------------------------- the legend

const score = (cues: Cue[]): Score => ({ schema: SCORE_SCHEMA, duration: 10, cues });
const legendCue = (c: Partial<Extract<Cue, { kind: 'legend' }>>): Cue => ({ kind: 'legend', at: 0, dur: 0, entries: [{ colour: '#e69f00', label: 'IfcMember' }, { colour: '#56b4e9', label: 'IfcWall' }], ...c }) as Cue;

describe('legendAt', () => {
  it('is on from its cue to the next legend cue; off removes it; for N ends it', () => {
    const s = score([legendCue({ at: 1, title: 'Class' }), legendCue({ at: 5, entries: null }), legendCue({ at: 6, dur: 2 })]);
    expect(legendAt(s, 0.5)).toBeNull();
    expect(legendAt(s, 1)).toMatchObject({ title: 'Class', alpha: 1, index: 0 });
    expect(legendAt(s, 4.9)).not.toBeNull();
    expect(legendAt(s, 5.5)).toBeNull();
    expect(legendAt(s, 7)).toMatchObject({ index: 2, alpha: 1 });
    expect(legendAt(s, 6.05)!.alpha).toBeLessThan(1);
    expect(legendAt(s, 8.5)).toBeNull();
  });
});

/** A 2D context that paints into a pixel buffer: rectangles and paths (by their bounding box, which is the whole of a rounded panel but its corners). */
class PixelCtx {
  font = '10px sans-serif';
  fillStyle = '';
  strokeStyle = '';
  lineWidth = 1;
  globalAlpha = 1;
  textBaseline = '';
  lineJoin = '';
  texts: Array<{ text: string; x: number; y: number }> = [];
  readonly px: Float32Array; // r, g, b, a premultiplied-free (source over onto transparent black)
  private path: Array<[number, number]> = [];
  constructor(readonly w: number, readonly h: number) {
    this.px = new Float32Array(w * h * 4);
  }
  save(): void {}
  restore(): void {}
  scale(): void {}
  measureText(text: string): { width: number } {
    const m = /(\d+(?:\.\d+)?)px/.exec(this.font);
    return { width: text.length * (m ? Number(m[1]) : 10) * 0.55 };
  }
  fillText(text: string, x: number, y: number): void {
    this.texts.push({ text, x, y });
  }
  beginPath(): void {
    this.path = [];
  }
  closePath(): void {}
  moveTo(x: number, y: number): void {
    this.path.push([x, y]);
  }
  lineTo(x: number, y: number): void {
    this.path.push([x, y]);
  }
  arcTo(x1: number, y1: number, x2: number, y2: number): void {
    this.path.push([x1, y1], [x2, y2]);
  }
  arc(): void {}
  stroke(): void {}
  fill(): void {
    const xs = this.path.map((p) => p[0]);
    const ys = this.path.map((p) => p[1]);
    this.paint(Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys));
  }
  fillRect(x: number, y: number, w: number, h: number): void {
    this.paint(x, y, x + w, y + h);
  }
  private colour(): [number, number, number, number] {
    const s = String(this.fillStyle);
    let m = /^#([0-9a-f]{6})$/i.exec(s);
    if (m) {
      const n = parseInt(m[1]!, 16);
      return [(n >> 16) & 255, (n >> 8) & 255, n & 255, 1];
    }
    m = /^rgba?\(([^)]*)\)$/.exec(s) as RegExpExecArray | null;
    if (m) {
      const v = m[1]!.split(',').map((x) => Number(x));
      return [v[0]!, v[1]!, v[2]!, v[3] ?? 1];
    }
    return [0, 0, 0, 1];
  }
  private paint(x0: number, y0: number, x1: number, y1: number): void {
    const [r, g, b, a0] = this.colour();
    const a = a0 * this.globalAlpha;
    for (let y = Math.max(0, Math.round(y0)); y < Math.min(this.h, Math.round(y1)); y++) {
      for (let x = Math.max(0, Math.round(x0)); x < Math.min(this.w, Math.round(x1)); x++) {
        const o = (y * this.w + x) * 4;
        const da = this.px[o + 3]!;
        const oa = a + da * (1 - a);
        for (const [k, v] of [r, g, b].entries()) this.px[o + k] = (v * a + this.px[o + k]! * da * (1 - a)) / (oa || 1);
        this.px[o + 3] = oa;
      }
    }
  }
  at(x: number, y: number): [number, number, number, number] {
    const o = (Math.round(y) * this.w + Math.round(x)) * 4;
    return [this.px[o]!, this.px[o + 1]!, this.px[o + 2]!, this.px[o + 3]!];
  }
}

const source = (): HudSource => ({
  elementIds: () => [],
  element: () => null,
  bounds: () => null,
  card: () => null,
  camera: () => ({ focus: [0, 0, -20], right: [1, 0, 0], distance: 20 }),
  northDeg: () => 0,
});
function frame(t: number, w = 800, h = 450): HudFrame {
  const cam = new PerspectiveCamera(50, w / h, 0.1, 1000);
  cam.updateMatrixWorld();
  return { t, duration: 10, width: w, height: h, pixelRatio: 1, project: makeProjector(cam, w, h), recording: true };
}
const hudOn = (s: Score, settings: Partial<HudSettings> = {}): ScoreHudLayer => {
  const l = new ScoreHudLayer(source(), () => ({ ...DEFAULT_HUD, ...settings }));
  l.setScore(s);
  return l;
};

describe('the legend on the HUD layer (pixels of a recorded frame)', () => {
  // the acceptance script: a tint, then a legend from t = 1, off at t = 4
  const compiled = compileScript('tint everything by class\nwait 1\nlegend "Element class"\nwait 3\nlegend off\nwait 2', modelOptions(fzkModel()));
  const s = compiled.score!;

  it('the script gives a legend cue at 1 s and its off at 4 s', () => {
    expect(s.cues.filter((c) => c.kind === 'legend').map((c) => [c.at, (c as { entries: unknown }).entries === null])).toEqual([[1, false], [4, true]]);
  });

  it('a frame at t = 3 s contains the legend panel: its panel colour, a swatch of each entry colour, and the labels', () => {
    const layer = hudOn(s, { progress: false });
    expect(layer.active(3)).toBe(true);
    const ctx = new PixelCtx(800, 450);
    layer.draw(ctx as unknown as CanvasRenderingContext2D, frame(3));
    const d = layer.last!.legend!;
    expect(d).not.toBeNull();
    expect(d.title).toBe('Element class');
    const cue = s.cues.find((c) => c.kind === 'legend' && c.entries) as Extract<Cue, { kind: 'legend' }>;
    expect(d.entries).toEqual(cue.entries!.map((e) => e.label));
    // the panel: dark, mostly opaque, at its rectangle
    const [pr, pg, pb, pa] = ctx.at(d.rect.x + d.rect.w - 3, d.rect.y + d.rect.h / 2);
    expect([Math.round(pr), Math.round(pg), Math.round(pb)]).toEqual([12, 16, 22]);
    expect(pa).toBeCloseTo(0.86, 2);
    // outside the panel: nothing
    expect(ctx.at(d.rect.x + d.rect.w + 20, d.rect.y + 5)[3]).toBe(0);
    // a swatch of every entry in its colour, opaque, left of its label
    for (const e of cue.entries!) {
      const label = ctx.texts.find((x) => x.text === e.label)!;
      expect(label, e.label).toBeDefined();
      const n = parseInt(e.colour.slice(1), 16);
      const [r, g, b, a] = ctx.at(label.x - 6 - 6, label.y + 5);
      expect([Math.round(r), Math.round(g), Math.round(b)], e.label).toEqual([(n >> 16) & 255, (n >> 8) & 255, n & 255]);
      expect(a).toBe(1);
    }
    expect(ctx.texts.map((x) => x.text)).toContain('Element class');
  });

  it('frames before the legend and after `legend off` have none of it', () => {
    const layer = hudOn(s, { progress: false });
    for (const t of [0.5, 4.5, 6]) {
      const ctx = new PixelCtx(800, 450);
      layer.draw(ctx as unknown as CanvasRenderingContext2D, frame(t));
      expect(layer.last!.legend, `t=${t}`).toBeNull();
      expect(ctx.px.every((v) => v === 0), `t=${t}`).toBe(true);
      expect(layer.active(t), `t=${t}`).toBe(false);
    }
  });

  it('keeps clear of a caption, fits a long list in columns, and stays inside the frame on a phone', () => {
    const many = Array.from({ length: 12 }, (_, i) => ({ colour: '#e69f00', label: `Value number ${i + 1}` }));
    const s2 = score([{ kind: 'caption', at: 0, dur: 10, title: 'A caption' } as Cue, legendCue({ entries: many, title: 'Twelve' })]);
    for (const [w, h] of [[800, 450], [360, 640]] as const) {
      const layer = hudOn(s2, { progress: false });
      layer.draw(new PixelCtx(w, h) as unknown as CanvasRenderingContext2D, frame(2, w, h));
      const { rect } = layer.last!.legend!;
      const cap = layer.last!.caption!.rect;
      expect(rect.x).toBeGreaterThanOrEqual(0);
      expect(rect.y).toBeGreaterThanOrEqual(0);
      expect(rect.x + rect.w).toBeLessThanOrEqual(w);
      expect(rect.y + rect.h).toBeLessThanOrEqual(h);
      const overlap = rect.x < cap.x + cap.w && cap.x < rect.x + rect.w && rect.y < cap.y + cap.h && cap.y < rect.y + rect.h;
      expect(overlap, `${w}x${h}`).toBe(false);
    }
  });

  it('fades with `for N`', () => {
    const s2 = score([legendCue({ at: 1, dur: 4 })]);
    const layer = hudOn(s2, { progress: false });
    const c1 = new PixelCtx(800, 450);
    layer.draw(c1 as unknown as CanvasRenderingContext2D, frame(1.1));
    const a = layer.last!.legend!.alpha;
    expect(a).toBeGreaterThan(0);
    expect(a).toBeLessThan(1);
    layer.draw(new PixelCtx(800, 450) as unknown as CanvasRenderingContext2D, frame(3));
    expect(layer.last!.legend!.alpha).toBe(1);
    layer.draw(new PixelCtx(800, 450) as unknown as CanvasRenderingContext2D, frame(5.5));
    expect(layer.last!.legend).toBeNull();
  });
});
