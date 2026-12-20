// Overhead export for the command line, the page side (`window.__xrayField.overhead.renderPack`): draws the pictures of one output file with the
// same renderShots as the viewer's HTML export. The command line sends the plan rectangle, the pins and the look (overheadRender.ts RenderJob);
// the issues themselves are not loaded in the page, the element of each issue comes with its pin. Browser only (smoke: bench/smoke-cli-render.mjs).

import type { ShotCam, ShotEnv, ShotSubject } from './overheadShotsUi';
import { renderShots } from './overheadShotsUi';
import { planToViewer } from './splitMath';
import type { RenderJob, RenderResult } from './overheadRender';

/** The model of the page: where an element is, by IfcGuid (viewer frame box), for framing a picture of an issue. */
export interface PackModel {
  elementIdOf(globalId: string): number | undefined;
  boundsOf(id: number): readonly number[] | undefined;
}

/**
 * `base`: the viewer's own parts of a picture env (renderer, shift, hideLayers, settle); `beginLook` is made here from the model so the look
 * focuses the elements of the job's issues, `issueView` frames the anchored element or the pin.
 */
export async function renderPack(
  base: Omit<ShotEnv, 'beginLook' | 'issueView'> & { /** The viewpoint camera of an issue, when the page knows its issues (the viewer): used before framing the element. */ cameraOf?(guid: string): ShotCam | null },
  look: (look: NonNullable<Parameters<NonNullable<ShotEnv['beginLook']>>[0]>, elementsOf: (guid: string) => number[]) => ReturnType<NonNullable<ShotEnv['beginLook']>>,
  model: PackModel,
  job: RenderJob,
  progress: (text: string) => void = () => undefined,
  signal?: AbortSignal,
): Promise<RenderResult> {
  const element = new Map(job.pins.map((p) => [p.guid, p.element ?? ''] as const));
  const idOf = (guid: string): number | undefined => { const e = element.get(guid); return e ? model.elementIdOf(e.replace(/~\d+$/, '')) : undefined; };
  const { cameraOf, ...shotBase } = base;
  const byGuid = new Map(job.pins.map((p) => [p.guid, p] as const));
  const env: ShotEnv = {
    ...shotBase,
    beginLook: (l) => look(l, (g) => { const id = idOf(g); return id === undefined ? [] : [id]; }),
    issueView: (g) => {
      const id = idOf(g);
      const jp = byGuid.get(g);
      const b = id !== undefined ? model.boundsOf(id) : undefined;
      return { camera: cameraOf?.(g) ?? null, element: b ? [b[0]!, b[1]!, b[2]!, b[3]!, b[4]!, b[5]!] : null, pin: jp ? planToViewer(jp.x, jp.y, job.pinZ[jp.n] ?? 0, shotBase.shift()) : null };
    },
  };
  const subject: ShotSubject = { bounds: job.bounds, zRange: job.zRange, pinZ: job.pinZ, ...(job.pinLevelZ ? { pinLevelZ: job.pinLevelZ } : {}), pins: job.pins };
  const r = await renderShots(env, subject, {
    look: job.lookCurrent ? null : job.look,
    area: job.area,
    areaCamera: job.areaCamera ?? 'frame',
    perIssue: job.shots,
    shotLimit: job.shotLimit,
    pictures: job.pictures,
    ...(job.shotPng ? { shotPng: job.shotPng } : {}),
  }, job.base, progress, signal);
  return {
    shots: r.shots,
    pictures: r.report.pictures ?? {},
    shotPngs: r.report.shotPngs ?? {},
    report: { areaBytes: r.report.areaBytes, shotBytes: r.report.shotBytes, shots: r.report.shots },
  };
}
