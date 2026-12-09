// Manifests of the toggles and cycles of the viewer: x-ray, the section box and plane, clearance colouring, the peelback and behind-only
// modes, the imaging style, and the storey steps. All `view` operators that need the viewer. Data only: the implementations are in
// `modeOpsImpl.ts`, loaded on the first run. The keys stay with their XrayActions (made by `bindOp` in the plugins).

import { NO_PARAMS } from '../input/ops';
import type { AnyOp, OpParamsSchema } from './types';

const base = { version: 1, params: NO_PARAMS, undo: 'none', surfaces: ['palette', 'mcp', 'script'], ledger: 'never', replay: 'note', effect: 'view' } as const;
const impl = (k: string) => (): Promise<never> => import('./modeOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);

const STATE: OpParamsSchema = {
  type: 'object',
  properties: { state: { type: 'string', enum: ['on', 'off', 'toggle'], default: 'toggle', description: 'on, off or toggle.' } },
  additionalProperties: false,
};
const TOGGLE_RESULT = { type: 'object', properties: { on: { type: 'boolean' } } } as const;

export const MODE_OPS: AnyOp[] = [
  {
    ...base, id: 'xray.toggle', label: 'Toggle x-ray', group: 'Visibility', needs: ['viewer'], load: impl('xrayToggle'), params: STATE, result: TOGGLE_RESULT,
    description: 'Switches the x-ray look (ghosts for what is in the way of the focus) on or off.',
  },
  {
    ...base, id: 'section.toggleBox', label: 'Section box: toggle', group: 'Modes', needs: ['viewer'], load: impl('sectionToggleBox'), params: STATE, result: TOGGLE_RESULT,
    description: 'Switches the section box on (fitting it to the selection or the model when it has none yet) or off.',
  },
  {
    ...base, id: 'section.togglePlane', label: 'Section plane: toggle', group: 'Modes', needs: ['viewer'], load: impl('sectionTogglePlane'), params: STATE, result: TOGGLE_RESULT,
    description: 'Switches the section plane on or off.',
  },
  {
    ...base, id: 'clearance.toggle', label: 'Clearance: toggle colouring', group: 'Tools', needs: ['viewer'], load: impl('clearanceToggle'), params: STATE, result: TOGGLE_RESULT,
    description: 'Switches the clearance colouring (context elements by distance to the focus: clash, tight, ok) on or off.',
  },
  {
    ...base, id: 'mode.behind', label: 'Behind-only view', group: 'Modes', needs: ['viewer'], load: impl('modeBehind'), params: STATE, result: TOGGLE_RESULT,
    description: 'Switches the behind-only view on or off: only what lies behind the cut plane is drawn.',
  },
  {
    ...base, id: 'mode.behind.cycleTreatment', label: 'Behind-only: next front treatment', group: 'Modes', needs: ['viewer'], load: impl('modeBehindCycle'),
    description: 'Steps the treatment of what is in front of the cut plane: cut, ghost, or cut + cap. With a treatment given, sets it.',
    params: { type: 'object', properties: { treatment: { type: 'string', enum: ['cut', 'ghost', 'cut + cap'], description: 'The treatment to set; the next one when absent.' } }, additionalProperties: false },
    result: { type: 'object', properties: { treatment: { type: 'string' } } },
  },
  {
    ...base, id: 'mode.peel', label: 'Partial peelback', group: 'Modes', needs: ['viewer'], load: impl('modePeel'), params: STATE, result: TOGGLE_RESULT,
    description: 'Switches the partial peelback on or off: a window around the focus that removes what is in front of it.',
  },
  {
    ...base, id: 'mode.peel.grow', label: 'Peelback: grow window', group: 'Modes', needs: ['viewer'], load: impl('modePeelGrow'),
    description: 'Makes the peelback window larger (radius up to 10 m).',
    params: { type: 'object', properties: { factor: { type: 'number', minimum: 1.01, maximum: 4, default: 1.25, description: 'The radius is multiplied by this.' } }, additionalProperties: false },
    result: { type: 'object', properties: { radius: { type: 'number' } } },
  },
  {
    ...base, id: 'mode.peel.shrink', label: 'Peelback: shrink window', group: 'Modes', needs: ['viewer'], load: impl('modePeelShrink'),
    description: 'Makes the peelback window smaller (radius down to 0.02 m).',
    params: { type: 'object', properties: { factor: { type: 'number', minimum: 0.25, maximum: 0.99, default: 0.8, description: 'The radius is multiplied by this.' } }, additionalProperties: false },
    result: { type: 'object', properties: { radius: { type: 'number' } } },
  },
  {
    ...base, id: 'imaging.cycle', label: 'Imaging: next style (standard, radiograph, MRI)', group: 'Modes', needs: ['viewer'], load: impl('imagingCycle'),
    description: 'Steps the render style through standard, radiograph and MRI (a style other than standard also switches x-ray on). With a style given, sets it.',
    params: { type: 'object', properties: { style: { type: 'string', enum: ['standard', 'radiograph', 'mri'], description: 'The style to set; the next one when absent.' } }, additionalProperties: false },
    result: { type: 'object', properties: { style: { type: 'string' } } },
  },
  {
    ...base, id: 'nav.storeyUp', label: 'Storey up', group: 'Navigation', needs: ['viewer'], load: impl('navStoreyUp'), surfaces: ['palette', 'mcp', 'script'],
    description: 'Move the camera target to the next storey above. In Walk mode: move the eye to the next storey, same spot and eye height.',
  },
  {
    ...base, id: 'nav.storeyDown', label: 'Storey down', group: 'Navigation', needs: ['viewer'], load: impl('navStoreyDown'), surfaces: ['palette', 'mcp', 'script'],
    description: 'Move the camera target to the next storey below. In Walk mode: move the eye to the next storey down.',
  },
] as AnyOp[];
