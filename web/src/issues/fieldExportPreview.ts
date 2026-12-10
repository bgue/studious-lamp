// The plan thumbnail of the export dialog: the plan of the chosen issues in the chosen look and captions, drawn by the same code as the
// exported page (buildOverhead and buildPlanPaneSvg), so what the picture shows is what the page will start with. No 3D, nothing is drawn
// by the viewer; for the busiest model in the review the work is about a tenth of a second.

import { parseCaptionSpec } from './issueCaption';
import { prepareFootprints } from './overheadFootprints';
import type { PreparedPlan } from './overheadFootprints';
import { lookOfMode, parseLook, resolveLook } from './overheadLook';
import { buildOverhead } from './overheadModel';
import type { OverheadSource } from './overheadModel';
import { buildPlanPaneSvg } from './overheadSvg';
import type { FieldLook } from './fieldExport';

export interface PreviewOptions { look: FieldLook; captions?: readonly string[] | undefined; width: number; height: number }

/** The prepared outlines of a source, made once per dialog. */
export const preparePreview = (src: OverheadSource): PreparedPlan => prepareFootprints(src.scene.elements, src.scene.originShift ?? [0, 0, 0]);

/** The thumbnail as an SVG text for `guids`, or null when nothing can be drawn (no issue with a pin). */
export function previewSvg(src: OverheadSource, prep: PreparedPlan, guids: readonly string[], o: PreviewOptions): string | null {
  if (!guids.length) return null;
  try {
    const keep = new Set(guids);
    const view: OverheadSource = { ...src, issues: (f) => { const s = src.issues(f); return { ...s, topics: s.topics.filter((t) => keep.has(t.guid) && !!t.pin) }; } };
    let now = null;
    try { now = lookOfMode((window as unknown as { __xrayTopBar?: { active(): string | null } }).__xrayTopBar?.active() ?? null); } catch { now = null; }
    const look = resolveLook(parseLook(o.look), now);
    let captions = null;
    try { captions = parseCaptionSpec(o.captions ? [...o.captions] : undefined); } catch { captions = null; }
    const d = buildOverhead(view, { region: { kind: 'model' }, filter: false, grid: false, props: [], look, ...(captions ? { captions } : {}) }, prep);
    if (!d.pins.length) return null;
    return buildPlanPaneSvg(d, o.width, o.height);
  } catch { return null; }
}
