// Short constructors for the setting tables in defs/. One row says the canonical path, the type, where the value lives today, the default,
// the label and the help; the old names (aliases), the scope and the film flags follow from the backend unless the row says otherwise.

import type { FieldKind } from '../registry/field';
import { SKIP_KEYS } from './filmKeys';
import { legacyAlias } from './stored';
import type { Backend, SettingDef } from './types';

type Opt = Partial<Pick<SettingDef, 'min' | 'max' | 'step' | 'unit' | 'values' | 'maxLength' | 'scope' | 'film' | 'blend' | 'aliases' | 'hidden' | 'since' | 'scriptPath'>>;

/** `p:sightlines.alphaMin` (params path), `c:cleanup:rules.tiny.maxSize` (config section and path), `s` (this browser: the key is derived from the path). */
export type BackendRef = string | Backend;

export function backendOf(ref: BackendRef): Backend {
  if (typeof ref !== 'string') return ref;
  if (ref.startsWith('p:')) return { kind: 'params', path: ref.slice(2) };
  if (ref.startsWith('c:')) {
    const [section, ...rest] = ref.slice(2).split(':');
    return { kind: 'config', section: section!, path: rest.join(':') };
  }
  if (ref === 's') return { kind: 'storage', reload: true };
  throw new Error(`unknown backend reference "${ref}"`);
}

export const aliasOf = (b: Backend, path: string): string[] => {
  const old = legacyAlias(path);
  switch (b.kind) {
    case 'params': return old ? [b.path, old] : [b.path];
    case 'config': return [`config:${b.section}.${b.path}`];
    case 'storage': return old ? [old] : [];
    case 'live': return old ? [old] : [];
  }
};

const NUMERIC = new Set<FieldKind>(['number', 'integer', 'angle']);

/** One setting. `help` is one or two short sentences. */
export function S(path: string, kind: FieldKind, ref: BackendRef, def: unknown, label: string, help: string, o: Opt = {}): SettingDef {
  const backend = backendOf(ref);
  const root = backend.kind === 'params' ? backend.path.split('.')[0]! : '';
  const film = o.film ?? (backend.kind === 'params' && !SKIP_KEYS.has(root) && def !== null);
  const aliases = [...new Set([...aliasOf(backend, path), ...(o.aliases ?? [])])].filter((a) => a !== path);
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

