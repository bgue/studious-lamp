// Manifests of the shot and still operators (docs-features/shots.md). Data only: the implementations are in `shotOpsImpl.ts`, loaded on the first
// run. A shot is a saved view (src/views/model.ts); the `views.*` operators keep working next to these. Read and view operators have the `script`
// surface; write operators do not (a script changes no stored data); the stills are `export` operators, so `export still.take(...)` is allowed.

import type { AnyOp, OpParamsSchema, OpSchema } from '../ops/types';

const load = (k: string) => (): Promise<never> => import('./shotOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const base = { version: 1, undo: 'none', ledger: 'never', replay: 'note', needs: ['viewer', 'model'] } as const;
const READ = ['palette', 'mcp', 'script'] as const;
const WRITE = ['palette', 'mcp'] as const;

const SHOT: OpSchema = { type: 'string', maxLength: 120, description: 'The shot: its name, its id or its 1-based position in the list.' };
const OVER: OpSchema = { type: 'number', minimum: 0, maximum: 600, 'x-unit': 's', description: 'Seconds the camera takes to get there; 0 jumps. The navigation move time when absent.' };
const NORTH: OpSchema = { type: 'string', enum: ['project', 'true'], default: 'project', description: 'Which north the azimuth counts from: the model\'s own (project) or true north from the map alignment.' };
const TRUE_NORTH: OpSchema = { type: 'number', minimum: -360, maximum: 360, 'x-unit': 'deg', description: 'With north true: the bearing of the model north from true north. The map alignment gives it when absent.' };
const params = (properties: Record<string, OpSchema>, required: string[] = []): OpParamsSchema => ({ type: 'object', properties, ...(required.length ? { required } : {}), additionalProperties: false });

/** The output options of a still, shared by still.take and still.batch. Each one overrides the output of the shot. */
const OUTPUT: Record<string, OpSchema> = {
  width: { type: 'integer', minimum: 0, maximum: 16384, 'x-unit': 'px', description: 'Width in pixels. The output of the shot, else the window width times scale.' },
  height: { type: 'integer', minimum: 0, maximum: 16384, 'x-unit': 'px', description: 'Height in pixels. The output of the shot, else the window height times scale.' },
  scale: { type: 'number', minimum: 0.1, maximum: 8, description: 'Times the window size, for a side that is not given.' },
  format: { type: 'string', enum: ['png', 'jpg'], description: 'The file format; png when absent.' },
  background: { type: 'string', format: 'colour', description: 'A colour like #ffffff that replaces the background of the view.' },
  transparent: { type: 'boolean', description: 'A png with no background behind the model.' },
  hud: { type: 'boolean', description: 'Draw the caption (the title and subtitle of the shot) over the picture.' },
};

export const SHOT_OPS: AnyOp[] = [
  {
    ...base, id: 'shot.list', label: 'Shots: list', group: 'Views', effect: 'read', surfaces: [...READ], load: load('shotList'),
    description: 'The shots of this model in order, with their tags, caption and 4D date. A shot is a saved view.',
    params: params({ tag: { type: 'string', maxLength: 60, description: 'Only the shots with this tag.' } }),
    result: { type: 'object', properties: { shots: { type: 'array' }, count: { type: 'integer' } } },
  },
  {
    ...base, id: 'shot.get', label: 'Shot: read fields', group: 'Views', effect: 'read', surfaces: [...READ], load: load('shotGet'),
    description: 'The fields of a shot by path (camera.position, camera.azimuth, caption.title, output.width ...) and its camera angles. Without paths: all fields.',
    params: params({ shot: SHOT, paths: { type: 'array', items: { type: 'string' }, description: 'The field paths to read; the own fields of the shot and the view settings it sets when absent.' }, north: NORTH, trueNorth: TRUE_NORTH }, ['shot']),
    result: { type: 'object', properties: { id: { type: 'string' }, name: { type: 'string' }, fields: { type: 'object' }, angles: { type: 'object' } } },
  },
  {
    ...base, id: 'shot.describe', label: 'Shots: describe the fields', group: 'Views', effect: 'read', needs: [], surfaces: [...READ, 'cli'], load: load('shotDescribe'),
    description: 'Every field a shot has: its path, type, default, unit and help. With a shot, also its value. This is the registry the edit dialog and shot.set use.',
    params: params({ shot: { ...SHOT, description: 'A shot to read the values of; none gives the types only.' }, group: { type: 'string', maxLength: 40, description: 'Only one group: Name, Camera, Caption, Output, Content or View settings.' } }),
    result: { type: 'object', properties: { fields: { type: 'array' }, count: { type: 'integer' } } },
  },
  {
    ...base, id: 'camera.get', label: 'Camera: read angles', group: 'Views', effect: 'read', surfaces: [...READ], needs: ['viewer'], load: load('cameraGet'),
    description: 'The live camera: position, target, field of view, lens, and the angles azimuth, elevation, roll and distance. Azimuth 0 looks north, 90 east; elevation 90 looks straight down.',
    params: params({ north: NORTH, trueNorth: TRUE_NORTH }),
    result: { type: 'object', properties: { position: { type: 'array' }, target: { type: 'array' }, up: { type: 'array' }, fov: { type: 'number' }, lens: { type: 'number' }, ortho: { type: 'boolean' }, azimuth: { type: 'number' }, elevation: { type: 'number' }, roll: { type: 'number' }, distance: { type: 'number' } } },
  },
  {
    ...base, id: 'shot.go', label: 'Go to a shot', group: 'Views', effect: 'view', surfaces: [...READ], needs: ['viewer'], load: load('shotGo'),
    description: 'Restores a shot: the camera, cuts, modes, selection and hides. The camera flies there over the time given.',
    params: params({ shot: SHOT, over: OVER, animate: { type: 'boolean', default: true, description: 'Fly there (true) or jump (false).' } }, ['shot']),
    result: { type: 'object', properties: { name: { type: 'string' }, missing: { type: 'integer' }, skipped: { type: 'integer' } } },
  },
  {
    ...base, id: 'camera.angles', label: 'Camera: set angles', group: 'Views', effect: 'view', surfaces: [...READ], needs: ['viewer'], load: load('cameraAngles'),
    description: 'Sets any of azimuth, elevation, distance, roll, field of view or lens of the live camera; the rest stays. The camera turns about its target. Azimuth 0 looks north, 90 east; elevation is the height above the target level.',
    params: params({
      azimuth: { type: 'number', 'x-unit': 'deg', description: 'Compass bearing the camera looks towards: 0 north, 90 east, 180 south, -90 west. Wraps.' },
      elevation: { type: 'number', minimum: -90, maximum: 90, 'x-unit': 'deg', description: 'Angle above the level of the target: 0 level, 90 straight above.' },
      distance: { type: 'number', minimum: 0.01, maximum: 1000000, 'x-unit': 'm', description: 'Metres from the camera to its target.' },
      roll: { type: 'number', 'x-unit': 'deg', description: 'Turns the picture about the line of sight, clockwise when positive.' },
      fov: { type: 'number', minimum: 1, maximum: 170, 'x-unit': 'deg', description: 'Vertical field of view in degrees.' },
      lens: { type: 'number', minimum: 4, maximum: 2000, 'x-unit': 'mm', description: 'Focal length in millimetres, 35 mm equivalent. Instead of fov.' },
      over: OVER, north: NORTH, trueNorth: TRUE_NORTH,
    }),
    result: { type: 'object', properties: { azimuth: { type: 'number' }, elevation: { type: 'number' }, roll: { type: 'number' }, distance: { type: 'number' }, fov: { type: 'number' }, lens: { type: 'number' } } },
  },
  {
    ...base, id: 'camera.named', label: 'Camera: named view', group: 'Views', effect: 'view', surfaces: [...READ], needs: ['viewer'], load: load('cameraNamed'),
    description: 'Turns the camera to top, bottom, front, back, left, right or iso (iso ne, iso nw, iso se, iso sw), as the view cube does. With fit the box of the selection or of the model fills the picture.',
    params: params({
      name: { type: 'string', enum: ['top', 'bottom', 'front', 'back', 'left', 'right', 'iso', 'iso ne', 'iso nw', 'iso se', 'iso sw'], description: 'The view.' },
      fit: { type: 'string', enum: ['none', 'selection', 'model'], default: 'none', description: 'none keeps the target and distance; selection or model fits that box.' },
      over: OVER,
    }, ['name']),
    result: { type: 'object', properties: { azimuth: { type: 'number' }, elevation: { type: 'number' }, distance: { type: 'number' } } },
  },
  {
    ...base, id: 'shot.save', label: 'Shot: save', group: 'Views', effect: 'write', surfaces: [...WRITE], ledger: 'domain', needs: ['viewer', 'model'], load: load('shotSave'),
    description: 'Saves the current view as a shot with a name, and sets any fields you give (caption.title, tags, output.width ...).',
    params: params({ name: { type: 'string', maxLength: 120, 'x-private': true, description: 'The name; the next free "View N" when empty.' }, fields: { type: 'object', description: 'Field path to value, for example {"caption.title": "Plant room", "tags": "plan, report"}.' } }),
    result: { type: 'object', properties: { id: { type: 'string' }, name: { type: 'string' }, count: { type: 'integer' } } },
  },
  {
    ...base, id: 'shot.set', label: 'Shot: set fields', group: 'Views', effect: 'write', surfaces: [...WRITE], ledger: 'domain', load: load('shotSet'),
    description: 'Sets one field of a shot by path (path and value) or several (fields). The value is checked against the field; null clears an optional one. The angle fields move the camera about its target.',
    params: params({
      shot: SHOT,
      path: { type: 'string', maxLength: 80, description: 'The field path, for example camera.azimuth. shot.describe lists them.' },
      value: { description: 'The value: a number, text, yes or no, or a list. Text such as "35 mm" is read.' },
      fields: { type: 'object', description: 'Several fields at once: path to value.' },
      north: NORTH, trueNorth: TRUE_NORTH,
    }, ['shot']),
    result: { type: 'object', properties: { name: { type: 'string' }, changed: { type: 'array' } } },
  },
  {
    ...base, id: 'shot.rename', label: 'Shot: rename', group: 'Views', effect: 'write', surfaces: [...WRITE], ledger: 'domain', load: load('shotRename'),
    description: 'Renames a shot. A name that is taken gets a number.',
    params: params({ shot: SHOT, name: { type: 'string', maxLength: 120, 'x-private': true, description: 'The new name.' } }, ['shot', 'name']),
    result: { type: 'object', properties: { name: { type: 'string' } } },
  },
  {
    ...base, id: 'shot.duplicate', label: 'Shot: duplicate', group: 'Views', effect: 'write', surfaces: [...WRITE], ledger: 'domain', load: load('shotDuplicate'),
    description: 'Copies a shot, without its drawings, to the place after it.',
    params: params({ shot: SHOT }, ['shot']),
    result: { type: 'object', properties: { id: { type: 'string' }, name: { type: 'string' } } },
  },
  {
    ...base, id: 'shot.delete', label: 'Shot: delete', group: 'Views', effect: 'destructive', surfaces: [...WRITE], ledger: 'run', load: load('shotDelete'),
    description: 'Deletes a shot. Its drawings stay with the Drawings list.',
    params: params({ shot: SHOT }, ['shot']),
    result: { type: 'object', properties: { name: { type: 'string' }, count: { type: 'integer' } } },
  },
  {
    ...base, id: 'shot.move', label: 'Shot: move in the list', group: 'Views', effect: 'write', surfaces: [...WRITE], ledger: 'domain', load: load('shotMove'),
    description: 'Moves a shot to a position of the list (1 is the first).',
    params: params({ shot: SHOT, to: { type: 'integer', minimum: 1, maximum: 10000, description: 'The new position, 1-based.' } }, ['shot', 'to']),
    result: { type: 'object', properties: { name: { type: 'string' }, position: { type: 'integer' } } },
  },
  {
    ...base, id: 'still.take', label: 'Take a still', group: 'Export', effect: 'export', surfaces: ['palette', 'mcp', 'script'], needs: ['viewer', 'model'], load: load('stillTake'),
    description: 'Saves a picture of a shot, or of the view as it is now, at a size: png or jpg, with a background colour or transparent, with the caption if asked. The file is named after the shot. The screen keeps its size.',
    params: params({
      shot: { ...SHOT, description: 'The shot to take; the current view when absent. The view goes back as it was afterwards.' },
      name: { type: 'string', maxLength: 80, description: 'The file name without the extension; the shot name, or "still", when absent.' },
      ...OUTPUT,
      title: { type: 'string', maxLength: 200, description: 'A caption title for this still; the title of the shot when absent.' },
      subtitle: { type: 'string', maxLength: 400, description: 'A caption subtitle for this still.' },
    }),
    result: { type: 'object', properties: { file: { type: 'string' }, width: { type: 'integer' }, height: { type: 'integer' }, bytes: { type: 'integer' }, format: { type: 'string' } } },
  },
  {
    ...base, id: 'still.batch', label: 'Take stills of many shots', group: 'Export', effect: 'export', surfaces: ['palette', 'mcp', 'script'], needs: ['viewer', 'model'], load: load('stillBatch'),
    description: 'Takes a still of each shot you name, or of the shots with a tag, or of all, and saves them in one zip. Each shot keeps its own output unless you give one. The view goes back as it was afterwards.',
    params: params({
      shots: { type: 'array', items: { type: 'string' }, description: 'Shot names, ids or positions.' },
      tags: { type: 'array', items: { type: 'string' }, description: 'Every shot that has one of these tags.' },
      all: { type: 'boolean', default: false, description: 'Every shot.' },
      name: { type: 'string', maxLength: 80, default: 'stills', description: 'The zip file name without the extension.' },
      ...OUTPUT,
    }),
    result: { type: 'object', properties: { file: { type: 'string' }, count: { type: 'integer' }, files: { type: 'array' }, bytes: { type: 'integer' } } },
  },
] as AnyOp[];
