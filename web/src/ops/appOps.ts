// Manifests of the fifth tranche of viewer actions that moved onto the registry: BCF import, the classifier's all/review/stop,
// the penetration check, the point cloud, sheets, saved views, the revision walk, fly-through keyframes and the hover card.
// `bcf.open` runs on the command line too (it reads the topics of a .bcf or .bcfzip and counts them), and so do `classify.all` and
// `classify.review` (the rules of the classifier only). The rest need the viewer. Data only: the implementations are in `appOpsImpl.ts`,
// loaded on the first run. The camera steps and the focus regions are in `input/navOps.ts`.

import { NO_PARAMS } from '../input/ops';
import { getClassifyApi, getPenetrations, getPointCloud } from './featureApis';
import type { AnyOp, OpParamsSchema } from './types';

const base = { version: 1, params: NO_PARAMS, undo: 'none', surfaces: ['palette', 'mcp', 'script'], ledger: 'never', replay: 'note' } as const;
const impl = (k: string) => (): Promise<never> => import('./appOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const inBrowser = (): boolean => typeof window !== 'undefined';

const STATE: OpParamsSchema = {
  type: 'object',
  properties: { state: { type: 'string', enum: ['on', 'off', 'toggle'], default: 'toggle', description: 'on, off or toggle.' } },
  additionalProperties: false,
};

const PDF_FILE: OpParamsSchema = {
  type: 'object',
  properties: { file: { type: 'object', format: 'file', description: 'The PDF drawing. The file picker opens when absent.' } },
  additionalProperties: false,
};

export const APP_OPS: AnyOp[] = [
  // ---- BCF
  {
    ...base, id: 'bcf.open', label: 'BCF: open file', group: 'BCF', effect: 'write', needs: [], ledger: 'run', surfaces: ['palette', 'cli', 'mcp'], load: impl('bcfOpen'),
    description: 'Opens a BCF file (.bcf, .bcfzip, version 2.1 or 3.0). In the viewer, without a file, the Issues drawer opens with the file picker; with a file the topics replace the loaded ones, or join them with merge. '
      + 'On the command line it reads the topics, comments and viewpoints of the file and reports the counts; when issues are given with --issues the topics are added to that list for the run (nothing is written).',
    params: {
      type: 'object',
      properties: {
        file: { type: 'object', format: 'file', description: 'The BCF file, .bcf or .bcfzip. The file picker opens when absent (viewer only). On the command line: --param file=path/to/issues.bcfzip.' },
        merge: { type: 'boolean', default: false, description: 'Keep the issues that are open and add the file to them; false replaces the list (a topic with the same id is replaced either way).' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { version: { type: 'string' }, topics: { type: 'integer' }, comments: { type: 'integer' }, viewpoints: { type: 'integer' }, warnings: { type: 'integer' }, merged: { type: 'boolean' }, stored: { type: 'boolean' } } },
  },

  // ---- classify
  {
    ...base, id: 'classify.all', label: 'Classify: all elements', group: 'Tools', effect: 'write', needs: ['model'], ledger: 'domain', surfaces: ['palette', 'cli', 'mcp'], load: impl('classifyAll'),
    description: 'Classifies all elements by discipline. In the viewer it runs the classifier of the panel; on the command line it uses the rules only (no decision model, no network).',
    result: { type: 'object', properties: { elements: { type: 'integer' }, byDiscipline: { type: 'object' }, needsReview: { type: 'integer' } } },
  },
  {
    ...base, id: 'classify.review', label: 'Classify: select elements that need review', group: 'Tools', effect: 'view', needs: ['model'], surfaces: ['palette', 'cli', 'mcp', 'script'], load: impl('classifyReview'),
    description: 'Selects every element whose classification needs review (a low confidence, a small margin or a failed check). In the viewer it uses the results the panel holds; on the command line it classifies by the rules first and the selection lives for the run.',
    result: { type: 'object', properties: { selected: { type: 'integer' } } },
    poll: () => (inBrowser() && !getClassifyApi() ? 'The classifier is not available.' : null),
  },
  {
    ...base, id: 'classify.stop', label: 'Classify: stop', group: 'Tools', effect: 'view', needs: ['viewer'], load: impl('classifyStop'),
    description: 'Stops the classification that runs, after the requests in flight.',
    poll: () => (inBrowser() && !getClassifyApi() ? 'The classifier is not available.' : null),
  },

  // ---- penetrations
  {
    ...base, id: 'penetrations.analyse', label: 'Penetrations: analyse', group: 'Tools', effect: 'view', needs: ['viewer', 'model', 'geometry'], load: impl('penetrationsAnalyse'),
    description: 'Runs the penetration analysis again with the scope and marker settings of the panel (or the ones you give) and fills the panel. Needs the geometry of the model, so it does not run headless.',
    params: {
      type: 'object',
      properties: { scope: { type: 'string', enum: ['focus classes', 'focus only'], description: 'Which elements to test as passing through; the setting of the panel when absent.' }, markers: { type: 'boolean', description: 'Draw the markers; the setting of the panel when absent.' } },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { total: { type: 'integer' }, opening: { type: 'integer' }, none: { type: 'integer' }, unknown: { type: 'integer' } } },
    poll: () => (inBrowser() && !getPenetrations() ? 'The penetrations tool is not available.' : null),
  },

  // ---- point cloud
  {
    ...base, id: 'pointcloud.open', label: 'Point cloud: open file', group: 'Point cloud', effect: 'view', needs: ['viewer'], load: impl('pointcloudOpen'),
    description: 'Opens a point cloud (.ply, .pcd, .xyz, .pts, .txt, .las or .e57) over the model. Without a file the file picker opens. The cloud lives in this session; it is not stored.',
    params: { type: 'object', properties: { file: { type: 'object', format: 'file', description: 'The point cloud file. The file picker opens when absent.' } }, additionalProperties: false },
    result: { type: 'object', properties: { points: { type: 'integer' } } },
    poll: () => (inBrowser() && !getPointCloud() ? 'The point cloud tool is not available.' : null),
  },
  {
    ...base, id: 'pointcloud.toggle', label: 'Point cloud: show / hide', group: 'Point cloud', effect: 'view', needs: ['viewer'], load: impl('pointcloudToggle'), params: STATE,
    description: 'Shows or hides the point cloud.',
    result: { type: 'object', properties: { visible: { type: 'boolean' } } },
    poll: () => (inBrowser() && !getPointCloud() ? 'The point cloud tool is not available.' : null),
  },

  // ---- sheets
  {
    ...base, id: 'sheets.open', label: 'Sheets: open a PDF', group: 'Markup', effect: 'write', needs: ['viewer', 'model'], ledger: 'run', surfaces: ['palette', 'mcp'], load: impl('sheetsOpen'), params: PDF_FILE,
    description: 'Open a PDF drawing as sheets (the model stays loaded)',
    result: { type: 'object', properties: { pages: { type: 'integer' }, existing: { type: 'boolean' } } },
  },
  {
    ...base, id: 'sheets.list', label: 'Views: show the sheet pages', group: 'Panels', effect: 'view', needs: ['viewer'], load: impl('sheetsList'),
    description: 'Open the Views tab on the filter On sheets',
  },
  {
    ...base, id: 'sheets.back', label: 'Sheets: back to the model', group: 'Markup', effect: 'view', needs: ['viewer'], load: impl('sheetsBack'),
    description: 'Close the sheet view and return to the 3D model',
  },

  // ---- saved views, revision, fly-through, hover
  {
    ...base, id: 'views.play', label: 'Play saved views', group: 'Views', effect: 'view', needs: ['viewer'], load: impl('viewsPlay'),
    description: 'Plays the saved views one after the other, or stops them when they play. With state on it only starts, with off it only stops.',
    params: {
      type: 'object',
      properties: {
        state: { type: 'string', enum: ['on', 'off', 'toggle'], default: 'toggle', description: 'on, off or toggle.' },
        dwellMs: { type: 'integer', minimum: 500, maximum: 60000, 'x-unit': 'ms', description: 'How long each view stays; the last setting when absent.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { playing: { type: 'boolean' } } },
  },
  {
    ...base, id: 'revision.walk', label: 'Revision: review changes (walk)', group: 'Tools', effect: 'write', needs: ['viewer', 'model'], ledger: 'run', surfaces: ['palette', 'mcp'], load: impl('revisionWalk'),
    description: 'Open the revision walk: confirm what changed between an earlier model and this one. It opens the walk that is open, resumes the stored one, starts the one the banner offers, or asks for an earlier model (revision.compare).',
  },
  {
    ...base, id: 'flythrough.add', label: 'Add fly-through keyframe', group: 'Views', effect: 'write', needs: ['viewer', 'model'], ledger: 'run', surfaces: ['palette', 'mcp'], load: impl('flythroughAdd'),
    description: 'Add the current view as a keyframe at the end of the active fly-through.',
    params: { type: 'object', properties: { name: { type: 'string', maxLength: 120, 'x-private': true, description: 'Name of the keyframe; the next free "Keyframe n" when empty.' } }, additionalProperties: false },
    result: { type: 'object', properties: { keyframe: { type: 'integer' }, keyframes: { type: 'integer' } } },
  },
  {
    ...base, id: 'hover.toggle', label: 'Toggle hover info', group: 'Modes', effect: 'view', needs: ['viewer'], load: impl('hoverToggle'), params: STATE,
    description: 'Show or hide the element card that appears when the pointer rests on an element.',
    result: { type: 'object', properties: { on: { type: 'boolean' } } },
  },
] as AnyOp[];
