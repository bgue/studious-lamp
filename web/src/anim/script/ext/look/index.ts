// The look extension: an empty stub of the kernel (docs/design/script-extensions.md D.0). The piece that builds it fills this file and
// adds files beside it; the registration in ext/index.ts never changes.

import type { ScriptExtension } from '../types';

export const LOOK_EXTENSION: ScriptExtension = {
  ns: 'look',
  hidden: true,
  title: 'Look',
  summary: 'Ghost, desaturate, highlight, legend and tint by a field.',
  diagnostics: {},
  help: [],
  grammar: { ebnf: '', keywords: [] },
};
