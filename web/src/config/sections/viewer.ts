// Adapter: the `viewer` section: class styles and material aliases (what `xray-config/1` held), the params document and the presets
// file (inlined from `{ ref }`; optional, absent by default) and the keymap (`xray-keymap/1`: action id to chords).
//
// Live: the keymap goes through the shared Keymap of the keymap plugin (getKeymap). Class styles, material aliases, params and
// presets live in the controller and the params engine; they bind with `bindViewerLive`.
// Secrets: `viewer.keymap` holds key names (`Ctrl+K`), not keys, so it is exempt from the secret guard (`secretAllowPaths`).

import { KEYMAP_SCHEMA, getKeymap, normalizeChord } from '../../input/keymap';
import { PRESETS_SCHEMA, parsePresetsDocument } from '../../presets/model';
import { type ConfigIssue, type ConfigSection, configRegistry, isPlainObject } from '../registry';
import { type Obj, clone, err, join, mapAt, warn } from './check';
import { liveSlot } from './live';

export interface ViewerConfig {
  classStyles: Record<string, { alphaMax?: number; alphaMin?: number; floor?: number; color?: [number, number, number]; hidden?: boolean }>;
  materialAliases: Record<string, string[]>;
  params?: Obj;
  presets?: Obj;
  keymap: { bindings: Record<string, string[]> };
}

export interface ViewerLive { classStyles: ViewerConfig['classStyles']; materialAliases: ViewerConfig['materialAliases']; params?: Obj; presets?: Obj }
const live = liveSlot<ViewerLive>();
/** The controller and the params engine bind their state: collect returns the look, apply sets it. */
export const bindViewerLive = live.bind;

const PARAMS_SCHEMA = 'xray-params/1';

function checkStyles(v: unknown, path: string, out: ConfigIssue[]): void {
  if (!isPlainObject(v)) { out.push(err(path, 'must be a map of class or alias to style')); return; }
  for (const [k, st] of Object.entries(v)) {
    const p = join(path, k);
    const s = mapAt(st, p, ['alphaMax', 'alphaMin', 'floor', 'color', 'hidden'], out);
    if (!s) continue;
    for (const f of ['alphaMax', 'alphaMin', 'floor']) if (s[f] !== undefined && !(typeof s[f] === 'number' && (s[f] as number) >= 0 && (s[f] as number) <= 1)) out.push(err(join(p, f), 'must be a number from 0 to 1'));
    if (s.color !== undefined && !(Array.isArray(s.color) && s.color.length === 3 && s.color.every((x) => typeof x === 'number' && x >= 0 && x <= 1))) out.push(err(join(p, 'color'), 'must be three numbers from 0 to 1'));
    if (s.hidden !== undefined && typeof s.hidden !== 'boolean') out.push(err(join(p, 'hidden'), 'must be true or false'));
  }
}

function checkAliases(v: unknown, path: string, out: ConfigIssue[]): void {
  if (!isPlainObject(v)) { out.push(err(path, 'must be a map of alias to a list of classes')); return; }
  for (const [k, l] of Object.entries(v)) if (!(Array.isArray(l) && l.every((x) => typeof x === 'string'))) out.push(err(join(path, k), 'must be a list of class names (IfcMember, or IfcBeam:steel)'));
}

function checkKeymap(v: unknown, path: string, out: ConfigIssue[]): void {
  const k = mapAt(v, path, ['schema', 'bindings'], out);
  if (!k) return;
  if (k.schema !== undefined && k.schema !== KEYMAP_SCHEMA) out.push(err(join(path, 'schema'), `must be ${KEYMAP_SCHEMA}`));
  if (k.bindings === undefined) return;
  const bp = join(path, 'bindings');
  if (!isPlainObject(k.bindings)) { out.push(err(bp, 'must be a map of action id to a list of key names')); return; }
  for (const [id, list] of Object.entries(k.bindings)) {
    if (!Array.isArray(list)) { out.push(err(join(bp, id), 'must be a list of key names')); continue; }
    list.forEach((c, i) => { if (typeof c !== 'string' || !normalizeChord(c)) out.push(err(`${join(bp, id)}[${i}]`, 'is not a key name such as Ctrl+K or Shift+F2')); });
  }
}

function validate(value: unknown, path: string): ConfigIssue[] {
  const out: ConfigIssue[] = [];
  const s = mapAt(value, path, ['classStyles', 'materialAliases', 'params', 'presets', 'keymap'], out);
  if (!s) return out;
  if (s.classStyles !== undefined) checkStyles(s.classStyles, join(path, 'classStyles'), out);
  if (s.materialAliases !== undefined) checkAliases(s.materialAliases, join(path, 'materialAliases'), out);
  if (s.params !== undefined) {
    const p = join(path, 'params');
    if (!isPlainObject(s.params)) out.push(err(p, 'must be a params document (a map)'));
    else if (s.params.schema !== undefined && s.params.schema !== PARAMS_SCHEMA) out.push(err(join(p, 'schema'), `must be ${PARAMS_SCHEMA}`));
  }
  if (s.presets !== undefined) {
    const p = join(path, 'presets');
    if (!isPlainObject(s.presets)) out.push(err(p, 'must be a presets document (a map)'));
    else {
      if (s.presets.schema !== undefined && s.presets.schema !== PRESETS_SCHEMA) out.push(err(join(p, 'schema'), `must be ${PRESETS_SCHEMA}`));
      for (const m of parsePresetsDocument({ ...s.presets, schema: PRESETS_SCHEMA }).errors) out.push(warn(p, m));
    }
  }
  if (s.keymap !== undefined) checkKeymap(s.keymap, join(path, 'keymap'), out);
  return out;
}

const defaults = (): ViewerConfig => ({ classStyles: {}, materialAliases: {}, keymap: { bindings: {} } });

function collectKeymap(): ViewerConfig['keymap'] {
  const k = getKeymap();
  if (!k) return { bindings: {} };
  const doc = JSON.parse(k.exportJson()) as { bindings?: Record<string, string[]> };
  return { bindings: doc.bindings ?? {} };
}

export const viewerSection: ConfigSection<ViewerConfig> = {
  name: 'viewer',
  version: 1,
  defaults,
  validate,
  collect() {
    const l = live.get()?.collect();
    return { ...defaults(), ...(l ? clone(l) : {}), keymap: collectKeymap() };
  },
  apply(value) {
    live.get()?.apply({ classStyles: value.classStyles, materialAliases: value.materialAliases, ...(value.params ? { params: value.params } : {}), ...(value.presets ? { presets: value.presets } : {}) });
    const k = getKeymap();
    if (k && value.keymap) k.importJson(JSON.stringify({ schema: KEYMAP_SCHEMA, bindings: value.keymap.bindings }));
  },
  secretAllowPaths: ['viewer.keymap'],
  schema: { type: 'object', additionalProperties: false, properties: { classStyles: { type: 'object' }, materialAliases: { type: 'object' }, params: { type: 'object' }, presets: { type: 'object' }, keymap: { type: 'object' } } },
};

configRegistry.register(viewerSection);
