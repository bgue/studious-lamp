// The zones overlay of the viewer: a disc, a swing or a route ribbon drawn as translucent meshes beside the model, the pattern of the
// temporary works layer (src/anim/fourd/tempWorksLayer.ts). The `zone` and `zoneRemove` cues of the zones extension start a runner here;
// the geometry is built when the cue starts. The meshes are not raycast, so they never take a pick from the model.
//
// The score player has no end-of-run hook for the runners of extensions, so the layer watches the player itself: when the player stops, or
// the clock goes back before the cue that made a zone (a seek), the zone goes. A seek replays the cues from scratch, so the zones that
// belong to the new time are made again by their own runners.

import { BufferAttribute, BufferGeometry, Color, DoubleSide, Group, LineBasicMaterial, LineSegments, Mesh, MeshBasicMaterial } from 'three';
import type { Material } from 'three';
import type { ViewerApp } from '../../app';
import type { CueRunnerEnv, CueRunnerFactory } from '../cueRunners';
import type { Cue, ElementRef } from '../score';
import { getScorePlayer } from '../score';
import { ifcToViewer } from './frame';
import { routeRibbon, zoneMesh } from './shapes';
import type { ShapeMesh } from './shapes';

type ZoneCue = Extract<Cue, { kind: 'zone' }>;
type RemoveCue = Extract<Cue, { kind: 'zoneRemove' }>;
type Anchor = ZoneCue['anchor'];

const FILL_OPACITY = 0.28;
const LINE_OPACITY = 0.95;
const DEFAULT_HEIGHT = 0.2;

interface Entry {
  name: string;
  /** Score time of the cue that made it. */
  at: number;
  group: Group;
  materials: Array<{ material: Material; base: number }>;
  /** 0..1, how visible it is now. */
  alpha: number;
}

const setAlpha = (e: Entry, a: number): void => {
  e.alpha = a;
  for (const m of e.materials) m.material.opacity = m.base * a;
  e.group.visible = a > 0.001;
};

export class ZonesLayer {
  readonly group = new Group();
  private readonly entries = new Map<string, Entry>();
  private attached = false;
  private watching = 0;

  constructor(private readonly app: Pick<ViewerApp, 'renderer' | 'controller'>) {
    this.group.name = 'zones';
  }

  /** The names of the zones that are drawn (smoke checks, tests). */
  names(): string[] {
    return [...this.entries.keys()];
  }

  /** The entry of a zone (its group, for the bounds test of the smoke). */
  get(name: string): Entry | undefined {
    return this.entries.get(name);
  }

  add(name: string, at: number, mesh: ShapeMesh, colour: string, at3: [number, number, number]): Entry {
    this.drop(name);
    const group = new Group();
    group.name = `zone:${name}`;
    group.position.set(at3[0], at3[1], at3[2]);
    const c = new Color(colour);
    const fillMat = new MeshBasicMaterial({ color: c, transparent: true, opacity: FILL_OPACITY, depthWrite: false, side: DoubleSide, polygonOffset: true, polygonOffsetFactor: -4, polygonOffsetUnits: -4 });
    const lineMat = new LineBasicMaterial({ color: c, transparent: true, opacity: LINE_OPACITY, depthWrite: false, depthTest: false });
    const geo = new BufferGeometry();
    geo.setAttribute('position', new BufferAttribute(mesh.positions, 3));
    const fill = new Mesh(geo, fillMat);
    fill.renderOrder = 7;
    fill.frustumCulled = false;
    fill.raycast = () => undefined;
    const lg = new BufferGeometry();
    lg.setAttribute('position', new BufferAttribute(mesh.outline, 3));
    const line = new LineSegments(lg, lineMat);
    line.renderOrder = 8;
    line.frustumCulled = false;
    line.raycast = () => undefined;
    group.add(fill, line);
    const entry: Entry = { name, at, group, materials: [{ material: fillMat, base: FILL_OPACITY }, { material: lineMat, base: LINE_OPACITY }], alpha: 0 };
    setAlpha(entry, 0);
    this.group.add(group);
    this.entries.set(name, entry);
    this.attach();
    this.watch();
    return entry;
  }

  fade(e: Entry, a: number): void {
    setAlpha(e, Math.min(1, Math.max(0, a)));
    this.app.renderer.markDirty();
  }

  /** Remove one zone by name, or all (null). */
  drop(name: string | null): void {
    const names = name === null ? [...this.entries.keys()] : this.entries.has(name) ? [name] : [];
    for (const n of names) {
      const e = this.entries.get(n)!;
      this.entries.delete(n);
      this.group.remove(e.group);
      e.group.traverse((o) => {
        const m = o as Mesh;
        if (m.geometry) m.geometry.dispose();
      });
      for (const m of e.materials) m.material.dispose();
    }
    if (names.length) this.app.renderer.markDirty();
    if (this.entries.size === 0) this.detach();
  }

  /** Drop what the player no longer stands behind: nothing plays, or the clock is before the cue that made it. */
  reconcile(): void {
    if (this.entries.size === 0) return;
    const p = getScorePlayer();
    if (!p || !p.playing) {
      this.drop(null);
      return;
    }
    for (const e of [...this.entries.values()]) if (p.time + 1e-6 < e.at) this.drop(e.name);
  }

  private attach(): void {
    if (this.attached) return;
    this.app.renderer.scene.add(this.group);
    this.attached = true;
  }

  private detach(): void {
    if (!this.attached) return;
    this.app.renderer.scene.remove(this.group);
    this.attached = false;
  }

  private watch(): void {
    if (this.watching || typeof requestAnimationFrame !== 'function') return;
    const tick = (): void => {
      this.watching = 0;
      this.reconcile();
      if (this.entries.size > 0) this.watching = requestAnimationFrame(tick);
    };
    this.watching = requestAnimationFrame(tick);
  }

  dispose(): void {
    this.drop(null);
  }
}

const layers = new WeakMap<object, ZonesLayer>();

/** The one zones layer of a viewer (created on first use). */
export function getZonesLayer(app: Pick<ViewerApp, 'renderer' | 'controller'>): ZonesLayer {
  let l = layers.get(app.renderer);
  if (!l) layers.set(app.renderer, (l = new ZonesLayer(app)));
  return l;
}

// ---------------------------------------------------------------- anchors

/** The centre in the plan and the floor of an anchor, in the viewer frame. Null when no element is there. */
function locate(anchor: Anchor, key: string, env: CueRunnerEnv, app: Pick<ViewerApp, 'controller'>): { x: number; z: number; base: number } | null {
  if ('point' in anchor) {
    const v = ifcToViewer(anchor.point, app.controller.model.originShift);
    return { x: v[0], z: v[2], base: v[1] };
  }
  const ids = env.resolve(anchor as ElementRef, key);
  const els = app.controller.model.elements;
  const lo = [Infinity, Infinity, Infinity];
  const hi = [-Infinity, -Infinity, -Infinity];
  let any = false;
  for (const id of ids) {
    const b = els[id]?.bounds;
    if (!b) continue;
    any = true;
    for (let k = 0; k < 3; k++) {
      lo[k] = Math.min(lo[k]!, b[k]!);
      hi[k] = Math.max(hi[k]!, b[k + 3]!);
    }
  }
  return any ? { x: (lo[0]! + hi[0]!) / 2, z: (lo[2]! + hi[2]!) / 2, base: lo[1]! } : null;
}

// ---------------------------------------------------------------- the cue runners

export const zoneRunner: CueRunnerFactory<'zone'> = (cue, index, env) => {
  const app = env.app as ViewerApp;
  const layer = getZonesLayer(app);
  const colour = cue.colour ?? '#e53935';
  let mesh: ShapeMesh;
  let pos: [number, number, number];
  if (cue.shape.kind === 'route') {
    const stops = cue.shape.stops.map((s, k) => locate(s as Anchor, `zone:${index}:${k}`, env, app));
    const found = stops.filter((s): s is { x: number; z: number; base: number } => s !== null);
    if (found.length < 2) {
      env.warnOnce(`zone:${index}`, `Route "${cue.name}": fewer than two of its stops have elements, so it is not drawn.`);
      return null;
    }
    const y = found[0]!.base + 0.05;
    mesh = routeRibbon(found.map((s) => [s.x, s.z] as const), cue.shape.width, 0);
    pos = [0, y, 0];
  } else {
    const where = locate(cue.anchor, `zone:${index}`, env, app);
    if (!where) {
      env.warnOnce(`zone:${index}`, `Zone "${cue.name}": nothing is at its anchor, so it is not drawn.`);
      return null;
    }
    const s = cue.shape;
    mesh = zoneMesh({ radius: s.radius, ...(s.kind === 'swing' && s.from !== undefined ? { from: s.from } : {}), ...(s.kind === 'swing' && s.to !== undefined ? { to: s.to } : {}), ...(s.kind === 'swing' && s.inner !== undefined ? { inner: s.inner } : {}) }, cue.height ?? DEFAULT_HEIGHT);
    pos = [where.x, where.base, where.z];
  }
  const entry = layer.add(cue.name, cue.at, mesh, colour, pos);
  return {
    update(p) {
      layer.fade(entry, p);
    },
    end() {
      layer.fade(entry, 1);
    },
  };
};

export const zoneRemoveRunner: CueRunnerFactory<'zoneRemove'> = (cue, _index, env) => {
  const layer = getZonesLayer(env.app as ViewerApp);
  const targets = (cue.name === null ? layer.names() : [cue.name]).map((n) => layer.get(n)).filter((e): e is NonNullable<typeof e> => e !== undefined);
  return {
    update(p) {
      for (const e of targets) layer.fade(e, 1 - p);
    },
    end() {
      for (const e of targets) layer.drop(e.name);
    },
  };
};
