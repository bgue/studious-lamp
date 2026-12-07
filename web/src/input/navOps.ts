// Manifests of the camera step operators: zoom, the view history, the next and previous selected element, frame, and the focus regions
// (F6). All of them need the viewer: they move the camera or the keyboard focus. Data only: the implementations are in `navOpsImpl.ts`,
// loaded on the first run. The key bindings are made by `bindOp` in navigation.ts, keymap.ts and app.ts; hold keys (orbit, pan, fly) stay plain actions.

import type { AnyOp } from '../ops/types';
import { NO_PARAMS } from './ops';

const base = { version: 1, params: NO_PARAMS, undo: 'none', surfaces: ['palette', 'mcp', 'script'], ledger: 'never', replay: 'note', effect: 'view' } as const;
const impl = (k: string) => (): Promise<never> => import('./navOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);

const STEPS = { type: 'object', properties: { steps: { type: 'integer', minimum: 1, maximum: 20, default: 1, description: 'How many key presses to do.' } }, additionalProperties: false } as const;

export const NAV_OPS: AnyOp[] = [
  {
    ...base, id: 'nav.zoomIn', label: 'Zoom in', group: 'Navigation', needs: ['viewer', 'model'], load: impl('navZoomIn'), params: STEPS,
    description: 'Move 15 % closer to the camera target.',
    result: { type: 'object', properties: { steps: { type: 'integer' } } },
  },
  {
    ...base, id: 'nav.zoomOut', label: 'Zoom out', group: 'Navigation', needs: ['viewer', 'model'], load: impl('navZoomOut'), params: STEPS,
    description: 'Move 15 % further from the camera target.',
    result: { type: 'object', properties: { steps: { type: 'integer' } } },
  },
  {
    ...base, id: 'nav.historyBack', label: 'Previous view', group: 'Navigation', needs: ['viewer', 'model'], load: impl('navHistoryBack'),
    description: 'Return to the camera pose before the last view change. Up to 50 poses.',
    result: { type: 'object', properties: { moved: { type: 'boolean' } } },
  },
  {
    ...base, id: 'nav.historyForward', label: 'Next view', group: 'Navigation', needs: ['viewer', 'model'], load: impl('navHistoryForward'),
    description: 'Go forward again to the camera pose you stepped back from.',
    result: { type: 'object', properties: { moved: { type: 'boolean' } } },
  },
  {
    ...base, id: 'nav.nextSelected', label: 'Next selected element', group: 'Navigation', needs: ['viewer', 'model', 'selection'], load: impl('navNextSelected'),
    description: 'Fly the camera to each selected element in turn, without changing the selection.',
  },
  {
    ...base, id: 'nav.prevSelected', label: 'Previous selected element', group: 'Navigation', needs: ['viewer', 'model', 'selection'], load: impl('navPrevSelected'),
    description: 'Fly the camera to the previous selected element in the turn, without changing the selection.',
  },
  {
    ...base, id: 'view.frame', label: 'Frame selection (or all)', group: 'Views', needs: ['viewer', 'model'], load: impl('viewFrame'),
    description: 'Fly to the selection. With nothing selected, frame the whole model.',
    result: { type: 'object', properties: { framed: { type: 'string' } } },
  },
  {
    ...base, id: 'focus.nextRegion', label: 'Focus next region', group: 'Panels', needs: ['viewer'], load: impl('focusNext'), surfaces: ['palette'],
    description: 'Move keyboard focus to the next region: 3D view, left sidebar, right sidebar, top bar.',
    result: { type: 'object', properties: { region: { type: 'string' } } },
  },
  {
    ...base, id: 'focus.prevRegion', label: 'Focus previous region', group: 'Panels', needs: ['viewer'], load: impl('focusPrev'), surfaces: ['palette'],
    description: 'Move keyboard focus to the previous region.',
    result: { type: 'object', properties: { region: { type: 'string' } } },
  },
] as AnyOp[];
