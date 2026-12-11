// Overhead export, the 3D pictures: rendered in the viewer from its own renderer (the command line has none, so it writes the page without
// them). One render of the region from a 3/4 view (or the view you have), and optionally one per issue: from the topic's viewpoint when it has
// one, else a close-up of the anchored element or the pin (shotFrame.ts). The pins are not burned into the pixels: their positions are projected here and
// written as fractions, the page draws them as SVG over the image (overheadShotsPage.ts).
//
// Each render is done in one task: the camera moves, the canvas draws at the picture's size, the canvas is copied, the camera goes back. The
// encoding happens after, so the 3D view of the user never shows the export's cameras for a frame.

import { Matrix4, Vector3 } from 'three';
import { PerspectiveCamera as PerspCam } from 'three';
import type { PerspectiveCamera } from 'three';
import type { OverheadData } from './overheadModel';
import { inkFor } from './overheadSvg';
import type { ShotImage, ShotsData } from './overheadShotsPage';
import { AREA_BUDGET, AREA_LADDER, LARGE_SHOTS_MAX, SHOT_LADDER, SHOTS_BUDGET, ShotBudget, base64Size } from './overheadShots';
import type { ShotSettings } from './overheadShots';
import { frameCamera } from '../bcf/plan';
import { planToViewer } from './splitMath';
import type { Box6, Vec3 } from './splitMath';
import { projectToScreen } from '../ui/overlay';
import type { Look } from './overheadLook';
import { LOOK_LABELS } from './overheadLook';
import { issueShotFrame, shotCutZ } from './shotFrame';

export interface ShotCam { position: Vec3; target: Vec3; up?: Vec3; fov?: number }

export interface ShotEnv {
  /** The viewer's renderer: camera, controls and the output size the video export uses. */
  renderer: {
    camera: PerspectiveCamera;
    controls: { target: Vector3; minDistance: number; maxDistance: number; update(): void };
    canvas: HTMLCanvasElement;
    render(): void;
    markDirty(): void;
    setOutputSize(w: number, h: number): void;
    clearOutputSize(): void;
  };
  shift(): readonly number[];
  /** Hide what is not the model (the points layer of the pins) while a picture is taken. */
  hideLayers(on: boolean): void;
  /** How an issue is looked at: its viewpoint camera, and the box of the element it is anchored to (viewer frame). */
  /** Switch the viewer to a display mode for the pictures; null where that is not possible. The caller ends it (the user's mode, settings, selection and camera come back). */
  beginLook?(look: Look): LookSession | null;
  /** With a look on: run the x-ray sightlines for the camera of the picture and let the fades finish, so the picture shows the mode, not the way to it. */
  settle?(): void;
  issueView(guid: string): { camera: ShotCam | null; element: Box6 | null; pin: Vec3 | null };
  /**
   * Cut the model at a height (viewer frame, y up) for the picture that follows: everything above is off. The returned function puts the view's
   * own section back. Absent where the viewer has no section (then the pictures are not cut).
   */
  cut?(y: number): () => void;
}

/** A display mode put on for the pictures: `focus` says which issues' elements are in focus (glow, solid in a ghost), `end` puts everything back as it was. */
export interface LookSession {
  focus(guids: readonly string[]): void;
  end(): void;
}

/** What the pictures need of the overhead data: the plan rectangle and heights, and the pins. The command line sends exactly this to the page. */
export type ShotSubject = Pick<OverheadData, 'bounds' | 'zRange' | 'pinZ'> & { pinLevelZ?: Record<number, number> } & { pins: ReadonlyArray<{ n: number; guid: string; x: number; y: number; colour: string }> };

export interface ShotOptions {
  /** The display mode of the pictures; null: the one the viewer is in (nothing is changed). */
  look?: Look | null;
  area: boolean;
  areaCamera: 'frame' | 'current';
  perIssue: boolean;
  /** Per-issue pictures: at most this many (the first pins), default all. */
  shotLimit?: number;
  /** Also draw the area from the same 3/4 direction at these sizes as PNG with the pins burned into the pixels (command-line files). */
  pictures?: ReadonlyArray<{ key: string; w: number; h: number }>;
  /** Per-issue pictures: also as PNG at this size, pins burned in. The WebP of the page is made from the same render. */
  shotPng?: { w: number; h: number };
  /** The most the whole file may weigh (default `SHOTS_BUDGET`; a page that carries the 3D model has less room). */
  budget?: number;
}

export interface ShotReport {
  areaBytes: number;
  shotBytes: number;
  shots: number;
  total: number;
  reduced: boolean;
  settings: ShotSettings | null;
  areaSettings: ShotSettings | null;
  fits: boolean;
  /** The camera the area picture was drawn with (viewer frame), for checks. */
  areaCam?: { position: Vec3; target: Vec3; fov: number; aspect: number };
  /** `ShotOptions.pictures`: PNG data URLs with the pins burned in, by key. */
  pictures?: Record<string, { src: string; w: number; h: number }>;
  /** `ShotOptions.shotPng`: PNG data URLs by pin number. */
  shotPngs?: Record<number, string>;
}

interface Taken { canvas: HTMLCanvasElement; project: (p: Vec3) => [number, number] | null }

let camUsed: { position: Vec3; target: Vec3; fov: number; aspect: number } | null = null;

function snapshot(env: ShotEnv, cam: ShotCam, w: number, h: number, settle = false): Taken | null {
  const r = env.renderer;
  const c = r.camera;
  const ctl = r.controls;
  const saved = { pos: c.position.clone(), up: c.up.clone(), quat: c.quaternion.clone(), fov: c.fov, near: c.near, far: c.far, target: ctl.target.clone(), min: ctl.minDistance, max: ctl.maxDistance };
  try {
    env.hideLayers(true);
    r.setOutputSize(w, h);
    c.up.set(...(cam.up ?? [0, 1, 0]));
    c.position.set(...cam.position);
    if (cam.fov) c.fov = cam.fov;
    const look = new Vector3(...cam.target);
    // the orbit controls draw the camera back towards their own target on every update: give them this picture's target and room
    ctl.target.copy(look);
    ctl.minDistance = 0;
    ctl.maxDistance = Infinity;
    c.lookAt(look);
    const dist = c.position.distanceTo(look);
    if (c.far < dist * 3) c.far = dist * 3;
    c.updateProjectionMatrix();
    c.updateMatrixWorld();
    ctl.update();
    if (settle) env.settle?.();
    ctl.update();
    c.updateProjectionMatrix();
    c.updateMatrixWorld();
    // the pins are projected with the camera as it is when the picture is drawn
    const m = new Matrix4().multiplyMatrices(c.projectionMatrix, c.matrixWorldInverse);
    r.markDirty();
    r.render();
    camUsed = { position: c.position.toArray() as Vec3, target: ctl.target.toArray() as Vec3, fov: c.fov, aspect: w / h };
    const oc = document.createElement('canvas');
    oc.width = w;
    oc.height = h;
    const g = oc.getContext('2d');
    if (!g) return null;
    g.fillStyle = '#e9edf2';
    g.fillRect(0, 0, w, h);
    g.drawImage(r.canvas, 0, 0, w, h);
    return {
      canvas: oc,
      project: (p) => {
        const s = projectToScreen(m.elements, w, h, p[0], p[1], p[2]);
        return s.visible ? [s.x / w, s.y / h] : null;
      },
    };
  } finally {
    r.clearOutputSize();
    c.position.copy(saved.pos);
    c.up.copy(saved.up);
    c.quaternion.copy(saved.quat);
    c.fov = saved.fov;
    c.near = saved.near;
    c.far = saved.far;
    c.updateProjectionMatrix();
    c.updateMatrixWorld();
    ctl.target.copy(saved.target);
    ctl.minDistance = saved.min;
    ctl.maxDistance = saved.max;
    env.hideLayers(false);
    r.markDirty();
  }
}

/** Encode a canvas as WebP, or JPEG where WebP is not written. Resolves the data URL and the size of the bytes. */
export function encode(canvas: HTMLCanvasElement, mime: ShotSettings['mime'], quality: number): Promise<{ src: string; bytes: number }> {
  const once = (m: string): Promise<{ src: string; bytes: number; type: string }> => new Promise((res, rej) => {
    canvas.toBlob((b) => {
      if (!b) { rej(new Error('The browser could not encode the picture.')); return; }
      const fr = new FileReader();
      fr.onload = () => res({ src: String(fr.result), bytes: b.size, type: b.type });
      fr.onerror = () => rej(fr.error ?? new Error('read'));
      fr.readAsDataURL(b);
    }, m, quality);
  });
  return once(mime).then((r) => (r.type === mime || mime === 'image/jpeg' ? r : once('image/jpeg'))).then((r) => ({ src: r.src, bytes: r.bytes }));
}

function scaled(src: HTMLCanvasElement, w: number, h: number): HTMLCanvasElement {
  if (src.width === w && src.height === h) return src;
  const oc = document.createElement('canvas');
  oc.width = w;
  oc.height = h;
  const g = oc.getContext('2d')!;
  g.imageSmoothingQuality = 'high';
  g.drawImage(src, 0, 0, w, h);
  return oc;
}

/**
 * Draw the numbered pins into the pixels of a picture: the discs and numbers of the page's SVG overlay (overheadShotsPage.ts), at `r` pixels.
 * `pins`: pin number and position as fractions of the width and height.
 */
export function burnPins(canvas: HTMLCanvasElement, pins: ReadonlyArray<[number, number, number]>, colourOf: (n: number) => string, r: number, ringN?: number): void {
  const g = canvas.getContext('2d');
  if (!g) return;
  for (const [n, fx, fy] of pins) {
    const c = colourOf(n);
    const x = fx * canvas.width;
    const y = fy * canvas.height;
    if (n === ringN) {
      // the ring at the issue's own pin: white under red, so it shows on a dark or a pale picture
      for (const [w, col] of [[Math.max(3, r * 0.5), '#ffffff'], [Math.max(2, r * 0.28), '#e5322d']] as const) {
        g.beginPath();
        g.arc(x, y, r * 1.9, 0, Math.PI * 2);
        g.lineWidth = w;
        g.strokeStyle = col;
        g.stroke();
      }
    }
    const label = String(n);
    const rad = label.length > 2 ? r * 1.2 : r;
    g.beginPath();
    g.arc(x, y, rad, 0, Math.PI * 2);
    g.fillStyle = c;
    g.fill();
    g.lineWidth = Math.max(1, r * 0.13);
    g.strokeStyle = '#10151c';
    g.stroke();
    g.fillStyle = inkFor(c);
    g.font = `700 ${Math.round(rad * (label.length > 2 ? 0.75 : label.length > 1 ? 0.9 : 1))}px system-ui,-apple-system,"Segoe UI",Roboto,sans-serif`;
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.fillText(label, x, y + rad * 0.04);
  }
}

/**
 * A camera on the 3/4 direction that fills `fill` (0..1) of the picture with the box: the distance and the aim are refined from where the eight
 * corners land on the screen (the bounding-sphere fit of frameCamera leaves a wide margin round a flat site).
 */
export function tightFrame(box: Box6, fovDeg: number, aspect: number, dir: Vec3, fill = 0.88): { position: Vec3; target: Vec3 } {
  const f0 = frameCamera(box, fovDeg, aspect, dir, 1.12);
  const centre = new Vector3((box[0] + box[3]) / 2, (box[1] + box[4]) / 2, (box[2] + box[5]) / 2);
  const d = new Vector3(...dir).normalize();
  let dist = new Vector3(...f0.position).distanceTo(new Vector3(...f0.target));
  const aim = centre.clone();
  const cam = new PerspCam(fovDeg, aspect, 0.1, dist * 10);
  const corners: Vector3[] = [];
  for (const x of [box[0], box[3]]) for (const y of [box[1], box[4]]) for (const z of [box[2], box[5]]) corners.push(new Vector3(x, y, z));
  for (let i = 0; i < 12; i++) {
    cam.position.copy(aim).addScaledVector(d, dist);
    cam.up.set(0, 1, 0);
    cam.lookAt(aim);
    cam.updateProjectionMatrix();
    cam.updateMatrixWorld();
    let x0 = Infinity; let x1 = -Infinity; let y0 = Infinity; let y1 = -Infinity;
    for (const c of corners) { const p = c.clone().project(cam); x0 = Math.min(x0, p.x); x1 = Math.max(x1, p.x); y0 = Math.min(y0, p.y); y1 = Math.max(y1, p.y); }
    const half = Math.max((x1 - x0) / 2, (y1 - y0) / 2);
    // shift the aim so the corners' middle is the picture's middle, then rescale the distance
    const right = new Vector3().setFromMatrixColumn(cam.matrixWorld, 0);
    const up = new Vector3().setFromMatrixColumn(cam.matrixWorld, 1);
    const th = Math.tan((fovDeg * Math.PI) / 360);
    aim.addScaledVector(right, ((x0 + x1) / 2) * dist * th * aspect).addScaledVector(up, ((y0 + y1) / 2) * dist * th);
    dist *= Math.max(0.2, Math.min(5, half / fill));
  }
  return { position: [aim.x + d.x * dist, aim.y + d.y * dist, aim.z + d.z * dist], target: [aim.x, aim.y, aim.z] };
}

/** The viewer-frame box of the plan region: its rectangle and the heights of what it holds. */
export function regionBox(d: Pick<OverheadData, 'bounds' | 'zRange'>, shift: readonly number[]): Box6 {
  const [x0, y0, x1, y1] = d.bounds;
  const [z0, z1] = d.zRange ?? [0, 3];
  const a = planToViewer(x0, y0, z0, shift);
  const b = planToViewer(x1, y1, z1, shift);
  return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.min(a[2], b[2]), Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.max(a[2], b[2])];
}

/** Render the pictures the options ask for. `base`: bytes of the page without them. `progress` reports "n of m". */
export async function renderShots(env: ShotEnv, d: ShotSubject, o: ShotOptions, base: number, progress: (text: string) => void, signal?: AbortSignal): Promise<{ shots: ShotsData; report: ShotReport }> {
  const session = o.look && env.beginLook ? env.beginLook(o.look) : null;
  try {
    return await renderShotsIn(env, d, o, base, progress, session, signal);
  } finally {
    session?.end();
  }
}

async function renderShotsIn(env: ShotEnv, d: ShotSubject, o: ShotOptions, base: number, progress: (text: string) => void, session: LookSession | null, signal?: AbortSignal): Promise<{ shots: ShotsData; report: ShotReport }> {
  const stopped = (): void => { if (signal?.aborted) throw new DOMException('Stopped.', 'AbortError'); };
  const shift = env.shift();
  const cam0 = env.renderer.camera;
  const pinViewer = new Map(d.pins.map((p) => [p.n, planToViewer(p.x, p.y, d.pinZ[p.n] ?? 0, shift)] as const));
  const pinsOn = (t: Taken, only?: (n: number) => boolean): Array<[number, number, number]> => {
    const out: Array<[number, number, number]> = [];
    for (const p of d.pins) {
      if (only && !only(p.n)) continue;
      const s = t.project(pinViewer.get(p.n)!);
      if (s) out.push([p.n, Math.round(s[0] * 10000) / 10000, Math.round(s[1] * 10000) / 10000]);
    }
    return out;
  };
  const report: ShotReport = { areaBytes: 0, shotBytes: 0, shots: 0, total: 0, reduced: false, settings: null, areaSettings: null, fits: true };
  const shots: ShotsData = {};

  stopped();
  if (o.area) {
    progress('3D picture of the area...');
    session?.focus(d.pins.map((p) => p.guid));
    const top = AREA_LADDER[0]!;
    let cam: ShotCam;
    if (o.areaCamera === 'current') {
      const c = cam0;
      const dir = new Vector3(0, 0, -1).applyQuaternion(c.quaternion);
      const dist = Math.max(1, c.position.distanceTo(env.renderer.controls.target));
      cam = { position: [c.position.x, c.position.y, c.position.z], target: [c.position.x + dir.x * dist, c.position.y + dir.y * dist, c.position.z + dir.z * dist], fov: c.fov, up: [0, 1, 0] };
      shots.areaNote = 'The 3D view as it was when the file was made.';
    } else {
      const f = tightFrame(regionBox(d, shift), cam0.fov, top.w / top.h, [0.62, 0.5, 0.78], 1.06);
      cam = { position: f.position, target: f.target, fov: cam0.fov, up: [0, 1, 0] };
      shots.areaNote = `3D view of the region from a three-quarter angle, ${session && o.look ? `${LOOK_LABELS[o.look].toLowerCase()} look` : 'in the display mode you had'}.`;
    }
    const t = snapshot(env, cam, top.w, top.h, !!session);
    if (!t) throw new Error('The 3D view could not be drawn.');
    if (camUsed) report.areaCam = camUsed;
    // a page with less room than the default (o.budget) gives the overview a quarter of what is left
    const budget = o.budget ? Math.min(AREA_BUDGET, Math.max(200 * 1024, Math.round((o.budget - base) * 0.25))) : Math.max(250 * 1024, AREA_BUDGET - base);
    let done: { src: string; bytes: number } | null = null;
    for (const s of AREA_LADDER) {
      done = await encode(scaled(t.canvas, s.w, s.h), s.mime, s.quality);
      report.areaSettings = s;
      if (base64Size(done.bytes) <= budget) break;
    }
    const sz = report.areaSettings!;
    shots.area = { src: done!.src, w: sz.w, h: sz.h, pins: pinsOn(t) };
    report.areaBytes = done!.src.length;
  }

  if (o.pictures?.length) {
    report.pictures = {};
    const colour = new Map(d.pins.map((p) => [p.n, p.colour] as const));
    for (const pic of o.pictures) {
      progress(`3D picture ${pic.key}...`);
      session?.focus(d.pins.map((p) => p.guid));
      const f = tightFrame(regionBox(d, shift), cam0.fov, pic.w / pic.h, [0.62, 0.5, 0.78], 1.06);
      const t = snapshot(env, { position: f.position, target: f.target, fov: cam0.fov, up: [0, 1, 0] }, pic.w, pic.h, !!session);
      if (!t) throw new Error('The 3D view could not be drawn.');
      burnPins(t.canvas, pinsOn(t), (n) => colour.get(n) ?? '#9aa3af', Math.max(8, Math.round(pic.w / 160)));
      report.pictures[pic.key] = { src: t.canvas.toDataURL('image/png'), w: pic.w, h: pic.h };
    }
  }

  if (o.perIssue) {
    const out: Record<number, ShotImage> = {};
    const list = d.pins.slice(0, Math.max(0, o.shotLimit ?? d.pins.length));
    const bud = new ShotBudget(list.length, base + report.areaBytes, o.budget ?? SHOTS_BUDGET, list.length <= LARGE_SHOTS_MAX);
    if (o.shotPng) report.shotPngs = {};
    const colour = new Map(d.pins.map((p) => [p.n, p.colour] as const));
    let i = 0;
    for (const p of list) {
      stopped();
      i++;
      progress(`3D shot ${i} of ${list.length}...`);
      const s = bud.settings;
      session?.focus([p.guid]);
      const v = env.issueView(p.guid);
      const pin = pinViewer.get(p.n)!;
      let cam: ShotCam;
      if (v.camera) cam = v.camera;
      else {
        // a close-up: the element and about 5 m round it, three-quarter from the side it faces (shotFrame.ts)
        const rb = regionBox(d, shift);
        const f = issueShotFrame({ pin, element: v.element, centre: [(rb[0] + rb[3]) / 2, (rb[1] + rb[4]) / 2, (rb[2] + rb[5]) / 2], cut: o.look === 'cutaway' && !!env.cut, fovDeg: cam0.fov, aspect: s.w / s.h });
        cam = { position: f.position, target: f.target, fov: cam0.fov, up: [0, 1, 0] };
      }
      // the cutaway cuts each picture 1.2 m over the issue's own floor, so a roof, an upper floor or a wall in front never hides it
      const putBack = o.look === 'cutaway' && env.cut ? env.cut(planToViewer(0, 0, shotCutZ(d.pinZ[p.n] ?? 0, d.pinLevelZ?.[p.n]), shift)[1]) : null;
      // for a PNG the picture is drawn once at the PNG's size and the page's WebP is made from it
      const big = o.shotPng ?? null;
      let t: Taken | null;
      try { t = snapshot(env, cam, big ? big.w : s.w, big ? big.h : s.h, !!session || !!putBack); } finally { putBack?.(); }
      if (!t) continue;
      // the issue's own pin and the ones near it
      const near = (n: number): boolean => n === p.n || Math.hypot(pinViewer.get(n)![0] - pin[0], pinViewer.get(n)![1] - pin[1], pinViewer.get(n)![2] - pin[2]) <= 40;
      const sh = big ? Math.round((s.w * big.h) / big.w) : s.h;
      const e = await encode(scaled(t.canvas, s.w, sh), s.mime, s.quality);
      bud.record(e.src.length);
      // only the pins that are in the picture (a close-up shows a few); the issue's own is always there
      const nearPins = pinsOn(t, near).filter(([n, fx, fy]) => n === p.n || (fx > -0.02 && fx < 1.02 && fy > -0.02 && fy < 1.02)).slice(0, 14);
      out[p.n] = { src: e.src, w: s.w, h: sh, pins: nearPins, own: p.n };
      if (big) {
        burnPins(t.canvas, nearPins, (n) => colour.get(n) ?? '#9aa3af', Math.max(8, Math.round(big.w / 110)), p.n);
        report.shotPngs![p.n] = t.canvas.toDataURL('image/png');
      }
      report.shotBytes += e.src.length;
      report.shots++;
      if (i % 4 === 0) await new Promise((r) => setTimeout(r, 0));
    }
    shots.shots = out;
    report.reduced = bud.reduced;
    report.settings = bud.settings;
    report.fits = bud.fits();
  }
  report.total = report.areaBytes + report.shotBytes;
  void SHOT_LADDER;
  return { shots, report };
}
