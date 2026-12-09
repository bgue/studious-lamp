// Registers the kernel's own extension and the stub of every extension, in a fixed order. Imported by the parser and the compiler.
// An extension piece fills its `<ns>/index.ts`; nothing here changes.

import { registerExtension } from './registry';
import { CORE_EXTENSION } from './core';
import { LOOK_EXTENSION } from './look';
import { FOURD_EXTENSION } from './fourd';
import { ISSUES_EXTENSION } from './issues';
import { CLASH_EXTENSION } from './clash';
import { REVISION_EXTENSION } from './revision';
import { SCAN_EXTENSION } from './scan';
import { PLANT_EXTENSION } from './plant';
import { ZONES_EXTENSION } from './zones';
import { FILM_EXTENSION } from './film';
import { SHOTS_EXTENSION } from './shots';
import type { ScriptExtension } from './types';

/** The built-in extensions in registration order. */
export const BUILTIN_EXTENSIONS: readonly ScriptExtension[] = [CORE_EXTENSION, LOOK_EXTENSION, FOURD_EXTENSION, ISSUES_EXTENSION, CLASH_EXTENSION, REVISION_EXTENSION, SCAN_EXTENSION, PLANT_EXTENSION, ZONES_EXTENSION, FILM_EXTENSION, SHOTS_EXTENSION];

let done = false;
/** Idempotent. */
export function registerBuiltins(): void {
  if (done) return;
  done = true;
  for (const e of BUILTIN_EXTENSIONS) registerExtension(e);
}
registerBuiltins();
