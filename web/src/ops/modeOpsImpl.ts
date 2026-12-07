// Implementations of the toggles and cycles in `modeOps.ts`. Loaded on the first run. They reach the features through `ctx.services` where a
// service exists, else through the typed readers of `ops/featureApis.ts`. None of them shows a toast of its own: the keys never did.

import { stepStoreyAction } from '../input/navigation';
import { FRONT_TREATMENTS } from '../viewModes/maths';
import { getClearance, getImaging, getViewModes } from './featureApis';
import type { OpImpl, OpOutcome, ViewerOpContext } from './types';

type State = { state?: 'on' | 'off' | 'toggle' };

const failed = (message: string): OpOutcome => ({ ok: false, error: { code: 'poll_refused', message } });
const missing = (what: string): OpOutcome => failed(`${what} is not available.`);
const quiet = (facts: Record<string, number | boolean | string>): OpOutcome => ({ ok: true, value: facts, facts });
/** What a toggle should become. */
const want = (state: State['state'], now: boolean): boolean => (state === 'on' ? true : state === 'off' ? false : !now);
const viewer = (ctx: unknown): ViewerOpContext => ctx as ViewerOpContext;

export const xrayToggle: OpImpl<State> = {
  execute(ctx, p) {
    const app = viewer(ctx).viewer.app;
    const on = want(p.state, app.settings.xray);
    app.setXray(on);
    return quiet({ on });
  },
};

export const sectionToggleBox: OpImpl<State> = {
  execute(ctx, p) {
    const s = ctx.services.get('section');
    if (!s) return missing('The section tool');
    const on = want(p.state, s.config.box.enabled);
    s.setBox(on);
    return quiet({ on: s.config.box.enabled });
  },
};

export const sectionTogglePlane: OpImpl<State> = {
  execute(ctx, p) {
    const s = ctx.services.get('section');
    if (!s) return missing('The section tool');
    s.set({ plane: { enabled: want(p.state, s.config.plane.enabled) } });
    return quiet({ on: s.config.plane.enabled });
  },
};

export const clearanceToggle: OpImpl<State> = {
  execute(_ctx, p) {
    const c = getClearance();
    if (!c) return missing('The clearance tool');
    c.setEnabled(want(p.state, c.enabled));
    return quiet({ on: c.enabled });
  },
};

export const modeBehind: OpImpl<State> = {
  execute(_ctx, p) {
    const vm = getViewModes();
    if (!vm) return missing('The view modes');
    vm.setBehind({ enabled: want(p.state, vm.config.behind.enabled) });
    return quiet({ on: vm.config.behind.enabled });
  },
};

export const modeBehindCycle: OpImpl<{ treatment?: (typeof FRONT_TREATMENTS)[number] }> = {
  execute(_ctx, p) {
    const vm = getViewModes();
    if (!vm) return missing('The view modes');
    const i = FRONT_TREATMENTS.indexOf(vm.config.behind.frontTreatment);
    vm.setBehind({ frontTreatment: p.treatment ?? FRONT_TREATMENTS[(i + 1) % FRONT_TREATMENTS.length]! });
    return quiet({ treatment: vm.config.behind.frontTreatment });
  },
};

export const modePeel: OpImpl<State> = {
  execute(_ctx, p) {
    const vm = getViewModes();
    if (!vm) return missing('The view modes');
    vm.setPeel({ enabled: want(p.state, vm.config.peel.enabled) });
    return quiet({ on: vm.config.peel.enabled });
  },
};

const scaled = (k: number): OpImpl<{ factor?: number }> => ({
  execute(_ctx, p) {
    const vm = getViewModes();
    if (!vm) return missing('The view modes');
    vm.setPeel({ radius: Math.min(10, Math.max(0.02, vm.config.peel.radius * (p.factor ?? k))) });
    return quiet({ radius: Math.round(vm.config.peel.radius * 1000) / 1000 });
  },
});
export const modePeelGrow = scaled(1.25);
export const modePeelShrink = scaled(0.8);

export const imagingCycle: OpImpl<{ style?: 'standard' | 'radiograph' | 'mri' }> = {
  execute(_ctx, p) {
    const im = getImaging();
    if (!im) return missing('Imaging');
    const style = p.style ? im.setStyle(p.style) : im.cycle();
    return quiet({ style });
  },
};

const storey = (dir: 1 | -1): OpImpl => ({
  execute(ctx) {
    stepStoreyAction(viewer(ctx).viewer.app, dir);
    return quiet({ direction: dir > 0 ? 'up' : 'down' });
  },
});
export const navStoreyUp = storey(1);
export const navStoreyDown = storey(-1);
