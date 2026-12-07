// Export to Blender: the generator on every built-in look, the Python it writes (syntax, the settings dict), the coordinate conversion, the cap on
// GlobalId lists, privacy, determinism; the operator view.exportBlender (parameters, gate, headless run) and the CLI.
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { Vector3 } from 'three';
import { BUILTIN_PRESETS } from '../src/presets/builtin';
import { PALETTE_TABLE } from '../src/imaging/maths';
import { buildBlenderExport, classInfos } from '../src/export/blenderExport';
import { DEFAULT_EXPORT_OPTIONS, generateBlenderScript, projectBox, pyLiteral, threeQuarterCamera, toBlenderDir, toBlenderPoint } from '../src/export/blenderScript';
import type { BlenderSceneInput } from '../src/export/blenderScript';
import { defaultStyleDoc, lookOf, resolveStyle } from '../src/export/blenderStyle';
import { ghostOpacity } from '../src/export/blenderScript';
import { sightlines, smoothAlpha } from '../src/algo/sightlines';
import { DEFAULT_TIER_SETTINGS, sightlinesTiered } from '../src/algo/tiers';
import type { TieredClassification } from '../src/algo/tiers';
import { DEFAULT_SIGHTLINES } from '../src/types';
import type { Classification, GeometryProvider } from '../src/types';
import { encodeLook, encodeOcc, modelLook } from '../src/export/blenderLook';
import type { BlenderLookInput } from '../src/export/blenderLook';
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
    const sc: BlenderSceneInput = { modelName: '', originShift: [10, 20, 30], bounds: box, classes: classInfos(scene), focusBox: null, camera: pose, planes: null, roleIds: null, hiddenIds: [], tints: {}, look: null };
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


// ---------------------------------------------------------------- what you see: colours, opacities, recomputing

const RUNTIME_PATH = fileURLToPath(new URL('../src/export/blender_runtime.py', import.meta.url));

/** A model with two pipes of the same class and different colours (two services), a wall, a slab and a pump. */
const scene2: SceneModel = (() => {
  const elements = [
    el(0, 'IfcSlab', [-10, -0.3, -10, 10, 0, 10], [0.66, 0.66, 0.66, 1]),
    el(1, 'IfcWall', [-10, 0, -10, -9.8, 3, 10], [0.9, 0.9, 0.85, 1]),
    el(2, 'IfcPipeSegment', [0, 1, 0, 4, 1.2, 0.2], [0.88, 0.62, 0.2, 1]),
    el(3, 'IfcPipeSegment', [0, 1, 1, 4, 1.2, 1.2], [0.2, 0.7, 0.35, 1]),
    el(4, 'IfcPump', [5, 0, 0, 6, 1, 1], [0.1, 0.4, 0.85, 1]),
  ];
  return { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [], elements, relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] }, byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])) } as SceneModel;
})();
const gen2 = (preset: string, o: Record<string, unknown> = {}) => buildBlenderExport({ scene: scene2, request: { preset, ...o }, now: DATE, modelName: 't.ifc' });

describe('export what you see: colour and opacity of every element', () => {
  it('writes a palette and the elements grouped by colour, opacity and role; two pipes of one class keep their own colours', () => {
    const r = gen2('coordination');
    const { ELEMENTS, STYLE } = dicts(r.text);
    const lk = ELEMENTS.look;
    expect(lk.source).toBe('model');
    expect(lk.palette.length).toBe(5);
    const colourOf = new Map<string, number[]>();
    for (const g of lk.groups) for (const id of g.ids) colourOf.set(id, lk.palette[g.c]);
    expect(colourOf.size).toBe(5);
    for (const e of scene2.elements) expect(colourOf.get(e.globalId)).toEqual(e.color.slice(0, 3));
    expect(colourOf.get(scene2.elements[2]!.globalId)).not.toEqual(colourOf.get(scene2.elements[3]!.globalId));
    // headless: no opacities yet, Blender works them out; the focus is the pipes
    expect(STYLE.occluders).toBe('recompute');
    expect(lk.opacity).toBe(false);
    const role = new Map<string, string>();
    for (const g of lk.groups) for (const id of g.ids) role.set(id, g.r);
    expect(role.get(scene2.elements[2]!.globalId)).toBe('f');
    expect(role.get(scene2.elements[1]!.globalId)).toBe('n');
    expect(r.counts.lookIds).toBe(5);
    expect(r.counts.palette).toBe(5);
    expect(r.counts.occluders).toBe('recompute');
  });

  it('the class mean is no longer what Blender gets: classes keep it as the fallback only', () => {
    const { ELEMENTS } = dicts(gen2('solid').text);
    const mean = ELEMENTS.classes.IfcPipeSegment.color;
    expect(mean[0]).toBeCloseTo((0.88 + 0.2) / 2, 3);
    const lk = ELEMENTS.look;
    expect(lk.palette.some((c: number[]) => Math.abs(c[0]! - mean[0]!) < 1e-3 && Math.abs(c[1]! - mean[1]!) < 1e-3)).toBe(false);
  });

  it('carries the viewer opacities when the look comes from the live view, and "exported" is then the default', () => {
    const g = (i: number) => scene2.elements[i]!.globalId;
    const look: BlenderLookInput = {
      source: 'viewer', opacity: true,
      elements: [
        { gid: g(0), color: [0.66, 0.66, 0.66], alpha: 1, role: 'n' },
        { gid: g(1), color: [0.9, 0.9, 0.85], alpha: 0.64, role: 'g' },
        { gid: g(2), color: [0.88, 0.62, 0.2], alpha: 1, role: 'f' },
        { gid: g(3), color: [0.2, 0.7, 0.35], alpha: 1, role: 'f' },
        { gid: g(4), color: [0.1, 0.4, 0.85], alpha: 1, role: 'h' },
      ],
      occ: [{ gid: g(1), kind: 'h', w: 1, rank: 0, floor: 0, cap: 1 }, { gid: g(0), kind: 'f', w: 0, rank: 0, floor: 0, cap: 1 }],
    };
    const style = resolveStyle({ preset: BUILTIN_PRESETS.find((p) => p.id === 'coordination')! });
    const sc: BlenderSceneInput = { modelName: '', originShift: [0, 0, 0], bounds: [-10, -0.3, -10, 10, 3, 10], classes: classInfos(scene2), focusBox: null, camera: null, planes: null, roleIds: null, hiddenIds: [], tints: {}, look };
    const r = generateBlenderScript({ name: 'x', id: 'x', style, scene: sc, options: DEFAULT_EXPORT_OPTIONS, viewerVersion: '0', date: 'x' });
    const { ELEMENTS, STYLE } = dicts(r.text);
    expect(STYLE.occluders).toBe('exported');
    expect(ELEMENTS.look.opacity).toBe(true);
    const ghost = ELEMENTS.look.groups.find((x: any) => x.r === 'g');
    expect(ghost.a).toBe(0.64);
    expect(ghost.ids).toEqual([g(1)]);
    expect(ELEMENTS.look.groups.find((x: any) => x.r === 'h').ids).toEqual([g(4)]);
    expect(ELEMENTS.look.occ.length).toBe(2);
    expect(r.counts.ghosted).toBe(1);
    expect(r.mapped.join(' ')).toMatch(/opacity the viewer showed/);
    // asking for "recompute" is honoured, and a look without opacities recomputes
    const rec = generateBlenderScript({ name: 'x', id: 'x', style, scene: sc, options: { ...DEFAULT_EXPORT_OPTIONS, occluders: 'recompute' }, viewerVersion: '0', date: 'x' });
    expect(dicts(rec.text).STYLE.occluders).toBe('recompute');
    const noOp = generateBlenderScript({ name: 'x', id: 'x', style, scene: { ...sc, look: { ...look, opacity: false } }, options: DEFAULT_EXPORT_OPTIONS, viewerVersion: '0', date: 'x' });
    expect(dicts(noOp.text).STYLE.occluders).toBe('recompute');
  });

  it('exports the selection highlight (the renderer\'s colour and mix) per selected element, and a switch turns it off', () => {
    const g = (i: number) => scene2.elements[i]!.globalId;
    const look: BlenderLookInput = {
      source: 'viewer', opacity: true,
      elements: [
        { gid: g(0), color: [0.66, 0.66, 0.66], alpha: 1, role: 'n' },
        { gid: g(2), color: [0.88, 0.62, 0.2], alpha: 1, role: 'f', sel: true },
        { gid: g(3), color: [0.88, 0.62, 0.2], alpha: 1, role: 'f' },
      ],
      occ: null,
    };
    const enc = encodeLook(look);
    expect(enc.groups.filter((x) => x.s === 1).flatMap((x) => x.ids)).toEqual([g(2)]);
    expect(enc.groups.filter((x) => x.s === undefined && x.r === 'f').flatMap((x) => x.ids)).toEqual([g(3)]);
    const style = resolveStyle({ preset: BUILTIN_PRESETS.find((p) => p.id === 'coordination')! });
    const sc: BlenderSceneInput = { modelName: '', originShift: [0, 0, 0], bounds: [-10, -0.3, -10, 10, 3, 10], classes: classInfos(scene2), focusBox: null, camera: null, planes: null, roleIds: null, hiddenIds: [], tints: {}, look };
    const on = generateBlenderScript({ name: 'x', id: 'x', style, scene: sc, options: DEFAULT_EXPORT_OPTIONS, viewerVersion: '0', date: 'x' });
    expect(dicts(on.text).STYLE.highlight).toEqual({ enabled: true, color: [1, 0.85, 0.2], mix: 0.35 });
    expect(on.mapped.join(' ')).toMatch(/selection highlight: the 1 selected element/);
    const off = generateBlenderScript({ name: 'x', id: 'x', style, scene: sc, options: { ...DEFAULT_EXPORT_OPTIONS, highlight: false }, viewerVersion: '0', date: 'x' });
    expect(dicts(off.text).STYLE.highlight.enabled).toBe(false);
    expect(dicts(on.text).STYLE.ghost_cull_back).toBe(true);
  });
  it('x-ray off and the imaging looks have nothing to ghost: the opacities are the exported ones', () => {
    expect(dicts(gen2('solid').text).STYLE.occluders).toBe('exported');
    expect(dicts(gen2('radiograph').text).STYLE.occluders).toBe('exported');
  });

  it('puts the viewer\'s formula in the style, with the tiers', () => {
    const { STYLE } = dicts(gen2('coordination').text);
    expect(STYLE.occ.alpha_min).toBe(DEFAULT_SIGHTLINES.alphaMin);
    expect(STYLE.occ.gamma).toBe(DEFAULT_SIGHTLINES.gamma);
    expect(STYLE.occ.far_weight).toBe(DEFAULT_SIGHTLINES.farWeight);
    expect(STYLE.occ.scope).toBe('all');
    expect(STYLE.occ.tiers.length).toBe(3);
    expect(STYLE.occ.tier_alpha_min).toEqual(DEFAULT_TIER_SETTINGS.tierAlphaMin);
  });

  it('maps focus in front (no longer "not mapped") and notes the multi-material objects', () => {
    const r = gen2('coordination');
    expect(r.notMapped.join(' ')).not.toMatch(/Focus in front/i);
    expect(r.mapped.join(' ')).toMatch(/focus in front/);
    expect(dicts(r.text).STYLE.focus_front).toBe(true);
    expect(r.mapped.join(' ')).toMatch(/several material slots/);
    expect(dicts(gen2('solid').text).STYLE.focus_front).toBe(false);
    expect(dicts(gen2('radiograph').text).STYLE.focus_front).toBe(false);
    expect(r.text).toMatch(/GHOSTING/);
    expect(r.text).toMatch(/SCENE\["keep_camera"\] = True/);
  });

  it('the groups keep the script small: about 25 bytes per element, a plant-sized model stays far below 1 MB', () => {
    const elements: ElementRecord[] = [];
    const rnd = (i: number): number => ((i * 2654435761) % 4294967296) / 4294967296;
    for (let i = 0; i < 3000; i++) {
      const e = el(i, ['IfcPipeSegment', 'IfcSlab', 'IfcMember', 'IfcValve'][i % 4]!, [i, 0, 0, i + 1, 1, 1], [Math.round(rnd(i) * 60) / 100 + 0.2, Math.round(rnd(i + 7) * 60) / 100 + 0.2, 0.5, 1]);
      e.globalId = `${String(i).padStart(5, '0')}${'abcdefghijklmnopq'}`;
      elements.push(e);
    }
    const big = { ...scene2, elements, byGlobalId: new Map(elements.map((e) => [e.globalId, e.id])) } as SceneModel;
    const r = buildBlenderExport({ scene: big, request: { preset: 'coordination' }, now: DATE, modelName: 'big.ifc' });
    expect(r.text.length).toBeLessThan(400_000);
    expect(dicts(r.text).ELEMENTS.look.groups.reduce((n: number, g: any) => n + g.ids.length, 0)).toBe(3000);
    // the classes-only export has no per-element data at all
    expect(dicts(buildBlenderExport({ scene: big, request: { preset: 'coordination', elements: 'classes' }, now: DATE }).text).ELEMENTS.look).toBeNull();
  });

  it('tints off: the colours are the class colours', () => {
    const lk = dicts(gen2('solid', { tints: false }).text).ELEMENTS.look;
    const pipeColours = new Set<string>();
    for (const g of lk.groups) for (const id of g.ids) if (id === scene2.elements[2]!.globalId || id === scene2.elements[3]!.globalId) pipeColours.add(String(lk.palette[g.c]));
    expect(pipeColours.size).toBe(1);
  });

  it('modelLook and the encoders agree: every element comes back from the groups', () => {
    const look = modelLook(scene2, new Set(['IfcPipeSegment']), true);
    const enc = encodeLook(look);
    const back = new Map<string, number[]>();
    for (const g of enc.groups) for (const id of g.ids) back.set(id, enc.palette[g.c]!);
    for (const e of look.elements) expect(back.get(e.gid)).toEqual(e.color);
    expect(encodeOcc([{ gid: 'a', kind: 'h', w: 1, rank: 1, floor: 0, cap: 1 }, { gid: 'b', kind: 'h', w: 1, rank: 1, floor: 0, cap: 1 }, { gid: 'c', kind: 'f', w: 0, rank: 1, floor: 0.5, cap: 1 }]).map((g) => g.ids)).toEqual([['c'], ['a', 'b']]);
  });
});

// A deterministic generator (mulberry32).
function prng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

interface Fixture {
  name: string;
  cfg: Record<string, unknown>;
  sample_ranks: number[];
  rays: string[][];
  elems: Record<string, { kind: string; w: number; rank: number; floor: number; cap: number }>;
  expected: Record<string, number>;
}

/** One random scene run through the viewer's own functions (sightlines or sightlinesTiered, the easing to its end, the cap): the fixture the Python port must reproduce. */
function makeFixture(seed: number, tiers: boolean, scope: 'all' | 'near', layer: 'front' | 'uniform' | 'budget'): Fixture {
  const rnd = prng(seed);
  const N = 36;
  const ids = Array.from({ length: N }, (_, i) => i);
  const pick = (from: number[], n: number): number[] => {
    const pool = [...from];
    const out: number[] = [];
    while (out.length < n && pool.length) out.push(pool.splice(Math.floor(rnd() * pool.length), 1)[0]!);
    return out;
  };
  const focus = new Set(pick(ids, 4));
  const rest = ids.filter((i) => !focus.has(i));
  const host = new Set(pick(rest, 7));
  const near = new Set(pick(rest.filter((i) => !host.has(i)), 7));
  const far = new Set(pick(rest.filter((i) => !host.has(i) && !near.has(i)), 9));
  const prox = new Map<number, number>();
  for (const i of host) prox.set(i, 1);
  for (const i of near) prox.set(i, Math.round(rnd() * 100) / 100);
  const rank = new Map<number, number>();
  const farRank = new Map<number, number>();
  for (const i of focus) rank.set(i, 0);
  const tierCount = 3;
  for (const i of [...host, ...near]) rank.set(i, 1 + Math.floor(rnd() * 2));
  for (const i of far) farRank.set(i, 1 + Math.floor(rnd() * 2));
  const settings = {
    ...DEFAULT_SIGHTLINES,
    samplesPerObject: 3 + Math.floor(rnd() * 3),
    maxSamples: 40,
    alphaMin: 0.1 + Math.round(rnd() * 20) / 100,
    alphaMax: 0.8 + Math.round(rnd() * 15) / 100,
    gamma: [0.5, 1, 0.7][Math.floor(rnd() * 3)]!,
    farWeight: [0.7, 0.5, 1][Math.floor(rnd() * 3)]!,
    occluderScope: scope,
    layerWeighting: layer,
    layerFalloff: 0.5,
    layerBudget: 2,
  };
  const owners: number[] = [];
  const raysTable: number[][] = [];
  const everyone = ids.filter((i) => !focus.has(i));
  const geometry = {
    samplePoints(id: number, n: number): Vector3[] {
      const pts: Vector3[] = [];
      for (let k = 0; k < n; k++) {
        const idx = owners.length;
        owners.push(id);
        const hits = pick(everyone, Math.floor(rnd() * 6));
        raysTable.push(hits);
        pts.push(new Vector3(idx, 0, 0));
      }
      return pts;
    },
    raycastAll(p: Vector3, _d: Vector3, _dist: number, occluders: ReadonlySet<number>): number[] {
      return raysTable[Math.round(p.x)]!.filter((id) => occluders.has(id));
    },
  } as unknown as GeometryProvider;
  const cam = new Vector3(0, 100, 0);
  const floors = new Map<number, number>();
  const caps = new Map<number, number>();
  for (const i of [...host, ...near, ...far]) {
    floors.set(i, rnd() < 0.25 ? 0.5 : 0);
    caps.set(i, rnd() < 0.15 ? 0.6 : 1);
  }
  let targets: ReadonlyMap<number, number>;
  let classification: Classification;
  if (tiers) {
    const flatHost = new Set([...host, ...near].filter((i) => host.has(i)));
    classification = { focus, host: flatHost, near, far, proximityWeight: prox, bufferRadius: new Map() };
    const tc = { tierCount, tiers: [], rank, farRank, flat: classification } as unknown as TieredClassification;
    targets = sightlinesTiered(tc, geometry, cam, { ...DEFAULT_TIER_SETTINGS, ...settings }).targetAlpha;
  } else {
    classification = { focus, host, near, far, proximityWeight: prox, bufferRadius: new Map() };
    targets = sightlines(classification, geometry, cam, settings).targetAlpha;
  }
  const alpha = new Float32Array(N).fill(1);
  for (let it = 0; it < 300; it++) smoothAlpha(alpha, targets, floors, settings, 'opaque', classification);
  const expected: Record<string, number> = {};
  const elems: Fixture['elems'] = {};
  for (const [set, kind] of [[host, 'h'], [near, 'n'], [far, 'f']] as const) {
    for (const i of set) {
      expected[String(i)] = Math.min(caps.get(i)!, alpha[i]!);
      elems[String(i)] = { kind, w: kind === 'f' ? 0 : prox.get(i)!, rank: tiers ? (kind === 'f' ? farRank.get(i)! : rank.get(i)!) : 0, floor: floors.get(i)!, cap: caps.get(i)! };
    }
  }
  const sampleRanks = owners.map((o) => (tiers ? rank.get(o) ?? 0 : 0));
  const cfg = {
    alpha_min: settings.alphaMin, alpha_max: settings.alphaMax, gamma: settings.gamma, far_weight: settings.farWeight, scope, layer_weighting: layer,
    layer_falloff: settings.layerFalloff, layer_budget: settings.layerBudget, tiers_mode: tiers, tiers: [['a'], ['b'], ['c']],
    tier_weight: DEFAULT_TIER_SETTINGS.tierWeight, tier_alpha_min: DEFAULT_TIER_SETTINGS.tierAlphaMin,
  };
  return { name: `${tiers ? 'tiers' : 'flat'}-${scope}-${layer}-${seed}`, cfg, sample_ranks: sampleRanks, rays: raysTable.map((r) => r.map(String)), elems, expected };
}

describe.skipIf(!hasPython)('the ghosting formula in the Blender script is the viewer\'s (shared fixtures)', () => {
  it('gives the same opacities as sightlines / sightlinesTiered, the easing and the cap, on random scenes', () => {
    const fixtures: Fixture[] = [];
    let seed = 1;
    for (const tiers of [false, true]) for (const scope of ['all', 'near'] as const) for (const layer of ['front', 'uniform', 'budget'] as const) for (let k = 0; k < 4; k++) fixtures.push(makeFixture(seed++, tiers, scope, layer));
    const file = join(dir, 'fixtures.json');
    writeFileSync(file, JSON.stringify(fixtures));
    const code = [
      'import json, math, re, sys',
      'src = open(sys.argv[2]).read()',
      'part = src.split("# ==== PURE MATH BEGIN")[1].split("# ==== PURE MATH END ====")[0]',
      'part = part.split("\\n", 1)[1]',
      'ns = {"math": math}',
      'exec(part, ns)',
      'out = {}',
      'for f in json.load(open(sys.argv[1])):',
      '    r = ns["occluder_alphas"](f["cfg"], f["sample_ranks"], f["rays"], f["elems"])',
      '    out[f["name"]] = {k: r.get(k, 1.0) for k in f["expected"]}',
      'print(json.dumps(out))',
    ].join('\n');
    const r = spawnSync('python3', ['-I', '-c', code, file, RUNTIME_PATH], { encoding: 'utf8' });
    expect(r.status, r.stderr).toBe(0);
    const got = JSON.parse(r.stdout) as Record<string, Record<string, number>>;
    let worst = 0;
    let ghosted = 0;
    for (const f of fixtures) {
      for (const [k, v] of Object.entries(f.expected)) {
        const d = Math.abs(got[f.name]![k]! - v);
        worst = Math.max(worst, d);
        if (v < 0.99) ghosted++;
        expect(d, `${f.name} element ${k}: python ${got[f.name]![k]} viewer ${v}`).toBeLessThan(2e-6);
      }
    }
    expect(fixtures.length).toBe(48);
    expect(ghosted).toBeGreaterThan(200); // the fixtures really ghost things, they do not all come out at 1
    expect(worst).toBeLessThan(2e-6);
  });
});
