// Field issues plugin (docs/design/field-issues.md, piece C): joins the Issues panel, the points layer of pins, the issue sets of the Sets
// view and the import dialog. This file is wiring only; the logic is in src/issues (fieldState, fieldCreate, fieldPanel, fieldPins).
//
//   - the filter bar, grouping, legend, quick and bulk create and the field part of the issue detail go into the Issues panel
//     (`IssuesController.field`, `IssuesController.filter`);
//   - pins: one representation at a time (issues/pinDisplay.ts). Below 200 pins the numbered SVG pins of the BCF view draw them, filled
//     with the colour of the legend (`bcf.pinPaint`); from 200 up ONE THREE.Points layer does and the SVG pins stay off. The open issue
//     is always a highlighted SVG pin. Hover shows a label on the layer, a click opens the issue;
//   - the issue sets are a second group in the Sets view;
//   - the import dialog (piece B) is mounted through one seam, `loadImportUi` below.
//
// Installs after the issues plugin: it asks it for the controller. window.__xrayField is for scripts and the smoke tests.

import { displayModelName } from '../issues/modelTitle';
import type { AppPlugin, ViewerApp } from '../app';
import { getPlan } from '../anim/fourd/plans';
import { registerAction } from '../input/actions';
import { registerTool } from '../tools/registry';
import { ICONS } from '../tools/icons';
import { button, note, row } from '../tools/ui';
import { record } from '../ledger/recorder';
import { scrub } from '../ledger/privacy';
import { ifcToViewer } from '../bcf/model';
import type { BcfPin, BcfTopic } from '../bcf/model';
import type { BcfController } from '../bcf/controller';
import { DEFAULT_STATUSES, DEFAULT_TYPES } from '../bcf/controller';
import { anchoredElements, applyFilter } from '../issues/fieldFilter';
import { DEFAULT_TITLE_TEMPLATE, bulkEventData, createOnTopics, bulkTopics, elementColumn, quickTopic, titleOf } from '../issues/fieldCreate';
import type { BulkResult, CreateCtx } from '../issues/fieldCreate';
import { buildFieldPanel } from '../issues/fieldPanel';
import type { FieldPanel } from '../issues/fieldPanel';
import { FieldPinLayer } from '../issues/fieldPins';
import { RelationRing } from '../issues/relationRing';
import { parseRelationPhrase } from '../issues/relationPhrase';
import { relatedIssues, relationQuery } from '../issues/relationQuery';
import { formatDistance } from '../issues/fieldPanel';
import { planPins } from '../issues/pinDisplay';
import { colourLabel, pinStyle } from '../issues/fieldStyle';
import { ruleText } from '../issues/pinRules';
import type { OverheadHost, OverheadView } from '../issues/overheadUi';
import type { SplitController, SplitHost, SplitState } from '../issues/splitUi';
import { PinOverlay3d } from '../issues/pinOverlay3d';
import type { Pin3d } from '../issues/pinOverlay3d';
import { framingBox, viewerToPlan } from '../issues/splitMath';
import { createWalkHost, simLook } from '../issues/walkHost';
import { walkSim, setWalkHost } from '../issues/walkSim';
import { trailAlpha } from '../issues/walkMath';
import type { IssueRef, IssueSource } from '../issues/walkMath';
import type { Box6, Vec3 } from '../issues/splitMath';
import { getOverlay } from '../ui/overlay';
import type { OverheadSource } from '../issues/overheadModel';
import { beginViewerLook, cutBelow } from '../issues/overheadLookEnv';
import { hullsOfMesh } from '../issues/overheadHull';
import type { MeshLike } from '../issues/overheadHull';
import { FieldState, issuesCsv } from '../issues/fieldState';
import { deriveLevel } from '../issues/fieldLevel';
import { applyLocations } from '../issues/fieldLocation';
import type { IssueLocator } from '../issues/fieldLocation';
import { activeCaptions, onCaptionPrefs } from '../issues/captionPrefs';
import { captionPriority, captionText } from '../issues/issueCaption';
import { cloneField, isEmptyField, isPrivateProp, setProp } from '../issues/fieldModel';
import { loadTemplates, saveTemplates } from '../issues/fieldStore';
import type { IssuesController } from '../issues/controller';
import type { IssueSetsPort } from '../ui/setsView';
import { setsView } from './sidebar';
import { bcfController } from './bcf';
import { sourcesOf } from '../ifcsave/source';
import { STATUS_H } from '../ui/statusBar';
import { boxFromTuple, requestFrame } from '../ui/fit';
import { unionBounds } from '../selectionSets';
import type { StorageLike } from '../selectionSets';
import type { IssueField, ColourBy, FieldHost, FieldImportPort, FieldTemplate, FieldTopic, FieldValue, GroupBy, ImportReport, IssueLevel, IssueSet, LegendEntry, QuickCreate, BulkCreate } from '../issues/fieldTypes';
import type { ElementId } from '../types';
import { runOp } from '../ops/actionBridge';
import { captureIo } from '../issues/overheadExportParams';
import type { WrittenFile } from '../issues/overheadExportParams';
import { downloadData } from '../tools/download';
import { sampleSetFor } from '../issues/sampleLists';
import { sourceIndexOf } from '../sourcetree/host';
import { recordHost } from '../issues/importLinks';
import { setUpdatesHandler } from '../issues/updatesDrop';
import { onTypeWords, typeLabel, typeWordsRev } from '../issues/typeWords';

// ---------------------------------------------------------------- the import dialog (piece B), loaded on first use of the panel

const loadImportUi = (): Promise<typeof import('../issues/importUi')> => import('../issues/importUi');

declare global {
  interface Window {
    __xrayField?: {
      readonly state: FieldState;
      readonly panel: FieldPanel;
      readonly host: FieldHost;
      /** Set the filter: column -> values, and an extra query. */
      setFilter(pick: Record<string, FieldValue[]>, query?: string): void;
      clearFilter(): void;
      readonly filterText: string;
      group(by: GroupBy): void;
      colour(by: ColourBy): void;
      /** Hide or show the pins and rows of a legend entry. */
      hide(label: string): void;
      legend(): LegendEntry[];
      dim(on: boolean): void;
      /** Guids of the issues that pass the filter and the legend. */
      visible(): string[];
      /** The issues picked in the list (the multi-selection): guids in list order. */
      picked(): string[];
      /** Change the picked set: replace it, add to it, remove from it or toggle. Returns how many are picked now. */
      pick(guids: readonly string[], mode?: 'replace' | 'add' | 'remove' | 'toggle'): number;
      /** Set the same fields on these issues, through `issue.bulkUpdate` (one undo step). Resolves true when the operator succeeded. */
      setFields(guids: readonly string[], fields: Record<string, string>): Promise<boolean>;
      /** The "Export for the field" dialog (issues/fieldExportUi.ts); the options start the dialog on those choices. */
      exportField(o?: { which?: 'selection' | 'filter' | 'open' | 'near'; near?: number }): Promise<void>;
      /** Guids of the pins drawn: those that pass the filter and the legend, less the ones the pin rules hide. */
      pinsShown(): string[];
      saveSet(name: string): IssueSet | null;
      readonly sets: readonly IssueSet[];
      applySet(name: string): boolean;
      selectAnchored(): number;
      quick(q: QuickCreate, place?: 'selection' | 'click' | 'none'): string | null;
      bulk(b: BulkCreate): BulkResult;
      /** `issues.createOn`: one anchored issue per element, adopted in one step (no snapshot, no viewpoint). The operator records the ledger event. */
      createOn(p: { globalIds: string[]; type: string; title?: string }): { guids: string[]; missing: number; unplaced: number };
      /** The tree menu: select the element, open the Issues tab with the quick create form filled for it. False without a model or element. */
      openQuick(o: { elementGuid: string; type?: string; title?: string }): boolean;
      /** The tree menu: select the elements and open the bulk create form (its confirm applies above 50). */
      openBulk(globalIds: readonly string[]): boolean;
      /** The tree menu: filter the Issues list and the pins to the issues anchored to these elements, and open the Issues tab. Returns the number shown. */
      filterAnchored(globalIds: readonly string[]): number;
      csv(download?: boolean): string;
      /** The overhead view (issues/overheadUi.ts): a plan of the pins over the stage, exported as SVG or HTML. `open` loads it on first use. */
      overhead: {
        open(o?: { region?: string; filter?: boolean; grid?: boolean; units?: boolean; cells?: boolean; props?: string[]; gps?: boolean }): Promise<OverheadView>;
        readonly view: OverheadView | null;
        /** What the view and `issues.overhead` draw from: the model, the issues with the live filter and colouring, the partitions, the section box. */
        source(): OverheadSource | null;
        /** The 3D pictures of one output file for the command line (`xray run issues.overhead --render`, tools/xray/render.mjs): the plan rectangle, pins and look in, PNG and WebP data URLs out. */
        renderPack(job: import('../issues/overheadRender').RenderJob, progress?: (text: string) => void, signal?: AbortSignal): Promise<import('../issues/overheadRender').RenderResult>;
      };
      /** The split screen: the overhead plan beside the live 3D view (issues/splitUi.ts). `set` opens or closes it. */
      split: {
        set(on: boolean, ratio?: number): Promise<SplitState>;
        readonly state: SplitState;
        readonly controller: SplitController | null;
        /** The groups of pins drawn in the 3D view now (pin numbers), and whether the pins are grouped. */
        groups3d(): Array<{ ns: number[]; same: boolean; x: number; y: number }>;
        /** Frame an issue in 3D (its viewpoint, else the anchored element, else the pin point). */
        frame(guid: string): void;
        /** The guid of the selected issue, or null. */
        selected(): string | null;
      };
      /** Issue rounds in animation scripts (issues/walkSim.ts): what the compiler reads, and the state of a round that is playing. */
      walk: {
        /** The issues, their filter and where the camera is: what `repeat for each issue` and the other issue statements compile against. */
        issueSource(): IssueSource;
        /** The simulated look of the pins now (guid -> colour, tick), empty when no round runs. */
        look(): Array<{ guid: string; colour: string; tick: boolean }>;
        /** The round now: the walker, the examined issue and the counter, or null. */
        state(): { walker: { x: number; y: number; headingDeg: number } | null; walked: number; examining: string | null; closed: number; total: number; text: string; statuses: Record<string, string> } | null;
      };
      templates(): FieldTemplate[];
      setTemplates(t: FieldTemplate[]): void;
      /** Open the import dialog for a file (piece B). Resolves null when the dialog is not part of this build. */
      importFile(file: { name: string; text: string }): Promise<ImportReport | null>;
      lastImport: ImportReport | null;
      /** The active relation of the filter (sameLevel, same, distance, planDistance): the reference, distances and the radius ring. */
      relation: { readonly active: string | null; readonly refGuid: string | null; readonly ringOn: boolean; readonly ringRadius: number | null; distance(guid: string): number | null };
      /** The top-bar phrase ("inspections same level as ABC-123") as a hit that applies the query; null when the text is not one or does not resolve. */
      relatedSearch(text: string): { title: string; sub: string; query: string; count: number; apply(): void } | null;
      pins: {
        readonly count: number;
        /** The points layer is the one drawing the pins now. */
        readonly layerOn: boolean;
        /** Pins at full strength. */
        readonly drawn: number;
        alphaOf(guid: string): number | null;
        screenOf(guid: string): { x: number; y: number } | null;
        pick(x: number, y: number): string | null;
        readonly hovered: string | null;
      };
    };
  }
}

function safeStorage(): StorageLike | null {
  try {
    const s = window.localStorage;
    s.getItem('xray.probe');
    return s;
  } catch {
    return null;
  }
}

const PHONE = '(max-width: 700px)';

const LEGEND_CSS = `
#fi-legend{position:absolute;left:calc(var(--sb-rail,28px) + 10px);bottom:${STATUS_H + 8}px;z-index:11;display:none;flex-direction:column;gap:2px;max-width:min(240px,60%);padding:6px 8px;border-radius:8px;background:rgba(20,24,32,.88);color:#dfe6ee;border:1px solid #2d3748;font:12px/1.3 system-ui,-apple-system,'Segoe UI',sans-serif}
#fi-legend.on{display:flex}
#fi-legend .fi-lg-h{font-size:10px;text-transform:uppercase;letter-spacing:.04em;color:#8d99a8}
#fi-legend button{display:flex;align-items:center;gap:6px;background:transparent;border:0;color:inherit;font:inherit;padding:2px 0;cursor:pointer;text-align:left;min-height:22px}
#fi-legend button i{width:11px;height:11px;border-radius:50%;border:1px solid rgba(0,0,0,.6);flex:none}
#fi-legend button.off{opacity:.45;text-decoration:line-through}
#fi-pin-tip{position:absolute;z-index:13;pointer-events:none;display:none;max-width:260px;padding:3px 8px;border-radius:6px;background:rgba(10,14,20,.94);color:#fff;border:1px solid #3a4558;font:12px/1.3 system-ui,sans-serif;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
@media (max-width:700px){#fi-legend{left:8px;bottom:${STATUS_H + 4}px;max-width:46%;font-size:11px}}
`;

let state: FieldState | null = null;
let selPoll: (() => void) | null = null;
let attachPins: (() => void) | null = null;

export const fieldIssuesPlugin: AppPlugin = {
  name: 'fieldIssues',

  install(app: ViewerApp): void {
    const bcf0 = bcfController();
    const issues: IssuesController | undefined = window.__xrayIssues?.controller;
    if (!bcf0 || !issues) return;
    const bcf: BcfController = bcf0;
    const storage = safeStorage();
    let templates = loadTemplates(storage);
    let templateRev = 0;
    let lastImport: ImportReport | null = null;
    let importPort: FieldImportPort | null = null;
    let importPresent = false;
    const phoneMq = window.matchMedia ? window.matchMedia(PHONE) : null;

    // ---- topics in scope, cached per revision (the panel asks several times per render)
    const rev = (): string => `${bcf.markupRev}:${bcf.topics.length}:${templateRev}:${app.modelName}:${typeWordsRev()}`;
    let topicsAt = '';
    let topicsCache: FieldTopic[] = [];
    const topics = (): readonly FieldTopic[] => {
      const r = rev();
      if (r !== topicsAt) {
        topicsAt = r;
        topicsCache = bcf.currentTopics as FieldTopic[];
      }
      return topicsCache;
    };

    // ---- the host (what the pure cores and the dialogs need)
    const host: FieldHost = {
      model: () => app.loaded?.model ?? null,
      georef: () => window.__xrayMap?.georef() ?? null,
      topics,
      adopt: (create, update) => {
        bcf.adoptField(create, update);
        state?.invalidate();
      },
      author: () => bcf.author.trim() || 'unknown',
      now: () => new Date(),
      newGuid: () => crypto.randomUUID(),
      nextPinNumber: () => bcf.nextPinNumber(),
      selection: () => (app.loaded ? [...app.selection] : []),
      select: (ids, o) => {
        app.selectIds([...ids]);
        if (o?.frame && app.loaded) {
          const b = unionBounds(app.controller.model, [...ids]);
          if (b) requestFrame(app.renderer.camera, app.renderer.controls, boxFromTuple(b));
          app.renderer.markDirty();
        }
      },
      record: (kind, data) => record({ kind, data: scrub(data) }),
      templates: () => templates,
      setTemplates: (t) => actions.setTemplates(t),
      // the partitions are computed here, on first use, in slices; never on load
      locator: async () => {
        const rt = app.services.get('partitions')?.runtime();
        if (!rt) return null;
        try { await rt.ensure(); } catch { return null; }
        return rt.locator();
      },
    };
    const locatorNow = (): IssueLocator | null => app.services.get('partitions')?.runtime()?.locator() ?? null;
    const ctx: CreateCtx = { ...host, identity: () => bcf.modelIdentity(), fileName: () => app.modelName, locatorNow };

    /** Set or refresh `field.location` of the field issues (those with a field block) once the partitions exist. Never computes them. */
    const syncLocations = (only?: ReadonlySet<string>): void => {
      const loc = locatorNow();
      if (!loc) return;
      const list = (bcf.currentTopics as FieldTopic[]).filter((t) => t.field && (!only || only.has(t.guid)));
      const changed = applyLocations(list, loc);
      if (!changed.length) return;
      tracking = true;
      try { bcf.touch(); } finally { tracking = false; }
      st.invalidate();
      issues.emit();
    };
    /** A new issue made before the partitions existed: compute them (first use), then fill the location. */
    const locateLater = (guids: readonly string[]): void => {
      if (locatorNow()) return;
      const only = new Set(guids);
      void host.locator!().then((l) => { if (l) syncLocations(only); });
    };
    const partitionsAsked = new WeakSet<object>();
    void app.services.when('partitions').then((svc) => svc.onChange(() => { syncLocations(); st.invalidate(); issues.emit(); }));

    const st = new FieldState({ host, rev, storage, modelName: () => app.modelName });
    state = st;

    // ---- the import seam
    importPresent = true;
    const ensureImport = async (): Promise<FieldImportPort> => {
      if (!importPort) {
        const m = await loadImportUi();
        importPort = m.createImportDialog(host, { modelName: () => app.modelName, sourceIndex: () => sourceIndexOf(app.loaded?.model), ifcSources: () => (app.loaded ? sourcesOf.get(app.loaded) ?? [] : []) });
      }
      return importPort;
    };
    const fileInput = document.createElement('input');
    fileInput.type = 'file';
    fileInput.accept = '.csv,.json,text/csv,application/json';
    fileInput.style.display = 'none';
    document.body.appendChild(fileInput);
    const importFile = async (file: { name: string; text: string }): Promise<ImportReport | null> => {
      const r = await (await ensureImport()).open(file);
      if (r) {
        lastImport = r;
        if (api) api.lastImport = r;
      }
      st.invalidate();
      issues.emit();
      return r;
    };
    fileInput.addEventListener('change', () => {
      const f = fileInput.files?.[0];
      fileInput.value = '';
      if (f) void f.text().then((text) => importFile({ name: f.name, text }));
    });

    // ---- actions of the panel
    const say = (t: string): void => bcf.setStatus(t);

    // ---- status sync back: the updates file of a field page, applied after a confirm that lists the counts
    /** Returns what was read in, for the planner; null when nothing was. */
    const applyUpdates = async (file: File): Promise<string | null> => {
      const { UPDATE_LIMITS, parseUpdates, problemText } = await import('../issues/updates');
      const { VIEWER_STATUS, confirmText, planUpdates, writeUpdateSet } = await import('../issues/updatesApply');
      const fail = (text: string): null => { say(text.split('\n')[0]!); window.alert(text); return null; };
      if (file.size > UPDATE_LIMITS.maxBytes) return fail(`${file.name} is larger than ${UPDATE_LIMITS.maxBytes / 1024 / 1024} MB: not an updates file of a field page`);
      const r = parseUpdates(new Uint8Array(await file.arrayBuffer()));
      if (!r.ok) return fail(problemText(file.name, r.problems));
      const plan = planUpdates(r.doc.updates, bcf.currentTopics as FieldTopic[]);
      if (!plan.apply.length) return fail(confirmText(file.name, plan).replace(/^Apply the field updates of (.*)\?/, 'Nothing to apply from $1.'));
      if (!window.confirm(confirmText(file.name, plan))) return null;
      for (const { topic, entry } of plan.apply) {
        writeUpdateSet(topic, entry);
        bcf.setTopicStatus(topic.guid, VIEWER_STATUS[entry.status]);
      }
      bcf.touch();
      st.invalidate();
      issues.emit();
      say(`${plan.apply.length} issue${plan.apply.length === 1 ? '' : 's'} updated from the field`);
      const { countsText } = await import('../dispatch/site');
      return `Read in from ${file.name}: ${countsText(plan.counts)}${plan.unknown ? `; ${plan.unknown} not in this list` : ''}.`;
    };
    setUpdatesHandler(async (f) => { await applyUpdates(f); });
    const updatesInput = document.createElement('input');
    updatesInput.type = 'file';
    updatesInput.accept = '.json,application/json';
    updatesInput.style.display = 'none';
    updatesInput.setAttribute('data-field-updates', '');
    document.body.appendChild(updatesInput);
    updatesInput.addEventListener('change', () => {
      const f = updatesInput.files?.[0];
      updatesInput.value = '';
      if (f) void applyUpdates(f);
    });
    const actions = {
      quick(q: QuickCreate, place: 'selection' | 'click' | 'none'): string | null {
        if (!app.loaded) {
          say('No model loaded');
          return null;
        }
        const base = quickTopic(ctx, place === 'click' ? { ...q, elementGuid: undefined } : q);
        // A viewpoint and a snapshot are captured as for any single new issue; the pin and the field block come from the form.
        const t = bcf.createTopic({ title: base.title, type: base.topicType, pin: null }) as FieldTopic;
        if (base.pin) t.pin = base.pin;
        if (base.field) t.field = base.field;
        bcf.touch();
        st.invalidate();
        locateLater([t.guid]);
        if (place === 'click') bcf.markup?.start('pin', t.guid);
        return t.guid;
      },
      bulk(b: BulkCreate): { created: number; skipped: number; truncated: number } {
        const r = bulkTopics(ctx, b);
        if (r.topics.length) host.adopt(r.topics, []);
        locateLater(r.topics.map((t) => t.guid));
        host.record('issue.bulkCreate', bulkEventData(b.type, r, b.psets));
        return { created: r.topics.length, skipped: r.skipped, truncated: r.truncated };
      },
      exportField: () => { void api.exportField(); },
      planDispatch: () => { void planDispatch(); },
      importIssues(): boolean {
        fileInput.click();
        return true;
      },
      importAvailable: () => importPresent,
      importUpdates: () => updatesInput.click(),
      sampleSet: () => { const l = sampleSetFor(app.modelName); return l ? { id: l.id, rows: l.rows } : null; },
      loadSample: () => { void runOp(app, 'issues.loadSample', {}, 'ui'); },
      openPartitions: () => app.services.get('partitions')?.open(),
      ensurePartitions: () => {
        const rt = app.services.get('partitions')?.runtime();
        if (!rt || partitionsAsked.has(rt)) return;
        partitionsAsked.add(rt);
        void host.locator!().then(() => { st.invalidate(); issues.emit(); });
      },
      setTemplates(t: FieldTemplate[]): void {
        templates = t;
        templateRev++;
        saveTemplates(storage, t);
        st.invalidate();
        issues.emit();
      },
      csv(): void {
        api.csv(true);
      },
      openSplit(): void {
        void api.split.set(true).catch((e: unknown) => say(`Split screen: ${e instanceof Error ? e.message : String(e)}`));
      },
      openOverhead(): void {
        void api.overhead.open().catch((e: unknown) => say(`Overhead view: ${e instanceof Error ? e.message : String(e)}`));
      },
      workNear(g: string): void {
        void api.overhead.open().then((v) => { if (!v.workNear(g)) say('That issue has no pin on the plan.'); }).catch((e: unknown) => say(`Overhead view: ${e instanceof Error ? e.message : String(e)}`));
      },
      edit(t: BcfTopic, change: { level?: IssueLevel | null; set?: string; prop?: string; value?: FieldValue | null }): void {
        actions.update([t], (f) => {
          let out: IssueField | undefined = f ? cloneField(f) : {};
          if ('level' in change) {
            if (change.level) out.level = change.level;
            else delete out.level;
          }
          if (change.set && change.prop) out = setProp(out, change.set, change.prop, change.value ?? null);
          return out;
        }, [...('level' in change ? ['level'] : []), ...(change.set && change.prop ? [`${change.set}.${change.prop}`] : [])]);
      },
      update(topics: readonly BcfTopic[], fn: (f: IssueField | undefined, t: BcfTopic) => IssueField | undefined, names: string[]): number {
        let n = 0;
        tracking = true;
        try {
          for (const t of topics) {
            const ft = t as FieldTopic;
            const f = fn(ft.field, t);
            if (JSON.stringify(f ?? null) === JSON.stringify(ft.field ?? null)) continue;
            if (!f || isEmptyField(f)) delete ft.field;
            else ft.field = f;
            bcf.touch(t);
            bcf.recordIssue('issue.update', t, { change: 'field', properties: names });
            n++;
          }
        } finally {
          tracking = false;
        }
        if (n) {
          st.invalidate();
          issues.emit();
        }
        return n;
      },
      say,
      /** The photo part of quick create (plugins/photos.ts installs after this plugin; read when the form is drawn). */
      get photos() { return app.services.get('photos')?.ui.quick; },
      phone: () => !!phoneMq?.matches,
      openIssue: (g: string, o?: { apply?: boolean }) => void issues.openIssue(g, o),
      select(g: string): void {
        bcf.select(g);
        actions.frame(g);
      },
      frame(g: string): void {
        const t = bcf.topic(g);
        if (!t?.pin) return;
        if (splitCtl?.state.on) { frameIssue(g); return; }
        const [x, y, z] = ifcToViewer(t.pin.position, bcf.shift);
        const r = 1.5;
        requestFrame(app.renderer.camera, app.renderer.controls, boxFromTuple([x - r, y - r, z - r, x + r, y + r, z + r]));
        app.renderer.markDirty();
      },
      selectAnchoredOf(guids: readonly string[]): number {
        const model = app.loaded?.model;
        if (!model) return 0;
        const ids = anchoredElements(guids.map((g) => bcf.topic(g)).filter((t): t is BcfTopic => !!t), model);
        if (ids.length) host.select(ids, { frame: true });
        return ids.length;
      },
      setType(guids: readonly string[], type: string): void {
        for (const g of guids) bcf.setTopicFields(g, { topicType: type });
      },
      setStatus(guids: readonly string[], status: string): void {
        for (const g of guids) bcf.setTopicStatus(g, status);
      },
      remove(guids: readonly string[]): void {
        for (const g of guids) issues.deleteIssue(g);
      },
      typeNames: () => [...new Set([...DEFAULT_TYPES, ...bcf.project.extensions.topicTypes, ...bcf.currentTopics.map((x) => x.topicType)].filter(Boolean))],
      statusNames: () => [...new Set([...DEFAULT_STATUSES, ...bcf.project.extensions.topicStatuses, ...bcf.currentTopics.map((x) => x.topicStatus)].filter(Boolean))],
      showList: () => { issues.detail = null; issues.emit(); },
    };

    // ---- the panel
    const panel = buildFieldPanel(st, host, ctx, actions, () => issues.emit(), () => bcf.selectedTopic ?? '');
    issues.field = {
      commands: panel.commands, filterCount: panel.filterCount, filterBody: panel.filterBody, notes: panel.notes, forms: panel.forms, groupBar: panel.groupBar,
      pinsRow: panel.pinsRow, tree: panel.tree, detail: panel.detail, treeHasFocus: panel.treeHasFocus, focusTree: panel.focusTree, order: panel.order,
    };
    issues.filter = (t) => st.isVisible(t);
    issues.filterKeep = (t) => st.compute().passing.has(t.guid);
    st.onChange(() => {
      issues.emit();
      scheduleSync();
    });
    onTypeWords(() => st.emit());

    // ---- the level follows the pin (design section 3): only issues that have a field block, never a manual level or one from a file
    const pinSeen = new WeakMap<BcfTopic, BcfPin | undefined>();
    let tracking = false;
    const followPins = (): void => {
      if (tracking) return;
      const model = app.loaded?.model ?? null;
      let changed = false;
      for (const t of bcf.topics as FieldTopic[]) {
        const had = pinSeen.has(t);
        const prev = pinSeen.get(t);
        pinSeen.set(t, t.pin);
        if (!had || prev === t.pin || !t.field || !t.pin) continue;
        const cur = t.field.level;
        if (cur?.source === 'manual' || cur?.source === 'import') continue;
        const lv = deriveLevel(model, { ...(cur ? { current: cur } : {}), ...(t.pin.elementGuid ? { elementGuid: t.pin.elementGuid } : {}), z: t.pin.position[2] });
        if (lv && (!cur || cur.name !== lv.name)) {
          t.field = { ...t.field, level: lv };
          changed = true;
        }
      }
      if (changed) {
        tracking = true;
        try {
          bcf.touch();
        } finally {
          tracking = false;
        }
      }
    };

    // ---- the pins layer
    const stage = app.canvas.parentElement ?? document.body;
    if (!document.getElementById('field-issues-overlay-style')) {
      const s = document.createElement('style');
      s.id = 'field-issues-overlay-style';
      s.textContent = LEGEND_CSS;
      document.head.appendChild(s);
    }
    const layer = new FieldPinLayer();
    app.renderer.scene.add(layer.object);
    const ring = new RelationRing();
    app.renderer.scene.add(ring.object);
    let ringRadius: number | null = null;
    const legendEl = document.createElement('div');
    legendEl.id = 'fi-legend';
    stage.appendChild(legendEl);
    const tip = document.createElement('div');
    tip.id = 'fi-pin-tip';
    stage.appendChild(tip);

    let layerOn = false;
    let drawn = 0;
    let hovered: string | null = null;
    let pinsKey = '';
    let styleKey = '';
    let legendKey = '';
    let queued = false;
    const scheduleSync = (): void => {
      if (queued) return;
      queued = true;
      queueMicrotask(() => {
        queued = false;
        syncPins();
      });
    };

    /** The radius around the reference pin of a "within N m" relation; gone when the filter clears. */
    function syncRing(c: ReturnType<FieldState['compute']>): void {
      const r = c.relation;
      const within = r?.relation.within;
      const on = !!r && within !== undefined && !!r.refPosition && bcf.drawerOpen && bcf.pinsVisible && (r.relation.fn === 'distance' || r.relation.fn === 'planDistance');
      const was = ring.visible;
      if (on) {
        ring.set(ifcToViewer(r!.refPosition!, bcf.shift), within!, r!.relation.fn === 'planDistance');
        ringRadius = within!;
      } else {
        ring.clear();
        ringRadius = null;
      }
      if (was !== ring.visible || on) app.renderer.markDirty();
    }

    function syncPins(): void {
      followPins();
      const c = st.compute();
      syncRing(c);
      const pinned = c.all.filter((t) => t.pin);
      // One representation at a time (issues/pinDisplay.ts): numbered SVG pins below the threshold, the points layer from it.
      // while an issue round plays, the pins its simulated statuses changed take the colour of the status (nothing is stored)
      let colours: ReadonlyMap<string, string> = c.pinColours;
      const sim = simLook();
      if (sim.size) {
        const m = new Map(c.pinColours);
        for (const [g, l] of sim) if (m.has(g)) m.set(g, l.colour);
        colours = m;
      }
      const plan = planPins(pinned.map((t) => t.guid), colours, { dim: st.dim });
      const enabled = bcf.drawerOpen && bcf.pinsVisible && pinned.length > 0;
      const wanted = enabled && plan.mode === 'points';
      const k1 = `${rev()}|${app.modelName}|${wanted}`;
      if (wanted && k1 !== pinsKey) {
        pinsKey = k1;
        const shift = bcf.shift;
        layer.set(pinned.map((t) => ({ guid: t.guid, position: ifcToViewer(t.pin!.position, shift) })));
        styleKey = '';
      }
      if (!wanted && layerOn) {
        pinsKey = '';
      }
      layerOn = wanted;
      layer.setVisible(wanted);
      const k2 = `${walkSim.rev}|${pinsKey}|${rev()}|${plan.mode}|${enabled}|${c.pinColours.size}|${JSON.stringify(st.rules)}|${c.query}|${JSON.stringify(st.colourBy)}|${[...st.hidden].join('\u0001')}|${st.dim}|${bcf.selectedTopic}`;
      if (k2 !== styleKey) {
        styleKey = k2;
        drawn = wanted ? layer.style(colours, { dimOthers: st.dim, skip: bcf.selectedTopic }) : 0;
        // The SVG pins take the colour of the legend, or are not drawn (points mode, hidden by a rule or the filter).
        bcf.pinPaint = !enabled ? null : plan.mode === 'svg' ? (t) => plan.svg.get(t.guid) ?? null : () => null;
        bcf.markup?.invalidate();
        app.renderer.markDirty();
      }
      renderLegend(enabled ? c.style.legend : []);
      if (!wanted && hovered) setHover(null, 0, 0);
    }

    function renderLegend(entries: LegendEntry[]): void {
      const key = JSON.stringify(entries);
      if (key === legendKey) return;
      legendKey = key;
      legendEl.textContent = '';
      legendEl.classList.toggle('on', entries.length > 0);
      if (!entries.length) return;
      const h = document.createElement('div');
      h.className = 'fi-lg-h';
      const by = st.colourBy;
      h.textContent = `Pins by ${colourLabel(by)}`;
      legendEl.appendChild(h);
      for (const e of entries) {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = e.hidden ? 'off' : '';
        b.setAttribute('data-legend', e.label);
        b.title = e.hidden ? 'Show these pins and rows (shift-click: show only this group)' : 'Hide these pins and rows (shift-click: show only this group)';
        const i = document.createElement('i');
        i.style.background = e.colour;
        b.append(i, document.createTextNode(`${e.label} ${e.count}`));
        b.addEventListener('click', (ev) => { if (ev.shiftKey) st.showOnly(e.label, entries.map((x) => x.label)); else st.toggleHidden(e.label); });
        legendEl.appendChild(b);
      }
    }

    // ---- hover label and click on a pin
    const canvas = app.canvas;
    const local = (e: PointerEvent): { x: number; y: number; w: number; h: number } => {
      const r = canvas.getBoundingClientRect();
      return { x: e.clientX - r.left, y: e.clientY - r.top, w: r.width, h: r.height };
    };
    function setHover(guid: string | null, x: number, y: number): void {
      hovered = guid;
      if (!guid) {
        tip.style.display = 'none';
        if (canvas.dataset['fiCursor']) {
          canvas.style.cursor = '';
          delete canvas.dataset['fiCursor'];
        }
        return;
      }
      const t = bcf.topic(guid);
      tip.textContent = t ? `${bcf.pinNumber(t)}. ${t.title}` : guid;
      // the record of the issue in its own system: the host only (this card is not clickable; the link is in the Properties panel)
      const rec = recordHost((t as FieldTopic | undefined)?.field?.links);
      if (rec) {
        const d = document.createElement('div');
        d.setAttribute('data-record-tip', '');
        d.style.cssText = 'font-size:11px;opacity:.75';
        d.textContent = `Record: ${rec}`;
        tip.appendChild(d);
      }
      // the first photo of the issue, when it has one (plugins/photos.ts)
      const photoSvc = t?.photos?.length ? app.services.get('photos') : undefined;
      if (t && photoSvc) {
        void photoSvc.thumb(t.guid).then((u) => {
          if (!u || hovered !== guid) return;
          const im = document.createElement('img');
          im.src = u;
          im.alt = 'First photo';
          im.setAttribute('data-photo-tip', '');
          im.style.cssText = 'display:block;width:140px;max-height:100px;object-fit:cover;border-radius:4px;margin-top:3px';
          tip.appendChild(im);
        });
      }
      const cr = canvas.getBoundingClientRect();
      const sr = stage.getBoundingClientRect();
      tip.style.display = 'block';
      tip.style.left = `${Math.min(cr.left - sr.left + x + 14, sr.width - 120)}px`;
      tip.style.top = `${Math.max(4, cr.top - sr.top + y - 30)}px`;
      if (!canvas.style.cursor) {
        canvas.style.cursor = 'pointer';
        canvas.dataset['fiCursor'] = '1';
      }
    }
    const pickAt = (e: PointerEvent): string | null => {
      if (!layerOn || bcf.markup?.placing) return null;
      const p = local(e);
      return layer.pick(p.x, p.y, app.renderer.camera, p.w, p.h);
    };
    canvas.addEventListener('pointermove', (e) => {
      if (!layerOn || e.buttons) {
        if (hovered) setHover(null, 0, 0);
        return;
      }
      const g = pickAt(e);
      if (g !== hovered) {
        const p = local(e);
        setHover(g, p.x, p.y);
      }
    });
    canvas.addEventListener('pointerleave', () => hovered && setHover(null, 0, 0));
    let down: { x: number; y: number } | null = null;
    canvas.addEventListener('pointerdown', (e) => {
      down = e.button === 0 ? { x: e.clientX, y: e.clientY } : null;
      if (hovered) setHover(null, 0, 0);
    }, true);
    canvas.addEventListener('pointerup', (e) => {
      const d = down;
      down = null;
      if (!d || e.button !== 0 || Math.hypot(e.clientX - d.x, e.clientY - d.y) > 5) return;
      const g = pickAt(e);
      if (!g) return;
      try {
        Object.defineProperty(e, 'button', { value: 2 }); // hide the click from the viewer's select handler, as the BCF pins do
      } catch {
        /* the event stays as is */
      }
      issues.openIssue(g);
    }, true);

    // ---- reactions
    bcf.onChange(scheduleSync);
    issues.onChange(scheduleSync);

    // ---- the issue sets in the Sets view
    const port: IssueSetsPort = {
      list: () => st.sets.map((s) => ({ name: s.name, query: s.query, count: s.guids.length })),
      apply: (i) => {
        if (st.applySet(i)) window.__xrayIssues?.open('issues');
      },
      selectAnchored: (i) => {
        const s = st.sets[i];
        if (!s) return 0;
        const model = app.loaded?.model;
        if (!model) return 0;
        const set = new Set(s.guids);
        const ids: ElementId[] = [];
        const seen = new Set<ElementId>();
        for (const t of topics()) {
          const g = t.pin?.elementGuid?.replace(/~\d+$/, '');
          const id = g ? model.byGlobalId.get(g) : undefined;
          if (set.has(t.guid) && id !== undefined && !seen.has(id)) {
            seen.add(id);
            ids.push(id);
          }
        }
        if (ids.length) host.select(ids, { frame: true });
        return ids.length;
      },
      reevaluate: () => void st.evaluateSets(),
      remove: (i) => void st.removeSet(i),
      onChange: (cb) => st.onSets(cb),
    };
    setsView()?.setIssueSets(port);

    /** The forms and the filter are in the list: leave an issue detail that is open. */
    const showList = (): void => {
      if (issues.detail?.kind === 'issue') {
        issues.detail = null;
        issues.emit();
      }
    };

    // ---- the overhead view: what it draws from
    let overheadView: OverheadView | null = null;
    const isPrivateColumn = (name: string): boolean => {
      const dot = name.indexOf('.');
      return dot > 0 && isPrivateProp(templates, name.slice(0, dot), name.slice(dot + 1));
    };
    /** The filter in words for a title block. A query that names a private property is not printed. */
    const filterWords = (c: ReturnType<FieldState['compute']>): string => {
      const parts: string[] = [];
      if (c.query) parts.push(c.query);
      if (st.hidden.size) parts.push(`legend hides ${[...st.hidden].join(', ')}`);
      for (const r of st.rules) parts.push(`pin rule: ${ruleText(r)}`);
      const text = parts.join('; ');
      const lower = text.toLowerCase();
      const priv = templates.some((t) => t.props.some((p) => (p.private === true || (p.kind === 'person' && p.private !== false)) && (lower.includes(`${t.name}.${p.name}`.toLowerCase()) || new RegExp(`\\b${p.name.toLowerCase().replace(/[^a-z0-9]/g, '')}\\b`).test(lower))));
      return priv ? 'Filtered (the filter uses private properties)' : text || 'No filter (all issues)';
    };
    function overheadSource(): OverheadSource | null {
      const model = app.loaded?.model;
      if (!model) return null;
      const c = st.compute();
      const sec = app.services.get('section')?.config.box;
      const box: OverheadSource['box'] = sec?.enabled && sec.min && sec.max ? [sec.min[0], sec.min[1], sec.min[2], sec.max[0], sec.max[1], sec.max[2]] : null;
      const colourBy = colourLabel(st.colourBy, c.table.columns().map((x) => x.name));
      return {
        modelName: app.modelName,
        scene: model,
        partition: app.services.get('partitions')?.runtime()?.current() ?? null,
        box,
        issues: (filter) => {
          if (filter) return { topics: c.all, colours: c.pinColours, legend: c.style.legend, legendBy: colourBy, filterText: filterWords(c) };
          const all = pinStyle(c.all, st.colourBy, new Set(), model);
          return { topics: c.all, colours: all.colours, legend: all.legend, legendBy: colourBy, filterText: 'Not applied' };
        },
        isPrivate: (s, p) => isPrivateProp(templates, s, p),
        people: st.tree.assignee,
        numberOf: (t) => bcf.pinNumber(t),
        georef: window.__xrayMap?.georef() ?? null,
        geoStatus: window.__xrayMap?.state().status ?? 'Location of the model',
        hulls: () => (app.loaded ? hullsOfMesh(app.loaded.geometry as unknown as MeshLike) : null),
        geometry: () => {
          const g = app.loaded?.geometry;
          const ix = g?.geometry.getIndex();
          return g && ix ? { position: g.geometry.getAttribute('position').array as Float32Array, normal: new Float32Array(0), index: ix.array as Uint32Array, ranges: g.ranges, vertexRanges: g.vertexRanges } : null;
        },
        // the plan the 4D tab built (field progress capture)
        progressPlan: () => getPlan(`4d:${app.modelName}`),
        // the photos of the issues as 1024 px flattened JPEGs: read only when an export asks for them
        photoShots: async (guids) => {
          const ph = app.services.get('photos');
          const out = new Map<string, import('../issues/overheadPhotos').PagePhoto[]>();
          if (!ph) return out;
          const { pagePhoto } = await import('../issues/overheadPhotos');
          for (const g of guids) {
            const pics = await ph.pictures(g, 1024);
            if (pics.length) out.set(g, pics.map((x) => pagePhoto(x.jpeg, x.width, x.height, x.caption, x.takenAt, x.lat, x.lon)));
          }
          return out;
        },
      };
    }

    // ---- the split screen: the plan beside the live 3D view, and the group bubbles of the 3D pins
    let splitCtl: SplitController | null = null;
    let svgHover: string | null = null;
    const shiftOf = (): Vec3 => bcf.shift;
    const pinViewer = (guid: string): Vec3 | null => {
      const t = bcf.topic(guid);
      return t?.pin ? ifcToViewer(t.pin.position, shiftOf()) : null;
    };
    const elementBox = (t: BcfTopic): Box6 | null => {
      const model = app.loaded?.model;
      const g = t.pin?.elementGuid?.replace(/~\d+$/, '');
      const id = model && g ? model.byGlobalId.get(g) : undefined;
      const b = id !== undefined ? model!.elements[id]?.bounds : undefined;
      return b ? ([b[0], b[1], b[2], b[3], b[4], b[5]] as Box6) : null;
    };
    /** Frame an issue in 3D: the topic's viewpoint when it has one, else the anchored element, else the pin point, at a sensible distance. */
    function frameIssue(guid: string): void {
      const t = bcf.topic(guid);
      if (!t?.pin || !app.loaded) return;
      if (t.viewpoints.some((v) => v.data)) { bcf.applyViewpoint(guid); return; }
      const f = framingBox(ifcToViewer(t.pin.position, shiftOf()), elementBox(t));
      requestFrame(app.renderer.camera, app.renderer.controls, boxFromTuple(f.box));
      app.renderer.markDirty();
    }
    stage.addEventListener('pointerover', (e) => {
      const g = (e.target as Element).closest?.('[data-bcf-pin]')?.getAttribute('data-bcf-pin') ?? null;
      if (g !== svgHover) { svgHover = g; pinOv.invalidate(); }
    });
    stage.addEventListener('pointerleave', () => { if (svgHover) { svgHover = null; pinOv.invalidate(); } });
    const pins3d = (): Pin3d[] => bcf.pinnedTopicsAll().map((t) => ({ guid: t.guid, n: bcf.pinNumber(t), pos: ifcToViewer(t.pin!.position, shiftOf()), colour: bcf.pinPaint?.(t)?.fill ?? '#2a6df4', title: t.title }));
    const pinOv: PinOverlay3d = new PinOverlay3d({
      stage,
      overlay: () => (app.loaded ? getOverlay(app) : null),
      pins: pins3d,
      selected: () => bcf.selectedTopic,
      hover: () => splitCtl?.hoverFromPlan() ?? svgHover ?? hovered,
      hide: (set) => { bcf.pinHide = set; bcf.markup?.invalidate(); },
      frame: (pins) => {
        if (!pins.length) return;
        const r = 1.2;
        const b: Box6 = [Infinity, Infinity, Infinity, -Infinity, -Infinity, -Infinity];
        for (const p of pins) { b[0] = Math.min(b[0], p.pos[0] - r); b[1] = Math.min(b[1], p.pos[1] - r); b[2] = Math.min(b[2], p.pos[2] - r); b[3] = Math.max(b[3], p.pos[0] + r); b[4] = Math.max(b[4], p.pos[1] + r); b[5] = Math.max(b[5], p.pos[2] + r); }
        requestFrame(app.renderer.camera, app.renderer.controls, boxFromTuple(b));
        app.renderer.markDirty();
      },
      pick: (g) => { bcf.select(g); frameIssue(g); },
      walk: () => {
        if (!walkSim.active) return null;
        const sh = shiftOf();
        const w = walkSim.walker;
        const toV = (x: number, y: number, up: number): Vec3 => [x - sh[0]!, up, -(y - sh[1]!)];
        const h = w ? (w.headingDeg * Math.PI) / 180 : 0;
        return {
          walker: w ? { pos: toV(w.x, w.y, w.floor + 0.9), ahead: toV(w.x + Math.sin(h) * 2, w.y + Math.cos(h) * 2, w.floor + 0.9) } : null,
          trail: walkSim.trail.slice(-160).map((p) => ({ pos: toV(p.x, p.y, (w?.floor ?? 0) + 0.05), a: trailAlpha(p.s, walkSim.walked) })),
          ticks: new Set([...simLook()].filter(([, l]) => l.tick).map(([g]) => g)),
        };
      },
    });
    attachPins = () => { if (app.loaded && bcf.markup) pinOv.attach(); };
    const splitHost: SplitHost = {
      stage,
      canvas: app.canvas,
      barHeight: STATUS_H,
      overhead: async () => (await api.overhead.open()),
      resized: () => { app.renderer.resize(); app.renderer.markDirty(); pinOv.invalidate(); },
      camera: () => {
        const cam = app.renderer.camera;
        cam.updateMatrixWorld();
        const e = cam.matrixWorld.elements;
        return { pos: [e[12]!, e[13]!, e[14]!], dir: [-e[8]!, -e[9]!, -e[10]!], up: [e[4]!, e[5]!, e[6]!], fov: cam.fov, aspect: cam.aspect };
      },
      shift: shiftOf,
      selected: () => bcf.selectedTopic,
      select: (g) => { bcf.select(g); },
      frame: frameIssue,
      onChange: (cb) => bcf.onChange(cb),
      hovered3d: () => svgHover ?? hovered,
      pinAt: pinViewer,
      floorY: (g) => {
        const t = bcf.topic(g) as FieldTopic | undefined;
        const el = t?.field?.level?.elevation;
        const pin = pinViewer(g);
        return typeof el === 'number' ? el - shiftOf()[2] : (pin ? pin[1] - 1 : 0);
      },
      moveCamera: (position, target) => {
        const cam = app.renderer.camera;
        (window as unknown as { __cinematic?: { cancelFlight?: () => void } }).__cinematic?.cancelFlight?.();
        cam.up.set(0, 1, 0);
        cam.position.set(position[0], position[1], position[2]);
        const ctl = app.renderer.controls;
        ctl.target.set(target[0], target[1], target[2]);
        const dist = Math.hypot(position[0] - target[0], position[1] - target[1], position[2] - target[2]);
        if (ctl.minDistance > dist) ctl.minDistance = dist * 0.5;
        if (ctl.maxDistance < dist) ctl.maxDistance = dist * 1.5;
        if (cam.far < dist * 3) { cam.far = dist * 3; cam.updateProjectionMatrix(); }
        ctl.update();
        app.renderer.markDirty();
      },
      marks: (on) => { pinOv.marks = on; },
      marksChanged: () => pinOv.invalidate(),
      holdPins: (on) => { bcf.setDrawerOpen(on); scheduleSync(); },
      storage,
      say,
    };

    // ---- issue rounds in animation scripts (issues/walkHost.ts): the viewer part of `walk to issue`, `examine issue` and the other issue statements
    let sizeMemo: { els: unknown; v: number } | null = null;
    setWalkHost(createWalkHost({
      stage,
      statusOf: (g) => bcf.topic(g)?.topicStatus ?? '',
      pinViewer,
      elementBox: (g) => { const t = bcf.topic(g); return t ? elementBox(t) : null; },
      floorY: splitHost.floorY,
      shift: shiftOf,
      camera: () => {
        const cam = app.renderer.camera;
        const t = app.renderer.controls.target;
        return { position: [cam.position.x, cam.position.y, cam.position.z], target: [t.x, t.y, t.z], fov: cam.fov, aspect: cam.aspect };
      },
      moveCamera: splitHost.moveCamera,
      viewpoint: (g) => { const c = bcf.viewpointCamera(g); return c ? { position: [c.position[0], c.position[1], c.position[2]], target: [c.target[0], c.target[1], c.target[2]] } : null; },
      selected: () => bcf.selectedTopic,
      select: (g) => bcf.select(g),
      holdPins: (on) => { bcf.setDrawerOpen(on); scheduleSync(); },
      marks: (on) => { pinOv.marks = on || !!splitCtl?.state.on; pinOv.invalidate(); },
      redraw3d: (pins = true) => { if (pins) scheduleSync(); pinOv.invalidate(); app.renderer.markDirty(); },
      overhead: () => overheadView,
      profile: () => app.services.get('partitions')?.runtime()?.current()?.profile ?? null,
      modelBounds: () => { const b = app.loaded?.geometry.totalBounds(); return b && !b.isEmpty() ? { min: [b.min.x, b.min.y, b.min.z], max: [b.max.x, b.max.y, b.max.z] } : null; },
      section: () => app.services.get('section') ?? null,
      modelSize: () => {
        const els = app.loaded?.model.elements;
        if (!els) return 50;
        if (sizeMemo?.els === els) return sizeMemo.v;
        let x0 = Infinity; let y0 = Infinity; let x1 = -Infinity; let y1 = -Infinity;
        for (const e of els) { const b = e.bounds; if (!b) continue; x0 = Math.min(x0, b[0]); y0 = Math.min(y0, b[2]); x1 = Math.max(x1, b[3]); y1 = Math.max(y1, b[5]); }
        const v = Number.isFinite(x0) ? Math.hypot(x1 - x0, y1 - y0) : 50;
        sizeMemo = { els, v };
        return v;
      },
      storeys: () => (app.loaded?.model.storeys ?? []).map((x) => ({ name: x.name, elevation: x.elevation })),
      issueLevels: () => st.compute().all.map((t) => ({ guid: t.guid, level: (t as FieldTopic).field?.level?.name ?? '' })),
    }));
    const issueSource = (): IssueSource => {
      const c = st.compute();
      let rows: Map<string, number> | null = null;
      return {
        list: () => c.all.map((t): IssueRef => ({
          guid: t.guid, number: bcf.pinNumber(t), title: t.title, type: typeLabel(t.topicType), status: t.topicStatus, priority: t.priority ?? '', level: (t as FieldTopic).field?.level?.name ?? '', elevation: (t as FieldTopic).field?.level?.elevation ?? null,
          x: t.pin?.position[0] ?? null, y: t.pin?.position[1] ?? null, z: t.pin?.position[2] ?? null,
        })),
        filter: (q) => {
          const r = applyFilter(c.table, q);
          return { guids: r.guids, ...(r.error ? { error: r.error.message } : {}) };
        },
        field: (g, col) => {
          rows ??= new Map(c.all.map((t, i) => [t.guid, i]));
          const i = rows.get(g);
          const acc = c.table.accessor(col);
          return i === undefined || !acc ? null : acc(i);
        },
        // the elements an issue is about: the selection of its viewpoints
        elements: (g) => {
          const t = c.all.find((x) => x.guid === g);
          const out: string[] = [];
          for (const vp of t?.viewpoints ?? []) for (const comp of vp.data?.selection ?? []) if (comp.ifcGuid && !out.includes(comp.ifcGuid)) out.push(comp.ifcGuid);
          return out;
        },
        startElevation: () => {
          const sel = bcf.selectedTopic ? (bcf.topic(bcf.selectedTopic) as FieldTopic | undefined) : undefined;
          return sel?.field?.level?.elevation ?? null;
        },
        // stairs, ramps and ladders (the plant models its ladders as IfcStair): the plan point of each, for walks between levels
        stairs: () => {
          const model = app.loaded?.model;
          if (!model) return [];
          const sh = shiftOf();
          const out: Array<{ x: number; y: number; name?: string }> = [];
          for (const e of model.elements) {
            if (!/^IfcStair(Flight)?$|^IfcRamp(Flight)?$/i.test(e.ifcClass)) continue;
            const b = e.bounds;
            out.push({ x: (b[0] + b[3]) / 2 + sh[0]!, y: -((b[2] + b[5]) / 2) + sh[1]!, name: e.name });
            if (out.length >= 200) break;
          }
          return out;
        },
        start: () => {
          const cam = app.renderer.camera;
          const p = viewerToPlan([cam.position.x, cam.position.y, cam.position.z], shiftOf());
          return [p[0], p[1]];
        },
      };
    };

    // ---- scripting
    const planDispatch = async (note?: string): Promise<void> => {
      const source = api.overhead.source();
      if (!source) { say('Load a model with issues first.'); return; }
      const { OlderPage, readSite } = await import('../dispatch/site');
      const { setConstraint, CONSTRAINT_SET, UPDATE_TOPIC_STATUS } = await import('../issues/updateWords');
      const { openDispatch } = await import('../dispatch/ui');
      const before = new Map<string, { status: string; reason: string }>();
      openDispatch({
        app, source, say, ...(note ? { note } : {}),
        readUpdates: async (files) => {
          const said: string[] = [];
          for (const f of files) {
            if (!/\.bcfzip$/i.test(f.name)) { said.push((await applyUpdates(f)) ?? `Nothing was read in from ${f.name}.`); continue; }
            // only a file that came back from a page: any other BCF would take the place of the issues
            try { await readSite(f.name, new Uint8Array(await f.arrayBuffer())); } catch (e) { if (!(e instanceof OlderPage)) { said.push(e instanceof Error ? e.message : `${f.name} cannot be read.`); continue; } }
            try { await bcf.load(f); said.push(bcf.status); } catch { said.push(`${f.name} cannot be read.`); }
          }
          st.invalidate();
          issues.emit();
          await planDispatch(said.join(' '));
        },
        goOn: (guid, on) => {
          const t = (bcf.currentTopics as FieldTopic[]).find((x) => x.guid === guid);
          if (!t) return;
          if (on) before.set(guid, { status: t.topicStatus, reason: String(t.field?.psets?.[CONSTRAINT_SET]?.['Reason'] ?? '') });
          const was = before.get(guid);
          setConstraint(t, on ? '' : was?.reason ?? '');
          bcf.setTopicStatus(guid, on ? UPDATE_TOPIC_STATUS.notdone : was?.status ?? t.topicStatus);
          bcf.touch();
          st.invalidate();
          issues.emit();
        },
      });
    };
    const api: NonNullable<Window['__xrayField']> = {
      state: st,
      panel,
      host,
      setFilter(pick, query) {
        st.filter = { pick: Object.fromEntries(Object.entries(pick).map(([k, v]) => [k, [...v]])), ...(query ? { query } : {}) };
        st.activeSet = null;
        st.emit();
      },
      clearFilter: () => st.clearFilter(),
      get filterText() {
        return st.compute().query;
      },
      group: (by) => st.setGroup(by),
      colour: (by) => st.setColour(by),
      hide: (l) => st.toggleHidden(l),
      legend: () => st.compute().style.legend,
      dim: (on) => st.setDim(on),
      visible: () => [...st.compute().visible],
      setFields: async (guids, fields) => (await runOp(app, 'issue.bulkUpdate', { ids: [...guids], fields }, 'ui')).ok,
      picked: () => { const set = st.picked; return st.compute().all.map((t) => t.guid).filter((g) => set.has(g)); },
      pick(guids, mode = 'replace') {
        if (mode === 'replace') st.setPicked(guids);
        else if (mode === 'add') st.setPicked([...st.picked, ...guids]);
        else if (mode === 'remove') { const drop = new Set(guids); st.setPicked([...st.picked].filter((g) => !drop.has(g))); }
        else for (const g of guids) st.togglePicked(g);
        issues.emit();
        return st.picked.size;
      },
      exportField: async (o) => { const m = await import('../issues/fieldExportUi'); m.openFieldExport({ app, field: api, say, ...(o ?? {}) }); },
      pinsShown: () => [...st.compute().pinColours.keys()],
      saveSet: (n) => st.saveSet(n),
      get sets() {
        return st.sets;
      },
      applySet: (name) => {
        const i = st.sets.findIndex((s) => s.name === name);
        return i >= 0 && st.applySet(i);
      },
      selectAnchored: () => st.selectAnchored(),
      quick: (q, place = 'none') => actions.quick(q, place),
      bulk: (b) => {
        const r = bulkTopics(ctx, b);
        if (r.topics.length) host.adopt(r.topics, []);
        locateLater(r.topics.map((t) => t.guid));
        host.record('issue.bulkCreate', bulkEventData(b.type, r, b.psets));
        return r;
      },
      createOn: (p) => {
        const r = createOnTopics(ctx, p);
        if (r.topics.length) host.adopt(r.topics, []);
        locateLater(r.topics.map((t) => t.guid));
        return { guids: r.topics.map((t) => t.guid), missing: r.missing, unplaced: r.unplaced };
      },
      openQuick: (o) => {
        const model = app.loaded?.model;
        const id = model?.byGlobalId.get(o.elementGuid.replace(/~\d+$/, ''));
        if (!model || id === undefined) return false;
        const el = model.elements[id]!;
        const type = o.type ?? 'Inspection';
        const title = o.title ?? titleOf(DEFAULT_TITLE_TEMPLATE, { type, name: el.name, tag: String(elementColumn(model, el, 'tag') ?? '') });
        host.select([id], { frame: false });
        showList();
        app.services.get('issues')?.open('issues');
        panel.openForm('quick', { type, title });
        return true;
      },
      openBulk: (gids) => {
        const model = app.loaded?.model;
        if (!model) return false;
        const ids = gids.map((g) => model.byGlobalId.get(g.replace(/~\d+$/, ''))).filter((x): x is ElementId => x !== undefined);
        if (!ids.length) return false;
        host.select(ids, { frame: false });
        showList();
        app.services.get('issues')?.open('issues');
        panel.openForm('bulk');
        return true;
      },
      filterAnchored: (gids) => {
        if (!gids.length) return 0;
        st.filter = { pick: { 'element.globalId': [...new Set(gids)] } };
        st.activeSet = null;
        st.emit();
        showList();
        app.services.get('issues')?.open('issues');
        return st.compute().filtered.length;
      },
      csv(download = false) {
        const c = st.compute();
        const text = issuesCsv(c.filtered.filter((t) => c.visible.has(t.guid)), templates, app.loaded?.model ?? null);
        if (download) {
          const a = document.createElement('a');
          a.href = URL.createObjectURL(new Blob([text], { type: 'text/csv' }));
          a.download = `field-issues-${displayModelName(app.modelName).replace(/[^\w.+-]+/g, "-")}.csv`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          setTimeout(() => URL.revokeObjectURL(a.href), 1000);
        }
        return text;
      },
      overhead: {
        async open(o) {
          if (!overheadView) {
            const m = await import('../issues/overheadUi');
            overheadView = m.createOverheadView({
              stage,
              source: overheadSource,
              ensurePartitions: async () => { await host.locator?.(); },
              propColumns: () => st.compute().table.columns().filter((c) => c.source === 'pset' && !isPrivateColumn(c.name)).map((c) => c.name),
              onChange: (cb) => st.onChange(cb),
              say,
              picked: () => api.picked(),
              pick: (g, m) => { api.pick(g, m); },
              selectIssue: (g) => { issues.openIssue(g, { apply: false }); },
              runExport: async (params, o = {}) => {
                // the operator writes through this port: the files are kept for the caller, and downloaded unless the caller says not to
                const files: WrittenFile[] = [];
                const io = captureIo(files, { since: o.since ?? null, ...(o.download === false ? {} : { save: (f) => downloadData(f.name, f.data as BlobPart, f.mime) }) });
                const r = await runOp(app, 'issues.overhead', params as never, 'ui', { io, ...(o.progress ? { progress: (_d: number, _t: number, what?: string) => { if (what) o.progress!(what); } } : {}), ...(o.signal ? { signal: o.signal } : {}) });
                return r.ok ? { ok: true, message: r.summary ?? '', files, value: (r.value ?? {}) as Record<string, unknown> } : { ok: false, message: r.error.message, files };
              },
              shots: {
                renderer: app.renderer as unknown as NonNullable<OverheadHost['shots']>['renderer'],
                shift: shiftOf,
                hideLayers: (on) => layer.setVisible(on ? false : layerOn),
                settle: () => { app.runSightlinesNow(); app.controller.settle(); const t = performance.now(); app.stepFrame(t); app.stepFrame(t + 16); },
                beginLook: (look) => {
                  const model = app.loaded?.model;
                  return model ? beginViewerLook(app, look, (g) => {
                    const e = bcf.topic(g)?.pin?.elementGuid?.replace(/~\d+$/, '');
                    const id = e ? model.byGlobalId.get(e) : undefined;
                    return id === undefined ? [] : [id];
                  }) : null;
                },
                cut: (y) => cutBelow(app, y),
                issueView: (g) => {
                  const t = bcf.topic(g);
                  const c = bcf.viewpointCamera(g);
                  return { camera: c ? { position: c.position, target: c.target, up: c.up, fov: c.fov } : null, element: t ? elementBox(t) : null, pin: pinViewer(g) };
                },
              },
              link: {
                active: () => !!splitCtl?.state.on,
                toggle: (on) => { void api.split.set(on); },
                pinPicked: (g) => splitCtl?.link.pinPicked(g),
                pinHover: (g) => splitCtl?.link.pinHover(g),
                lookFrom: (x, y) => splitCtl?.link.lookFrom(x, y),
                selected: () => bcf.selectedTopic,
              },
            });
          }
          overheadView.open(o ?? {});
          return overheadView;
        },
        get view() { return overheadView; },
        source: overheadSource,
        async renderPack(job, progress, signal) {
          const m = await import('../issues/overheadPack');
          const model = app.loaded?.model;
          if (!model) throw new Error('No model is loaded.');
          return m.renderPack(
            {
              renderer: app.renderer as unknown as NonNullable<OverheadHost['shots']>['renderer'],
              shift: shiftOf,
              hideLayers: (on) => layer.setVisible(on ? false : layerOn),
              settle: () => { app.runSightlinesNow(); app.controller.settle(); const t = performance.now(); app.stepFrame(t); app.stepFrame(t + 16); },
              cameraOf: (g) => { const c = bcf.viewpointCamera(g); return c ? { position: c.position, target: c.target, up: c.up, fov: c.fov } : null; },
              cut: (y) => cutBelow(app, y),
            },
            (look, elementsOf) => beginViewerLook(app, look, elementsOf),
            { elementIdOf: (g) => model.byGlobalId.get(g), boundsOf: (id) => model.elements[id]?.bounds },
            job,
            progress,
            signal,
          );
        },
      },
      split: {
        async set(on, ratio) {
          if (!splitCtl) {
            if (!on) return { on: false, ratio: 0.55, orientation: 'side' };
            const m = await import('../issues/splitUi');
            splitCtl = m.createSplit(splitHost);
          }
          return { ...(await splitCtl.set(on, ratio)) };
        },
        get state() { return splitCtl?.state ?? { on: false, ratio: 0.55, orientation: 'side' as const }; },
        get controller() { return splitCtl; },
        groups3d: () => pinOv.groups,
        frame: frameIssue,
        selected: () => bcf.selectedTopic,
      },
      walk: {
        issueSource,
        look: () => [...simLook()].map(([guid, l]) => ({ guid, ...l })),
        state: () => {
          if (!walkSim.active) return null;
          const w = walkSim.walker;
          return {
            walker: w ? { x: w.x, y: w.y, headingDeg: w.headingDeg } : null,
            walked: walkSim.walked,
            examining: walkSim.examining,
            closed: walkSim.statuses.closed,
            total: walkSim.statuses.total,
            text: walkSim.statuses.text,
            statuses: Object.fromEntries(walkSim.statuses.changedGuids().map((g) => [g, walkSim.statuses.statusOf(g) ?? ''])),
          };
        },
      },
      templates: () => templates,
      setTemplates: (t) => actions.setTemplates(t),
      importFile,
      get lastImport() {
        return lastImport;
      },
      set lastImport(v) {
        lastImport = v;
      },
      relation: {
        get active() { return st.compute().relation?.relation.fn ?? null; },
        get refGuid() { return st.compute().relation?.refGuid ?? null; },
        get ringOn() { return ring.visible; },
        get ringRadius() { return ringRadius; },
        distance: (g) => st.distanceOf(g),
      },
      relatedSearch(text) {
        const p = parseRelationPhrase(text);
        if (!p) return null;
        const table = st.compute().table;
        const model = host.model();
        for (const ref of [p.spec.ref, ...p.refAlts]) {
          try {
            const spec = { ...p.spec, ref };
            const r = relatedIssues(table, model, spec);
            const near = r.rows[0]?.distance;
            return {
              title: p.title.replace(p.spec.ref, ref), query: r.query, count: r.rows.length,
              sub: `${r.rows.length} issue${r.rows.length === 1 ? '' : 's'}${near !== null && near !== undefined ? `, nearest ${formatDistance(near)}` : ''}. Enter puts the query in the Issues filter: ${r.query}`,
              apply: () => { st.applyRelated(relationQuery(spec)); issues.detail = null; app.services.get('issues')?.open('issues'); issues.emit(); },
            };
          } catch { /* the reference does not resolve: try the next reading */ }
        }
        return null;
      },
      pins: {
        get count() {
          return layer.count;
        },
        get layerOn() {
          return layerOn;
        },
        get drawn() {
          return drawn;
        },
        alphaOf: (g) => layer.alphaOf(g),
        screenOf: (g) => {
          const r = canvas.getBoundingClientRect();
          return layer.screenOf(g, app.renderer.camera, r.width, r.height);
        },
        pick: (x, y) => {
          const r = canvas.getBoundingClientRect();
          return layer.pick(x, y, app.renderer.camera, r.width, r.height);
        },
        get hovered() {
          return hovered;
        },
      },
    };
    window.__xrayField = api;
    app.services.provide('field', api);

    registerAction({ id: 'field.quick', label: 'Issues: quick create a field issue', group: 'Panels', keys: [], description: 'Open the Issues tab with the quick create form', run: () => { window.__xrayIssues?.open('issues'); panel.openForm('quick'); } });
    registerAction({ id: 'issues.overhead', label: 'Issues: overhead view (plan of the pins)', group: 'Panels', keys: [], description: 'Open the overhead view: the pins on a plan seen from above, for a region, with SVG and HTML export', run: () => { app.services.get('issues')?.open('issues'); actions.openOverhead(); } });
    registerAction({ id: 'issues.split', label: 'Issues: overhead and 3D split screen', group: 'Panels', keys: [], description: 'Put the overhead plan beside the live 3D view, with the pins in both, a draggable divider and the 3D camera on the plan', run: () => { app.services.get('issues')?.open('issues'); actions.openSplit(); } });
    // ---- the "Plan & split" tool of the left strip: the plan of the pins alone, or beside the 3D view; the same two views the operators open
    const planOpen = (): boolean => !!splitCtl?.state.on || !!overheadView?.isOpen;
    const planOnly = async (): Promise<void> => {
      if (splitCtl?.state.on) await api.split.set(false);
      await api.overhead.open();
    };
    const planClose = async (): Promise<void> => {
      if (splitCtl?.state.on) await api.split.set(false);
      else overheadView?.close();
    };
    const planRun = (fn: () => Promise<unknown>, what: string): void => {
      void fn().catch((e: unknown) => say(`${what}: ${e instanceof Error ? e.message : String(e)}`));
      window.__xrayToolbar?.close();
    };
    const att = <T extends HTMLElement>(b: T, act: string): T => { b.setAttribute('data-act', act); return b; };
    registerTool({
      id: 'plan', label: 'Plan & split', title: 'The issue pins on a plan seen from above, alone or beside the 3D view (O)', icon: ICONS.plan, order: 85, drawerWidth: 260,
      available: () => true,
      isActive: () => planOpen(),
      panel: (box) => {
        box.append(
          note('The pins of the issues on a plan seen from above.'),
          row(att(button('Plan only', () => planRun(planOnly, 'Overhead view'), { primary: true, title: 'The plan over the 3D view' }), 'plan-only')),
          row(att(button('Split with 3D', () => planRun(() => api.split.set(true), 'Split screen'), { title: 'The plan beside the live 3D view: pins in both, selecting one frames it in 3D' }), 'plan-split')),
          row(att(button('Close the plan', () => planRun(planClose, 'Close'), { title: 'Back to the 3D view' }), 'plan-close')),
        );
      },
    });
    registerAction({ id: 'issues.plan', label: 'Issues: plan of the pins (toggle)', group: 'Panels', keys: ['o'], description: 'Open the plan of the issue pins over the 3D view, or close the plan or the split screen when it is up', run: () => { if (planOpen()) void planClose(); else void api.overhead.open().catch((e: unknown) => say(`Overhead view: ${e instanceof Error ? e.message : String(e)}`)); } });
    // Captions next to the 3D pins (Issues list menu, "Pin captions"): number, identifier, tags, title; never a person.
    bcf.pinCaption = (t) => {
      const spec = activeCaptions();
      if (!spec) return null;
      const text = captionText(t as FieldTopic, bcf.pinNumber(t), spec, { isPrivate: (s, p) => isPrivateProp(templates, s, p) });
      return text ? { text, rank: captionPriority({ open: !/closed|resolved/i.test(t.topicStatus ?? ''), ...(t.priority ? { priority: t.priority } : {}), n: bcf.pinNumber(t) }) } : null;
    };
    onCaptionPrefs(() => { bcf.markup?.invalidate(); app.renderer.markDirty(); });
    // Ctrl/Cmd/Shift-click on a pin of the 3D view or the plan toggles the issue in the picked set
    document.addEventListener('xray:pin-pick', (e) => { const d = (e as CustomEvent<{ guid: string; mode: 'toggle' }>).detail; if (d?.guid) api.pick([d.guid], d.mode); });
    registerAction({ id: 'issues.dispatchDialog', label: 'Issues: Plan who does what…', group: 'Panels', keys: [], description: 'Open the dispatch planner: share the issues the list shows out over people or zones, put each walk in order, and make a page for each', run: () => { void planDispatch(); } });
    registerAction({ id: 'issues.exportDialog', label: 'Issues: Export for the field…', group: 'Panels', keys: [], description: 'Open the dialog that makes an interactive HTML page or PDF sheets of the selected issues (or those the list shows, or those near an issue) for people on site', run: () => { void api.exportField(); } });
    registerAction({ id: 'field.bulk', label: 'Issues: bulk create on the selection', group: 'Panels', keys: [], description: 'Open the Issues tab with the bulk create form', run: () => { window.__xrayIssues?.open('issues'); panel.openForm('bulk'); } });
    // The bar shows the size of the selection (Bulk create): redraw the panel when it changes while the panel is up.
    let lastSel = '';
    selPoll = () => {
      if (!app.loaded || !window.__xrayIssues?.visible) return;
      const k = `${app.selection.length}:${app.selection[0] ?? ''}`;
      if (k === lastSel) return;
      lastSel = k;
      issues.emit();
    };
    scheduleSync();
  },

  afterFrame(): void {
    attachPins?.();
    selPoll?.();
  },

  onModel(): void {
    state?.loadSets();
    state?.invalidate();
    window.__xrayField?.state.emit();
  },
};
