// Manifests of the selection, visibility and camera operators (docs/design/operators.md section 7). Data only: the implementations are in
// `opsImpl.ts`, loaded on the first run. The key bindings are made by `bindOp` (ops/actionBridge.ts) in commands.ts and navigation.ts.

import type { AnyOp, OpManifest, OpParams, OpParamsSchema } from '../ops/types';

export const NO_PARAMS: OpParamsSchema = { type: 'object', properties: {}, additionalProperties: false };

const impl = <K extends string>(k: K) => (): Promise<never> => import('./opsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);

type Spec = Omit<OpManifest, 'params' | 'version' | 'load' | 'undo' | 'ledger' | 'replay' | 'surfaces'> & Partial<Pick<OpManifest, 'params' | 'undo' | 'surfaces'>> & { impl: string };

function mk(s: Spec): AnyOp {
  const { impl: name, ...rest } = s;
  return { version: 1, params: NO_PARAMS, undo: 'none', surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note', ...rest, load: impl(name) } as AnyOp;
}

export const SELECTION_OPS: AnyOp[] = [
  mk({ id: 'select.all', label: 'Select all visible', group: 'Selection', effect: 'view', needs: ['model'], impl: 'selectAll', description: 'Selects every element you have not hidden.' }),
  mk({ id: 'select.clear', label: 'Clear selection', group: 'Selection', effect: 'view', needs: [], impl: 'selectClear' }),
  mk({ id: 'select.invert', label: 'Invert selection', group: 'Selection', effect: 'view', needs: ['model'], impl: 'selectInvert' }),
  mk({ id: 'select.sameClass', label: 'Select all of the same class', group: 'Selection', effect: 'view', needs: ['model', 'selection'], impl: 'selectSameClass' }),
  mk({
    id: 'select.where', label: 'Select where...', group: 'Selection', effect: 'view', needs: ['model'], impl: 'selectWhere',
    description: 'Select the elements that match a criteria text such as class = \'IfcWall\' AND storey = \'EG\'.',
    params: {
      type: 'object',
      properties: {
        criteria: { type: 'string', format: 'criteria', maxLength: 2000, description: 'Criteria text of the query language (a SQL WHERE subset).' },
        mode: { type: 'string', enum: ['replace', 'add', 'remove'], default: 'replace', description: 'replace the selection, add to it, or remove from it.' },
      },
      required: ['criteria'],
      additionalProperties: false,
    },
  }),
];

export const VISIBILITY_OPS: AnyOp[] = [
  mk({ id: 'visibility.hide', label: 'Hide selected', group: 'Visibility', effect: 'view', needs: ['viewer', 'model', 'selection'], impl: 'visibilityHide' }),
  mk({ id: 'visibility.isolate', label: 'Hide everything not selected', group: 'Visibility', effect: 'view', needs: ['viewer', 'model', 'selection'], impl: 'visibilityIsolate' }),
  mk({ id: 'visibility.unhideAll', label: 'Unhide all', group: 'Visibility', effect: 'view', needs: ['viewer', 'model'], impl: 'visibilityUnhideAll', description: 'Clears the elements you hid. Pins stay.' }),
];

export const CAMERA_OPS: AnyOp[] = [
  mk({ id: 'view.frameAll', label: 'Frame all', group: 'Views', effect: 'view', needs: ['viewer', 'model'], impl: 'viewFrameAll' }),
  mk({ id: 'view.frameSelection', label: 'Frame selection', group: 'Views', effect: 'view', needs: ['viewer', 'model'], impl: 'viewFrameSelection' }),
  mk({
    id: 'view.projection', label: 'Toggle perspective / orthographic', group: 'Views', effect: 'view', needs: ['viewer', 'model'], impl: 'viewProjection',
    description: 'Orthographic is an approximation: a 2 degree field of view with the camera moved back.',
  }),
];

export const INPUT_OPS: AnyOp[] = [...SELECTION_OPS, ...VISIBILITY_OPS, ...CAMERA_OPS];
export type { OpParams };
