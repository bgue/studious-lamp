// The clash extension: an empty stub of the kernel (docs/design/script-extensions.md D.0). The piece that builds it fills this file and
// adds files beside it; the registration in ext/index.ts never changes.

import type { ScriptExtension } from '../types';

export const CLASH_EXTENSION: ScriptExtension = {
  ns: 'clash',
  title: 'Clashes',
  summary: 'Penetrations and clearance clashes of the model, as a collection and a set.',
  diagnostics: {},
  help: [],
  grammar: { ebnf: '', keywords: [] },
};
