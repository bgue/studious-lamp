// "Export to Blender": one self-contained Python 3 script that puts a style of the viewer into Blender (4.2 LTS to 5.x).
// The script is a header (what it is, how to run it, what is mapped), the look as readable Python dicts (STYLE, ELEMENTS,
// SCENE) and a fixed runtime (blender_runtime.py) that applies them. Pure: input is plain data, output is text.
// See the manual, section 6.4 (Take the look to Blender).

import RUNTIME from './blender_runtime.py?raw';
import { INK_COLOUR, FILL_INK, RIM_INK } from '../render/ghostMath';
import { PALETTE_TABLE, K_BONE, K_TISSUE, BONE_DENSITY, MRI_G0, MRI_G1, MRI_GK } from '../imaging/maths';
import { SELECT_MIX, SELECT_TINT } from '../render/shaders';
import { OCC_EDGE_LIGHT, OCC_EDGE_PEAK } from '../cinematic/occluderEdges';
import { hexToRgb } from '../cinematic/dressing';
import { boxPlanes, fitBox, sectionPlane } from '../section/maths';
import type { ClipPlane, SectionBox } from '../section/maths';
import { DEFAULT_TIER_SETTINGS } from '../algo/tiers';
import { LOOK_LABEL, lookOf } from './blenderStyle';
import { encodeLook, encodeOcc, GHOST_BELOW } from './blenderLook';
import type { BlenderLookInput } from './blenderLook';
import type { Look, StyleDoc } from './blenderStyle';
import { hasMaterialSettings } from './blenderGroups';
import type { GroupSettings } from './blenderGroups';

export type Vec3 = [number, number, number];
export type Box6 = [number, number, number, number, number, number];
export type Rgb = [number, number, number];

export type BlenderEngine = 'eevee' | 'cycles';
export type BlenderTarget = 'bonsai' | 'gltf';

export interface ClassInfo {
  ifcClass: string;
  count: number;
  /** sRGB 0..1, the mean of the element colours. */
  color: Rgb;
  /** Relative x-ray density (imaging/maths.ts), the mean of the elements' material densities. */
  density: number;
}

/** What the exporter needs to know about the model and the view, in the viewer's frame (metres, Y up, shifted by originShift). */
export interface BlenderSceneInput {
  modelName: string;
  originShift: Vec3;
  bounds: Box6 | null;
  classes: ClassInfo[];
  /** Bounds of the focus elements. */
  focusBox: Box6 | null;
  /** The camera to export; null: none. */
  camera: { position: Vec3; target: Vec3; fovY: number; aspect: number; orthoHeight?: number } | null;
  /** Clip planes in force now (the section plugin); null: derive them from the section settings. */
  planes: ClipPlane[] | null;
  /** The live classification: GlobalIds of the focus, and of the host and near elements (the ghosted context). */
  roleIds: { focus: string[]; context: string[] } | null;
  hiddenIds: string[];
  tints: Record<string, Rgb>;
  /** What each element looks like (colour, opacity, role); null: by IFC class only. */
  look?: BlenderLookInput | null;
  /** The settings groups, matched to GlobalIds (blenderGroups.ts, blenderExport.ts); null or empty: none. */
  groups?: ResolvedGroup[] | null;
}

/** A settings group as the script carries it: the match is already resolved to the elements it takes. */
export interface ResolvedGroup {
  name: string;
  /** The match as one line of text: shown in the script so the person sees why; Blender does not evaluate it. */
  match: string;
  enabled: boolean;
  collection: string;
  settings: GroupSettings;
  /** GlobalIds the group takes (first match wins), sorted. */
  ids: string[];
  /** Elements the match gives before earlier groups took theirs. */
  matched: number;
}

export interface BlenderExportOptions {
  engine: BlenderEngine;
  target: BlenderTarget;
  /** Put the camera in the script. */
  camera: boolean;
  /** Put the section box, plane and view-mode cuts in the script. */
  section: boolean;
  /** Per-element colours. */
  tints: boolean;
  /** `ids`: lists of GlobalIds (focus, context, hidden); `classes`: by IFC class only. */
  elements: 'ids' | 'classes';
  /** Longest GlobalId list written (the rest is left out and the script says so). */
  maxIds: number;
  includeModelName: boolean;
  /** `auto`: the viewer's opacities when the export came from the live view, else Blender works them out. */
  occluders: 'auto' | 'exported' | 'recompute';
  /** Mix the viewer's selection highlight colour into the selected elements, as the viewer does (default on: that is what the viewer shows). */
  highlight: boolean;
}

export const DEFAULT_EXPORT_OPTIONS: BlenderExportOptions = { engine: 'eevee', target: 'bonsai', camera: true, section: true, tints: true, elements: 'ids', maxIds: 500, includeModelName: true, occluders: 'auto', highlight: true };

export interface BlenderScriptInput {
  /** Name of the style, as the person sees it (preset name or "Current view"). */
  name: string;
  id: string;
  style: StyleDoc;
  scene: BlenderSceneInput;
  options: BlenderExportOptions;
  viewerVersion: string;
  /** Written into the header only. */
  date: string;
  /** The IFC file that travels with the script (the same base name): the header names it and says to open it in Bonsai first. */
  ifcFile?: string;
}

export interface BlenderScriptResult {
  text: string;
  look: Look;
  mapped: string[];
  approximated: string[];
  notMapped: string[];
  counts: { classes: number; focusIds: number; contextIds: number; hiddenIds: number; tints: number; planes: number; truncated: boolean; lookIds: number; palette: number; ghosted: number; occluders: 'exported' | 'recompute'; focusFront: boolean; groups: Array<{ name: string; taken: number; matched: number; enabled: boolean }> };
}

// ---------------------------------------------------------------- python literals

const PY_KEY = /^[A-Za-z_][A-Za-z0-9_]*$/;

function pyStr(s: string): string {
  return `"${s.replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\n/g, '\\n').replace(/\r/g, '')}"`;
}

function num(n: number): string {
  if (!Number.isFinite(n)) return '0.0';
  const r = Math.round(n * 1e6) / 1e6;
  return String(r);
}

/** A JSON-like value as a Python literal: True / False / None, readable layout (short arrays on one line, long string lists wrapped). */
export function pyLiteral(v: unknown, indent = 0): string {
  const pad = '    '.repeat(indent);
  const pad1 = '    '.repeat(indent + 1);
  if (v === null || v === undefined) return 'None';
  if (typeof v === 'boolean') return v ? 'True' : 'False';
  if (typeof v === 'number') return num(v);
  if (typeof v === 'string') return pyStr(v);
  if (Array.isArray(v)) {
    if (v.length === 0) return '[]';
    if (v.every((x) => typeof x === 'number')) return `[${v.map((x) => num(x as number)).join(', ')}]`;
    if (v.every((x) => typeof x === 'string')) {
      const items = (v as string[]).map(pyStr);
      const flat = `[${items.join(', ')}]`;
      if (flat.length + pad.length < 100) return flat;
      const lines: string[] = [];
      let cur = '';
      for (const it of items) {
        if (cur && cur.length + it.length + 2 > 96 - pad1.length) {
          lines.push(cur);
          cur = '';
        }
        cur += (cur ? ' ' : '') + it + ',';
      }
      if (cur) lines.push(cur);
      return `[\n${lines.map((l) => pad1 + l).join('\n')}\n${pad}]`;
    }
    return `[\n${v.map((x) => `${pad1}${pyLiteral(x, indent + 1)},`).join('\n')}\n${pad}]`;
  }
  if (typeof v === 'object') {
    const entries = Object.entries(v as Record<string, unknown>);
    if (entries.length === 0) return '{}';
    const flat = entries.every(([, x]) => x === null || typeof x !== 'object' || (Array.isArray(x) && x.every((y) => typeof y === 'number')));
    const keyOf = (k: string): string => pyStr(k);
    if (flat && entries.length <= 3) {
      const one = `{${entries.map(([k, x]) => `${keyOf(k)}: ${pyLiteral(x, indent + 1)}`).join(', ')}}`;
      if (one.length + pad.length < 100) return one;
    }
    return `{\n${entries.map(([k, x]) => `${pad1}${keyOf(k)}: ${pyLiteral(x, indent + 1)},`).join('\n')}\n${pad}}`;
  }
  return 'None';
}

// ---------------------------------------------------------------- coordinates

/** Viewer frame (Y up, shifted) to the Blender scene: IFC Z up. A Bonsai scene holds the IFC coordinates; a glTF import holds them minus the originShift. */
export function toBlenderPoint(v: Vec3, target: BlenderTarget, shift: Vec3): Vec3 {
  const s: Vec3 = target === 'bonsai' ? shift : [0, 0, 0];
  return [v[0] + s[0], -v[2] + s[1], v[1] + s[2]];
}

/** Directions only rotate: viewer (x, y, z) to Blender (x, -z, y). */
export function toBlenderDir(d: Vec3): Vec3 {
  return [d[0] + 0, -d[2] + 0, d[1] + 0];
}

const r4 = (n: number): number => Math.round(n * 1e4) / 1e4;
const vr = (v: readonly number[]): number[] => v.map((x) => r4(x));
const norm = (a: Vec3): Vec3 => {
  const l = Math.hypot(a[0], a[1], a[2]) || 1;
  return [a[0] / l, a[1] / l, a[2] / l];
};
const sub = (a: Vec3, b: Vec3): Vec3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a: Vec3, b: Vec3): number => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const centreOf = (b: Box6): Vec3 => [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2];
const radiusOf = (b: Box6): number => Math.hypot(b[3] - b[0], b[4] - b[1], b[5] - b[2]) / 2;
const rgbHex = (h: string): Rgb => hexToRgb(/^#[0-9a-f]{6}$/i.test(h) ? h : '#ff7a1a');

const cross = (a: Vec3, b: Vec3): Vec3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];

/** Where a box lands in the picture of a camera (viewer frame, Y up): the centre of its projected corners and its size, in 0..1 picture units. */
export function projectBox(position: Vec3, target: Vec3, fovY: number, aspect: number, box: Box6): { cx: number; cy: number; w: number; h: number } {
  const fwd = norm(sub(target, position));
  const right = norm(cross(fwd, [0, 1, 0]));
  const up = cross(right, fwd);
  const t = Math.tan((fovY * Math.PI) / 360);
  let x0 = Infinity;
  let x1 = -Infinity;
  let y0 = Infinity;
  let y1 = -Infinity;
  for (const x of [box[0], box[3]]) for (const y of [box[1], box[4]]) for (const z of [box[2], box[5]]) {
    const v = sub([x, y, z], position);
    const d = Math.max(dot(v, fwd), 1e-6);
    const px = dot(v, right) / (d * t * aspect);
    const py = dot(v, up) / (d * t);
    x0 = Math.min(x0, px); x1 = Math.max(x1, px); y0 = Math.min(y0, py); y1 = Math.max(y1, py);
  }
  return { cx: 0.5 + (x0 + x1) / 4, cy: 0.5 + (y0 + y1) / 4, w: (x1 - x0) / 2, h: (y1 - y0) / 2 };
}

/** The camera of a headless export: a 3/4 view of the model bounds (from the +x, +y, +z corner in the viewer frame), refined until the projected box is
 *  centred and fills about 80 % of the picture (a box seen from a corner does not project symmetrically about its centre). */
export function threeQuarterCamera(bounds: Box6, fovY = 45, aspect = 1.6): NonNullable<BlenderSceneInput['camera']> {
  const c = centreOf(bounds);
  const r = Math.max(radiusOf(bounds), 0.5);
  const d = norm([1, 0.7, 1]);
  let dist = (r / Math.sin((fovY * Math.PI) / 360)) * 0.8;
  let tgt: Vec3 = c;
  for (let i = 0; i < 12; i++) {
    const pos: Vec3 = [tgt[0] + d[0] * dist, tgt[1] + d[1] * dist, tgt[2] + d[2] * dist];
    const pr = projectBox(pos, tgt, fovY, aspect, bounds);
    const fwd = norm(sub(tgt, pos));
    const right = norm(cross(fwd, [0, 1, 0]));
    const up = cross(right, fwd);
    const t = Math.tan((fovY * Math.PI) / 360);
    // move the target by the offset of the picture centre, measured at the target's depth
    const ox = (pr.cx - 0.5) * 2 * dist * t * aspect;
    const oy = (pr.cy - 0.5) * 2 * dist * t;
    tgt = [tgt[0] + right[0] * ox + up[0] * oy, tgt[1] + right[1] * ox + up[1] * oy, tgt[2] + right[2] * ox + up[2] * oy];
    dist *= Math.max(pr.w, pr.h) / 0.8;
  }
  return { position: [tgt[0] + d[0] * dist, tgt[1] + d[1] * dist, tgt[2] + d[2] * dist], target: tgt, fovY, aspect };
}

// ---------------------------------------------------------------- the clip: section box and plane, peel, behind, MRI slab

interface ClipSpec {
  planes: Array<{ point: number[]; normal: number[] }>;
  peel: { origin: number[]; dir: number[]; radius: number; slope: number; length: number } | null;
  slab: { normal: number[]; centre: number; half: number } | null;
}

function sectionBoxOf(style: StyleDoc, scene: BlenderSceneInput): SectionBox | null {
  const b = style.section.box;
  if (!b.enabled) return null;
  if (b.min && b.max) return { min: b.min, max: b.max };
  const src = b.fit === 'selection' && scene.focusBox ? scene.focusBox : scene.bounds;
  return src ? fitBox([src], b.margin) : null;
}

function buildClip(style: StyleDoc, scene: BlenderSceneInput, o: BlenderExportOptions, cam: NonNullable<BlenderSceneInput['camera']> | null, notes: { approx: string[]; none: string[] }): ClipSpec {
  const clip: ClipSpec = { planes: [], peel: null, slab: null };
  if (!o.section) return clip;
  const toB = (v: Vec3): number[] => vr(toBlenderPoint(v, o.target, scene.originShift));
  const dirB = (d: Vec3): number[] => vr(toBlenderDir(norm(d)));
  const forward: Vec3 | null = cam ? norm(sub(cam.target, cam.position)) : null;
  let planes: ClipPlane[] = [];
  if (scene.planes) planes = scene.planes;
  else {
    const box = sectionBoxOf(style, scene);
    if (box) planes.push(...boxPlanes(box));
    const pl = style.section.plane;
    if (pl.enabled) {
      const centre: Vec3 = box ? [(box.min[0] + box.max[0]) / 2, (box.min[1] + box.max[1]) / 2, (box.min[2] + box.max[2]) / 2] : scene.bounds ? centreOf(scene.bounds) : [0, 0, 0];
      if (pl.axis === 'camera' && !forward) notes.none.push('Section plane along the camera: there is no camera in this export, so the plane was left out.');
      else planes.push(sectionPlane(pl.axis, centre, pl.offset, pl.flip, forward ?? [0, 0, -1], pl.normal ?? null));
    }
  }
  clip.planes = planes.map((p) => ({ point: toB(p.point), normal: dirB(p.normal) }));
  const focus = scene.focusBox ?? scene.bounds;
  const vm = style.viewModes;
  if (vm.behind.enabled && focus && forward) {
    const fc = centreOf(focus);
    const fr = radiusOf(focus);
    if (vm.behind.orientation === 'horizontal') clip.planes.push({ point: toB([fc[0], focus[4] + vm.behind.offset, fc[2]]), normal: dirB([0, -1, 0]) });
    else {
      const p: Vec3 = [fc[0] - forward[0] * (fr + vm.behind.offset), fc[1] - forward[1] * (fr + vm.behind.offset), fc[2] - forward[2] * (fr + vm.behind.offset)];
      clip.planes.push({ point: toB(p), normal: dirB(forward) });
    }
    if (vm.behind.frontTreatment === 'ghost') notes.approx.push('Behind: the front is cut away; the "ghost" front treatment is not reproduced.');
    if (vm.behind.frontTreatment === 'cut + cap') notes.none.push('Behind: the flat cap on the cut (cap faces) is not made; the cut shows the inside of the elements.');
  } else if (vm.behind.enabled) notes.none.push('Behind: needs a camera and a focus; the cut was left out.');
  if (vm.peel.enabled && focus && cam && forward) {
    const fc = centreOf(focus);
    const D = Math.max(dot(sub(fc, cam.position), forward), 0.01);
    clip.peel = { origin: toB(cam.position), dir: dirB(forward), radius: r4(vm.peel.radius + vm.peel.slope * D), slope: r4(-vm.peel.slope), length: r4(Math.max(D - vm.peel.depthEps, 0.01)) };
    notes.approx.push('Peel: a cone from the camera to the focus is cut away in every element; the soft feather, the rim band and the cap colour are not reproduced.');
  } else if (vm.peel.enabled) notes.none.push('Peel: needs a camera and a focus; the window was left out.');
  if (style.imaging.style === 'mri') {
    const m = style.imaging.mri;
    const ext = focus ?? scene.bounds;
    if (ext) {
      let n: Vec3 = m.axis === 'camera' ? forward ?? [0, 1, 0] : m.axis === 'x' ? [1, 0, 0] : m.axis === 'y' ? [0, 1, 0] : [0, 0, 1];
      n = norm(n);
      let lo = Infinity;
      let hi = -Infinity;
      for (let i = 0; i < 8; i++) {
        const c: Vec3 = [i & 1 ? ext[3] : ext[0], i & 2 ? ext[4] : ext[1], i & 4 ? ext[5] : ext[2]];
        lo = Math.min(lo, dot(n, c));
        hi = Math.max(hi, dot(n, c));
      }
      // the viewer's "y" is up, which is Blender's Z; the centre is a distance along the (rotated) normal, so it carries over
      let centre = lo + m.position * (hi - lo);
      if (o.target === 'bonsai') centre += dot(dirB(n) as Vec3, scene.originShift);
      clip.slab = { normal: dirB(n), centre: r4(centre), half: r4(m.thickness / 2) };
    }
  }
  return clip;
}

// ---------------------------------------------------------------- the style spec

type RoleName = 'focus' | 'context' | 'other';

interface RoleSpec {
  shader: 'principled' | 'ghost' | 'glow' | 'radiograph_tissue' | 'radiograph_bone' | 'mri';
  opacity: number;
  desaturate: number;
  emission: number;
  roughness: number;
  metallic: number;
  shadows: boolean;
  hide: boolean;
}

const role = (p: Partial<RoleSpec>): RoleSpec => ({ shader: 'principled', opacity: 1, desaturate: 0, emission: 0, roughness: 0.55, metallic: 0, shadows: true, hide: false, ...p });

export function ghostOpacity(style: StyleDoc): number {
  const s = style.sightlines;
  return Math.round(Math.min(1, Math.max(0, s.alphaMin + (s.alphaMax - s.alphaMin) * 0.25)) * 100) / 100;
}

interface Built {
  style: Record<string, unknown>;
  mapped: string[];
  approx: string[];
  none: string[];
  look: Look;
  clip: ClipSpec;
  camera: Record<string, unknown> | null;
  occMode: 'exported' | 'recompute';
  focusFront: boolean;
}

/** The viewer's light rig (renderer.ts: hemisphere 0.62, sun 0.55), as Blender needs it to give the same brightness: a diffuse surface shows base * sky strength + base * sun * cos / pi. */
const SUN_WATTS = Math.round(Math.PI * 0.55 * 100) / 100;
const SKY_LIGHT = 0.42;

function buildStyle(inp: BlenderScriptInput): Built {
  const { style: st, scene, options: o } = inp;
  const look = lookOf(st);
  const mapped: string[] = [];
  const approx: string[] = [];
  const none: string[] = [];
  const cin = st.cinematic;
  const imaging = look === 'radiograph' || look === 'mri';
  const roles: Record<RoleName, RoleSpec> = { focus: role({}), context: role({}), other: role({}) };
  const ghost = ghostOpacity(st);
  const see = st.seeThrough.enabled && !imaging;

  const lk = scene.look ?? null;
  const ghostable = (st.xray || see) && !imaging;
  const occMode: 'exported' | 'recompute' = !ghostable || !st.xray || see || o.occluders === 'exported' ? 'exported' : o.occluders === 'recompute' ? 'recompute' : lk?.opacity ? 'exported' : 'recompute';
  const nGhost = lk ? lk.elements.filter((e) => e.role === 'g').length : 0;
  if (see) {
    const sc = st.seeThrough;
    mapped.push(`see-through: ${lk ? nGhost : 0} element${nGhost === 1 ? '' : 's'} ghosted by the mode (target "${sc.target}", opacity ${sc.opacity}, colour loss ${sc.desaturate}${sc.includeOpenings ? ', windows and doors with their wall' : ''}); the colour loss is already in the exported colours, so the ghost shader adds none (the viewer locks it the same way)`);
    if (st.xray) approx.push('While See-through is on the opacities of the export are used as they are (the viewer\'s, or the mode\'s alone when there is no viewer); Blender does not recompute the sightline ghosting');
    if (!lk) none.push('See-through: the ghosted elements are given by GlobalId, and this export has no element lists (elements = classes), so nothing is ghosted.');
  }
  if ((st.xray || see) && !imaging) {
    roles.context = role({ shader: 'ghost', opacity: ghost, desaturate: see ? 0 : st.display.ghostDesaturate, shadows: false, hide: ghost <= 0.01 && !lk });
    if (st.farMode === 'hidden' && st.xray) roles.other = role({ shader: 'ghost', opacity: 0, shadows: false, hide: true });
    if (!st.xray) { /* only See-through ghosts: described above */ } else if (lk && occMode === 'exported' && lk.opacity) {
      mapped.push(`x-ray ghosting: every element has the opacity the viewer showed for the camera at export time (${nGhost} ghosted; the sightline result after the easing settled), read from the object colour alpha by one ghost material (desaturated by ${st.display.ghostDesaturate}, with the viewer's rim); the ghosted elements cast no shadow${st.farMode === 'hidden' ? '; far mode "hidden": the far elements are hidden' : ''}`);
    } else if (occMode === 'recompute') {
      mapped.push(`x-ray ghosting: worked out in Blender for the scene camera: rays from sample points of the focus toward the camera (scene.ray_cast), the viewer's formula (alphaMin ${st.sightlines.alphaMin}, alphaMax ${st.sightlines.alphaMax}, gamma ${st.sightlines.gamma}, occluder scope ${st.sightlines.occluderScope ?? 'all'}, far weight ${st.sightlines.farWeight}${st.tiersMode ? ', tiers by IFC class' : ''}); move the camera in Blender and run the script again to ghost for the new view`);
      approx.push('The ray start points are vertices of the focus objects, evenly spread (at most samplesPerObject per object and maxSamples in all); the viewer samples points on the surface, so the opacities are close to the viewer\'s, not identical');
    } else {
      mapped.push(`x-ray ghosting: the context (host and near elements) is a ghost material at opacity ${ghost}, desaturated by ${st.display.ghostDesaturate}; far elements stay solid${st.farMode === 'hidden' ? ' (far mode "hidden": hidden)' : ''}`);
      approx.push(`Ghost opacity is one constant (alphaMin ${st.sightlines.alphaMin} + 25 % of the range to alphaMax ${st.sightlines.alphaMax}); with no per-element opacities in this export, every context element gets it`);
    }
  } else if (!st.xray && !imaging) mapped.push('x-ray off: every element is solid');
  const focusFront = st.display.inFront && ghostable;
  if (focusFront) mapped.push('focus in front: the focus is rendered again alone (a second view layer of the same scene, XRAY_FocusLayer, that sees only the focus) and composited over the picture, so the highlighted parts show through the ghosts and the solid elements, as in the viewer; set STYLE["focus_front"] to False to switch it off');
  if (ghostable) mapped.push('ghost stacking: ghosts draw their front faces only, as the viewer\'s ghost pass does (a closed solid is one layer, not two), so overlapping ghosts do not pile up to a grey wash; set STYLE["ghost_cull_back"] to False for both faces');
  const nSel = lk ? lk.elements.filter((e) => e.sel).length : 0;
  if (nSel && o.highlight) mapped.push(`selection highlight: the ${nSel} selected element${nSel === 1 ? '' : 's'} are mixed ${Math.round(SELECT_MIX * 100)} % toward the viewer's highlight colour in sRGB numbers, as the renderer does (the tint is in the colour the surface is lit from) (colour ${SELECT_TINT.join(', ')}); set STYLE["highlight"]["enabled"] to False to keep their own colour`);
  if (lk) mapped.push(`colours: each element has the colour the viewer drew (${lk.source === 'viewer' ? 'its own, a style or a tint' : 'the model colour'}), a palette of ${new Set(lk.elements.map((e) => e.color.join(','))).size} colours, written on the object (obj.color, read by an Object Info node) so one material per shader serves every object`);
  if (lk) mapped.push('objects with several material slots (a window: frame and glass) keep each slot\'s own colour and transparency; the shader of the role is applied on top and the element colour is not used for them');
  if (look === 'glow') {
    const emission = Math.round((2 + cin.bloomStrength * 8) * 100) / 100;
    roles.focus = role({ shader: 'glow', emission });
    mapped.push(`glow: the focus is emissive (strength ${emission}) and a compositor glare adds the halo (bloom strength ${cin.bloomStrength}, radius ${cin.bloomRadius})`);
  }
  const imgCfg = st.imaging;
  if (imaging) {
    const bone = look === 'mri' ? 'mri' : 'radiograph_bone';
    roles.focus = role({ shader: bone, shadows: false, opacity: 1 });
    roles.context = role({ shader: look === 'mri' ? 'mri' : 'radiograph_tissue', shadows: false, opacity: 0.12 });
    roles.other = role({ shader: look === 'mri' ? 'mri' : 'radiograph_tissue', shadows: false, opacity: 0.12 });
    mapped.push(`${look}: emission shaders mixed with transparency by alpha = 1 - exp(-exposure * k * density * thickness * path factor), palette "${imgCfg.palette}"; the focus is bone`);
    approx.push('Radiograph thickness: the viewer sums the real thickness along every ray (with automatic exposure); here each surface gets a constant thickness and a view-angle factor, so the picture is similar, not the same. Edit imaging.thickness_m to brighten or dim it');
  }

  // world and light
  const pal = PALETTE_TABLE[imgCfg.palette];
  let world: { mode: string; top: Rgb; bottom: Rgb; strength: number; light_strength?: number };
  if (imaging) world = { mode: 'solid', top: pal.bg, bottom: pal.bg, strength: 1 };
  else if (look === 'glow') world = { mode: 'gradient', top: [0.1, 0.14, 0.2], bottom: [0.02, 0.03, 0.05], strength: 1 };
  else if (cin.dressing) world = { mode: 'gradient', top: hexToRgb(st.dressing.skyTop), bottom: hexToRgb(st.dressing.skyBottom), strength: 1 };
  else world = { mode: 'solid', top: [0.914, 0.929, 0.949], bottom: [0.914, 0.929, 0.949], strength: 1 };
  if (!imaging && look !== 'glow') world.light_strength = SKY_LIGHT;
  mapped.push(`background: ${world.mode === 'gradient' ? 'a sky gradient' : 'a solid colour'} as the world (it also lights the scene)`);
  if (!imaging && look !== 'glow') mapped.push(`lighting: the viewer's rig (hemisphere 0.62, sun 0.55) as Blender strengths: sun ${SUN_WATTS}, sky light ${SKY_LIGHT} (the background itself stays at full strength), so a lit element is as bright as in the viewer`);
  const light = imaging ? { sun: 0, color: [1, 1, 1], direction: [0, 0, -1], angle_deg: 8 } : { sun: look === 'glow' ? 1.5 : SUN_WATTS, color: [1, 0.96, 0.88], direction: [-0.35, 0.25, -0.9], angle_deg: 8 };

  // post
  const post = st.post;
  const aoOn = post.ao;
  const bloomOn = cin.bloom || (imaging && imgCfg.boneGlow > 0);
  const bloom = bloomOn
    ? { threshold: imaging ? 0.85 : 0.8, strength: imaging ? Math.min(1, 0.25 * imgCfg.boneGlow) : Math.min(1, cin.bloomStrength * 4), mix: 0, size: Math.round(3 + cin.bloomRadius * 6) }
    : null;
  if (bloom && !cin.bloom) mapped.push('bone glow: a compositor glare around the brightest parts');
  if (aoOn) mapped.push(`ambient occlusion: an Ambient Occlusion node in the materials (radius ${post.aoRadius} m)`);
  if (post.vignette) mapped.push(`vignette: darkness ${post.vignetteDarkness} in the compositor`);
  if (post.dof) mapped.push('depth of field: the camera focus distance is the distance to the target');
  const postSpec = {
    ao: aoOn ? { radius: post.aoRadius, intensity: post.aoIntensity } : null,
    vignette: post.vignette ? { darkness: Math.min(1, post.vignetteDarkness) } : null,
    dof: post.dof ? { fstop: Math.round(Math.min(32, Math.max(0.7, 1.4 / Math.max(post.dofAperture, 0.04))) * 10) / 10 } : null,
    bloom,
  };

  // edges
  const lines: Array<Record<string, unknown>> = [];
  if (!imaging && st.display.edgeAlpha > 0) lines.push({ name: 'Edges', scope: null, color: [0.07, 0.09, 0.12], alpha: st.display.edgeAlpha, thickness: 1.0, crease: false });
  if (imaging && imgCfg.tissueEdges) lines.push({ name: 'TissueEdges', scope: null, color: pal.edge, alpha: 0.25, thickness: 1.0, crease: false });
  if (look === 'glow') {
    if (cin.edgeGlow) {
      lines.push({ name: 'GlowOutline', scope: cin.glowScope === 'focus' ? 'focus' : null, color: rgbHex(cin.glowColor), alpha: Math.min(1, Math.max(0.3, cin.glowStrength * 2)), thickness: 3.0, crease: false });
      if (cin.hiddenOutline !== 'off') lines.push({ name: 'HiddenOutline', scope: 'focus', hidden: true, dashed: cin.hiddenOutline === 'dashed', color: rgbHex(cin.glowColor), alpha: cin.hiddenOutline === 'dashed' ? 0.8 : 0.3, thickness: 2.0, crease: false });
    }
    if (cin.occEdges !== 'off') lines.push({ name: 'OccluderEdges', scope: 'context', color: OCC_EDGE_LIGHT, alpha: OCC_EDGE_PEAK[cin.occEdges], thickness: cin.occEdges === 'strong' ? 2.0 : 1.0, crease: false });
  }
  if (lines.length) mapped.push(`edges: ${lines.length} Freestyle line set${lines.length > 1 ? 's' : ''} (${lines.map((l) => l['name']).join(', ')}); Freestyle needs a render, the viewport does not show it`);
  if (look === 'glow' && cin.glowScope === 'near') approx.push('Edge glow scope "near" is drawn on every element in this export');

  // camera
  let camSpec: Record<string, unknown> | null = null;
  let cam = o.camera ? scene.camera : null;
  if (o.camera && !cam && scene.bounds) cam = threeQuarterCamera(scene.bounds);
  if (cam) {
    camSpec = { location: vr(toBlenderPoint(cam.position, o.target, scene.originShift)), target: vr(toBlenderPoint(cam.target, o.target, scene.originShift)), fov_y_deg: r4(cam.fovY), aspect: r4(cam.aspect), ortho_height: cam.orthoHeight ? r4(cam.orthoHeight) : null };
    mapped.push(`camera: position, target and vertical field of view (${r4(cam.fovY)} degrees), converted from Y up to Z up${o.target === 'bonsai' ? ', IFC coordinates' : ', minus the model origin shift'}`);
  }
  const clip = buildClip(st, scene, o, cam, { approx, none });
  if (clip.planes.length) mapped.push(`section: ${clip.planes.length} clip plane${clip.planes.length > 1 ? 's' : ''} as a shader node group that makes the cut-away part transparent (a boolean would change the meshes)`);
  if (clip.planes.length && st.section.caps) none.push('Section caps (the filled cut faces) are not made; the cut shows the inside of the elements.');
  if (clip.slab) mapped.push('MRI slab: inside the slab the elements are grey, outside they are faint');
  else if (look === 'mri') none.push('MRI slab: no focus or model bounds to place it.');

  // not mapped
  if (st.clearance.enabled) none.push('Clearance colouring (red, amber and blue by distance to the focus) is not exported.');
  if (cin.fogStrength > 0 && cin.dressing && !imaging) none.push('Distance fog of the scene dressing.');
  if (cin.groundShadow) none.push('The ground shadow plane.');
  if (cin.grade.enabled && st.xray && !imaging) none.push('Depth-graded ghosting (cooler and darker with depth).');
  if (lk && occMode === 'recompute' && Object.values(st.classStyles).some((c) => c && (c.alphaMin !== undefined || c.alphaMax !== undefined))) none.push('Per-class alphaMin and alphaMax of the class styles are not applied when Blender recomputes the opacities (the exported ones include them).');
  if (cin.sweep.enabled || cin.reveal || cin.flyTo || cin.autoOrbit) none.push('Animated effects (reveal, sweep, fly-to, auto orbit) are not exported: the script sets one still look.');
  if (post.motionBlur > 0) none.push('Motion blur.');
  if (imaging && imgCfg.style === 'mri' && imgCfg.mri.scan) none.push('The MRI scan animation: the slab sits at the "position" setting.');
  if (imaging && imgCfg.autoExposure) approx.push('Automatic exposure of the radiograph is replaced by a constant.');
  mapped.push('colour management: Standard view transform (the viewer draws colours straight to the screen, no tone mapping)');
  mapped.push(`render engine ${o.engine === 'cycles' ? 'Cycles (CPU)' : 'EEVEE'} with ${o.engine === 'cycles' ? 48 : 64} samples`);
  if (!clip.planes.length && !clip.peel && !clip.slab) mapped.push('no section or cut in this style');

  const aspect = cam?.aspect ?? 1.6;
  const resX = 1280;
  const resY = Math.max(64, Math.round(resX / aspect));
  const img = {
    palette: Object.fromEntries(Object.entries(pal).map(([k, v]) => [k, v])),
    exposure: imgCfg.exposure,
    contrast: imgCfg.contrast,
    bone_glow: imgCfg.boneGlow,
    tissue_edges: imgCfg.tissueEdges,
    k_tissue: K_TISSUE,
    k_bone: K_BONE,
    bone_density: BONE_DENSITY,
    thickness_m: imgCfg.autoExposure ? 0.45 : 0.25,
    mri: { grey0: MRI_G0, grey1: MRI_G1, k: MRI_GK, faint: 0.12 },
  };
  const spec: Record<string, unknown> = {
    name: inp.name,
    id: inp.id,
    look,
    engine: o.engine === 'cycles' ? 'CYCLES' : 'EEVEE',
    target: o.target,
    render: { engine: o.engine === 'cycles' ? 'CYCLES' : 'EEVEE', samples: o.engine === 'cycles' ? 48 : 64, resolution: [resX, resY] },
    view_transform: 'Standard',
    exposure: 0.0,
    world,
    light,
    ink: [...INK_COLOUR],
    ghost_fill_ink: FILL_INK,
    ghost_rim_ink: RIM_INK,
    roles,
    occluders: occMode,
    occ: {
      alpha_min: st.sightlines.alphaMin,
      alpha_max: st.sightlines.alphaMax,
      gamma: st.sightlines.gamma,
      far_weight: st.sightlines.farWeight,
      scope: st.sightlines.occluderScope ?? 'all',
      far_mode: st.farMode,
      layer_weighting: st.sightlines.layerWeighting ?? 'front',
      layer_falloff: st.sightlines.layerFalloff,
      layer_budget: st.sightlines.layerBudget,
      samples_per_object: st.sightlines.samplesPerObject,
      max_samples: st.sightlines.maxSamples,
      tiers_mode: st.tiersMode,
      tiers: st.tiers,
      tier_weight: DEFAULT_TIER_SETTINGS.tierWeight,
      tier_alpha_min: DEFAULT_TIER_SETTINGS.tierAlphaMin,
      ghost_below: GHOST_BELOW,
    },
    focus_front: focusFront,
    ghost_cull_back: ghostable,
    highlight: { enabled: o.highlight, color: [...SELECT_TINT], mix: SELECT_MIX },
    imaging: imaging ? img : img,
    post: postSpec,
    edges: { lines, crease_angle_deg: 100 },
    clip,
  };
  return { style: spec, mapped, approx, none, look, clip, camera: camSpec, occMode, focusFront };
}

// ---------------------------------------------------------------- elements

function buildElements(inp: BlenderScriptInput, look: Look, none: string[], approx: string[]): { elements: Record<string, unknown>; counts: BlenderScriptResult['counts'] } {
  const { scene, options: o, style: st } = inp;
  const focusSet = new Set(st.focusClasses);
  const ctxSet = new Set(st.ctxClasses);
  const hasFocusClass = scene.classes.some((c) => focusSet.has(c.ifcClass));
  const live = o.elements === 'ids' && scene.roleIds !== null;
  const cap = Math.max(0, Math.floor(o.maxIds));
  let truncated = false;
  const take = (ids: readonly string[]): string[] => {
    const u = [...new Set(ids)].sort();
    if (u.length > cap) {
      truncated = true;
      return u.slice(0, cap);
    }
    return u;
  };
  const classes: Record<string, unknown> = {};
  for (const c of [...scene.classes].sort((a, b) => (a.ifcClass < b.ifcClass ? -1 : 1))) {
    let r: RoleName = 'other';
    if (!live) r = focusSet.has(c.ifcClass) ? 'focus' : ctxSet.has(c.ifcClass) && hasFocusClass ? 'context' : 'other';
    const cs = st.classStyles[c.ifcClass];
    const color = cs?.color ?? c.color;
    classes[c.ifcClass] = { role: r, color: vr(color), density: Math.round(c.density * 100) / 100, count: c.count, hidden: cs?.hidden === true };
  }
  if (!live && !hasFocusClass && st.xray && look !== 'solid') approx.push('No element of a focus class and no selection: nothing is ghosted, as in the viewer');
  if (!live && hasFocusClass && st.xray) approx.push('The focus is the elements of the focus classes and the context is the context classes (no selection was exported)');
  const roleIds: Record<string, string[]> = { focus: [], context: [], other: [] };
  let focusIds = 0;
  let contextIds = 0;
  if (live && scene.roleIds) {
    roleIds['focus'] = take(scene.roleIds.focus);
    roleIds['context'] = take(scene.roleIds.context);
    focusIds = roleIds['focus']!.length;
    contextIds = roleIds['context']!.length;
  }
  const hidden = o.elements === 'ids' ? take(scene.hiddenIds) : [];
  const tintsAll = o.tints && o.elements === 'ids' ? Object.keys(scene.tints).sort() : [];
  const tintKeys = tintsAll.slice(0, cap);
  if (tintsAll.length > cap) truncated = true;
  const tints: Record<string, number[]> = {};
  for (const k of tintKeys) tints[k] = vr(scene.tints[k]!);
  let lookSpec: Record<string, unknown> | null = null;
  let lookIds = 0;
  let palette = 0;
  let ghosted = 0;
  if (o.elements === 'ids' && scene.look) {
    const enc = encodeLook(scene.look);
    lookIds = scene.look.elements.length;
    palette = enc.palette.length;
    ghosted = scene.look.elements.filter((e) => e.role === 'g').length;
    lookSpec = {
      source: scene.look.source,
      opacity: scene.look.opacity,
      palette: enc.palette,
      groups: enc.groups,
      occ: scene.look.occ ? encodeOcc(scene.look.occ) : null,
    };
  }
  if (truncated && !lookSpec) none.push(`GlobalId lists are capped at ${cap}: the longer ones were cut (focus ${scene.roleIds?.focus.length ?? 0}, context ${scene.roleIds?.context.length ?? 0}, hidden ${scene.hiddenIds.length}, tinted ${tintsAll.length}). Raise the cap in the export dialog or the operator parameter maxIds.`);
  return { elements: { classes, role_ids: roleIds, hidden_ids: hidden, tints, look: lookSpec }, counts: { classes: scene.classes.length, focusIds, contextIds, hiddenIds: hidden.length, tints: tintKeys.length, planes: 0, truncated, lookIds, palette, ghosted, occluders: 'exported', focusFront: false, groups: [] } };
}

// ---------------------------------------------------------------- header

function wrap(prefix: string, text: string, width = 112): string[] {
  const words = text.split(' ');
  const out: string[] = [];
  let cur = prefix;
  for (const w of words) {
    if (cur.length + w.length + 1 > width && cur.trim().length > prefix.trim().length) {
      out.push(cur);
      cur = '#     ' + w;
    } else cur += (cur.endsWith(' ') || cur === prefix ? '' : ' ') + w;
  }
  out.push(cur);
  return out;
}

export function generateBlenderScript(inp: BlenderScriptInput): BlenderScriptResult {
  const built = buildStyle(inp);
  const { elements, counts } = buildElements(inp, built.look, built.none, built.approx);
  counts.planes = built.clip.planes.length;
  counts.occluders = built.occMode;
  counts.focusFront = built.focusFront;
  const sc = inp.scene;
  const o = inp.options;
  const notMapped = [...built.none];
  built.style['not_mapped'] = notMapped;
  let modelBounds: number[] | null = null;
  if (sc.bounds) {
    const lo = [Infinity, Infinity, Infinity];
    const hi = [-Infinity, -Infinity, -Infinity];
    for (let i = 0; i < 8; i++) {
      const c = toBlenderPoint([i & 1 ? sc.bounds[3] : sc.bounds[0], i & 2 ? sc.bounds[4] : sc.bounds[1], i & 4 ? sc.bounds[5] : sc.bounds[2]], o.target, sc.originShift);
      for (let a = 0; a < 3; a++) {
        lo[a] = Math.min(lo[a]!, c[a]!);
        hi[a] = Math.max(hi[a]!, c[a]!);
      }
    }
    modelBounds = vr([...lo, ...hi]);
  }
  const groups = sc.groups ?? [];
  counts.groups = groups.map((g) => ({ name: g.name, taken: g.ids.length, matched: g.matched, enabled: g.enabled }));
  const snake = (k: string): string => k.replace(/[A-Z]/g, (c) => '_' + c.toLowerCase());
  const groupsSpec = groups.map((g) => ({
    name: g.name,
    match: g.match,
    enabled: g.enabled,
    collection: g.collection,
    settings: Object.fromEntries(Object.entries(g.settings).filter(([k]) => k !== 'collection').map(([k, v]) => [snake(k), v])),
    ids: g.ids,
  }));
  if (groups.length) built.mapped.push(`settings groups: ${groups.length} group${groups.length === 1 ? '' : 's'} (${groups.map((g) => `${g.name} ${g.ids.length}`).join(', ')}); each is a collection${groups.some((g) => hasMaterialSettings(g.settings)) ? ' and, when it changes the material, one shared node group XRAY_GROUP_<name> with the inputs Opacity, Desaturate, Emission strength and Colour mix' : ''}; the first group that lists an element wins`);
  const sceneSpec: Record<string, unknown> = { camera: built.camera, keep_camera: false, units: 'metres', origin_shift_ifc: vr(sc.originShift), model_bounds: modelBounds };
  const L: string[] = [];
  L.push('# =====================================================================================================================');
  L.push('# X-ray viewer style for Blender');
  L.push('# =====================================================================================================================');
  L.push(`# Style:      ${inp.name} (${inp.id}), look: ${LOOK_LABEL[built.look]}`);
  L.push(`# Generated:  ${inp.date} by the X-ray viewer ${inp.viewerVersion}`);
  if (o.includeModelName && sc.modelName) L.push(`# Model:      ${sc.modelName.replace(/[\r\n]/g, ' ')}`);
  L.push(`# Target:     ${o.target === 'bonsai' ? 'an IFC open in Bonsai (formerly BlenderBIM): IFC coordinates, elements found by GlobalId through the Bonsai API' : 'a glTF/GLB import of the model (tools/ifc2glb.py): elements found by the GlobalId in the object name or custom properties'}`);
  if (inp.ifcFile) L.push(`# IFC file:   ${inp.ifcFile.replace(/[\r\n]/g, ' ')} (saved with this script): ${o.target === 'bonsai' ? 'open it in Bonsai first (Blender: Add > Open IFC Project), then run this script' : 'import the glTF/GLB made from it, then run this script'}`);
  L.push(`# Blender:    4.2 LTS to 5.x, ${o.engine === 'cycles' ? 'Cycles (CPU)' : 'EEVEE'}. Other versions: the script prints what it could not do.`);
  L.push('#');
  L.push('# HOW TO RUN');
  L.push('#   1. Open the model in Blender (Bonsai: open the IFC; glTF: File > Import > glTF 2.0 of the .glb).');
  L.push('#   2. Either run it from a terminal:   blender your-file.blend --python this-script.py');
  L.push('#      or open the Text Editor, paste this whole file (Ctrl+V), and press Run Script (Alt+P).');
  L.push('#   Run it again after you edit the settings below: it replaces its own XRAY_* materials, node groups, camera,');
  L.push('#   light, world and collections, and puts your own materials back first, so nothing piles up.');
  L.push('#   Set RENDER_OUTPUT (just above the runtime part) to a file path to also render one still. Nothing is written otherwise.');
  L.push('#');
  L.push('# GHOSTING (opacity of the elements in the way of the focus)');
  L.push(`#   STYLE["occluders"] is "${built.occMode}" in this file. "exported": each element has the opacity the viewer showed (ELEMENTS["look"]).`);
  L.push('#   To ghost for another view: move the camera in Blender, set STYLE["occluders"] = "recompute" and SCENE["keep_camera"] = True, run the script again.');
  L.push('#   It then casts rays from the focus toward the scene camera (scene.ray_cast), counts what is crossed and applies the viewer\'s formula.');
  L.push('#');
  L.push('# CUSTOM PROPERTIES (on every object the script matched; usable in drivers and in Geometry Nodes through Attribute or Object Info)');
  L.push('#   xray.gid    the GlobalId of the IFC element             xray.class  the IFC class (IfcWall ...)');
  L.push('#   xray.role   focus, occluder, context, normal or hidden  xray.group  the name of the settings group that took it, or ""');
  L.push('#   xray.alpha  the opacity the script gave it (1 solid)    (xray._orig is the script\'s own bookkeeping to put your materials back)');
  L.push('#');
  L.push('# MAPPED');
  for (const m of built.mapped) L.push(...wrap('#   - ', m));
  L.push('#');
  L.push('# APPROXIMATED');
  if (built.approx.length === 0) L.push('#   (nothing)');
  for (const m of built.approx) L.push(...wrap('#   - ', m));
  L.push('#');
  L.push('# NOT MAPPED (listed again when the script runs)');
  if (notMapped.length === 0) L.push('#   (nothing)');
  for (const m of notMapped) L.push(...wrap('#   - ', m));
  L.push('# =====================================================================================================================');
  L.push('');
  L.push('# ---- THE LOOK: edit these values and run again ---------------------------------------------------------------------');
  L.push(`STYLE = ${pyLiteral(built.style)}`);
  L.push('');
  L.push('# The elements: by IFC class, and by GlobalId where the viewer knew them (the focus and context of the selection,');
  L.push('# hidden elements, per-element colours). Colours are sRGB 0..1. density: relative x-ray density of the material.');
  L.push(`ELEMENTS = ${pyLiteral(elements)}`);
  L.push('');
  L.push(`SCENE = ${pyLiteral(sceneSpec)}`);
  L.push('');
  L.push('# ---- SETTINGS GROUPS: edit and run again ---------------------------------------------------------------------------');
  L.push('# A group is a name, the elements it takes ("ids": GlobalIds, resolved when the script was made, so Blender needs no IFC properties) and the');
  L.push('# settings its elements get. The first group that lists an element wins; an element in no group keeps the look above. "match" is only a');
  L.push('# label that says why the elements are here. To restyle: change "settings" (colour as "#rrggbb", opacity, desaturate, emission_colour,');
  L.push('# emission_strength, roughness, metallic, wireframe, cast_shadows, holdout, visible_in_render, visible_in_viewport, show_in_front, pass_index)');
  L.push('# or "collection", add or remove GlobalIds in "ids", set "enabled" to False to switch a group off, and run the script again: it replaces its');
  L.push('# own groups. Each group is a collection; a group that changes the material has ONE node group, XRAY_GROUP_<name>, whose inputs (Opacity,');
  L.push('# Desaturate, Emission strength, Colour mix) you can also change in Blender (Shader Editor) to restyle all its objects at once.');
  L.push(`GROUPS = ${groups.length ? pyLiteral(groupsSpec) : '[]'}`);
  L.push('');
  L.push('RENDER_OUTPUT = None   # for example "//xray-look.png" to render a still next to the .blend file');
  L.push('');
  const text = L.join('\n') + '\n' + RUNTIME.replace(/\r\n/g, '\n');
  return { text, look: built.look, mapped: built.mapped, approximated: built.approx, notMapped, counts };
}
