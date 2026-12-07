// The look extension (docs/design/script-extensions.md D.1): ghost, desaturate, highlight, clear look, legend and tint ... by.
// The kernel parses these statements (they are core grammar, C.3) into tree nodes and hands each to `handles` below. The cue runner
// that plays the `look` cue and the HUD panel of the `legend` cue are in src/anim/look/, registered by src/plugins/scriptExt/look.ts.

import type { ScriptExtension } from '../types';
import { LOOK_DIAGNOSTICS } from './catalogue';
import { compileLegend, compileLook, compileTintBy } from './compile';
import { LOOK_EXAMPLES, LOOK_HELP } from './help';

export const LOOK_EXTENSION: ScriptExtension = {
  ns: 'look',
  hidden: true,
  title: 'Look',
  summary: 'Ghost, desaturate, highlight, legend and tint by a field.',
  diagnostics: LOOK_DIAGNOSTICS,
  help: LOOK_HELP,
  examples: LOOK_EXAMPLES,
  grammar: {
    // The rules are in the core grammar (docs-features/animation-script-grammar.md, section 3.4); these are the words the extension owns.
    ebnf: '',
    keywords: ['ghost', 'desaturate', 'highlight', 'legend', 'look', 'ramp', 'reversed', 'colours', 'colors', 'steps', 'categories', 'numbers', 'percent'],
  },
  handles: { look: compileLook, legend: compileLegend, tintBy: compileTintBy },
};
