// The plant extension: an empty stub of the kernel (docs/design/script-extensions.md D.0). The piece that builds it fills this file and
// adds files beside it; the registration in ext/index.ts never changes.

import type { ScriptExtension } from '../types';

export const PLANT_EXTENSION: ScriptExtension = {
  ns: 'plant',
  title: 'Plant',
  summary: 'Connections, flow direction and systems of a distribution model.',
  diagnostics: {},
  help: [],
  grammar: { ebnf: '', keywords: [] },
};
