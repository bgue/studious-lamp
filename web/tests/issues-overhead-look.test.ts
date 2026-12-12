// The look of the overhead export: the five styles of the plan (solid, ghost, xray, glow, cutaway), the choice word, the cut, the SVG
// of each look (well-formed, nothing external, anchored elements stressed, light pins and text on the dark looks), the page and the GPS page,
// the 3D pictures' session (a fake viewer: the mode is put on, the focus follows the issue, the way back is taken), the operator's params,
// and the command line on Process-Plant.
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { registerBuiltinOps } from '../src/ops/builtin';
import { createRegistry } from '../src/ops/registry';
import { buildOverhead, plainIssueSet } from '../src/issues/overheadModel';
import type { OverheadData, OverheadSource } from '../src/issues/overheadModel';
import { buildOverheadHtml, buildOverheadSvg, mapContent } from '../src/issues/overheadSvg';
import { CUT_ABOVE, LEVEL_CUT, LOOKS, cutHeight, isDark, issueCutZ, lookNote, lookOfMode, modeOfLook, paintOf, parseLook, resolveLook, themeOf, tone } from '../src/issues/overheadLook';
import type { Look } from '../src/issues/overheadLook';
import { renderShots, tightFrame } from '../src/issues/overheadShotsUi';
import type { LookSession, ShotEnv } from '../src/issues/overheadShotsUi';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { ElementRecord, SceneModel } from '../src/types';
import { modelIfc, wasmPath } from './ifcsave-helpers';
import { topic } from './field-helpers-a';
import { MODES } from '../src/ui/topBar';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 240000 });

const el = (id: number, ifcClass: string, b: [number, number, number, number, number, number]): ElementRecord =>
  ({ id, globalId: `G${String(id).padStart(21, '0')}`, ifcClass, name: `E${id}`, storey: null, color: [0.6, 0.7, 0.9, 1], bounds: b } as ElementRecord);
const vb = (x0: number, y0: number, z0: number, x1: number, y1: number, z1: number): [number, number, number, number, number, number] => [x0, z0, -y1, x1, z1, -y0];

const ELEMENTS = [
  el(0, 'IfcSlab', vb(0, 0, -0.3, 40, 20, 0)),
  el(1, 'IfcWall', vb(0, 0, 0, 40, 0.3, 4)),
  el(2, 'IfcWall', vb(0, 19.7, 0, 40, 20, 4)),
  el(3, 'IfcPump', vb(10, 8, 0, 12, 10, 1.5)),
  el(4, 'IfcSlab', vb(0, 0, 8, 40, 20, 8.4)), // a deck high above the issues
  el(5, 'IfcColumn', vb(30, 8, 8, 31, 9, 12)), // starts above the cut
];
const SC = {
  schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }], elements: ELEMENTS,
  relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(ELEMENTS.map((e) => [e.globalId, e.id])),
} as unknown as SceneModel;

const pinTopic = (n: number, x: number, y: number, z: number, elementGuid?: string): FieldTopic =>
  topic({ pinNumber: n, title: `Issue ${n}`, topicType: n % 2 ? 'Punch' : 'RFI', pin: { position: [x, y, z], ...(elementGuid ? { elementGuid } : {}) } });

const TOPICS = [pinTopic(1, 11, 9, 1, ELEMENTS[3]!.globalId), pinTopic(2, 25, 5, 0.5), pinTopic(3, 5, 15, 2, ELEMENTS[1]!.globalId)];

function source(): OverheadSource {
  return { modelName: 'Plant.ifc', scene: SC, partition: null, box: null, issues: () => plainIssueSet(TOPICS, SC), isPrivate: () => false, people: false, numberOf: (t) => t.pinNumber ?? 0 };
}
const build = (look: Look, cut?: number): OverheadData => buildOverhead(source(), { region: { kind: 'model' }, filter: false, grid: false, look, ...(cut !== undefined ? { cut } : {}), date: new Date('2026-01-02T00:00:00Z') });

const noExternal = (s: string): void => {
  expect(s.replace(/xmlns="http:\/\/www\.w3\.org\/2000\/svg"/g, '').replace(/url\(#xo-gl[ps]\)/g, '')).not.toMatch(/https?:|\/\/[a-z]|href=|src=|url\(|@import|<link|<script[^>]*src|<img|<use\b|<image\b|<iframe/i);
};
const lum = (hex: string): number => { const n = parseInt(hex.slice(1), 16); return (0.2126 * ((n >> 16) & 255) + 0.7152 * ((n >> 8) & 255) + 0.0722 * (n & 255)) / 255; };

// a two-storey building: a slab and two walls on each level, an issue on each, and a roof
const STOREYS = [{ id: 0, name: 'Ground', elevation: 0 }, { id: 1, name: 'First', elevation: 3 }];
const FLOORS = [
  el(0, 'IfcSlab', vb(0, 0, -0.3, 20, 10, 0)), el(1, 'IfcWall', vb(0, 0, 0, 20, 0.3, 3)), el(2, 'IfcWall', vb(0, 9.7, 0, 20, 10, 3)),
  el(3, 'IfcSlab', vb(0, 0, 2.8, 20, 10, 3)), el(4, 'IfcWall', vb(0, 0, 3, 20, 0.3, 6)), el(5, 'IfcWall', vb(0, 9.7, 3, 20, 10, 6)),
  el(6, 'IfcRoof', vb(0, 0, 6, 20, 10, 6.5)),
];
const SC2 = { ...SC, storeys: STOREYS, elements: FLOORS, byGlobalId: new Map(FLOORS.map((e) => [e.globalId, e.id])) } as unknown as SceneModel;
const TOP2 = [pinTopic(1, 5, 5, 0.5), pinTopic(2, 15, 5, 3.6)];
const twoLevels = (look: Look = 'cutaway'): OverheadData => buildOverhead({ ...source(), scene: SC2, issues: () => plainIssueSet(TOP2, SC2) }, { region: { kind: 'model' }, filter: false, grid: false, look, date: new Date('2026-01-02T00:00:00Z') });

describe('the cut of each issue and the plan of each level', () => {
  it('cuts an issue LEVEL_CUT above its own floor, never under its pin, and CUT_ABOVE over the pin without a level', () => {
    expect(issueCutZ(0.5, 0)).toBe(LEVEL_CUT);
    expect(issueCutZ(3.6, 3)).toBe(3 + LEVEL_CUT);
    expect(issueCutZ(5, 3)).toBe(5.3);
    expect(issueCutZ(2, undefined)).toBe(2 + CUT_ABOVE);
  });
  it('gives each pin its level floor, and a plan per level with only that level (floor slab, walls; no roof, no other level)', () => {
    const d = twoLevels();
    expect(d.pinLevelZ).toEqual({ 1: 0, 2: 3 });
    expect(d.levels?.map((l) => [l.level, l.z, l.pins])).toEqual([['Ground', 0, [1]], ['First', 3, [2]]]);
    expect(d.levels![0]!.cutZ).toBe(LEVEL_CUT);
    expect(d.levels![1]!.cutZ).toBe(3 + LEVEL_CUT);
    const count = (i: number): number => d.levels![i]!.shapes.groups.reduce((a, g) => a + g.count, 0);
    expect(count(0)).toBe(3); // slab + two walls: not the first floor, not the roof
    expect(count(1)).toBe(3);
    expect(d.shapes).toBe(d.levels![0]!.shapes);
  });
  it('draws the levels as groups, the first shown, and switches to the level of the selected pin by the page style alone', () => {
    const svg = buildOverheadSvg(twoLevels());
    expect(svg).toContain('class="xo-lv" data-lv="0"');
    expect(svg).toMatch(/class="xo-lv" data-lv="1"[^>]* display="none"/);
    expect(svg).toContain(':root:has(.xo-pin.sel[data-lv="1"]) .xo-lv[data-lv="1"]{display:inline}');
    expect(svg).toMatch(/id="xo-p2"[^>]*data-lv="1"|data-lv="1"[^>]*id="xo-p2"/);
  });
  it('paints walls dark and slabs pale in the cutaway, the elements of the issues outlined', () => {
    const d = twoLevels();
    const wall = d.levels![0]!.shapes.groups.find((g) => g.kind === 1)!;
    const slab = d.levels![0]!.shapes.groups.find((g) => g.kind === 0)!;
    expect(lum(paintOf(wall, 'cutaway').fill)).toBeLessThan(0.3);
    expect(lum(paintOf(slab, 'cutaway').fill)).toBeGreaterThan(0.85);
    expect(paintOf({ ...wall, anchor: true }, 'cutaway').stroke).toBe('#d4261f');
    // slabs are painted before walls, whatever their height
    const order = d.levels![1]!.shapes.groups.map((g) => g.kind);
    expect(order.indexOf(0)).toBeLessThan(order.indexOf(1));
  });
  it('without storeys, or with an explicit cut height, the plan is the one cut for the whole page', () => {
    expect(build('cutaway').levels).toBeUndefined();
    const explicit = buildOverhead({ ...source(), scene: SC2, issues: () => plainIssueSet(TOP2, SC2) }, { region: { kind: 'model' }, filter: false, grid: false, look: 'cutaway', cut: 100, date: new Date('2026-01-02T00:00:00Z') });
    expect(explicit.levels).toBeUndefined();
    expect(twoLevels('solid').levels).toBeUndefined();
  });
});

describe('look words', () => {
  it('parses the choice, with radiograph as x-ray, and says what is wrong', () => {
    expect(parseLook(undefined)).toBe('current');
    expect(parseLook('Ghost')).toBe('ghost');
    expect(parseLook('radiograph')).toBe('xray');
    expect(parseLook('x-ray')).toBe('xray');
    expect(() => parseLook('neon')).toThrow(/not a look/);
    for (const l of LOOKS) expect(parseLook(l)).toBe(l);
  });
  it('maps the top-bar modes and back, and current takes the mode', () => {
    // See-through has no overhead look of its own (the overhead pictures are the five looks): it reads as Solid
    for (const m of MODES) expect(modeOfLook(lookOfMode(m.id))).toBe(m.id);
    expect(lookOfMode('seethrough')).toBe('seethrough');
    expect(parseLook('See-through')).toBe('seethrough');
    expect(parseLook('see through')).toBe('seethrough');
    expect(isDark('seethrough')).toBe(false);
    expect(lookNote('seethrough', null)).toMatch(/^See-through/);
    const g = { band: 3, fill: '#c0504d', stroke: '#802020', alpha: 1 };
    expect(paintOf({ ...g, faded: true }, 'seethrough', { opacity: 0.2, desaturate: 0.8 })).toMatchObject({ fillOpacity: 0.2 });
    expect(paintOf({ ...g, faded: true, anchor: true }, 'seethrough')).toMatchObject({ fillOpacity: 1, fill: '#c0504d' });
    expect(paintOf(g, 'seethrough')).toMatchObject({ fillOpacity: 1, fill: '#c0504d' });
    expect(lookOfMode(null)).toBe('solid');
    expect(resolveLook('current', 'glow')).toBe('glow');
    expect(resolveLook('current', null)).toBe('solid');
    expect(resolveLook('xray', 'glow')).toBe('xray');
  });
  it('cuts 1.5 m above the highest issue unless a height is given', () => {
    expect(cutHeight([1, 3, 2])).toBe(3 + CUT_ABOVE);
    expect(cutHeight([1, 3], 10)).toBe(10);
    expect(cutHeight([])).toBeNull();
    expect(lookNote('solid', null)).toBe('');
    expect(lookNote('cutaway', 4.5)).toContain('4.5');
  });
  it('mixes colours', () => {
    expect(tone('#000000', '#ffffff', 0.5)).toBe('#808080');
    expect(tone('#102030', '#ffffff', 0)).toBe('#102030');
  });
});

describe('the data of a look', () => {
  it('marks the anchored elements and only the cutaway cuts', () => {
    const solid = build('solid');
    expect(solid.anchored).toBe(0); // not looked up where nothing needs it
    const ghost = build('ghost');
    expect(ghost.anchored).toBe(2);
    expect(ghost.shapes.groups.some((g) => g.anchor)).toBe(true);
    const all = ghost.footStats.input;
    const cut = build('cutaway');
    expect(cut.cutZ).toBe(2 + CUT_ABOVE);
    expect(cut.footStats.input).toBe(all - 2); // the deck and the column start above the cut
    expect(build('cutaway', 100).footStats.input).toBe(all);
    expect(build('cutaway', -0.1).footStats.input).toBeLessThan(all - 2);
    expect(build('xray').cutZ).toBeNull();
  });
});

describe('SVG of each look', () => {
  for (const look of LOOKS) {
    it(`${look}: well-formed, self-contained, with the title block line and the pins`, () => {
      const svg = buildOverheadSvg(build(look));
      expect(svg.startsWith('<?xml')).toBe(true);
      noExternal(svg);
      expect(svg).toContain('id="xo-p1"');
      expect((svg.match(/<svg/g) ?? []).length).toBe(2);
      expect(svg.includes('>Look<')).toBe(look !== 'solid');
      expect(svg.includes('feGaussianBlur')).toBe(look === 'glow');
      expect(svg.includes('mix-blend-mode')).toBe(isDark(look));
      expect(svg.length).toBeLessThan(20000);
    });
  }
  it('solid is today\'s plan', () => {
    const svg = buildOverheadSvg(build('solid'));
    expect(svg).toContain('.xo-bg{fill:#fff}');
    expect(svg).not.toContain('xo-f-a');
  });
  it('ghost: pale translucent fills, the anchored elements solid and painted last', () => {
    const d = build('ghost');
    const svg = buildOverheadSvg(d);
    const paths = [...svg.matchAll(/<path class="(xo-f[^"]*)"([^>]*)>/g)];
    const anchored = paths.filter((m) => m[1]!.includes('xo-f-a'));
    const rest = paths.filter((m) => !m[1]!.includes('xo-f-a'));
    expect(anchored.length).toBeGreaterThan(0);
    for (const m of rest) expect(m[2]).toMatch(/fill-opacity="0\.(1|2)"/);
    for (const m of anchored) expect(m[2]).not.toContain('fill-opacity');
    expect(paths.indexOf(anchored[0]!)).toBeGreaterThan(paths.indexOf(rest[rest.length - 1]!));
    expect(svg).toContain('.xo-bg{fill:#fff}');
  });
  it('xray: dark ground, outlines only, anchored brighter', () => {
    const svg = buildOverheadSvg(build('xray'));
    expect(svg).toContain('.xo-bg{fill:#0b1118}');
    const plain = [...svg.matchAll(/<path class="xo-f(?: xo-f-grade)?" fill="none"[^>]*>/g)];
    expect(plain.length).toBeGreaterThan(0);
    for (const m of plain) expect(Number(/stroke-opacity="([\d.]+)"/.exec(m[0])?.[1] ?? 1)).toBeLessThan(0.3);
    const a = /<path class="xo-f xo-f-a"[^>]*>/.exec(svg)![0];
    expect(a).toMatch(/stroke-opacity="0\.95"/);
    expect(a).not.toContain('fill="none"');
  });
  it('glow: dark ground, a blur group round the anchored elements and glowing pins', () => {
    const svg = buildOverheadSvg(build('glow'));
    expect(svg).toContain('.xo-bg{fill:#0b1118}');
    expect(svg).toMatch(/<filter id="xo-gls"[^>]*><feGaussianBlur[^>]*stdDeviation="[\d.]+"/);
    expect(svg).toMatch(/<filter id="xo-glp"/);
    expect(svg).toMatch(/<g class="xo-glowg" filter="url\(#xo-gls\)"><path class="xo-f xo-f-a"/);
    expect((svg.match(/filter="url\(#xo-glp\)"/g) ?? []).length).toBe(3);
  });
  it('a live plan (no scale known) glows with wide strokes instead of the blur on shapes', () => {
    const live = mapContent(build('glow'), 0, true);
    expect(live).toContain('xo-halo');
    expect(live).not.toContain('xo-gls');
    expect(live).toContain('xo-glp');
  });
  it('cutaway draws fewer shapes than the solid plan and says where it cuts', () => {
    const cut = buildOverheadSvg(build('cutaway'));
    expect(cut).toContain('Cutaway: cut just above the level of each issue (the highest at z = 3.5 m)');
    expect((cut.match(/<path class="xo-f/g) ?? []).length).toBeLessThanOrEqual((buildOverheadSvg(build('solid')).match(/<path class="xo-f/g) ?? []).length);
  });
  it('the dark looks keep pins, labels, legend, scale and north readable (light on dark)', () => {
    for (const look of ['xray', 'glow'] as const) {
      const th = themeOf(look);
      expect(th.dark).toBe(true);
      for (const c of [th.title, th.meta, th.key, th.small, th.leg, th.scale, th.pinStroke, th.north, th.gridLbl, th.unitLbl, th.cellLbl]) expect(lum(c)).toBeGreaterThan(0.45);
      for (const c of [th.bg, th.frame, th.halo, th.lblStroke]) expect(lum(c)).toBeLessThan(0.12);
      const svg = buildOverheadSvg(build(look));
      expect(svg).toContain(`.xo-pin circle{stroke:${th.pinStroke}`);
      expect(svg).toContain(`.xo-title{font:700 19px system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;fill:${th.title}}`);
      expect(svg).toContain(`stroke="${th.scale}" stroke-width="1.4"`); // the scale bar
      expect(svg).toContain(`<path d="M0 -17L7 10L0 5L-7 10z" fill="${th.north}"/>`);
      expect(svg).toContain(`fill="${th.halo}" fill-opacity="${th.haloOpacity}"`); // the pin's disc is dark
      expect(svg).toMatch(/<circle cx="7" cy="-4" r="6" fill="[^"]+" stroke="#f4f7fb"/);
    }
    const light = buildOverheadSvg(build('ghost'));
    expect(light).toContain('.xo-pin circle{stroke:#10151c');
  });
  it('anchored paint is brighter than the rest in every look but solid and cutaway', () => {
    const g = { fill: '#6688aa', stroke: '#334455', alpha: 1, band: 4 };
    for (const look of ['ghost', 'xray', 'glow'] as const) {
      expect(paintOf({ ...g, anchor: true }, look).strokeOpacity).toBeGreaterThan(paintOf({ ...g, anchor: false }, look).strokeOpacity);
      expect(paintOf({ ...g, anchor: true }, look).strokeWidth).toBeGreaterThan(paintOf({ ...g, anchor: false }, look).strokeWidth);
    }
    expect(paintOf({ ...g, anchor: true }, 'solid')).toEqual(paintOf({ ...g, anchor: false }, 'solid'));
  });
  it('stays small: the plant-sized plan costs about the same in every look (shapes are shared per group)', () => {
    const a = buildOverheadSvg(build('solid')).length;
    for (const look of ['ghost', 'xray', 'glow'] as const) expect(buildOverheadSvg(build(look)).length).toBeLessThan(a * 1.5);
  });
});

describe('HTML of each look', () => {
  for (const look of ['ghost', 'xray', 'glow', 'cutaway'] as const) {
    it(`${look}: the page and the table, nothing external; dark looks put the plan on a dark card`, () => {
      const html = buildOverheadHtml(build(look));
      noExternal(html);
      expect(html).toContain('<table id="xo-table"');
      expect(html.includes('.plan{background:#0b1118')).toBe(isDark(look));
    });
  }
  it('the GPS page follows the look and stays self-contained', () => {
    const d = { ...build('glow'), geo: { lat: 52, lon: 4, rotation: 0, scale: 1, shift: [0, 0] as [number, number], source: 'test', status: 'Test' } } as unknown as OverheadData;
    const html = buildOverheadHtml(d, { gps: true });
    expect(html).toContain('.xg-map{background:#0b1118');
    expect(html).toContain('feGaussianBlur');
    expect(html).toContain('xo-halo');
    expect(html).toContain("default-src 'none'");
    const urls = [...html.matchAll(/https?:\/\/[^\s"'<>)]+/g)].map((m) => m[0]).filter((u) => !u.startsWith('http://www.w3.org/') && !u.startsWith('https://www.google.com/maps/dir/') && !u.startsWith('https://maps.apple.com/'));
    expect(urls).toEqual([]);
  });
});

describe('the 3D pictures follow the look', () => {
  /** A fake viewer: the canvas is a stub, `beginLook` records what the session did. */
  function fakeEnv(log: string[], session: boolean | 'fail' = true): ShotEnv {
    return {
      renderer: { camera: { fov: 50 }, controls: {}, canvas: null } as never, // the first render throws on this stub, after the session began
      shift: () => [0, 0, 0],
      hideLayers: () => undefined,
      issueView: () => ({ camera: null, element: null, pin: null }),
      ...(session ? { beginLook: (look: Look): LookSession | null => { log.push(`begin ${look}`); return session === 'fail' ? null : { focus: (g) => log.push(`focus ${g.join(',')}`), end: () => log.push('end') }; } } : {}),
    };
  }
  it('puts the mode on, focuses the issues, and ends the session even when the render fails', async () => {
    const log: string[] = [];
    const d = build('glow');
    // the renderer is absent, so the area render throws: the session still ends
    await expect(renderShots(fakeEnv(log), d, { look: 'glow', area: true, areaCamera: 'frame', perIssue: false }, 1000, () => undefined)).rejects.toThrow();
    expect(log[0]).toBe('begin glow');
    expect(log[1]).toMatch(/^focus .+,.+,.+$/); // the area picture focuses every issue
    expect(log[log.length - 1]).toBe('end');
  });
  it('changes nothing when the look is null (the current mode) or the viewer cannot', async () => {
    const log: string[] = [];
    const d = build('solid');
    await expect(renderShots(fakeEnv(log), d, { look: null, area: true, areaCamera: 'frame', perIssue: false }, 1000, () => undefined)).rejects.toThrow();
    expect(log).toEqual([]);
    await expect(renderShots(fakeEnv(log, 'fail'), d, { look: 'ghost', area: true, areaCamera: 'frame', perIssue: false }, 1000, () => undefined)).rejects.toThrow();
    expect(log).toEqual(['begin ghost']);
  });
});

describe('operator issues.overhead look', () => {
  const reg = createRegistry();
  registerBuiltinOps(reg);

  it('lists look and cut in its schema', () => {
    const op = reg.get('issues.overhead')!;
    const props = (op.params as { properties: Record<string, { enum?: string[] }> }).properties;
    expect(props['look']!.enum).toEqual(['current', 'solid', 'ghost', 'xray', 'glow', 'cutaway', 'seethrough']);
    expect(props['cut']).toBeTruthy();
  });
});

describe('xray run issues.overhead --param look=...', () => {
  const dir = mkdtempSync(join(tmpdir(), 'xray-look-cli-'));
  afterAll(() => rmSync(dir, { recursive: true, force: true }));
  const cli = async (argv: string[]): Promise<{ code: number; out: string; err: string; json: { ok?: boolean; value?: Record<string, unknown>; error?: { message: string } } | null }> => {
    let out = '';
    let err = '';
    const code = (await run(argv, { out: (s: string) => (out += `${s}\n`), err: (s: string) => (err += `${s}\n`) })) as number;
    let json = null;
    try { json = JSON.parse(out); } catch { /* text */ }
    return { code, out, err, json };
  };
  it('imports the punch list, then writes xray, glow and cutaway; a bad look is refused', async () => {
    const imp = await cli(['run', 'issues.import', '--param', `file=${join(__dirname, '../public/samples/process-plant-punch.json')}`, '--out', `${dir}/`, modelIfc('Process-Plant.ifc')]);
    expect(imp.code).toBe(0);
    const bcf = join(dir, 'issues.bcfzip');
    const sizes: Record<string, number> = {};
    for (const look of ['solid', 'xray', 'glow', 'cutaway']) {
      const out = join(dir, `${look}.svg`);
      const r = await cli(['run', 'issues.overhead', '--param', 'format=svg', '--param', `look=${look}`, '--issues', bcf, '--out', out, modelIfc('Process-Plant.ifc'), '--json']);
      expect(r.code).toBe(0);
      expect(r.json?.value?.['look']).toBe(look);
      const svg = readFileSync(out, 'utf8');
      noExternal(svg);
      sizes[look] = svg.length;
      if (look === 'xray' || look === 'glow') expect(svg).toContain('.xo-bg{fill:#0b1118}');
      if (look === 'glow') expect(svg).toContain('feGaussianBlur');
      if (look === 'cutaway') expect(svg).toContain('Cutaway: cut just above the level of each issue');
    }
    expect(sizes['xray']!).toBeLessThan(sizes['solid']! * 1.3);
    expect(sizes['glow']!).toBeLessThan(sizes['solid']! * 1.3);
    const bad = await cli(['run', 'issues.overhead', '--param', 'look=neon', '--issues', bcf, '--out', join(dir, 'x.svg'), modelIfc('Process-Plant.ifc'), '--json']);
    expect(bad.code).not.toBe(0);
    const worse = await cli(['run', 'issues.overhead', '--param', 'look=cutaway', '--param', 'cut=abc', '--issues', bcf, '--out', join(dir, 'x.svg'), modelIfc('Process-Plant.ifc'), '--json']);
    expect(worse.code).not.toBe(0);
    const cutLow = await cli(['run', 'issues.overhead', '--param', 'look=cutaway', '--param', 'cut=1', '--issues', bcf, '--out', join(dir, 'low.svg'), modelIfc('Process-Plant.ifc'), '--json']);
    expect(cutLow.code).toBe(0);
    expect(readFileSync(join(dir, 'low.svg'), 'utf8').length).toBeLessThan(sizes['cutaway']!);
  });
});

describe('the area picture frame', () => {
  it('fills the picture with the region box at the 3/4 angle', async () => {
    const { PerspectiveCamera } = await import('three');
    const box: [number, number, number, number, number, number] = [-50, 0, -30, 50, 12, 30];
    const f = tightFrame(box, 45, 1.6, [0.62, 0.5, 0.78], 0.9);
    const cam = new PerspectiveCamera(45, 1.6, 0.1, 5000);
    cam.position.set(...f.position);
    cam.lookAt(...f.target);
    cam.updateMatrixWorld();
    cam.updateProjectionMatrix();
    let x0 = 9; let x1 = -9; let y0 = 9; let y1 = -9;
    for (const x of [box[0], box[3]]) for (const y of [box[1], box[4]]) for (const z of [box[2], box[5]]) {
      const v = { x, y, z };
      const p = new (await import('three')).Vector3(v.x, v.y, v.z).project(cam);
      x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y);
    }
    const half = Math.max((x1 - x0) / 2, (y1 - y0) / 2);
    expect(half).toBeGreaterThan(0.85);
    expect(half).toBeLessThan(0.95);
    expect(Math.abs((x0 + x1) / 2)).toBeLessThan(0.05);
    expect(Math.abs((y0 + y1) / 2)).toBeLessThan(0.05);
  });
});
