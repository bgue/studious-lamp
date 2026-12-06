// Implementation of `view.exportBlender` (exportOps.ts). Headless or in the viewer; the file goes through `ctx.io` (a download in the viewer, a
// file under --out on the command line). In the viewer, a dialog (export/blenderDialog.ts) asks for the options first.

import { buildBlenderExport } from '../export/blenderExport';
import type { BlenderRequest } from '../export/blenderExport';
import type { OpContext, OpImpl, ViewerOpContext } from './types';

type P = { [key: string]: string | number | boolean };

function build(ctx: OpContext, p: P) {
  const model = ctx.model!;
  const name = ctx.viewer?.app?.modelName || (model.files[0]?.name ?? '');
  return buildBlenderExport({ scene: model.scene, app: ctx.viewer?.app ?? null, request: p as unknown as BlenderRequest, modelName: name });
}

export const viewExportBlender: OpImpl<P> = {
  async execute(ctx, p) {
    let r;
    try {
      r = build(ctx, p);
    } catch (e) {
      return { ok: false, error: { code: 'bad_params', message: e instanceof Error ? e.message : String(e) } };
    }
    await ctx.io.write(r.fileName, r.text, 'text/x-python;charset=utf-8');
    const bytes = new TextEncoder().encode(r.text).length;
    const c = r.counts;
    return {
      ok: true,
      value: { file: r.fileName, bytes, look: r.look, style: r.name, notMapped: r.notMapped, approximated: r.approximated, ids: c.focusIds + c.contextIds + c.hiddenIds, truncated: c.truncated },
      summary: `Wrote ${r.fileName} (${r.look} look of "${r.name}", ${r.notMapped.length} thing${r.notMapped.length === 1 ? '' : 's'} not mapped)`,
      facts: { look: r.look, classes: c.classes, planes: c.planes, ids: c.focusIds + c.contextIds + c.hiddenIds, tints: c.tints, truncated: c.truncated },
    };
  },
  async invoke(ctx: ViewerOpContext, initial) {
    const { askBlenderExport } = await import('../export/blenderDialog');
    return (await askBlenderExport(ctx.viewer.app, initial)) as P | null;
  },
};
