// The interactive 3D mini-model inside a field page (docs/design/field-export-review.md section 5), built as the second runtime entry `field3d`
// (src/field/field3d.ts, vite.field.config.ts). It is not part of the page's own script: the page stores it as gzip + base64 and the runtime
// (src/field/model3d.ts) inflates and starts it only when the person taps "Rotate 3D". Until then it costs nothing.
//
// Renderer: the three.js minimum (WebGLRenderer, Mesh, Lambert, two lights, a clipping plane) and OrbitControls. No loaders: the geometry is the
// own pack `xm1` (modelPack.ts), flat shaded, one colour per batch. Z is up (the frame of the pack), so nothing is converted.
// Drawing is on demand: a frame is drawn when the camera, the cut, the size or the selection changes and during a fly, never in idle.
// Pins and captions are an HTML layer over the canvas (44 px hit areas, the caption layout of the 3D pictures). The device position is not read here:
// the page script gives a bearing to an issue, and that only sets which side the camera comes from.

import { BufferAttribute, BufferGeometry, Color, DirectionalLight, DoubleSide, HemisphereLight, Mesh, MeshBasicMaterial, MeshLambertMaterial, PerspectiveCamera, Plane, Raycaster, RingGeometry, Scene, Vector2, Vector3, WebGLRenderer } from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { dequantise, fromBase64, gunzipBytes, unpackXm1 } from './modelPack';
import type { Xm1 } from './modelPack';
import { SEE_TARGETS, desaturateOf, ghostRgb, hasKinds, isGhosted, opacityOf, parseSee } from './seeThrough3d';
import type { SeePref, SeeTarget } from './seeThrough3d';
import type { XoApi, XoPin } from './xo';

export interface View3dOptions {
  host: HTMLElement;
  xo: XoApi;
  /** The packed model: base64 of the gzip of the xm1 bytes. */
  text: string;
  /** The WebGL context was lost: the page goes back to the picture. */
  onLost(): void;
  /** What See through was left at on this page (remembered by the page: the runtime gives these two). Absent: off, nothing is kept. */
  see?: { load(): string | null; save(text: string): void };
  /** The person closed 3D: back to the picture (no button does this on a field page any more: the inset swaps, the picture stays under the model). */
  onClose?(): void;
}

export interface View3dState {
  frames: number;
  cam: [number, number, number];
  target: [number, number, number];
  cut: number;
  selected: number | null;
  flying: boolean;
  triangles: number;
  levels: string[];
  top: boolean;
  /** See through: on, the target, the slider (0..1), and how many batches are faded now. */
  see: { on: boolean; target: SeeTarget; s: number; ghosted: number; opacity: number; desaturate: number };
}

export interface View3d {
  close(): void;
  state(): View3dState;
  /** Fly (or jump) to an issue. */
  show(n: number): void;
}

/** The step of the Cut buttons, metres. */
export const CUT_STEP = 0.5;
const FLY_MS = 600;
const HOME_TILT = 40;
const ISSUE_DISTANCE = 8;
const ISSUE_TILT = 35;
/** The room around an issue that stays in view, metres: the camera never comes closer than this (walls and openings give the pin its place). */
export const ISSUE_RADIUS = 5;
const FOV = 45;
const FADE_DISTANCE = 30;

const CSS = `
.xo-3d.xf3d-on>img,.xo-3d.xf3d-on>svg,.xo-3d.xf3d-on>.xo-3dcaps,.xo-3d.xf3d-on>.xf3d-open{display:none!important}
.xf3d-canvas{position:absolute;inset:0;width:100%;height:100%;display:block;touch-action:none;outline:none}
.xf3d-layer{position:absolute;inset:0;overflow:hidden;pointer-events:none;line-height:1.3}
.xf3d-layer .xf3d-pin{position:absolute;left:0;top:0;width:44px;height:44px;min-height:0;margin:-22px 0 0 -22px;padding:0;border:0;border-radius:0;box-shadow:none;background:transparent;pointer-events:auto;cursor:pointer;display:grid;place-items:center;will-change:transform;touch-action:none}
.xf3d-layer .xf3d-pin[hidden]{display:none}
.xf3d-pin i{display:grid;place-items:center;min-width:24px;height:24px;border-radius:12px;box-sizing:border-box;padding:0 4px;border:1.5px solid #10151c;font:700 11px/1 system-ui,sans-serif;font-style:normal}
.xf3d-pin.task i{transform:scale(1.25)}
.xf3d-pin.opp:not(.sel) i{transform:scale(.8)}
.xf3d-pin.sel i{border:3px solid #e5322d;box-shadow:0 0 0 2px #fff}
.xf3d-pin:focus-visible i{outline:2px solid #1a73e8;outline-offset:2px}
.xf3d-layer .xg-cap{position:absolute;font:600 11px system-ui,sans-serif;line-height:1.3;color:#1c2430;white-space:nowrap;padding:0 3px;text-shadow:0 0 3px #fff,0 0 3px #fff,0 0 2px #fff}
.xf3d-bar{position:absolute;inset:6px;display:flex;flex-direction:column;align-items:flex-end;justify-content:flex-end;gap:6px;pointer-events:none;line-height:1}
.xf3d-bar #xf3d-more{flex:none;font-size:22px}
.xf3d-menu{pointer-events:auto;box-sizing:border-box;width:264px;max-width:100%;min-height:0;overflow-y:auto;overscroll-behavior:contain;display:flex;flex-direction:column;gap:10px;padding:10px;color:#1c2430;background:#fff;border:1px solid #8793a2;border-radius:10px;box-shadow:0 2px 10px rgba(0,0,0,.4)}
.xf3d-menu[hidden]{display:none}
.xf3d-grp{flex:none;display:flex;flex-wrap:wrap;gap:6px}
.xf3d-grp>span{flex:1 0 100%;font-size:13px;font-weight:600;color:#455163}
.xf3d-grp button{flex:1 1 auto;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.xf3d-bar button{pointer-events:auto;font:inherit;font-size:14px;line-height:1;color:#1c2430;background:#fff;border:1px solid #8793a2;border-radius:8px;min-width:48px;min-height:44px;padding:0 10px;cursor:pointer;touch-action:manipulation}
.xf3d-bar #xf3d-more{box-shadow:0 1px 4px rgba(0,0,0,.4)}
.xf3d-bar button[aria-pressed=true]{background:#1558c8;border-color:#1558c8;color:#fff}
.xf3d-bar button:focus-visible{outline:2px solid #1a73e8;outline-offset:2px}
.xf3d-bar button:disabled{opacity:.5}
.xf3d-see{flex:1 0 100%;min-width:0;display:flex;flex-direction:column;gap:4px}
.xf3d-see[hidden]{display:none}
.xf3d-see select{min-width:0;width:100%;text-overflow:ellipsis;font:inherit;font-size:16px;color:#1c2430;background:#fff;border:1px solid #8793a2;border-radius:6px;min-height:44px;padding:0 4px}
.xf3d-see label{display:flex;align-items:center;gap:8px;min-height:44px;min-width:0;font-size:14px;font-weight:600}
.xf3d-see input[type=range]{flex:1 1 auto;min-width:0;height:36px;margin:0;accent-color:#1558c8;touch-action:manipulation}
.xf3d-see :is(select,input):focus-visible{outline:2px solid #1a73e8;outline-offset:2px}
@media (prefers-reduced-motion:reduce){.xf3d-pin{transition:none}}
`;

/**
 * How far from a point to stand, looking at it, so that a sphere of `radius` metres around it fits a view of `aspect` (width over height) and a vertical
 * field of view of `fovDeg`: the narrower side decides. Kept between `min` and `max` metres.
 */
export function framingDistance(radius: number, aspect: number, fovDeg: number, min: number, max: number): number {
  const half = (fovDeg * Math.PI) / 360;
  const narrow = Math.atan(Math.tan(half) * Math.min(1, Math.max(0.05, aspect)));
  return Math.min(max, Math.max(min, radius / Math.sin(narrow)));
}

/** The size of the red ring at a distance: it keeps about the same size on the screen, between 1 and 3 times the ring at 16 m. */
export const ringScale = (dist: number): number => Math.min(3, Math.max(1, dist / 16));

const ease = (t: number): number => (t < 0.5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2);

/** The camera for looking at `target` from `dist` metres at `tilt` degrees over the horizon, coming from the compass bearing `from` (degrees clockwise from north, the side the camera is on). */
export function cameraFor(target: readonly [number, number, number], dist: number, tilt: number, from: number): [number, number, number] {
  const a = (from * Math.PI) / 180;
  const t = (tilt * Math.PI) / 180;
  return [target[0] + Math.sin(a) * Math.cos(t) * dist, target[1] + Math.cos(a) * Math.cos(t) * dist, target[2] + Math.sin(t) * dist];
}

/** The side the camera comes from for an issue: where the person is, when the page knows (the bearing from the device to the issue, turned round); else the south-east. */
export const sideOf = (info: { b: number } | null): number => (info ? (info.b + 180) % 360 : 150);

export async function open3d(o: View3dOptions): Promise<View3d> {
  const model: Xm1 = unpackXm1(await gunzipBytes(fromBase64(o.text)));
  const { host, xo } = o;
  const reduced = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);

  const style = document.createElement('style');
  style.id = 'xf3d-css';
  style.textContent = CSS;
  document.head.append(style);

  const canvas = document.createElement('canvas');
  canvas.className = 'xf3d-canvas';
  canvas.tabIndex = 0;
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', '3D model around the issues. Drag to turn, pinch to zoom, two fingers to move.');
  const renderer = new WebGLRenderer({ canvas, antialias: dpr < 2, alpha: false, powerPreference: 'default' });
  renderer.setPixelRatio(dpr);
  renderer.setClearColor(0xe9edf2, 1);
  renderer.localClippingEnabled = true;

  const scene = new Scene();
  scene.add(new HemisphereLight(0xffffff, 0x8d96a3, 1.9));
  const sun = new DirectionalLight(0xffffff, 1.9);
  sun.position.set(0.5, -0.7, 1);
  scene.add(sun);

  const pins = model.pins;
  const pinOf = new Map(pins.map((p) => [p.n, p] as const));
  const xpin = new Map<number, XoPin>(xo.pins.map((p) => [p.n, p] as const));

  // the geometry: one mesh per batch, positions in metres relative to the origin of the model
  const cutPlane = new Plane(new Vector3(0, 0, -1), 0);
  const mats = new Map<number, MeshLambertMaterial>();
  const matOf = (rgb: number): MeshLambertMaterial => {
    let m = mats.get(rgb);
    if (!m) { m = new MeshLambertMaterial({ color: new Color(rgb), flatShading: true, side: DoubleSide, clippingPlanes: [cutPlane] }); mats.set(rgb, m); }
    return m;
  };
  // See through: a batch is drawn with the opaque material, or, when faded, with a translucent one that writes no depth (three.js draws the translucent
  // after the opaque, farthest first); the colour of the faded ones is the studio's grey ghost, one material per colour
  const ghostMats = new Map<number, MeshLambertMaterial>();
  const ghostOf = (rgb: number): MeshLambertMaterial => {
    let m = ghostMats.get(rgb);
    if (!m) { m = new MeshLambertMaterial({ color: new Color(ghostRgb(rgb, desaturateOf(pref.s))), flatShading: true, side: DoubleSide, transparent: true, opacity: opacityOf(pref.s), depthWrite: false, clippingPlanes: [cutPlane] }); ghostMats.set(rgb, m); }
    return m;
  };
  const meshes: Mesh[] = [];
  const parts: Array<{ mesh: Mesh; rgb: number; k: number; hl: boolean; ghost: boolean }> = [];
  const kinds = hasKinds(model);
  const pref: SeePref = parseSee(o.see?.load() ?? null);
  if (!kinds && pref.target !== 'all') pref.target = 'all';
  const box = { min: [Infinity, Infinity, Infinity], max: [-Infinity, -Infinity, -Infinity] };
  let triangles = 0;
  for (const c of model.clusters) {
    for (const b of c.batches) {
      const g = new BufferGeometry();
      g.setAttribute('position', new BufferAttribute(dequantise(c.box, b.positions), 3));
      g.setIndex(new BufferAttribute(b.indices, 1));
      g.computeBoundingSphere();
      const m = new Mesh(g, matOf(b.rgb));
      m.matrixAutoUpdate = false;
      scene.add(m);
      meshes.push(m);
      parts.push({ mesh: m, rgb: b.rgb, k: b.k ?? 0, hl: b.hl, ghost: false });
      triangles += b.indices.length / 3;
    }
    for (let k = 0; k < 3; k++) { box.min[k] = Math.min(box.min[k]!, c.box[k]!); box.max[k] = Math.max(box.max[k]!, c.box[k + 3]!); }
  }
  for (const p of pins) { box.min[0] = Math.min(box.min[0]!, p.x); box.min[1] = Math.min(box.min[1]!, p.y); box.max[0] = Math.max(box.max[0]!, p.x); box.max[1] = Math.max(box.max[1]!, p.y); box.min[2] = Math.min(box.min[2]!, p.z); box.max[2] = Math.max(box.max[2]!, p.z); }
  const extent = Math.max(10, Math.hypot(box.max[0]! - box.min[0]!, box.max[1]! - box.min[1]!, box.max[2]! - box.min[2]!));

  const ringMat = new MeshBasicMaterial({ color: 0xe5322d, side: DoubleSide, depthTest: false, transparent: true });
  const ring = new Mesh(new RingGeometry(0.55, 0.75, 48), ringMat);
  ring.renderOrder = 10;
  ring.visible = false;
  scene.add(ring);

  const camera = new PerspectiveCamera(FOV, 1, 0.1, extent * 6);
  camera.up.set(0, 0, 1);
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = false;
  controls.screenSpacePanning = true;
  controls.minDistance = 1.5;
  controls.maxDistance = extent * 2.5;
  controls.maxPolarAngle = Math.PI * 0.495;

  // ---- the layer of pins and captions, and the buttons
  host.classList.add('xf3d-on');
  host.dataset['xf3d'] = 'loading';
  host.dataset['frames'] = '0';
  const layer = document.createElement('div');
  layer.className = 'xf3d-layer';
  const capLayer = document.createElement('div');
  capLayer.className = 'xf3d-layer';
  const pinBtns = new Map<number, HTMLButtonElement>();
  for (const p of pins) {
    const x = xpin.get(p.n);
    const b = document.createElement('button');
    b.type = 'button';
    // a dispatch page: a task is larger, an if-time issue smaller (the row of the table has the role)
    const row = document.getElementById(`xo-r${p.n}`)?.classList;
    b.className = `xf3d-pin${row?.contains('xo-task') ? ' task' : row?.contains('xo-opp') ? ' opp' : ''}`;
    b.dataset['n'] = String(p.n);
    b.setAttribute('aria-label', `Issue ${p.n}${x ? ` ${x.t}` : ''}`);
    const i = document.createElement('i');
    i.textContent = String(p.n);
    i.style.background = x?.c ?? '#9aa3af';
    i.style.color = ink(x?.c ?? '#9aa3af');
    b.append(i);
    b.addEventListener('click', () => { if (xo.sel() !== p.n) xo.select(p.n); else show(p.n); });
    layer.append(b);
    pinBtns.set(p.n, b);
  }
  const levels = levelsOf(pins, xo);
  const bar = document.createElement('div');
  bar.className = 'xf3d-bar';
  const btn = (id: string, text: string, label: string, on: () => void, pressed?: boolean, into: HTMLElement = bar): HTMLButtonElement => {
    const b = document.createElement('button');
    b.type = 'button'; b.id = id; b.textContent = text; b.setAttribute('aria-label', label);
    if (pressed !== undefined) b.setAttribute('aria-pressed', String(pressed));
    b.addEventListener('click', on);
    into.append(b);
    return b;
  };
  // one button on the picture; everything else is in its panel, which stays open while the cut or the fade is adjusted
  const menu = document.createElement('div');
  menu.className = 'xf3d-menu'; menu.id = 'xf3d-menu'; menu.hidden = true;
  menu.setAttribute('role', 'group');
  menu.setAttribute('aria-label', '3D view options');
  bar.append(menu);
  const moreBtn = btn('xf3d-more', '\u22ef', '3D view options: levels, cut, see through', () => setMenu(menu.hidden));
  moreBtn.setAttribute('aria-expanded', 'false');
  moreBtn.setAttribute('aria-controls', 'xf3d-menu');
  function setMenu(open: boolean): void {
    menu.hidden = !open;
    moreBtn.setAttribute('aria-expanded', String(open));
  }
  const onOutside = (e: Event): void => { if (!menu.hidden && !bar.contains(e.target as Node)) setMenu(false); };
  document.addEventListener('pointerdown', onOutside, true);
  bar.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !menu.hidden) { e.stopPropagation(); setMenu(false); moreBtn.focus(); } });
  const group = (title: string): HTMLElement => {
    const g = document.createElement('div');
    g.className = 'xf3d-grp';
    g.setAttribute('role', 'group');
    g.setAttribute('aria-label', title);
    const t = document.createElement('span');
    t.textContent = title;
    g.append(t);
    menu.append(g);
    return g;
  };
  const chips: Array<{ name: string; b: HTMLButtonElement }> = [];
  if (levels.length > 1) {
    const row = group('Level');
    for (const l of levels) chips.push({ name: l.name, b: btn(`xf3d-lv-${chips.length}`, l.name || 'No level', `Show level ${l.name || 'without a name'}`, () => showLevel(l.name), false, row) });
  }
  const cutRow = group('Cut');
  btn('xf3d-cutm', 'Cut -', 'Lower the cut by half a metre', () => moveCut(-CUT_STEP), undefined, cutRow);
  btn('xf3d-cutp', 'Cut +', 'Raise the cut by half a metre', () => moveCut(CUT_STEP), undefined, cutRow);
  const viewRow = group('View');
  const topBtn = btn('xf3d-top', 'Top', 'Look from above', () => setTop(!top), false, viewRow);
  btn('xf3d-home', 'Reset', 'Reset the view: all issues', () => home(), undefined, viewRow);
  const seeBtn = btn('xf3d-see', 'See through', 'See through the outside of the building', () => setSee({ on: !pref.on }), pref.on, viewRow);
  seeBtn.setAttribute('aria-controls', 'xf3d-seerow');
  // shown when See through is on: what to see through, and one slider that lowers the opacity and the colour together
  const seeRow = document.createElement('div');
  seeRow.className = 'xf3d-see';
  seeRow.id = 'xf3d-seerow';
  seeRow.setAttribute('role', 'group');
  seeRow.setAttribute('aria-label', 'See through');
  const seeSel = document.createElement('select');
  seeSel.id = 'xf3d-see-target';
  seeSel.setAttribute('aria-label', 'What to see through');
  for (const [v, text] of SEE_TARGETS) { if (!kinds && v !== 'all') continue; const op = document.createElement('option'); op.value = v; op.textContent = text; seeSel.append(op); }
  const seeLab = document.createElement('label');
  seeLab.append('Fade');
  const seeRange = document.createElement('input');
  seeRange.type = 'range'; seeRange.id = 'xf3d-see-amount'; seeRange.min = '0'; seeRange.max = '1'; seeRange.step = '0.01';
  seeRange.setAttribute('aria-label', 'How much the outside fades: opacity and colour together');
  seeLab.append(seeRange);
  seeRow.append(seeSel, seeLab);
  viewRow.append(seeRow);
  seeSel.addEventListener('change', () => setSee({ target: seeSel.value as SeeTarget }));
  seeRange.addEventListener('input', () => setSee({ s: Number(seeRange.value) }));
  host.append(canvas, layer, capLayer, bar);

  // ---- state
  let cutBase = Math.max(...pins.map((p) => p.cut));
  let cutOff = 0;
  let selected: number | null = null;
  let top = false;
  let frames = 0;
  let queued = false;
  let flying = false;
  let closed = false;
  let levelName: string | null = null;
  const tmp = new Vector3();
  const ray = new Raycaster();

  const cutNow = (): number => cutBase + cutOff;
  function setCut(): void { cutPlane.constant = cutNow(); }
  function request(): void {
    if (queued || closed) return;
    queued = true;
    requestAnimationFrame(draw);
  }

  function size(): boolean {
    const w = Math.max(1, host.clientWidth), h = Math.max(1, host.clientHeight);
    if (canvas.width === Math.round(w * dpr) && canvas.height === Math.round(h * dpr) && camera.aspect === w / h) return false;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    return true;
  }

  function draw(): void {
    queued = false;
    // paused: the plan is on the stage and the 3D pane is hidden (no size); the camera stays, and the resize brings the next frame
    if (closed || !host.clientWidth || !host.clientHeight) return;
    size();
    setCut();
    camera.updateMatrixWorld();
    renderer.render(scene, camera);
    frames++;
    host.dataset['frames'] = String(frames);
    layoutPins();
  }

  function layoutPins(): void {
    const w = host.clientWidth, h = host.clientHeight;
    const cut = cutNow();
    const capItems: Array<{ id: number; x: number; y: number; w: number; h: number; priority: number }> = [];
    const all: Array<{ x: number; y: number }> = [];
    const XCAP = (window as unknown as { XCAP?: { layout(items: unknown[], o: unknown): { placed: Array<{ id: number; x: number; y: number }>; hidden: number[] }; width(n: number): number; height(): number } }).XCAP;
    for (const p of pins) {
      const b = pinBtns.get(p.n)!;
      tmp.set(p.x, p.y, p.z).project(camera);
      const dist = camera.position.distanceTo(new Vector3(p.x, p.y, p.z));
      // behind the cut (the part of the model above it is gone) or behind the camera: hidden
      const hidden = tmp.z > 1 || tmp.z < -1 || p.z > cut + 0.05;
      b.hidden = hidden;
      b.classList.toggle('sel', p.n === selected);
      if (hidden) continue;
      const sx = (tmp.x * 0.5 + 0.5) * w, sy = (-tmp.y * 0.5 + 0.5) * h;
      b.style.transform = `translate(${sx.toFixed(1)}px,${sy.toFixed(1)}px)`;
      b.style.opacity = dist > FADE_DISTANCE ? '0.45' : '1';
      all.push({ x: sx, y: sy });
      const cap = xpin.get(p.n)?.cap;
      if (cap && XCAP) capItems.push({ id: p.n, x: sx, y: sy, w: XCAP.width(cap.length), h: XCAP.height(), priority: (p.n === selected ? 1e6 : 0) + (dist > FADE_DISTANCE ? 0 : 1) });
    }
    capLayer.textContent = '';
    if (XCAP && capItems.length) {
      const r = XCAP.layout(capItems, { pinR: 12, width: w, height: h, obstacles: all });
      for (const c of r.placed) {
        const s = document.createElement('span');
        s.className = 'xg-cap';
        s.dataset['n'] = String(c.id);
        s.textContent = xpin.get(c.id)?.cap ?? '';
        s.style.left = `${Math.round(c.x)}px`;
        s.style.top = `${Math.round(c.y)}px`;
        capLayer.append(s);
      }
    }
  }

  // ---- the camera: fly, jump, home, top
  let flight = 0;
  function goTo(pos: [number, number, number], target: [number, number, number], instant = reduced): void {
    cancelAnimationFrame(flight);
    const p0 = camera.position.clone(), t0 = controls.target.clone();
    const p1 = new Vector3(...pos), t1 = new Vector3(...target);
    if (instant) { camera.position.copy(p1); controls.target.copy(t1); controls.update(); flying = false; request(); return; }
    const start = performance.now();
    flying = true;
    const step = (now: number): void => {
      if (closed) return;
      const k = Math.min(1, (now - start) / FLY_MS);
      const e = ease(k);
      camera.position.lerpVectors(p0, p1, e);
      controls.target.lerpVectors(t0, t1, e);
      controls.update();
      draw();
      if (k < 1) flight = requestAnimationFrame(step); else flying = false;
    };
    flight = requestAnimationFrame(step);
  }
  function homePose(): { pos: [number, number, number]; target: [number, number, number] } {
    const c: [number, number, number] = [(box.min[0]! + box.max[0]!) / 2, (box.min[1]! + box.max[1]!) / 2, (box.min[2]! + box.max[2]!) / 2];
    const span = Math.max(8, Math.hypot(box.max[0]! - box.min[0]!, box.max[1]! - box.min[1]!) * 1.1);
    return { pos: cameraFor(c, span * 1.1, HOME_TILT, 150), target: c };
  }
  function home(): void {
    levelName = null;
    markLevel();
    cutBase = Math.max(...pins.map((p) => p.cut));
    cutOff = 0;
    setTop(false, true);
    const h = homePose();
    goTo(h.pos, h.target);
  }
  // how far to stand from an issue: far enough that the room around it (ISSUE_RADIUS) fits the pane's narrower side, never closer than ISSUE_DISTANCE
  function issueDistance(): number {
    const w = host.clientWidth, h = host.clientHeight;
    return framingDistance(Math.min(ISSUE_RADIUS, extent / 2), w > 0 && h > 0 ? w / h : 1, FOV, ISSUE_DISTANCE, controls.maxDistance);
  }
  function show(n: number): void {
    const p = pinOf.get(n);
    if (!p) return;
    selected = n;
    levelName = null;
    markLevel();
    cutBase = p.cut;
    cutOff = 0;
    const t: [number, number, number] = [p.x, p.y, p.z];
    setTop(false, true);
    ring.position.set(p.x, p.y, p.z);
    ring.visible = true;
    const d = issueDistance();
    ring.scale.setScalar(ringScale(d));
    goTo(cameraFor(t, d, ISSUE_TILT, sideOf(xo.info(n))), t);
  }
  function showLevel(name: string): void {
    const ps = pins.filter((p) => levelOfPin(xpin.get(p.n)) === name);
    if (!ps.length) return;
    levelName = name;
    markLevel();
    cutBase = Math.max(...ps.map((p) => p.cut));
    cutOff = 0;
    const x0 = Math.min(...ps.map((p) => p.x)), x1 = Math.max(...ps.map((p) => p.x)), y0 = Math.min(...ps.map((p) => p.y)), y1 = Math.max(...ps.map((p) => p.y));
    const z = ps.reduce((a, p) => a + p.z, 0) / ps.length;
    const c: [number, number, number] = [(x0 + x1) / 2, (y0 + y1) / 2, z];
    setTop(false, true);
    goTo(cameraFor(c, Math.max(ISSUE_DISTANCE, Math.hypot(x1 - x0, y1 - y0) * 1.2 + 6), HOME_TILT, 150), c);
  }
  function setTop(on: boolean, silent = false): void {
    top = on;
    topBtn.setAttribute('aria-pressed', String(on));
    topBtn.textContent = on ? '3D' : 'Top';
    topBtn.setAttribute('aria-label', on ? 'Look at the model from the side' : 'Look from above');
    if (silent) return;
    const t = controls.target.clone();
    const d = Math.max(4, camera.position.distanceTo(t));
    if (on) goTo([t.x, t.y - d * 0.001, t.z + d], [t.x, t.y, t.z]);
    else goTo(cameraFor([t.x, t.y, t.z], d, HOME_TILT, 150), [t.x, t.y, t.z]);
  }
  function setSee(p: Partial<SeePref>): void {
    Object.assign(pref, p);
    applySee();
    o.see?.save(JSON.stringify(pref));
    request();
  }
  function applySee(): void {
    seeBtn.setAttribute('aria-pressed', String(pref.on));
    seeRow.hidden = !pref.on;
    if (seeSel.value !== pref.target) seeSel.value = pref.target;
    if (document.activeElement !== seeRange) seeRange.value = String(pref.s);
    seeRange.setAttribute('aria-valuetext', `${Math.round(opacityOf(pref.s) * 100)} percent solid`);
    for (const [rgb, m] of ghostMats) { m.color.set(ghostRgb(rgb, desaturateOf(pref.s))); m.opacity = opacityOf(pref.s); }
    for (const p of parts) {
      const g = pref.on && isGhosted(pref.target, p.k, p.hl);
      if (g === p.ghost) continue;
      p.ghost = g;
      p.mesh.material = g ? ghostOf(p.rgb) : matOf(p.rgb);
      p.mesh.renderOrder = g ? 1 : 0;
    }
  }
  function moveCut(d: number): void {
    const lo = box.min[2]! - 0.5, hi = box.max[2]! + 20;
    cutOff = Math.min(hi - cutBase, Math.max(lo - cutBase, cutOff + d));
    request();
  }
  function markLevel(): void { for (const c of chips) c.b.setAttribute('aria-pressed', String(levelName !== null && c.name === levelName)); }

  // ---- events
  controls.addEventListener('change', () => request());
  controls.addEventListener('start', () => { cancelAnimationFrame(flight); flying = false; });
  const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => request()) : null;
  ro?.observe(host);
  const onLost = (e: Event): void => { e.preventDefault(); host.dataset['xf3d'] = 'lost'; o.onLost(); };
  canvas.addEventListener('webglcontextlost', onLost);
  // a double tap flies to the point under the finger
  let last = { t: 0, x: 0, y: 0 };
  canvas.addEventListener('pointerup', (e) => {
    if (e.pointerType === 'mouse' && e.button !== 0) return;
    const now = performance.now();
    if (now - last.t < 320 && Math.hypot(e.clientX - last.x, e.clientY - last.y) < 24) {
      last = { t: 0, x: 0, y: 0 };
      const r = canvas.getBoundingClientRect();
      ray.setFromCamera(new Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1), camera);
      const hit = ray.intersectObjects(parts.filter((p) => !p.ghost).map((p) => p.mesh), false).find((h) => h.point.z <= cutNow());
      if (hit) {
        const d = Math.max(4, Math.min(camera.position.distanceTo(hit.point) * 0.5, 14));
        const dir = camera.position.clone().sub(hit.point).normalize();
        goTo([hit.point.x + dir.x * d, hit.point.y + dir.y * d, hit.point.z + dir.z * d], [hit.point.x, hit.point.y, hit.point.z]);
      }
    } else last = { t: now, x: e.clientX, y: e.clientY };
  });
  xo.on(() => {
    const n = xo.sel();
    if (n !== null && n !== selected && !closed) show(n);
    else if (n === null && selected !== null) { selected = null; ring.visible = false; request(); }
  });

  // first view: the selected issue, else all issues (no flight: the picture was there before)
  const first = xo.sel();
  const p0 = first !== null ? pinOf.get(first) : undefined;
  if (p0) {
    selected = p0.n; cutBase = p0.cut;
    ring.position.set(p0.x, p0.y, p0.z); ring.visible = true;
    const t: [number, number, number] = [p0.x, p0.y, p0.z];
    const d0 = issueDistance();
    ring.scale.setScalar(ringScale(d0));
    goTo(cameraFor(t, d0, ISSUE_TILT, sideOf(xo.info(p0.n))), t, true);
  } else { const h = homePose(); goTo(h.pos, h.target, true); }
  markLevel();
  applySee();
  draw();
  host.dataset['xf3d'] = 'ready';

  return {
    close(): void {
      if (closed) return;
      closed = true;
      cancelAnimationFrame(flight);
      document.removeEventListener('pointerdown', onOutside, true);
      ro?.disconnect();
      controls.dispose();
      canvas.removeEventListener('webglcontextlost', onLost);
      for (const m of meshes) m.geometry.dispose();
      for (const m of mats.values()) m.dispose();
      for (const m of ghostMats.values()) m.dispose();
      ring.geometry.dispose(); ringMat.dispose();
      try { renderer.dispose(); if (host.dataset['xf3d'] !== 'lost') renderer.forceContextLoss(); } catch { /* the context is gone already */ }
      canvas.remove(); layer.remove(); capLayer.remove(); bar.remove(); style.remove();
      host.classList.remove('xf3d-on');
      delete host.dataset['xf3d'];
    },
    show,
    state: () => ({
      frames, cam: camera.position.toArray() as [number, number, number], target: controls.target.toArray() as [number, number, number], cut: cutNow(), selected, flying, triangles,
      levels: levels.map((l) => l.name), top,
      see: { on: pref.on, target: pref.target, s: pref.s, ghosted: parts.filter((p) => p.ghost).length, opacity: opacityOf(pref.s), desaturate: desaturateOf(pref.s) },
    }),
  };
}

/** Black or white, whichever reads on this colour. */
function ink(hex: string): string {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex);
  if (!m) return '#fff';
  const n = parseInt(m[1]!, 16);
  const f = (c: number): number => { const v = c / 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  return 0.2126 * f((n >> 16) & 255) + 0.7152 * f((n >> 8) & 255) + 0.0722 * f(n & 255) > 0.4 ? '#10151c' : '#fff';
}

/** The level of a pin of the page: its own, else the storey its height falls in. */
function levelOfPin(p: { lv?: string; ls?: string } | undefined): string {
  return p?.lv || p?.ls || '';
}

/** The levels the pins are on, lowest first (by the height of their issues). */
export function levelsOf(pins: ReadonlyArray<{ n: number; z: number }>, xo: Pick<XoApi, 'pins'>): Array<{ name: string; z: number }> {
  const lv = new Map<string, number[]>();
  const by = new Map(xo.pins.map((p) => [p.n, levelOfPin(p)] as const));
  for (const p of pins) { const k = by.get(p.n) ?? ''; (lv.get(k) ?? lv.set(k, []).get(k)!).push(p.z); }
  return [...lv].map(([name, zs]) => ({ name, z: zs.reduce((a, b) => a + b, 0) / zs.length })).sort((a, b) => a.z - b.z);
}
