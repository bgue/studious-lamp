// The shot registry: every editable field of a shot, by path (docs-features/shots.md). A shot is a saved view (src/views/model.ts) with a
// few optional extras, kept in the same store. The registry describes each field once (type, default, range, unit, help) and says how to read it
// from a shot and how to write it into a copy of one, so that the edit dialog, the operators (`shot.get`, `shot.set`, `shot.describe`), the
// docs table and a script all work from one description. Pure: no DOM, no three.js, no storage. Tested in tests/shots-registry.test.ts.
//
// Paths. Stored fields have the shape of the saved view (`name`, `camera.position`, `caption.title`, `output.width`, `tags`...). The
// camera also has VIRTUAL fields, computed from the position, target and up (src/shots/angles.ts): `camera.azimuth`, `camera.elevation`,
// `camera.roll`, `camera.distance` and `camera.lens`. Reading one computes it; writing one moves the camera about its target (the target stays;
// `camera.lens` changes the field of view). The angle conventions are in the header of angles.ts.
//
// View settings. Every `view.*` setting that a film may change (`film: true` in src/settings/defs/view.ts) is also a field of a shot, with the
// canonical path (`view.xray.enabled`, `view.sightlines.alphaMax`, `view.modes.peel.slope`), its type, range and help taken from the settings
// registry, in the group "View settings". The values live in the params snapshot (`shot.params`, the `xray-params/1` subset the view stores)
// under the OLD params paths (`sightlines.alphaMax`, `viewModes.peel.slope`), so an older viewer still restores a shot edited here. A snapshot
// that does not mention a setting leaves it alone when the shot is restored; the field then reads as the default and can be set or cleared.

import { settingsRegistry } from '../settings/registry';
import { checkField, createFieldRegistry, fieldTypeText, getPath, parseField, setPath, wrapDegrees } from '../registry/field';
import type { FieldDef } from '../registry/field';
import type { SettingDef } from '../settings/types';
import type { SavedView, ShotOutput, Vec3 } from '../views/model';
import { roundVec } from '../views/model';
import { fovToLens, fromAngles, lensToFov, toAngles, withAngles } from './angles';
import type { NorthOption, Pose } from './angles';

export interface ShotContext {
  /** Which north the azimuth is counted from (default: project north). */
  north?: NorthOption;
  /** The time stamped on `updated` by a change (default: now). */
  now?: Date;
}

export interface ShotFieldDef extends FieldDef {
  /** Where the field sits in a form: Name, Camera, Caption, Output, Content. */
  group: string;
  /** Computed from other fields (the camera angles): reading is exact, writing moves the camera. */
  virtual?: boolean;
  /** A wrapping angle: any number is accepted and brought into -180..180. */
  wrap?: boolean;
  /** `null` takes the value away (the field is then absent from the stored shot). */
  optional?: boolean;
  /** The stored value, or the default when the shot has none. */
  get(shot: SavedView, ctx: ShotContext): unknown;
  /** A copy of the shot with the (already checked) value. */
  set(shot: SavedView, value: unknown, ctx: ShotContext): SavedView;
  /** More than the type says: a text that is not a good value. */
  check?(value: unknown): string | null;
  /** Take the value away. Absent: the field is not optional. */
  clear?(shot: SavedView): SavedView;
}

export const shotRegistry = createFieldRegistry<ShotFieldDef>('shot field');

// ---------------------------------------------------------------- helpers

const DEFAULT_FOV = 50;
const poseOf = (s: SavedView): Pose => ({ position: [...s.camera.position], target: [...s.camera.target], up: [...s.camera.up], fov: s.camera.fov, ortho: s.camera.ortho });
const withPose = (s: SavedView, p: Pose): SavedView => ({
  ...s,
  camera: { position: roundVec(p.position), target: roundVec(p.target), up: roundVec(p.up, 1e-6), fov: Math.round(p.fov * 1e6) / 1e6, ortho: s.camera.ortho },
});
/** Levenshtein distance (kept here: modules outside the script code do not import src/anim/script). */
function editDistance(a: string, b: string): number {
  let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    for (let j = 1; j <= b.length; j++) cur[j] = Math.min(prev[j]! + 1, cur[j - 1]! + 1, prev[j - 1]! + (a[i - 1] === b[j - 1] ? 0 : 1));
    prev = cur;
  }
  return prev[b.length]!;
}

/** Angles and distances read to 0.0001, so the rounding of the stored camera (1e-6 m) is not a difference. */
const r4 = (n: number): number => Math.round(n * 1e4) / 1e4;
const without = <T extends object>(o: T, k: keyof T): T => {
  const c = { ...o };
  delete c[k];
  return c;
};

function setOutput<K extends keyof ShotOutput>(s: SavedView, k: K, v: ShotOutput[K]): SavedView {
  return { ...s, output: { ...(s.output ?? {}), [k]: v } };
}
function clearOutput(s: SavedView, k: keyof ShotOutput): SavedView {
  if (!s.output) return s;
  const o = without(s.output, k);
  return Object.keys(o).length ? { ...s, output: o } : without(s, 'output');
}
function clearCaption(s: SavedView, k: 'title' | 'subtitle'): SavedView {
  if (!s.caption) return s;
  const c = without(s.caption, k);
  return Object.keys(c).length ? { ...s, caption: c } : without(s, 'caption');
}

const NO_DEFAULT_VEC: Vec3 = [0, 0, 0];

// ---------------------------------------------------------------- the fields

const OUTPUT_DEFAULT = { width: 0, height: 0, scale: 1, format: 'png', background: '#ffffff', transparent: false, hud: false } as const;

shotRegistry.define(
  {
    path: 'name', kind: 'text', default: 'View', label: 'Name', group: 'Name', maxLength: 120,
    help: 'The name of the shot. It is unique in the list and gives the file name of its still.',
    get: (s) => s.name,
    set: (s, v) => ({ ...s, name: String(v).trim() }),
    check: (v) => (String(v).trim() === '' ? 'name: a shot needs a name' : null),
  },
  {
    path: 'camera.position', kind: 'vec3', default: [10, 8, 10], label: 'Camera position', group: 'Camera', unit: 'm',
    help: 'Where the camera stands, in viewer metres (x east, y up, z south). Prefer the angle fields to move it round the target.',
    get: (s) => [...s.camera.position],
    set: (s, v) => ({ ...s, camera: { ...s.camera, position: roundVec(v as Vec3) } }),
  },
  {
    path: 'camera.target', kind: 'vec3', default: NO_DEFAULT_VEC, label: 'Camera target', group: 'Camera', unit: 'm',
    help: 'The point the camera looks at, in viewer metres. The angles turn the camera about it.',
    get: (s) => [...s.camera.target],
    set: (s, v) => ({ ...s, camera: { ...s.camera, target: roundVec(v as Vec3) } }),
  },
  {
    path: 'camera.up', kind: 'vec3', default: [0, 1, 0], label: 'Camera up', group: 'Camera',
    help: 'The direction that points up on the screen. It is [0, 1, 0] unless the camera is rolled.',
    get: (s) => [...s.camera.up],
    set: (s, v) => ({ ...s, camera: { ...s.camera, up: roundVec(v as Vec3) } }),
    check: (v) => (Math.hypot(...(v as Vec3)) < 1e-6 ? 'camera.up: needs a direction, not [0, 0, 0]' : null),
  },
  {
    path: 'camera.fov', kind: 'angle', default: DEFAULT_FOV, label: 'Field of view', group: 'Camera', min: 1, max: 170, unit: 'deg',
    help: 'The vertical opening of the lens in degrees. A small value zooms in. The lens field shows the same value in millimetres.',
    get: (s) => s.camera.fov,
    set: (s, v) => ({ ...s, camera: { ...s.camera, fov: Number(v) } }),
  },
  {
    path: 'camera.ortho', kind: 'boolean', default: false, label: 'Flat projection', group: 'Camera',
    help: 'On: parallel lines stay parallel, as in a drawing. The viewer does it with a very narrow lens.',
    get: (s) => s.camera.ortho,
    set: (s, v) => ({ ...s, camera: { ...s.camera, ortho: v === true } }),
  },
  {
    path: 'camera.azimuth', kind: 'angle', default: 0, label: 'Azimuth', group: 'Camera', min: -180, max: 180, unit: 'deg', virtual: true, wrap: true,
    help: 'The compass bearing the camera looks towards: 0 north, 90 east, 180 south, -90 west. Any number wraps into -180 to 180.',
    get: (s, c) => r4(toAngles(s.camera, c.north).azimuth),
    set: (s, v, c) => withPose(s, withAngles(poseOf(s), { azimuth: Number(v) }, c.north)),
  },
  {
    path: 'camera.elevation', kind: 'angle', default: 0, label: 'Elevation', group: 'Camera', min: -90, max: 90, unit: 'deg', virtual: true,
    help: 'How high the camera stands above the level of the target: 0 level, 90 straight above (Top), -90 straight below.',
    get: (s, c) => r4(toAngles(s.camera, c.north).elevation),
    set: (s, v, c) => withPose(s, withAngles(poseOf(s), { elevation: Number(v) }, c.north)),
  },
  {
    path: 'camera.roll', kind: 'angle', default: 0, label: 'Roll', group: 'Camera', min: -180, max: 180, unit: 'deg', virtual: true, wrap: true,
    help: 'Turns the picture about the line of sight. A positive value turns it clockwise. 0 keeps the horizon level.',
    get: (s, c) => r4(toAngles(s.camera, c.north).roll),
    set: (s, v, c) => withPose(s, withAngles(poseOf(s), { roll: Number(v) }, c.north)),
  },
  {
    path: 'camera.distance', kind: 'number', default: 15, label: 'Distance', group: 'Camera', min: 0.01, max: 1e6, unit: 'm', virtual: true,
    help: 'How far the camera stands from its target, in metres. The direction stays.',
    get: (s, c) => r4(toAngles(s.camera, c.north).distance),
    set: (s, v, c) => withPose(s, withAngles(poseOf(s), { distance: Number(v) }, c.north)),
  },
  {
    path: 'camera.lens', kind: 'number', default: r4(fovToLens(DEFAULT_FOV)), label: 'Lens', group: 'Camera', min: 4, max: 2000, unit: 'mm', virtual: true,
    help: 'The focal length of a 35 mm camera that sees the same height as the field of view. 24 is wide, 50 is normal, 135 is long.',
    get: (s) => r4(fovToLens(s.camera.fov)),
    set: (s, v) => ({ ...s, camera: { ...s.camera, fov: Math.round(lensToFov(Number(v)) * 1e6) / 1e6 } }),
  },
  {
    path: 'caption.title', kind: 'text', default: '', label: 'Caption title', group: 'Caption', maxLength: 200, optional: true,
    help: 'A title drawn over a still of this shot when the output has the caption on.',
    get: (s) => s.caption?.title ?? '',
    set: (s, v) => (String(v) === '' ? clearCaption(s, 'title') : { ...s, caption: { ...(s.caption ?? {}), title: String(v) } }),
    clear: (s) => clearCaption(s, 'title'),
  },
  {
    path: 'caption.subtitle', kind: 'text', default: '', label: 'Caption subtitle', group: 'Caption', maxLength: 400, optional: true,
    help: 'A second line under the title of a still.',
    get: (s) => s.caption?.subtitle ?? '',
    set: (s, v) => (String(v) === '' ? clearCaption(s, 'subtitle') : { ...s, caption: { ...(s.caption ?? {}), subtitle: String(v) } }),
    clear: (s) => clearCaption(s, 'subtitle'),
  },
  {
    path: 'fourdDate', kind: 'text', default: '', label: '4D date', group: 'Content', maxLength: 10, optional: true,
    help: 'The date of the construction schedule this shot is about, as YYYY-MM-DD. It is a label for now: restoring the shot does not move the 4D clock.',
    get: (s) => s.fourdDate ?? '',
    set: (s, v) => (String(v) === '' ? without(s, 'fourdDate') : { ...s, fourdDate: String(v) }),
    check: (v) => (v === '' || (/^\d{4}-\d{2}-\d{2}$/.test(String(v)) && !Number.isNaN(Date.parse(`${String(v)}T00:00:00Z`))) ? null : 'fourdDate: expected a date like 2026-03-15'),
    clear: (s) => without(s, 'fourdDate'),
  },
  {
    path: 'tags', kind: 'list', default: [], label: 'Tags', group: 'Content', optional: true,
    help: 'Words to pick shots by, such as plan or report. Lower case; `still.batch` takes shots by tag.',
    get: (s) => [...(s.tags ?? [])],
    set: (s, v) => {
      const tags = [...new Set((v as string[]).map((t) => t.trim().toLowerCase()).filter(Boolean))];
      return tags.length ? { ...s, tags } : without(s, 'tags');
    },
    check: (v) => ((v as string[]).some((t) => /[,\n]/.test(t)) ? 'tags: a tag cannot hold a comma or a line break' : null),
    clear: (s) => without(s, 'tags'),
  },
  {
    path: 'notes', kind: 'text', default: '', label: 'Notes', group: 'Content', maxLength: 2000, optional: true,
    help: 'A note kept with the shot. It is not drawn in a still.',
    get: (s) => s.notes ?? '',
    set: (s, v) => (String(v) === '' ? without(s, 'notes') : { ...s, notes: String(v) }),
    clear: (s) => without(s, 'notes'),
  },
  {
    path: 'output.width', kind: 'integer', default: OUTPUT_DEFAULT.width, label: 'Still width', group: 'Output', min: 0, max: 16384, unit: 'px', optional: true,
    help: 'The width of a still in pixels. 0 takes the width of the window times the scale.',
    get: (s) => s.output?.width ?? OUTPUT_DEFAULT.width,
    set: (s, v) => setOutput(s, 'width', Number(v)),
    clear: (s) => clearOutput(s, 'width'),
  },
  {
    path: 'output.height', kind: 'integer', default: OUTPUT_DEFAULT.height, label: 'Still height', group: 'Output', min: 0, max: 16384, unit: 'px', optional: true,
    help: 'The height of a still in pixels. 0 takes the height of the window times the scale.',
    get: (s) => s.output?.height ?? OUTPUT_DEFAULT.height,
    set: (s, v) => setOutput(s, 'height', Number(v)),
    clear: (s) => clearOutput(s, 'height'),
  },
  {
    path: 'output.scale', kind: 'number', default: OUTPUT_DEFAULT.scale, label: 'Still scale', group: 'Output', min: 0.1, max: 8, optional: true,
    help: 'Times the window size, for a side that is 0. 2 makes a still twice as wide and as high as the window.',
    get: (s) => s.output?.scale ?? OUTPUT_DEFAULT.scale,
    set: (s, v) => setOutput(s, 'scale', Number(v)),
    clear: (s) => clearOutput(s, 'scale'),
  },
  {
    path: 'output.format', kind: 'enum', values: ['png', 'jpg'], default: OUTPUT_DEFAULT.format, label: 'Still format', group: 'Output', optional: true,
    help: 'png keeps every pixel exact and can be transparent. jpg is smaller.',
    get: (s) => s.output?.format ?? OUTPUT_DEFAULT.format,
    set: (s, v) => setOutput(s, 'format', v as 'png' | 'jpg'),
    clear: (s) => clearOutput(s, 'format'),
  },
  {
    path: 'output.background', kind: 'colour', default: OUTPUT_DEFAULT.background, label: 'Still background', group: 'Output', optional: true,
    help: 'A colour that replaces the background of the view in a still. Clear it to keep the background of the view.',
    get: (s) => s.output?.background ?? OUTPUT_DEFAULT.background,
    set: (s, v) => setOutput(s, 'background', String(v)),
    clear: (s) => clearOutput(s, 'background'),
  },
  {
    path: 'output.transparent', kind: 'boolean', default: OUTPUT_DEFAULT.transparent, label: 'Transparent background', group: 'Output', optional: true,
    help: 'A png with no background behind the model. The background colour is then not used.',
    get: (s) => s.output?.transparent ?? OUTPUT_DEFAULT.transparent,
    set: (s, v) => setOutput(s, 'transparent', v === true),
    clear: (s) => clearOutput(s, 'transparent'),
  },
  {
    path: 'output.hud', kind: 'boolean', default: OUTPUT_DEFAULT.hud, label: 'Draw the caption', group: 'Output', optional: true,
    help: 'Draws the caption title and subtitle over the still.',
    get: (s) => s.output?.hud ?? OUTPUT_DEFAULT.hud,
    set: (s, v) => setOutput(s, 'hud', v === true),
    clear: (s) => clearOutput(s, 'hud'),
  },
  {
    path: 'visibility.mode', kind: 'enum', values: ['hide', 'show'], default: 'hide', label: 'Hides mode', group: 'Content',
    help: 'hide: the listed elements are hidden. show: only the listed elements stay visible (an isolate).',
    get: (s) => s.hides?.mode ?? 'hide',
    set: (s, v) => {
      const ids = s.hides?.ids ?? [];
      const mode = v as 'hide' | 'show';
      return mode === 'hide' && ids.length === 0 ? without(s, 'hides') : { ...s, hides: { mode, ids: [...ids] } };
    },
  },
  {
    path: 'visibility.ids', kind: 'list', default: [], label: 'Hidden or shown elements', group: 'Content', optional: true,
    help: 'The IFC GlobalIds that the hides mode applies to.',
    get: (s) => [...(s.hides?.ids ?? [])],
    set: (s, v) => {
      const ids = [...(v as string[])];
      const mode = s.hides?.mode ?? 'hide';
      return mode === 'hide' && ids.length === 0 ? without(s, 'hides') : { ...s, hides: { mode, ids } };
    },
    clear: (s) => (s.hides?.mode === 'show' ? { ...s, hides: { mode: 'show', ids: [] } } : without(s, 'hides')),
  },
  {
    path: 'selection', kind: 'list', default: [], label: 'Selection', group: 'Content',
    help: 'The IFC GlobalIds that are selected when the shot is restored.',
    get: (s) => [...s.selection],
    set: (s, v) => ({ ...s, selection: [...(v as string[])] }),
  },
  {
    path: 'pins', kind: 'list', default: [], label: 'Pinned elements', group: 'Content', optional: true,
    help: 'The IFC GlobalIds that are pinned (kept solid) when the shot is restored.',
    get: (s) => [...(s.pins ?? [])],
    set: (s, v) => ((v as string[]).length ? { ...s, pins: [...(v as string[])] } : without(s, 'pins')),
    clear: (s) => without(s, 'pins'),
  },
  {
    path: 'exploded', kind: 'boolean', default: false, label: 'Exploded', group: 'Content', optional: true,
    help: 'On: the model is shown exploded by storey when the shot is restored.',
    get: (s) => s.exploded === true,
    set: (s, v) => (v === true ? { ...s, exploded: true } : without(s, 'exploded')),
    clear: (s) => without(s, 'exploded'),
  },
  {
    path: 'preset', kind: 'text', default: '', label: 'Preset', group: 'Content', maxLength: 120, optional: true,
    help: 'The id of the preset that was marked active when the shot was saved. It is shown, not applied.',
    get: (s) => s.preset ?? '',
    set: (s, v) => (String(v) === '' ? without(s, 'preset') : { ...s, preset: String(v) }),
    clear: (s) => without(s, 'preset'),
  },
);

// ---------------------------------------------------------------- view settings (the params snapshot)

/** The group of the fields that come from the settings registry. */
export const VIEW_GROUP = 'View settings';

const clone = <T>(v: T): T => (v === undefined ? v : (JSON.parse(JSON.stringify(v)) as T));

/** The `view.*` settings a shot can carry: a film may change them, and the params document is where they live. */
export const shotViewDefs = (): SettingDef[] => settingsRegistry.list('view').filter((d) => d.film && d.backend.kind === 'params');

/** A copy of the params snapshot with one old path set (`null`: removed, and the groups left empty with it). */
function withParam(shot: SavedView, oldPath: string, v: unknown): SavedView {
  const params = clone(shot.params ?? {}) as Record<string, unknown>;
  if (v === null) {
    const keys = oldPath.split('.');
    const chain: Array<Record<string, unknown>> = [params];
    for (const k of keys.slice(0, -1)) {
      const next = chain[chain.length - 1]![k];
      if (!next || typeof next !== 'object') return shot;
      chain.push(next as Record<string, unknown>);
    }
    delete chain[chain.length - 1]![keys[keys.length - 1]!];
    for (let i = chain.length - 1; i > 0; i--) if (Object.keys(chain[i]!).length === 0) delete chain[i - 1]![keys[i - 1]!];
  } else setPath(params, oldPath, clone(v));
  return { ...shot, params };
}

function viewField(d: SettingDef): ShotFieldDef {
  const old = (d.backend as Extract<SettingDef['backend'], { kind: 'params' }>).path;
  return {
    path: d.path, kind: d.kind, default: d.default, label: d.label, group: VIEW_GROUP, optional: true,
    ...(d.help ? { help: d.help } : {}),
    ...(d.min !== undefined ? { min: d.min } : {}), ...(d.max !== undefined ? { max: d.max } : {}), ...(d.step !== undefined ? { step: d.step } : {}),
    ...(d.unit ? { unit: d.unit } : {}), ...(d.values ? { values: d.values } : {}), ...(d.maxLength !== undefined ? { maxLength: d.maxLength } : {}),
    get: (s) => { const v = getPath(s.params, old); return v === undefined ? clone(d.default) : clone(v); },
    set: (s, v) => withParam(s, old, v),
    clear: (s) => withParam(s, old, null),
  };
}

shotRegistry.define(...shotViewDefs().map(viewField));

/** True when the shot's params snapshot holds a value for this view setting (the shot sets it; it is not just the default). */
export function shotSetsViewField(shot: SavedView, path: string): boolean {
  const d = settingsRegistry.get(path);
  return !!d && d.backend.kind === 'params' && getPath(shot.params, d.backend.path) !== undefined;
}

/**
 * The settings a shot carries, as canonical `view.<path>` -> value: every `view.*` setting whose store is the params document and whose old
 * path has a value in the shot's snapshot. Settings the snapshot does not mention are left out (the shot does not change them).
 */
export function shotViewSettings(shot: SavedView): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  const params = shot.params as Record<string, unknown> | undefined;
  if (!params) return out;
  for (const d of settingsRegistry.list('view')) {
    if (d.backend.kind !== 'params') continue;
    let v: unknown = params;
    for (const k of d.backend.path.split('.')) v = v !== null && typeof v === 'object' ? (v as Record<string, unknown>)[k] : undefined;
    if (v !== undefined) out[settingsRegistry.canonical(d.path) ?? d.path] = v;
  }
  return out;
}

// ---------------------------------------------------------------- reading and writing by path

/** The value of a field (stored, computed or the default); undefined for a path that is not a field. */
export function getShotField(shot: SavedView, path: string, ctx: ShotContext = {}): unknown {
  const def = shotRegistry.get(path);
  return def ? def.get(shot, ctx) : undefined;
}

export interface ShotSetResult {
  /** The edited copy, or the shot as it was when `error` is set. */
  shot: SavedView;
  /** Why it could not be set, in the style of the field checks ("camera.fov: must be at most 170 deg"); null when it went well. */
  error: string | null;
  /** The field differs from what it was. */
  changed: boolean;
}

const UNIT_TAIL = /\s*(mm|deg|degrees|°|px|m)$/i;

function coerce(def: ShotFieldDef, value: unknown): { ok: true; value: unknown } | { ok: false; error: string } {
  let v = value;
  const loose = def.wrap ? { ...def, min: undefined, max: undefined } as ShotFieldDef : def;
  if (typeof v === 'string' && def.kind !== 'text' && def.kind !== 'enum' && def.kind !== 'colour' && def.kind !== 'json') {
    const text = def.kind === 'number' || def.kind === 'integer' || def.kind === 'angle' ? v.trim().replace(UNIT_TAIL, '') : v;
    const r = parseField(loose, text);
    if (!r.ok) return r;
    v = r.value;
  }
  if (typeof v === 'number' && def.wrap) v = def.path === 'camera.azimuth' || def.path === 'camera.roll' ? wrapDegrees(v) : v;
  const c = checkField(def, v);
  if (!c.ok) return c;
  const extra = def.check?.(c.value);
  return extra ? { ok: false, error: extra } : c;
}

/**
 * A copy of `shot` with one field set. `value` is typed (a number, a list) or text (`"45"`, `"35 mm"`, `"a, b"`); it is checked against the
 * field. `null` takes an optional field away. An unknown path, a bad value or a field that cannot be cleared gives the shot back unchanged with
 * the reason in `error`. A change stamps `updated`.
 */
export function setShotField(shot: SavedView, path: string, value: unknown, ctx: ShotContext = {}): ShotSetResult {
  const def = shotRegistry.get(path);
  if (!def) {
    // the registry's own ranking puts every path with the same first letters level; the edit distance picks the one that is a typo of it
    const near = shotRegistry.suggest(path, 6).sort((a, b) => editDistance(path.toLowerCase(), a.toLowerCase()) - editDistance(path.toLowerCase(), b.toLowerCase()));
    return { shot, error: `No shot field "${path}".${near.length ? ` Did you mean "${near[0]}"?` : ''}`, changed: false };
  }
  let next: SavedView;
  if (value === null) {
    if (!def.clear) return { shot, error: `${def.path}: cannot be cleared`, changed: false };
    next = def.clear(shot);
  } else {
    const c = coerce(def, value);
    if (!c.ok) return { shot, error: c.error, changed: false };
    next = def.set(shot, c.value, ctx);
  }
  const changed = JSON.stringify(next) !== JSON.stringify(shot);
  return { shot: changed ? { ...next, updated: (ctx.now ?? new Date()).toISOString() } : shot, error: null, changed };
}

/** Set several fields in order; stops at the first error (the shot of that step is returned, earlier steps stay applied). */
export function setShotFields(shot: SavedView, values: Readonly<Record<string, unknown>>, ctx: ShotContext = {}): ShotSetResult {
  let cur = shot;
  let any = false;
  for (const [path, v] of Object.entries(values)) {
    const r = setShotField(cur, path, v, ctx);
    if (r.error) return { shot: cur, error: r.error, changed: any };
    cur = r.shot;
    any ||= r.changed;
  }
  return { shot: cur, error: null, changed: any };
}

// ---------------------------------------------------------------- describe and diff

export interface ShotFieldInfo {
  path: string;
  group: string;
  label: string;
  kind: string;
  /** `number 0..1`, `one of png|jpg`, `angle -180..180 deg`: the text of docs and `shot.describe`. */
  type: string;
  value: unknown;
  default: unknown;
  /** The value differs from the default. */
  changed: boolean;
  unit?: string;
  help: string;
  virtual: boolean;
  optional: boolean;
}

/** Every field of a shot with its type text, value and default, in path order. */
export function describeShot(shot: SavedView, ctx: ShotContext = {}): ShotFieldInfo[] {
  return shotRegistry.list().map((d): ShotFieldInfo => {
    const value = d.get(shot, ctx);
    return {
      path: d.path,
      group: d.group,
      label: d.label,
      kind: d.kind,
      type: fieldTypeText(d),
      value,
      default: d.default,
      changed: JSON.stringify(value) !== JSON.stringify(d.default),
      ...(d.unit ? { unit: d.unit } : {}),
      help: d.help ?? d.label,
      virtual: d.virtual === true,
      optional: d.optional === true,
    };
  });
}

export interface ShotDiff {
  path: string;
  from: unknown;
  to: unknown;
}

/** The fields whose value differs between two shots, in path order. Virtual angle fields are included (a moved camera shows both). */
export function diffShots(a: SavedView, b: SavedView, ctx: ShotContext = {}): ShotDiff[] {
  const out: ShotDiff[] = [];
  for (const d of shotRegistry.list()) {
    const from = d.get(a, ctx);
    const to = d.get(b, ctx);
    if (JSON.stringify(from) !== JSON.stringify(to)) out.push({ path: d.path, from, to });
  }
  return out;
}

/** The schema-ready defaults of the fields of a group or of all (for the form and the docs). */
export function shotGroups(): string[] {
  return [...new Set(shotRegistry.list().map((d) => d.group))];
}

/** A shot's camera as a pose, for the angle helpers and the live preview. */
export function cameraOfShot(shot: SavedView): Pose {
  return poseOf(shot);
}

/** A camera from angles about the shot's own target (live preview of the edit dialog). */
export function shotWithAngles(shot: SavedView, angles: { azimuth: number; elevation: number; roll: number; distance: number }, ctx: ShotContext = {}): SavedView {
  return withPose(shot, fromAngles(shot.camera.target, angles, shot.camera.fov, ctx.north));
}

/** The fields of a shot as a Markdown table, for docs-features/shots.md (tests/shots-docs.test.ts keeps the page up to date). */
export function shotFieldsMarkdown(): string {
  const cell = (s: string): string => s.replace(/\|/g, '\\|').replace(/\n/g, ' ');
  const rows = shotRegistry
    .list()
    .filter((d) => !d.hidden && d.group !== VIEW_GROUP) // the view settings are in docs-features/settings.md, with the same paths
    .map((d) => `| \`${d.path}\` | ${d.group} | ${cell(fieldTypeText(d))}${d.unit && !fieldTypeText(d).includes(d.unit) ? ` ${cell(d.unit)}` : ''} | ${cell(JSON.stringify(d.default))} | ${d.virtual ? 'angle, computed from the camera' : d.optional ? 'optional' : 'stored'} | ${cell(d.help ?? d.label)} |`);
  return ['| Path | Group | Type | Default | Kind | What it is |', '| --- | --- | --- | --- | --- | --- |', ...rows].join('\n');
}
