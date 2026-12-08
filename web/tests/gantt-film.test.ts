import { describe, expect, it } from 'vitest';
import { PerspectiveCamera } from 'three';
import type { HudFrame } from '../src/anim/hud';
import { ScoreHudLayer } from '../src/anim/hud/layer';
import type { HudSource } from '../src/anim/hud/layer';
import { makeProjector } from '../src/anim/hud/project';
import { DEFAULT_HUD } from '../src/anim/hud/settings';
import { ganttBodyHeight, ganttPanelHeight, ganttPanelLayout, panelOptions, paintGanttPanel, rowsThatFit } from '../src/anim/hud/ganttPanel';
import { buildDemoPlan } from '../src/anim/fourd/demoPlan';
import type { DemoModel } from '../src/anim/fourd/demoPlan';
import { ganttAt, ganttStart, GANTT_GLIDE_S } from '../src/anim/fourd/ganttState';
import { ganttMode, ganttModeOf } from '../src/anim/fourd/legend';
import { planTimeAt } from '../src/anim/fourd/timeline';
import type { Score } from '../src/anim/score';
import { SCORE_SCHEMA } from '../src/anim/score';
import type { FourDPlan } from '../src/schedule/types';
import { compileScript } from '../src/anim/script/compiler';
import { parseConfig } from '../src/map4d/scheduleConfig';
import { DOCS_PLANS } from './director-helpers';
import { ganttStartCue, parseState, panelHeight, maxPanelHeight, GANTT_MIN_H, GANTT_DEFAULT_H, GANTT_PHONE_H, setGanttState } from '../src/map4d/ganttState';

class Ctx {
  font = '10px sans-serif';
  fillStyle: unknown = '';
  strokeStyle: unknown = '';
  lineWidth = 1;
  globalAlpha = 1;
  textBaseline = '';
  lineJoin = '';
  texts: string[] = [];
  rects: Array<{ x: number; y: number; w: number; h: number; style: unknown }> = [];
  clips = 0;
  save(): void {}
  restore(): void {}
  scale(): void {}
  clip(): void { this.clips++; }
  rect(): void {}
  measureText(t: string): { width: number } { return { width: t.length * 5 }; }
  fillText(t: string): void { this.texts.push(t); }
  fill(): void {}
  stroke(): void {}
  fillRect(x: number, y: number, w: number, h: number): void { this.rects.push({ x, y, w, h, style: this.fillStyle }); }
  beginPath(): void {}
  closePath(): void {}
  moveTo(): void {}
  lineTo(): void {}
  arcTo(): void {}
  arc(): void {}
  setLineDash(): void {}
}

const classes = ['IfcSlab', 'IfcWall', 'IfcColumn', 'IfcDuctSegment', 'IfcCovering', 'IfcWindow'];
const model: DemoModel = {
  name: 'T',
  storeys: [{ id: 0, name: 'L1', elevation: 0 }, { id: 1, name: 'L2', elevation: 3 }, { id: 2, name: 'L3', elevation: 6 }],
  elements: Array.from({ length: 120 }, (_, i) => ({ globalId: `e${i}`, ifcClass: classes[i % classes.length]!, storey: i % 3, bounds: [i, 0, 0, i + 1, 1, 1] })),
};
const base = buildDemoPlan(model, { seconds: 20 });
const withStyle = (s: Partial<FourDPlan['style']>): FourDPlan => ({ ...base, style: { ...base.style, ...s } });
const score = (plan: FourDPlan, extra: Score['cues'] = []): Score => ({ schema: SCORE_SCHEMA, duration: 30, cues: [{ at: 2, dur: 20, kind: 'schedule4d', plan }, ...extra] });
const source: HudSource = { elementIds: () => [], element: () => null, bounds: () => null, card: () => null, camera: () => ({ focus: [0, 0, -20], right: [1, 0, 0], distance: 20 }), northDeg: () => 0 };
function draw(sc: Score, t: number, w = 900, h = 500): { ctx: Ctx; desc: ReturnType<ScoreHudLayer['draw']> extends void ? ScoreHudLayer['last'] : never } {
  const layer = new ScoreHudLayer(source, () => ({ ...DEFAULT_HUD }));
  layer.setScore(sc);
  const ctx = new Ctx();
  const cam = new PerspectiveCamera(50, w / h, 0.1, 1000);
  cam.updateMatrixWorld();
  const frame: HudFrame = { t, duration: sc.duration, width: w, height: h, pixelRatio: 1, project: makeProjector(cam, w, h), recording: true };
  layer.draw(ctx as never, frame);
  return { ctx, desc: layer.last as never };
}

describe('the film style option', () => {
  it('gantt wins; without it the old strip switch decides; the default is the thin strip', () => {
    expect(ganttMode(base)).toBe('strip');
    expect(ganttMode(withStyle({ strip: 'off' }))).toBe('off');
    expect(ganttMode(withStyle({ gantt: 'panel', strip: 'off' }))).toBe('panel');
    expect(ganttMode(withStyle({ gantt: 'off' }))).toBe('off');
    expect(ganttModeOf({ gantt: 'strip', strip: 'off' })).toBe('strip');
  });
  it('the configuration reader accepts off, strip and panel and drops anything else with a problem', () => {
    const ok = parseConfig({ schema: 'xray-4d-config/1', schedule: { location: [], trade: [] }, model: { location: [], trade: [] }, style: { gantt: 'panel' } });
    expect(ok.config?.style.gantt).toBe('panel');
    const bad = parseConfig({ schema: 'xray-4d-config/1', schedule: { location: [], trade: [] }, model: { location: [], trade: [] }, style: { gantt: 'big' } });
    expect(bad.problems.join()).toMatch(/style.gantt is not off, strip or panel/);
    expect(bad.config?.style.gantt).toBeUndefined();
  });
});

describe('what the film shows at a moment', () => {
  const panel = withStyle({ gantt: 'panel' });
  const cue = (at: number, mode: 'expand' | 'collapse' | 'strip' | 'off'): Score['cues'][number] => ({ at, dur: 0, kind: 'gantt', mode });
  it('starts as the plan\'s style says; a recording from a collapsed viewer panel starts folded', () => {
    expect(ganttAt(score(base), 5, base)).toEqual({ mode: 'strip', open: 1 });
    expect(ganttAt(score(panel), 5, panel)).toEqual({ mode: 'panel', open: 1 });
    expect(ganttStart(panel, true)).toEqual({ mode: 'panel', open: 0 });
    expect(ganttAt(score(withStyle({ gantt: 'off' })), 5, withStyle({ gantt: 'off' })).mode).toBe('off');
  });
  it('`gantt collapse` folds the panel over a short glide, `gantt expand` opens it again', () => {
    const sc = score(panel, [cue(10, 'collapse'), cue(20, 'expand')]);
    expect(ganttAt(sc, 9.9, panel).open).toBe(1);
    const mid = ganttAt(sc, 10 + GANTT_GLIDE_S / 2, panel).open;
    expect(mid).toBeGreaterThan(0.05);
    expect(mid).toBeLessThan(0.95);
    expect(ganttAt(sc, 10 + GANTT_GLIDE_S + 0.1, panel).open).toBe(0);
    expect(ganttAt(sc, 20 + GANTT_GLIDE_S + 0.1, panel).open).toBe(1);
  });
  it('`gantt off` hides it and `gantt strip` shows the thin band; expand turns a strip film into a panel film', () => {
    expect(ganttAt(score(panel, [cue(5, 'off')]), 6, panel).mode).toBe('off');
    expect(ganttAt(score(panel, [cue(5, 'strip')]), 6, panel).mode).toBe('strip');
    const g = ganttAt(score(base, [cue(5, 'expand')]), 9, base);
    expect(g).toEqual({ mode: 'panel', open: 1 });
  });
  it('a cue at the very start is instant (the starting state), not a glide', () => {
    expect(ganttAt(score(panel, [cue(0, 'collapse')]), 0, panel).open).toBe(0);
  });
});

describe('the panel geometry', () => {
  const o = panelOptions(false);
  const rect = { x: 20, y: 300, w: 800, h: o.headerH + ganttBodyHeight(7, o) };
  const at = planTimeAt(base, 0.5);
  const g = ganttPanelLayout(base, rect, at, o, 1, 7);
  it('puts the date line a third of the way in, and the rows in start order, inside the axis', () => {
    expect((g.marker.x - g.axis.x) / g.axis.w).toBeCloseTo(0.35, 2);
    expect(g.rows.length).toBeGreaterThan(0);
    expect(g.rows.length).toBeLessThanOrEqual(7);
    for (const r of g.rows) { expect(r.x).toBeGreaterThanOrEqual(g.axis.x - 0.01); expect(r.x + r.w).toBeLessThanOrEqual(g.axis.x + g.axis.w + 1.6); expect(r.y).toBeGreaterThan(g.axis.y); }
    expect(g.rows.some((r) => r.state === 'active')).toBe(true);
  });
  it('the date line moves right-to-left relative to the bars as the film plays: bars start later at later dates', () => {
    const later = ganttPanelLayout(base, rect, planTimeAt(base, 0.8), o, 1, 7);
    expect(later.from).toBeGreaterThan(g.from);
    expect(later.rows.map((r) => r.code)).not.toEqual(g.rows.map((r) => r.code));
  });
  it('rows that fit: nothing in a tiny frame, at most the option otherwise', () => {
    expect(rowsThatFit(30, o)).toBe(0);
    expect(rowsThatFit(1000, o)).toBe(o.maxRows);
    expect(rowsThatFit(o.headerH + o.axisH + 4 + 3 * o.rowH, o)).toBe(3);
    expect(panelOptions(true).labelW).toBe(0);
  });
  it('the height follows the glide: header only at 0, the full panel at 1', () => {
    expect(ganttPanelHeight(7, o, 0)).toBe(o.headerH);
    expect(ganttPanelHeight(7, o, 1)).toBe(o.headerH + ganttBodyHeight(7, o));
    expect(ganttPanelHeight(7, o, 0.5)).toBeGreaterThan(o.headerH);
  });
  it('paints the title, the date, row names and bars; collapsed it paints no rows', () => {
    const c = new Ctx();
    paintGanttPanel(c as never, g, '2027-03-01');
    expect(c.texts).toContain('Schedule');
    expect(c.texts).toContain('2027-03-01');
    expect(c.texts.some((t) => /^L\d-\w+\s{2}/.test(t))).toBe(true);
    const folded = new Ctx();
    paintGanttPanel(folded as never, { ...g, open: 0 }, '2027-03-01');
    expect(folded.texts).toEqual(['Schedule', '2027-03-01']);
  });
});

describe('the HUD layer with the Gantt', () => {
  it('draws the thin strip by default and no panel', () => {
    const { desc } = draw(score(base), 12);
    expect(desc!.fourd!.strip).toBeTruthy();
    expect(desc!.fourd!.gantt).toBeNull();
  });
  it('style panel: a panel with rows around the current activities instead of the strip', () => {
    const p = withStyle({ gantt: 'panel' });
    const { desc, ctx } = draw(score(p), 12);
    expect(desc!.fourd!.strip).toBeNull();
    const g = desc!.fourd!.gantt!;
    expect(g.rows.length).toBeGreaterThan(0);
    expect(g.open).toBe(1);
    expect(g.rect.y + g.rect.h).toBeLessThanOrEqual(500);
    expect(ctx.texts).toContain('Schedule');
    // the date line moves with the film
    const later = draw(score(p), 20).desc!.fourd!.gantt!;
    expect(later.rows).not.toEqual(g.rows);
  });
  it('`gantt collapse` shrinks it to the header, `gantt off` removes it', () => {
    const p = withStyle({ gantt: 'panel' });
    const open = draw(score(p), 12).desc!.fourd!.gantt!;
    const folded = draw(score(p, [{ at: 5, dur: 0, kind: 'gantt', mode: 'collapse' }]), 12).desc!.fourd!.gantt!;
    expect(folded.open).toBe(0);
    expect(folded.rect.h).toBeLessThan(open.rect.h);
    const off = draw(score(p, [{ at: 5, dur: 0, kind: 'gantt', mode: 'off' }]), 12).desc!.fourd!;
    expect(off.gantt).toBeNull();
    expect(off.strip).toBeNull();
  });
  it('a phone-size frame gets the compact panel without names', () => {
    const p = withStyle({ gantt: 'panel' });
    const { desc, ctx } = draw(score(p), 12, 400, 700);
    expect(desc!.fourd!.gantt).toBeTruthy();
    expect(ctx.texts.some((t) => /^L\d-\w+\s{2}/.test(t))).toBe(false);
  });
});

describe('the script statement', () => {
  const run = (src: string): ReturnType<typeof compileScript> => compileScript(src, { plans: DOCS_PLANS });
  it('compiles gantt expand, collapse, strip and off into gantt cues at their moment', () => {
    const r = run('schedule "Tower A" over 20 seconds\nwait 2 seconds\ngantt collapse\nwait 3 seconds\ngantt expand\ngantt strip\ngantt off');
    expect(r.errors.filter((e) => e.severity === 'error')).toEqual([]);
    const cues = r.score!.cues.filter((c) => c.kind === 'gantt') as Array<{ mode: string; at: number }>;
    expect(cues.map((c) => c.mode)).toEqual(['collapse', 'expand', 'strip', 'off']);
    expect(cues[0]!.at).toBeCloseTo(2, 5);
    expect(cues[1]!.at).toBeCloseTo(5, 5);
  });
  it('an unknown word is an error with a hint, and extra words after it too', () => {
    const a = run('gantt fold');
    expect(a.errors.some((e) => e.severity === 'error' && /expand|collapse/.test(e.message + (e.hint ?? '')))).toBe(true);
    const b = run('gantt expand now');
    expect(b.errors.some((e) => e.severity === 'error')).toBe(true);
    expect(run('gantt').errors.some((e) => e.severity === 'error')).toBe(true);
  });
});

describe('the viewer state', () => {
  it('reads a stored state, ignores junk, and keeps the height between the minimum and 70 % of the stage', () => {
    expect(parseState(null)).toEqual({ shown: true, collapsed: false, height: null });
    expect(parseState('{"shown":false,"collapsed":true,"height":300.4}')).toEqual({ shown: false, collapsed: true, height: 300 });
    expect(parseState('nope')).toEqual({ shown: true, collapsed: false, height: null });
    expect(parseState('{"collapsed":"yes","height":"tall"}')).toEqual({ shown: true, collapsed: false, height: null });
    const s = { shown: true, collapsed: false, height: null };
    expect(panelHeight(s, false, 600)).toBe(GANTT_DEFAULT_H);
    expect(panelHeight(s, true, 600)).toBe(GANTT_PHONE_H);
    expect(panelHeight({ ...s, height: 20 }, false, 600)).toBe(GANTT_MIN_H);
    expect(panelHeight({ ...s, height: 9999 }, false, 400)).toBe(400);
    expect(maxPanelHeight(900)).toBeCloseTo(630, 0);
    expect(maxPanelHeight(200)).toBe(GANTT_MIN_H);
  });
  it('the start cue follows the collapsed flag and exists only for the panel style', () => {
    setGanttState({ collapsed: true }, false);
    expect(ganttStartCue(withStyle({ gantt: 'panel' }))).toEqual({ kind: 'gantt', at: 0, dur: 0, mode: 'collapse' });
    setGanttState({ collapsed: false }, false);
    expect(ganttStartCue(withStyle({ gantt: 'panel' }))).toEqual({ kind: 'gantt', at: 0, dur: 0, mode: 'expand' });
    expect(ganttStartCue(base)).toBeNull();
    expect(ganttStartCue(withStyle({ gantt: 'strip' }))).toBeNull();
  });
});
