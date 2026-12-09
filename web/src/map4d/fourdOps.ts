// Manifests of the 4D operators that load and edit the schedule work: open a schedule or baseline file, run the linker, assign elements to an activity,
// list the activities with dates and percent, save and load the 4D configuration, and play, pause and stop the 4D film. The style of the film is a set of
// settings (`fourd.style.*`, see settings/defs/fourd.ts), so `settings.set` changes it and there is no operator of its own. Data only: the code is in
// `fourdOpsImpl.ts`. Read, view and export operators have the `script` surface; `fourd.seekDate` and `fourd.stateAt` are older (plugins/displayOps.ts).

import type { AnyOp, OpSchema } from '../ops/types';
import { params } from '../ops/opKit';

const load = (k: string) => (): Promise<never> => import('./fourdOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const base: Pick<AnyOp, 'version' | 'group' | 'undo' | 'ledger' | 'replay' | 'needs'> = { version: 1, group: '4D', undo: 'none', ledger: 'run', replay: 'note', needs: ['viewer', 'model'] };
const SCRIPT = ['palette', 'mcp', 'script'] as const;
const FILE = (what: string): OpSchema => ({ type: 'object', format: 'file', description: `${what} In the viewer the file picker opens when it is absent.` });

export const FOURD_OPS: AnyOp[] = [
  {
    ...base, id: 'fourd.load', label: '4D: open a schedule', effect: 'write', surfaces: ['palette', 'mcp'], load: load('fourdLoad'),
    description: 'Reads a schedule file (Primavera P6 .xer, Microsoft Project XML, a CSV table or an IFC with a work schedule; the format is found from the content) as the schedule of the 4D tab, or takes the work schedule inside the model. Link it next with fourd.link.',
    params: params({
      file: FILE('The schedule file.'),
      fromModel: { type: 'boolean', default: false, description: 'Use the work schedule inside the model IFC instead of a file.' },
      project: { type: 'string', maxLength: 60, description: 'The project (short name) to take when the file holds several.' },
    }),
    result: { type: 'object', properties: { message: { type: 'string' }, tasks: { type: 'integer' }, project: { type: 'string' }, pendingProjects: { type: 'array', items: { type: 'string' } } } },
  },
  {
    ...base, id: 'fourd.baseline', label: '4D: set or clear the baseline', effect: 'write', surfaces: ['palette', 'mcp'], load: load('fourdBaseline'),
    description: 'Reads a second schedule as the baseline (matched by activity id) that the variance view and the Gantt compare against, or clears it.',
    params: params({
      file: FILE('The baseline schedule file.'),
      clear: { type: 'boolean', default: false, description: 'Remove the baseline. No file is read.' },
      project: { type: 'string', maxLength: 60, description: 'The project (short name) to take when the file holds several.' },
    }),
    result: { type: 'object', properties: { message: { type: 'string' }, baseline: { type: 'string' } } },
  },
  {
    ...base, id: 'fourd.link', label: '4D: link the schedule to the model', effect: 'write', undo: 'own', surfaces: ['palette', 'mcp'], load: load('fourdLink'),
    description: 'Runs the linker: native tasks, an id property, the configuration and the location, trade and zone assignments tie activities to elements, and activities left over get proposals that stay proposed until they are decided. Hand-made assignments are kept.',
    params: params({}),
    result: { type: 'object', properties: { accepted: { type: 'integer' }, proposed: { type: 'integer' }, rejected: { type: 'integer' }, elementsLinked: { type: 'integer' }, activitiesLinked: { type: 'integer' } } },
  },
  {
    ...base, id: 'fourd.assign', label: '4D: assign elements to an activity', effect: 'write', undo: 'own', surfaces: ['palette', 'mcp'], load: load('fourdAssign'),
    description: 'Ties elements (GlobalIds) to one activity by hand as an accepted link that later link runs keep. The schedule must be linked first (fourd.link).',
    params: params({
      activity: { type: 'string', maxLength: 120, description: 'The activity id (task code) in the schedule.' },
      elements: { type: 'array', items: { type: 'string', format: 'globalId' }, maxItems: 20000, description: 'The elements to link. The selection when absent.' },
      role: { type: 'string', enum: ['build', 'remove'], default: 'build', description: 'build: the activity puts the elements up. remove: it takes them out.' },
      replace: { type: 'boolean', default: false, description: 'Drop the earlier hand-made links of this activity and role first.' },
    }, ['activity']),
    result: { type: 'object', properties: { link: { type: 'string' }, linked: { type: 'integer' }, unknown: { type: 'array', items: { type: 'string' } } } },
  },
  {
    ...base, id: 'fourd.activities', label: '4D: list the activities', effect: 'read', ledger: 'never', surfaces: [...SCRIPT], load: load('fourdActivities'),
    description: 'The activities of the 4D plan with start and finish dates (ISO), percent complete, whether they are critical, and how many elements they build. The plan is built first when it is not yet.',
    params: params({
      filter: { type: 'string', maxLength: 120, description: 'Only activities whose id or name contains this text (not case-sensitive).' },
      onlyCritical: { type: 'boolean', default: false, description: 'Only critical activities.' },
      onlyLinked: { type: 'boolean', default: false, description: 'Only activities that have elements.' },
      limit: { type: 'integer', minimum: 1, maximum: 5000, default: 500, description: 'How many to return.' },
    }),
    result: { type: 'object', properties: { total: { type: 'integer' }, activities: { type: 'array', items: { type: 'object', properties: { code: { type: 'string' }, name: { type: 'string' }, start: { type: 'string' }, end: { type: 'string' }, percent: { type: 'number' }, critical: { type: 'boolean' }, milestone: { type: 'boolean' }, elements: { type: 'integer' }, trade: { type: 'string' } } } } } },
  },
  {
    ...base, id: 'fourd.config.save', label: '4D: save the configuration', effect: 'export', surfaces: [...SCRIPT], load: load('fourdConfigSave'),
    description: 'Hands out the 4D configuration (rules, styles, split rules, activities marked not in the model) as a .4d.json file.',
    params: params({ name: { type: 'string', maxLength: 80, default: 'config', description: 'The file name without the extension.' } }),
    result: { type: 'object', properties: { file: { type: 'string' }, bytes: { type: 'integer' } } },
  },
  {
    ...base, id: 'fourd.config.load', label: '4D: load a configuration', effect: 'write', undo: 'own', surfaces: ['palette', 'mcp'], load: load('fourdConfigLoad'),
    description: 'Reads a .4d.json file and replaces the 4D configuration with it. Problems in the file are listed and the fields concerned are left out.',
    params: params({ file: FILE('The .4d.json file.') }),
    result: { type: 'object', properties: { loaded: { type: 'boolean' }, problems: { type: 'array', items: { type: 'string' } } } },
  },
  {
    ...base, id: 'fourd.play', label: '4D: play the film', effect: 'view', ledger: 'never', surfaces: [...SCRIPT], load: load('fourdPlay'),
    description: 'Plays the 4D film from the start or from a date, or carries on a paused one. The schedule has to be linked first.',
    params: params({ from: { type: 'string', maxLength: 10, description: 'Start at this schedule date (2026-03-15). The start of the plan when absent.' } }),
    result: { type: 'object', properties: { playing: { type: 'boolean' }, message: { type: 'string' } } },
  },
  {
    ...base, id: 'fourd.pause', label: '4D: pause the film', effect: 'view', ledger: 'never', needs: ['viewer'], surfaces: [...SCRIPT], load: load('fourdPause'),
    description: 'Pauses the playing 4D film where it is. fourd.play carries on.',
    params: params({}),
    result: { type: 'object', properties: { paused: { type: 'boolean' } } },
  },
  {
    ...base, id: 'fourd.stop', label: '4D: stop the film', effect: 'view', ledger: 'never', needs: ['viewer'], surfaces: [...SCRIPT], load: load('fourdStop'),
    description: 'Stops the 4D film and puts the view back as it was.',
    params: params({}),
    result: { type: 'object', properties: { playing: { type: 'boolean' } } },
  },
];
