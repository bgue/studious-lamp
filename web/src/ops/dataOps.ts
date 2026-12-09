// Manifests of the data operators: they read the model (and the issues of a bcfzip) and need no viewer, so `xray run` runs them on the files
// on the command line. Quantities, distance, model summary by partition, sets export, issues summary, classification (rules only) and its
// export. Data only: the implementations are in `dataOpsImpl.ts` and `classifyOpsImpl.ts`, loaded on the first run.

import { NO_PARAMS } from '../input/ops';
import type { AnyOp, OpSchema } from './types';

const base = { version: 1, undo: 'none', surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note' } as const;
const data = (k: string) => (): Promise<never> => import('./dataOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const classify = (k: string) => (): Promise<never> => import('./classifyOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);

const QUANTITY_PARAMS: OpSchema = {
  type: 'object',
  properties: {
    by: { type: 'string', enum: ['class', 'storey', 'material', 'file', 'partition'], default: 'class', description: 'What to group the elements by.' },
    scheme: { type: 'string', maxLength: 80, description: 'With by = partition: the scheme id (storey, tagPrefix, xyCluster ...); the first scheme of the location path when empty.' },
    sum: { type: 'string', maxLength: 200, description: 'A property to add up, such as Qto_WallBaseQuantities.NetVolume, or bounds.volume for the volume of the bounding boxes.' },
    where: { type: 'string', format: 'criteria', maxLength: 2000, description: 'Only the elements that match this criteria text.' },
  },
  additionalProperties: false,
};

export const DATA_OPS: AnyOp[] = [
  {
    ...base, id: 'quantities.table', label: 'Quantities: count and sum by class, storey, material, file or partition', group: 'Data', effect: 'read', needs: ['model'], load: data('quantitiesTable'),
    description: 'A table of the elements by class, storey, material, file or partition cell, with the count and, when asked, the sum of a property. Returned as rows.',
    params: QUANTITY_PARAMS,
    result: { type: 'object', properties: { by: { type: 'string' }, rows: { type: 'array' }, total: { type: 'object' } } },
  },
  {
    ...base, id: 'quantities.export', label: 'Quantities: export as CSV', group: 'Data', effect: 'export', needs: ['model'], load: data('quantitiesExport'), surfaces: ['palette', 'cli', 'mcp', 'script'],
    description: 'The same table as quantities.table, written as quantities.csv (a download in the viewer, a file under --out on the command line).',
    params: QUANTITY_PARAMS,
  },
  {
    ...base, id: 'measure.distance', label: 'Measure: distance between two elements', group: 'Tools', effect: 'read', needs: ['model'], load: data('measureDistance'),
    description: 'The distance between two elements by GlobalId, from their bounding boxes: the gap (0 when they touch or overlap), the distance of the centres and its parts, in metres.',
    params: {
      type: 'object',
      properties: {
        a: { type: 'string', format: 'globalId', maxLength: 64, description: 'GlobalId of the first element.' },
        b: { type: 'string', format: 'globalId', maxLength: 64, description: 'GlobalId of the second element.' },
      },
      required: ['a', 'b'],
      additionalProperties: false,
    },
    result: { type: 'object', properties: { gap: { type: 'number' }, centres: { type: 'number' }, dx: { type: 'number' }, dy: { type: 'number' }, dz: { type: 'number' } } },
  },
  {
    ...base, id: 'model.summary', label: 'Model summary by partition', group: 'Model', effect: 'read', needs: ['model', 'partitions'], load: data('modelSummary'), surfaces: ['palette', 'cli', 'mcp', 'script'],
    description: 'The location schemes of the model (storeys, units, bays, chainage) with their cells and the number of elements in each. Computes the partitions on first use.',
    params: { type: 'object', properties: { scheme: { type: 'string', maxLength: 80, description: 'Only this scheme, with the three most common classes of each cell.' } }, additionalProperties: false },
    result: { type: 'object', properties: { profile: { type: 'string' }, schemes: { type: 'array' } } },
  },
  {
    ...base, id: 'sets.export', label: 'Sets: export a criteria set', group: 'Data', effect: 'export', needs: ['model'], load: data('setsExport'), surfaces: ['palette', 'cli', 'mcp', 'script'],
    description: 'Writes a selection set made from a criteria text as an xray-sets file (sets.json), ready to import in the Sets panel.',
    params: {
      type: 'object',
      properties: {
        name: { type: 'string', maxLength: 120, 'x-private': true, description: 'Name of the set.' },
        criteria: { type: 'string', format: 'criteria', maxLength: 2000, description: 'Criteria text of the query language.' },
        model: { type: 'string', maxLength: 80, description: 'The model name the sets file is for (the sample name, such as fzk-haus); "model" when empty.' },
      },
      required: ['name', 'criteria'],
      additionalProperties: false,
    },
  },
  {
    ...base, id: 'issues.summary', label: 'Issues: summary', group: 'BCF', effect: 'read', needs: ['issues'], load: data('issuesSummary'),
    description: 'The issues of the open BCF (or --issues file) counted by status, type and priority.',
    params: NO_PARAMS,
    result: { type: 'object', properties: { total: { type: 'integer' }, byStatus: { type: 'object' }, byType: { type: 'object' }, byPriority: { type: 'object' } } },
  },
  {
    ...base, id: 'classify.run', label: 'Classify by rules', group: 'Tools', effect: 'write', needs: ['model'], ledger: 'domain', load: classify('classifyRun'), surfaces: ['palette', 'cli', 'mcp'],
    description: 'Classifies the elements by discipline with the rules only (no decision model, no network) and counts the results. In the viewer it runs the classifier of the panel on the selection or all elements.',
    params: {
      type: 'object',
      properties: { scope: { type: 'string', enum: ['all', 'selection'], default: 'all', description: 'All elements, or the selection.' } },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { elements: { type: 'integer' }, byDiscipline: { type: 'object' }, needsReview: { type: 'integer' } } },
  },
  {
    ...base, id: 'classify.export', label: 'Classify: export results', group: 'Tools', effect: 'export', needs: ['model'], load: classify('classifyExport'), surfaces: ['palette', 'cli', 'mcp', 'script'],
    description: 'Classifies by rules and writes the results as classification.csv or classification.json (the viewer exports the results it holds).',
    params: {
      type: 'object',
      properties: {
        format: { type: 'string', enum: ['csv', 'json'], default: 'csv', description: 'File format.' },
        scope: { type: 'string', enum: ['all', 'selection'], default: 'all', description: 'All elements, or the selection.' },
      },
      additionalProperties: false,
    },
  },
] as AnyOp[];
