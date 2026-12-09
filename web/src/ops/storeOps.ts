// Manifests of the store managers: the collections the viewer keeps for a person (selection sets, presets, saved scripts, saved views) that
// until now could only be listed and applied. These operators edit them the way the panels do: sets.update / rename / duplicate / delete / import,
// preset.save / update / rename / duplicate / delete / import / export, scripts.list / get / save / rename / delete, and the gaps of the shot
// operators (shot.update, shot.export, shot.import, shot.link). Data only: the implementations are in `storeOpsImpl.ts`.
// Read operators have the `script` surface; edits do not; the exports may be scripted with `export`. Every edit can be undone with ops.undoLast.

import type { AnyOp, OpSchema } from './types';
import { params } from './opKit';

const load = (k: string) => (): Promise<never> => import('./storeOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const base: Pick<AnyOp, 'version' | 'group' | 'undo' | 'ledger' | 'replay' | 'needs'> = { version: 1, group: 'Data', undo: 'none', ledger: 'never', replay: 'note', needs: ['viewer'] };
const READ = ['palette', 'mcp', 'script'] as const;
const EDIT: Pick<AnyOp, 'undo' | 'ledger' | 'surfaces'> = { undo: 'own', ledger: 'run', surfaces: ['palette', 'mcp'] };

const SET: OpSchema = { type: 'string', maxLength: 120, description: 'The set: its name (sets.list gives them).' };
const PRESET: OpSchema = { type: 'string', maxLength: 120, description: 'The preset: its id, name or key number (preset.list gives them).' };
const SCRIPT: OpSchema = { type: 'string', maxLength: 60, 'x-private': true, description: 'The name of the saved script (scripts.list gives them).' };
const SHOT: OpSchema = { type: 'string', maxLength: 120, description: 'The shot: its name, its id or its 1-based position in the list.' };
const DOC: OpSchema = { type: 'object', description: 'The document itself, as the export gives it, instead of a file.' };
const FILE = (what: string): OpSchema => ({ type: 'object', format: 'file', description: `${what} The file picker opens in the viewer when neither file nor document is given.` });
const SET_RESULT: OpSchema = { type: 'object', properties: { name: { type: 'string' }, members: { type: 'integer' }, sets: { type: 'integer' } } };
const PRESET_RESULT: OpSchema = { type: 'object', properties: { id: { type: 'string' }, name: { type: 'string' }, presets: { type: 'integer' } } };
const SCRIPT_RESULT: OpSchema = { type: 'object', properties: { name: { type: 'string' }, chars: { type: 'integer' }, scripts: { type: 'integer' } } };

export const STORE_OPS: AnyOp[] = [
  // ---- selection sets
  {
    ...base, ...EDIT, id: 'sets.update', label: 'Set: update', needs: ['viewer', 'model'], effect: 'write', load: load('setsUpdate'),
    description: 'Updates a set: a plain set takes the current selection as its members; a criteria set is evaluated again. With query the set becomes a criteria set with that query.',
    params: params({ set: SET, query: { type: 'string', maxLength: 2000, format: 'criteria', description: 'A new query for the set, such as ifcClass = \'IfcWall\'. Without it a plain set takes the selection.' } }, ['set']),
    result: SET_RESULT,
  },
  {
    ...base, ...EDIT, id: 'sets.rename', label: 'Set: rename', needs: ['viewer', 'model'], effect: 'write', load: load('setsRename'),
    description: 'Renames a set. A name that is taken gets a number.',
    params: params({ set: SET, to: { type: 'string', maxLength: 120, 'x-private': true, description: 'The new name.' } }, ['set', 'to']),
    result: SET_RESULT,
  },
  {
    ...base, ...EDIT, id: 'sets.duplicate', label: 'Set: duplicate', needs: ['viewer', 'model'], effect: 'write', load: load('setsDuplicate'),
    description: 'Copies a set with its members or query to the place after it, named "<name> copy".',
    params: params({ set: SET }, ['set']),
    result: SET_RESULT,
  },
  {
    ...base, ...EDIT, id: 'sets.delete', label: 'Set: delete', needs: ['viewer', 'model'], effect: 'write', load: load('setsDelete'),
    description: 'Deletes one set. The run can be undone with ops.undoLast.',
    params: params({ set: SET }, ['set']),
    result: SET_RESULT,
  },
  {
    ...base, ...EDIT, id: 'sets.import', label: 'Sets: import', needs: ['viewer', 'model'], effect: 'write', load: load('setsImport'),
    description: 'Adds the sets of an xray-sets file or document. A set with the same name is replaced; criteria sets are evaluated against this model.',
    params: params({ file: FILE('The .json file from the Sets panel or sets.export.'), document: DOC }),
    result: { type: 'object', properties: { imported: { type: 'integer' }, sets: { type: 'integer' } } },
  },

  // ---- presets
  {
    ...base, ...EDIT, id: 'preset.save', label: 'Preset: save the current look', needs: ['viewer', 'model'], effect: 'write', load: load('presetSave'),
    description: 'Saves the current settings as a user preset. sections lists which groups of settings to keep; the usual ones when absent.',
    params: params({ name: { type: 'string', maxLength: 120, 'x-private': true, description: 'The name of the preset.' }, description: { type: 'string', maxLength: 500, 'x-private': true, description: 'One sentence about it.' }, sections: { type: 'array', items: { type: 'string', maxLength: 60 }, maxItems: 60, description: 'The sections of the parameters to keep, such as ["xray", "section"].' } }, ['name']),
    result: { ...PRESET_RESULT, properties: { ...PRESET_RESULT.properties, missing: { type: 'array' } } },
  },
  {
    ...base, ...EDIT, id: 'preset.update', label: 'Preset: update', needs: ['viewer', 'model'], effect: 'write', load: load('presetUpdate'),
    description: 'Changes a user preset: its name, its description, and with recapture the settings it holds (taken from the viewer now). Built-in presets cannot change.',
    params: params({ preset: PRESET, name: { type: 'string', maxLength: 120, 'x-private': true, description: 'A new name.' }, description: { type: 'string', maxLength: 500, 'x-private': true, description: 'A new description.' }, recapture: { type: 'boolean', default: false, description: 'Take the current settings into the preset.' }, sections: { type: 'array', items: { type: 'string', maxLength: 60 }, maxItems: 60, description: 'With recapture: the sections to keep. The usual ones when absent.' } }, ['preset']),
    result: { ...PRESET_RESULT, properties: { ...PRESET_RESULT.properties, changed: { type: 'array' }, missing: { type: 'array' } } },
  },
  {
    ...base, ...EDIT, id: 'preset.rename', label: 'Preset: rename', needs: ['viewer', 'model'], effect: 'write', load: load('presetRename'),
    description: 'Renames a user preset. A name that is taken gets a number.',
    params: params({ preset: PRESET, name: { type: 'string', maxLength: 120, 'x-private': true, description: 'The new name.' } }, ['preset', 'name']),
    result: PRESET_RESULT,
  },
  {
    ...base, ...EDIT, id: 'preset.duplicate', label: 'Preset: duplicate', needs: ['viewer', 'model'], effect: 'write', load: load('presetDuplicate'),
    description: 'Copies any preset, built-in ones too, as a new user preset named "<name> copy".',
    params: params({ preset: PRESET }, ['preset']),
    result: PRESET_RESULT,
  },
  {
    ...base, ...EDIT, id: 'preset.delete', label: 'Preset: delete', needs: ['viewer', 'model'], effect: 'write', load: load('presetDelete'),
    description: 'Deletes one user preset. Built-in presets cannot be deleted. The run can be undone with ops.undoLast.',
    params: params({ preset: PRESET }, ['preset']),
    result: PRESET_RESULT,
  },
  {
    ...base, ...EDIT, id: 'preset.import', label: 'Presets: import', needs: ['viewer', 'model'], effect: 'write', load: load('presetImport'),
    description: 'Adds the presets of an xray-presets file or document as user presets. Ids and names are made unique.',
    params: params({ file: FILE('The .json file from the Presets panel or preset.export.'), document: DOC }),
    result: { type: 'object', properties: { added: { type: 'array' }, errors: { type: 'array' }, presets: { type: 'integer' } } },
  },
  {
    ...base, id: 'preset.export', label: 'Presets: export a file', effect: 'export', surfaces: [...READ], load: load('presetExport'),
    description: 'Writes the user presets (or all with all) as an xray-presets file that preset.import and the Presets panel read.',
    params: params({ all: { type: 'boolean', default: false, description: 'Include the built-in presets.' } }),
    result: { type: 'object', properties: { file: { type: 'string' }, presets: { type: 'integer' }, bytes: { type: 'integer' } } },
  },

  // ---- saved scripts
  {
    ...base, group: 'Script', id: 'scripts.list', label: 'Scripts: list the saved ones', effect: 'read', surfaces: [...READ], load: load('scriptsList'),
    description: 'The saved animation scripts of this model: their names and sizes.',
    params: params({}),
    result: { type: 'object', properties: { count: { type: 'integer' }, scripts: { type: 'array' } } },
  },
  {
    ...base, group: 'Script', id: 'scripts.get', label: 'Script: read a saved one', effect: 'read', surfaces: [...READ], load: load('scriptsGet'),
    description: 'The text of one saved script. The editor is left as it is.',
    params: params({ name: SCRIPT }, ['name']),
    result: { type: 'object', properties: { name: { type: 'string' }, text: { type: 'string' }, chars: { type: 'integer' }, lines: { type: 'integer' } } },
  },
  {
    ...base, ...EDIT, group: 'Script', id: 'scripts.save', label: 'Script: save', effect: 'write', load: load('scriptsSave'),
    description: 'Saves a script under a name, replacing a saved script of that name. The script is not run. Up to 100 scripts of 200000 characters.',
    params: params({ name: SCRIPT, text: { type: 'string', maxLength: 200000, 'x-private': true, description: 'The script text.' } }, ['name', 'text']),
    result: SCRIPT_RESULT,
  },
  {
    ...base, ...EDIT, group: 'Script', id: 'scripts.rename', label: 'Script: rename', effect: 'write', load: load('scriptsRename'),
    description: 'Renames a saved script. A name that is already taken is refused.',
    params: params({ name: SCRIPT, to: { type: 'string', maxLength: 60, 'x-private': true, description: 'The new name.' } }, ['name', 'to']),
    result: SCRIPT_RESULT,
  },
  {
    ...base, ...EDIT, group: 'Script', id: 'scripts.delete', label: 'Script: delete', effect: 'write', load: load('scriptsDelete'),
    description: 'Deletes one saved script. The run can be undone with ops.undoLast.',
    params: params({ name: SCRIPT }, ['name']),
    result: SCRIPT_RESULT,
  },

  // ---- saved views (shots): what shot.* does not cover
  {
    ...base, ...EDIT, group: 'Views', id: 'shot.update', label: 'Shot: update from the view', needs: ['viewer', 'model'], effect: 'write', load: load('shotUpdate'),
    description: 'Takes the current view into a shot again: the camera, cuts, modes, selection and hides. The name, caption and drawings stay.',
    params: params({ shot: SHOT }, ['shot']),
    result: { type: 'object', properties: { id: { type: 'string' }, name: { type: 'string' } } },
  },
  {
    ...base, group: 'Views', id: 'shot.link', label: 'Shot: share link', needs: ['viewer', 'model'], effect: 'read', surfaces: [...READ], load: load('shotLink'),
    description: 'The link that opens this model on a shot, to copy into a message. The camera and the settings are in the link, not the model.',
    params: params({ shot: SHOT }, ['shot']),
    result: { type: 'object', properties: { name: { type: 'string' }, url: { type: 'string' }, chars: { type: 'integer' } } },
  },
  {
    ...base, group: 'Views', id: 'shot.export', label: 'Shots: export a file', needs: ['viewer', 'model'], effect: 'export', surfaces: [...READ], load: load('shotExport'),
    description: 'Writes every shot of the model as a views file that shot.import and the Views tab read.',
    params: params({ thumbnails: { type: 'boolean', default: true, description: 'Keep the small pictures. Off makes a smaller file.' } }),
    result: { type: 'object', properties: { file: { type: 'string' }, shots: { type: 'integer' }, bytes: { type: 'integer' } } },
  },
  {
    ...base, ...EDIT, group: 'Views', id: 'shot.import', label: 'Shots: import a file', needs: ['viewer', 'model'], effect: 'write', undo: 'none', ledger: 'run', load: load('shotImport'),
    description: 'Adds the shots of a views file to this model. A shot with the same id is replaced. The file picker opens in the viewer when no file is given.',
    params: params({ file: FILE('The .json file from shot.export or the Views tab.'), document: DOC }),
    result: { type: 'object', properties: { added: { type: 'integer' }, replaced: { type: 'integer' }, bad: { type: 'array' } } },
  },
];
