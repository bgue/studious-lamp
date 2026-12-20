// The properties panel and the layout of the exported HTML pages: the privacy filter, the embedded data, the markup, the starting layout.
import { describe, expect, it } from 'vitest';
import { buildOverhead, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml } from '../src/issues/overheadSvg';
import { DEFAULT_LAYOUT, MAX_DESC, MAX_SETS, parseLayout, pinDetail } from '../src/issues/overheadDetail';
import { LAYOUT_CSS, PANEL_MAX, PANEL_MIN, PANEL_SCRIPT, panelJson } from '../src/issues/overheadPanel';
import { buildPayload } from '../src/issues/overheadPayload';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import { topic } from './field-helpers-a';

const el = (id: number, ifcClass: string, b: [number, number, number, number, number, number]): ElementRecord =>
  ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass, name: `E${id}`, storey: null, color: [1, 1, 1, 1], bounds: b } as ElementRecord);
const sc = { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }], elements: [el(0, 'IfcSlab', [0, 0, -10, 20, 0.3, 0]), el(1, 'IfcPump', [4, 0.3, -4, 6, 2, -2])], relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map() } as unknown as SceneModel;

const planted = topic({
  pinNumber: 1, title: 'Leaking seal', topicType: 'Punch', priority: 'High', dueDate: '2027-01-15T00:00:00Z', stage: 'Commissioning',
  description: 'Seal on pump P-101 drips.', assignedTo: 'Jane Planted', creationAuthor: 'Author Planted', modifiedAuthor: 'Modifier Planted', modifiedDate: '2026-12-03T10:00:00Z',
  comments: [{ guid: 'c1', author: 'Commenter Planted', date: '2026-12-02T10:00:00Z', comment: 'See the photo' }] as never,
  pin: { position: [4.5, 3, 1.25] },
}, {
  level: { name: 'Grade', source: 'manual' },
  psets: {
    Field: { Specialty: 'Mechanical', Crew: 'Crew Planted', Inspector: 'Inspector Planted', 'Created by': 'Maker Planted', 'E-mail': 'mail@planted.example', Contact: 'Contact Planted', Phone: '555-0100', Done: false, Cost: 12.5, Note: 'ask boss@planted.example' },
    Access: { 'API key': 'KEY-PLANTED', Token: 'TOKEN-PLANTED', Password: 'PASS-PLANTED', Door: 'B' },
    Empty: { Blank: '' },
  },
});
const other = topic({ pinNumber: 2, title: 'Loose bolt', pin: { position: [8, 2, 0.5] } });
const outside = topic({ pinNumber: 3, title: 'Not in the subset', description: 'Description Elsewhere', assignedTo: 'Elsewhere Planted', pin: { position: [9, 2, 0.5] } });
const topics = [planted, other, outside] as FieldTopic[];
const mk = (people: boolean, list: FieldTopic[] = topics, isPrivate: OverheadSource['isPrivate'] = (s, p) => s === 'Field' && p === 'Crew'): OverheadSource =>
  ({ modelName: 'Plant.ifc', scene: sc, partition: null, box: null, issues: () => plainIssueSet(list, sc), isPrivate, people, numberOf: (t) => t.pinNumber ?? 0 });
const build = (people: boolean, detail = true, list: FieldTopic[] = topics) => buildOverhead(mk(people, list), { region: { kind: 'model' }, filter: true, grid: false, detail, date: new Date('2026-01-02T00:00:00Z') });
const PEOPLE = ['Jane Planted', 'Author Planted', 'Modifier Planted', 'Commenter Planted', 'Inspector Planted', 'Maker Planted', 'planted.example', 'Contact Planted', '555-0100'];
const SECRETS = ['KEY-PLANTED', 'TOKEN-PLANTED', 'PASS-PLANTED'];

describe('the detail of a pin', () => {
  const d = build(false).details![1]!;
  it('holds what the panel shows', () => {
    expect(d).toMatchObject({ lv: 'Grade', pos: 'x 4.5  y 3  z 1.25 m', de: 'Seal on pump P-101 drips.', du: '2027-01-15', mo: '2026-12-03', cr: '2026-12-01', sg: 'Commissioning' });
    expect(d.ps).toEqual([['Field', [['Specialty', 'Mechanical'], ['Done', 'No'], ['Cost', '12.5']]], ['Access', [['Door', 'B']]]]);
  });
  it('leaves empty sets and values out, and bounds long text', () => {
    expect(JSON.stringify(d)).not.toContain('Empty');
    const long = pinDetail(topic({ description: 'x'.repeat(MAX_DESC + 500) }), false, () => false);
    expect(long.de!.length).toBe(MAX_DESC);
    const many = pinDetail(topic({}, { psets: Object.fromEntries(Array.from({ length: MAX_SETS + 5 }, (_, i) => [`S${i}`, { k: 'v' }])) }), false, () => false);
    expect(many.ps!.length).toBe(MAX_SETS);
  });
});

describe('privacy of the panel data', () => {
  it('without people: no assignee, author, modifier, comment author, person property or e-mail', () => {
    const d = build(false);
    const text = JSON.stringify(d.details) + panelJson(d) + JSON.stringify(buildPayload(d, { panel: true, gps: false }));
    for (const w of [...PEOPLE, ...SECRETS, 'Crew']) expect(text).not.toContain(w);
    expect(d.details![1]).not.toHaveProperty('as');
    expect(d.details![1]).not.toHaveProperty('cb');
    expect(d.details![1]).not.toHaveProperty('mb');
    expect(JSON.stringify(d)).not.toContain('Commenter');
  });
  it('with people: the three people of the issue and person properties show, comment authors, private properties and secrets still never', () => {
    const d = build(true);
    expect(d.details![1]).toMatchObject({ as: 'Jane Planted', cb: 'Author Planted', mb: 'Modifier Planted' });
    // the panel reads what it shows from the public block; its own block holds only photo bytes
    const text = JSON.stringify(buildPayload(d, { panel: true, gps: false }));
    expect(panelJson(d)).toBe('');
    for (const w of ['Inspector Planted', 'Maker Planted', 'Contact Planted', 'Jane Planted', 'Author Planted', 'Modifier Planted']) expect(text).toContain(w);
    for (const w of ['Commenter Planted', 'Crew Planted', ...SECRETS]) expect(text).not.toContain(w);
  });
  it('the page embeds the panel data only for the issues of its subset', () => {
    const d = build(false, true, [planted, other] as FieldTopic[]);
    expect(Object.keys(d.details!)).toEqual(['1', '2']);
    const html = buildOverheadHtml(d, { layout: DEFAULT_LAYOUT });
    expect(html).not.toContain('Description Elsewhere');
    expect(html).not.toContain('Not in the subset');
    expect(html).toContain('Seal on pump P-101 drips.');
  });
  it('the whole page, without people, holds no person field and no secret', () => {
    const html = buildOverheadHtml(build(false), { layout: { panes: 'both', panel: 'open' } });
    for (const w of [...PEOPLE, ...SECRETS]) expect(html).not.toContain(w);
    expect(html).not.toMatch(/token|api[-_ ]?key|password/i);
  });
  it('no details without the request: the data and the page are as before', () => {
    const d = build(false, false);
    expect(d.details).toBeUndefined();
    expect(JSON.stringify(d)).not.toContain('Seal on pump');
    const html = buildOverheadHtml(d);
    expect(html).not.toContain('id="xo-pp"');
    expect(html).not.toContain('xo-lay');
  });
  it('a template-private property stays out of the panel even with people', () => {
    const d = buildOverhead(mk(true, topics, () => true), { region: { kind: 'model' }, filter: true, detail: true });
    expect(d.details![1]!.ps).toBeUndefined();
  });
});

describe('the panel markup', () => {
  const d = build(false);
  const closed = buildOverheadHtml(d);
  const open = buildOverheadHtml(d, { layout: { panes: 'both', panel: 'open' } });
  it('is a labelled aside with an edge tab, Previous, Next, Close and a place for the groups', () => {
    for (const id of ['xo-pp', 'xo-pp-tab', 'xo-pp-prev', 'xo-pp-next', 'xo-pp-x', 'xo-pp-h', 'xo-pp-c']) expect(closed).toContain(`id="${id}"`);
    expect(closed).toContain('id="xray-issues"'); // the panel's data
    expect(closed).not.toContain('id="xo-pp-data"'); // photo bytes only, and this page has no photos
    expect(closed).toContain('aria-label="Issue properties"');
    expect(closed).toContain('aria-label="Previous issue in the table order"');
    expect(closed).toContain('aria-label="Next issue in the table order"');
  });
  it('starts closed by default and open when asked; none leaves it out with its data', () => {
    expect(closed).toContain('class="xo-pp" id="xo-pp"');
    expect(closed).toContain('data-panel="closed"');
    expect(open).toContain('class="xo-pp open" id="xo-pp"');
    const none = buildOverheadHtml(d, { layout: { panes: 'both', panel: 'none' } });
    expect(none).not.toContain('id="xo-pp"');
    expect(none).not.toContain('Seal on pump');
  });
  it('has a layout bar with a label on every control', () => {
    expect(closed).toContain('role="toolbar" aria-label="Page layout"');
    for (const id of ['xo-t-plan', 'xo-t-pp', 'xo-t-reset']) expect(closed).toMatch(new RegExp(`<button type="button" id="${id}"[^>]*aria-label="[^"]+"`));
    expect(closed).not.toContain('id="xo-t-3d"'); // no 3D picture on this page
    expect(closed.match(/role="separator"[^>]*aria-label="[^"]+"/g)!.length).toBe(1);
  });
  it('is narrow: 300 px by default, 240 to 480 px', () => {
    expect(LAYOUT_CSS).toContain('var(--pw,300px)');
    expect([PANEL_MIN, PANEL_MAX]).toEqual([240, 480]);
    expect(PANEL_SCRIPT).toContain('cl(j.w,240,480');
    expect(open).toContain('aria-valuemin="240" aria-valuemax="480"');
  });
  it('stacks on a phone with the panel as a bottom sheet', () => {
    expect(LAYOUT_CSS).toMatch(/@media \(max-width:700px\)\{[\s\S]*\.xo-pane\{flex-direction:column/);
    expect(LAYOUT_CSS).toMatch(/\.xo-pp,\.xo-pp\.open\{position:fixed;left:0;right:0;bottom:0/);
  });
  it('its script is plain JavaScript, wraps storage in try/catch, handles Escape, arrows and brackets, and reaches nothing outside', () => {
    expect(() => new Function(PANEL_SCRIPT)).not.toThrow();
    expect(PANEL_SCRIPT).toMatch(/try\{var j=JSON\.parse\(localStorage\.getItem\(key\)\)/);
    expect(PANEL_SCRIPT).toMatch(/try\{localStorage\.setItem/);
    for (const k of ["'Escape'", "'ArrowLeft'", "'ArrowRight'", "'['", "']'"]) expect(PANEL_SCRIPT).toContain(k);
    expect(PANEL_SCRIPT).not.toMatch(/innerHTML|fetch\(|XMLHttpRequest|sendBeacon|WebSocket|https?:/);
  });
  it('escapes the data so that it cannot end the script block', () => {
    const t = topic({ pinNumber: 1, title: 'x', description: '</script><b>', pin: { position: [1, 1, 1] } });
    const html = buildOverheadHtml(build(false, true, [t as FieldTopic]));
    const block = /<script type="application\/json" id="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(html)![1]!;
    expect(block).not.toContain('</script');
    expect(JSON.parse(block).issues[0].description).toBe('</script><b>');
  });
  it('picks the starting panes: the plan only when the page has no 3D picture', () => {
    expect(buildOverheadHtml(d, { layout: { panes: '3d', panel: 'closed' } })).toContain('data-panes="plan"');
    expect(buildOverheadHtml(d, { layout: { panes: '3d', panel: 'closed' } })).not.toContain('id="xo-c-plan" hidden');
  });
  it('with a 3D picture: both cells, a divider between, and the start in panes', () => {
    const IMG = 'data:image/webp;base64,UklGRg==';
    const shots = { area: { src: IMG, w: 640, h: 400, pins: [[1, 0.2, 0.3]] as Array<[number, number, number]> } };
    const both = buildOverheadHtml(d, { shots });
    expect(both).toContain('id="xo-t-3d"');
    expect(both).toContain('id="xo-dv1"');
    expect(both).not.toMatch(/id="xo-c-(plan|3d)"[^>]* hidden/);
    expect(buildOverheadHtml(d, { shots, layout: { panes: 'plan', panel: 'closed' } })).toMatch(/id="xo-c-3d" hidden/);
    expect(buildOverheadHtml(d, { shots, layout: { panes: '3d', panel: 'closed' } })).toMatch(/id="xo-c-plan" hidden/);
    expect(buildOverheadHtml(d, { shots, layout: { panes: 'both', panel: 'none' } })).not.toContain('id="xo-pp-data"');
  });
});

describe('layout parameters', () => {
  it('default to both and closed', () => {
    expect(parseLayout({})).toEqual({ panes: 'both', panel: 'closed' });
    expect(DEFAULT_LAYOUT).toEqual({ panes: 'both', panel: 'closed' });
  });
  it('take every allowed value', () => {
    for (const panes of ['both', 'plan', '3d'] as const) for (const panel of ['open', 'closed', 'none'] as const) expect(parseLayout({ panes, panel })).toEqual({ panes, panel });
  });
  it('refuse the rest, saying what is allowed', () => {
    expect(() => parseLayout({ panes: 'side' })).toThrow(/panes: both, plan, 3d/);
    expect(() => parseLayout({ panel: 'shut' })).toThrow(/panel: open, closed, none/);
    expect(() => parseLayout({ panel: true })).toThrow(/panel/);
    expect(() => parseLayout({ panes: 3 })).toThrow(/panes/);
    expect(() => parseLayout({ panes: 'BOTH' })).toThrow(/panes/);
  });
});
