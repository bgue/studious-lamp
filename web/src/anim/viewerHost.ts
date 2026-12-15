// The viewer side of the score player: starts a runner for each cue kind of src/anim/score.ts, keeps what a restore needs and
// puts it back. See src/anim/player.ts for the clock. Cue kinds: cameraPath, camera (pose, frame, view, orbitDeg), param, preset,
// view, visibility (fades the alpha of the elements that appear or disappear), select. caption, label and hover are drawn by the
// HUD layer (src/anim/hud), which gets the score from begin(); their runners here only report the cue start. Any cue kind this
// player does not know is skipped.

import { setLiveSchedule } from './fourd/liveTask';
import { Box3, Vector3 } from 'three';
import type { ViewerApp } from '../app';
import type { ElementId } from '../types';
import { computeFlyView, framing } from '../cinematic/flyto';
import { isPseudoOrtho, setPseudoOrtho, cancelNavigationMoves } from '../input/navigation';
import { cancelGizmoMove } from '../gizmo/camera';
import { getCinematic } from '../plugins/cinematic';
import { PARAMS_SCHEMA, applyParams } from '../ui/params';
import type { ParamsApp } from '../ui/params';
import { loadSets, unionBounds } from '../selectionSets';
import type { SelectionSet } from '../selectionSets';
import { isCriteria } from '../selectionSets';
import { runQuery } from '../query';
import { applyPlan, captureCamera, currentViewParams } from '../views/capture';
import type { ViewsApp } from '../views/capture';
import { changedSections } from '../views/model';
import type { ViewCamera } from '../views/model';
import { CameraPathSampler } from './path';
import { frameBox, fromAngles, namedAngles, toAngles, withAngles } from '../shots/angles';
import type { Pose as ShotPose } from '../shots/angles';
import { wrapDegrees } from '../registry/field';
import { blendNumbers, diffParams, easeValue, getAt, nest, pathKeys, switchPoint } from './blend';
import type { Keys } from './blend';
import type { CameraAngles, CameraPose, Cue, ElementRef, PlayOptions, Score, V3, ViewState } from './score';
import type { CueRunner, PlayerHost } from './player';
import { getHudLayer } from './hud';
import { OverlayGate, applyOverlaysToDom, overlayDefault } from './overlays';
import { walkSim } from '../issues/walkSim';
import type { Pose } from '../issues/walkSim';
import { WALK_SPEED, clockText, polylineAt } from '../issues/walkMath';
import { collapseRunner, explodeRunner, focusRunner, sectionRunner, tintRunner } from './fourd/cues';
import { resolvePlan } from './fourd/plans';
import { cueRunnerFor } from './cueRunners';
import type { CueRunnerEnv } from './cueRunners';
import { getTempWorksLayer } from './fourd/tempWorksLayer';
import { Schedule4dRunner } from './fourd/runner';
import { ViewerLookSink } from './fourd/viewerSink';
import { ViewerExplode, ViewerFocus, ViewerSection } from './fourd/viewerTargets';
import type { FourDPlan } from '../schedule/types';

const PARAM_APPLY_MS = 50;
/** 4D: the x-ray sightlines run again at most this often (ms) while the hidden set changes (a video export: every frame). */
const FOURD_SIGHTLINES_MS = 400;

type Cam = ViewCamera;
interface Snapshot {
  camera: Cam;
  selection: ElementId[];
  hides: ElementId[];
  pins: ElementId[];
  params: Record<string, unknown>;
  post: { ao: boolean; vignette: boolean } | null;
  exploded: boolean;
  preset: string | null;
}

/** One group of elements that fades in (shown now, alpha rises) or out (hidden at the end). */
interface FadeGroup {
  ids: ElementId[];
  mode: 'in' | 'out';
  f: number;
  base: Float32Array;
  /** Hidden set after the cue (applied when the fade ends). */
  commit: Set<ElementId> | null;
  done: boolean;
  /** A fade that runs on the clock (a show or hide cue with no duration under a `fadeDefault`): from `at`, `dur` seconds. */
  timed?: { at: number; dur: number; ease: Extract<Cue, { kind: 'visibility' }>['ease'] };
}

interface PresetsLike {
  get?(id: string): unknown;
  apply(id: string): unknown;
  active?(): string | null;
  markActive?(id: string): boolean;
}
interface TopBarLike {
  modes?(): Array<{ id: string }>;
  apply?(id: string): boolean;
}
interface ViewsLike {
  get(key: string): { camera: Cam } | null;
}
const win = (): { __xrayPresets?: PresetsLike; __xrayTopBar?: TopBarLike; __xrayViews?: ViewsLike } => window as never;

const toV3 = (v: Vector3): V3 => [v.x, v.y, v.z];

type AnglesSweep = (p: number) => CameraPose;

export class ViewerScoreHost implements PlayerHost {
  private snap: Snapshot | null = null;
  private refs = new Map<string, ElementId[]>();
  private pathSpans: Array<[number, number]> = [];
  private pending = new Map<string, { keys: Keys; value: unknown }>();
  private lastParamApply = -Infinity;
  /**
   * Deterministic mode (the video export): settings are applied on every flush instead of at most once per PARAM_APPLY_MS of wall
   * clock, so a frame looks the same however fast or slow the machine runs.
   */
  exact = false;
  private forceParams = false;
  private groups = new Set<FadeGroup>();
  private sightlinesDirty = false;
  private camSetup = false;
  readonly warned = new Set<string>();
  // ---- 4D (src/anim/fourd)
  private readonly sink: ViewerLookSink;
  private readonly explode4d: ViewerExplode;
  private readonly section4d: ViewerSection;
  private readonly focus4d: ViewerFocus;
  /** The schedule4d runner that started last: the dynamic element references (`{ schedule }`) read its states. */
  private schedule: Schedule4dRunner | null = null;
  private planIds = new Map<FourDPlan, Int32Array>();
  private fourdSightDirty = false;
  private lastFourdSight = -Infinity;
  /** Issue pins and drawings while a score plays (src/anim/overlays.ts). */
  private readonly overlays = new OverlayGate((s) => applyOverlaysToDom(s));
  /** The `fadeDefault` of the score so far, seconds (null: none given). */
  private fadeDefault: number | null = null;
  private scoreCues: readonly Cue[] = [];

  constructor(private readonly app: ViewerApp) {
    this.sink = new ViewerLookSink(app, {
      sightlinesDirty: () => void (this.fourdSightDirty = true),
      select: (ids) => this.selectIds(ids),
    });
    this.explode4d = new ViewerExplode(app);
    this.section4d = new ViewerSection(app);
    this.focus4d = new ViewerFocus((ids) => this.selectIds(ids), () => (this.snap ? this.snap.selection.filter((id) => id < this.model.elements.length) : []));
  }

  private get model() {
    return this.app.controller.model;
  }
  private get vapp(): ViewsApp {
    return this.app as unknown as ViewsApp;
  }
  private get papp(): ParamsApp {
    return this.app as unknown as ParamsApp;
  }

  // ---------------------------------------------------------------- begin, finish, restore

  begin(score: Score, opts?: PlayOptions): void {
    const app = this.app;
    const cin = getCinematic();
    const ov = app.settings.overrides;
    this.snap = {
      camera: captureCamera(this.vapp, isPseudoOrtho()),
      selection: [...app.controller.selection],
      hides: [...ov.userHides],
      pins: [...ov.userPins],
      params: currentViewParams(this.papp),
      post: cin ? { ao: cin.post.settings.ao, vignette: cin.post.settings.vignette } : null,
      exploded: cin?.exploded === true,
      preset: win().__xrayPresets?.active?.() ?? null,
    };
    this.refs.clear();
    this.pending.clear();
    this.groups.clear();
    this.fadeDefault = null;
    this.scoreCues = score.cues;
    this.overlays.begin(overlayDefault(score, opts?.overlays, (c) => resolvePlan(c.plan)));
    // an issue round: the issues it touches, so that the counter knows its total
    const round = new Set<string>();
    for (const c of score.cues) if (c.kind === 'issueWalk' || c.kind === 'issueFly' || c.kind === 'issueExamine' || c.kind === 'issueStatus') round.add(c.guid);
    if (round.size) walkSim.begin(round);
    this.forceParams = false;
    this.camSetup = false;
    this.pathSpans = [];
    this.schedule = null;
    setLiveSchedule(null);
    this.fourdSightDirty = false;
    this.planIds.clear();
    this.sink.begin();
    this.section4d.begin();
    getHudLayer()?.setScore?.(score);
    score.cues.forEach((c, i) => {
      if (c.kind === 'cameraPath') this.pathSpans.push([c.at, c.at + c.dur]);
      this.prewarm(c, i);
    });
    if (cin) {
      cin.tour.stop();
      cin.cancelFlight();
      cin.externalCamera = true;
      cin.post.setPlaying(true);
    }
    cancelNavigationMoves();
    cancelGizmoMove();
  }

  finish(): void {
    for (const g of [...this.groups]) this.endGroup(g);
    this.groups.clear();
    this.forceParams = true;
    this.flushParams(Infinity);
    getHudLayer()?.setScore?.(null);
    this.overlays.end();
    if (walkSim.active && walkSim.visited.size) walkSim.log(walkSim.summary());
    walkSim.end();
    const cin = getCinematic();
    if (cin) {
      cin.externalCamera = false;
      cin.post.setPlaying(false);
    }
    if (this.sightlinesDirty) this.flushSightlines();
  }

  abandon(): void {
    this.groups.clear();
    this.pending.clear();
    this.forceParams = false;
    this.sightlinesDirty = false;
    this.snap = null;
    this.schedule?.abandon();
    this.schedule = null;
    setLiveSchedule(null);
    this.sink.abandon();
    this.explode4d.abandon();
    this.section4d.abandon();
    getHudLayer()?.setScore?.(null);
    this.overlays.end();
    walkSim.end();
    const cin = getCinematic();
    if (cin) {
      cin.externalCamera = false;
      cin.post.setPlaying(false);
    }
  }

  restore(keepCamera: boolean): void {
    const s = this.snap;
    if (!s) return;
    // 4D first: hides, alphas, tints, glow, explode offsets and the section box go back before the saved state is applied.
    if (this.schedule) this.schedule.restore();
    this.schedule = null;
    setLiveSchedule(null);
    this.sink.reset();
    this.explode4d.clear();
    this.section4d.restore();
    this.fourdSightDirty = false;
    const app = this.app;
    const cin = getCinematic();
    const model = this.model;
    const current = currentViewParams(this.papp);
    const params = changedSections(s.params, current);
    const run = (): void => void applyPlan(this.vapp, { params, selection: s.selection.filter((id) => id < model.elements.length), hides: s.hides, pins: s.pins, missing: [] });
    // A selection that comes back must not fly the camera to it.
    if (cin) cin.quietly(run);
    else run();
    if (cin && s.post) {
      cin.post.settings.ao = s.post.ao;
      cin.post.settings.vignette = s.post.vignette;
      cin.post.sync();
    }
    cin?.refreshFromConfig();
    if (cin) {
      if (s.exploded && !cin.exploded) cin.explode();
      else if (!s.exploded && cin.exploded) cin.collapse();
    }
    if (s.preset) {
      try {
        win().__xrayPresets?.markActive?.(s.preset);
      } catch {
        /* a presets plugin without the mark */
      }
    }
    if (!keepCamera) {
      this.writePose({ position: s.camera.position, target: s.camera.target, up: s.camera.up, fovDeg: s.camera.fov, ortho: s.camera.ortho }, true);
    }
    cin?.cancelFlight();
    app.runSightlinesNow();
    app.renderer.markDirty();
  }

  flush(time?: number): void {
    this.flushParams(this.exact ? Infinity : performance.now());
    if (time !== undefined) this.stepTimedFades(time);
    this.applyFades();
    this.sink.applyFrame();
    if (this.schedule) getTempWorksLayer(this.app).sync();
    if (this.fourdSightDirty) {
      const now = performance.now();
      if (this.exact || now - this.lastFourdSight >= FOURD_SIGHTLINES_MS) {
        this.lastFourdSight = now;
        this.fourdSightDirty = false;
        this.sightlinesDirty = true;
      }
    }
    if (this.sightlinesDirty) this.flushSightlines();
  }

  /** 4D: what the running schedule has done to the viewer (window.__xray4d.live). */
  fourdLive(): { planMs: number | null; progress: number | null; hidden: number; alphaOverrides: number; tinted: number; glow: number; active: number; completed: number; inactive: number } {
    const r = this.schedule;
    return {
      planMs: r && Number.isFinite(r.planTime) ? r.planTime : null,
      progress: r && Number.isFinite(r.progress) ? r.progress : null,
      ...this.sink.stats(),
      active: r ? r.idsIn('active').length : 0,
      completed: r ? r.idsIn('completed').length : 0,
    };
  }

  /** 4D: write the alpha, tint and glow overrides again (the frame loop calls it after the controller step, so the x-ray smoothing does not undo them). */
  applyFrame(): void {
    this.sink.applyFrame();
  }

  /** Advance the fades that run on the clock (show or hide cues without a duration under a `fadeDefault`). */
  private stepTimedFades(time: number): void {
    for (const g of [...this.groups]) {
      const t = g.timed;
      if (!t) continue;
      const raw = t.dur > 0 ? Math.min(1, Math.max(0, (time - t.at) / t.dur)) : 1;
      g.f = easeValue(t.ease, raw);
      if (raw >= 1) this.endGroup(g);
    }
  }

  /** Re-write the fade alphas (the frame loop calls it while paused, when no tick runs). */
  applyFades(): void {
    const alpha = this.app.renderer.state.alpha;
    for (const g of this.groups) {
      const w = g.mode === 'in' ? g.f : 1 - g.f;
      for (let i = 0; i < g.ids.length; i++) {
        const b = g.base[i]!;
        if (b > 0) alpha[g.ids[i]!] = Math.max(0.02, b * w);
      }
    }
  }

  // ---------------------------------------------------------------- element references

  private prewarm(c: Cue, index: number): void {
    const pre = (ref: ElementRef | null | undefined, field: string): void => {
      if (ref) this.resolveRef(ref, `${index}:${field}`);
    };
    if (c.kind === 'schedule4d') {
      const plan = resolvePlan(c.plan);
      if (plan) this.idsOfPlan(plan);
    } else if (c.kind === 'visibility') {
      pre(c.show, 'show');
      pre(c.hide, 'hide');
      pre(c.isolate, 'isolate');
    } else if (c.kind === 'select') pre(c.elements, 'elements');
    else if (c.kind === 'label' || c.kind === 'hover') pre(c.elements, 'elements');
    else if (c.kind === 'camera') {
      if ('frame' in c.to) pre(c.to.frame, 'frame');
      if ('orbitDeg' in c.to) pre(c.to.about, 'about');
    }
  }

  /** The element ids of a reference. A query, a set and a list are resolved once per play; `selection` is read when asked. */
  resolveRef(ref: ElementRef, key: string): ElementId[] {
    if ('selection' in ref) return [...this.app.controller.selection];
    // 4D: the elements in a state of the running schedule right now (empty without one); never cached.
    if ('schedule' in ref) return this.schedule?.idsIn(ref.schedule) ?? [];
    // script extensions: everything except the inner reference (resolved each time: the inner one may be live); deleted elements have no ids
    if ('allExcept' in ref) {
      const out = new Set(this.resolveRef(ref.allExcept, `${key}:except`));
      return this.model.elements.map((_, i) => i).filter((i) => !out.has(i));
    }
    if ('ghosts' in ref) return [];
    const hit = this.refs.get(key);
    if (hit) return hit;
    const model = this.model;
    let ids: ElementId[] = [];
    if ('all' in ref) ids = model.elements.map((_, i) => i);
    else if ('globalIds' in ref) {
      for (const g of ref.globalIds) {
        const id = model.byGlobalId.get(g);
        if (id !== undefined) ids.push(id);
      }
    } else if ('query' in ref) {
      const r = runQuery(model, ref.query);
      if (r.error) this.warnOnce(`query ${ref.query}`, `Score: query "${ref.query}" failed: ${r.error.message}`);
      else ids = r.ids;
    } else if ('set' in ref) {
      let sets: SelectionSet[] | null = null;
      try {
        sets = loadSets(window.localStorage, this.app.modelName);
      } catch {
        sets = null;
      }
      const want = ref.set.trim().toLowerCase();
      const s = sets?.find((x) => x.name.trim().toLowerCase() === want);
      if (!s) this.warnOnce(`set ${ref.set}`, `Score: no selection set named "${ref.set}".`);
      else if (isCriteria(s)) ids = runQuery(model, s.query).ids;
      else for (const g of s.globalIds) {
        const id = model.byGlobalId.get(g);
        if (id !== undefined) ids.push(id);
      }
    }
    this.refs.set(key, ids);
    return ids;
  }

  private warnOnce(key: string, msg: string): void {
    if (this.warned.has(key)) return;
    this.warned.add(key);
    console.warn(msg);
    this.app.showMessage(msg);
    setTimeout(() => this.app.showMessage(null), 4000);
  }

  private boxOf(ids: readonly ElementId[]): Box3 | null {
    const b = unionBounds(this.model, ids);
    return b ? new Box3(new Vector3(b[0], b[1], b[2]), new Vector3(b[3], b[4], b[5])) : null;
  }

  // ---------------------------------------------------------------- camera

  currentPose(): CameraPose {
    const c = captureCamera(this.vapp, isPseudoOrtho());
    return { position: c.position, target: c.target, up: c.up, fovDeg: c.fov, ortho: c.ortho };
  }

  /** Make the far plane and the orbit limits reach a camera at `dist` from its target. */
  private ensureReach(dist: number): void {
    const { camera, controls } = this.app.renderer;
    const b = this.app.loaded?.geometry.totalBounds();
    const diag = b && !b.isEmpty() ? b.min.distanceTo(b.max) : 10;
    if (camera.far < dist + diag * 2) {
      camera.far = dist + diag * 2;
      camera.updateProjectionMatrix();
    }
    if (controls.minDistance > dist) controls.minDistance = dist * 0.5;
    if (controls.maxDistance > 0 && Number.isFinite(controls.maxDistance) && controls.maxDistance < dist * 1.05) controls.maxDistance = dist * 1.05;
  }

  writePose(p: CameraPose, reach = false): void {
    const app = this.app;
    const { camera, controls } = app.renderer;
    if (p.ortho !== undefined && p.ortho !== isPseudoOrtho()) setPseudoOrtho(app, p.ortho);
    if (p.fovDeg !== undefined && !isPseudoOrtho() && Math.abs(camera.fov - p.fovDeg) > 1e-4) {
      camera.fov = p.fovDeg;
      camera.updateProjectionMatrix();
    }
    if (reach) this.ensureReach(Math.hypot(p.position[0] - p.target[0], p.position[1] - p.target[1], p.position[2] - p.target[2]));
    if (p.up) camera.up.set(p.up[0], p.up[1], p.up[2]);
    camera.position.set(p.position[0], p.position[1], p.position[2]);
    controls.target.set(p.target[0], p.target[1], p.target[2]);
    controls.update();
    app.renderer.markDirty();
  }

  /** True while a camera path covers the time of a view cue (its camera is then not used). */
  private cameraBusy(at: number, dur: number): boolean {
    const mid = at + dur / 2;
    return this.pathSpans.some(([a, b]) => mid >= a - 1e-9 && mid <= b + 1e-9);
  }

  private poseBlend(a: CameraPose, b: CameraPose, p: number): CameraPose {
    const L = (x: V3, y: V3): V3 => [x[0] + (y[0] - x[0]) * p, x[1] + (y[1] - x[1]) * p, x[2] + (y[2] - x[2]) * p];
    const out: CameraPose = { position: L(a.position, b.position), target: L(a.target, b.target) };
    const ua = a.up ?? [0, 1, 0];
    const ub = b.up ?? ua;
    const u = L(ua, ub);
    const len = Math.hypot(...u) || 1;
    out.up = [u[0] / len, u[1] / len, u[2] / len];
    if (a.fovDeg !== undefined && b.fovDeg !== undefined) out.fovDeg = a.fovDeg + (b.fovDeg - a.fovDeg) * p;
    else if (b.fovDeg !== undefined) out.fovDeg = b.fovDeg;
    const nearEnd = p >= 0.5 ? b : a;
    if (nearEnd.ortho !== undefined) out.ortho = nearEnd.ortho;
    return out;
  }

  private cameraRunner(cue: Extract<Cue, { kind: 'camera' }>, index: number): CueRunner | null {
    const from = this.currentPose();
    const to = cue.to;
    const { camera, controls } = this.app.renderer;
    let target: CameraPose | null = null;
    let orbit: { centre: V3; off: Vector3; rad: number; hasAbout: boolean } | null = null;
    let sweep: AnglesSweep | null = null;
    if ('pose' in to) target = to.pose;
    else if ('frame' in to) {
      const box = this.boxOf(this.resolveRef(to.frame, `${index}:frame`));
      if (!box || box.isEmpty()) return null;
      const opts: { margin?: number; minDistance?: number } = {};
      if (to.margin !== undefined) opts.margin = to.margin;
      if (to.minDistance !== undefined) opts.minDistance = to.minDistance;
      const v = computeFlyView(box, { position: camera.position, target: controls.target, fovDeg: camera.fov, aspect: camera.aspect, minDistance: controls.minDistance, maxDistance: controls.maxDistance }, opts);
      target = { position: toV3(v.position), target: toV3(v.target), up: from.up };
    } else if ('angles' in to) {
      sweep = this.anglesSweep(from, to.angles);
      if (!sweep) return null;
    } else if ('view' in to) {
      const v = win().__xrayViews?.get(to.view);
      if (!v) {
        this.warnOnce(`view ${to.view}`, `Score: no saved view named "${to.view}".`);
        return null;
      }
      target = { position: v.camera.position, target: v.camera.target, up: v.camera.up, fovDeg: v.camera.fov, ortho: v.camera.ortho };
    } else if ('orbitDeg' in to) {
      let centre: V3 = from.target;
      let hasAbout = false;
      if (to.about) {
        const box = this.boxOf(this.resolveRef(to.about, `${index}:about`));
        if (box && !box.isEmpty()) {
          centre = toV3(box.getCenter(new Vector3()));
          hasAbout = true;
        }
      }
      orbit = { centre, off: new Vector3(from.position[0] - centre[0], from.position[1] - centre[1], from.position[2] - centre[2]), rad: (to.orbitDeg * Math.PI) / 180, hasAbout };
    }
    if (target) this.ensureReach(Math.hypot(target.position[0] - target.target[0], target.position[1] - target.target[1], target.position[2] - target.target[2]));
    const up = new Vector3(0, 1, 0);
    return {
      update: (raw) => {
        const p = easeValue(cue.ease, raw);
        if (target) this.writePose(this.poseBlend(from, target, p));
        else if (sweep) this.writePose(sweep(p));
        else if (orbit) {
          const o = orbit.off.clone().applyAxisAngle(up, orbit.rad * p);
          const tgt: V3 = orbit.hasAbout ? [from.target[0] + (orbit.centre[0] - from.target[0]) * Math.min(1, p * 3), from.target[1] + (orbit.centre[1] - from.target[1]) * Math.min(1, p * 3), from.target[2] + (orbit.centre[2] - from.target[2]) * Math.min(1, p * 3)] : from.target;
          const base = orbit.hasAbout ? orbit.centre : orbit.centre;
          this.writePose({ position: [base[0] + o.x, base[1] + o.y, base[2] + o.z], target: tgt, up: from.up, ...(from.fovDeg !== undefined ? { fovDeg: from.fovDeg } : {}) });
        }
      },
    };
  }

  /**
   * The move of a `camera azimuth ... elevation ...` cue: from the angles the camera has now to the ones asked, azimuth and roll the short way round,
   * so the camera swings about its target instead of cutting through the model. Null when a fit has nothing to fit.
   */
  private anglesSweep(from: CameraPose, a: CameraAngles): AnglesSweep | null {
    const { camera } = this.app.renderer;
    const fov0 = from.fovDeg ?? camera.fov;
    const start: ShotPose = { position: from.position, target: from.target, up: from.up ?? [0, 1, 0], fov: fov0, ortho: false };
    const a0 = toAngles(start);
    let end: ShotPose;
    if (a.named) {
      const dir = namedAngles(a.named);
      if (!dir) return null;
      if (a.fit) {
        const box = this.boxOf(a.fit === 'selection' ? [...this.app.controller.selection] : this.model.elements.map((_, i) => i));
        if (!box || box.isEmpty()) {
          this.warnOnce(`fit ${a.fit}`, `Score: nothing to fit (${a.fit === 'selection' ? 'nothing is selected' : 'the model is empty'}).`);
          return null;
        }
        end = frameBox({ min: [box.min.x, box.min.y, box.min.z], max: [box.max.x, box.max.y, box.max.z] }, a.fov ?? fov0, camera.aspect || 16 / 9, { azimuth: dir.azimuth, elevation: dir.elevation, roll: a.roll ?? 0 });
      } else end = fromAngles(start.target, { azimuth: dir.azimuth, elevation: dir.elevation, roll: a.roll ?? 0, distance: a.distance ?? a0.distance }, a.fov ?? fov0);
    } else end = withAngles({ ...start, fov: a.fov ?? fov0 }, { ...(a.azimuth !== undefined ? { azimuth: a.azimuth } : {}), ...(a.elevation !== undefined ? { elevation: a.elevation } : {}), ...(a.roll !== undefined ? { roll: a.roll } : {}), ...(a.distance !== undefined ? { distance: a.distance } : {}) });
    const a1 = toAngles(end);
    this.ensureReach(Math.max(a0.distance, a1.distance));
    const wrap = (x: number): number => wrapDegrees(x);
    return (p) => {
      if (p >= 1) return { position: end.position, target: end.target, up: end.up, fovDeg: end.fov };
      const mix = (x: number, y: number): number => x + (y - x) * p;
      const tg: V3 = [mix(start.target[0], end.target[0]), mix(start.target[1], end.target[1]), mix(start.target[2], end.target[2])];
      const cam = fromAngles(tg, { azimuth: a0.azimuth + wrap(a1.azimuth - a0.azimuth) * p, elevation: mix(a0.elevation, a1.elevation), roll: a0.roll + wrap(a1.roll - a0.roll) * p, distance: mix(a0.distance, a1.distance) }, mix(fov0, end.fov));
      return { position: cam.position, target: cam.target, up: cam.up, fovDeg: cam.fov };
    };
  }

  private pathRunner(cue: Extract<Cue, { kind: 'cameraPath' }>): CueRunner | null {
    if (cue.poses.length === 0) return null;
    const sampler = new CameraPathSampler(cue.poses, cue.times, { ease: cue.ease ?? 'inOut', ...(cue.easeAt ? { easeAt: cue.easeAt } : {}) });
    let maxDist = 0;
    for (const p of cue.poses) maxDist = Math.max(maxDist, Math.hypot(p.position[0] - p.target[0], p.position[1] - p.target[1], p.position[2] - p.target[2]));
    this.ensureReach(maxDist);
    return {
      update: (raw) => {
        const t = cue.at + raw * cue.dur;
        this.writePose(sampler.sample(t));
      },
    };
  }

  // ---------------------------------------------------------------- settings

  private currentParams(): Record<string, unknown> {
    const cur = currentViewParams(this.papp);
    const cin = getCinematic();
    if (cin) cur['post'] = { ao: cin.post.settings.ao, vignette: cin.post.settings.vignette };
    return cur;
  }

  private queue(keys: Keys, value: unknown, force: boolean): void {
    this.pending.set(keys.join('\u0000'), { keys, value });
    if (force) this.forceParams = true;
  }

  private flushParams(now: number): void {
    if (this.pending.size === 0) {
      this.forceParams = false;
      return;
    }
    if (!this.forceParams && now - this.lastParamApply < PARAM_APPLY_MS) return;
    this.lastParamApply = Number.isFinite(now) ? now : -Infinity;
    const items = [...this.pending.values()];
    this.pending.clear();
    const force = this.forceParams;
    this.forceParams = false;
    const post = items.filter((i) => i.keys[0] === 'post');
    const rest = items.filter((i) => i.keys[0] !== 'post');
    const cin = getCinematic();
    if (post.length && cin) {
      for (const i of post) {
        const k = i.keys[1];
        if ((k === 'ao' || k === 'vignette') && typeof i.value === 'boolean') cin.post.settings[k] = i.value;
      }
      cin.post.sync();
    }
    if (rest.length) {
      const bad = applyParams(this.papp, { schema: PARAMS_SCHEMA, ...nest(rest) }, { reclassify: false, skipCamera: true });
      if (bad.length && force) this.warnOnce(`bad ${bad.join(',')}`, `Score: could not apply ${bad.slice(0, 3).join(', ')}.`);
      if (rest.some((i) => i.keys[0] === 'cinematic')) cin?.refreshFromConfig();
      if (force && rest.some((i) => ['classification', 'sightlines', 'farMode', 'tiers', 'tiersMode', 'xray'].includes(i.keys[0]!))) this.app.reclassify();
    }
    this.app.renderer.markDirty();
  }

  private paramRunner(cue: Extract<Cue, { kind: 'param' }>): CueRunner {
    const keys = pathKeys(cue.path);
    const from = getAt(this.currentParams(), keys);
    const sw = switchPoint(cue.switchAt, 'end');
    return {
      update: (raw) => {
        const p = easeValue(cue.ease, raw);
        let v: unknown;
        if (typeof from === 'number' && typeof cue.to === 'number') v = raw >= 1 ? cue.to : from + (cue.to - from) * p;
        else v = raw >= sw ? cue.to : from;
        if (v !== undefined) this.queue(keys, v, raw >= 1);
      },
    };
  }

  private presetRunner(cue: Extract<Cue, { kind: 'preset' }>): CueRunner {
    const sw = switchPoint(cue.switchAt, 'end');
    let done = false;
    return {
      update: (raw) => {
        if (done || raw < sw) return;
        done = true;
        this.flushParams(Infinity);
        const pr = win().__xrayPresets;
        const tb = win().__xrayTopBar;
        try {
          if (pr?.get?.(cue.id)) pr.apply(cue.id);
          else if (tb?.modes?.().some((m) => m.id === cue.id) && tb.apply) tb.apply(cue.id);
          else this.warnOnce(`preset ${cue.id}`, `Score: no preset or mode "${cue.id}".`);
        } catch (e) {
          this.warnOnce(`preset ${cue.id}`, `Score: preset "${cue.id}" failed: ${e instanceof Error ? e.message : String(e)}`);
        }
        this.app.renderer.markDirty();
      },
    };
  }

  private viewRunner(cue: Extract<Cue, { kind: 'view' }>): CueRunner {
    const state: ViewState = cue.state;
    const diff = diffParams(this.currentParams(), state.params ?? {});
    const sw = switchPoint(cue.switchAt, 'end');
    const from = this.currentPose();
    const useCam = !this.cameraBusy(cue.at, cue.dur) && !!state.camera;
    let switched = false;
    return {
      update: (raw) => {
        const p = easeValue(cue.ease, raw);
        if (diff.nums.length) {
          const doc = blendNumbers(diff.nums, p);
          for (const n of diff.nums) this.queue(n.keys, getAt(doc, n.keys), raw >= 1);
        }
        if (useCam) this.writePose(this.poseBlend(from, state.camera, p));
        if (!switched && raw >= sw) {
          switched = true;
          for (const d of diff.discrete) this.queue(d.keys, d.value, true);
          this.flushParams(Infinity);
          if (state.presetId) {
            try {
              win().__xrayPresets?.markActive?.(state.presetId);
            } catch {
              /* ignore */
            }
          }
          if (state.hidden || state.isolate) this.setHiddenFromState(state);
          if (state.selection) this.selectIds(this.idsOfGlobal(state.selection));
          const cin = getCinematic();
          if (cin && typeof state.explode === 'boolean') {
            if (state.explode && !cin.exploded) cin.explode();
            else if (!state.explode && cin.exploded) cin.collapse();
          }
        }
      },
    };
  }

  private idsOfGlobal(g: readonly string[]): ElementId[] {
    const out: ElementId[] = [];
    for (const x of g) {
      const id = this.model.byGlobalId.get(x);
      if (id !== undefined) out.push(id);
    }
    return out;
  }

  private setHiddenFromState(state: ViewState): void {
    const hide = new Set<ElementId>();
    if (state.isolate) {
      const keep = new Set(this.idsOfGlobal(state.isolate));
      for (let i = 0; i < this.model.elements.length; i++) if (!keep.has(i)) hide.add(i);
    } else for (const id of this.idsOfGlobal(state.hidden ?? [])) hide.add(id);
    this.setHidden(hide);
  }

  // ---------------------------------------------------------------- visibility and selection

  private setHidden(set: ReadonlySet<ElementId>): void {
    const ov = this.app.settings.overrides;
    ov.userHides.clear();
    for (const id of set) {
      ov.userHides.add(id);
      ov.userPins.delete(id);
    }
    this.app.controller.refreshOverrides();
    this.sightlinesDirty = true;
  }

  private flushSightlines(): void {
    this.sightlinesDirty = false;
    this.app.runSightlinesNow();
  }

  private selectIds(ids: ElementId[]): void {
    const cin = getCinematic();
    const run = (): void => {
      if (ids.length) this.app.selectIds(ids);
      else this.app.clearSelection();
    };
    if (cin) cin.quietly(run);
    else run();
  }

  private endGroup(g: FadeGroup): void {
    if (g.done) return;
    g.done = true;
    this.groups.delete(g);
    if (g.commit) this.setHidden(g.commit);
  }

  private visibilityRunner(cue: Extract<Cue, { kind: 'visibility' }>, index: number): CueRunner {
    const model = this.model;
    const H = new Set(this.app.settings.overrides.userHides);
    let F = new Set(H);
    if (cue.showAll) F.clear();
    if (cue.isolate) {
      const keep = new Set(this.resolveRef(cue.isolate, `${index}:isolate`));
      F = new Set();
      for (let i = 0; i < model.elements.length; i++) if (!keep.has(i)) F.add(i);
    }
    if (cue.show) for (const id of this.resolveRef(cue.show, `${index}:show`)) F.delete(id);
    if (cue.hide) for (const id of this.resolveRef(cue.hide, `${index}:hide`)) F.add(id);
    const sw = switchPoint(cue.switchAt, 'end');
    // No duration: switch at once, or fade over the score's `fadeDefault` when it has one.
    const fadeS = cue.dur <= 0 && this.fadeDefault !== null && this.fadeDefault > 0 ? this.fadeDefault : 0;
    if (cue.dur <= 0 && fadeS <= 0) {
      let done = false;
      return {
        update: (raw) => {
          if (done || raw < sw) return;
          done = true;
          this.setHidden(F);
        },
      };
    }
    const toShow: ElementId[] = [];
    const toHide: ElementId[] = [];
    for (const id of H) if (!F.has(id)) toShow.push(id);
    for (const id of F) if (!H.has(id)) toHide.push(id);
    const alpha = this.app.renderer.state.alpha;
    let gIn: FadeGroup | null = null;
    let gOut: FadeGroup | null = null;
    // Elements that fade out stay shown (at their alpha) until the fade ends; the ones that fade in are shown now, from alpha 0.
    if (toHide.length) {
      const base = new Float32Array(toHide.length);
      toHide.forEach((id, i) => (base[i] = alpha[id]! > 0 ? alpha[id]! : 0));
      gOut = { ids: toHide, mode: 'out', f: 0, base, commit: F, done: false };
      this.groups.add(gOut);
    }
    if (toShow.length) {
      const visible = new Set(H);
      for (const id of toShow) visible.delete(id);
      // Hidden now minus the ones that appear: those that stay hidden stay in the set; the ones that fade out are not hidden yet.
      this.setHidden(visible);
      this.app.controller.tick();
      const base = new Float32Array(toShow.length);
      toShow.forEach((id, i) => (base[i] = alpha[id]! > 0 ? alpha[id]! : 1));
      gIn = { ids: toShow, mode: 'in', f: 0, base, commit: gOut ? null : F, done: false };
      this.groups.add(gIn);
    }
    if (!gOut && gIn) gIn.commit = F;
    else if (gOut && !gIn) gOut.commit = F;
    else if (gOut && gIn) {
      gOut.commit = F;
      gIn.commit = null;
    }
    if (fadeS > 0) {
      for (const g of [gIn, gOut]) if (g) g.timed = { at: cue.at, dur: fadeS, ease: cue.ease };
      return { update: () => undefined };
    }
    return {
      update: (raw) => {
        const f = easeValue(cue.ease, raw);
        if (gIn) gIn.f = f;
        if (gOut) gOut.f = f;
        if (raw >= 1) {
          if (gIn) this.endGroup(gIn);
          if (gOut) this.endGroup(gOut);
        }
      },
    };
  }

  private selectRunner(cue: Extract<Cue, { kind: 'select' }>, index: number): CueRunner {
    const sw = switchPoint(cue.switchAt, 'start');
    let done = false;
    return {
      update: (raw) => {
        if (done || raw < sw) return;
        done = true;
        this.selectIds(cue.elements ? this.resolveRef(cue.elements, `${index}:elements`) : []);
      },
    };
  }

  /** Captions, labels and the hover card are drawn by the HUD layer from the score; the runner only lets the player report the cue. */
  private hudRunner(): CueRunner {
    return { update: () => undefined };
  }

  // ---------------------------------------------------------------- 4D

  private readonly env4d = { resolve: (ref: ElementRef, key: string): ElementId[] => this.resolveRef(ref, key) };

  /** Model element id per plan element (matched by GlobalId once per play), -1 where the model has none. */
  private idsOfPlan(plan: FourDPlan): Int32Array {
    let ids = this.planIds.get(plan);
    if (!ids) {
      const by = this.model.byGlobalId;
      ids = new Int32Array(plan.elements.length);
      plan.elements.forEach((e, i) => (ids![i] = by.get(e.globalId) ?? -1));
      this.planIds.set(plan, ids);
    }
    return ids;
  }

  private scheduleRunner(cue: Extract<Cue, { kind: 'schedule4d' }>): CueRunner | null {
    const plan = resolvePlan(cue.plan);
    if (!plan) {
      this.warnOnce('plan', `Score: no 4D plan named "${'name' in cue.plan ? cue.plan.name : ''}".`);
      return null;
    }
    // a `fadeDefault` cue at or before the start of this cue counts, whatever its place in the score's order
    let early: number | null = this.fadeDefault;
    let earlyAt = -Infinity;
    for (const c of this.scoreCues) if (c.kind === 'fadeDefault' && c.at <= cue.at + 1e-9 && c.at >= earlyAt) { early = Number.isFinite(c.seconds) ? Math.max(0, c.seconds) : 0; earlyAt = c.at; }
    const fadeIn = cue.fadeIn ?? early ?? plan.style.fadeIn;
    const runner = new Schedule4dRunner({ plan, ids: this.idsOfPlan(plan), sink: this.sink, cueDur: cue.dur, ...(fadeIn !== undefined ? { fadeIn } : {}), ...(plan.temporaryWorks ? (() => { const t = getTempWorksLayer(this.app).bind(plan); return t ? { tempWorks: t } : {}; })() : {}) });
    this.schedule = runner;
    setLiveSchedule(runner);
    return runner;
  }

  /** Show or hide the issue pins and the drawings from this moment of the score. */
  private overlaysRunner(cue: Extract<Cue, { kind: 'overlays' }>): CueRunner {
    let done = false;
    return {
      update: () => {
        if (done) return;
        done = true;
        this.overlays.cue(cue);
      },
    };
  }

  // ---------------------------------------------------------------- issue rounds (src/issues/walkSim.ts)

  /** The inspector walks on the plan (straight, or by a stair when the level changes); the 3D camera chases behind and above, eased, and the plan is cut at the level walked. */
  private issueWalkRunner(cue: Extract<Cue, { kind: 'issueWalk' }>): CueRunner {
    let floor0: number | null = null;
    let logged = false;
    const path: Array<[number, number]> = [cue.from, ...(cue.via ? [cue.via] : []), cue.to];
    return {
      update: (p) => {
        const sim = walkSim;
        if (!sim.active) return;
        if (!logged) {
          logged = true;
          sim.visited.add(cue.guid);
          const clock = cue.clock ?? sim.clock;
          if (cue.levelFrom !== undefined && cue.level !== undefined && cue.levelFrom !== cue.level) sim.log(`level change: ${cue.levelFrom || 'no level'} -> ${cue.level || 'no level'}${cue.via ? ' by the stair' : ''}`, clock);
          const m = cue.metres ?? 0;
          const real = cue.real ?? 0;
          sim.log(`walk to ${cue.tag ?? cue.guid}: ${m.toFixed(1)} m, ${Math.round(real)} s at ${real > 0 ? (m / real).toFixed(1) : WALK_SPEED} m/s`, clock);
        }
        // the plan is cut at the level the walker is on: at once, or half way along a walk by the stair
        const changing = cue.levelFrom !== undefined && cue.levelFrom !== cue.level;
        if (cue.level && (sim.level !== cue.level || sim.level3d !== cue.level) && (!changing || p >= 0.5)) {
          const cut = sim.host?.level(cue.level, cue.cut3d ?? 'auto');
          const clk = (cue.clock ?? sim.clock) + p * (cue.real ?? 0);
          if (cut?.plan && sim.level !== cue.level) { sim.level = cue.level; sim.log(`plan cut: ${cue.level} (floor to +1.5 m)`, clk); }
          if (cut && cut.top !== null && sim.level3d !== cue.level) { sim.level3d = cue.level; sim.log(`3d cut: ${cue.level} (top at ${cut.top.toFixed(2)} m)`, clk); }
        }
        if (cue.real !== undefined && cue.clock !== undefined) sim.clock = cue.clock + p * cue.real;
        const host = sim.host;
        const to = host?.floorY(cue.guid) ?? 0;
        floor0 ??= sim.walker?.floor ?? to;
        const at = polylineAt(path, p, sim.walker?.headingDeg ?? 0);
        const floor = floor0 + (to - floor0) * p;
        sim.moveWalker(at.x, at.y, at.headingDeg, floor);
        if (!host || !sim.walker) return;
        const f = host.followPose(sim.walker, cue.guid, p);
        if (f) host.moveCamera(f, true);
      },
      end: () => {
        if (walkSim.active) walkSim.log(`arrived at ${cue.tag ?? cue.guid}`, (cue.clock ?? walkSim.clock) + (cue.real ?? 0));
      },
    };
  }

  /** The camera flies to the issue's viewpoint (or a frame of its pin) over the cue. */
  private issueFlyRunner(cue: Extract<Cue, { kind: 'issueFly' }>): CueRunner {
    let a: Pose | null = null;
    let b: Pose | null = null;
    return {
      update: (p) => {
        const host = walkSim.host;
        if (!host || !walkSim.active) return;
        a ??= host.cameraPose();
        b ??= host.flyPose(cue.guid);
        if (!a || !b) return;
        const e = p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2;
        const mix = (u: [number, number, number], v: [number, number, number]): [number, number, number] => [u[0] + (v[0] - u[0]) * e, u[1] + (v[1] - u[1]) * e, u[2] + (v[2] - u[2]) * e];
        host.moveCamera({ position: mix(a.position, b.position), target: mix(a.target, b.target) });
      },
    };
  }

  /** Ring and pulse of the pin in the plan and in 3D while the cue lasts. */
  private issueExamineRunner(cue: Extract<Cue, { kind: 'issueExamine' }>): CueRunner {
    let logged = false;
    let a: Pose | null = null;
    let b: Pose | null = null;
    return {
      update: (p) => {
        if (!walkSim.active) return;
        // the camera frames the issue (its viewpoint, else its element and pin) over the first part of the look, and holds; the chase resumes with the next walk
        const host = walkSim.host;
        if (host) {
          a ??= host.cameraPose();
          b ??= host.flyPose(cue.guid);
          if (a && b) {
            const q = cue.dur > 0 ? Math.min(1, (p * cue.dur) / Math.min(1.2, cue.dur * 0.4)) : 1;
            const e = q < 0.5 ? 4 * q * q * q : 1 - Math.pow(-2 * q + 2, 3) / 2;
            const mix = (u: [number, number, number], v: [number, number, number]): [number, number, number] => [u[0] + (v[0] - u[0]) * e, u[1] + (v[1] - u[1]) * e, u[2] + (v[2] - u[2]) * e];
            host.moveCamera({ position: mix(a.position, b.position), target: mix(a.target, b.target) });
          }
        }
        if (!logged) {
          logged = true;
          walkSim.visited.add(cue.guid);
          walkSim.log(`examine ${cue.tag ?? cue.guid} for ${Math.round(cue.real ?? cue.dur)} s`, cue.clock ?? walkSim.clock);
        }
        if (cue.real !== undefined && cue.clock !== undefined) walkSim.clock = cue.clock + p * cue.real;
        walkSim.setExamine(cue.guid);
      },
      end: () => { if (walkSim.examining === cue.guid) walkSim.setExamine(null); },
    };
  }

  /** The simulated status of an issue, from the cue's moment on. */
  private issueStatusRunner(cue: Extract<Cue, { kind: 'issueStatus' }>): CueRunner {
    let done = false;
    return {
      update: () => {
        if (done) return;
        done = true;
        if (!walkSim.active) return;
        const before = walkSim.statuses.statusOf(cue.guid) ?? '';
        walkSim.setStatus(cue.guid, cue.status);
        if (before !== cue.status) walkSim.log(`status ${cue.tag ?? cue.guid}: ${before || 'none'} -> ${cue.status} (${walkSim.statuses.text.toLowerCase()})`, cue.clock ?? walkSim.clock);
      },
    };
  }

  /** `log "text"`: one line in the console, once. */
  private logRunner(cue: Extract<Cue, { kind: 'log' }>): CueRunner {
    let done = false;
    return {
      update: () => {
        if (done) return;
        done = true;
        const line = `[script] ${clockText(cue.clock ?? walkSim.clock)} ${cue.text}`;
        if (walkSim.active && walkSim.lines.length < 5000) walkSim.lines.push(line);
        console.info(line);
      },
    };
  }

  /** Run an operator of the registry once, when the cue starts (scrubbing back does not run it again). */
  private opChain: Promise<void> = Promise.resolve();
  /** Resolves when the operators of the `run` and `export` cues that started so far have finished (`xray live` waits for it). */
  async idle(): Promise<void> {
    let c: Promise<void>;
    do {
      c = this.opChain;
      await c;
    } while (c !== this.opChain);
  }
  private opRunner(cue: Extract<Cue, { kind: 'op' }>): CueRunner {
    let done = false;
    return {
      update: () => {
        if (done) return;
        done = true;
        // One after the other, in the order of the script: statements that stand together (`run a`, `run b`) must not race
        this.opChain = this.opChain.then(() => import('../ops/scriptRun').then((m) => m.runScriptOp(this.app, cue.op, cue.params, cue.export === true))).then(() => undefined, () => undefined);
      },
    };
  }

  /** The default fade of what appears or disappears from here on (visibility cues without a duration, schedule activities). */
  private fadeDefaultRunner(cue: Extract<Cue, { kind: 'fadeDefault' }>): CueRunner {
    let done = false;
    return {
      update: () => {
        if (done) return;
        done = true;
        const s = Number.isFinite(cue.seconds) ? Math.max(0, cue.seconds) : 0;
        this.fadeDefault = s;
        this.schedule?.setFadeSeconds(s);
      },
    };
  }

  /** What the cue runners of script extensions may use of the viewer (src/anim/script/ext/host.ts registerCueRunner). */
  private cueEnv(): CueRunnerEnv {
    return { resolve: (ref, key) => this.resolveRef(ref, key), app: this.app, sink: this.sink, warnOnce: (key, message) => this.warnOnce(key, message) };
  }

  // ---------------------------------------------------------------- cue dispatch

  start(cue: Cue, index: number): CueRunner | null {
    switch (cue.kind) {
      case 'cameraPath':
        return this.pathRunner(cue);
      case 'camera':
        return this.cameraRunner(cue, index);
      case 'param':
        return this.paramRunner(cue);
      case 'preset':
        return this.presetRunner(cue);
      case 'view':
        return this.viewRunner(cue);
      case 'visibility':
        return this.visibilityRunner(cue, index);
      case 'select':
        return this.selectRunner(cue, index);
      case 'caption':
      case 'label':
      case 'hover':
        return this.hudRunner();
      case 'schedule4d':
        return this.scheduleRunner(cue);
      case 'tint':
        return tintRunner(cue, index, this.env4d, this.sink);
      case 'explode':
        return explodeRunner(cue, this.explode4d);
      case 'collapse':
        return collapseRunner(cue, this.explode4d);
      case 'focus':
        this.sink.holdFocus = cue.elements !== null && !('schedule' in cue.elements);
        return focusRunner(cue, index, this.env4d, this.focus4d);
      case 'sectionBox':
        return sectionRunner(cue, index, this.env4d, this.section4d);
      case 'overlays':
        return this.overlaysRunner(cue);
      case 'fadeDefault':
        return this.fadeDefaultRunner(cue);
      case 'op':
        return this.opRunner(cue);
      case 'issueWalk':
        return this.issueWalkRunner(cue);
      case 'issueFly':
        return this.issueFlyRunner(cue);
      case 'issueExamine':
        return this.issueExamineRunner(cue);
      case 'issueStatus':
        return this.issueStatusRunner(cue);
      case 'log':
        return this.logRunner(cue);
      default: {
        // cue kinds of the script extensions (look, legend, zone, subtitle, ...): a runner factory registered by the extension's host file
        const f = cueRunnerFor(cue.kind);
        if (f) return f(cue as never, index, this.cueEnv());
        return null; // cue kinds from a newer score format
      }
    }
  }
}
