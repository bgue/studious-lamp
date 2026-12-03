// Manifests of the display, sets, presets, flythrough, 4D and exchange operators that need the viewer (docs/design/operators.md section 7,
// second batch). Data only: the implementations are in `displayOpsImpl.ts`, loaded on the first run. Keys stay with their XrayActions.

import { NO_PARAMS } from '../input/ops';
import type { AnyOp } from '../ops/types';
import { getCleanup, getIfcSave, getPenetrations, getSchedule4d } from '../ops/featureApis';

const base = { version: 1, params: NO_PARAMS, undo: 'none', surfaces: ['palette', 'mcp'], ledger: 'never', replay: 'note' } as const;
const impl = (k: string) => (): Promise<never> => import('./displayOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);

export const DISPLAY_OPS: AnyOp[] = [
  {
    ...base, id: 'mode.set', label: 'Display mode', group: 'Modes', effect: 'view', needs: ['viewer', 'model'], load: impl('modeSet'), surfaces: ['palette', 'mcp', 'script'],
    description: 'Switches the display mode: solid, ghost, radiograph, glow or cutaway (the buttons of the top bar).',
    params: { type: 'object', properties: { mode: { type: 'string', enum: ['solid', 'ghost', 'radiograph', 'glow', 'cutaway'], description: 'The mode.' } }, required: ['mode'], additionalProperties: false },
    poll: () => (typeof window !== 'undefined' && !window.__xrayTopBar ? 'The top bar is not available.' : null),
  },
  {
    ...base, id: 'preset.apply', label: 'Apply a preset', group: 'Presets', effect: 'view', needs: ['viewer', 'model'], load: impl('presetApply'), surfaces: ['palette', 'mcp', 'script'],
    description: 'Applies a preset by id, name or key number: a look and a set of tool settings in one step.',
    params: { type: 'object', properties: { preset: { type: 'string', maxLength: 120, description: 'Preset id, name or key number.' } }, required: ['preset'], additionalProperties: false },
  },
  {
    ...base, id: 'preset.list', label: 'List presets', group: 'Presets', effect: 'read', needs: ['viewer'], load: impl('presetList'), surfaces: ['palette', 'mcp', 'script'],
    description: 'The ids, names and keys of the presets, and the one now applied.',
    result: { type: 'object', properties: { presets: { type: 'array' }, active: { type: 'string' } } },
  },
  {
    ...base, id: 'explode.set', label: 'Exploded view', group: 'Modes', effect: 'view', needs: ['viewer', 'model'], load: impl('explodeSet'), surfaces: ['palette', 'mcp', 'script'],
    description: 'Explodes the selection (or the elements around a single selected element), collapses it, or toggles.',
    params: { type: 'object', properties: { state: { type: 'string', enum: ['on', 'off', 'toggle'], default: 'toggle', description: 'on, off or toggle.' } }, additionalProperties: false },
  },
  {
    ...base, id: 'sets.list', label: 'Sets: list', group: 'Sets', effect: 'read', needs: ['viewer', 'model'], load: impl('setsList'), surfaces: ['palette', 'mcp', 'script'],
    description: 'The selection sets of the open model with their member counts and criteria.',
    result: { type: 'object', properties: { sets: { type: 'array' } } },
  },
  {
    ...base, id: 'sets.save', label: 'Sets: save the selection (or criteria) as a set', group: 'Sets', effect: 'write', needs: ['viewer', 'model'], load: impl('setsSave'),
    description: 'Saves the current selection as a named set, or, with criteria, a criteria set whose members follow the query.',
    params: {
      type: 'object',
      properties: {
        name: { type: 'string', maxLength: 120, 'x-private': true, description: 'Name of the set.' },
        criteria: { type: 'string', format: 'criteria', maxLength: 2000, description: 'Criteria text; a criteria set when given, else the selection is saved.' },
      },
      required: ['name'],
      additionalProperties: false,
    },
  },
  {
    ...base, id: 'sets.apply', label: 'Sets: select a set', group: 'Sets', effect: 'view', needs: ['viewer', 'model'], load: impl('setsApply'), surfaces: ['palette', 'mcp', 'script'],
    description: 'Selects the members of a saved set (replace, add to or remove from the selection).',
    params: {
      type: 'object',
      properties: {
        name: { type: 'string', maxLength: 120, description: 'Name of the set.' },
        mode: { type: 'string', enum: ['replace', 'add', 'remove'], default: 'replace', description: 'replace the selection, add to it, or remove from it.' },
      },
      required: ['name'],
      additionalProperties: false,
    },
  },
  {
    ...base, id: 'views.go', label: 'Go to a saved view', group: 'Views', effect: 'view', needs: ['viewer'], load: impl('viewsGo'), surfaces: ['palette', 'mcp', 'script'],
    description: 'Restores a saved view by name or 1-based position.',
    params: {
      type: 'object',
      properties: { view: { type: 'string', maxLength: 120, description: 'Name or position of the view.' }, animate: { type: 'boolean', default: true, description: 'Fly there (true) or jump.' } },
      required: ['view'],
      additionalProperties: false,
    },
  },
  {
    ...base, id: 'views.list', label: 'Saved views: list', group: 'Views', effect: 'read', needs: ['viewer'], load: impl('viewsList'), surfaces: ['palette', 'mcp', 'script'],
    description: 'The names of the saved views, in order.',
    result: { type: 'object', properties: { views: { type: 'array' } } },
  },
  {
    ...base, id: 'flythrough.play', label: 'Fly-through: play', group: 'Fly-through', effect: 'view', needs: ['viewer', 'model'], load: impl('flythroughPlay'), surfaces: ['palette', 'mcp', 'script'],
    description: 'Plays the active fly-through, or the one with this name.',
    params: { type: 'object', properties: { name: { type: 'string', maxLength: 120, description: 'Name of the fly-through; the active one when empty.' }, loop: { type: 'boolean', default: false, description: 'Play again and again.' } }, additionalProperties: false },
  },
  {
    ...base, id: 'flythrough.stop', label: 'Fly-through: stop', group: 'Fly-through', effect: 'view', needs: ['viewer'], load: impl('flythroughStop'), surfaces: ['palette', 'mcp', 'script'],
    description: 'Stops the fly-through that is playing.',
  },
  {
    ...base, id: 'fourd.seekDate', label: '4D: go to a date', group: '4D', effect: 'view', needs: ['viewer', 'model'], load: impl('fourdSeekDate'), surfaces: ['palette', 'mcp', 'script'],
    description: 'Shows the model as built on a date of the schedule (needs a linked schedule, see the 4D tab).',
    params: { type: 'object', properties: { date: { type: 'string', maxLength: 40, description: 'A date such as 2026-03-15 (ISO).' } }, required: ['date'], additionalProperties: false },
    poll: () => (typeof window !== 'undefined' && !getSchedule4d() ? 'The 4D schedule is not available.' : null),
  },
  {
    ...base, id: 'penetrations.run', label: 'Penetrations: run the check', group: 'Tools', effect: 'view', needs: ['viewer', 'model', 'geometry'], load: impl('penetrationsRun'),
    description: 'Finds where pipes, ducts and cables pass through walls, slabs and beams, and whether there is an opening. Needs the geometry of the model, so it does not run headless.',
    params: {
      type: 'object',
      properties: { scope: { type: 'string', enum: ['focus classes', 'focus only'], default: 'focus classes', description: 'Which elements to test as passing through.' }, markers: { type: 'boolean', default: true, description: 'Draw the markers.' } },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { total: { type: 'integer' }, opening: { type: 'integer' }, none: { type: 'integer' }, unknown: { type: 'integer' } } },
    poll: () => (typeof window !== 'undefined' && !getPenetrations() ? 'The penetrations tool is not available.' : null),
  },
  {
    ...base, id: 'penetrations.export', label: 'Penetrations: export the report as CSV', group: 'Tools', effect: 'export', needs: ['viewer', 'model', 'geometry'], load: impl('penetrationsExport'),
    description: 'Runs the check when it has not run and downloads the rows as CSV.',
    poll: () => (typeof window !== 'undefined' && !getPenetrations() ? 'The penetrations tool is not available.' : null),
  },
  {
    ...base, id: 'ifc.saveCleaned', label: 'IFC: save a cleaned copy', group: 'Data', effect: 'export', needs: ['viewer', 'model'], load: impl('ifcSaveCleaned'),
    description: 'Writes a copy of the IFC file without the elements that cleanup hid. The source file is not changed. Needs the IFC file the model was opened from.',
    params: { type: 'object', properties: { withClassification: { type: 'boolean', default: true, description: 'Write the classification of the elements that stay.' } }, additionalProperties: false },
    poll: () => (typeof window !== 'undefined' && (getIfcSave()?.sources().length ?? 0) === 0 ? 'The model was not opened from an IFC file.' : null),
  },
  {
    ...base, id: 'ifc.save', label: 'IFC: save with the viewer\'s data', group: 'Data', effect: 'export', needs: ['viewer', 'model'], load: impl('ifcSave'),
    description: 'Writes a copy of the IFC file with the classification, review and 4D data added. Needs the IFC file the model was opened from.',
    params: { type: 'object', properties: { scope: { type: 'string', enum: ['all', 'reviewed'], default: 'all', description: 'All classified elements or the reviewed ones.' } }, additionalProperties: false },
    poll: () => (typeof window !== 'undefined' && (getIfcSave()?.sources().length ?? 0) === 0 ? 'The model was not opened from an IFC file.' : null),
  },
  {
    ...base, id: 'export.glb', label: 'Export the model as glb', group: 'Data', effect: 'export', needs: ['viewer', 'model', 'geometry'], load: impl('exportGlb'),
    description: 'Builds a glb of the model as it is after cleanup and simplification, with the properties unless you strip them, and downloads it.',
    params: { type: 'object', properties: { stripProperties: { type: 'boolean', default: false, description: 'Leave the properties out (a smaller file).' } }, additionalProperties: false },
    poll: () => (typeof window !== 'undefined' && !getCleanup() ? 'The cleanup tool is not available.' : null),
  },
] as AnyOp[];
