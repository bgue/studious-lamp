// A walk recorded from GPS fixes: the line, the distance, the time spent moving, and how good the fixes were. Pure: no DOM, no storage.
//
// Adding up the distance between fixes counts the trembling of GPS as walking. So each point is the mean of the last few seconds; somebody walks only when
// they got further in the last ten seconds than a stroll; and the line has a corner only where it moved further from the last one than the fixes tremble.
// A jump no one can walk is left out. Where the phone gave nothing for a while (screen off, no signal) the line is broken and the metres across the
// hole are not counted. Measured on simulated walks of a known length in tests/field-trace.test.ts. Some phones also tell their speed, which
// comes from another measurement: the distance by that is given beside ours, to learn on real phones which one is better.
//
// Privacy: points are metres east and north of the first fix. The place on Earth is needed to work that out, is private to this class, and nothing gives it out.

export interface Fix { lat: number; lon: number; /** Metres, radius. */ acc: number; /** Milliseconds. */ t: number; /** Metres a second, when the phone tells it. */ speed?: number | null }
export interface Point { x: number; y: number; t: number }
export interface TraceStats {
  /** Metres. */
  distance: number;
  /** Metres by the speed the phone tells; null when it tells none. */
  bySpeed: number | null;
  /** Seconds. */
  moving: number; elapsed: number;
  /** Metres a second while moving; null before there is a step, and when the fixes are too poor to tell walking from standing. */
  speed: number | null;
  fixes: number;
  /** Fixes that were not used: too poor, or a jump. */
  poor: number; jumps: number;
  /** Metres: the middle one and the worst tenth. */
  accuracy: number | null; accuracyBad: number | null;
  /** Holes in the line. */
  gaps: number; /** Seconds without any fix, the longest. */ longestGap: number;
  /** Metres in a straight line from the first point to the last. */
  startToEnd: number;
  /** Compass against walking direction, degrees: the middle difference, and how much it varies. */
  compass: number | null; compassSpread: number | null; compassSteps: number;
}

/** Metres: a fix worse than this says nothing about a walk on a site. */
export const POOR_ACC = 50;
/** Metres: with worse fixes than this the moving time is a guess (simulated: a quarter too short at 7.5 m). */
const SPEED_ACC = 6;
const GAP_S = 15, WALK_MAX = 4, SLOW = 0.5, MEAN_S = 5, LOOK_S = 10;
const stepOf = (acc: number): number => Math.min(15, Math.max(4, acc * 1.3));
const RAD = Math.PI / 180;
const at = (sorted: readonly number[], q: number): number | null => (sorted.length ? sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))]! : null);
/** The way from here to there: metres and degrees from north. */
export const wayTo = (a: { x: number; y: number }, b: { x: number; y: number }): { d: number; b: number } => ({ d: Math.hypot(b.x - a.x, b.y - a.y), b: (Math.atan2(b.x - a.x, b.y - a.y) / RAD + 360) % 360 });
const WINDS = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'] as const;
/** "13.2 m SE": how far and which way, for finding a place without turn by turn. */
export const wayText = (w: { d: number; b: number }): string => `${w.d < 100 ? w.d.toFixed(1) : Math.round(w.d)} m ${WINDS[Math.round(w.b / 45) % 8]}`;
/** -180 to 180. */
export const turn = (from: number, to: number): number => ((((to - from) % 360) + 540) % 360) - 180;

export class Trace {
  /** The line; a new part begins after a hole or a pause. */
  readonly parts: Point[][] = [];
  /** Where the phone is now, which can be a little ahead of the line. */
  now: (Point & { acc: number }) | null = null;
  #origin: { lat: number; lon: number; kx: number; ky: number } | null = null;
  #last: number | null = null;
  /** The fixes of the last seconds that were used. */
  #recent: Array<Point & { acc: number }> = [];
  #bySpeed = 0; #speeds = 0;
  #jump = 0;
  #paused = false;
  #began: number | null = null; #elapsed = 0;
  #distance = 0; #moving = 0; #fixes = 0; #poor = 0; #jumps = 0; #gaps = 0; #longest = 0;
  #accs: number[] = [];
  #offsets: number[] = [];

  /** `heading`: what the compass says now (degrees from north), when it is on. */
  add(f: Fix, heading: number | null = null): void {
    if (this.#paused || ![f.lat, f.lon, f.acc, f.t].every(Number.isFinite) || (this.#last !== null && f.t <= this.#last)) return;
    this.#began ??= f.t;
    const quiet = this.#last === null ? 0 : (f.t - this.#last) / 1000;
    this.#longest = Math.max(this.#longest, quiet);
    this.#last = f.t;
    this.#fixes++;
    this.#accs.push(f.acc);
    if (f.acc > POOR_ACC) { this.#poor++; return; }
    if (!this.#origin) {
      const s = Math.sin(f.lat * RAD), w = 1 - 0.0066943799901413165 * s * s, a = 6378137;
      this.#origin = { lat: f.lat, lon: f.lon, kx: (RAD * a * Math.cos(f.lat * RAD)) / Math.sqrt(w), ky: (RAD * a * (1 - 0.0066943799901413165)) / w ** 1.5 };
    }
    const o = this.#origin;
    const p: Point = { x: (f.lon - o.lon) * o.kx, y: (f.lat - o.lat) * o.ky, t: f.t };
    this.now = { ...p, acc: f.acc };
    const before = this.#recent[this.#recent.length - 1];
    const dt = before ? (p.t - before.t) / 1000 : 0, moved = before ? Math.hypot(p.x - before.x, p.y - before.y) : 0;
    if (typeof f.speed === 'number' && f.speed >= 0) { this.#speeds++; if (f.speed >= SLOW && dt > 0 && dt <= GAP_S) this.#bySpeed += f.speed * dt; }
    if (before && moved > WALK_MAX * dt + f.acc) {
      this.#jumps++;
      // three in a row: the phone is there, and it was wrong before
      if (++this.#jump >= 3) this.#break(p, f.acc);
      return;
    }
    this.#jump = 0;
    // a phone that lies still may say nothing for a while: only a hole with a move across it breaks the line
    if (before && dt > GAP_S && moved > stepOf(f.acc)) { this.#break(p, f.acc); return; }
    this.#recent.push({ ...p, acc: f.acc });
    while (p.t - this.#recent[0]!.t > LOOK_S * 1000 && this.#recent.length > 2) this.#recent.shift();
    const m = this.#mean(p.t), part = this.parts[this.parts.length - 1], a = part?.[part.length - 1];
    if (!part) { this.parts.push([m]); return; }
    if (!a) { part.push(m); return; }
    // walking: further in the last seconds than somebody who strolls, and than the fixes tremble
    const first = this.#recent[0]!, span = (p.t - first.t) / 1000;
    if (span <= 0 || Math.hypot(p.x - first.x, p.y - first.y) < Math.max(SLOW * span, 1.3 * f.acc * Math.min(1, span / LOOK_S))) return;
    if (dt <= GAP_S) this.#moving += dt;
    const d = Math.hypot(m.x - a.x, m.y - a.y);
    if (d < stepOf(f.acc)) return;
    part.push(m);
    this.#distance += d;
    if (heading !== null && Number.isFinite(heading)) this.#offsets.push(turn((Math.atan2(m.x - a.x, m.y - a.y) / RAD + 360) % 360, heading));
  }
  /** The middle of the last seconds; a better fix counts for more. */
  #mean(t: number): Point {
    let w = 0, x = 0, y = 0;
    for (const p of this.#recent) if (t - p.t <= MEAN_S * 1000) { const k = 1 / Math.max(1, p.acc) ** 2; w += k; x += p.x * k; y += p.y * k; }
    return { x: x / w, y: y / w, t };
  }
  #break(p: Point, acc: number): void { this.#gaps++; this.#jump = 0; this.#recent = [{ ...p, acc }]; this.parts.push([p]); }

  /** The place now, as the mean of the last seconds: for somebody who stands still. */
  here(): (Point & { acc: number }) | null { return this.now && this.#recent.length ? { ...this.#mean(this.now.t), acc: this.now.acc } : null; }

  pause(t: number): void { if (this.#paused) return; this.#paused = true; if (this.#began !== null) this.#elapsed += Math.max(0, t - this.#began); this.#began = null; }
  resume(t: number): void { if (!this.#paused) return; this.#paused = false; this.#began = t; this.#last = null; this.#jump = 0; this.#recent = []; if (this.parts[this.parts.length - 1]?.length) this.parts.push([]); }
  get paused(): boolean { return this.#paused; }

  /** `t`: the time now. */
  stats(t: number): TraceStats {
    const accs = [...this.#accs].sort((a, b) => a - b);
    const all = this.parts.flat(), a = all[0], b = this.now;
    // the middle of angles: around the direction they point to together
    const mean = Math.atan2(this.#offsets.reduce((s, d) => s + Math.sin(d * RAD), 0), this.#offsets.reduce((s, d) => s + Math.cos(d * RAD), 0)) / RAD;
    const off = this.#offsets.map((d) => turn(mean, d)).sort((x, y) => x - y), mid = at(off, 0.5);
    return {
      distance: this.#distance, bySpeed: this.#speeds ? this.#bySpeed : null, moving: this.#moving, elapsed: (this.#elapsed + (this.#began !== null ? Math.max(0, t - this.#began) : 0)) / 1000, speed: this.#moving && (at(accs, 0.5) ?? 99) <= SPEED_ACC ? this.#distance / this.#moving : null,
      fixes: this.#fixes, poor: this.#poor, jumps: this.#jumps, accuracy: at(accs, 0.5), accuracyBad: at(accs, 0.9), gaps: this.#gaps, longestGap: this.#longest,
      startToEnd: a && b ? Math.hypot(b.x - a.x, b.y - a.y) : 0,
      compass: mid === null ? null : turn(0, mean + mid), compassSpread: mid === null ? null : at(off.map((d) => Math.abs(d - mid)).sort((x, y) => x - y), 0.5), compassSteps: off.length,
    };
  }
}
