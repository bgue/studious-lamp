// The zones extension: an empty stub of the kernel (docs/design/script-extensions.md D.0). The piece that builds it fills this file and
// adds files beside it; the registration in ext/index.ts never changes.

import type { ScriptExtension } from '../types';

export const ZONES_EXTENSION: ScriptExtension = {
  ns: 'zones',
  title: 'Zones',
  summary: 'Zones, swings and routes drawn in the model, and the elements inside them.',
  diagnostics: {},
  help: [],
  grammar: { ebnf: '', keywords: [] },
};
