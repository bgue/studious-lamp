// "Export for the field", the 3D pictures: the choice and the parameters that ask for them, the renderer the viewer hands the operators, the
// start layout of a page without pictures, and which issues of a PDF get a model view.
import { describe, expect, it, vi } from 'vitest';
import { SHOT_LIMIT, buildPlan, defaultChoice, exportParams, picturesOf, restoreChoice, storable } from '../src/issues/fieldExport';
import type { FieldIssue } from '../src/issues/fieldExport';
import { choiceOfParams } from '../src/issues/fieldExportOpImpl';
import { FIELD_EXPORT_OPS } from '../src/issues/fieldExportOps';
import { checkParams } from '../src/ops/schema';
import { renderPortOf, viewerContext } from '../src/ops/viewerContext';
import { renderJobOf, renderSettings } from '../src/issues/overheadRender';
import { modelViewTopics } from '../src/issues/reportRender';
import type { ViewerApp } from '../src/app';

const issue = (n: number, level = 'L1', pin = true): FieldIssue => ({ guid: `g${n}`, n, title: `Issue ${n}`, level, open: true, pin });
const many = (k: number): FieldIssue[] => Array.from({ length: k }, (_, i) => issue(i + 1));

describe('the choice of 3D pictures', () => {
  it('defaults: the overview and a picture per issue on, a model view in the PDF on', () => {
    const c = defaultChoice();
    expect(c.html.area).toBe(true);
    expect(c.html.perIssue).toBe(true);
    expect(c.pdf.modelViews).toBe(true);
    expect(picturesOf(c)).toBe('both');
  });
  it('the HTML operator is asked to render, without PNG files', () => {
    const p = buildPlan(defaultChoice(), [issue(1), issue(2)], { located: true });
    expect(p.html!.params).toMatchObject({ render: true, area: true, shots: true, shotLimit: SHOT_LIMIT, png: false, panes: 'both' });
  });
  it('area only and issues only', () => {
    const c = defaultChoice();
    c.html.perIssue = false;
    expect(buildPlan(c, [issue(1)], { located: true }).html!.params).toMatchObject({ render: true, area: true, shots: false });
    c.html.perIssue = true; c.html.area = false;
    expect(buildPlan(c, [issue(1)], { located: true }).html!.params).toMatchObject({ render: true, area: false, shots: true });
    expect(picturesOf(c)).toBe('issues');
  });
  it('no pictures: no render, and the page starts with the plan', () => {
    const c = defaultChoice();
    c.html.area = false; c.html.perIssue = false; c.html.panes = '3d';
    const p = buildPlan(c, [issue(1)], { located: true }).html!.params;
    expect(p['render']).toBeUndefined();
    expect(p['panes']).toBe('plan');
    expect(picturesOf(c)).toBe('none');
  });
  it('one page per level carries the same choices', () => {
    const c = defaultChoice();
    c.perLevel = true;
    const p = buildPlan(c, [issue(1, 'A'), issue(2, 'B')], { located: true }).html!;
    expect(p.op).toBe('issues.overheadBatch');
    expect(p.params).toMatchObject({ render: true, area: true, shots: true, shotLimit: SHOT_LIMIT, png: false });
  });
  it('more than the limit: a note', () => {
    const notes = buildPlan(defaultChoice(), many(SHOT_LIMIT + 1), { located: true }).notes.join(' ');
    expect(notes).toContain(String(SHOT_LIMIT));
    expect(buildPlan(defaultChoice(), many(SHOT_LIMIT), { located: true }).notes.join(' ')).not.toContain('3D picture of their own');
  });
  it('the PDF operator gets modelViews false only when it is off', () => {
    const c = defaultChoice();
    c.format = 'pdf';
    expect(buildPlan(c, [issue(1)], { located: true }).pdf!.params['modelViews']).toBeUndefined();
    c.pdf.modelViews = false;
    expect(buildPlan(c, [issue(1)], { located: true }).pdf!.params['modelViews']).toBe(false);
  });
  it('operator parameters: pictures and modelViews, and back', () => {
    const c = defaultChoice();
    c.html.perIssue = false; c.pdf.modelViews = false;
    const p = exportParams(c, [issue(1)]);
    expect(p).toMatchObject({ pictures: 'area', modelViews: false });
    const back = choiceOfParams(p as never);
    expect(back.html.area).toBe(true);
    expect(back.html.perIssue).toBe(false);
    expect(back.pdf.modelViews).toBe(false);
    expect(choiceOfParams({}).html).toMatchObject({ area: true, perIssue: true });
    for (const [v, a, i] of [['none', false, false], ['area', true, false], ['issues', false, true], ['both', true, true]] as const) {
      expect(choiceOfParams({ pictures: v }).html).toMatchObject({ area: a, perIssue: i });
    }
    expect(() => choiceOfParams({ pictures: 'all' as never })).toThrow('pictures');
  });
  it('the manifest knows pictures and modelViews', () => {
    const op = FIELD_EXPORT_OPS.find((o) => o.id === 'issues.exportField')!;
    expect(checkParams(op.params, { pictures: 'issues', modelViews: false } as never).ok).toBe(true);
    expect(checkParams(op.params, { pictures: 'some' } as never).ok).toBe(false);
    expect(checkParams(FIELD_EXPORT_OPS.find((o) => o.id === 'issues.report')!.params, { modelViews: false } as never).ok).toBe(true);
  });
  it('are stored and restored; an older stored choice gets the defaults', () => {
    const c = defaultChoice();
    c.html.area = false; c.pdf.modelViews = false;
    const back = restoreChoice(JSON.parse(JSON.stringify(storable(c))));
    expect(back.html.area).toBe(false);
    expect(back.html.perIssue).toBe(true);
    expect(back.pdf.modelViews).toBe(false);
    const old = restoreChoice({ html: { panes: 'plan' }, pdf: { page: 'A4' } });
    expect(old.html.area).toBe(true);
    expect(old.pdf.modelViews).toBe(true);
  });
});

describe('the render job', () => {
  const data = { look: 'solid', regionLabel: 'Model', bounds: [0, 0, 1, 1], zRange: null, pinZ: {}, pins: [{ n: 1, guid: 'g1', x: 0, y: 0, colour: '#f00' }] } as never;
  it('area false leaves the overview out', () => {
    const j = (area: boolean | undefined): { area: boolean; shots: boolean } => renderJobOf(data, { settings: renderSettings({ png: false, shots: true, ...(area === undefined ? {} : { area }) }), html: true, base: 0, pinElements: new Map() });
    expect(j(undefined)).toMatchObject({ area: true, shots: true });
    expect(j(false)).toMatchObject({ area: false, shots: true });
  });
});

describe('the renderer of the viewer', () => {
  const appWith = (field: unknown): ViewerApp => ({ services: { get: (k: string) => (k === 'field' ? field : undefined) } }) as unknown as ViewerApp;
  it('is there when the field plugin can draw, and absent otherwise', () => {
    expect(renderPortOf(appWith(undefined))).toBeUndefined();
    expect(renderPortOf(appWith({ overhead: {} }))).toBeUndefined();
    const pack = vi.fn(async () => ({ shots: {}, pictures: {}, shotPngs: {}, report: { areaBytes: 0, shotBytes: 0, shots: 0, reduced: false } }));
    const field = { overhead: { renderPack: pack } };
    expect(renderPortOf(appWith(field))).toBeDefined();
    expect(viewerContext(appWith(field), 'ui').render).toBeDefined();
    expect(viewerContext(appWith(undefined), 'ui').render).toBeUndefined();
  });
  it('pack goes to the page, with the progress; a PNG screenshot is refused in words', async () => {
    const pack = vi.fn(async () => ({ shots: {}, pictures: {}, shotPngs: {}, report: { areaBytes: 0, shotBytes: 0, shots: 0, reduced: false } }));
    const port = renderPortOf(appWith({ overhead: { renderPack: pack } }))!;
    const say = (): void => undefined;
    await port.pack({ pins: [] } as never, say);
    expect(pack).toHaveBeenCalledWith({ pins: [] }, say, undefined);
    await expect(port.screenshot('<p>', { width: 10, height: 10, scale: 1 })).rejects.toThrow(/PNG/);
  });
  it('the progress callback reaches the context', () => {
    const progress = vi.fn();
    expect(viewerContext(appWith(undefined), 'ui', undefined, progress).progress).toBe(progress);
  });
});

describe('which issues of a PDF get a model view', () => {
  const vp = (snapshot: boolean, derived = false): { snapshot?: Uint8Array; derived?: boolean } => ({ ...(snapshot ? { snapshot: new Uint8Array([1]) } : {}), ...(derived ? { derived: true } : {}) });
  const pin = { position: [0, 0, 0] as [number, number, number] };
  it('those without a stored snapshot that have a pin', () => {
    const list = [
      { id: 'stored', viewpoints: [vp(true)], pin },
      { id: 'none', viewpoints: [], pin },
      { id: 'derivedOnly', viewpoints: [vp(true, true)], pin },
      { id: 'nopin', viewpoints: [] },
    ];
    expect(modelViewTopics(list as never).map((t) => (t as unknown as { id: string }).id)).toEqual(['none', 'derivedOnly']);
  });
});

describe('the look of the field export', () => {
  it('defaults to cutaway, so roofs and upper floors do not hide the issues', () => {
    expect(defaultChoice().html.look).toBe('cutaway');
    expect(buildPlan(defaultChoice(), [issue(1)], { located: true }).html!.params).toMatchObject({ look: 'cutaway' });
    const c = defaultChoice(); c.perLevel = true;
    const b = buildPlan(c, [issue(1, 'L1'), issue(2, 'L2')], { located: true }).html!;
    expect(b.op).toBe('issues.overheadBatch');
    expect((b.params['jobs'] as Array<Record<string, unknown>>).every((j) => j['look'] === 'cutaway')).toBe(true);
  });
  it('keeps a chosen look through the operator and the stored choice', () => {
    const c = defaultChoice(); c.html.look = 'ghost';
    expect(exportParams(c, [issue(1)])).toMatchObject({ look: 'ghost' });
    expect(choiceOfParams({ look: 'xray' }).html.look).toBe('xray');
    expect(restoreChoice(storable(c)).html.look).toBe('ghost');
    expect(restoreChoice({ html: { look: 'nonsense' } }).html.look).toBe('cutaway');
    expect(() => choiceOfParams({ look: 'nonsense' as never })).toThrow(/look/);
  });
});
