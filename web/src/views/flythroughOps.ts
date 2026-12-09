// Manifests of the fly-through operators: the list of fly-throughs, one with its keyframes and options, and every edit the Views tab offers
// (create, rename, duplicate, delete, add / update / move / delete a keyframe, set the options, export, import). Data only: the
// implementations are in `flythroughOpsImpl.ts`. `flythrough.play`, `.stop` and `.add` are older operators (plugins/displayOps.ts, ops/appOps.ts).
// Read operators have the `script` surface; the edits do not (a script changes no stored data); export may be scripted with `export`.

import type { AnyOp, OpSchema } from '../ops/types';
import { params } from '../ops/opKit';

const load = (k: string) => (): Promise<never> => import('./flythroughOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const base: Pick<AnyOp, 'version' | 'group' | 'undo' | 'ledger' | 'replay' | 'needs'> = { version: 1, group: 'Fly-through', undo: 'none', ledger: 'never', replay: 'note', needs: ['viewer', 'model'] };
const READ = ['palette', 'mcp', 'script'] as const;
const WRITE = ['palette', 'mcp'] as const;

const FT: OpSchema = { type: 'string', maxLength: 120, description: 'The fly-through: its name, its id or its 1-based position in the list. The active one when absent.' };
const INDEX: OpSchema = { type: 'integer', minimum: 1, maximum: 200, description: 'The keyframe, counted from 1 as the timeline shows them.' };
const SWITCH: OpSchema = { type: 'string', enum: ['start', 'mid', 'end'], description: 'Where in the travel the discrete changes happen: settings, projection, explode and hides without fade.' };
const CAPTION: OpSchema = { type: 'object', properties: { title: { type: 'string', maxLength: 200 }, text: { type: 'string', maxLength: 2000 } }, additionalProperties: false, description: 'The caption shown on arrival: title and text. null removes it.' };
const KEY_FIELDS: Record<string, OpSchema> = {
  name: { type: 'string', maxLength: 120, description: 'The name of the keyframe.' },
  hold: { type: 'number', minimum: 0, maximum: 3600, 'x-unit': 's', description: 'Seconds to stay on arrival.' },
  travel: { type: 'number', minimum: 0, maximum: 3600, 'x-unit': 's', description: 'Seconds to travel from the previous keyframe. null uses the speed of the fly-through.' },
  ease: { type: 'boolean', description: 'Ease the camera in and out around this keyframe when it is a stop.' },
  fade: { type: 'boolean', description: 'Fade the elements that appear or disappear on the way here.' },
  fadeFraction: { type: 'number', minimum: 0.05, maximum: 1, description: 'The length of the fade as a fraction of the travel.' },
  switchAt: SWITCH,
  caption: CAPTION,
  hover: { type: 'boolean', description: 'Show the hover card of the first selected element while the camera stays here.' },
};
const KEY_RESULT: OpSchema = { type: 'object', properties: { flythrough: { type: 'string' }, index: { type: 'integer' }, keyframes: { type: 'integer' } } };

export const FLYTHROUGH_OPS: AnyOp[] = [
  {
    ...base, id: 'flythrough.list', label: 'Fly-throughs: list', effect: 'read', needs: ['viewer'], surfaces: [...READ], load: load('flyList'),
    description: 'The fly-throughs of this model with the number of keyframes, the duration and which one is active.',
    params: params({}),
    result: { type: 'object', properties: { count: { type: 'integer' }, active: { type: 'string' }, flythroughs: { type: 'array' } } },
  },
  {
    ...base, id: 'flythrough.get', label: 'Fly-through: read one', effect: 'read', needs: ['viewer'], surfaces: [...READ], load: load('flyGet'),
    description: 'One fly-through: its options, its duration and every keyframe with its timing, caption and camera.',
    params: params({ flythrough: FT }),
    result: { type: 'object', properties: { id: { type: 'string' }, name: { type: 'string' }, options: { type: 'object' }, duration: { type: 'number' }, keyframes: { type: 'array' } } },
  },
  {
    ...base, id: 'flythrough.create', label: 'Fly-through: new', effect: 'write', undo: 'own', ledger: 'run', surfaces: [...WRITE], load: load('flyCreate'),
    description: 'Makes an empty fly-through and makes it the active one.',
    params: params({ name: { type: 'string', maxLength: 120, 'x-private': true, description: 'The name; the next free "Fly-through N" when absent.' } }),
    result: { type: 'object', properties: { id: { type: 'string' }, name: { type: 'string' }, count: { type: 'integer' } } },
  },
  {
    ...base, id: 'flythrough.rename', label: 'Fly-through: rename', effect: 'write', undo: 'own', ledger: 'run', surfaces: [...WRITE], load: load('flyRename'),
    description: 'Renames a fly-through. A name that is taken gets a number.',
    params: params({ flythrough: FT, name: { type: 'string', maxLength: 120, 'x-private': true, description: 'The new name.' } }, ['name']),
    result: { type: 'object', properties: { id: { type: 'string' }, name: { type: 'string' } } },
  },
  {
    ...base, id: 'flythrough.duplicate', label: 'Fly-through: duplicate', effect: 'write', undo: 'own', ledger: 'run', surfaces: [...WRITE], load: load('flyDuplicate'),
    description: 'Copies a fly-through with its keyframes and makes the copy the active one.',
    params: params({ flythrough: FT }),
    result: { type: 'object', properties: { id: { type: 'string' }, name: { type: 'string' }, keyframes: { type: 'integer' } } },
  },
  {
    ...base, id: 'flythrough.delete', label: 'Fly-through: delete', effect: 'write', undo: 'own', ledger: 'run', surfaces: [...WRITE], load: load('flyDelete'),
    description: 'Deletes one fly-through. The run can be undone with ops.undoLast.',
    params: params({ flythrough: FT }),
    result: { type: 'object', properties: { id: { type: 'string' }, name: { type: 'string' }, remaining: { type: 'integer' } } },
  },
  {
    ...base, id: 'flythrough.keyframe.add', label: 'Fly-through: add a keyframe', effect: 'write', undo: 'own', ledger: 'run', surfaces: [...WRITE], load: load('flyKeyAdd'),
    description: 'Adds a keyframe from the current view or from a saved shot, at the end or at a position. The fields are the ones of flythrough.keyframe.update.',
    params: params({
      flythrough: FT,
      from: { type: 'string', enum: ['current', 'shot'], default: 'current', description: 'current takes the view on screen; shot takes a saved shot.' },
      shot: { type: 'string', maxLength: 120, description: 'With from shot: the name, id or position of the shot.' },
      at: { ...INDEX, description: 'The position to insert at, counted from 1. At the end when absent.' },
      fields: { type: 'object', properties: KEY_FIELDS, additionalProperties: false, description: 'Name, hold, travel, ease, fade, fade length, switch point, caption and hover card of the new keyframe.' },
    }),
    result: KEY_RESULT,
  },
  {
    ...base, id: 'flythrough.keyframe.update', label: 'Fly-through: update a keyframe', effect: 'write', undo: 'own', ledger: 'run', surfaces: [...WRITE], load: load('flyKeyUpdate'),
    description: 'Changes a keyframe: its name, hold, travel time, ease, fade, switch point, caption or hover card, and with fromCurrent also the view it holds.',
    params: params({ flythrough: FT, index: INDEX, fields: { type: 'object', properties: KEY_FIELDS, additionalProperties: false, description: 'The fields to change.' }, fromCurrent: { type: 'boolean', default: false, description: 'Replace the camera and state of the keyframe with the current view.' } }, ['index']),
    result: { ...KEY_RESULT, properties: { ...KEY_RESULT.properties, changed: { type: 'array' } } },
  },
  {
    ...base, id: 'flythrough.keyframe.move', label: 'Fly-through: move a keyframe', effect: 'write', undo: 'own', ledger: 'run', surfaces: [...WRITE], load: load('flyKeyMove'),
    description: 'Moves a keyframe to another position in the timeline.',
    params: params({ flythrough: FT, from: INDEX, to: { ...INDEX, description: 'The new position, counted from 1.' } }, ['from', 'to']),
    result: KEY_RESULT,
  },
  {
    ...base, id: 'flythrough.keyframe.delete', label: 'Fly-through: delete a keyframe', effect: 'write', undo: 'own', ledger: 'run', surfaces: [...WRITE], load: load('flyKeyDelete'),
    description: 'Deletes one keyframe of a fly-through.',
    params: params({ flythrough: FT, index: INDEX }, ['index']),
    result: KEY_RESULT,
  },
  {
    ...base, id: 'flythrough.set', label: 'Fly-through: set options', effect: 'write', undo: 'own', ledger: 'run', surfaces: [...WRITE], load: load('flySet'),
    description: 'Sets the options of a fly-through: timing by speed or by seconds per segment, the speed, look at the selection, loop and keep pins and drawings on screen.',
    params: params({
      flythrough: FT,
      options: {
        type: 'object', additionalProperties: false, description: 'The options to change; the others stay.',
        properties: {
          timing: { type: 'string', enum: ['speed', 'seconds'], description: 'speed travels at a constant speed; seconds spends a fixed time per segment.' },
          speed: { type: 'number', minimum: 0.01, maximum: 1000, 'x-unit': 'm/s', description: 'Metres per second with timing speed.' },
          segmentS: { type: 'number', minimum: 0, maximum: 3600, 'x-unit': 's', description: 'Seconds per segment with timing seconds.' },
          lookAtSelection: { type: 'boolean', description: 'Keep the camera looking at the selection of each keyframe.' },
          loop: { type: 'boolean', description: 'Play again and again.' },
          overlays: { type: 'boolean', description: 'Keep issue pins and drawings on screen while it plays.' },
        },
      },
    }, ['options']),
    result: { type: 'object', properties: { id: { type: 'string' }, name: { type: 'string' }, changed: { type: 'array' }, options: { type: 'object' } } },
  },
  {
    ...base, id: 'flythrough.export', label: 'Fly-through: export a file', effect: 'export', surfaces: [...READ], needs: ['viewer'], load: load('flyExport'),
    description: 'Writes a fly-through, or all of them, as a JSON file that flythrough.import and the Views tab read.',
    params: params({ flythrough: FT, all: { type: 'boolean', default: false, description: 'Write every fly-through of the model.' }, thumbnails: { type: 'boolean', default: true, description: 'Keep the small pictures of the keyframes. Off makes a smaller file.' } }),
    result: { type: 'object', properties: { file: { type: 'string' }, flythroughs: { type: 'integer' }, keyframes: { type: 'integer' }, bytes: { type: 'integer' } } },
  },
  {
    ...base, id: 'flythrough.import', label: 'Fly-through: import a file', effect: 'write', undo: 'own', ledger: 'run', surfaces: [...WRITE], load: load('flyImport'),
    description: 'Adds the fly-throughs of an exported file to this model. A name that is taken gets a number. The file picker opens in the viewer when no file is given.',
    params: params({ file: { type: 'object', format: 'file', description: 'The .json file from flythrough.export or the Views tab.' } }),
    result: { type: 'object', properties: { added: { type: 'integer' }, names: { type: 'array' } } },
  },
];
