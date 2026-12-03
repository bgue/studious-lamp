// Implementations of the selection, visibility and camera operators. Loaded on the first run (`input/ops.ts`). The selection operators work
// on the ports (`ctx.selection`, `ctx.model`) so they also run headless; the others need the viewer.

import { QueryError } from '../query';
import type { OpContext, OpImpl, OpOutcome, ViewerOpContext } from '../ops/types';
import { boxOfIds, frameBox, frameAllNow, toggleProjection } from './navigation';

const done = (summary: string, facts: Record<string, number | boolean | string> = {}, value: unknown = facts): OpOutcome => ({ ok: true, value, summary, facts });
/** A run that shows nothing on its own: the key never toasted (camera moves). */
const quiet = (facts: Record<string, number | boolean | string> = {}): OpOutcome => ({ ok: true, value: facts, facts });
const plural = (n: number, w: string): string => `${n} ${w}${n === 1 ? '' : 's'}`;

/** GlobalIds of the elements that are not hidden (headless: all). */
function visibleGids(ctx: OpContext): string[] {
  const hides = ctx.viewer?.app.controller.settings.overrides.userHides;
  const out: string[] = [];
  for (const e of ctx.model!.scene.elements) if (!hides?.has(e.id)) out.push(e.globalId);
  return out;
}

const viewer = (ctx: OpContext): ViewerOpContext => ctx as ViewerOpContext;

export const selectAll: OpImpl = {
  execute(ctx) {
    const ids = visibleGids(ctx);
    ctx.selection.set(ids);
    return done(`Selected ${ids.length}`, { selected: ids.length });
  },
};

export const selectClear: OpImpl = {
  execute(ctx) {
    ctx.selection.set([]);
    return quiet({ selected: 0 });
  },
};

export const selectInvert: OpImpl = {
  execute(ctx) {
    const sel = new Set(ctx.selection.get());
    const ids = visibleGids(ctx).filter((g) => !sel.has(g));
    ctx.selection.set(ids);
    return done(`Selected ${ids.length}`, { selected: ids.length });
  },
};

export const selectSameClass: OpImpl = {
  execute(ctx) {
    const scene = ctx.model!.scene;
    const classes = new Set<string>();
    for (const g of ctx.selection.get()) { const id = scene.byGlobalId.get(g); const c = id === undefined ? undefined : scene.elements[id]?.ifcClass; if (c) classes.add(c); }
    const hides = ctx.viewer?.app.controller.settings.overrides.userHides;
    const ids: string[] = [];
    for (const e of scene.elements) if (classes.has(e.ifcClass) && !hides?.has(e.id)) ids.push(e.globalId);
    ctx.selection.set(ids);
    return done(`Selected ${ids.length} of the same class`, { selected: ids.length, classes: classes.size });
  },
};

export const selectWhere: OpImpl<{ criteria: string; mode: 'replace' | 'add' | 'remove' }> = {
  execute(ctx, p) {
    let matched: string[];
    try { matched = ctx.model!.query(p.criteria); } catch (e) {
      if (e instanceof QueryError) return { ok: false, error: { code: 'bad_params', message: `criteria: ${e.message}` } };
      throw e;
    }
    let next: string[];
    if (p.mode === 'replace') next = matched;
    else {
      const cur = ctx.selection.get();
      if (p.mode === 'add') { const have = new Set(cur); next = [...cur, ...matched.filter((g) => !have.has(g))]; }
      else { const drop = new Set(matched); next = cur.filter((g) => !drop.has(g)); }
    }
    ctx.selection.set(next);
    const cap = 500;
    return {
      ok: true,
      value: { matched: matched.length, selected: next.length, globalIds: next.slice(0, cap), truncated: next.length > cap },
      summary: `${plural(matched.length, 'element')} matched, ${next.length} selected`,
      facts: { matched: matched.length, selected: next.length, mode: p.mode },
    };
  },
};

export const visibilityHide: OpImpl = {
  execute(ctx) {
    const app = viewer(ctx).viewer.app;
    const n = app.controller.selection.size;
    app.hideSelected();
    return done(`Hid ${n}`, { hidden: n });
  },
};

export const visibilityUnhideAll: OpImpl = {
  execute(ctx) {
    const app = viewer(ctx).viewer.app;
    const hides = app.controller.settings.overrides.userHides;
    const n = hides.size;
    hides.clear();
    app.controller.refreshOverrides();
    app.runSightlinesNow();
    return done(n ? `Unhid ${n}` : 'Nothing was hidden', { unhidden: n });
  },
};

export const visibilityIsolate: OpImpl = {
  execute(ctx) {
    const c = viewer(ctx).viewer.app.controller;
    const hides = c.settings.overrides.userHides;
    const n = c.model.elements.length;
    for (let i = 0; i < n; i++) {
      if (c.selection.has(i)) hides.delete(i);
      else hides.add(i);
    }
    c.refreshOverrides();
    viewer(ctx).viewer.app.runSightlinesNow();
    return done(`Isolated ${c.selection.size}`, { isolated: c.selection.size });
  },
};

export const viewFrameAll: OpImpl = {
  execute(ctx) {
    frameAllNow(viewer(ctx).viewer.app);
    return quiet();
  },
};

export const viewFrameSelection: OpImpl = {
  execute(ctx) {
    const app = viewer(ctx).viewer.app;
    const b = boxOfIds(app, app.controller.selection);
    if (b.isEmpty()) return done('Nothing selected', { framed: false });
    frameBox(app, b);
    return quiet({ framed: true });
  },
};

export const viewProjection: OpImpl = {
  execute(ctx) {
    toggleProjection(viewer(ctx).viewer.app);
    return quiet();
  },
};
