// X-ray viewer: wires the loader, renderer, XrayController, lil-gui panel and the status bar (src/ui/statusBar.ts).
//   /?model=building|fzk-haus|plumbing|process-plant|synth5k|debris-demo|linear-bridge|procedural
// The sample models and their labels: src/samples.ts. The panel lists them in the "Sample Projects" folder.

import { bindOp } from './ops/actionBridge';
import { chromeInsets } from './ui/overlay';
import { createServices } from './ops/services';
import type { ServiceRegistry } from './ops/types';
import GUI from 'lil-gui';
import { loadModel, parseModel } from './model/loader';
import type { LoadedModel } from './model/loader';
import { USER_MODELS, setUserModel } from './model/userModels';
import { importIfc } from './model/ifcImport';
import { SAMPLE_PROJECTS, UNAVAILABLE_HINT, bootTarget, bundleContents, inflateEmbedded, menuOptions, sampleAvailable, sampleMenu, workflowOf } from './samples';
import { buildProceduralGlb, proceduralSidecar } from './model/procedural';
import { BvhGeometryProvider } from './render/geometry';
import { XrayRenderer } from './render/renderer';
import { XrayController, defaultSettings } from './controller';
import type { ControllerSettings, ControllerStats, ElementInfo } from './controller';
import type { Classification, ElementId } from './types';
import { PLUGINS } from './plugins';
import { migrateStored } from './settings/stored';
import { registerAction } from './input/actions';
import { getKeymap } from './input/keymap';
import { clickAction, escapeStep, isAddMode, selectHowFor, setAddMode, toggleGroup } from './input/addMode';
import { combineSelection } from './input/pointerMode';
import type { SelectHow } from './input/pointerMode';
import { bootConfig } from './tools/registry';
import { StatusBar } from './ui/statusBar';

/**
 * Extension point. A plugin owns its own module and DOM; it must not edit app.ts.
 * Hooks fire in registration order. All are optional.
 */
export interface AppPlugin {
  name: string;
  /** Once, after the GUI exists and before the first model loads. Add GUI folders and DOM here. */
  install?(app: ViewerApp): void;
  /** After every model install (controller, geometry and renderer state are fresh). */
  onModel?(app: ViewerApp): void;
  /** After the selection, classification or settings changed (Algorithm 1 has run). */
  onStatic?(app: ViewerApp): void;
  /**
   * First hook of every frame, before the controller tick and every onFrame. dt in ms. Runs also inside a WebXR session, where
   * the plugin moves the XR rig and brings the camera up to date for the hooks that follow (plugins/xr.ts).
   */
  beforeFrame?(app: ViewerApp, now: number, dt: number): void;
  /** Before the frame renders. dt in ms. Return true to force a render state upload. */
  onFrame?(app: ViewerApp, now: number, dt: number): boolean | void;
  /** After the frame rendered. */
  afterFrame?(app: ViewerApp, now: number): void;
}

export const MODEL_NAMES = ['building', 'fzk-haus', 'plumbing', 'process-plant', 'synth5k', 'debris-demo', 'linear-bridge', 'procedural'] as const;


/** The names that can be loaded here: the samples the page can reach (a single file: the ones it carries), then the opened models. */
export function availableModelNames(): string[] {
  return sampleMenu(bundleContents(), [...USER_MODELS.keys()]).filter((e) => e.available && !workflowOf(e.value)).map((e) => e.value);
}

/** The label of a model name in the Sample Projects menu (the name itself when it is not a sample). */
function sampleLabel(name: string): string {
  return SAMPLE_PROJECTS.find((s) => s.name === name)?.label ?? workflowOf(name)?.label ?? name;
}

function base64ToArrayBuffer(b64: string): ArrayBuffer {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out.buffer;
}
export type ModelName = (typeof MODEL_NAMES)[number];

/** Minimum spacing of Algorithm 2 runs while the camera moves. */
export const SIGHTLINE_INTERVAL_MS = 50;
const FRAME_WINDOW = 60;

declare global {
  interface Window {
    __xray?: {
      app: ViewerApp;
      renderer: XrayRenderer;
      readonly classification: Classification;
      readonly stats: ControllerStats;
    };
    __xrayReady?: boolean;
    __xrayError?: string;
    /** Single-file bundles register models here: name -> { glb: base64 string, json: sidecar object }. */
    /** glb and json as plain base64 / an object (xray-pack), or glbGz and jsonGz as gzip + base64 (the single-file build). */
    __xrayEmbeddedModels?: Record<string, { glb?: string; json?: unknown; glbGz?: string; jsonGz?: string }>;
  }
}

export class ViewerApp {
  readonly canvas: HTMLCanvasElement;
  readonly renderer: XrayRenderer;
  readonly settings: ControllerSettings = defaultSettings();
  controller!: XrayController;
  loaded: LoadedModel | null = null;
  geometry: BvhGeometryProvider | null = null;
  modelName: string = 'building';
  hoverId: ElementId | null = null;

  /** Frame timing log, for the benchmark. */
  readonly frameLog = { intervals: [] as number[], cpu: [] as number[] };

  // Display parameters that live in the renderer rather than the controller.
  readonly display = { edgeAlpha: 0.8, ghostDesaturate: 0.8, inFront: true, debugBuckets: false };

  private gui: GUI | null = null;
  /** The thin status bar along the bottom of #stage (id xray-overlay); it also shows showMessage() as a red segment. */
  readonly status: StatusBar;
  private readonly floorParams = {
    pinFloor: this.settings.overrides.userPinFloor,
  };
  private loadToken = 0;
  private slTimer: ReturnType<typeof setTimeout> | null = null;
  private slLast = 0;
  private lastFrameTime = 0;
  private lastOverlay = 0;
  private recent: number[] = [];
  private recentCpu: number[] = [];
  private unsubscribeCamera: (() => void) | null = null;
  readonly plugins: AppPlugin[] = [];
  /** Typed seams between features (ops/services.ts); the `window.__xray*` globals of the services are aliases set here. */
  readonly services: ServiceRegistry = createServices(typeof window !== 'undefined' ? (window as unknown as Record<string, unknown>) : undefined);

  /** Register a plugin. Call before start(); plugins registered later get install() immediately. */
  use(plugin: AppPlugin): this {
    this.plugins.push(plugin);
    if (this.gui) plugin.install?.(this);
    return this;
  }

  /** The lil-gui root, for plugins that add folders. Null before start(). */
  get panel(): GUI | null {
    return this.gui;
  }

  /** The current selection as an array (plugins read; use selectIds to write). */
  get selection(): ElementId[] {
    return [...this.controller.selection];
  }

  constructor(canvas: HTMLCanvasElement) {
    this.canvas = canvas;
    this.renderer = new XrayRenderer(canvas);
    // Home and the first view fit the model into the part of the canvas no panel covers (the rails on a phone)
    this.renderer.frameInsets = () => chromeInsets(canvas);
    // The frame loop draws only when the picture can differ (renderer.needsDraw); ?render=always draws every frame as before.
    this.renderer.alwaysRender = new URLSearchParams(location.search).get('render') === 'always';
    // Inside #stage, so the bar follows the sidebar, the dock and the phone layout (index.html). A page without #stage
    // (a test harness) gets it on the body.
    const stage = document.getElementById('stage') ?? canvas.parentElement ?? document.body;
    this.status = new StatusBar(stage);
  }

  /** Show a message as the red segment of the status bar (with a dismiss button); null clears it. */
  showMessage(text: string | null): void {
    this.status.setMessage(text);
  }

  // ---------------------------------------------------------------- loading

  async start(initialModel: string): Promise<void> {
    this.buildGui();
    this.bindInput();
    for (const p of this.plugins) p.install?.(this);
    await this.loadScene(initialModel);
    this.lastFrameTime = performance.now();
    this.renderer.render();
    this.renderer.renderer.getContext().finish();
    window.__xrayReady = true;
    // three's animation loop: window.requestAnimationFrame outside an XR session, the session's own inside one.
    this.renderer.renderer.setAnimationLoop(this.frame);
  }

  /** Load a model by name. Falls back to the procedural model with a visible message on failure. */
  async loadScene(name: string): Promise<void> {
    const token = ++this.loadToken;
    const bundle = bundleContents();
    // A single file does not carry every sample: say so in plain words and show the procedural demo, not a failed fetch.
    if (!USER_MODELS.has(name) && !sampleAvailable(name, bundle)) {
      this.showMessage(`${sampleLabel(name)} ${UNAVAILABLE_HINT}. Showing the procedural demo model.`);
      const demo = await parseModel(buildProceduralGlb(), proceduralSidecar());
      if (token !== this.loadToken) return;
      this.installModel(demo, 'procedural');
      return;
    }
    this.showMessage(`Loading ${name}...`);
    let loaded: LoadedModel;
    let used = name;
    try {
      const embedded = window.__xrayEmbeddedModels?.[name];
      const embeddedIfc = window.__xrayEmbeddedIfc?.[name];
      const user = USER_MODELS.get(name);
      if (user) loaded = user;
      else if (name === 'procedural') loaded = await parseModel(buildProceduralGlb(), proceduralSidecar());
      else if (embedded) {
        const glb = embedded.glbGz !== undefined ? await inflateEmbedded(embedded.glbGz) : base64ToArrayBuffer(embedded.glb ?? '');
        const sidecar = embedded.jsonGz !== undefined ? (JSON.parse(new TextDecoder().decode(await inflateEmbedded(embedded.jsonGz))) as unknown) : embedded.json;
        loaded = await parseModel(glb, sidecar as Parameters<typeof parseModel>[1]);
      }
      else if (embeddedIfc) {
        // a sample embedded as gzip-compressed IFC (single file): inflated here, then read by the built-in IFC reader
        const res = await importIfc([{ name: embeddedIfc.file, data: await inflateEmbedded(embeddedIfc.gz) }], { edges: 'auto' });
        loaded = res.loaded;
      } else loaded = await loadModel(`/models/${name}.glb`, `/models/${name}.json`);
      this.showMessage(null);
    } catch (e) {
      const why = e instanceof Error ? e.message : String(e);
      console.error(e);
      loaded = await parseModel(buildProceduralGlb(), proceduralSidecar());
      used = 'procedural';
      this.showMessage(`Could not load model "${name}" (${why}). Showing the procedural demo model.`);
    }
    if (token !== this.loadToken) return;
    this.installModel(loaded, used);
  }

  /**
   * Install a model the user opened from a file (see plugins/fileLoader.ts). The model is kept in
   * USER_MODELS for the session, added to the model picker, and its settings are stored under `name`.
   */
  openLoaded(loaded: LoadedModel, name: string): void {
    setUserModel(name, loaded);
    this.rebuildModelPicker();
    this.installModel(loaded, name);
  }

  /** The model names the Sample Projects menu lists now: the samples, the bundle's models and the opened files. */
  pickerValues(): string[] {
    return sampleMenu(bundleContents(), [...USER_MODELS.keys()]).map((e) => e.value);
  }

  /**
   * Refresh the Sample Projects menu with the opened models. lil-gui replaces the controller on `options()`, so the change
   * handler is attached again to the new one.
   */
  private rebuildModelPicker(): void {
    const ctrl = this.gui?.controllersRecursive().find((c) => c.property === 'model');
    if (!ctrl) return;
    const next = ctrl.options(menuOptions(sampleMenu(bundleContents(), [...USER_MODELS.keys()])));
    next.onChange((v: string) => this.chooseModel(v));
  }

  /** The Sample Projects menu chose a model. An entry that the page cannot load says why, and the current model stays. */
  private chooseModel(name: string): void {
    const flow = workflowOf(name);
    if (flow && sampleAvailable(name, bundleContents())) {
      // a workflow sample (FZK-Haus 4D): the model, then what the sample does with it (the 4D tab loads its files)
      void this.loadScene(flow.model).then(() => window.__xray4dSchedule?.loadSample());
      return;
    }
    if (USER_MODELS.has(name) || sampleAvailable(name, bundleContents())) {
      void this.loadScene(name);
      return;
    }
    this.showMessage(`${sampleLabel(name)} ${UNAVAILABLE_HINT}.`);
    if (this.guiModel) this.guiModel.model = this.modelName;
    this.gui?.controllersRecursive().forEach((c) => c.updateDisplay());
  }

  private installModel(loaded: LoadedModel, name: string): void {
    // The model being replaced keeps its buffers (a user model can be opened again) but drops its BVHs and pair caches.
    if (this.loaded && this.loaded !== loaded) this.loaded.geometry.releaseCaches();
    this.geometry?.clearCaches();
    this.loaded = loaded;
    this.modelName = name;
    this.renderer.setModel(loaded);
    this.geometry = new BvhGeometryProvider(loaded.geometry);
    // Same settings object across models, so the GUI stays bound.
    this.settings.overrides.userPins.clear();
    this.settings.overrides.userHides.clear();
    this.settings.overrides.layerHides = new Set();
    this.controller = new XrayController(loaded.model, this.geometry, this.renderer.state, this.settings);
    this.renderer.setEdgeAlpha(this.display.edgeAlpha);
    this.renderer.setGhostDesaturate(this.display.ghostDesaturate);
    this.renderer.setInFront(this.display.inFront);
    this.unsubscribeCamera?.();
    this.unsubscribeCamera = this.renderer.onCameraChange(() => this.scheduleSightlines());
    this.hoverId = null;
    this.renderer.resize();
    this.renderer.markDirty();
    // A model opened from a file cannot be reloaded from a URL, so keep the address bar on the last named model.
    if (!USER_MODELS.has(name)) {
      const p = new URL(location.href);
      p.searchParams.set('model', name);
      history.replaceState(null, '', p);
    }
    if (this.guiModel) this.guiModel.model = name;
    this.gui?.controllersRecursive().forEach((c) => c.updateDisplay());
    for (const p of this.plugins) p.onModel?.(this);
  }

  /** Stats record (owned by the current controller; frame timings are written into it). */
  get stats(): ControllerStats {
    return this.controller.stats;
  }

  // ---------------------------------------------------------------- actions

  /** Replace the selection (or add to it) and rerun Algorithms 1, 7 and 2. */
  selectIds(ids: ElementId[], additive = false): void {
    if (additive) this.controller.addToSelection(ids);
    else this.controller.setSelection(ids);
    this.afterStatic();
  }

  /** Pick ids into the selection: replace it, add to it (Shift) or toggle each id (Ctrl or Cmd). An empty replace clears. */
  selectWith(ids: ElementId[], how: SelectHow): void {
    if (how === 'add') this.selectIds(ids, true);
    else if (how === 'toggle') this.selectIds(combineSelection(this.controller.selection, ids, 'toggle'));
    else this.selectIds(ids);
  }

  /** Toggle a group of ids (a tree node, a search hit) in the selection: all selected leaves, otherwise they join. */
  toggleIds(ids: ElementId[]): void {
    this.selectIds(toggleGroup(this.controller.selection, ids));
  }

  clearSelection(): void {
    this.controller.clearSelection();
    this.afterStatic();
  }

  /** Re-run Algorithm 1 and 2 with the current settings (after a settings change). */
  reclassify(): void {
    this.controller.reclassify();
    this.afterStatic();
  }

  private afterStatic(): void {
    if (this.display.debugBuckets) this.applyDebugColors();
    this.runSightlinesNow();
    for (const p of this.plugins) p.onStatic?.(this);
  }

  /** Cold-cache Algorithm 1 timing support. */
  clearGeometryCaches(): void {
    this.geometry?.clearCaches();
  }

  setXray(on: boolean): void {
    this.settings.xray = on;
    this.reclassify();
    this.gui?.controllersRecursive().forEach((c) => c.updateDisplay());
  }

  /** Draw a fresh frame at the next loop turn even if nothing seems to have changed (for pixel reads and screenshots). */
  requestRender(): void {
    this.renderer.requestRender();
  }

  frameAll(): void {
    this.renderer.frameAll();
    this.runSightlinesNow();
  }

  pinSelected(): void {
    this.controller.pinSelected();
    this.runSightlinesNow();
  }

  /** Hide the selected elements; hidden elements leave the selection (they cannot be seen or picked). */
  hideSelected(): void {
    this.controller.hideSelected();
    this.clearSelection();
    this.runSightlinesNow();
  }

  clearPinsAndHides(): void {
    this.controller.clearPinsAndHides();
    this.runSightlinesNow();
  }

  /** Algorithm 2 now, for the current camera. */
  runSightlinesNow(): void {
    if (this.slTimer) {
      clearTimeout(this.slTimer);
      this.slTimer = null;
    }
    this.slLast = performance.now();
    // The camera's world position: the orbit camera itself, or the head inside a WebXR session (the camera then sits in a rig).
    this.controller.updateSightlines(this.renderer.cameraWorldPosition());
  }

  /** Camera moved: run Algorithm 2 at most once per SIGHTLINE_INTERVAL_MS, plus once after the last move. */
  private scheduleSightlines(): void {
    if (this.slTimer) return;
    const wait = Math.max(0, SIGHTLINE_INTERVAL_MS - (performance.now() - this.slLast));
    this.slTimer = setTimeout(() => {
      this.slTimer = null;
      this.runSightlinesNow();
    }, wait);
  }

  private applyDebugColors(): void {
    if (this.display.debugBuckets) this.renderer.debugColorByBucket(this.controller.classification);
    else this.renderer.resetColors();
  }

  // ---------------------------------------------------------------- frame loop

  /** True while something covers the whole canvas (the sheet view, src/sheets): the frame loop keeps running but skips drawing the 3D scene. */
  renderPaused = false;

  /**
   * One frame of the loop at the clock `now` (ms): the plugins' hooks, the controller step and the draw. The video export
   * (src/anim/record) calls it with its own clock, one fixed step per video frame, after pauseLoop().
   */
  stepFrame(now: number): void {
    this.frame(now);
  }

  /** Stop the animation loop (the video export drives the frames itself). Returns the function that starts it again. */
  pauseLoop(): () => void {
    this.renderer.renderer.setAnimationLoop(null);
    return () => {
      this.lastFrameTime = performance.now();
      this.renderer.renderer.setAnimationLoop(this.frame);
    };
  }

  private drewLast = false;

  private frame = (now: number): void => {
    const t0 = performance.now();
    const dt = now - this.lastFrameTime;
    this.lastFrameTime = now;
    for (const p of this.plugins) p.beforeFrame?.(this, now, dt);
    let dirty = this.controller.tick();
    for (const p of this.plugins) if (p.onFrame?.(this, now, dt)) dirty = true;
    if (dirty) this.renderer.markDirty();
    const drew = !this.renderPaused && this.renderer.needsDraw();
    if (drew) this.renderer.render();
    for (const p of this.plugins) p.afterFrame?.(this, now);
    this.drewLast = drew;
    const cpu = performance.now() - t0;

    if (dt > 0 && dt < 5000) {
      if (this.drewLast) this.stats.drawMs = this.stats.drawMs === 0 ? dt : this.stats.drawMs * 0.7 + dt * 0.3;
      this.recent.push(dt);
      this.recentCpu.push(cpu);
      if (this.recent.length > FRAME_WINDOW) this.recent.shift();
      if (this.recentCpu.length > FRAME_WINDOW) this.recentCpu.shift();
      if (this.frameLog.intervals.length < 20000) {
        this.frameLog.intervals.push(dt);
        this.frameLog.cpu.push(cpu);
      }
      const mean = (a: number[]): number => a.reduce((x, y) => x + y, 0) / a.length;
      this.stats.frameMs = mean(this.recent);
      this.stats.frameCpuMs = mean(this.recentCpu);
    }
    if (now - this.lastOverlay > 250) {
      this.lastOverlay = now;
      this.updateOverlay();
    }
  };

  private updateOverlay(): void {
    const c = this.controller;
    const s = c.stats;
    const id = this.hoverId ?? (c.selection.size > 0 ? c.selection.values().next().value! : null);
    const info: ElementInfo | null = id === null ? null : c.describe(id);
    this.status.update({
      model: this.modelName,
      elements: s.elements,
      xray: c.settings.xray,
      tiers: c.settings.tiersMode,
      buckets: s.buckets,
      element: info ? { ...info, name: info.name ?? null, hovered: this.hoverId !== null } : null,
      classifyMs: s.classifyMs,
      sightlinesMs: s.sightlinesMs,
      rays: s.rays,
      frameMs: s.frameMs,
      frameCpuMs: s.frameCpuMs,
      frames: this.recent.length,
    });
  }

  // ---------------------------------------------------------------- input

  private bindInput(): void {
    const canvas = this.canvas;
    let down: { x: number; y: number; t: number } | null = null;
    canvas.addEventListener('pointerdown', (e) => {
      down = { x: e.clientX, y: e.clientY, t: performance.now() };
    });
    canvas.addEventListener('pointerup', (e) => {
      if (!down || e.button !== 0) return;
      const moved = Math.hypot(e.clientX - down.x, e.clientY - down.y);
      down = null;
      if (moved > 5) return;
      // A click selects in both pointer modes (src/input/pointerMode.ts): Shift adds, Ctrl or Cmd toggles.
      // Add mode (input/addMode.ts) makes a plain click toggle and an empty click keep the selection.
      const how = selectHowFor(e, isAddMode());
      const id = this.pickAt(e.clientX, e.clientY);
      const act = clickAction(how, id);
      if (act === 'clear') this.clearSelection();
      else if (act === 'select') this.selectWith([id!], how);
    });
    let lastHover = 0;
    canvas.addEventListener('pointermove', (e) => {
      if (e.buttons !== 0) return;
      const now = performance.now();
      if (now - lastHover < 80) return;
      lastHover = now;
      this.hoverId = this.pickAt(e.clientX, e.clientY);
    });
    canvas.addEventListener('pointerleave', () => {
      this.hoverId = null;
    });
    window.addEventListener('resize', () => this.renderer.resize());
    // Keys go through the action registry (src/input/actions.ts); the keymap plugin owns dispatch, rebinding and
    // the navigation actions. These are the viewer's own base actions; plugins/keymap.ts refines `view.frame`.
    bindOp({ op: 'xray.toggle', keys: ['x'] });
    bindOp({ op: 'view.frame', keys: ['f'] }); // plugins/keymap.ts (navigation) binds it again with the navigation switch as its enabled check
    bindOp({ op: 'select.clear', keys: ['Escape'] }, {
      // Escape first closes overlays and leaves add mode; only then does it clear the selection (the operator)
      before: () => {
        if (getKeymap()?.closeOverlays()) return true;
        if (escapeStep(isAddMode()) === 'leave-add') { setAddMode(false); return true; }
        return false;
      },
    });
  }

  private pickAt(clientX: number, clientY: number): ElementId | null {
    const r = this.canvas.getBoundingClientRect();
    const x = ((clientX - r.left) / r.width) * 2 - 1;
    const y = -((clientY - r.top) / r.height) * 2 + 1;
    return this.renderer.pick(x, y);
  }

  // ---------------------------------------------------------------- GUI

  private guiModel: { model: string } | null = null;

  private buildGui(): void {
    const gui = new GUI({ title: 'X-ray' });
    this.gui = gui;
    const s = this.settings;
    const re = (): void => this.reclassify();
    const sl = (): void => this.runSightlinesNow();
    const touch = (): void => this.controller.touch();

    // The Sample Projects folder: the models with their readable labels. The folder goes first, under Open model (fileLoader.ts).
    this.guiModel = { model: this.modelName };
    const samples = gui.addFolder('Sample Projects');
    samples.add(this.guiModel, 'model', menuOptions(sampleMenu(bundleContents(), [...USER_MODELS.keys()])))
      .name('Model').onChange((v: string) => this.chooseModel(v));
    gui.add(s, 'xray').name('X-ray (X)').onChange(() => this.setXray(s.xray));
    gui.add(s, 'tiersMode').name('Tiers mode').onChange(re);

    const fc = gui.addFolder('Classification (Alg 1)');
    fc.add(s.classification, 'bufferBase', 0, 2, 0.01).name('bufferBase (m)').onChange(re);
    fc.add(s.classification, 'bufferScale', 0, 2, 0.01).onChange(re);
    fc.add(s.classification, 'bufferLo', 0, 2, 0.01).name('bufferLo (m)').onChange(re);
    fc.add(s.classification, 'bufferHi', 0, 5, 0.01).name('bufferHi (m)').onChange(re);
    fc.add(s.classification, 'storeyBand', 0, 5, 1).onChange(re);

    const fs = gui.addFolder('Sightlines (Alg 2)');
    fs.add(s.sightlines, 'samplesPerObject', 1, 256, 1).onChange(sl);
    fs.add(s.sightlines, 'maxSamples', 10, 2000, 10).onChange(sl);
    fs.add(s.sightlines, 'alphaMin', 0, 1, 0.01).onChange(sl);
    fs.add(s.sightlines, 'alphaMax', 0, 1, 0.01).onChange(sl);
    fs.add(s.sightlines, 'gamma', 0.1, 3, 0.01).onChange(sl);
    fs.add(s.sightlines, 'occluderScope', ['all', 'near']).name('occluder scope').onChange(sl);
    fs.add(s.sightlines, 'farWeight', 0, 1, 0.01).name('far weight').onChange(sl);
    fs.add(s.sightlines, 'layerWeighting', ['front', 'budget', 'uniform']).name('layer weighting').onChange(sl);
    fs.add(s.sightlines, 'layerFalloff', 0.1, 1, 0.01).name('layer falloff').onChange(sl);
    fs.add(s.sightlines, 'layerBudget', 1, 6, 1).name('layer budget').onChange(sl);
    fs.add(s.sightlines, 'smoothingRate', 0.01, 1, 0.01).onChange(touch);

    const fd = gui.addFolder('Display');
    fd.add(this.display, 'edgeAlpha', 0, 1, 0.01).onChange((v: number) => this.renderer.setEdgeAlpha(v));
    fd.add(this.display, 'ghostDesaturate', 0, 1, 0.01).name('ghost desaturate').onChange((v: number) => this.renderer.setGhostDesaturate(v));
    fd.add(this.display, 'inFront').name('focus in front').onChange((v: boolean) => this.renderer.setInFront(v));
    fd.add(s, 'farMode', ['opaque', 'hidden']).name('far mode').onChange(touch);
    fd.add(this.display, 'debugBuckets').name('debug colour by bucket').onChange(() => this.applyDebugColors());

    const fo = gui.addFolder('Overrides (Alg 7)');
    fo.add(this.floorParams, 'pinFloor', 0, 1, 0.01).name('user pin floor').onChange((v: number) => {
      s.overrides.userPinFloor = v;
      this.controller.refreshOverrides();
    });
    // Per-class floors live in the Class styles panel (plugins/classStyles.ts).

    const actions = {
      pin: () => this.pinSelected(),
      hide: () => this.hideSelected(),
      clear: () => this.clearPinsAndHides(),
      frame: () => this.frameAll(),
    };
    gui.add(actions, 'pin').name('Pin selected');
    gui.add(actions, 'hide').name('Hide selected');
    gui.add(actions, 'clear').name('Clear pins/hides');
    gui.add(actions, 'frame').name('Frame all (F)');
  }
}

async function main(): Promise<void> {
  const params = new URLSearchParams(location.search);
  // Initial model: a packaged page's boot model, else ?model=, else the first embedded model, else 'building'.
  const embedded = window.__xrayEmbeddedModels ? Object.keys(window.__xrayEmbeddedModels) : [];
  // A workflow value in ?model= (fzk-haus-4d) is not a model: load its model, then run the workflow like the menu does.
  // A packaged page's own boot model is always a plain model.
  const boot = bootConfig().model;
  const target = bootTarget(boot ?? params.get('model') ?? embedded[0] ?? 'building');
  const flow = boot === undefined && target.workflow && sampleAvailable(target.workflow.value, bundleContents()) ? target.workflow : null;
  const name = target.model;
  const canvas = document.getElementById('c') as HTMLCanvasElement;
  migrateStored(); // the old storage keys of the settings move to xray.s.<path> before any plugin reads one
  const app = new ViewerApp(canvas);
  for (const p of PLUGINS) app.use(p);
  window.__xray = {
    app,
    renderer: app.renderer,
    get classification() {
      return app.controller.classification;
    },
    get stats() {
      return app.stats;
    },
  };
  await app.start(name);
  if (flow) await window.__xray4dSchedule?.loadSample();
}

main().catch((e: unknown) => {
  window.__xrayError = String(e instanceof Error ? e.stack ?? e.message : e);
  console.error(window.__xrayError);
  const d = document.createElement('div');
  d.style.cssText = 'position:fixed;left:10px;top:10px;padding:8px;background:#7a2b1f;color:#fff;font:13px sans-serif';
  d.textContent = `Startup failed: ${window.__xrayError.split('\n')[0]}`;
  document.body.appendChild(d);
});
