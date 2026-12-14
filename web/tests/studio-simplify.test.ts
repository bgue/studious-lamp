// The short main path of the studio (docs/design/studio-simplify.md): which rail tools show and when a tool in the More list is promoted,
// the right sidebar's tab overflow, the status text split, the small-selection hint and the setting. The DOM parts are covered by
// bench/smoke-simple-studio.mjs.
import { afterEach, describe, expect, it } from 'vitest';
import type { XrayTool } from '../src/tools/registry';
import { MORE_GROUPS, RAIL_MAIN, litTools, splitRail } from '../src/tools/toolbarModel';
import { PRIMARY_TABS, tabLayout } from '../src/ui/rightSidebar';
import { statusSplit, statusText } from '../src/ui/statusBar';
import type { StatusInput } from '../src/ui/statusBar';
import { SMALL_SHARE, isSmallInView, smallHint, viewShare } from '../src/ui/selectionCoverage';
import { forceShowAllTools, showAllTools } from '../src/ui/studioMode';
import { settingsRegistry } from '../src/settings/registry';

const tool = (id: string, extra: Partial<XrayTool> = {}): XrayTool => ({ id, label: id, title: id, icon: '<svg/>', ...extra });
/** The 17 tools of the default model, in registry order. */
const ALL = ['presets', 'open', 'xray', 'viewModes', 'imaging', 'section', 'measure', 'clearance', 'plan', 'penetrations', 'pointcloud', 'largeModel', 'xr', 'photo', 'cleanup', 'classify', 'concrete'].map((id) => tool(id));
const ids = (l: readonly XrayTool[]): string[] => l.map((t) => t.id);

describe('rail: which tools show', () => {
  it('shows the six main tools in registry order, and the More list holds the other eleven', () => {
    const sp = splitRail(ALL, { showAll: false });
    expect(ids(sp.rail)).toEqual(['open', 'section', 'measure', 'plan', 'penetrations', 'photo']);
    expect(sp.rail.length).toBe(RAIL_MAIN.length);
    expect(sp.promoted).toEqual([]);
    expect(sp.more.map((g) => g.label)).toEqual(['Look', 'Check', 'Data', 'Other']);
    expect(sp.more.map((g) => ids(g.tools))).toEqual([['presets', 'xray', 'viewModes', 'imaging'], ['clearance', 'cleanup', 'classify'], ['pointcloud', 'largeModel', 'concrete'], ['xr']]);
    // every tool is either on the strip or in the list
    expect(new Set([...ids(sp.rail), ...sp.more.flatMap((g) => ids(g.tools))])).toEqual(new Set(ids(ALL)));
  });

  it('ui.showAllTools gives back the whole strip in registry order and no More list', () => {
    const sp = splitRail(ALL, { showAll: true, lit: new Set(['xray']) });
    expect(ids(sp.rail)).toEqual(ids(ALL));
    expect(sp.more).toEqual([]);
  });

  it('a tool that is lit or has its drawer open is promoted onto the strip, in its place; the list still names it', () => {
    const sp = splitRail(ALL, { showAll: false, lit: new Set(['xray', 'clearance']), openId: 'imaging' });
    expect(ids(sp.rail)).toEqual(['open', 'xray', 'imaging', 'section', 'measure', 'clearance', 'plan', 'penetrations', 'photo']);
    expect(sp.promoted.sort()).toEqual(['clearance', 'imaging', 'xray']);
    expect(sp.more[0]!.tools.map((t) => t.id)).toContain('xray');
  });

  it('drops a promoted tool when it goes off and the drawer is closed', () => {
    expect(ids(splitRail(ALL, { showAll: false, lit: new Set(), openId: null }).rail)).not.toContain('xray');
  });

  it('skips tools that are not available (they are not in the list given) and puts an unknown tool in Other', () => {
    const some = [tool('open'), tool('xray'), tool('zz-plugin'), tool('xr')];
    const sp = splitRail(some, { showAll: false });
    expect(ids(sp.rail)).toEqual(['open']);
    expect(ids(sp.more.find((g) => g.label === 'Other')!.tools)).toEqual(['xr', 'zz-plugin']);
    expect(sp.more.map((g) => g.label)).toEqual(['Look', 'Other']);
  });

  it('names every default tool in exactly one group or in the main list', () => {
    const named = [...RAIL_MAIN, ...MORE_GROUPS.flatMap((g) => g.ids)];
    expect(new Set(named).size).toBe(named.length);
    expect(new Set(named)).toEqual(new Set(ids(ALL)));
  });
});

describe('rail: which tools are lit', () => {
  const app = { settings: { xray: true } } as never;
  it('x-ray on is the normal state and stays in the list; x-ray off is lit', () => {
    const xray = tool('xray', { isActive: (a) => (a as { settings: { xray: boolean } }).settings.xray, railState: (a) => !(a as { settings: { xray: boolean } }).settings.xray });
    expect(litTools([xray], app).has('xray')).toBe(false);
    expect(litTools([xray], { settings: { xray: false } } as never).has('xray')).toBe(true);
  });
  it('isActive, an open host tab and a loaded scan count; a throwing probe is off', () => {
    const on = [tool('clearance', { isActive: () => true }), tool('classify', { host: { open() {}, close() {}, isOpen: () => true } }), tool('pointcloud', { railState: () => true })];
    expect([...litTools(on, app)].sort()).toEqual(['classify', 'clearance', 'pointcloud']);
    expect(litTools([tool('imaging', { isActive: () => { throw new Error('x'); } })], app).size).toBe(0);
    expect(litTools([tool('largeModel')], app).size).toBe(0);
  });
});

describe('right sidebar: tab overflow', () => {
  const tabs = ['properties', 'classification', 'parameters', 'script', '4d'];
  it('shows Properties and 4D, and the rest sit behind the tab menu', () => {
    expect(PRIMARY_TABS).toEqual(['properties', '4d']);
    expect(tabLayout(tabs, 'properties', false, false)).toEqual({ visible: ['properties', '4d'], overflow: ['classification', 'parameters', 'script'] });
  });
  it('the overflow tab that was chosen shows until another tab is chosen', () => {
    expect(tabLayout(tabs, 'script', false, false)).toEqual({ visible: ['properties', 'script', '4d'], overflow: ['classification', 'parameters'] });
    expect(tabLayout(tabs, '4d', false, false).overflow).toEqual(['classification', 'parameters', 'script']);
  });
  it('closing the sidebar sends it back to the menu', () => {
    expect(tabLayout(tabs, 'script', true, false).visible).toEqual(['properties', '4d']);
  });
  it('ui.showAllTools shows every tab and no menu', () => {
    expect(tabLayout(tabs, 'properties', false, true)).toEqual({ visible: tabs, overflow: [] });
  });
  it('a tab another feature adds goes behind the menu', () => {
    expect(tabLayout([...tabs, 'revision'], 'properties', false, false).overflow).toContain('revision');
  });
});

describe('status bar: the text split', () => {
  const input: StatusInput = {
    model: 'building', elements: 26, xray: true, tiers: false, buckets: { focus: 1, host: 2, near: 3, far: 4 }, element: null,
    classifyMs: 1, sightlinesMs: 2, rays: 3, frameMs: 16.7, frameCpuMs: 5, frames: 60,
  };
  it('keeps the model and the selection in the bar and puts x-ray, buckets and frame time in the popover', () => {
    const t = statusText(input);
    const s = statusSplit(t, false, true);
    expect(s.bar).toEqual({ xray: '', buckets: '', frame: '' });
    expect(s.popover).toBe('x-ray on · F 1 · H 2 · N 3 · far 4 · 16.7 ms');
    expect(t.model).toBe('building · 26 el');
    expect(t.element).toBe('nothing selected');
  });
  it('shows nothing for x-ray in the bar when it is off, and says so in the popover', () => {
    const s = statusSplit(statusText({ ...input, xray: false }), false, false);
    expect(s.bar.xray).toBe('');
    expect(s.popover.startsWith('x-ray off · ')).toBe(true);
  });
  it('ui.showAllTools gives the old bar back', () => {
    const t = statusText(input);
    expect(statusSplit(t, true, true).bar).toEqual({ xray: 'x-ray on', buckets: 'F 1 · H 2 · N 3 · far 4', frame: '16.7 ms' });
  });
  it('the technical lines stay in the details text', () => {
    expect(statusText(input).details).toContain('focus 1  host 2  near 3  far 4');
  });
});

describe('selection you cannot see', () => {
  it('measures the share of the view that the outline covers, clipped to the view', () => {
    expect(viewShare([[-1, -1], [1, 1]])).toBeCloseTo(1);
    expect(viewShare([[0, 0], [0.2, 0.2]])).toBeCloseTo(0.01);
    expect(viewShare([[0.5, 0.5], [3, 3]])).toBeCloseTo(0.0625, 5); // 0.5 x 0.5 of a view that is 2 x 2
    expect(viewShare([[2, 2], [3, 3]])).toBe(0);
    expect(viewShare([])).toBe(0);
  });
  it('hints below about 1% and not at or above it', () => {
    expect(SMALL_SHARE).toBe(0.01);
    expect(isSmallInView(0.005)).toBe(true);
    expect(isSmallInView(0.01)).toBe(false);
    expect(isSmallInView(0.3)).toBe(false);
  });
  it('names the frame key', () => {
    expect(smallHint('F')).toBe('Selected element is small in this view. Press F to frame it.');
  });
});

describe('ui.showAllTools', () => {
  afterEach(() => forceShowAllTools(null));
  it('is a user setting that defaults to off and has a label for the search bar', () => {
    const d = settingsRegistry.get('ui.showAllTools');
    expect(d).toBeTruthy();
    expect(d!.default).toBe(false);
    expect(d!.scope).toBe('user');
    expect(d!.label).toBe('Show all tools');
  });
  it('can be forced for a test and is off without storage', () => {
    forceShowAllTools(null);
    expect(showAllTools()).toBe(false);
    forceShowAllTools(true);
    expect(showAllTools()).toBe(true);
  });
});
