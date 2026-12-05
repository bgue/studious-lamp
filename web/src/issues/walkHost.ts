// Issue rounds, the viewer part: the WalkHost (walkSim.ts) that connects a round to the 3D camera, the pins of the 3D view, the overhead plan
// and the split screen, and the counter on the HUD. Wiring only; the maths are in walkMath.ts and splitMath.ts. Installed by plugins/fieldIssues.ts.

import { frameDistance, framingBox, planToViewer } from './splitMath';
import type { Box6, Vec3 } from './splitMath';
import { CUT_HEIGHT } from './walkCut';
import { simColour } from './walkMath';
import type { Pose, WalkHost, WalkerNow } from './walkSim';
import { walkSim } from './walkSim';
import type { OverheadView } from './overheadUi';

export interface WalkDeps {
  stage: HTMLElement;
  /** The real status of an issue. */
  statusOf(guid: string): string;
  /** The pin point, viewer frame. */
  pinViewer(guid: string): Vec3 | null;
  /** The box of the element the pin is on, viewer frame. */
  elementBox(guid: string): Box6 | null;
  /** The floor (viewer Y) under an issue. */
  floorY(guid: string): number;
  shift(): readonly number[];
  /** The 3D camera now. */
  camera(): { position: Vec3; target: Vec3; fov: number; aspect: number } | null;
  moveCamera(position: Vec3, target: Vec3): void;
  /** The camera of the topic's own viewpoint, viewer frame, or null. */
  viewpoint(guid: string): Pose | null;
  selected(): string | null;
  select(guid: string | null): void;
  /** Hold the pins up (the drawer count of the BCF controller) while the round runs. */
  holdPins(on: boolean): void;
  /** The rings of the 3D view follow the selection (as in the split). */
  marks(on: boolean): void;
  /** Redraw the 3D pins, the pin colours and the rings. */
  redraw3d(pins?: boolean): void;
  /** The overhead view if it is loaded (open or not). */
  overhead(): OverheadView | null;
  /** The profile of the partitions (`building`, `plant`, `linear`), or null when they are not computed. */
  profile(): string | null;
  /** The box of the whole model, viewer frame. */
  modelBounds(): { min: Vec3; max: Vec3 } | null;
  /** The section box tool (the section service): its settings and the way to set them. */
  section(): { config: { box: { enabled: boolean; min: Vec3 | null; max: Vec3 | null } }; set(p: unknown): unknown } | null;
  /** The diagonal of the model, metres: the chase camera scales with it. */
  modelSize(): number;
  /** The levels of the model: name and floor elevation (IFC z, metres). */
  storeys(): Array<{ name: string; elevation: number }>;
  /** Every issue with the name of its level (empty when it has none). */
  issueLevels(): Array<{ guid: string; level: string }>;
}

const CSS = `#xo-walk-count{position:absolute;z-index:36;left:50%;top:10px;transform:translateX(-50%);padding:6px 14px;border-radius:999px;background:rgba(18,24,33,.92);color:#e8eef5;border:1px solid #3a4558;font:600 14px/1.2 system-ui,-apple-system,'Segoe UI',sans-serif;pointer-events:none;white-space:nowrap}
#xo-walk-count b{color:#5fd38d}`;

/** The simulated look of the pins now: guid -> colour and whether it carries the tick, for the plan, the 3D pins and the point layer. */
export function simLook(): Map<string, { colour: string; tick: boolean }> {
  const out = new Map<string, { colour: string; tick: boolean }>();
  if (!walkSim.active) return out;
  for (const g of walkSim.statuses.changedGuids()) {
    const s = walkSim.statuses.statusOf(g) ?? '';
    out.set(g, { colour: simColour(s), tick: /^(closed|resolved|done|completed|fixed|verified|cancel+ed)$/i.test(s.trim()) });
  }
  return out;
}

export function createWalkHost(d: WalkDeps): WalkHost {
  let counter: HTMLElement | null = null;
  let prevSel: string | null = null;
  let up = false;
  let smooth: Pose | null = null;
  let smoothAt = 0;
  let boxLevel: string | null = null;
  let boxSnap: { enabled: boolean; min: Vec3 | null; max: Vec3 | null } | null = null;

  /** Put the section box back exactly as it was before the first 3D cut of the round. */
  const restoreBox = (): void => {
    const sec = d.section();
    const s = boxSnap;
    boxSnap = null;
    boxLevel = null;
    if (!sec || !s) return;
    sec.set({ box: { enabled: s.enabled, min: s.min ? [...s.min] : null, max: s.max ? [...s.max] : null } });
  };

  const ensureCounter = (): HTMLElement => {
    if (!document.getElementById('xo-walk-style')) {
      const s = document.createElement('style');
      s.id = 'xo-walk-style';
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    if (!counter) {
      counter = document.createElement('div');
      counter.id = 'xo-walk-count';
      counter.setAttribute('data-walk-counter', '');
      counter.setAttribute('role', 'status');
      d.stage.appendChild(counter);
    }
    return counter;
  };

  /** The plan: pins recoloured and ticked, the walker and its trail, the pulse on the pin examined. */
  const plan = (follow: boolean): void => {
    const ov = d.overhead();
    if (!ov) return;
    ov.setSim(walkSim.active ? simLook() : null);
    ov.setWalk(walkSim.walker ? { x: walkSim.walker.x, y: walkSim.walker.y, headingDeg: walkSim.walker.headingDeg, trail: walkSim.trail, walked: walkSim.walked, follow } : null);
  };

  const host: WalkHost = {
    begin() {
      prevSel = d.selected();
      smooth = null;
      d.holdPins(true);
      d.marks(true);
      up = true;
      ensureCounter();
      host.changed();
    },
    end() {
      d.select(prevSel);
      d.marks(false);
      d.holdPins(false);
      up = false;
      counter?.remove();
      counter = null;
      restoreBox();
      const ov = d.overhead();
      ov?.setCut(null);
      ov?.setSim(null);
      ov?.setWalk(null);
      smooth = null;
      d.redraw3d();
    },
    statusOf: d.statusOf,
    changed(follow = false) {
      if (!up) return;
      if (counter) {
        const s = walkSim.statuses;
        counter.innerHTML = `<b>Closed ${s.closed}</b> / ${s.total}`;
        counter.setAttribute('data-closed', String(s.closed));
        counter.setAttribute('data-total', String(s.total));
      }
      plan(follow);
      d.redraw3d(!follow);
    },
    cameraPose() {
      const c = d.camera();
      return c ? { position: c.position, target: c.target } : null;
    },
    flyPose(guid) {
      const vp = d.viewpoint(guid);
      if (vp) return vp;
      const pin = d.pinViewer(guid);
      const c = d.camera();
      if (!pin || !c) return null;
      const f = framingBox(pin, d.elementBox(guid));
      const centre: Vec3 = [(f.box[0] + f.box[3]) / 2, (f.box[1] + f.box[4]) / 2, (f.box[2] + f.box[5]) / 2];
      // keep the way the camera looks (its azimuth and pitch), come to the distance that fits the framing
      let dir: Vec3 = [c.target[0] - c.position[0], c.target[1] - c.position[1], c.target[2] - c.position[2]];
      const len = Math.hypot(dir[0], dir[1], dir[2]);
      dir = len > 1e-6 ? [dir[0] / len, dir[1] / len, dir[2] / len] : [0, -0.5, -1];
      const dist = frameDistance(f.radius, c.fov, c.aspect);
      return { position: [centre[0] - dir[0] * dist, centre[1] - dir[1] * dist, centre[2] - dir[2] * dist], target: centre };
    },
    followPose(w: WalkerNow, guid: string, _p: number) {
      const sh = d.shift();
      const at = planToViewer(w.x, w.y, 0, sh);
      const feet: Vec3 = [at[0], w.floor, at[2]];
      // behind and above, scaled to the model (plant: 12 m back and 7 m up; a house: 5 m back and 3 m up)
      const back = Math.min(14, Math.max(5, d.modelSize() * 0.11));
      const up = back * 0.6;
      const pin = d.pinViewer(guid);
      let dx = 0;
      let dz = 0;
      if (pin && Math.hypot(pin[0] - feet[0], pin[2] - feet[2]) > 0.5) { dx = pin[0] - feet[0]; dz = pin[2] - feet[2]; } else { const h = (w.headingDeg * Math.PI) / 180; dx = Math.sin(h); dz = -Math.cos(h); }
      const len = Math.hypot(dx, dz) || 1;
      dx /= len;
      dz /= len;
      const position: Vec3 = [feet[0] - dx * back, feet[1] + up + 1, feet[2] - dz * back];
      // look at the middle between the walker and the issue, so that both are in frame
      const me: Vec3 = [feet[0], feet[1] + 1.2, feet[2]];
      const target: Vec3 = pin ? [(me[0] + pin[0]) / 2, (me[1] + pin[1]) / 2, (me[2] + pin[2]) / 2] : [me[0] + dx * back, me[1], me[2] + dz * back];
      return { position, target };
    },
    floorY(guid) {
      return d.floorY(guid);
    },
    moveCamera(pose, damp = false) {
      if (!damp) { smooth = null; d.moveCamera(pose.position, pose.target); return; }
      const now = performance.now();
      if (!smooth) {
        const c = d.camera();
        smooth = c ? { position: [...c.position], target: [...c.target] } : { position: [...pose.position], target: [...pose.target] };
        smoothAt = now - 16;
      }
      // eased: the camera closes 1 - e^(-dt/0.35) of the way to the chase pose each frame
      const k = 1 - Math.exp(-Math.min(0.25, Math.max(0.001, (now - smoothAt) / 1000)) / 0.35);
      smoothAt = now;
      const mix = (a: Vec3, b: Vec3): Vec3 => [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];
      smooth = { position: mix(smooth.position, pose.position), target: mix(smooth.target, pose.target) };
      d.moveCamera(smooth.position, smooth.target);
    },
    level(name, cut3d = 'auto') {
      const ov = d.overhead();
      const sts = d.storeys().slice().sort((x, y) => x.elevation - y.elevation);
      const st = name === null ? undefined : sts.find((s) => s.name === name);
      // the 3D view: the section box from the model's bottom to the top of this level (buildings only, unless asked)
      let top: number | null = null;
      const sec = d.section();
      const bounds = d.modelBounds();
      const want = cut3d === 'on' || (cut3d === 'auto' && d.profile() === 'building');
      if (name && st && sec && bounds && want) {
        const next = sts[sts.indexOf(st) + 1];
        top = next ? next.elevation - 0.05 : st.elevation + 1.8;
        const y = top - d.shift()[2]!;
        if (boxLevel !== name) {
          boxLevel = name;
          if (!boxSnap) boxSnap = { enabled: sec.config.box.enabled, min: sec.config.box.min ? [...sec.config.box.min] : null, max: sec.config.box.max ? [...sec.config.box.max] : null };
          sec.set({ box: { enabled: true, min: [...bounds.min], max: [bounds.max[0], y, bounds.max[2]] } });
        }
      }
      let plan = false;
      if (ov && ov.isOpen) {
        if (!name || !st) ov.setCut(null);
        else {
          const dim = new Set(d.issueLevels().filter((i) => i.level && i.level !== name).map((i) => i.guid));
          ov.setCut({ level: name, elevation: st.elevation, height: CUT_HEIGHT, dim, at: walkSim.walker ? [walkSim.walker.x, walkSim.walker.y] : null });
          plan = true;
        }
      }
      return { plan, top };
    },
    examine(guid) {
      d.select(guid ?? prevSel);
      const ov = d.overhead();
      if (ov?.isOpen && guid) ov.setSelected(guid, true);
      d.redraw3d();
    },
  };
  return host;
}
