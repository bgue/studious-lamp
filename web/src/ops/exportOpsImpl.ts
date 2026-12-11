// Implementation of `view.exportBlender` (exportOps.ts). Headless or in the viewer; the file goes through `ctx.io` (a download in the viewer, a
// file under --out on the command line). In the viewer, a dialog (export/blenderDialog.ts) asks for the options first.

import { buildBlenderExport } from '../export/blenderExport';
import type { BlenderRequest } from '../export/blenderExport';
import { pictureNameFix, pictureNameProblem, recordingActive } from '../anim/record/sidecars';
import type { OpContext, OpImpl, ViewerOpContext } from './types';

type P = { [key: string]: string | number | boolean };

async function build(ctx: OpContext, p: P) {
  const model = ctx.model!;
  const name = ctx.viewer?.app?.modelName || (model.files[0]?.name ?? '');
  const { groupsFile, ...rest } = p as unknown as BlenderRequest & { groupsFile?: { $file: string } };
  const request: BlenderRequest = { ...rest };
  if (request.groups === undefined && groupsFile) {
    let text: string;
    try { text = new TextDecoder().decode((await ctx.io.read(groupsFile)).bytes); } catch (e) { throw new Error(`groupsFile: ${e instanceof Error ? e.message : 'could not be read'}`); }
    request.groups = text;
  }
  return buildBlenderExport({ scene: model.scene, app: ctx.viewer?.app ?? null, request, modelName: name });
}

export const viewExportBlender: OpImpl<P> = {
  async execute(ctx, p) {
    let r;
    try {
      r = await build(ctx, p);
    } catch (e) {
      return { ok: false, error: { code: 'bad_params', message: e instanceof Error ? e.message : String(e) } };
    }
    await ctx.io.write(r.fileName, r.text, 'text/x-python;charset=utf-8');
    const bytes = new TextEncoder().encode(r.text).length;
    const c = r.counts;
    return {
      ok: true,
      value: { file: r.fileName, bytes, look: r.look, style: r.name, notMapped: r.notMapped, approximated: r.approximated, ids: c.focusIds + c.contextIds + c.hiddenIds, truncated: c.truncated, groups: c.groups },
      summary: `Wrote ${r.fileName} (${r.look} look of "${r.name}", ${r.notMapped.length} thing${r.notMapped.length === 1 ? '' : 's'} not mapped${c.groups.length ? `, ${c.groups.length} group${c.groups.length === 1 ? '' : 's'}` : ''})`,
      facts: { look: r.look, classes: c.classes, planes: c.planes, ids: c.focusIds + c.contextIds + c.hiddenIds, tints: c.tints, truncated: c.truncated },
    };
  },
  async invoke(ctx: ViewerOpContext, initial) {
    const { askBlenderExport } = await import('../export/blenderDialog');
    return (await askBlenderExport(ctx.viewer.app, initial)) as P | null;
  },
};

type Picture = { name: string; hud: boolean; width?: number; height?: number; scale?: number; format?: 'png' | 'jpg'; background?: string; transparent?: boolean };

/** `film.picture` (and its short name `picture`): in a recording the recorder saves the still itself; in live play the browser downloads a PNG of the view. */
export const filmPicture: OpImpl<Picture> = {
  async execute(ctx, p) {
    const name = String(p.name ?? 'picture').trim();
    const bad = pictureNameProblem(name);
    if (bad) return { ok: false, error: { code: 'bad_params', message: `${bad} Use letters, digits, spaces, \`-\` and \`_\`: export picture(name = "${pictureNameFix(name)}").` } };
    if (recordingActive()) return { ok: true, value: { file: `${name}.png`, recorded: true }, summary: `Picture "${name}" is saved with the recording.` };
    if (!ctx.viewer) return { ok: false, error: { code: 'needs_viewer', message: 'A picture is the view of the viewer.' } };
    if (p.width || p.height || p.scale || p.format || p.background || p.transparent) {
      // a size, a format or a background: the same still as `still.take`
      const { renderStill, stillFileName, stillSpec } = await import('../shots/still');
      const app = ctx.viewer.app;
      const spec = stillSpec(null, { ...(p.width ? { width: p.width } : {}), ...(p.height ? { height: p.height } : {}), ...(p.scale ? { scale: p.scale } : {}), ...(p.format ? { format: p.format } : {}), ...(p.background ? { background: p.background } : {}), ...(p.transparent ? { transparent: true } : {}) }, { width: app.canvas.width || 1280, height: app.canvas.height || 720 }, app.renderer.maxOutputSide());
      const still = await renderStill(app, spec);
      const file = stillFileName(name, still.format);
      await ctx.io.write(file, still.bytes, still.mime);
      return { ok: true, value: { file, recorded: false }, summary: `Saved ${file} (${still.width} x ${still.height}).` };
    }
    const { livePicture } = await import('../anim/record/session');
    const r = await livePicture(ctx.viewer.app, name);
    return { ok: true, value: { file: r.file, recorded: false }, summary: `Downloaded ${r.file} (${r.width} x ${r.height}).` };
  },
};
