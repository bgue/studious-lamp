// The five data-set extension pages (docs-features/animation-script-ext-<ns>.md) hold the grammar each extension declares, as one ebnf
// block, and the words it adds. UPDATE_DOCS=1 rewrites the pages from the extensions.
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { CLASH_EXTENSION } from '../src/anim/script/ext/clash';
import { FOURD_EXTENSION } from '../src/anim/script/ext/fourd';
import { PLANT_EXTENSION } from '../src/anim/script/ext/plant';
import { REVISION_EXTENSION } from '../src/anim/script/ext/revision';
import { SCAN_EXTENSION } from '../src/anim/script/ext/scan';
import type { ScriptExtension } from '../src/anim/script/ext/types';
import { WEB } from './revision-helpers';

const NOTE: Record<string, string> = {
  clash: 'Penetrations of the Penetrations tool (in the scope that tool is set to) and, on request, the clearance results. `the count of clashes` is the number of clashes, the same rows the loop visits; `the count of (clashing)` counts the elements in them.',
  fourd: 'Sets and columns of the 4D plan. `late`, `ahead` and `not started` are live sets while a schedule plays; `active`, `completed` and `critical` are too. With `at date` any of them is worked out for a date and can be counted and looped over.',
  revision: 'What is new, changed or deleted since an earlier model. The comparison is made in memory: nothing is stored and no review walk opens. `deleted` elements are not in the open model, so they cannot be hidden, isolated or labelled.',
  plant: 'Connections come from the ports of the file or, when it has none, from ends that touch within a tolerance (a warning says so). Flow direction comes from `use plant flow from`.',
  scan: 'The grammar and the `scan.no-cloud` message. The per element deviation numbers are not built yet: the columns are empty and a set gives `scan.not-computed` when a cloud is open.',
};

const page = (e: ScriptExtension): string => `# Animation script: the ${e.ns} extension

${NOTE[e.ns]}

${e.help.map((h) => `- \`${h.syntax}\`: ${h.summary}`).join('\n')}

\`\`\`ebnf
${e.grammar.ebnf}
\`\`\`

See \`animation-script-grammar.md\`, section 13, for the index of the extension pages.
`;

describe('extension pages of piece B', () => {
  for (const e of [CLASH_EXTENSION, FOURD_EXTENSION, REVISION_EXTENSION, PLANT_EXTENSION, SCAN_EXTENSION]) {
    it(`${e.ns} page holds the grammar the extension declares`, () => {
      const f = resolve(WEB, `docs-features/animation-script-ext-${e.ns}.md`);
      if (process.env.UPDATE_DOCS) writeFileSync(f, page(e));
      expect(readFileSync(f, 'utf8')).toBe(page(e));
    });
  }
});
