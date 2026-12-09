// The settings registry: one canonical, lower-camelCase dotted path for every user-facing setting, whatever store it lives in today.
// A SettingDef is a FieldDef (src/registry/field.ts: type, default, range, help, film, aliases) plus a Backend: where the value is
// actually kept. Pure types, no DOM.

import type { FieldDef } from '../registry/field';
import type { ViewerApp } from '../app';

/** The app as far as the backends need it (the real ViewerApp, or a fake in a test). */
export type SettingsApp = ViewerApp;

export type Backend =
  /** The params document `xray-params/1`: an old path (`sightlines.alphaMin`). Read with collectParams, written with applyParams. */
  | { kind: 'params'; path: string }
  /** A configuration file section (`cleanup`) and a path inside what the section collects (`rules.tiny.maxSize`). Read with collect, written with apply. */
  | { kind: 'config'; section: string; path: string }
  /** This browser: the key `xray.s.<canonical path>` (src/settings/stored.ts). With `reload` a write says it takes effect when the page is loaded again. */
  | { kind: 'storage'; reload?: boolean }
  /** State that has no store of its own: functions. `set` returns an error text or nothing. */
  | { kind: 'live'; get(app: SettingsApp | null): unknown; set(app: SettingsApp | null, v: unknown): string | void };

export interface SettingDef<V = unknown> extends FieldDef<V> {
  backend: Backend;
  /** The path a script `set` statement carries to the player (the old params path); absent: the params path of the backend. */
  scriptPath?: string;
  /** Never exported or imported with a settings document (state that cannot be set from a file). */
  transient?: boolean;
}

/** Result of a write. */
export type SettingWrite = { ok: true; path: string; value: unknown; note?: string } | { ok: false; error: string };
