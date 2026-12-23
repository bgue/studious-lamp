// "Export for the field": the choice, the operator calls it builds (the dialog and a script give the same ones), the remembered options, the
// page counts and the issue choice of the operator (selection, near an issue, same level).
import { describe, expect, it } from 'vitest';
import { CHOICE_PATH, REASON, firstIssues, applyReasons, buildPlan, estimate, byLevel, chosenGuids, defaultChoice, defaultWhich, exportParams, defaultTitle, fileBase, noPinNote, projectChoicePath, projectStorable, pdfPages, planSummary, preconditions, refOf, restoreChoice, storable } from '../src/issues/fieldExport';
import { isPriorityOne, priorityRank } from '../src/issues/priorityRank';
import { nearIssueError, subsetTopicsMessage } from '../src/issues/fieldExportMsg';
import type { FieldChoice, FieldIssue } from '../src/issues/fieldExport';
import { choiceOfParams, chooseIssues } from '../src/issues/fieldExportOpImpl';
import { FIELD_EXPORT_OPS } from '../src/issues/fieldExportOps';
import { ISSUE_OPS } from '../src/issues/ops';
import { checkParams } from '../src/ops/schema';
import type { OverheadSource } from '../src/issues/overheadModel';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { SceneModel } from '../src/types';
import { topic } from './field-helpers-a';

const issue = (n: number | undefined, level: string, pin = true, open = true): FieldIssue => ({ guid: `g${n ?? 'x'}${level}`, ...(n !== undefined ? { n } : {}), title: `Issue ${n}`, level, open, pin });
const list = [issue(1, 'Level 1'), issue(2, 'Level 1'), issue(3, 'Level 2'), issue(4, 'Level 2', false)];

describe('buildPlan', () => {
  it('one HTML page: the existing overhead operator with the chosen issues and no filter', () => {
    const c = defaultChoice();
    c.html.photos = true;
    const p = buildPlan(c, list, { located: true });
    expect(p.pdf).toBeNull();
    expect(p.html!.op).toBe('issues.overhead');
    expect(p.html!.params).toMatchObject({ ids: ['1', '2', '3'], format: 'html', filter: false, gps: true, photos: true, panes: 'both', panel: 'closed', nearby: 25 });
    expect(p.html!.params['compass']).toBeUndefined();
    expect(p.count).toBe(4);
    expect(p.pinned).toBe(3);
    expect(p.notes.join(' ')).toMatch(/#4 has no pin/);
  });
  it('compass off, heading-up and Nearby off are sent only when they differ from the defaults', () => {
    const c = defaultChoice();
    c.html.compass = false; c.html.headingUp = true; c.html.nearby = false;
    expect(buildPlan(c, list, { located: true }).html!.params).toMatchObject({ compass: false, headingUp: true, nearbyMode: false });
  });
  it('a model without a location gets no GPS, and says why', () => {
    const p = buildPlan(defaultChoice(), list, { located: false });
    expect(p.html!.params['gps']).toBeUndefined();
    expect(p.notes.join(' ')).toMatch(/no location/);
  });
  it('captions go to both operators as words', () => {
    const c = defaultChoice();
    c.format = 'both'; c.captions = { on: true, words: ['number', 'id', 'Field.Area'] };
    const p = buildPlan(c, list, { located: true });
    expect(p.html!.params['captions']).toEqual(['number', 'id', 'Field.Area']);
    expect(p.pdf!.params['captions']).toEqual(['number', 'id', 'Field.Area']);
    c.captions.on = false;
    expect(buildPlan(c, list, { located: true }).html!.params['captions']).toBeUndefined();
  });
  it('PDF sheets: the report operator with all the issues (also those without a pin)', () => {
    const c = defaultChoice();
    c.format = 'pdf'; c.captions.on = false; c.pdf = { summary: false, page: 'Letter', photos: false, sitePlan: true, modelViews: true };
    const p = buildPlan(c, list, { located: true });
    expect(p.html).toBeNull();
    expect(p.pdf).toEqual({ op: 'issues.report', params: { ids: ['1', '2', '3', '4'], summary: false, page: 'Letter', photos: false, sitePlan: true, title: 'Field issues', fileName: 'Field-issues' } });
  });
  it('one file per level: the batch operator with one job per level', () => {
    const c = defaultChoice();
    c.perLevel = true; c.name = 'Walk';
    const p = buildPlan(c, list, { located: true });
    expect(p.html!.op).toBe('issues.overheadBatch');
    const jobs = p.html!.params['jobs'] as Array<Record<string, unknown>>;
    expect(jobs.map((j) => j['ids'])).toEqual([['1', '2'], ['3']]);
    expect(jobs[0]).toMatchObject({ name: 'Walk Level 1', title: 'Walk: Level 1', format: 'html', gps: true });
    // one level only: a single page
    expect(buildPlan(c, list.slice(0, 2), { located: true }).html!.op).toBe('issues.overhead');
  });
  it('nothing without a pin gives no page', () => {
    expect(buildPlan(defaultChoice(), [issue(4, 'L', false)], { located: true }).html).toBeNull();
  });
  it('an issue that never had a number is named by its guid', () => {
    expect(refOf(issue(undefined, 'L'))).toBe('gxL');
  });
  it('byLevel keeps the order of first appearance and puts "no level" last', () => {
    expect(byLevel([issue(1, ''), issue(2, 'B'), issue(3, 'A'), issue(4, 'B')]).map((g) => [g.level, g.issues.length])).toEqual([['B', 2], ['A', 1], ['', 1]]);
  });
  it('page counts: a sheet per issue plus the summary', () => {
    expect(pdfPages(3, true)).toBe(4);
    expect(pdfPages(3, false)).toBe(3);
    expect(pdfPages(60, true)).toBe(63);
    const c = defaultChoice(); c.format = 'both';
    expect(planSummary(buildPlan(c, list, { located: true }), c)).toBe('4 issues: one HTML page and a PDF of 5 pages');
  });
});

describe('priority 1 first', () => {
  const p1 = [{ ...issue(1, 'Level 1'), priority: 'Low' }, { ...issue(2, 'Level 1'), priority: '1 - Immediate' }, { ...issue(3, 'Level 2'), priority: 'High' }];
  it('knows priority 1 by its number and by its words', () => {
    for (const t of ['1', 'P1', 'p-1', 'Priority 1', 'Prio 1', '1 - Immediate', '1. Now', '01', 'Immediate', 'CRITICAL', 'Urgent repair', 'emergency']) expect([t, isPriorityOne(t)]).toEqual([t, true]);
    for (const t of ['', undefined, '2', '10', 'P12', '1.5', 'High', 'Normal', 'Low', 'Non-critical', 'not urgent', 'Level 1']) expect([t, isPriorityOne(t)]).toEqual([t, false]);
  });
  it('ranks the others: a number as it is, high 2, medium or none 3, low 4', () => {
    expect(['2 - High', 'P3', '10', 'High', 'Major', 'Medium', 'Normal', '', undefined, 'Non-critical', 'Low', 'Minor'].map(priorityRank)).toEqual([2, 3, 10, 2, 2, 3, 3, 3, 3, 3, 4, 4]);
  });
  it('the open priority 1 issues are the tasks and every other issue is if time', () => {
    const q = buildPlan(defaultChoice(), p1, { located: true }).html!.params;
    expect(q).toMatchObject({ ids: ['1', '2', '3'], dispatch: 'ids:2', dispatchAll: true });
    expect(buildPlan(defaultChoice(), p1, { located: true }).notes).toEqual(['1 priority 1 first, the other 2 if time.']);
    const c = defaultChoice(); c.priorityFirst = false;
    expect(buildPlan(c, p1, { located: true }).html!.params['dispatch']).toBeUndefined();
  });
  it('no page of tasks only, and a closed or unpinned priority 1 issue is not a task', () => {
    expect(firstIssues([p1[1]!])).toEqual([]);
    expect(firstIssues([p1[0]!, { ...p1[1]!, open: false }])).toEqual([]);
    expect(firstIssues([p1[0]!, { ...p1[1]!, pin: false }])).toEqual([]);
    expect(preconditions(defaultChoice(), [p1[0]!, p1[2]!], { located: true, has4d: true }).priorityFirst).toBe(REASON.noFirst);
  });
  it('per level: only a level with a priority 1 issue has tasks', () => {
    const c = defaultChoice(); c.perLevel = true;
    const jobs = buildPlan(c, p1, { located: true }).html!.params['jobs'] as Array<Record<string, unknown>>;
    expect(jobs.map((j) => j['dispatch'])).toEqual(['ids:2', undefined]);
  });
  it('is kept with the choices, and off in the operator unless asked for', () => {
    const c = defaultChoice(); c.priorityFirst = false;
    expect(restoreChoice(storable(c)).priorityFirst).toBe(false);
    expect(restoreChoice({}).priorityFirst).toBe(true);
    expect(choiceOfParams({}).priorityFirst).toBe(false);
    expect(choiceOfParams({ priorityFirst: true }).priorityFirst).toBe(true);
  });
});

describe('preconditions: no control is offered that cannot work', () => {
  const ok = { located: true, has4d: true };
  const withPhoto = [{ ...issue(1, 'Level 1'), photos: 2 }, issue(3, 'Level 2')];
  it('a full model with a 4D plan, a photo and two levels has no reason', () => {
    expect(preconditions(defaultChoice(), [{ ...withPhoto[0]!, priority: '1 - Immediate' }, withPhoto[1]!], ok)).toEqual({});
  });
  it('no 4D plan: progress is off with its reason, and the export carries no progress', () => {
    const c = defaultChoice(); c.html.progress = true;
    const r = preconditions(c, withPhoto, { ...ok, has4d: false });
    expect(r.progress).toBe(REASON.no4d);
    expect(buildPlan(applyReasons(c, r), withPhoto, { located: true }).html!.params['progress']).toBeUndefined();
  });
  it('GPS off, or no location: compass, heading-up and Nearby are off', () => {
    const c = defaultChoice(); c.html.gps = false;
    expect(preconditions(c, withPhoto, ok)).toMatchObject({ compass: REASON.noGps, headingUp: REASON.noGps, nearby: REASON.noGps });
    expect(preconditions(defaultChoice(), withPhoto, { ...ok, located: false })).toMatchObject({ gps: REASON.noLocation, compass: REASON.noGps, nearby: REASON.noGps });
  });
  it('no photo among the chosen issues, or one level only', () => {
    const r = preconditions(defaultChoice(), [issue(1, 'L'), issue(2, 'L')], ok);
    expect(r.photos).toBe(REASON.noPhoto);
    expect(r.perLevel).toBe(REASON.oneLevel);
    expect(preconditions({ ...defaultChoice(), format: 'pdf' }, [issue(1, 'L')], ok).pdfPhotos).toBe(REASON.noPhoto);
    expect(preconditions({ ...defaultChoice(), format: 'pdf' }, withPhoto, ok).gps).toBeUndefined();
  });
  it('the stored choice keeps what was ticked; only the run choice is switched off', () => {
    const c = defaultChoice(); c.html.progress = true; c.html.photos = true; c.perLevel = true;
    const eff = applyReasons(c, preconditions(c, [issue(1, 'L')], { located: false, has4d: false }));
    expect(eff.html).toMatchObject({ progress: false, photos: false, gps: false, compass: false, nearby: false });
    expect(eff.perLevel).toBe(false);
    expect(c.html.progress).toBe(true);
  });
});

describe('the title is the file name', () => {
  it('"L2 walk" gives L2-walk for the page, the sheets and the zip', () => {
    expect(fileBase('L2 walk')).toBe('L2-walk');
    expect(fileBase('  ')).toBe('field-issues');
    expect(fileBase('Ana: walk/1')).toBe('Ana-walk-1');
    const c = defaultChoice(); c.name = 'L2 walk'; c.format = 'both';
    const p = buildPlan(c, list, { located: true });
    expect(p.html!.params['fileName']).toBe('L2-walk');
    expect(p.pdf!.params['fileName']).toBe('L2-walk');
    c.perLevel = true; c.format = 'html';
    const b = buildPlan(c, list, { located: true }).html!;
    expect(b.params['zipName']).toBe('L2-walk.zip');
    expect((b.params['jobs'] as Array<Record<string, unknown>>).map((j) => j['fileName'])).toEqual(['L2-walk-Level-1', 'L2-walk-Level-2']);
  });
});

describe('the estimate of size and time', () => {
  const many = (n: number): FieldIssue[] => Array.from({ length: n }, (_, i) => issue(i + 1, 'L'));
  const page = (n: number, el: number, photos = 0) => estimate(buildPlan({ ...defaultChoice(), html: { ...defaultChoice().html, photos: photos > 0 } }, many(n), { located: true }), { elements: el, photos });
  // real exports: [issues, elements, bytes]. 3, 17 and 20 issues are at 960 x 600 (measured with the per-issue cutaway pictures, pictures in blocks of their own); 60 at 640 x 400 (docs/design/field-export-review.md section 0)
  it('the estimate is a sensible number that grows with the issues and the model', () => {
    expect(page(3, 82).bytes).toBeGreaterThan(95_000);
    expect(page(20, 2957).bytes).toBeGreaterThan(page(3, 2957).bytes);
    expect(page(60, 2957).bytes).toBeGreaterThan(page(20, 2957).bytes);
    expect(page(20, 2957).bytes).toBeGreaterThan(page(20, 82).bytes);
  });
  it('the PDF estimate grows with the issues', () => {
    const pdf = (n: number, el: number) => { const c = { ...defaultChoice(), format: 'pdf' as const }; return estimate(buildPlan(c, many(n), { located: true }), { elements: el, photos: 0 }).bytes; };
    expect(pdf(3, 82)).toBeGreaterThan(0);
    expect(pdf(20, 2957)).toBeGreaterThan(pdf(3, 2957));
  });
  it('takes time for the pictures and says nothing for no issues', () => {
    expect(page(60, 2957).seconds).toBeGreaterThan(60);
    expect(page(60, 2957).seconds).toBeLessThan(100);
    expect(page(3, 82).text).toMatch(/^about \d+ KB, about \d+ s$/);
    expect(estimate(buildPlan(defaultChoice(), [], { located: true }), { elements: 82 }).text).toBe('');
  });
  it('a page without pictures is the base, the plan and the issues', () => {
    const c = defaultChoice(); c.html.area = false; c.html.perIssue = false;
    const e = estimate(buildPlan(c, many(3), { located: true }), { elements: 82 });
    expect(e.bytes).toBeGreaterThan(95_000);
    expect(e.bytes).toBeLessThan(130_000);
    expect(e.seconds).toBeLessThan(1);
  });
});

describe('plain sentences', () => {
  it('a near issue that does not exist says what the list has', () => {
    expect(nearIssueError(999, [1, 2, 20])).toBe('There is no issue #999 (the list has #1 to #20).');
    expect(subsetTopicsMessage(new Error('near: No issue or element matches "#999". Use an external id (ABC-123), a pin number (#12)'))).toBe('There is no issue or element "#999".');
  });
  it('issues without a pin are named', () => {
    expect(noPinNote([issue(4, 'L', false), issue(9, 'L', false)], true)).toBe('#4, #9 have no pin and are left out of the page (the PDF has them).');
    expect(noPinNote([issue(4, 'L', false)], false)).toBe('#4 has no pin and is left out of the page.');
  });
});

describe('the parameters of issues.exportField', () => {
  it('are what the dialog sends, and give the same choice back', () => {
    const c = defaultChoice();
    c.format = 'both'; c.name = 'Level 2 walk'; c.html.headingUp = true; c.html.nearbyRadius = 50; c.pdf.summary = false; c.captions = { on: true, words: ['number', 'title'] };
    const p = exportParams(c, list);
    expect(p).toMatchObject({ name: 'Level 2 walk', ids: ['1', '2', '3', '4'], format: 'both', headingUp: true, nearby: 50, summary: false, captions: ['number', 'title'] });
    const back = choiceOfParams(p as never);
    expect(back.format).toBe('both');
    expect(back.name).toBe('Level 2 walk');
    expect(back.html).toEqual(c.html);
    expect(back.pdf).toEqual(c.pdf);
    expect(back.captions).toEqual({ on: true, words: ['number', 'title'] });
  });
  it('the manifest accepts them and refuses unknown ones', () => {
    const op = FIELD_EXPORT_OPS.find((o) => o.id === 'issues.exportField')!;
    expect(checkParams(op.params, exportParams(defaultChoice(), list) as never).ok).toBe(true);
    expect(checkParams(op.params, { bogus: 1 } as never).ok).toBe(false);
    expect(checkParams(op.params, { format: 'docx' } as never).ok).toBe(false);
  });
  it('the operators are registered with the issue operators, script export allowed', () => {
    const ids = ISSUE_OPS.map((o) => o.id);
    for (const id of ['issues.select', 'issues.selection', 'issues.report', 'issues.exportField']) expect(ids).toContain(id);
    expect(ISSUE_OPS.find((o) => o.id === 'issues.exportField')!.surfaces).toContain('script');
    expect(ISSUE_OPS.find((o) => o.id === 'issues.select')!.effect).toBe('view');
    expect(ISSUE_OPS.find((o) => o.id === 'issues.selection')!.effect).toBe('read');
  });
});

describe('remembered choices', () => {
  it('keep the options and never a name, an issue or a reference', () => {
    const c = defaultChoice();
    c.name = 'Ana Garcia site walk'; c.nearIssue = 12; c.captions = { on: true, words: ['number', 'Field.Owner', 'not a word <b>'] };
    const s = JSON.stringify(storable(c));
    expect(s).not.toContain('Ana');
    expect(s).not.toContain('12"');
    expect(s).not.toContain('<b>');
    expect(CHOICE_PATH).toBe('issues.fieldExport.choice');
  });
  it('a project keeps its own options and its own title, under a key with a hash of the model name', () => {
    const a = projectChoicePath('fzk-haus.ifc');
    const b = projectChoicePath('process-plant.ifc');
    expect(a).not.toBe(b);
    expect(a).toMatch(/^issues\.fieldExport\.choice\.[0-9a-f]{8}$/);
    expect(a).not.toContain('fzk');
    const c = defaultChoice(); c.name = 'L2 walk'; c.nearIssue = 12;
    expect(projectStorable(c)['name']).toBe('L2 walk');
    expect(JSON.stringify(projectStorable(c))).not.toMatch(/12"|nearIssue/);
    expect(storable(c)['name']).toBeUndefined();
    expect(restoreChoice(projectStorable(c)).name).toBe('L2 walk');
    expect(restoreChoice(storable(c)).name).toBe('Field issues');
    c.name = 'Ana <b>x</b>';
    expect(projectStorable(c)['name']).toBeUndefined();
    expect(restoreChoice({ name: '<script>' }).name).toBe('Field issues');
  });
  it('the title of a new export is the model and the day, in plain characters', () => {
    expect(defaultTitle('fzk-haus.ifc', new Date(2026, 11, 10))).toBe('fzk-haus walk 2026-12-10');
    expect(defaultTitle('a.ifc, b.ifc', new Date(2026, 0, 2))).toBe('a walk 2026-01-02');
    expect(defaultTitle('', new Date(2026, 0, 2))).toBe('Field walk 2026-01-02');
    expect(fileBase(defaultTitle('fzk-haus.ifc', new Date(2026, 11, 10)))).toBe('fzk-haus-walk-2026-12-10');
  });
  it('restore over the defaults, and bad parts fall back', () => {
    const c = restoreChoice({ format: 'pdf', radius: 25, html: { panes: 'nonsense', nearbyRadius: 9999, gps: false }, pdf: { page: 'Letter' }, captions: { on: true, words: ['id'] } });
    expect(c.format).toBe('pdf');
    expect(c.radius).toBe(25);
    expect(c.html.panes).toBe('both');
    expect(c.html.nearbyRadius).toBe(25);
    expect(c.html.gps).toBe(false);
    expect(c.pdf.page).toBe('Letter');
    expect(c.captions).toEqual({ on: true, words: ['id'] });
    expect(restoreChoice(null)).toEqual(defaultChoice());
    expect(restoreChoice('x')).toEqual(defaultChoice());
  });
  it('round-trip', () => {
    const c: FieldChoice = { ...defaultChoice(), format: 'both', perLevel: true, radius: 30, sameLevel: false };
    const back = restoreChoice(JSON.parse(JSON.stringify(storable(c))));
    expect(back.format).toBe('both');
    expect(back.perLevel).toBe(true);
    expect(back.radius).toBe(30);
    expect(back.sameLevel).toBe(false);
  });
});

describe('which issues', () => {
  it('the selection when there is one, else what the list shows', () => {
    expect(defaultWhich(3)).toBe('selection');
    expect(defaultWhich(0)).toBe('filter');
    const pools = { selection: ['a'], filter: ['a', 'b'], open: ['a', 'b', 'c'], near: ['b'] };
    const c = defaultChoice();
    expect(chosenGuids({ ...c, which: 'selection' }, pools)).toEqual(['a']);
    expect(chosenGuids({ ...c, which: 'open' }, pools)).toEqual(['a', 'b', 'c']);
    expect(chosenGuids({ ...c, which: 'near' }, pools)).toEqual(['b']);
  });

  const scene = { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }, { id: 1, name: 'Deck', elevation: 4 }], elements: [], relations: [], byGlobalId: new Map() } as unknown as SceneModel;
  const mk = (n: number, level: string, x: number, status = 'Open'): FieldTopic => topic({ pinNumber: n, topicStatus: status, title: `I${n}`, pin: { position: [x, 0, level === 'Deck' ? 4.5 : 0.5] } }, { level: { name: level, elevation: level === 'Deck' ? 4 : 0, source: 'import' } });
  const ts = [mk(1, 'Grade', 0), mk(2, 'Grade', 6), mk(3, 'Deck', 3), mk(4, 'Grade', 60, 'Closed')];
  const src = { scene, issues: () => ({ topics: ts }), numberOf: (t: FieldTopic) => t.pinNumber ?? 0 } as unknown as OverheadSource;
  const field = (picked: string[], visible: string[]) => ({ picked: () => picked, visible: () => visible }) as never;
  it('selection, filter, open and all', () => {
    const f = field([ts[1]!.guid, ts[2]!.guid], [ts[0]!.guid, ts[1]!.guid, ts[3]!.guid]);
    expect(chooseIssues(src, f, {}).topics.map((t) => t.pinNumber)).toEqual([2, 3]);
    expect(chooseIssues(src, f, { which: 'filter' }).topics.map((t) => t.pinNumber)).toEqual([1, 2, 4]);
    expect(chooseIssues(src, f, { which: 'open' }).topics.map((t) => t.pinNumber)).toEqual([1, 2, 3]);
    expect(chooseIssues(src, f, { which: 'all' }).topics).toHaveLength(4);
    expect(chooseIssues(src, field([], [ts[0]!.guid]), {}).topics.map((t) => t.pinNumber)).toEqual([1]);
  });
  it('near issue N with a radius, on the same level or not', () => {
    const f = field([], []);
    expect(chooseIssues(src, f, { near: '#1', radius: 10 }).topics.map((t) => t.pinNumber)).toEqual([1, 2, 3]);
    expect(chooseIssues(src, f, { near: '#1', radius: 10, sameLevel: true }).topics.map((t) => t.pinNumber)).toEqual([1, 2]);
    expect(chooseIssues(src, f, { ids: ['3', '4'] }).topics.map((t) => t.pinNumber)).toEqual([3, 4]);
  });
});
