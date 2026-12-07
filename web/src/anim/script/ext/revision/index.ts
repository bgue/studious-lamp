// The revision extension: an empty stub of the kernel (docs/design/script-extensions.md D.0). The piece that builds it fills this file and
// adds files beside it; the registration in ext/index.ts never changes.

import type { ScriptExtension } from '../types';

export const REVISION_EXTENSION: ScriptExtension = {
  ns: 'revision',
  title: 'Revision',
  summary: 'What is new, changed or deleted against an earlier model.',
  diagnostics: {},
  help: [],
  grammar: { ebnf: '', keywords: [] },
};
