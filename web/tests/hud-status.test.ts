// The one status line of the 4D film (date, week, %, activities, work not in the model) and the colour legend as a narrow stack on the
// right edge: the text building and its truncation, the legend rows and "+N more", and where both sit in the frame.
import { describe, expect, it } from 'vitest';
import { PerspectiveCamera } from 'three';
import type { HudFrame } from '../src/anim/hud';
import { ScoreHudLayer } from '../src/anim/hud/layer';
import type { HudSource } from '../src/anim/hud/layer';
import { makeProjector } from '../src/anim/hud/project';
import { DEFAULT_HUD } from '../src/anim/hud/settings';
import type { HudSettings } from '../src/anim/hud/settings';
import { fitActivities, layoutStatus, outsideText, statusHead } from '../src/anim/hud/status';
import type { StatusItem } from '../src/anim/hud/status';
import { layoutLegendStack, legendRows } from '../src/anim/hud/legend';
import type { LegendContent, LegendEntry } from '../src/anim/fourd/legend';
import { buildDemoPlan } from '../src/anim/fourd/demoPlan';
import type { DemoModel } from '../src/anim/fourd/demoPlan';
import { fourdViewAt } from '../src/anim/fourd/live';
import type { FourDView } from '../src/anim/fourd/live';
import type { Cue, Score } from '../src/anim/score';
import { SCORE_SCHEMA } from '../src/anim/score';

class Ctx {
  font = '10px sans-serif';
  fillStyle: unknown = '';
  strokeStyle: unknown = '';
  lineWidth = 1;
  globalAlpha = 1;
  textBaseline = '';
  textAlign = '';
  lineJoin = '';
  texts: Array<{ text: string; x: number; y: number }> = [];
  rects: Array<{ x: number; y: number; w: number; h: number; style: unknown }> = [];
  save(): void {}
  restore(): void {}
  scale(): void {}
  clip(): void {}
  rect(): void {}
  measureText(t: string): { width: number } {
    const m = /(\d+(?:\.\d+)?)px/.exec(this.font);
    return { width: t.length * (m ? Number(m[1]) : 10) * 0.55 };
  }
  fillText(t: string, x: number, y: number): void { this.texts.push({ text: t, x, y }); }
  fill(): void {}
  stroke(): void {}
  fillRect(x: number, y: number, w: number, h: number): void { this.rects.push({ x, y, w, h, style: this.fillStyle }); }
  beginPath(): void {}
  closePath(): void {}
  moveTo(): void {}
  lineTo(): void {}
  arcTo(): void {}
  arc(): void {}
  has(text: string | RegExp): boolean { return this.texts.some((t) => (typeof text === 'string' ? t.text === text : text.test(t.text))); }
}
const measure = (t: string): number => t.length * 6;

const item = (name: string, elements = 10): StatusItem => ({ name, colour: '#336699', elements });

describe('the status line text', () => {
  const v = { date: '2027-05-24', week: 21, weekYear: 2027, plannedPct: 76.6, actualPct: 71.2 };

  it('says the date, the week and the planned percent; the actual one when the plan has it', () => {
    expect(statusHead(v, false)).toEqual({ date: '2027-05-24', week: 'Week 21 · 2027', planned: 'Planned 76.6 %', actual: 'Actual 71.2 %' });
    expect(statusHead({ ...v, actualPct: undefined }, false).actual).toBeUndefined();
  });

  it('is shorter on a phone', () => {
    expect(statusHead(v, true)).toEqual({ date: '2027-05-24', week: 'W21', planned: '76.6 %', actual: '71.2 %' });
  });

  it('lists every activity when they fit', () => {
    const f = fitActivities([item('Slab'), item('Walls')], 0, measure, 600);
    expect(f.shown.map((s) => s.name)).toEqual(['Slab', 'Walls']);
    expect(f.more).toBe(0);
    expect(f.moreText).toBe('');
  });

  it('truncates with "+N more" when they do not fit, keeping room for the count', () => {
    const items = ['Concrete walls L3', 'Steel frame L4', 'Roof deck', 'Facade panels'].map((n) => item(n));
    const wide = fitActivities(items, 0, measure, 400);
    const narrow = fitActivities(items, 0, measure, 200);
    expect(narrow.shown.length).toBeLessThan(wide.shown.length);
    expect(narrow.more).toBe(items.length - narrow.shown.length);
    expect(narrow.moreText).toBe(`+${narrow.more} more`);
    expect(narrow.width).toBeLessThanOrEqual(200);
    // the ones the view only counts are in the "+N more" too
    const extra = fitActivities(items, 3, measure, 600);
    expect(extra.shown.length).toBe(4);
    expect(extra.moreText).toBe('+3 more');
  });

  it('cuts the first name with an ellipsis when not even one fits, and says nothing when there is no room at all', () => {
    const f = fitActivities([item('A very long activity name indeed'), item('Other')], 0, measure, 120);
    expect(f.shown.length).toBe(1);
    expect(f.shown[0]!.name.endsWith('…')).toBe(true);
    expect(f.moreText).toBe('+1 more');
    expect(fitActivities([item('Slab')], 0, measure, 5).width).toBe(0);
    expect(fitActivities([], 0, measure, 300)).toMatchObject({ shown: [], more: 0, width: 0 });
  });

  it('shortens the work that is not in the model', () => {
    const n = { names: ['Landscaping and external works', 'Commissioning'], more: 1 };
    expect(outsideText(n, measure, 1000)).toBe('Not in model: Landscaping and external works, Commissioning +1');
    expect(outsideText(n, measure, 200)).toMatch(/^Not in model: /);
    expect(outsideText(n, measure, 200).length * 6).toBeLessThanOrEqual(200 + 6);
    expect(outsideText(null, measure, 1000)).toBe('');
    expect(outsideText({ names: ['A'], more: 0 }, measure, 1000)).toBe('Not in model: A');
  });
});

describe('the status line layout', () => {
  const view: FourDView = {
    planMs: Date.UTC(2027, 4, 24), progress: 0.5, date: '2027-05-24', week: 21, weekYear: 2027, plannedPct: 76.6, actualPct: 71.2,
    activities: [
      { code: 'A1', name: 'Concrete walls L3', colour: '#f59e0b', elements: 42, critical: true },
      { code: 'A2', name: 'Steel frame L4', colour: '#3b82f6', elements: 18, critical: false },
      { code: 'A3', name: 'Roof deck', colour: '#f97316', elements: 12, critical: false },
    ],
    moreActivities: 2, notInModel: { names: ['Landscaping'], more: 0 }, milestone: null, dataDate: null, trades: [], hasCritical: true, curve: [], window: { from: 0, to: 1 }, hasActual: true,
  };

  it('is one slim line on a desktop, two on a phone', () => {
    const desk = layoutStatus(new Ctx() as never, view, { x: 12, w: 1000, compact: false, head: true, activities: true })!;
    const phone = layoutStatus(new Ctx() as never, view, { x: 12, w: 340, compact: true, head: true, activities: true })!;
    expect(desk.lines).toBe(1);
    expect(desk.h).toBeLessThan(30);
    expect(phone.lines).toBe(2);
    expect(phone.h).toBeGreaterThan(desk.h);
  });

  it('holds the date, the activities with their element counts and the not-in-the-model note', () => {
    const l = layoutStatus(new Ctx() as never, view, { x: 12, w: 1700, compact: false, head: true, activities: true })!;
    expect(l.text).toContain('2027-05-24');
    expect(l.text).toContain('Week 21');
    expect(l.text).toContain('Concrete walls L3 (42)');
    expect(l.text).toContain('Not in model: Landscaping');
    expect(l.activities!.more).toBe(2);
    expect(l.text).toContain('+2 more');
  });

  it('truncates the activities to the width it has, and never writes outside it', () => {
    const ctx = new Ctx();
    const l = layoutStatus(ctx as never, view, { x: 12, w: 820, compact: false, head: true, activities: true })!;
    expect(l.activities!.shown.length).toBeLessThan(3);
    expect(l.activities!.more).toBeGreaterThan(2);
    l.paint({ x: 12, y: 600, w: 820, h: l.h });
    // (the not-in-the-model note is right aligned: its x is the right edge)
    const widest = Math.max(...ctx.texts.filter((t) => t.x !== 12 + 820 - 10).map((t) => t.x + t.text.length * 12 * 0.55));
    expect(widest).toBeLessThanOrEqual(12 + 820);
  });

  it('follows the HUD options: the head and the activities can be left out, both off gives no line', () => {
    expect(layoutStatus(new Ctx() as never, view, { x: 0, w: 800, compact: false, head: true, activities: false })!.activities).toBeNull();
    expect(layoutStatus(new Ctx() as never, view, { x: 0, w: 800, compact: false, head: false, activities: true })!.head).toBeNull();
    expect(layoutStatus(new Ctx() as never, view, { x: 0, w: 800, compact: false, head: false, activities: false })).toBeNull();
  });
});

// ---------------------------------------------------------------- legend

const entry = (label: string, kind: LegendEntry['kind'] = 'fill'): LegendEntry => ({ label, colour: '#888888', kind });
const content = (trades: number, states: number, moreTrades = 0): LegendContent => ({
  trades: Array.from({ length: trades }, (_, i) => entry(`Trade ${i + 1}`)),
  moreTrades,
  states: Array.from({ length: states }, (_, i) => entry(`State ${i + 1}`)),
});

describe('the legend rows', () => {
  it('keeps every entry when they fit', () => {
    const r = legendRows(content(4, 3), 12)!;
    expect(r.trades.length + r.states.length).toBe(7);
    expect(r.more).toBe(0);
  });

  it('needs room for at least three rows', () => {
    expect(legendRows(content(4, 3), 2)).toBeNull();
    expect(legendRows(content(4, 3), 3)).not.toBeNull();
  });

  it('collapses the rest into "+N more": the row count stays within the room, the state key is kept first', () => {
    const r = legendRows(content(8, 6), 7)!;
    const rows = r.trades.length + r.states.length + 1; // the "+N more" row
    expect(rows).toBeLessThanOrEqual(7);
    expect(r.more).toBe(14 - (r.trades.length + r.states.length));
    expect(r.trades.length).toBeGreaterThanOrEqual(1);
    expect(r.states.length).toBeGreaterThan(r.trades.length);
  });

  it('counts the trades the plan already cut (moreTrades) into the same row', () => {
    const r = legendRows(content(8, 2, 5), 12)!;
    expect(r.more).toBe(5);
    expect(r.trades.length).toBe(8);
    const small = legendRows(content(8, 2, 5), 6)!;
    expect(small.more).toBe(10 + 5 - (small.trades.length + small.states.length));
  });

  it('lays out as a narrow column at the right edge, under the top', () => {
    const ctx = new Ctx();
    const lay = layoutLegendStack(ctx as never, content(6, 5), { right: 1388, top: 140, bottom: 700, maxW: 150, size: 11 })!;
    expect(lay.rect.x + lay.rect.w).toBe(1388);
    expect(lay.rect.w).toBeLessThanOrEqual(150);
    expect(lay.rect.y).toBe(140);
    expect(lay.rect.y + lay.rect.h).toBeLessThanOrEqual(700);
    expect(lay.rows).toBe(11);
    expect(lay.more).toBe(0);
    lay.paint();
    expect(ctx.has('Trade 1')).toBe(true);
  });

  it('shows "+N more" when the column is short, and drops out when there is not even room for three rows', () => {
    const lay = layoutLegendStack(new Ctx() as never, content(8, 6), { right: 800, top: 100, bottom: 230, maxW: 150, size: 11 })!;
    expect(lay.more).toBeGreaterThan(0);
    expect(lay.entries[lay.entries.length - 1]).toBe(`+${lay.more} more`);
    expect(lay.rect.y + lay.rect.h).toBeLessThanOrEqual(230);
    expect(layoutLegendStack(new Ctx() as never, content(8, 6), { right: 800, top: 100, bottom: 130, maxW: 150, size: 11 })).toBeNull();
  });

  it('cuts a long label to the width of the column', () => {
    const c = content(1, 1);
    c.trades[0]!.label = 'Mechanical, electrical and plumbing installations';
    const lay = layoutLegendStack(new Ctx() as never, c, { right: 500, top: 0, bottom: 400, maxW: 120, size: 11 })!;
    expect(lay.rect.w).toBeLessThanOrEqual(120);
    expect(lay.entries[0]!.endsWith('…')).toBe(true);
  });
});

// ---------------------------------------------------------------- in the HUD layer

const classes = ['IfcSlab', 'IfcWall', 'IfcColumn', 'IfcDuctSegment', 'IfcCovering', 'IfcWindow'];
const model: DemoModel = {
  name: 'T',
  storeys: [{ id: 0, name: 'L1', elevation: 0 }, { id: 1, name: 'L2', elevation: 3 }, { id: 2, name: 'L3', elevation: 6 }],
  elements: Array.from({ length: 120 }, (_, i) => ({ globalId: `e${i}`, ifcClass: classes[i % classes.length]!, storey: i % 3, bounds: [i, 0, 0, i + 1, 1, 1] })),
};
const base = buildDemoPlan(model, { seconds: 20 });
const source: HudSource = { elementIds: () => [], element: () => null, bounds: () => null, card: () => null, camera: () => ({ focus: [0, 0, -20], right: [1, 0, 0], distance: 20 }), northDeg: () => 0 };
const scoreOf = (gantt: 'off' | 'strip' | 'panel', extra: Cue[] = []): Score => ({ schema: SCORE_SCHEMA, duration: 30, cues: [{ at: 2, dur: 20, kind: 'schedule4d', plan: { ...base, style: { ...base.style, gantt } } }, ...extra] });
function draw(sc: Score, t: number, w = 1400, h = 900, st: Partial<HudSettings> = {}): { ctx: Ctx; layer: ScoreHudLayer } {
  const layer = new ScoreHudLayer(source, () => ({ ...DEFAULT_HUD, ...st }));
  layer.setScore(sc);
  const ctx = new Ctx();
  const cam = new PerspectiveCamera(50, w / h, 0.1, 1000);
  cam.updateMatrixWorld();
  const frame: HudFrame = { t, duration: 30, width: w, height: h, pixelRatio: 1, project: makeProjector(cam, w, h), recording: false };
  layer.draw(ctx as never, frame);
  return { ctx, layer };
}
const overlap = (a: { x: number; y: number; w: number; h: number }, b: { x: number; y: number; w: number; h: number }): boolean => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

describe('where the status line and the legend sit', () => {
  it('no date badge and no "Now" badge in the viewport: the top left is empty', () => {
    for (const g of ['off', 'strip', 'panel'] as const) {
      const { layer, ctx } = draw(scoreOf(g), 12);
      const d = layer.last!.fourd!;
      expect(d.panel).toBeNull();
      expect(d.activities).toBeNull();
      expect(ctx.has(/^Now: /)).toBe(false);
      expect(ctx.has(/^Also under way/)).toBe(false);
      expect(ctx.texts.filter((t) => t.y < 300 && t.x < 500).length).toBe(0);
    }
  });

  it('the status line is the lowest band: below the Gantt panel, below the strip, or alone at the bottom edge', () => {
    const t = 12;
    const panel = draw(scoreOf('panel'), t).layer.last!.fourd!;
    expect(panel.status!.placement).toBe('panel');
    expect(panel.gantt).not.toBeNull();
    expect(panel.status!.rect.y).toBeGreaterThanOrEqual(panel.gantt!.rect.y + panel.gantt!.rect.h);
    expect(overlap(panel.status!.rect, panel.gantt!.rect)).toBe(false);
    const strip = draw(scoreOf('strip'), t).layer.last!.fourd!;
    expect(strip.status!.placement).toBe('strip');
    expect(strip.status!.rect.y).toBeGreaterThanOrEqual(strip.strip!.rect.y + strip.strip!.rect.h);
    const alone = draw(scoreOf('off'), t).layer.last!.fourd!;
    expect(alone.status!.placement).toBe('alone');
    expect(alone.gantt).toBeNull();
    expect(alone.strip).toBeNull();
    expect(alone.status!.rect.h).toBeLessThan(30);
    expect(alone.status!.rect.y + alone.status!.rect.h).toBeLessThanOrEqual(900);
    expect(alone.status!.rect.y + alone.status!.rect.h).toBeGreaterThan(850);
  });

  it('the status line says the date and the activity of this moment', () => {
    const { layer, ctx } = draw(scoreOf('panel'), 12);
    const v = fourdViewAt(scoreOf('panel'), 12)!.view;
    const s = layer.last!.fourd!.status!;
    expect(s.date).toBe(v.date);
    expect(s.text).toContain(v.date);
    expect(s.activities.length).toBeGreaterThan(0);
    expect(ctx.has(v.date)).toBe(true);
    expect(ctx.has(new RegExp(`^${v.activities[0]!.name.slice(0, 8)}`))).toBe(true);
  });

  it('the legend is a narrow column at the right edge under the S-curve, clear of the status line, the panel and the curve', () => {
    for (const g of ['off', 'strip', 'panel'] as const) {
      const d = draw(scoreOf(g), 12).layer.last!.fourd!;
      const l = d.legend!.rect;
      expect(l.w).toBeLessThanOrEqual(150);
      expect(l.w).toBeLessThan(220);
      expect(l.x + l.w).toBeGreaterThan(1400 - 80);
      expect(l.y).toBeGreaterThanOrEqual(d.curve!.rect.y + d.curve!.rect.h);
      expect(l.h).toBeGreaterThan(l.w); // taller than wide: a vertical stack
      for (const o of [d.status!.rect, d.gantt?.rect, d.strip?.rect, d.curve!.rect]) if (o) expect(overlap(l, o)).toBe(false);
    }
  });

  it('keeps the legend narrow on a phone, and a bottom caption above the status line', () => {
    const cap: Cue = { at: 2, dur: 20, kind: 'caption', title: 'Level 3 slab', text: 'The third floor goes up.' };
    const sc = scoreOf('panel', [cap]);
    const { layer } = draw(sc, 12, 1400, 900);
    const d = layer.last!;
    expect(d.caption).not.toBeNull();
    expect(overlap(d.caption!.rect, d.fourd!.status!.rect)).toBe(false);
    expect(overlap(d.caption!.rect, d.fourd!.gantt!.rect)).toBe(false);
    const phone = draw(scoreOf('strip'), 12, 390, 700).layer.last!.fourd!;
    if (phone.legend) expect(phone.legend.rect.w).toBeLessThanOrEqual(104);
    expect(phone.status!.lines).toBe(2);
    for (const r of [phone.status!.rect, phone.legend?.rect]) if (r) { expect(r.x).toBeGreaterThanOrEqual(0); expect(r.x + r.w).toBeLessThanOrEqual(390); expect(r.y + r.h).toBeLessThanOrEqual(700); }
  });

  it('the HUD options switch the status line parts off', () => {
    const off = draw(scoreOf('strip'), 12, 1400, 900, { scheduleDate: false, activities: false }).layer.last!.fourd!;
    expect(off.status ?? null).toBeNull();
    const dateOnly = draw(scoreOf('strip'), 12, 1400, 900, { activities: false }).layer.last!.fourd!.status!;
    expect(dateOnly.activities).toEqual([]);
    expect(dateOnly.text).toContain(dateOnly.date);
  });
});
