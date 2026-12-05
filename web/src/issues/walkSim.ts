// Issue rounds while a script plays: the one shared state that the plan, the 3D pins and the HUD draw from (the inspector marker and its trail,
// the issue being examined, the simulated statuses with their counter), and the host that connects it to the viewer. No DOM here; the viewer
// part is in plugins/fieldIssues.ts. The score player's host (anim/viewerHost.ts) drives it from the `issue*` cues.
//
// Nothing is written to the issues: the statuses live in `statuses` (walkMath.ts SimStatuses) and are forgotten by end(), which the player
// calls when the script ends, is stopped, or is abandoned.

import { SimStatuses, clockText, pushTrail, planDistance } from './walkMath';
import type { TrailPoint } from './walkMath';

export type Vec3 = [number, number, number];
export interface Pose { position: Vec3; target: Vec3 }

export interface WalkerNow {
  /** Plan point, IFC metres. */
  x: number;
  y: number;
  /** Degrees clockwise from the top of the plan. */
  headingDeg: number;
  /** The floor under the walker, viewer Y. */
  floor: number;
}

/** What the viewer offers a round (plugins/fieldIssues.ts installs it). */
export interface WalkHost {
  /** A round starts: pins on, the markers of the selection on in 3D, the counter up. */
  begin(): void;
  /** The round is over: put all of it back. */
  end(): void;
  /** The real status of an issue. */
  statusOf(guid: string): string;
  /** Something the panes draw changed: redraw them. `follow`: the walker moved, keep it in view on the plan. */
  changed(follow?: boolean): void;
  cameraPose(): Pose | null;
  /** The pose of the 3D camera that flies to this issue (its viewpoint, else a frame of its pin). */
  flyPose(guid: string): Pose | null;
  /** The chase pose: behind and above the walker (scaled to the model), looking towards the pin of `guid` so that both are in frame. `p` is the progress of the walk. */
  followPose(w: WalkerNow, guid: string, p: number): Pose | null;
  /** The floor (viewer Y) under an issue's pin. */
  floorY(guid: string): number | null;
  /** Move the 3D camera. `damp`: ease towards the pose (the chase view) instead of jumping to it. */
  moveCamera(pose: Pose, damp?: boolean): void;
  /**
   * The walker is on this level: cut the plan there and dim the pins of other levels, and (`cut3d` on, or auto for a building) cut the 3D view with the
   * section box. `plan`: the plan was cut; `top`: the top of the 3D box, IFC z metres, or null when the 3D view was not cut.
   */
  level(level: string | null, cut3d?: 'on' | 'off' | 'auto'): { plan: boolean; top: number | null };
  /** Ring and pulse the pin in the plan and in 3D (null: none). */
  examine(guid: string | null): void;
}

type Listener = () => void;

export class WalkSim {
  host: WalkHost | null = null;
  readonly statuses = new SimStatuses();
  walker: WalkerNow | null = null;
  trail: TrailPoint[] = [];
  /** Metres walked in all this round. */
  walked = 0;
  examining: string | null = null;
  /** The level the plan is cut at, or null. */
  level: string | null = null;
  /** The level the 3D view is cut at, or null. */
  level3d: string | null = null;
  /** The simulated clock of the round, seconds: real walking time at pace plus examining (the film may be sped up). */
  clock = 0;
  /** The issues visited (walked to or examined). */
  readonly visited = new Set<string>();
  /** The lines written to the console this round (the same text as the console). */
  lines: string[] = [];
  private on = false;
  private listeners = new Set<Listener>();

  get active(): boolean {
    return this.on;
  }

  onChange(cb: Listener): () => void {
    this.listeners.add(cb);
    return () => this.listeners.delete(cb);
  }

  /** Counts the changes that are not a step of the walker (a status, the examined issue, the start and the end): the pins redraw when it moves. */
  rev = 0;

  private emit(follow = false): void {
    if (!follow) this.rev++;
    for (const l of [...this.listeners]) l();
    this.host?.changed(follow);
  }

  /** A round over these issues starts. */
  begin(scope: Iterable<string>): void {
    if (this.on) this.end();
    this.on = true;
    this.walker = null;
    this.trail = [];
    this.walked = 0;
    this.examining = null;
    this.level = null;
    this.level3d = null;
    this.clock = 0;
    this.visited.clear();
    this.lines = [];
    const h = this.host;
    this.statuses.begin(scope, (g) => h?.statusOf(g) ?? '');
    h?.begin();
    this.emit();
  }

  /** The round is over (or stopped): every simulated change goes. */
  end(): void {
    if (!this.on) return;
    this.on = false;
    this.statuses.end();
    this.walker = null;
    this.trail = [];
    this.walked = 0;
    this.examining = null;
    this.level = null;
    this.level3d = null;
    this.host?.examine(null);
    this.host?.end();
    this.emit();
  }

  /** One line to the console: `[script] hh:mm:ss text` (the simulated clock). */
  log(text: string, clock = this.clock): void {
    const line = `[script] ${clockText(clock)} ${text}`;
    if (this.lines.length < 5000) this.lines.push(line);
    console.info(line);
  }

  /** The line that closes a round: issues visited, metres walked, simulated time, issues closed. */
  summary(): string {
    return `round: ${this.visited.size} issue${this.visited.size === 1 ? '' : 's'} visited, ${Math.round(this.walked)} m walked, ${clockText(this.clock)} simulated time, ${this.statuses.text.toLowerCase()}`;
  }

  /** Put the walker at a plan point; the way walked since the last call grows the trail. */
  moveWalker(x: number, y: number, headingDeg: number, floor: number): void {
    if (!this.on) return;
    const prev = this.walker;
    if (prev) this.walked += planDistance([prev.x, prev.y], [x, y]);
    else this.trail = [];
    this.walker = { x, y, headingDeg, floor };
    pushTrail(this.trail, { x, y, s: this.walked });
    this.emit(true);
  }

  setExamine(guid: string | null): void {
    if (!this.on || this.examining === guid) return;
    this.examining = guid;
    this.host?.examine(guid);
    this.emit();
  }

  setStatus(guid: string, status: string): void {
    if (!this.on) return;
    this.statuses.set(guid, status);
    this.emit();
  }
}

/** The one round state of the viewer. */
export const walkSim = new WalkSim();

export function setWalkHost(h: WalkHost | null): void {
  walkSim.host = h;
}
