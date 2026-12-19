import { describe, expect, it } from 'vitest';
import { LAYER_MIN, layerDraws, planPins, svgDraws } from '../src/issues/pinDisplay';
import { pinInk } from '../src/bcf/annotate';
import { PALETTE } from '../src/issues/fieldStyle';

const guids = (n: number): string[] => Array.from({ length: n }, (_v, i) => `g${i}`);

describe('pin display decision', () => {
  it('below the threshold the SVG pins draw, filled with the legend colour', () => {
    const g = guids(5);
    const colours = new Map(g.map((x, i) => [x, PALETTE[i % 3]!]));
    const plan = planPins(g, colours);
    expect(plan.mode).toBe('svg');
    expect(plan.svg.get('g1')).toEqual({ fill: PALETTE[1], faint: false });
  });
  it('at the threshold the points layer draws and no SVG pin does', () => {
    const g = guids(LAYER_MIN);
    const colours = new Map(g.map((x) => [x, '#0072B2']));
    const plan = planPins(g, colours);
    expect(plan.mode).toBe('points');
    expect(plan.svg.size).toBe(0);
    for (const x of g) expect(svgDraws(plan, x, null) && layerDraws(plan, colours, x, null)).toBe(false);
  });
  it('hidden pins (rules, filter, legend) are not drawn by SVG; dim shows them faint grey', () => {
    const g = guids(4);
    const colours = new Map([['g0', '#0072B2'], ['g1', '#E69F00']]);
    expect(planPins(g, colours).svg.has('g2')).toBe(false);
    const dim = planPins(g, colours, { dim: true });
    expect(dim.svg.get('g2')).toEqual({ fill: '#7F7F7F', faint: true });
    expect(dim.svg.get('g0')!.faint).toBe(false);
  });
  it('the open issue is always an SVG pin and never a layer pin', () => {
    const colours = new Map([['g0', '#0072B2']]);
    const svg = planPins(guids(3), colours);
    expect(svgDraws(svg, 'g2', 'g2')).toBe(true);
    expect(svgDraws(svg, 'g2', null)).toBe(false);
    const pts = planPins(guids(LAYER_MIN), new Map(guids(LAYER_MIN).map((x) => [x, '#fff'])));
    expect(svgDraws(pts, 'g5', 'g5')).toBe(false); // the plugin draws the selected pin through pinPaint (null) + selectedTopic
    expect(layerDraws(pts, new Map([['g5', '#ffffff']]), 'g5', 'g5')).toBe(false);
  });
  it('the number is readable on every palette colour', () => {
    const lum = (c: string): number => { const n = parseInt(c.slice(1), 16); const f = (v: number): number => { const s = v / 255; return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(n >> 16 & 255) + 0.7152 * f(n >> 8 & 255) + 0.0722 * f(n & 255); };
    for (const c of [...PALETTE, '#7F7F7F', '#B0B0B0']) {
      const ink = pinInk(c);
      const a = lum(c) + 0.05;
      const b = lum(ink) + 0.05;
      expect(Math.max(a, b) / Math.min(a, b)).toBeGreaterThan(3);
    }
  });
});

import { pickerLists } from '../src/issues/sampleLists';
describe('sample list picker', () => {
  it('offers only the lists of the loaded sample model', () => {
    expect(pickerLists('process-plant').map((l) => l.id)).toEqual(['process-plant-punch', 'process-plant-punch-json']);
    expect(pickerLists('linear-bridge').map((l) => l.id)).toEqual(['bridge-inspection']);
  });
  it('offers all of them, with the model name, for any other model', () => {
    const l = pickerLists('my-file.ifc');
    expect(l.map((x) => x.id)).toEqual(['process-plant-punch', 'process-plant-punch-json', 'fzk-haus-punch', 'fzk-rfi', 'fzk-punch', 'fzk-mixed', 'fzk-workorders', 'bridge-inspection']);
    expect(l[0]!.text).toContain('for process-plant');
  });
});
