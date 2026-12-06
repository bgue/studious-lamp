// Export to Blender: the generator on every built-in look, the Python it writes (syntax, the settings dict), the coordinate conversion, the cap on
// GlobalId lists, privacy, determinism; the operator view.exportBlender (parameters, gate, headless run) and the CLI.
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { BUILTIN_PRESETS } from '../src/presets/builtin';
import { PALETTE_TABLE } from '../src/imaging/maths';
import { buildBlenderExport, classInfos } from '../src/export/blenderExport';
import { DEFAULT_EXPORT_OPTIONS, generateBlenderScript, projectBox, pyLiteral, threeQuarterCamera, toBlenderDir, toBlenderPoint } from '../src/export/blenderScript';
import type { BlenderSceneInput } from '../src/export/blenderScript';
import { defaultStyleDoc, lookOf, resolveStyle } from '../src/export/blenderStyle';
import { ghostOpacity } from '../src/export/blenderScript';
import { opRegistry } from '../src/ops/default';
import { registerBuiltinOps } from '../src/ops/builtin';
import { createServices } from '../src/ops/services';
import type { OpContext } from '../src/ops/types';
import type { ElementRecord, SceneModel } from '../src/types';
import { FZK_PATH } from './ledger-replay-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 240000 });

const hasPython = spawnSync('python3', ['-c', 'print(1)']).status === 0;
const dir = mkdtempSync(join(tmpdir(), 'xray-blender-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));

function el(id: number, cls: string, box: [number, number, number, number, number, number], color: [number, number, number, number] = [0.7, 0.7, 0.72, 1], material = ''): ElementRecord {
  return { id, globalId: `${String(id).padStart(4, '0')}abcdefghijklmnopqr`, ifcClass: cls, storey: null, color, bounds: box, material, name: `n${id}` };
}

const scene: SceneModel = (() => {
  const elements = [
    el(0, 'IfcSlab', [-10, -0.3, -10, 10, 0, 10], [0.6, 0.6, 0.62, 1], 'Concrete'),
    el(1, 'IfcWall', [-10, 0, -10, -9.8, 3, 10], [0.9, 0.9, 0.85, 1], 'Brick'),
    el(2, 'IfcPipeSegment', [0, 1, 0, 4, 1.2, 0.2], [0.8, 0.3, 0.1, 1], 'Steel'),
    el(3, 'IfcPipeFitting', [4, 1, 0, 4.3, 1.3, 0.3], [0.8, 0.3, 0.1, 1], 'Steel'),
  ];
  return {
    schema: 'xray-model/1', units: 'm', originShift: [10, 20, 30], storeys: [], elements,
    relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])),
  } as SceneModel;
})();

const DATE = new Date('2026-12-06T10:00:00Z');
const gen = (preset: string, o: Record<string, unknown> = {}) => buildBlenderExport({ scene, request: { preset, ...o }, now: DATE, modelName: 'test.ifc' });

/** The three data dicts of a script, read by Python itself (ast.literal_eval), as JSON. */
function dicts(text: string): { STYLE: any; ELEMENTS: any; SCENE: any } {
  const file = join(dir, `s${Math.random().toString(36).slice(2)}.py`);
  writeFileSync(file, text);
  const code = [
    'import ast, json, sys',
    'tree = ast.parse(open(sys.argv[1]).read())',
    'out = {}',
    'for n in tree.body:',
    '    if isinstance(n, ast.Assign) and n.targets[0].id in ("STYLE", "ELEMENTS", "SCENE"):',
    '        out[n.targets[0].id] = ast.literal_eval(n.value)',
    'print(json.dumps(out))',
  ].join('\n');
  const r = spawnSync('python3', ['-I', '-c', code, file], { encoding: 'utf8' });
  expect(r.status, r.stderr).toBe(0);
  return JSON.parse(r.stdout);
}

describe('pyLiteral', () => {
  it('writes Python literals', () => {
    expect(pyLiteral({ a: true, b: null, c: [1, 2.5], d: 'x"y', e: {} })).toContain('"a": True');
    expect(pyLiteral(null)).toBe('None');
    expect(pyLiteral([1, 2, 3])).toBe('[1, 2, 3]');
    expect(pyLiteral('a\\b"c\n')).toBe('"a\\\\b\\"c\\n"');
    expect(pyLiteral(1.23456789)).toBe('1.234568');
  });
});

describe('style resolution', () => {
  it('names the look of the built-in presets as the top bar does', () => {
    const look = (id: string) => lookOf(resolveStyle({ preset: BUILTIN_PRESETS.find((p) => p.id === id)! }));
    expect(look('solid')).toBe('solid');
    expect(look('plain')).toBe('solid');
    expect(look('coordination')).toBe('ghost');
    expect(look('radiograph')).toBe('radiograph');
    expect(look('mri-scan')).toBe('mri');
    expect(look('focus-glow')).toBe('glow');
    expect(look('peel-only')).toBe('cutaway');
    expect(look('section-focus')).toBe('cutaway');
    expect(look('behind-only')).toBe('cutaway');
  });

  it('layers a preset over the live settings the way applying it does', () => {
    const current = { xray: false, sightlines: { alphaMin: 0.5 }, cinematic: { bloom: true, bloomStrength: 0.1, glowColor: '#00ff00' } };
    const radio = resolveStyle({ preset: BUILTIN_PRESETS.find((p) => p.id === 'radiograph')!, current });
    expect(radio.xray).toBe(true); // the preset sets it
    expect(radio.cinematic.bloom).toBe(false); // the preset names bloom, so it is reset
    expect(radio.cinematic.glowColor).toBe('#00ff00'); // not named: left as it is
    expect(radio.sightlines.alphaMin).toBe(0.15); // sightlines is a touched section: reset to the factory value
    const cur = resolveStyle({ current });
    expect(cur.xray).toBe(false);
    expect(cur.sightlines.alphaMin).toBe(0.5);
    expect(cur.cinematic.bloomStrength).toBe(0.1);
    expect(lookOf(defaultStyleDoc())).toBe('ghost');
  });
});

describe('coordinates', () => {
  it('maps a viewer point to Blender for Bonsai (IFC coordinates) and for a glTF import (minus the origin shift)', () => {
    expect(toBlenderPoint([1, 2, 3], 'bonsai', [10, 20, 30])).toEqual([11, 17, 32]);
    expect(toBlenderPoint([1, 2, 3], 'gltf', [10, 20, 30])).toEqual([1, -3, 2]);
    expect(toBlenderDir([0, 1, 0])).toEqual([0, 0, 1]);
    expect(toBlenderDir([0, 0, -1])).toEqual([0, 1, 0]);
  });

  it('writes the camera of a 3/4 view in Blender coordinates', () => {
    const cam = threeQuarterCamera([-10, -0.3, -10, 10, 3, 10]);
    const r = gen('coordination', { target: 'gltf' });
    const d = dicts(r.text);
    const want = toBlenderPoint(cam.position, 'gltf', scene.originShift).map((v) => Math.round(v * 1e4) / 1e4);
    expect(d.SCENE.camera.location).toEqual(want);
    expect(d.SCENE.camera.fov_y_deg).toBe(45);
    const bon = dicts(gen('coordination', { target: 'bonsai' }).text);
    expect(bon.SCENE.camera.location[0]).toBeCloseTo(d.SCENE.camera.location[0] + 10, 3);
    expect(bon.SCENE.camera.location[1]).toBeCloseTo(d.SCENE.camera.location[1] + 20, 3);
    expect(bon.SCENE.camera.location[2]).toBeCloseTo(d.SCENE.camera.location[2] + 30, 3);
  });

  it('frames the model: the 3/4 camera centres the projected bounds and fills most of the picture', () => {
    for (const box of [[-10, -0.3, -10, 10, 3, 10], [-57, -11.5, -40, 57, 11.5, 40], [0, 0, 0, 3, 40, 3], [100, 0, 200, 140, 5, 230]] as Array<[number, number, number, number, number, number]>) {
      const cam = threeQuarterCamera(box);
      const pr = projectBox(cam.position, cam.target, cam.fovY, cam.aspect, box);
      expect(Math.abs(pr.cx - 0.5)).toBeLessThan(0.03);
      expect(Math.abs(pr.cy - 0.5)).toBeLessThan(0.03);
      expect(Math.max(pr.w, pr.h)).toBeGreaterThan(0.7);
      expect(Math.max(pr.w, pr.h)).toBeLessThan(0.95);
    }
  });

  it('a viewer camera pose round-trips into the Blender camera: the same picture through Z-up maths', () => {
    const box: [number, number, number, number, number, number] = [-20, 0, -15, 20, 10, 15];
    const pose = { position: [30, 22, 28] as [number, number, number], target: [2, 3, -1] as [number, number, number], fovY: 40, aspect: 1.6 };
    const sc: BlenderSceneInput = { modelName: '', originShift: [10, 20, 30], bounds: box, classes: classInfos(scene), focusBox: null, camera: pose, planes: null, roleIds: null, hiddenIds: [], tints: {} };
    const style = resolveStyle({ preset: BUILTIN_PRESETS.find((p) => p.id === 'solid')! });
    for (const target of ['gltf', 'bonsai'] as const) {
      const r = generateBlenderScript({ name: 'x', id: 'x', style, scene: sc, options: { ...DEFAULT_EXPORT_OPTIONS, target }, viewerVersion: 't', date: '2026-01-01' });
      const cam = dicts(r.text).SCENE.camera;
      const shift = target === 'bonsai' ? [10, 20, 30] : [0, 0, 0];
      // back to the viewer frame (Y up): x, z, -y, minus the shift
      const back = (b: number[]): [number, number, number] => [b[0]! - shift[0]!, b[2]! - shift[2]!, -(b[1]! - shift[1]!)];
      const p2 = back(cam.location);
      const t2 = back(cam.target);
      for (let i = 0; i < 3; i++) {
        expect(p2[i]).toBeCloseTo(pose.position[i]!, 3);
        expect(t2[i]).toBeCloseTo(pose.target[i]!, 3);
      }
      expect(cam.fov_y_deg).toBe(40);
      // the Blender camera (Z up) sees the Blender-frame box exactly as the viewer camera sees the viewer-frame box
      const toB = (v: number[]): number[] => [v[0]! + shift[0]!, -v[2]! + shift[1]!, v[1]! + shift[2]!];
      const lo = toB([box[0], box[1], box[2]]);
      const hi = toB([box[3], box[4], box[5]]);
      const bb: [number, number, number, number, number, number] = [Math.min(lo[0]!, hi[0]!), Math.min(lo[1]!, hi[1]!), Math.min(lo[2]!, hi[2]!), Math.max(lo[0]!, hi[0]!), Math.max(lo[1]!, hi[1]!), Math.max(lo[2]!, hi[2]!)];
      // project with Z up: swap y and z of the Blender frame back to a Y-up frame (a rotation, so the picture is the same)
      const up = (v: number[]): number[] => [v[0]!, v[2]!, -v[1]!];
      const a = up([bb[0], bb[1], bb[2]]);
      const b = up([bb[3], bb[4], bb[5]]);
      const boxY: [number, number, number, number, number, number] = [Math.min(a[0]!, b[0]!), Math.min(a[1]!, b[1]!), Math.min(a[2]!, b[2]!), Math.max(a[0]!, b[0]!), Math.max(a[1]!, b[1]!), Math.max(a[2]!, b[2]!)];
      const s1 = projectBox(pose.position, pose.target, 40, 1.6, box);
      const s2 = projectBox(up(cam.location) as [number, number, number], up(cam.target) as [number, number, number], cam.fov_y_deg, cam.aspect, boxY);
      expect(s2.cx).toBeCloseTo(s1.cx, 3);
      expect(s2.cy).toBeCloseTo(s1.cy, 3);
      expect(s2.w).toBeCloseTo(s1.w, 3);
    }
  });

  it('leaves the camera out when asked', () => {
    expect(dicts(gen('coordination', { camera: false }).text).SCENE.camera).toBeNull();
  });
});

describe.skipIf(!hasPython)('the generated script, for every built-in look', () => {
  for (const p of BUILTIN_PRESETS) {
    it(`${p.id}: valid Python, header, and settings that match the preset`, () => {
      const r = gen(p.id);
      const file = join(dir, `${p.id}.py`);
      writeFileSync(file, r.text);
      const c = spawnSync('python3', ['-I', '-m', 'py_compile', file], { encoding: 'utf8' });
      expect(c.status, c.stderr).toBe(0);
      expect(r.text.startsWith('# ====')).toBe(true);
      for (const h of ['# Style:', '# Generated:', '# HOW TO RUN', '# MAPPED', '# APPROXIMATED', '# NOT MAPPED', 'blender your-file.blend --python', 'Text Editor']) expect(r.text, h).toContain(h);
      expect(r.text).toContain('STYLE = {');
      expect(r.text).toContain('RENDER_OUTPUT = None');
      const { STYLE, ELEMENTS } = dicts(r.text);
      const style = resolveStyle({ preset: p });
      expect(STYLE.id).toBe(p.id);
      expect(STYLE.look).toBe(lookOf(style));
      expect(STYLE.not_mapped).toEqual(r.notMapped);
      expect(Object.keys(ELEMENTS.classes).sort()).toEqual(['IfcPipeFitting', 'IfcPipeSegment', 'IfcSlab', 'IfcWall']);
      const look = lookOf(style);
      if (look === 'solid') for (const role of ['focus', 'context', 'other']) expect(STYLE.roles[role].shader).toBe('principled');
      if (look === 'ghost' || look === 'cutaway' || look === 'glow') {
        expect(STYLE.roles.context.shader).toBe('ghost');
        expect(STYLE.roles.context.opacity).toBe(ghostOpacity(style));
        expect(STYLE.roles.context.desaturate).toBe(style.display.ghostDesaturate);
      }
      if (look === 'radiograph') {
        expect(STYLE.roles.focus.shader).toBe('radiograph_bone');
        expect(STYLE.roles.context.shader).toBe('radiograph_tissue');
        expect(STYLE.imaging.palette.bg).toEqual([...PALETTE_TABLE[style.imaging.palette].bg]);
        expect(STYLE.world.bottom).toEqual([...PALETTE_TABLE[style.imaging.palette].bg]);
      }
      if (look === 'mri') expect(STYLE.clip.slab).not.toBeNull();
      if (look === 'glow') {
        expect(STYLE.roles.focus.shader).toBe('glow');
        expect(STYLE.post.bloom).not.toBeNull();
        if (style.cinematic.edgeGlow) expect(STYLE.edges.lines.map((l: any) => l.name)).toContain('GlowOutline');
        expect(STYLE.post.bloom.strength).toBeGreaterThan(0);
      }
      if (style.cinematic.occEdges !== 'off' && look === 'glow') expect(STYLE.edges.lines.map((l: any) => l.name)).toContain('OccluderEdges');
      if (p.id === 'section-focus') expect(STYLE.clip.planes.length).toBe(6);
      if (p.id === 'peelback' || p.id === 'peel-only') expect(STYLE.clip.peel).not.toBeNull();
      if (p.id === 'behind-only') expect(STYLE.clip.planes.length).toBe(1);
      expect(STYLE.view_transform).toBe('Standard');
    });
  }

  it('the section box and plane become clip planes in Blender coordinates', () => {
    const preset = { ...BUILTIN_PRESETS[0]!, id: 'cut', name: 'Cut', base: 'defaults' as const, params: { section: { box: { enabled: true, fit: 'model', margin: 0 }, plane: { enabled: true, axis: 'y', offset: 1.5 } } } };
    const style = resolveStyle({ preset });
    const bounds: [number, number, number, number, number, number] = [-10, -0.3, -10, 10, 3, 10];
    const sc: BlenderSceneInput = { modelName: '', originShift: [10, 20, 30], bounds, classes: classInfos(scene), focusBox: null, camera: null, planes: null, roleIds: null, hiddenIds: [], tints: {} };
    const r = generateBlenderScript({ name: 'Cut', id: 'cut', style, scene: sc, options: { ...DEFAULT_EXPORT_OPTIONS, target: 'gltf', camera: false }, viewerVersion: '0', date: 'x' });
    const { STYLE } = dicts(r.text);
    expect(STYLE.clip.planes.length).toBe(7);
    // viewer -x face: normal (1,0,0), point x = -10 -> Blender normal (1,0,0), point x = -10
    expect(STYLE.clip.planes[0].normal).toEqual([1, 0, 0]);
    expect(STYLE.clip.planes[0].point[0]).toBe(-10);
    // viewer -y face (the floor): normal (0,1,0) -> Blender normal (0,0,1)
    expect(STYLE.clip.planes[2].normal).toEqual([0, 0, 1]);
    // the y plane at offset 1.5 from the box centre (1.35) -> point z = 2.85, kept side up
    expect(STYLE.clip.planes[6].normal).toEqual([0, 0, 1]);
    expect(STYLE.clip.planes[6].point[2]).toBeCloseTo(2.85, 3);
    // the same planes for Bonsai are shifted by the origin shift
    const b = dicts(generateBlenderScript({ name: 'Cut', id: 'cut', style, scene: sc, options: { ...DEFAULT_EXPORT_OPTIONS, target: 'bonsai', camera: false }, viewerVersion: '0', date: 'x' }).text);
    expect(b.STYLE.clip.planes[0].point[0]).toBe(0);
    expect(b.STYLE.clip.planes[6].point[2]).toBeCloseTo(32.85, 3);
  });

  it('caps the GlobalId lists and says so', () => {
    const ids = Array.from({ length: 700 }, (_, i) => `ID${String(i).padStart(4, '0')}abcdefghijklmnopq`);
    const style = resolveStyle({});
    const sc: BlenderSceneInput = { modelName: '', originShift: [0, 0, 0], bounds: [0, 0, 0, 1, 1, 1], classes: classInfos(scene), focusBox: null, camera: null, planes: null, roleIds: { focus: ids, context: ids.slice(0, 50) }, hiddenIds: ids.slice(0, 20), tints: Object.fromEntries(ids.map((g) => [g, [1, 0, 0] as [number, number, number]])) };
    const r = generateBlenderScript({ name: 'x', id: 'x', style, scene: sc, options: { ...DEFAULT_EXPORT_OPTIONS, maxIds: 100 }, viewerVersion: '0', date: 'x' });
    const { ELEMENTS } = dicts(r.text);
    expect(ELEMENTS.role_ids.focus.length).toBe(100);
    expect(ELEMENTS.role_ids.context.length).toBe(50);
    expect(ELEMENTS.hidden_ids.length).toBe(20);
    expect(Object.keys(ELEMENTS.tints).length).toBe(100);
    expect(r.counts.truncated).toBe(true);
    expect(r.notMapped.join(' ')).toMatch(/capped at 100/);
    expect(r.text).toMatch(/capped at 100/);
    const full = generateBlenderScript({ name: 'x', id: 'x', style, scene: sc, options: { ...DEFAULT_EXPORT_OPTIONS, maxIds: 5000 }, viewerVersion: '0', date: 'x' });
    expect(dicts(full.text).ELEMENTS.role_ids.focus.length).toBe(700);
    expect(full.counts.truncated).toBe(false);
    const byClass = generateBlenderScript({ name: 'x', id: 'x', style, scene: sc, options: { ...DEFAULT_EXPORT_OPTIONS, elements: 'classes' }, viewerVersion: '0', date: 'x' });
    expect(dicts(byClass.text).ELEMENTS.role_ids.focus).toEqual([]);
    expect(Object.keys(dicts(byClass.text).ELEMENTS.tints).length).toBe(0);
  });
});

describe('the generated script, in general', () => {
  it('is the same every time except the date line', () => {
    const a = gen('focus-glow').text;
    const b = buildBlenderExport({ scene, request: { preset: 'focus-glow' }, now: new Date('2030-01-01T00:00:00Z'), modelName: 'test.ifc' }).text;
    const strip = (t: string): string => t.replace(/^# Generated:.*$/m, '');
    expect(a).not.toBe(b);
    expect(strip(a)).toBe(strip(b));
    expect(gen('focus-glow').text).toBe(a);
  });

  it('has no keys, tokens, person names, network or file writes', () => {
    for (const p of BUILTIN_PRESETS) {
      const t = gen(p.id).text;
      expect(t, p.id).not.toMatch(/https?:\/\//i);
      expect(t, p.id).not.toMatch(/\b(api[_-]?key|secret|password|passwd|token|bearer|credential|reviewer|author)\b/i);
      expect(t, p.id).not.toMatch(/\b(import\s+(urllib|requests|socket|subprocess|ftplib|smtplib|http)|urllib|requests\.|os\.system)\b/);
      expect(t, p.id).not.toMatch(/\bopen\s*\(/); // no file access
      expect(t, p.id).not.toMatch(/\bexec\s*\(|\beval\s*\(/);
      expect(t, p.id).not.toMatch(/@[a-z0-9-]+\.[a-z]{2,}/i); // no e-mail address
    }
  });

  it('leaves the model name out of the header when asked', () => {
    const r = buildBlenderExport({ scene, request: { preset: 'solid', includeModelName: false }, now: DATE, modelName: 'secret-project.ifc' });
    expect(r.text).not.toContain('secret-project');
    expect(buildBlenderExport({ scene, request: { preset: 'solid' }, now: DATE, modelName: 'my-project.ifc' }).text).toContain('# Model:      my-project.ifc');
  });

  it('refuses an unknown preset and finds one by name or key', () => {
    expect(() => gen('no-such-preset')).toThrow(/no preset/);
    expect(gen('Focus glow').id).toBe('focus-glow');
    expect(gen('7').id).toBe('radiograph');
    expect(gen('current').id).toBe('current');
  });

  it('keeps the Cycles and EEVEE choice and the target', () => {
    if (!hasPython) return;
    const { STYLE } = dicts(gen('solid', { engine: 'cycles', target: 'gltf' }).text);
    expect(STYLE.render.engine).toBe('CYCLES');
    expect(STYLE.target).toBe('gltf');
    expect(dicts(gen('solid').text).STYLE.render.engine).toBe('EEVEE');
  });
});

// ---------------------------------------------------------------- the operator

function headlessCtx(written: Map<string, string>): OpContext {
  return {
    host: 'cli', via: 'cli',
    model: { modelSetId: 'm', scene, files: [{ name: 'test.ifc', sha256: 'x' }], query: () => [] },
    selection: { get: () => [], set: () => undefined },
    issues: null, partitions: null, services: createServices(),
    io: { read: async () => { throw new Error('no'); }, write: async (n, d) => { written.set(n, typeof d === 'string' ? d : new TextDecoder().decode(d)); } },
    viewer: null, signal: new AbortController().signal, progress: () => undefined,
  };
}

describe('operator view.exportBlender', () => {
  registerBuiltinOps(opRegistry);

  it('is registered as an export operator on the palette, CLI, MCP and script surfaces', () => {
    const op = opRegistry.get('view.exportBlender')!;
    expect(op.effect).toBe('export');
    expect(op.needs).toEqual(['model']);
    expect(op.surfaces).toEqual(['palette', 'cli', 'mcp', 'script']);
    for (const k of ['preset', 'engine', 'target', 'camera', 'section', 'elements']) expect(op.params.properties![k], k).toBeDefined();
  });

  it('validates its parameters', async () => {
    const w = new Map<string, string>();
    const bad = async (p: Record<string, unknown>) => (await opRegistry.run('view.exportBlender', p as never, headlessCtx(w), { confirmed: true }));
    for (const p of [{ engine: 'blender' }, { target: 'fbx' }, { camera: 'yes' }, { elements: 'all' }, { maxIds: -1 }, { nope: 1 }]) {
      const r = await bad(p);
      expect(r.ok, JSON.stringify(p)).toBe(false);
      if (!r.ok) expect(r.error.code).toBe('bad_params');
    }
    const r = await bad({ preset: 'no-such-preset' });
    expect(r.ok).toBe(false);
    expect(w.size).toBe(0);
  });

  it('writes the script and reports what is not mapped', async () => {
    const w = new Map<string, string>();
    const r = await opRegistry.run('view.exportBlender', { preset: 'radiograph', engine: 'cycles', target: 'gltf' }, headlessCtx(w), { confirmed: true });
    expect(r.ok).toBe(true);
    if (!r.ok) return;
    expect([...w.keys()]).toEqual(['xray-radiograph-radiograph-blender.py']);
    const v = r.value as { file: string; bytes: number; look: string; notMapped: string[] };
    expect(v.look).toBe('radiograph');
    expect(v.bytes).toBeGreaterThan(10000);
    expect(Array.isArray(v.notMapped)).toBe(true);
    expect(w.get(v.file)).toContain('STYLE = {');
  });

  it('is refused from a script without the export statement, allowed with it', async () => {
    const w = new Map<string, string>();
    const ctx = { ...headlessCtx(w), via: 'script' as const };
    const no = await opRegistry.run('view.exportBlender', {}, ctx);
    expect(no.ok).toBe(false);
    const yes = await opRegistry.run('view.exportBlender', {}, ctx, { scriptExport: true });
    expect(yes.ok).toBe(true);
  });

  it('needs a model', async () => {
    const ctx = { ...headlessCtx(new Map()), model: null };
    const r = await opRegistry.run('view.exportBlender', {}, ctx, { confirmed: true });
    expect(r.ok).toBe(false);
  });
});

// ---------------------------------------------------------------- the command line

async function cli(argv: string[]): Promise<{ code: number; out: string; json: any }> {
  let out = '';
  const code = (await run(argv, { out: (s: string) => (out += s + '\n'), err: () => undefined })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, out, json };
}

describe.skipIf(!existsSync(FZK_PATH))('xray run view.exportBlender', () => {
  it('writes the script for a built-in preset from an IFC file, with a 3/4 camera', async () => {
    const f = join(dir, 'fzk-glow.py');
    const r = await cli(['run', 'view.exportBlender', FZK_PATH, '--param', 'preset=focus-glow', '--param', 'target=gltf', '--out', f, '--json']);
    expect(r.code).toBe(0);
    expect(r.json.ok).toBe(true);
    expect(r.json.value.look).toBe('glow');
    const text = readFileSync(f, 'utf8');
    expect(text).toContain('# Style:      Focus glow (focus-glow), look: Glow');
    expect(text).toContain('# Model:      AC20-FZK-Haus.ifc');
    if (hasPython) {
      const { STYLE, ELEMENTS, SCENE } = dicts(text);
      expect(Object.keys(ELEMENTS.classes)).toContain('IfcDoor');
      expect(SCENE.camera.location).toHaveLength(3);
      expect(STYLE.target).toBe('gltf');
    }
  });

  it('refuses an unknown preset with exit code 1 and writes nothing', async () => {
    const f = join(dir, 'never.py');
    const r = await cli(['run', 'view.exportBlender', FZK_PATH, '--param', 'preset=nope', '--out', f, '--json']);
    expect(r.code).toBe(1);
    expect(existsSync(f)).toBe(false);
  });

  it('asks for --out', async () => {
    const r = await cli(['run', 'view.exportBlender', FZK_PATH, '--json']);
    expect(r.code).not.toBe(0);
  });
});
