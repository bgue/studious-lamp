// Issue rounds in animation scripts, the maths without DOM or three.js (tests/issue-walk.test.ts): the order of a round (nearest neighbour,
// priority, number), the time of a walk, the heading of the walker, the fading trail, and the simulated statuses with their counter.
//
// Frames: plan coordinates are the IFC frame seen from above (x east, y north), metres. The viewer frame is converted in splitMath.ts.

/** What a script knows of an issue when it compiles: its facts and where its pin stands on the plan (null: no pin). */
export interface IssueRef {
  guid: string;
  /** The pin number (the number shown on the pins). */
  number: number;
  title: string;
  type: string;
  status: string;
  priority: string;
  level: string;
  /** The level's elevation, metres, when known. */
  elevation: number | null;
  /** Pin point, IFC project coordinates, metres. Null when the issue has no pin. */
  x: number | null;
  y: number | null;
  z: number | null;
}

/** What the compiler needs of the issues (the viewer passes it; the tests pass a list). */
export interface IssueSource {
  /** Every issue, any order. */
  list(): IssueRef[];
  /** The guids of the issues that match a filter expression of the Issues filter (`Type = 'Inspection'`), or an error text. Absent: filters are an error. */
  filter?(query: string): { guids: string[]; error?: string };
  /** Another fact of an issue by column name (a property such as `Field.Specialty`); null when it has none. */
  field?(guid: string, column: string): string | number | boolean | null;
  /** The GlobalIds of the elements an issue is about (the selection of its viewpoints), for `the elements of issue 12`. */
  elements?(guid: string): string[];
  /** The plan point of the 3D camera (IFC metres): where a round starts. */
  start?(): [number, number] | null;
  /** The elevation of the level the viewer is on (the selected issue's), or null: a route then starts at the lowest level. */
  startElevation?(): number | null;
  /** Stairs, ramps and ladders of the model, plan points: a walk between levels passes the nearest one. */
  stairs?(): Array<{ x: number; y: number; name?: string }>;
}

export type RoundOrder = 'nearest' | 'priority' | 'number' | 'route';

export const ROUND_ORDERS: readonly RoundOrder[] = ['nearest', 'priority', 'number', 'route'];

/** Walking pace in metres per second. */
export const WALK_SPEED = 1.4;
/** A walk at the default pace is sped up so that it takes no longer than this (seconds). Say `at N metres per second` or `over N seconds` for exact timing. */
export const WALK_CAP_SECONDS = 12;
/** The shortest default walk (seconds), so that a few steps are still seen. */
export const WALK_MIN_SECONDS = 0.5;
/** The trail behind the walker fades over this many metres. */
export const TRAIL_METRES = 30;
/** The eye height of the walker, metres above the floor. */
export const EYE_HEIGHT = 1.6;

const PRIORITY_RANK: Record<string, number> = { critical: 0, urgent: 0, blocker: 0, high: 1, major: 1, normal: 2, medium: 2, moderate: 2, low: 3, minor: 3, trivial: 4 };

/** Lower first; an unknown or empty priority last. */
export const priorityRank = (p: string): number => PRIORITY_RANK[p.trim().toLowerCase()] ?? 9;

export const planDistance = (a: readonly [number, number], b: readonly [number, number]): number => Math.hypot(b[0] - a[0], b[1] - a[1]);

/**
 * The order of a round. `number`: by pin number. `priority`: most urgent first, then by number. `nearest`: a nearest-neighbour walk that begins at
 * `start` (the camera) or, without one, at the issue with the lowest number; ties go to the lower number. Issues without a pin are left out.
 */
export function orderIssues(items: readonly IssueRef[], order: RoundOrder | null, start: readonly [number, number] | null): IssueRef[] {
  const pinned = items.filter((i) => i.x !== null && i.y !== null).slice().sort((a, b) => a.number - b.number);
  if (order === null || order === 'number') return pinned;
  if (order === 'priority') return pinned.slice().sort((a, b) => priorityRank(a.priority) - priorityRank(b.priority) || a.number - b.number);
  const left = pinned.slice();
  const out: IssueRef[] = [];
  let at: [number, number] | null = start ? [start[0], start[1]] : null;
  while (left.length) {
    let best = 0;
    if (at) {
      let bd = Infinity;
      for (let i = 0; i < left.length; i++) {
        const d = planDistance(at, [left[i]!.x!, left[i]!.y!]);
        if (d < bd - 1e-9) { bd = d; best = i; }
      }
    }
    const [next] = left.splice(best, 1);
    out.push(next!);
    at = [next!.x!, next!.y!];
  }
  return out;
}

/** The length of a route through these plan points, metres. */
export function routeLength(points: ReadonlyArray<readonly [number, number]>): number {
  let s = 0;
  for (let i = 1; i < points.length; i++) s += planDistance(points[i - 1]!, points[i]!);
  return s;
}

export interface WalkTime {
  seconds: number;
  /** The speed that fits the time, metres per second. */
  speed: number;
  /** The default pace was sped up to keep the walk short. */
  capped: boolean;
}

/**
 * How long a walk of `distance` metres takes. Default: at 1.4 m/s, but never more than WALK_CAP_SECONDS (and at least WALK_MIN_SECONDS for a
 * walk of any length). `speed`: exactly at that pace. `seconds`: exactly that long. A walk of no length takes no time.
 */
export function walkTime(distance: number, o: { speed?: number; seconds?: number } = {}): WalkTime {
  if (!(distance > 1e-9)) return { seconds: 0, speed: o.speed ?? WALK_SPEED, capped: false };
  if (o.seconds !== undefined) return { seconds: Math.max(0, o.seconds), speed: o.seconds > 0 ? distance / o.seconds : Infinity, capped: false };
  if (o.speed !== undefined && o.speed > 0) return { seconds: distance / o.speed, speed: o.speed, capped: false };
  const raw = distance / WALK_SPEED;
  const seconds = Math.min(WALK_CAP_SECONDS, Math.max(WALK_MIN_SECONDS, raw));
  return { seconds, speed: distance / seconds, capped: raw > WALK_CAP_SECONDS };
}

/** The way from `a` to `b`, degrees clockwise from the top of the plan (north up); `fallback` when the two are the same point. */
export function headingOf(a: readonly [number, number], b: readonly [number, number], fallback = 0): number {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  if (Math.hypot(dx, dy) < 1e-9) return fallback;
  return ((Math.atan2(dx, dy) * 180) / Math.PI + 360) % 360;
}

export const lerp2 = (a: readonly [number, number], b: readonly [number, number], p: number): [number, number] => [a[0] + (b[0] - a[0]) * p, a[1] + (b[1] - a[1]) * p];

/** The point at progress `p` (0..1) along a path of plan points, and the heading of the stretch it is on. */
export function polylineAt(points: ReadonlyArray<readonly [number, number]>, p: number, fallbackHeading = 0): { x: number; y: number; headingDeg: number } {
  const n = points.length;
  if (n === 0) return { x: 0, y: 0, headingDeg: fallbackHeading };
  if (n === 1) return { x: points[0]![0], y: points[0]![1], headingDeg: fallbackHeading };
  const lens: number[] = [];
  let total = 0;
  for (let i = 1; i < n; i++) { const l = planDistance(points[i - 1]!, points[i]!); lens.push(l); total += l; }
  let want = Math.min(1, Math.max(0, p)) * total;
  let heading = fallbackHeading;
  for (let i = 1; i < n; i++) {
    const l = lens[i - 1]!;
    if (l > 1e-9) heading = headingOf(points[i - 1]!, points[i]!, heading);
    if (want <= l || i === n - 1) {
      const q = l > 1e-9 ? Math.min(1, want / l) : 1;
      const [x, y] = lerp2(points[i - 1]!, points[i]!, q);
      return { x, y, headingDeg: heading };
    }
    want -= l;
  }
  return { x: points[n - 1]![0], y: points[n - 1]![1], headingDeg: heading };
}

/** `hh:mm:ss` of a number of seconds. */
export function clockText(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  const p = (n: number): string => String(n).padStart(2, '0');
  return `${p(Math.floor(s / 3600))}:${p(Math.floor((s % 3600) / 60))}:${p(s % 60)}`;
}

// ---------------------------------------------------------------- the trail

export interface TrailPoint {
  x: number;
  y: number;
  /** Metres walked in all when the walker was here. */
  s: number;
}

const MAX_TRAIL = 600;

/** Add a point to a trail (a point closer than 5 cm to the last one is dropped); the oldest go when it is long. */
export function pushTrail(trail: TrailPoint[], p: TrailPoint): TrailPoint[] {
  const last = trail[trail.length - 1];
  if (last && Math.hypot(p.x - last.x, p.y - last.y) < 0.05) return trail;
  trail.push(p);
  if (trail.length > MAX_TRAIL) trail.splice(0, trail.length - MAX_TRAIL);
  return trail;
}

/** The opacity 0..1 of a trail point when the walker has walked `now` metres in all: 1 at the walker, 0 from TRAIL_METRES behind. */
export const trailAlpha = (pointS: number, now: number, length = TRAIL_METRES): number => Math.min(1, Math.max(0, 1 - (now - pointS) / length));

// ---------------------------------------------------------------- simulated statuses

const CLOSED = /^(closed|resolved|done|completed|fixed|verified|cancel+ed)$/i;
const ACTIVE = /^(in[ _-]?progress|active|started|assigned|working|under review|doing)$/i;

export const isClosed = (status: string): boolean => CLOSED.test(status.trim());

/** The colour a pin takes while its status is simulated: closed green, in progress amber, anything else open blue. */
export function simColour(status: string): string {
  if (isClosed(status)) return '#2e9e5b';
  if (ACTIVE.test(status.trim())) return '#e0a100';
  return '#4a78d6';
}

/**
 * The simulated statuses of a round: what the script set, over what the issues really have. Nothing here touches the topics; `end()` forgets
 * every change, so the pins and the counter go back to the real data exactly.
 */
export class SimStatuses {
  private scope: string[] = [];
  private base = new Map<string, string>();
  private over = new Map<string, string>();
  private on = false;

  get active(): boolean {
    return this.on;
  }

  /** Start a round over these issues; `statusOf` gives the real status of each. */
  begin(scope: Iterable<string>, statusOf: (guid: string) => string): void {
    this.scope = [...new Set(scope)];
    this.base = new Map(this.scope.map((g) => [g, statusOf(g)]));
    this.over = new Map();
    this.on = true;
  }

  /** Forget every simulated change. */
  end(): void {
    this.on = false;
    this.over.clear();
    this.base.clear();
    this.scope = [];
  }

  set(guid: string, status: string): void {
    if (!this.on) return;
    if (!this.base.has(guid)) { this.scope.push(guid); this.base.set(guid, status); }
    this.over.set(guid, status);
  }

  /** The status now: the simulated one, else the real one, else null for an issue the round does not know. */
  statusOf(guid: string): string | null {
    return this.over.get(guid) ?? this.base.get(guid) ?? null;
  }

  /** Has the script changed this issue's status. */
  changed(guid: string): boolean {
    return this.over.has(guid);
  }

  /** The guids whose status the script changed. */
  changedGuids(): string[] {
    return [...this.over.keys()];
  }

  get total(): number {
    return this.scope.length;
  }

  /** How many of the issues of the round are closed now. */
  get closed(): number {
    let n = 0;
    for (const g of this.scope) if (isClosed(this.statusOf(g) ?? '')) n++;
    return n;
  }

  /** `Closed 12 / 58`. */
  get text(): string {
    return `Closed ${this.closed} / ${this.total}`;
  }
}
