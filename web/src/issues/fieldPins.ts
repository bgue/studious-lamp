// Field issues: the pins of many issues in ONE THREE.Points layer (design section 7). Positions and colours live in two buffers; a
// round sprite of constant screen size is drawn twice (depth-tested at full strength, then without depth test at 0.3 alpha, so a pin
// behind a wall can still be found). Changing the filter or the colouring rewrites the colour buffer only. Picking projects the
// pins on the CPU and takes the nearest within a radius. Nothing here runs per frame: the layer is static until `set` or `style`.

import { BufferAttribute, BufferGeometry, DynamicDrawUsage, Group, Matrix4, Points, ShaderMaterial } from 'three';
import type { Camera } from 'three';
import type { Vec3 } from '../bcf/model';

export interface PinItem {
  guid: string;
  /** Viewer frame. */
  position: Vec3;
}

export interface PinStyleOptions {
  /** Pins that are filtered out are drawn faint (alpha 0.15) instead of hidden. */
  dimOthers?: boolean;
  /** Guids not drawn by the layer at all (the open issue keeps its SVG pin). */
  skip?: ReadonlySet<string> | string | null;
}

/** Pick radius in CSS pixels. */
export const PICK_RADIUS = 12;
/** Alpha of a pin drawn dim; pins at or under `PICKABLE` are not picked. */
export const DIM_ALPHA = 0.15;
const PICKABLE = 0.5;

const VERT = `
attribute vec4 aCol;
varying vec4 vCol;
uniform float uSize;
void main() {
  vCol = aCol;
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  gl_Position = projectionMatrix * mv;
  gl_PointSize = uSize;
  if (aCol.a < 0.01) gl_Position = vec4(2.0, 2.0, 2.0, 1.0);
}`;
const FRAG = `
varying vec4 vCol;
uniform float uAlpha;
void main() {
  vec2 d = gl_PointCoord - vec2(0.5);
  float r = length(d) * 2.0;
  if (r > 1.0) discard;
  float ring = smoothstep(0.62, 0.78, r);
  vec3 rgb = mix(vCol.rgb, vec3(0.05, 0.07, 0.1), ring * 0.85);
  gl_FragColor = vec4(rgb, vCol.a * uAlpha);
}`;

function material(depth: boolean, alpha: number, size: number): ShaderMaterial {
  return new ShaderMaterial({
    vertexShader: VERT,
    fragmentShader: FRAG,
    uniforms: { uSize: { value: size }, uAlpha: { value: alpha } },
    transparent: true,
    depthTest: depth,
    depthWrite: false,
  });
}

/**
 * Index of the visible pin nearest to the pointer within `radius` pixels, or -1. `positions` is xyz per pin (viewer frame), `alpha`
 * the per-pin alpha (hidden and dim pins are not picked), `viewProj` the column-major projection * view matrix. Pure arithmetic.
 */
export function nearestPin(
  positions: ArrayLike<number>,
  alpha: ArrayLike<number>,
  viewProj: ArrayLike<number>,
  width: number,
  height: number,
  x: number,
  y: number,
  radius = PICK_RADIUS,
): number {
  const m = viewProj;
  const r2 = radius * radius;
  let best = -1;
  let bestD = r2;
  const n = Math.floor(positions.length / 3);
  for (let i = 0; i < n; i++) {
    if (alpha[i]! <= PICKABLE) continue;
    const px = positions[i * 3]!;
    const py = positions[i * 3 + 1]!;
    const pz = positions[i * 3 + 2]!;
    const w = m[3]! * px + m[7]! * py + m[11]! * pz + m[15]!;
    if (w <= 1e-6) continue; // behind the camera
    const cx = (m[0]! * px + m[4]! * py + m[8]! * pz + m[12]!) / w;
    const cy = (m[1]! * px + m[5]! * py + m[9]! * pz + m[13]!) / w;
    const cz = (m[2]! * px + m[6]! * py + m[10]! * pz + m[14]!) / w;
    if (cz < -1 || cz > 1) continue;
    const sx = (cx * 0.5 + 0.5) * width;
    const sy = (1 - (cy * 0.5 + 0.5)) * height;
    const d = (sx - x) * (sx - x) + (sy - y) * (sy - y);
    if (d <= bestD) {
      bestD = d;
      best = i;
    }
  }
  return best;
}

export class FieldPinLayer {
  /** Add this to the scene. */
  readonly object = new Group();
  private geometry = new BufferGeometry();
  private readonly back: Points;
  private readonly front: Points;
  private pos = new Float32Array(0);
  private col = new Float32Array(0);
  private alpha = new Float32Array(0);
  private guids: string[] = [];
  private index = new Map<string, number>();
  private readonly colours = new Map<string, [number, number, number]>();
  private readonly tmp = new Matrix4();

  constructor(size = 13) {
    this.back = new Points(this.geometry, material(false, 0.3, size));
    this.front = new Points(this.geometry, material(true, 1, size));
    for (const [p, o] of [[this.back, 40], [this.front, 41]] as const) {
      p.frustumCulled = false;
      p.renderOrder = o;
      p.name = 'xray-field-pins';
      this.object.add(p);
    }
    this.object.name = 'xray-field-pin-layer';
    this.object.visible = false;
  }

  get count(): number {
    return this.guids.length;
  }

  /** Replace the pins. Colours start hidden (alpha 0) until `style` is called. */
  set(items: readonly PinItem[]): void {
    const n = items.length;
    this.guids = new Array<string>(n);
    this.index = new Map();
    this.pos = new Float32Array(n * 3);
    this.col = new Float32Array(n * 4);
    this.alpha = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      const it = items[i]!;
      this.guids[i] = it.guid;
      this.index.set(it.guid, i);
      this.pos[i * 3] = it.position[0];
      this.pos[i * 3 + 1] = it.position[1];
      this.pos[i * 3 + 2] = it.position[2];
    }
    const old = this.geometry;
    const g = new BufferGeometry();
    g.setAttribute('position', new BufferAttribute(this.pos, 3));
    const a = new BufferAttribute(this.col, 4);
    a.setUsage(DynamicDrawUsage);
    g.setAttribute('aCol', a);
    g.setDrawRange(0, n);
    this.geometry = g;
    this.back.geometry = g;
    this.front.geometry = g;
    old.dispose();
  }

  private rgb(hex: string): [number, number, number] {
    let c = this.colours.get(hex);
    if (!c) {
      // The shader writes straight to the canvas: use the sRGB components of the hex, not three's linear ones (those draw darker and more
      // saturated, orange turns red, and the dots no longer match the legend).
      const n = parseInt(hex.slice(1, 7), 16);
      c = Number.isFinite(n) ? [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255] : [0.5, 0.5, 0.5];
      this.colours.set(hex, c);
    }
    return c;
  }

  /**
   * Rewrite the colour buffer only. `visible` maps guid -> `#RRGGBB` of the pins that pass the filter and the legend; the others are
   * hidden, or faint with `dimOthers`. Returns the number of pins drawn at full strength.
   */
  style(visible: ReadonlyMap<string, string>, o: PinStyleOptions = {}): number {
    const skip = typeof o.skip === 'string' ? new Set([o.skip]) : (o.skip ?? null);
    const c = this.col;
    let n = 0;
    for (let i = 0; i < this.guids.length; i++) {
      const g = this.guids[i]!;
      const hex = visible.get(g);
      let r = 0.5;
      let gg = 0.5;
      let b = 0.5;
      let a = 0;
      if (skip?.has(g)) a = 0;
      else if (hex !== undefined) {
        [r, gg, b] = this.rgb(hex);
        a = 1;
        n++;
      } else if (o.dimOthers) a = DIM_ALPHA;
      c[i * 4] = r;
      c[i * 4 + 1] = gg;
      c[i * 4 + 2] = b;
      c[i * 4 + 3] = a;
      this.alpha[i] = a;
    }
    const attr = this.geometry.getAttribute('aCol') as BufferAttribute | undefined;
    if (attr) attr.needsUpdate = true;
    return n;
  }

  /** Alpha of the pin of `guid` (0 hidden, 0.15 dim, 1 drawn), or null when the layer has no such pin. */
  alphaOf(guid: string): number | null {
    const i = this.index.get(guid);
    return i === undefined ? null : this.col[i * 4 + 3]!;
  }

  /** The guid of the nearest drawn pin within `radius` CSS pixels of (x, y) in a `width` x `height` canvas, or null. */
  pick(x: number, y: number, camera: Pick<Camera, 'projectionMatrix' | 'matrixWorldInverse'>, width: number, height: number, radius = PICK_RADIUS): string | null {
    if (!this.guids.length || !this.object.visible) return null;
    this.tmp.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
    const i = nearestPin(this.pos, this.alpha, this.tmp.elements, width, height, x, y, radius);
    return i < 0 ? null : this.guids[i]!;
  }

  /** Screen position (CSS pixels) of a pin, or null when it is not in the layer or behind the camera. */
  screenOf(guid: string, camera: Pick<Camera, 'projectionMatrix' | 'matrixWorldInverse'>, width: number, height: number): { x: number; y: number } | null {
    const i = this.index.get(guid);
    if (i === undefined) return null;
    this.tmp.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse);
    const m = this.tmp.elements;
    const px = this.pos[i * 3]!;
    const py = this.pos[i * 3 + 1]!;
    const pz = this.pos[i * 3 + 2]!;
    const w = m[3]! * px + m[7]! * py + m[11]! * pz + m[15]!;
    if (w <= 1e-6) return null;
    return { x: ((m[0]! * px + m[4]! * py + m[8]! * pz + m[12]!) / w * 0.5 + 0.5) * width, y: (1 - ((m[1]! * px + m[5]! * py + m[9]! * pz + m[13]!) / w * 0.5 + 0.5)) * height };
  }

  setVisible(on: boolean): void {
    this.object.visible = on && this.guids.length > 0;
  }

  dispose(): void {
    this.object.removeFromParent();
    this.geometry.dispose();
    (this.back.material as ShaderMaterial).dispose();
    (this.front.material as ShaderMaterial).dispose();
  }
}
