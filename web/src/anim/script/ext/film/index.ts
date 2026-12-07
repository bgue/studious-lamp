// The film extension: an empty stub of the kernel (docs/design/script-extensions.md D.0). The piece that builds it fills this file and
// adds files beside it; the registration in ext/index.ts never changes.

import type { ScriptExtension } from '../types';

export const FILM_EXTENSION: ScriptExtension = {
  ns: 'film',
  title: 'Film',
  summary: 'Subtitles, chapters and pictures for a rendered film.',
  diagnostics: {},
  help: [],
  grammar: { ebnf: '', keywords: [] },
};
