// The fourd extension: declared by the kernel (docs/design/script-extensions.md A.2), its statements (`schedule`, `at`) and the live sets
// (`active`, `completed`, `critical`) stay in the parser and the compiler. The piece that builds the data sets (D.2) fills sets, columns and
// the collection `activities` here and adds files beside it; the registration in ext/index.ts never changes.

import type { ScriptExtension } from '../types';

export const FOURD_EXTENSION: ScriptExtension = {
  ns: 'fourd',
  implicit: true,
  title: '4D schedule',
  summary: 'The 4D plan: schedule, at, and the live sets active, completed and critical.',
  diagnostics: {},
  help: [],
  grammar: { ebnf: '', keywords: ['schedule', 'at', 'active', 'completed', 'critical'] },
};
