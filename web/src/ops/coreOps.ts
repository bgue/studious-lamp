// Operators of the registry itself that no feature owns: `model.info`. Manifest here, implementation in `coreOpsImpl.ts`.
import { NO_PARAMS } from '../input/ops';
import type { AnyOp } from './types';

export const CORE_OPS: AnyOp[] = [
  {
    id: 'model.info', label: 'Model information', group: 'Model', version: 1, effect: 'read', needs: ['model'], undo: 'none', surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note',
    description: 'Files, element and storey counts and the IFC classes of the open model.',
    params: NO_PARAMS,
    result: { type: 'object', properties: { files: { type: 'array' }, elements: { type: 'integer' }, storeys: { type: 'array' }, classes: { type: 'object' } } },
    load: () => import('./coreOpsImpl').then((m) => m.modelInfo),
  },
] as AnyOp[];
