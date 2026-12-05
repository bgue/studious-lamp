// Overhead export, the 3D pictures: rendered in the viewer from its own renderer (the command line has none, so it writes the page without
// them). One render of the region from a 3/4 view (or the view you have), and optionally one per issue: from the topic's viewpoint when it has
// one, else framed on the anchored element or on the pin. The pins are not burned into the pixels: their positions are projected here and
// written as fractions, the page draws them as SVG over the image (overheadShotsPage.ts).
//
// Each render is done in one task: the camera moves, the canvas draws at the picture's size, the canvas is copied, the camera goes back. The
// encoding happens after, so the 3D view of the user never shows the export's cameras for a frame.

import { Matrix4, Vector3 } from 'three';
import type { PerspectiveCamera } from 'three';
import type { OverheadData } from './overheadModel';
import type { ShotImage, ShotsData } from './overheadShotsPage';
import { AREA_BUDGET, AREA_LADDER, SHOT_LADDER, SHOTS_BUDGET, ShotBudget, base64Size } from './overheadShots';
import type { ShotSettings } from './overheadShots';
import { frameCamera } from '../bcf/plan';
import { framingBox, frameDistance, planToViewer } from './splitMath';
import type { Box6, Vec3 } from './splitMath';
import { projectToScreen } from '../ui/overlay';
import type { Look } from './overheadLook';
import { LOOK_LABELS } from './overheadLook';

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
}

/** A display mode put on for the pictures: `focus` says which issues' elements are in focus (glow, solid in a ghost), `end` puts everything back as it was. */
export interface LookSession {
  focus(guids: readonly string[]): void;
  end(): void;
}

export interface ShotOptions {
  /** The display mode of the pictures; null: the one the viewer is in (nothing is changed). */
  look?: Look | null;
  area: boolean;
  areaCamera: 'frame' | 'current';
  perIssue: boolean;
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
}

interface Taken { canvas: HTMLCanvasElement; project: (p: Vec3) => [number, number] | null }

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
    c.lookAt(look);
    const dist = c.position.distanceTo(look);
    if (c.far < dist * 3) c.far = dist * 3;
    c.updateProjectionMatrix();
    c.updateMatrixWorld();
    if (settle) env.settle?.();
    const m = new Matrix4().multiplyMatrices(c.projectionMatrix, c.matrixWorldInverse);
    r.markDirty();
    r.render();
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

/** The viewer-frame box of the plan region: its rectangle and the heights of what it holds. */
export function regionBox(d: OverheadData, shift: readonly number[]): Box6 {
  const [x0, y0, x1, y1] = d.bounds;
  const [z0, z1] = d.zRange ?? [0, 3];
  const a = planToViewer(x0, y0, z0, shift);
  const b = planToViewer(x1, y1, z1, shift);
  return [Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.min(a[2], b[2]), Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.max(a[2], b[2])];
}

/** Render the pictures the options ask for. `base`: bytes of the page without them. `progress` reports "n of m". */
export async function renderShots(env: ShotEnv, d: OverheadData, o: ShotOptions, base: number, progress: (text: string) => void): Promise<{ shots: ShotsData; report: ShotReport }> {
  const session = o.look && env.beginLook ? env.beginLook(o.look) : null;
  try {
    return await renderShotsIn(env, d, o, base, progress, session);
  } finally {
    session?.end();
  }
}

async function renderShotsIn(env: ShotEnv, d: OverheadData, o: ShotOptions, base: number, progress: (text: string) => void, session: LookSession | null): Promise<{ shots: ShotsData; report: ShotReport }> {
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
      const f = frameCamera(regionBox(d, shift), cam0.fov, top.w / top.h, [0.62, 0.5, 0.78], 1.12);
      cam = { position: f.position, target: f.target, fov: cam0.fov, up: [0, 1, 0] };
      shots.areaNote = `3D view of the region from a three-quarter angle, ${session && o.look ? `${LOOK_LABELS[o.look].toLowerCase()} look` : 'in the display mode you had'}.`;
    }
    const t = snapshot(env, cam, top.w, top.h, !!session);
    if (!t) throw new Error('The 3D view could not be drawn.');
    const budget = Math.max(250 * 1024, AREA_BUDGET - base);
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

  if (o.perIssue) {
    const out: Record<number, ShotImage> = {};
    const bud = new ShotBudget(d.pins.length, base + report.areaBytes, SHOTS_BUDGET);
    let i = 0;
    for (const p of d.pins) {
      i++;
      progress(`3D shot ${i} of ${d.pins.length}...`);
      const s = bud.settings;
      session?.focus([p.guid]);
      const v = env.issueView(p.guid);
      const pin = pinViewer.get(p.n)!;
      let cam: ShotCam;
      if (v.camera) cam = v.camera;
      else {
        const f = frameCamera(framingBox(pin, v.element).box, cam0.fov, s.w / s.h, [0.62, 0.5, 0.78], 1.15);
        cam = { position: f.position, target: f.target, fov: cam0.fov, up: [0, 1, 0] };
      }
      void frameDistance;
      const t = snapshot(env, cam, s.w, s.h, !!session);
      if (!t) continue;
      // the issue's own pin and the ones near it
      const near = (n: number): boolean => n === p.n || Math.hypot(pinViewer.get(n)![0] - pin[0], pinViewer.get(n)![1] - pin[1], pinViewer.get(n)![2] - pin[2]) <= 40;
      const e = await encode(t.canvas, s.mime, s.quality);
      bud.record(e.src.length);
      out[p.n] = { src: e.src, w: s.w, h: s.h, pins: pinsOn(t, near).slice(0, 14) };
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
