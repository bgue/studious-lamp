// Short constructors for the setting tables in defs/. One row says the canonical path, the type, where the value lives today, the default,
// the label and the help; the old names (aliases), the scope and the film flags follow from the backend unless the row says otherwise.

import type { FieldKind } from '../registry/field';
import { SKIP_KEYS } from './filmKeys';
import type { Backend, SettingDef, StorageCodec } from './types';

type Opt = Partial<Pick<SettingDef, 'min' | 'max' | 'step' | 'unit' | 'values' | 'maxLength' | 'scope' | 'film' | 'blend' | 'aliases' | 'hidden' | 'since' | 'scriptPath'>>;

/** `p:sightlines.alphaMin` (params path), `c:cleanup:rules.tiny.maxSize` (config section and path), `s:xray.sidebar#collapsed` (storage key and JSON field), `s:xray.keymap` (the whole value). */
export type BackendRef = string | Backend;

export function backendOf(ref: BackendRef): Backend {
  if (typeof ref !== 'string') return ref;
  if (ref.startsWith('p:')) return { kind: 'params', path: ref.slice(2) };
  if (ref.startsWith('c:')) {
    const [section, ...rest] = ref.slice(2).split(':');
    return { kind: 'config', section: section!, path: rest.join(':') };
  }
  if (ref.startsWith('s:')) {
    const [key, field] = ref.slice(2).split('#');
    return { kind: 'storage', key: key!, ...(field ? { field } : {}), reload: true };
  }
  throw new Error(`unknown backend reference "${ref}"`);
}

export const aliasOf = (b: Backend): string[] => {
  switch (b.kind) {
    case 'params': return [b.path];
    case 'config': return [`config:${b.section}.${b.path}`];
    case 'storage': return [b.field ? `${b.key}#${b.field}` : b.key];
    case 'live': return [];
  }
};

const NUMERIC = new Set<FieldKind>(['number', 'integer', 'angle']);

/** One setting. `help` is one or two short sentences. */
export function S(path: string, kind: FieldKind, ref: BackendRef, def: unknown, label: string, help: string, o: Opt = {}): SettingDef {
  const backend = backendOf(ref);
  const root = backend.kind === 'params' ? backend.path.split('.')[0]! : '';
  const film = o.film ?? (backend.kind === 'params' && !SKIP_KEYS.has(root) && def !== null);
  const aliases = [...new Set([...aliasOf(backend), ...(o.aliases ?? [])])].filter((a) => a !== path);
  const { aliases: _a, film: _f, blend: _b, ...rest } = o;
  return {
    path, kind, default: def, label, help, backend,
    scope: o.scope ?? (backend.kind === 'config' ? 'project' : backend.kind === 'storage' ? 'user' : 'session'),
    ...rest,
    ...(film ? { film: true } : {}),
    ...((o.blend ?? (film && NUMERIC.has(kind))) ? { blend: true } : {}),
    ...(aliases.length ? { aliases } : {}),
  } as SettingDef;
}

/** A plain string stored under a key, as `on` / `off`. */
export const ON_OFF = (on = 'on', off = 'off'): StorageCodec => ({ enc: (v) => (v ? on : off), dec: (raw) => (raw === null ? undefined : raw !== off) });
/** A flag stored as `1` / `0`. */
export const ONE_ZERO: StorageCodec = ON_OFF('1', '0');
/** A number stored as plain text. */
export const NUMBER_TEXT: StorageCodec = { enc: (v) => String(v), dec: (raw) => { if (raw === null) return undefined; const n = Number(raw); return Number.isFinite(n) ? n : undefined; } };
/** A string stored as it is. */
export const PLAIN_TEXT: StorageCodec = { enc: (v) => String(v), dec: (raw) => raw ?? undefined };
