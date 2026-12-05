// Implementation of `issues.overhead`: the overhead view of the issues as a standalone SVG or a one-file HTML with a table. In the viewer
// it takes the live filter, colouring and section box through the `field` service; on the command line it reads the model's element
// bounds and the issues of `--issues` (every issue, coloured by type: there is no filter state headless). The page and its contents are
// described in overheadModel.ts and overheadSvg.ts.

import { headlessProjectData } from '../bcf/projectFile';
import type { FieldTopic } from './fieldTypes';
import { BUILTIN_TEMPLATES, isPrivateProp } from './fieldModel';
import type { OpContext, OpImpl, OpOutcome } from '../ops/types';
import { buildOverhead, overheadFileName, plainIssueSet } from './overheadModel';
import type { OverheadSource } from './overheadModel';
import { parseRegion } from './overheadRegion';
import { lookOfMode, parseLook, resolveLook } from './overheadLook';
import type { Look } from './overheadLook';
import { buildOverheadHtml, buildOverheadSvg } from './overheadSvg';
import { hullsOfScene } from './overheadHull';
import { resolveGeoref } from '../map/geo';
import type { MapConversion, SiteGeo } from '../types';

export type IssuesOverheadParams = { region?: string; filter?: boolean; format?: 'svg' | 'html'; props?: string[]; gps?: boolean; look?: string; cut?: number };

const fail = (code: 'bad_params' | 'failed' | 'no_model', message: string): OpOutcome => ({ ok: false, error: { code, message } });

/** The source on the command line: the files' element bounds, the issues of `--issues`, the partitions when they are computed. */
export function headlessSource(ctx: OpContext): OverheadSource | null {
  const m = ctx.model;
  if (!m) return null;
  const topics = (ctx.issues?.topics() ?? []) as readonly FieldTopic[];
  const templates = headlessProjectData(ctx.issues, null, BUILTIN_TEMPLATES).templates;
  const numbers = new Map<string, number>();
  const used = new Set<number>();
  for (const t of topics) if (t.pinNumber !== undefined && !used.has(t.pinNumber)) { used.add(t.pinNumber); numbers.set(t.guid, t.pinNumber); }
  let next = Math.max(0, ...used) + 1;
  for (const t of topics) if (!numbers.has(t.guid)) numbers.set(t.guid, next++);
  const loc = resolveGeoref({
    ...(m.scene.mapConversion ? { mapConversion: m.scene.mapConversion as MapConversion } : {}),
    ...(m.scene.siteGeo ? { siteGeo: m.scene.siteGeo as SiteGeo } : {}),
    shift: m.scene.originShift,
  });
  return {
    georef: loc.georef,
    geoStatus: loc.status,
    modelName: m.files.map((f) => f.name).join(', ') || 'model',
    scene: m.scene,
    partition: ctx.partitions?.current() ?? null,
    box: null,
    issues: () => plainIssueSet(topics, m.scene),
    isPrivate: (s, p) => isPrivateProp(templates, s, p),
    people: false,
    numberOf: (t) => numbers.get(t.guid) ?? 0,
    hulls: () => hullsOfScene(m.scene),
  };
}

export const issuesOverhead: OpImpl<IssuesOverheadParams> = {
  async execute(ctx, p): Promise<OpOutcome> {
    if (!ctx.model) return fail('no_model', 'No model is loaded.');
    let region;
    try { region = parseRegion(p.region ?? 'model'); } catch (e) { return fail('bad_params', e instanceof Error ? e.message : String(e)); }
    const format = p.format ?? 'svg';
    if (format !== 'svg' && format !== 'html') return fail('bad_params', 'format: svg or html');
    let choice;
    try { choice = parseLook(p.look); } catch (e) { return fail('bad_params', e instanceof Error ? e.message : String(e)); }
    if (p.cut !== undefined && !(typeof p.cut === 'number' && Number.isFinite(p.cut))) return fail('bad_params', 'cut: a number of metres (IFC z).');
    // `current`: the display mode of the viewer, solid on the command line
    let nowLook: Look | null = null;
    if (choice === 'current' && ctx.viewer && typeof window !== 'undefined') {
      try { nowLook = lookOfMode((window as unknown as { __xrayTopBar?: { active(): string | null } }).__xrayTopBar?.active() ?? null); } catch { nowLook = null; }
    }
    const look = resolveLook(choice, nowLook);
    const gps = p.gps === true;
    if (gps && format !== 'html') return fail('bad_params', 'gps is for format html');
    const filter = p.filter !== false;
    const field = ctx.viewer ? ctx.services.get('field') : undefined;
    // the partitions are computed on first use when the region is a cell; the outlines only show when they are there already
    if (ctx.partitions && region.kind === 'cell') await ctx.partitions.ensure();
    const src = field?.overhead ? field.overhead.source() : headlessSource(ctx);
    if (!src) return fail('failed', 'The field issues are not installed.');
    let data;
    try {
      data = buildOverhead(src, { region, filter, grid: true, units: !!src.partition, cells: !!src.partition, props: p.props ?? [], date: new Date(), look, ...(p.cut !== undefined ? { cut: p.cut } : {}) });
    } catch (e) {
      return fail('bad_params', e instanceof Error ? e.message : String(e));
    }
    if (gps && !data.geo) return fail('bad_params', 'The model has no location (no IfcMapConversion in a UTM system and no IfcSite latitude and longitude), so gps is not possible. In the viewer, set a map location (Settings > Map > Align manually) and export from there.');
    const text = format === 'html' ? buildOverheadHtml(data, { gps }) : buildOverheadSvg(data);
    const name = overheadFileName(src.modelName, data.regionSlug, format);
    await ctx.io.write(name, text, format === 'html' ? 'text/html;charset=utf-8' : 'image/svg+xml;charset=utf-8');
    ctx.log?.(`[overhead] ${name}: ${data.regionLabel}, ${data.pins.length} issues, ${(text.length / 1024).toFixed(0)} KB. ${data.footNote}`);
    if (data.droppedProps.length) ctx.log?.(`[overhead] properties left out (private or on no issue): ${data.droppedProps.join(', ')}`);
    return {
      ok: true,
      value: { file: name, region: data.regionText, issues: data.pins.length, withoutPin: data.noPin, bytes: text.length, look, shapes: data.footStats.drawn, elements: data.footStats.input, filter: data.filtered ? data.filterText : 'none', types: Object.fromEntries(data.byType) },
      summary: `Wrote ${name}: ${data.pins.length} issue${data.pins.length === 1 ? '' : 's'}, ${data.regionLabel}, ${(text.length / 1024).toFixed(0)} KB`,
      facts: { issues: data.pins.length, bytes: text.length, shapes: data.footStats.drawn, format, gps, look },
    };
  },
};
