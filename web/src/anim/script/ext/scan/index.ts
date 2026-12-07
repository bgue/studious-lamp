// The scan extension: an empty stub of the kernel (docs/design/script-extensions.md D.0). The piece that builds it fills this file and
// adds files beside it; the registration in ext/index.ts never changes.

import type { ScriptExtension } from '../types';

export const SCAN_EXTENSION: ScriptExtension = {
  ns: 'scan',
  title: 'Point cloud',
  summary: 'Elements by how far the scan deviates from the model.',
  diagnostics: {},
  help: [],
  grammar: { ebnf: '', keywords: [] },
};
