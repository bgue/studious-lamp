// Manifests of the cleanup, drawings, point cloud, concrete (rebar mapping) and classify operators that need the viewer: they work on the
// live scene, the camera or the browser's stored data. Data only: the implementations are in `toolOpsImpl.ts`, loaded on the first run.
// `classify.selection` also runs on the command line (rules only), with the implementation of `classify.run`.

import { NO_PARAMS } from '../input/ops';
import { getClassifyApi, getIdentity } from './featureApis';
import type { AnyOp, OpParamsSchema } from './types';

const base = { version: 1, params: NO_PARAMS, undo: 'none', surfaces: ['palette', 'mcp', 'script'], ledger: 'never', replay: 'note' } as const;
const impl = (k: string) => (): Promise<never> => import('./toolOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const inBrowser = (): boolean => typeof window !== 'undefined';

const STATE: OpParamsSchema = {
  type: 'object',
  properties: { state: { type: 'string', enum: ['on', 'off', 'toggle'], default: 'toggle', description: 'on, off or toggle.' } },
  additionalProperties: false,
};

export const TOOL_OPS: AnyOp[] = [
  // ---- cleanup
  {
    ...base, id: 'cleanup.preview', label: 'Cleanup: preview matches', group: 'Cleanup', effect: 'view', needs: ['viewer', 'model'], load: impl('cleanupPreview'),
    description: 'Tints the elements that match the cleanup rules and frames them, without hiding anything.',
    result: { type: 'object', properties: { matches: { type: 'integer' } } },
  },
  {
    ...base, id: 'cleanup.hide', label: 'Cleanup: hide matches', group: 'Cleanup', effect: 'view', needs: ['viewer', 'model'], ledger: 'domain', load: impl('cleanupHide'),
    description: 'Hides the elements that match the cleanup rules. "Cleanup: restore hidden" brings them back. The cleanup records its own ledger event.',
    result: { type: 'object', properties: { matches: { type: 'integer' } } },
  },
  {
    ...base, id: 'cleanup.restore', label: 'Cleanup: restore hidden', group: 'Cleanup', effect: 'view', needs: ['viewer', 'model'], ledger: 'domain', load: impl('cleanupRestore'),
    description: 'Shows again the elements that cleanup hid (the ones you hid by hand stay hidden).',
    result: { type: 'object', properties: { restored: { type: 'integer' } } },
  },

  // ---- drawings
  {
    ...base, id: 'markup.new', label: 'Drawings: draw on the current view', group: 'Markup', effect: 'write', needs: ['viewer', 'model'], ledger: 'run', surfaces: ['palette', 'mcp'], load: impl('markupNew'),
    description: 'Starts a set of drawings on the current view (the view is captured, the drawing tools open).',
    params: { type: 'object', properties: { title: { type: 'string', maxLength: 200, 'x-private': true, description: 'Title of the set; the next free one when empty.' } }, additionalProperties: false },
    result: { type: 'object', properties: { markups: { type: 'integer' } } },
  },
  {
    ...base, id: 'markup.json', label: 'Drawings: export JSON of all views with drawings', group: 'Markup', effect: 'export', needs: ['viewer', 'model'], load: impl('markupJson'),
    description: 'Downloads the views that have drawings, with the drawings, as one JSON file. Viewer only: the views live in the browser.',
    result: { type: 'object', properties: { sets: { type: 'integer' }, bytes: { type: 'integer' } } },
  },
  {
    ...base, id: 'markup.pdf', label: 'Drawings: export PDF of all views with drawings', group: 'Markup', effect: 'export', needs: ['viewer', 'model'], load: impl('markupPdf'),
    description: 'Downloads a PDF of the views that have drawings: the clean view, the marked view and a table. Viewer only: it draws the views.',
    result: { type: 'object', properties: { bytes: { type: 'integer' } } },
  },

  // ---- point cloud
  {
    ...base, id: 'pointcloud.deviation', label: 'Point cloud: compute deviation', group: 'Point cloud', effect: 'view', needs: ['viewer', 'model', 'geometry'], load: impl('pointcloudDeviation'),
    description: 'Measures the distance of the point cloud to the model for a sample of the points and colours them by band. Needs an open point cloud.',
    result: { type: 'object', properties: { sampled: { type: 'integer' }, related: { type: 'integer' }, unrelated: { type: 'integer' } } },
  },
  {
    ...base, id: 'pointcloud.refine', label: 'Point cloud: refine alignment (ICP)', group: 'Point cloud', effect: 'view', needs: ['viewer', 'model', 'geometry'], load: impl('pointcloudRefine'),
    description: 'Refines the alignment of the point cloud to the model with ICP. The alignment can be undone in the point cloud panel. Needs an open point cloud.',
  },

  // ---- concrete: rebar mapping
  {
    ...base, id: 'identity.export', label: 'Concrete: export for rebar mapping…', group: 'Tools', effect: 'export', needs: ['viewer', 'model'], load: impl('identityExport'),
    description: 'Writes the IFC with element ids and the concrete sets, and the sidecar manifest, for the rebar tool. Without parameters the export dialog opens and shows the pre-export checks. '
      + 'Viewer only: the ids come from the geometry and the IFC is written in the browser.',
    params: { type: 'object', properties: { confirmFindings: { type: 'boolean', description: 'Export now. True also confirms the pre-export findings that need it; false refuses when there are some. The dialog opens when absent.' } }, additionalProperties: false },
    poll: () => (inBrowser() && (getIdentity()?.concreteCount() ?? 0) === 0 ? 'No element has a concrete role yet. Classify with the Concrete switch on first.' : null),
    result: { type: 'object', properties: { exportId: { type: 'string' }, elements: { type: 'integer' }, files: { type: 'array' } } },
  },
  {
    ...base, id: 'identity.import', label: 'Concrete: import rebar mapping…', group: 'Tools', effect: 'write', needs: ['viewer', 'model'], ledger: 'run', surfaces: ['palette', 'mcp'], load: impl('identityImport'),
    description: 'Reads the rebar details that came back (a CSV with the columns Uid, DetailRef and ExportId) and shows the coverage; the status is kept per element. Without a file the import dialog opens, which also reads a returned IFC.',
    params: {
      type: 'object',
      properties: {
        file: { type: 'object', format: 'file', description: 'The CSV that came back. The dialog opens when absent.' },
        manifest: { type: 'object', format: 'file', description: 'The manifest (.xray-concrete.json) of the export; the last export of this session when absent.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { counts: { type: 'object' } } },
  },

  // ---- classify
  {
    ...base, id: 'classify.selection', label: 'Classify: selection', group: 'Tools', effect: 'write', needs: ['model'], ledger: 'domain', surfaces: ['palette', 'cli', 'mcp'], load: impl('classifySelection'),
    description: 'Classifies the selected elements by discipline. In the viewer it runs the classifier of the panel; on the command line it uses the rules only (no decision model, no network) on the --select elements.',
    result: { type: 'object', properties: { elements: { type: 'integer' }, byDiscipline: { type: 'object' }, needsReview: { type: 'integer' } } },
  },
  {
    ...base, id: 'classify.colour', label: 'Classify: colour by discipline', group: 'Tools', effect: 'view', needs: ['viewer', 'model'], load: impl('classifyColour'), params: STATE,
    description: 'Colours the elements by their discipline, or puts the colours back.',
    result: { type: 'object', properties: { on: { type: 'boolean' } } },
    poll: () => (inBrowser() && !getClassifyApi() ? 'The classifier is not available.' : null),
  },
  {
    ...base, id: 'classify.epdList', label: 'Classify: list EPDs and links', group: 'Tools', effect: 'read', needs: ['viewer', 'model'], load: impl('classifyEpdList'),
    description: 'Lists the EPD library of the model (id, programme, name, URL, declared unit, GWP A1-A3, valid until, note) and the links: by Material facet code, by set and per element (counts). Reads only; nothing is looked up on the network.',
    result: { type: 'object', properties: { epds: { type: 'array' }, materials: { type: 'object' }, sets: { type: 'array' }, elementLinks: { type: 'integer' } } },
    poll: () => (inBrowser() && !getClassifyApi() ? 'The classifier is not available.' : null),
  },
  {
    ...base, id: 'classify.epdLink', label: 'Classify: link an EPD', group: 'Tools', effect: 'write', needs: ['viewer', 'model'], surfaces: ['palette', 'mcp'], load: impl('classifyEpdLink'),
    description: 'Links an EPD of the library: to a Material facet code (all elements of that material share it), to the selected elements as a named set, or to the selected elements one by one (per-element override). An empty "epd" removes the link. The order of precedence is element, then set, then material.',
    params: {
      type: 'object',
      properties: {
        level: { type: 'string', enum: ['material', 'set', 'element'], description: 'Where to link.' },
        epd: { type: 'string', maxLength: 200, description: 'The id of the EPD in the library. Empty removes the link.' },
        material: { type: 'string', maxLength: 80, description: 'With level material: the Material facet code, for example CONCRETE. Defaults to the material of the first selected element.' },
        name: { type: 'string', maxLength: 60, 'x-private': true, description: 'With level set: the name of the set.' },
      },
      required: ['level'],
      additionalProperties: false,
    },
    result: { type: 'object', properties: { level: { type: 'string' }, elements: { type: 'integer' } } },
    poll: () => (inBrowser() && !getClassifyApi() ? 'The classifier is not available.' : null),
  },
  {
    ...base, id: 'classify.epdImport', label: 'Classify: import EPD library…', group: 'Tools', effect: 'write', needs: ['viewer', 'model'], ledger: 'run', surfaces: ['palette', 'mcp'], load: impl('classifyEpdImport'),
    description: 'Reads EPDs from a JSON file (an export of the library, or a list) or a CSV file (columns Id, Programme, Name, Url, DeclaredUnit, GwpA1A3, ValidUntil, Note) into the library of the model. An EPD with the same id is replaced. The file is read from disk; nothing is fetched from a registry.',
    params: { type: 'object', properties: { file: { type: 'object', format: 'file', description: 'The .json or .csv file.' } }, required: ['file'], additionalProperties: false },
    result: { type: 'object', properties: { imported: { type: 'integer' }, problems: { type: 'integer' } } },
    poll: () => (inBrowser() && !getClassifyApi() ? 'The classifier is not available.' : null),
  },
  {
    ...base, id: 'classify.decisions.export', label: 'Classify: export decisions (.xrd.json)', group: 'Tools', effect: 'export', needs: ['viewer'], load: impl('classifyDecisionsExport'),
    description: 'Saves the decisions made on the open review package as a decisions file. Viewer only: the decisions are the ones made in this browser, so there are none on the command line. The reviewer name is left out.',
    poll: () => (inBrowser() && !getClassifyApi()?.package.state() ? 'No review package is open: open a .xrc.json package and review it first.' : null),
    result: { type: 'object', properties: { file: { type: 'string' }, bytes: { type: 'integer' } } },
  },
] as AnyOp[];
