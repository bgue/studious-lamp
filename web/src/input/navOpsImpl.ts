// Implementations of the camera step operators in `navOps.ts`. Loaded on the first run. A key press runs the same code as before; the
// camera moves show nothing of their own (quiet), the history and selection steps toast as they did.

import type { OpContext, OpImpl, OpOutcome, ViewerOpContext } from '../ops/types';
import { cycleSelection, frameSelectionOrAll, stepHistory, zoomStep } from './navigation';
import { cycleRegion } from './regions';

const quiet = (facts: Record<string, number | boolean | string> = {}): OpOutcome => ({ ok: true, value: facts, facts });
const app = (ctx: OpContext) => (ctx as ViewerOpContext).viewer.app;

const zoom = (dir: 1 | -1): OpImpl<{ steps?: number }> => ({
  execute(ctx, p) {
    const n = Math.max(1, Math.min(20, Math.floor(p.steps ?? 1)));
    for (let i = 0; i < n; i++) zoomStep(app(ctx), dir);
    return quiet({ steps: n });
  },
});
export const navZoomIn = zoom(1);
export const navZoomOut = zoom(-1);

const history = (dir: 1 | -1): OpImpl => ({ execute: (ctx) => quiet({ moved: stepHistory(app(ctx), dir) }) });
export const navHistoryBack = history(-1);
export const navHistoryForward = history(1);

const cycle = (dir: 1 | -1): OpImpl => ({
  execute(ctx) {
    cycleSelection(app(ctx), dir);
    return quiet();
  },
});
export const navNextSelected = cycle(1);
export const navPrevSelected = cycle(-1);

export const viewFrame: OpImpl = { execute: (ctx) => quiet({ framed: frameSelectionOrAll(app(ctx)) }) };

const focus = (dir: 1 | -1): OpImpl => ({ execute: (ctx) => quiet({ region: cycleRegion(app(ctx).canvas, dir) }) });
export const focusNext = focus(1);
export const focusPrev = focus(-1);
