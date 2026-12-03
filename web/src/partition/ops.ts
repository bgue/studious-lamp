// Manifests of the partition operators (docs/design/operators.md section 7, partitions.md section 7). Data only: the implementations are
// in `opsImpl.ts`, loaded on the first run.

import type { AnyOp, OpSchema } from '../ops/types';

const impl = (k: string) => (): Promise<never> => import('./opsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const KINDS: Array<string> = ['facility', 'storey', 'facilityPart', 'space', 'zone', 'system', 'tagPrefix', 'gridBay', 'chainage', 'elevationBand', 'xyCluster'];
const KIND_ITEMS: OpSchema = { type: 'string', enum: ['tagPrefix', 'xyCluster', 'elevationBand'] };

export const PARTITION_OPS: AnyOp[] = [
  {
    id: 'partition.compute', label: 'Partitions: compute location schemes', group: 'Partitions', version: 1, effect: 'write', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp'], ledger: 'run', replay: 'rerun',
    description: 'Divide the model by storey, unit, deck level, grid bay and chainage. Only the parameters you give change; the others stay as they were.',
    params: {
      type: 'object',
      properties: {
        profile: { type: 'string', enum: ['building', 'plant', 'linear'], description: 'Kind of model; detected when absent.' },
        clusterGap: { type: 'number', minimum: 0.5, maximum: 1000, 'x-unit': 'm', description: 'XY clusters: footprints nearer than this join (6 by default).' },
        seedMaxLength: { type: 'number', minimum: 1, maximum: 1000, 'x-unit': 'm', description: 'XY clusters: a footprint longer than this is not a seed (25 by default).' },
        chainageBin: { type: 'number', minimum: 1, maximum: 100000, 'x-unit': 'm', description: 'Chainage bin; chosen for at most 200 bins when absent.' },
        corridor: { type: 'number', minimum: 1, maximum: 100000, 'x-unit': 'm', description: 'Chainage: elements further from the alignment get no cell (50 by default).' },
        bandMinGap: { type: 'number', minimum: 0.1, maximum: 100, 'x-unit': 'm', description: 'Elevation bands: peaks nearer than this merge (1 by default).' },
        tagPattern: { type: 'string', maxLength: 200, description: 'Regular expression with a named group "unit" (and optionally "area") that confirms the tag prefix. Absent: keep the current one.' },
        off: { type: 'array', items: { type: 'string', enum: KINDS }, maxItems: 12, description: 'Scheme kinds to turn off.' },
        on: { type: 'array', items: KIND_ITEMS, maxItems: 3, description: 'Derived kinds to run although a file scheme covers their role.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { profile: { type: 'string' }, hash: { type: 'string' }, schemes: { type: 'array' }, skipped: { type: 'array' } } },
    load: impl('partitionCompute'),
  },
  {
    id: 'partition.locate', label: 'Partitions: where is it', group: 'Partitions', version: 1, effect: 'read', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note',
    description: 'The location path of an element, a point or a tag text. Computes the partitions on first use.',
    params: {
      type: 'object',
      properties: {
        globalId: { type: 'string', format: 'globalId', maxLength: 64, description: 'IFC GlobalId of an element.' },
        point: { type: 'array', items: { type: 'number' }, maxItems: 3, 'x-unit': 'm', description: 'x, y, z in IFC project coordinates.' },
        tag: { type: 'string', maxLength: 200, description: 'An engineering tag text.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { text: { type: 'string' }, entries: { type: 'array' } } },
    load: impl('partitionLocate'),
  },
  {
    id: 'partition.rename', label: 'Partitions: rename a cell', group: 'Partitions', version: 1, effect: 'write', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp'], ledger: 'run', replay: 'note',
    description: 'Give a cell of a scheme your own name. A name you gave survives every re-run.',
    params: {
      type: 'object',
      properties: {
        scheme: { type: 'string', maxLength: 80, description: 'Scheme id, such as xyCluster or tagPrefix.' },
        cell: { type: 'string', maxLength: 200, description: 'Cell key within the scheme (the registry refuses a parameter named key).' },
        name: { type: 'string', maxLength: 120, 'x-private': true, description: 'The new name.' },
      },
      required: ['scheme', 'cell', 'name'],
      additionalProperties: false,
    },
    load: impl('partitionRename'),
  },
] as AnyOp[];
