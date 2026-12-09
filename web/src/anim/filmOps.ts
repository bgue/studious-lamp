// Manifests of the film operators: record a fly-through or a saved script to a video or picture files with the options of the Record dialog,
// and drive the playing film (play, pause, stop, seek, state). A film is whatever the score player is playing: a fly-through, a script or the 4D film.
// Data only: the implementations are in `filmOpsImpl.ts`. `film.state` is a read operator; play, pause, stop and seek are view operators and have the
// `script` surface; `film.record` is an export operator (`export film.record(...)` in a script). `film.picture` is an older operator (ops/toolOps.ts).

import type { AnyOp, OpSchema } from '../ops/types';
import { params } from '../ops/opKit';

const load = (k: string) => (): Promise<never> => import('./filmOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const base: Pick<AnyOp, 'version' | 'group' | 'undo' | 'ledger' | 'replay' | 'needs'> = { version: 1, group: 'Film', undo: 'none', ledger: 'never', replay: 'note', needs: ['viewer', 'model'] };
const VIEW = ['palette', 'mcp', 'script'] as const;

const SOURCE: OpSchema = { type: 'string', enum: ['flythrough', 'script'], default: 'flythrough', description: 'What to use: a fly-through (by name, the active one when absent) or a script (a saved one by name, else the text in the Script tab).' };
const FT: OpSchema = { type: 'string', maxLength: 120, description: 'With source flythrough: the name, id or 1-based position. The active fly-through when absent.' };
const SCRIPT: OpSchema = { type: 'string', maxLength: 60, description: 'With source script: the name of a saved script. The text in the Script tab when absent.' };
const SCRIPT_PARAMS: OpSchema = { type: 'object', description: 'Values for the param lines of the script, by name.' };

export const FILM_OPS: AnyOp[] = [
  {
    ...base, id: 'film.record', label: 'Film: record', effect: 'export', surfaces: [...VIEW], load: load('filmRecord'),
    description: 'Records a fly-through or a script frame by frame at a fixed step and hands out the video (mp4 or webm) or a zip of png frames. The options are those of the Record dialog; with dryRun nothing is recorded and the frame count and size are returned.',
    params: params({
      source: SOURCE, flythrough: FT, script: SCRIPT, scriptParams: SCRIPT_PARAMS,
      size: { type: 'string', maxLength: 12, default: '1920x1080', description: 'window, or WxH in pixels such as 1920x1080 (16 to 16384 a side). The picture is made even and fitted to what the graphics card allows.' },
      fps: { type: 'integer', minimum: 1, maximum: 120, default: 30, description: 'Frames per second.' },
      quality: { type: 'string', enum: ['low', 'medium', 'high'], default: 'medium', description: 'The bitrate of a video.' },
      format: { type: 'string', enum: ['auto', 'mp4', 'webm', 'png'], default: 'auto', description: 'auto picks mp4 where the browser can make it, else webm. png makes a numbered frame sequence in a zip.' },
      hud: { type: 'boolean', default: true, description: 'Draw the captions, labels and progress bar into the frames.' },
      name: { type: 'string', maxLength: 80, 'x-private': true, description: 'The file name without the extension. The name of the fly-through or script when empty.' },
      dryRun: { type: 'boolean', default: false, description: 'Only count: return the duration, the frames, the picture size and a rough file size.' },
    }),
    result: { type: 'object', properties: { recorded: { type: 'boolean' }, file: { type: 'string' }, bytes: { type: 'integer' }, frames: { type: 'integer' }, width: { type: 'integer' }, height: { type: 'integer' }, fps: { type: 'integer' }, duration: { type: 'number' }, megabytes: { type: 'number' }, path: { type: 'string' }, message: { type: 'string' } } },
  },
  {
    ...base, id: 'film.state', label: 'Film: read the state', effect: 'read', needs: ['viewer'], surfaces: [...VIEW], load: load('filmState'),
    description: 'Whether a film is playing or paused, the time into it and its length, and whether a recording is running.',
    params: params({}),
    result: { type: 'object', properties: { playing: { type: 'boolean' }, paused: { type: 'boolean' }, time: { type: 'number' }, duration: { type: 'number' }, recording: { type: 'boolean' } } },
  },
  {
    ...base, id: 'film.play', label: 'Film: play', effect: 'view', surfaces: [...VIEW], load: load('filmPlay'),
    description: 'Carries on a paused film, or starts a fly-through or a script from the beginning (or from a time).',
    params: params({ source: SOURCE, flythrough: FT, script: SCRIPT, scriptParams: SCRIPT_PARAMS, from: { type: 'number', minimum: 0, maximum: 86400, 'x-unit': 's', description: 'Start at this time into the film. A paused film carries on from where it is.' }, loop: { type: 'boolean', default: false, description: 'Play again and again (a fly-through).' } }),
    result: { type: 'object', properties: { playing: { type: 'boolean' }, resumed: { type: 'boolean' }, source: { type: 'string' } } },
  },
  {
    ...base, id: 'film.pause', label: 'Film: pause', effect: 'view', needs: ['viewer'], surfaces: [...VIEW], load: load('filmPause'),
    description: 'Pauses the playing film where it is.',
    params: params({}),
    result: { type: 'object', properties: { paused: { type: 'boolean' }, time: { type: 'number' } } },
  },
  {
    ...base, id: 'film.stop', label: 'Film: stop', effect: 'view', needs: ['viewer'], surfaces: [...VIEW], load: load('filmStop'),
    description: 'Stops the film and puts the view back as it was before it started.',
    params: params({}),
    result: { type: 'object', properties: { playing: { type: 'boolean' } } },
  },
  {
    ...base, id: 'film.seek', label: 'Film: go to a time', effect: 'view', needs: ['viewer'], surfaces: [...VIEW], load: load('filmSeek'),
    description: 'Jumps the playing film to a time, given in seconds or as a fraction of its length.',
    params: params({ time: { type: 'number', minimum: 0, maximum: 86400, 'x-unit': 's', description: 'Seconds into the film.' }, fraction: { type: 'number', minimum: 0, maximum: 1, description: 'A fraction of the length, 0 to 1. Instead of time.' } }),
    result: { type: 'object', properties: { time: { type: 'number' }, duration: { type: 'number' } } },
  },
];
