// docs-features/animation-script-errors.md holds a table of every message of the catalogues (the kernel's and each extension's),
// generated from the code and compared by this test. Regenerate on purpose: UPDATE_DOCS=1 npx vitest run tests/animscript-errors-doc.test.ts
import { readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { BUILTIN_EXTENSIONS } from '../src/anim/script/ext';
import { allDiagnostics, withRegistry } from '../src/anim/script/ext/registry';
import { WEB } from './revision-helpers';

const FILE = resolve(WEB, 'docs-features/animation-script-errors.md');
const BEGIN = '<!-- errors:begin -->';
const END = '<!-- errors:end -->';
const cell = (t: string): string => t.replace(/\|/g, '\\|').replace(/\n/g, ' ');

function table(): string {
  const rows = withRegistry(BUILTIN_EXTENSIONS, () => allDiagnostics()).sort((a, b) => (a.code < b.code ? -1 : 1));
  const head = '| Code | Kind | Message | Hint | Fix |\n| --- | --- | --- | --- | --- |';
  return [head, ...rows.map((r) => `| \`${r.code}\` | ${r.template.severity} | ${cell(r.template.message)} | ${cell(r.template.hint ?? '')} | ${cell(r.template.fix ?? '')} |`)].join('\n');
}

const PAGE = `# Animation script: messages

Every message the script compiler can give has a stable code, \`<area>.<name>\`, and comes from a template: the kernel's (areas \`syntax\`, \`name\`, \`block\`, \`value\`, \`ext\`, \`collection\`) and each extension's. \`{name}\` marks a part that is filled in. A hint may say what could stand instead (did you mean ...). A fix is a one-click edit in the editor. Messages of the older statements keep their wording and have no code yet.

## Details: the technical part of a message

Each message has two parts. The **human part** is the message and its hint: one sentence of what is wrong and what to do. The **technical part** is for a developer or an agent: where in the grammar the compiler was, what it found, what it could have accepted, and what it was resolving. Fix the text yourself from either part; the editor offers no fix button.

In the Script tab each problem has a collapsed **Details** line under it, with the technical block in monospace (it scrolls sideways on a narrow screen). **Copy details** copies every problem as text: the human line, then the block. The command line tools that compile scripts print the same block with \`--verbose\` (\`xray film --check --verbose\`, \`xray-4d script --verbose\`, the skill checker \`xrayanim_check.mjs --verbose\`). With \`--json\` they print each diagnostic as JSON, \`trace\` included. The agent tools \`script_check\` and \`script_run\` return the same \`trace\` in their diagnostics.

\`\`\`
error[syntax.unexpected] line 3, col 22
2 | wait 1 second
3 | select class IfcPump withn storey "L1"
  |                      ^^^^^
phase: parse
rule: Script > Statement > Simple > SelectStmt > Elements > Relation
found: word "withn"
expected: within | near | clashing | connected | upstream | downstream | inside | except
hint: Did you mean \`within\`? A select statement is \`select <elements>\` or \`select nothing\`.
\`\`\`

The lines of the block, in order. Lines that do not apply are left out.

| Line | Meaning |
| --- | --- |
| \`error[code] line, col\` | Severity, the stable code from the table below, and the place. |
| the excerpt | The source line with a line-number gutter and carets under the marked columns; one line of context before and after when they have text. |
| \`phase\` | \`lex\` (characters to words), \`parse\` (words to statements), \`compile\` (names, values, the model), \`prepare\` (data an extension works out first) or \`run\` (the player). |
| \`rule\` | The grammar productions the parser was in, outermost first. Every name is a rule of the [formal grammar](animation-script-grammar.md). |
| \`found\` | The word, string, number, sign or character the parser stopped at, or \`end-of-line\` or \`end-of-input\`. |
| \`expected\` | The words or signs that would have been accepted there, at most 8. |
| \`hint\` | The hint of the human part. |
| \`statement\` | Compile phase: the kind of the statement being compiled (\`run\`, \`select\`, \`flyTo\`, ...). |
| \`resolving\` | Compile phase: what was being looked up. An operator argument gives the operator id, the JSON-schema path and the keyword that failed (\`schema=/properties/n keyword=type\`); a column gives \`namespace\` and \`column\`; a collection gives the \`collection\` and the \`field\`. |
| \`internal\` | Only for \`internal.error\`: the JavaScript error and the frames of its stack inside \`src/anim/script\`. |

### The JSON form

A diagnostic is a plain object. The fields from \`severity\` to \`related\` are the human part and the data of the editor; \`trace\` is the technical part. All fields of \`trace\` except \`phase\` are optional.

\`\`\`json
{
  "severity": "error", "line": 3, "col": 22, "end": 27, "code": "syntax.unexpected",
  "message": "I did not expect \`withn\` here.", "hint": "Did you mean \`within\`? ...",
  "expected": ["within", "near", "..."], "suggestions": ["within"],
  "trace": {
    "phase": "parse",
    "rule": ["Script", "Statement", "Simple", "SelectStmt", "Elements", "Relation"],
    "found": { "kind": "word", "text": "withn", "line": 3, "col": 22 },
    "expected": ["within", "near", "..."],
    "excerpt": "2 | wait 1 second\n3 | select ...\n  |   ^^^^^"
  }
}
\`\`\`

\`trace.found.kind\` is \`word\`, \`string\`, \`number\`, \`punct\`, \`colour\`, \`character\` (the lexer met a character that belongs to no word), \`end-of-line\` or \`end-of-input\`. \`trace.stmt\` and \`trace.resolving\` (an object with a \`kind\` and plain facts) are set by the compiler. \`trace.internal\` is \`{ name, message, stack }\`.

\`formatDiagnostic(d)\` is the one human line; \`formatDiagnosticDetail(d)\` is the block above; \`diagnosticJson(d)\` is the JSON form (all in \`web/src/anim/script/diagnostics.ts\`).

### Bugs in the compiler

If the parser or the compiler throws something that is not a script error, that is a bug in the compiler. It is not swallowed: the line gets the error \`internal.error\` ("Something went wrong inside the script compiler at line N."), the other lines are still checked, and the trace carries the JavaScript error name, its message and its stack. Copy the details into a bug report. A player that throws while a script starts gives the code \`run.player-failed\` in the \`failure\` of the run result, with the same kind of trace (phase \`run\`).

## All messages

${BEGIN}
`;

describe('animation-script-errors.md', () => {
  if (process.env.UPDATE_DOCS) {
    it('writes the page', () => writeFileSync(FILE, `${PAGE}${table()}\n${END}\n`));
    return;
  }
  const text = readFileSync(FILE, 'utf8');
  it('holds the table generated from the catalogues', () => {
    const i = text.indexOf(BEGIN);
    const j = text.indexOf(END);
    expect(i).toBeGreaterThan(0);
    expect(text.slice(i + BEGIN.length, j).trim()).toBe(table());
  });
  it('lists every code once', () => {
    const codes = withRegistry(BUILTIN_EXTENSIONS, () => allDiagnostics()).map((d) => d.code);
    expect(new Set(codes).size).toBe(codes.length);
    for (const c of codes) expect(text).toContain(`\`${c}\``);
  });
});
