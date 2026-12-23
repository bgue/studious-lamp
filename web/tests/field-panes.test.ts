import { describe, expect, it } from 'vitest';
import { CARD_W, LIST_W, STAGE_MIN, parsePanes, sideWidth } from '../src/field/panes';
import { navOrder } from '../src/field/nav';
import { roleLine } from '../src/field/reader';
import { SIDEBAR_MAX, SIDEBAR_MIN, clampSidebar } from '../src/ui/sidebarResize';

describe('the panes of the field page', () => {
  it('a column stays between its limits and leaves room for the plan; dragged far under its smallest width it folds', () => {
    expect(sideWidth(300, LIST_W, 1000)).toBe(300);
    expect(sideWidth(LIST_W.min - 20, LIST_W, 1000)).toBe(LIST_W.min);
    expect(sideWidth(40, LIST_W, 1000)).toBeNull();
    expect(sideWidth(5000, CARD_W, 3000)).toBe(CARD_W.max);
    expect(sideWidth(600, CARD_W, 700)).toBe(700 - STAGE_MIN);
    expect(sideWidth(600, CARD_W, 100)).toBe(CARD_W.min);
  });
  it('stored sizes are checked: bad text, other types and out-of-range numbers do no harm', () => {
    expect(parsePanes(null)).toEqual({});
    expect(parsePanes('{nope')).toEqual({});
    expect(parsePanes('[1]')).toEqual({});
    expect(parsePanes('{"lw":"300","cw":99999,"rw":0.5,"lc":1,"cc":true,"ch":-4,"x":1}')).toEqual({ cw: CARD_W.max, rw: 0.5, cc: true, ch: 0.12 });
  });
});

describe('a dispatch page', () => {
  it('Next walks the tasks first and then the order of the work; with a position the tasks still come first', () => {
    const pins = [{ n: 1, lv: 'A', open: true, d: null, task: false, rank: 2 }, { n: 2, lv: 'B', open: true, d: null, task: true, rank: 0 }, { n: 3, lv: 'A', open: true, d: null, task: false, rank: 1 }];
    expect(navOrder(pins)).toEqual([2, 3, 1]);
    expect(navOrder(pins.map((p, i) => ({ ...p, d: [1, 50, 9][i]! })))).toEqual([2, 1, 3]);
  });
  it('the line of the card says Do now or If time with the stop and the walk', () => {
    expect(roleLine('task', { Walk: 'Start' })).toBe('Do now');
    expect(roleLine('opp', { Walk: 'Stop 2 \u00b7 4 m', 'From task': '9 m from #1' })).toBe('If time \u00b7 Stop 2 \u00b7 4 m');
    expect(roleLine('opp', { 'From task': '9 m from #1' })).toBe('If time \u00b7 9 m from #1');
    expect(roleLine(null, {})).toBe('');
    // a page with an order worked out by the planner
    expect(roleLine(null, { Walk: 'Stop 2 \u00b7 4 m' })).toBe('Stop 2 \u00b7 4 m');
    expect(roleLine('task', { Walk: 'Stop 1' })).toBe('Do now \u00b7 Stop 1');
  });
});

describe('the sidebars of the viewer', () => {
  it('a width is kept in range and leaves room for the model; 0 is the own width', () => {
    expect(clampSidebar(0, 1400)).toBe(0);
    expect(clampSidebar(Number.NaN, 1400)).toBe(0);
    expect(clampSidebar(100, 1400)).toBe(SIDEBAR_MIN);
    expect(clampSidebar(5000, 4000)).toBe(SIDEBAR_MAX);
    expect(clampSidebar(700, 1200, 300)).toBe(580);
  });
});
