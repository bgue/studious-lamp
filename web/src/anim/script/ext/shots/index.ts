// The shots extension (docs-features/animation-script-ext-shots.md): the statement `camera`, which sets the camera by angles or by a named view.
//
//   camera azimuth 45 elevation 30 [distance 20 m] [roll 0] [lens 35 mm | fov 40] [over 2 s]      any subset, in any order
//   camera top|bottom|front|back|left|right|iso [ne|nw|se|sw] [fit selection|model] [over 2 s]
//
// The angles are those of src/shots/angles.ts (header: azimuth 0 looks north, 90 east; elevation 90 looks straight down; roll turns the picture
// clockwise). The statement compiles to one `camera` cue (`to: { angles }`); the viewer works out the move from the camera it has when the cue starts,
// so the camera turns about its target and an unnamed angle stays as it is. `fly to shot "Name"` is a kernel form of `fly to view` (parser.ts).

import { nearest } from '../../diagnostics';
import { NAMED_VIEWS, lensToFov } from '../../../../shots/angles';
import type { CameraAngles } from '../../../score';
import { makeError } from '../registry';
import type { CompileCtx, DiagnosticTemplate, Length, Num, ParseCtx, ScriptExtension, Span } from '../types';

type AngleKey = 'azimuth' | 'elevation' | 'roll' | 'fov' | 'lens';
interface CameraNode extends Span {
  angles: Partial<Record<AngleKey, Num>>;
  distance?: Length;
  named?: string;
  namedAt?: Span;
  fit?: 'selection' | 'model';
  over?: Num;
}

const ANGLE_WORDS: readonly AngleKey[] = ['azimuth', 'elevation', 'roll', 'fov', 'lens'];
const FACES = ['top', 'bottom', 'front', 'back', 'left', 'right', 'iso'];
const CORNERS = ['ne', 'nw', 'se', 'sw'];
const WORDS = [...ANGLE_WORDS, 'distance', 'over', 'fit', ...FACES];
const DEFAULT_SECONDS = 2;
const RANGE: Record<string, { min: number; max: number; unit: string }> = {
  elevation: { min: -90, max: 90, unit: 'degrees' },
  fov: { min: 1, max: 170, unit: 'degrees' },
  lens: { min: 4, max: 2000, unit: 'mm' },
  distance: { min: 0.01, max: 1e6, unit: 'm' },
};

export const SHOTS_DIAGNOSTICS: Record<string, DiagnosticTemplate> = {
  'shots.empty': { severity: 'error', message: 'A camera statement needs an angle or a named view.', hint: 'For example: camera azimuth 45 elevation 30, or camera top fit selection.' },
  'shots.expected': { severity: 'error', message: 'Expected an angle word or a named view, found {found}.', hint: '{dym} The words are azimuth, elevation, distance, roll, lens, fov, over, fit, and the views top, bottom, front, back, left, right and iso.' },
  'shots.twice': { severity: 'error', message: '`{word}` is given twice in this camera statement.', hint: 'Give each angle once.' },
  'shots.range': { severity: 'error', message: 'The {what} {value} is outside {min} to {max} {unit}.', hint: '{rule}' },
  'shots.unknown-view': { severity: 'error', message: '"{name}" is not a named view.', hint: '{dym} The views are top, bottom, front, back, left, right and iso (iso ne, iso nw, iso se, iso sw).' },
  'shots.conflict': { severity: 'error', message: 'A named view sets the direction, so `{word}` cannot be given with it.', hint: 'Write camera {name} to turn to the view, or camera azimuth ... elevation ... for your own angles. `roll`, `distance`, `lens` and `fov` can go with a view.' },
  'shots.fit-needs-view': { severity: 'error', message: '`fit` needs a named view.', hint: 'For example: camera top fit selection. With angles, use `fly to <elements>` to frame things.' },
  'shots.fit-what': { severity: 'error', message: 'Expected `selection` or `model` after `fit`, found {found}.', hint: 'For example: camera iso ne fit model.' },
  'shots.lens-and-fov': { severity: 'error', message: '`lens` and `fov` both set the field of view.', hint: 'Give one of them.' },
};

function found(p: ParseCtx): string {
  const t = p.cursor.peek();
  return t ? `\`${t.text}\`` : 'the end of the line';
}

function parseCamera(p: ParseCtx): CameraNode {
  const c = p.cursor;
  const first = c.peek();
  if (!first) throw p.fail('shots.empty');
  const node: CameraNode = { angles: {}, line: first.line, col: first.col, end: first.end };
  const seen = new Set<string>();
  const once = (w: string, t: Span): void => {
    if (seen.has(w)) throw p.fail('shots.twice', { word: w }, t);
    seen.add(w);
  };
  while (!c.atEnd) {
    const t = c.peek()!;
    const w = c.word();
    if ((ANGLE_WORDS as readonly string[]).includes(w)) {
      once(w, t);
      c.next();
      if (c.atEnd) throw p.fail('shots.expected', { found: 'the end of the line' }, t);
      node.angles[w as AngleKey] = p.expr();
      c.eatWord('degrees', 'degree', 'deg');
      if (w === 'lens') c.eatWord('mm');
    } else if (w === 'distance') {
      once(w, t);
      c.next();
      node.distance = p.length();
    } else if (w === 'over') {
      once(w, t);
      c.next();
      node.over = p.quantity();
    } else if (w === 'fit') {
      once(w, t);
      c.next();
      const what = c.eatWord('selection', 'model');
      if (!what) throw p.fail('shots.fit-what', { found: found(p) });
      node.fit = what.text.toLowerCase() as 'selection' | 'model';
    } else if (FACES.includes(w)) {
      once('view', t);
      c.next();
      let name = w;
      let last: Span = t;
      if (w === 'iso') {
        const k = c.eatWord(...CORNERS);
        if (k) {
          name = `iso ${k.text.toLowerCase()}`;
          last = k;
        }
      }
      node.named = name;
      node.namedAt = { line: t.line, col: t.col, end: last.end };
    } else {
      const near = t.type === 'word' ? nearest(t.text, WORDS) : [];
      throw makeError('shots.expected', { found: found(p) }, t, { suggestions: near.map((n) => `${n}`), expected: WORDS });
    }
  }
  node.end = c.last().end;
  if (!seen.size) throw p.fail('shots.empty', {}, first);
  return node;
}

function checkRange(c: CompileCtx, what: string, value: number, at: Span, rule: string): number {
  const r = RANGE[what];
  if (r && (value < r.min || value > r.max)) throw c.err('shots.range', at, { what, value: Math.round(value * 1000) / 1000, min: r.min, max: r.max, unit: r.unit, rule });
  return value;
}

function compileCamera(node: CameraNode, c: CompileCtx, t: number): number {
  const a: CameraAngles = {};
  if (node.named) {
    const hit = NAMED_VIEWS.includes(node.named);
    if (!hit) throw makeError('shots.unknown-view', { name: node.named }, node.namedAt!, { suggestions: nearest(node.named, NAMED_VIEWS) });
    for (const w of ['azimuth', 'elevation'] as const) {
      const n = node.angles[w];
      if (n) throw c.err('shots.conflict', n, { word: w, name: node.named });
    }
    a.named = node.named;
    if (node.fit) a.fit = node.fit;
  } else if (node.fit) {
    throw c.err('shots.fit-needs-view', node);
  }
  const num = (w: 'azimuth' | 'elevation' | 'roll' | 'fov' | 'lens'): number | undefined => (node.angles[w] ? c.num(node.angles[w]!) : undefined);
  const az = num('azimuth');
  if (az !== undefined) a.azimuth = az;
  const el = num('elevation');
  if (el !== undefined) a.elevation = checkRange(c, 'elevation', el, node.angles.elevation!, 'Elevation is the height of the camera above the level of the target: 0 level, 90 straight above, -90 straight below.');
  const roll = num('roll');
  if (roll !== undefined) a.roll = roll;
  if (node.angles.fov && node.angles.lens) throw c.err('shots.lens-and-fov', node.angles.lens);
  const fov = num('fov');
  if (fov !== undefined) a.fov = checkRange(c, 'fov', fov, node.angles.fov!, 'The field of view is the vertical opening of the lens in degrees.');
  const lens = num('lens');
  if (lens !== undefined) a.fov = lensToFov(checkRange(c, 'lens', lens, node.angles.lens!, 'The lens is the focal length of a 35 mm camera: 24 is wide, 50 is normal, 135 is long.'));
  if (node.distance) a.distance = checkRange(c, 'distance', c.metres(node.distance), node.distance, 'The distance is how far the camera stands from its target, in metres.');
  const dur = c.secs(node.over, DEFAULT_SECONDS, 'The time');
  c.emit({ kind: 'camera', at: t, dur, ease: 'inOut', to: { angles: a } }, node);
  return t + dur;
}

export const SHOTS_EXTENSION: ScriptExtension = {
  ns: 'shots',
  title: 'Shots',
  summary: 'The camera by angles or by a named view of the cube.',
  statements: [
    {
      word: 'camera',
      kind: 'shots.camera',
      usage: 'camera azimuth 45 elevation 30 [distance 20 m] [roll 0] [lens 35 mm] [over 2 s]   |   camera top|front|iso ne [fit selection|model] [over 2 s]',
      parse: parseCamera,
      compile: (node, c, t) => compileCamera(node as CameraNode, c, t),
    },
  ],
  diagnostics: SHOTS_DIAGNOSTICS,
  help: [
    {
      id: 'shots.camera.angles',
      group: 'Shots',
      syntax: 'camera azimuth 45 elevation 30 [distance 20 m] [roll 0] [lens 35 mm | fov 40] [over 2 s]',
      summary: 'Turn the camera about its target to these angles. Any subset, in any order; the angles you leave out stay. Azimuth is the compass bearing the camera looks towards (0 north, 90 east, -90 west), elevation the height above the level of the target (90 looks straight down), roll turns the picture clockwise.',
      example: 'camera azimuth 45 elevation 30 distance 20 m over 3 seconds',
    },
    {
      id: 'shots.camera.named',
      group: 'Shots',
      syntax: 'camera top|bottom|front|back|left|right|iso [ne|nw|se|sw] [fit selection|model] [over 2 s]',
      summary: 'Turn the camera to a view of the view cube. `iso` is `iso se`, the Top Front Right corner. With `fit` the selection or the model fills the picture; without it the target and distance stay.',
      example: 'camera iso ne fit model over 2 seconds',
    },
  ],
  examples: [
    { name: 'Turn around the plant room', text: ['camera iso ne fit model over 2 seconds', 'camera azimuth 90 over 3 seconds', 'camera azimuth 180 elevation 15 distance 12 m over 3 seconds', 'camera top over 2 seconds'].join('\n') },
  ],
  grammar: { ebnf: '', keywords: ['camera', 'azimuth', 'elevation', 'distance', 'roll', 'lens', 'fov', 'fit', 'top', 'bottom', 'front', 'back', 'left', 'right', 'iso', 'ne', 'nw', 'se', 'sw', 'mm'] },
};
