// The core diagnostic catalogue (docs/design/script-extensions.md B.4): every message the kernel itself can give, with its stable code,
// the exact wording, the hint and the title of the fix. Extensions bring their own in `ScriptExtension.diagnostics`.
// Placeholders are `{name}`; `{dym}` in a hint is the did-you-mean sentence of the suggestions.

import type { DiagnosticTemplate } from './types';

export const CORE_DIAGNOSTICS: Record<string, DiagnosticTemplate> = {
  'internal.error': { severity: 'error', message: 'Something went wrong inside the script compiler at line {line}.', hint: 'This is a bug in the script compiler, not in your script. Copy the details and report them.' },
  'syntax.unknown-statement': { severity: 'error', message: 'I do not know the statement `{word}`.', hint: '{dym}', fix: 'Change to `{best}`.' },
  'op.param-unknown': { severity: 'error', message: '`{name}` is not a parameter of `{op}`.', hint: '{dym} {list}', fix: 'Change `{name}` to `{best}`.' },
  'op.param-missing': { severity: 'error', message: '`{op}` needs the parameter `{name}`.', hint: 'Give it as an argument, for example: run {op}({name} = ...).{others}' },
  'op.param-type': { severity: 'error', message: '`{name}` should be {want}, got {got}.', hint: 'Write it like this: run {op}({name} = {sample}).' },
  'op.param-invalid': { severity: 'error', message: '`{name}`{problem}.', hint: 'The operator {op} is described in the command palette.' },
  'syntax.unexpected': { severity: 'error', message: 'I did not expect {word} here.', hint: '{dym} {usage}', fix: 'Change to `{best}`.' },
  'ext.unknown': { severity: 'error', message: 'There is no extension called `{name}`.', hint: '{dym} The extensions are {list}.' },
  'ext.use-word-is-library': { severity: 'warning', message: '`use {name}` turns on the {name} extension; your saved script "{name}" is not loaded by it.', hint: 'For the saved script write `use "{name}"` with double quotes.', fix: 'Add the quotes.' },
  'ext.use-string-is-extension': { severity: 'error', message: 'There is no saved script called "{name}".', hint: 'For the {name} extension write `{usage}` without quotes around `{name}`.', fix: 'Remove the quotes.' },
  'ext.option-unknown': { severity: 'error', message: 'The {ns} extension has no option `{name}`.', hint: '{dym} Write: {usage}.' },
  'ext.use-twice': { severity: 'error', message: '`use {ns}` is given twice with different {what} ({first} on line {line}, {second} here).', hint: 'A script {once}. Remove one of the lines.' },
  'ext.unavailable': { severity: 'error', message: '`{use}` needs the {ns} extension, and it cannot work here: {reason}.', hint: '{help}' },
  'ext.pending': { severity: 'info', message: 'The {what} are worked out when the script runs, so this loop is not checked yet.', hint: 'Press Run, or Check with data, to work them out now.' },
  'ext.not-built': { severity: 'error', message: '`{word}` is not available in this build.', hint: 'It belongs to the {ns} extension, which has not been installed here.' },
  'name.ambiguous': { severity: 'error', message: '`{name}` could be `{a}` or `{b}` here.', hint: 'Write the full name, or add `use {ns}` at the top to choose it for the whole script.' },
  'name.shadows-statement': { severity: 'warning', message: 'Your handler `{name}` has the same name as the statement `{usage}`; this script calls your handler.', hint: 'Rename the handler to use the statement.' },
  'select.nothing-matched': { severity: 'warning', message: 'No element matches these elements, so nothing is {done}.', hint: 'Check the elements after `{stmt}`.' },
  'select.field-unknown': { severity: 'warning', message: 'No element matches, and no column is called `{name}`.', hint: '{dym} The columns include {list}.', fix: 'Change `{name}` to `{best}`.' },
  'name.column-unknown': { severity: 'error', message: '`{name}` is not a column of the {ns} extension.', hint: '{dym} The {ns} columns are {list}.', fix: 'Change to `{best}`.' },
  'name.namespace-unknown': { severity: 'error', message: 'There is no extension called `{ns}`, so `{name}` is not a column.', hint: '{dym} The extensions are {list}.', fix: 'Change `{ns}` to `{best}`.' },
  'name.namespace-typo': { severity: 'warning', message: 'No column is called `{name}`, so it reads as empty for every element.', hint: '{dym}' },
  'collection.unknown': { severity: 'error', message: 'I do not know what to loop over in `{name}`.', hint: '{dym} You can loop over {list}, or over the items, words, lines and chars of a text.', fix: 'Change to `{best}`.' },
  'collection.item-mismatch': { severity: 'error', message: 'The things in `{plural}` are called `{item}`, not `{given}`.', hint: 'Write: repeat for each {item} in {plural}.', fix: 'Change `{given}` to `{item}`.' },
  'collection.field-unknown': { severity: 'error', message: '{a} {item} has no `{name}`.', hint: '{dym} {a} {item} has {fields}.', fix: 'Change `{name}` to `{best}`.' },
  'collection.order-unknown': { severity: 'error', message: 'I cannot put {plural} in order of `{name}`.', hint: '{dym} The orders are {orders}, or any field of a {item}; add `descending` to turn it round.' },
  'collection.too-many': { severity: 'error', message: 'There are {count} {plural}; a loop can run at most {max} times.', hint: 'Narrow them, for example: {example}.' },
  'value.length-unit-missing': { severity: 'error', message: 'A distance needs a unit: {n} what?', hint: 'Write {n} mm, 2 cm or 0.02 m.' },
  'value.time-unit-missing': { severity: 'warning', message: 'A time needs a unit: {n} what?', hint: 'Write {n} {sec} or {n} {min}; a plain number still counts as seconds, but the unit makes the script clear.', fix: 'Add `{sec}`.' },
  'value.length-unit-unknown': { severity: 'error', message: 'I do not know the distance unit `{unit}`.', hint: 'Distances are in m, cm or mm.' },
  'value.length-not-here': { severity: 'error', message: 'A distance such as `{text}` cannot stand here.', hint: 'Write a plain number; distances belong after `within`, `radius` and the like.' },
  'block.unclosed': { severity: 'error', message: 'This `{kind}` is never closed.', hint: 'Add `end {word}` after its last statement.', fix: 'Add `end {word}` after line {last}.' },
  'block.wrong-end': { severity: 'error', message: '`end {given}` closes nothing here: the open block is the `{kind}` of line {line}.', hint: 'Close the {kind} first with `end {word}`.' },
  'collection.needs-model': { severity: 'error', message: '`repeat for each {item}` needs the model, and none is loaded.', hint: 'Open a model, then run the script again.' },
  'syntax.expected-word': { severity: 'error', message: 'Expected `{word}` after {after}.', hint: 'For example: within 2 m of class IfcStair, or near class IfcStair within 2 m.' },
  'syntax.more-errors': { severity: 'info', message: 'and {n} more.', hint: 'Fix the first ones; the rest may go with them.' },
};

/** The lines of the generated error page (docs-features/animation-script-errors.md), by code. */
export const CORE_AREA = 'core';
