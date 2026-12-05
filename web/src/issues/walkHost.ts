// Issue rounds, the viewer part: the WalkHost (walkSim.ts) that connects a round to the 3D camera, the pins of the 3D view, the overhead plan
// and the split screen, and the counter on the HUD. Wiring only; the maths are in walkMath.ts and splitMath.ts. Installed by plugins/fieldIssues.ts.

import { frameDistance, framingBox, planToViewer } from './splitMath';
import type { Box6, Vec3 } from './splitMath';
import { EYE_HEIGHT, simColour } from './walkMath';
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
      const ov = d.overhead();
      ov?.setSim(null);
      ov?.setWalk(null);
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
    followPose(w: WalkerNow, guid: string, p: number) {
      const sh = d.shift();
      const h = (w.headingDeg * Math.PI) / 180;
      const dx = Math.sin(h);
      const dy = Math.cos(h);
      const at = planToViewer(w.x, w.y, 0, sh);
      const feet: Vec3 = [at[0], w.floor, at[2]];
      const dirV: Vec3 = [dx, 0, -dy];
      const position: Vec3 = [feet[0] - dirV[0] * 3.2, feet[1] + EYE_HEIGHT + 1.1, feet[2] - dirV[2] * 3.2];
      const ahead: Vec3 = [feet[0] + dirV[0] * 6, feet[1] + EYE_HEIGHT - 0.5, feet[2] + dirV[2] * 6];
      const pin = d.pinViewer(guid);
      // towards the end of the walk the view turns to the pin
      const k = pin ? Math.min(1, Math.max(0, (p - 0.65) / 0.35)) : 0;
      const e = k * k * (3 - 2 * k);
      const target: Vec3 = pin ? [ahead[0] + (pin[0] - ahead[0]) * e, ahead[1] + (pin[1] - ahead[1]) * e, ahead[2] + (pin[2] - ahead[2]) * e] : ahead;
      return { position, target };
    },
    floorY(guid) {
      return d.floorY(guid);
    },
    moveCamera(pose) {
      d.moveCamera(pose.position, pose.target);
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
