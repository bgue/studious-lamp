// Manifests of the section operators (docs/design/operators.md section 7). Implementations: `opsImpl.ts`.
import { NO_PARAMS } from '../input/ops';
import type { AnyOp, OpSchema } from '../ops/types';

const base: Pick<AnyOp, 'version' | 'params' | 'undo' | 'surfaces' | 'ledger' | 'replay'> = { version: 1, params: NO_PARAMS, undo: 'none', surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note' };
const load = (k: string) => (): Promise<never> => import('./opsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);

export const SECTION_OPS: AnyOp[] = [
  { ...base, id: 'section.fitSelection', label: 'Section box: fit to selection', group: 'Modes', effect: 'view', needs: ['viewer', 'model'], load: load('sectionFitSelection'), description: 'Fits the section box to the selection, else the model.' },
  { ...base, id: 'section.clear', label: 'Section: clear', group: 'Modes', effect: 'view', needs: ['viewer'], load: load('sectionClear'), description: 'Switches the section box and plane off.' },
];

export const VIEWS_OPS: AnyOp[] = [
  {
    ...base, id: 'views.save', label: 'Save view', group: 'Views', effect: 'write', needs: ['viewer', 'model'], ledger: 'domain', load: load('viewsSave'),
    description: 'Save the camera, cuts, modes, selection and hides as a named view.',
    params: { type: 'object', properties: { name: { type: 'string', maxLength: 200, 'x-private': true, description: 'Name of the view; the next free "View N" when empty.' } }, additionalProperties: false },
    surfaces: ['palette', 'mcp'],
  },
  { ...base, id: 'views.next', label: 'Next saved view', group: 'Views', effect: 'view', needs: ['viewer'], load: load('viewsNext'), surfaces: ['palette', 'mcp', 'script'] },
  { ...base, id: 'views.prev', label: 'Previous saved view', group: 'Views', effect: 'view', needs: ['viewer'], load: load('viewsPrev'), surfaces: ['palette', 'mcp', 'script'] },
];

export const MEASURE_OPS: AnyOp[] = [
  { ...base, id: 'measure.clear', label: 'Measure: clear measurements', group: 'Tools', effect: 'view', needs: ['viewer'], undo: 'own', load: load('measureClear') },
];

const FORMAT: OpSchema = { type: 'string', enum: ['2.1', '3.0'], description: 'BCF version; the one set in the BCF settings when empty (headless: 2.1).' };

export const BCF_OPS: AnyOp[] = [
  {
    ...base, id: 'bcf.create', label: 'Issues: new issue from the current view', group: 'BCF', effect: 'write', needs: ['viewer', 'model', 'issues'], ledger: 'domain', load: load('bcfCreate'),
    description: 'Opens the new issue dialog; with a title it makes the issue from the current view at once.',
    params: { type: 'object', properties: { title: { type: 'string', maxLength: 500, 'x-private': true, description: 'Title of the issue; the dialog opens when empty.' } }, additionalProperties: false },
    surfaces: ['palette', 'mcp'],
  },
  {
    ...base, id: 'bcf.export', label: 'BCF: export', group: 'BCF', effect: 'export', needs: ['issues'], load: load('bcfExport'),
    description: 'Writes the issues as a BCF file (a download in the viewer, a file under --out on the command line).',
    params: { type: 'object', properties: { version: FORMAT }, additionalProperties: false },
    surfaces: ['palette', 'cli', 'mcp', 'script'],
  },
  {
    ...base, id: 'bcf.clear', label: 'BCF: clear viewpoint', group: 'BCF', effect: 'view', needs: ['viewer', 'issues'], load: load('bcfClear'),
    description: 'Undoes what the applied viewpoint changed: hides, colours and clip planes.',
  },
];

export const CONFIG_OPS: AnyOp[] = [
  {
    ...base, id: 'config.reset', label: 'Configuration: reset to defaults', group: 'Settings', effect: 'destructive', needs: ['viewer'], ledger: 'run', load: load('configReset'),
    description: 'Put the configuration settings back to the defaults.', surfaces: ['palette'],
  },
];

export const PLUGIN_OPS: AnyOp[] = [...SECTION_OPS, ...VIEWS_OPS, ...MEASURE_OPS, ...BCF_OPS, ...CONFIG_OPS];
