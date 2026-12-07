// The messages of the look extension (docs/design/script-extensions.md B.4 cases 28 to 32, and the ones the same statements need).
// Codes are stable. `{name}` placeholders; `{dym}` in a hint is the did-you-mean sentence.

import type { DiagnosticTemplate } from '../types';

export const LOOK_DIAGNOSTICS: Record<string, DiagnosticTemplate> = {
  'look.tint-field-empty': { severity: 'error', message: 'No element here has a value for `{field}`.', hint: '{dym} Use a column of the model, such as class or storey, or a property written with its set, such as Pset_WallCommon.FireRating.' },
  'look.ramp-needs-numbers': { severity: 'error', message: '`ramp {ramp}` needs numbers, and `{field}` is text (for example "{sample}").', hint: 'Leave out the ramp to give each value its own colour.', fix: 'Leave out `ramp {ramp}`' },
  'look.too-many-values': { severity: 'warning', message: '`{field}` has {count} different values here; the {shown} most common get a colour and the rest are grey.', hint: 'Tint by a field with fewer values, or narrow the elements.' },
  'look.legend-empty': { severity: 'error', message: 'There is nothing for the legend to show yet.', hint: 'Put a `tint ... by <field>` before it, or list the entries: legend "Status" with red "Late", green "On time".' },
  'look.percent-range': { severity: 'error', message: 'The amount {n} is outside 0 to 100 percent.', hint: '`{stmt} ... by 85 percent` makes the elements 85 percent {effect}.' },
  'look.ramp-unknown': { severity: 'error', message: 'I do not know the ramp `{name}`.', hint: '{dym} The ramps are {ramps}; the palettes are safe and bright.' },
  'look.ramp-and-colours': { severity: 'error', message: '`ramp` and `colours` cannot both be given.', hint: 'A ramp makes the colours itself. Keep one of the two.' },
  'look.steps-range': { severity: 'error', message: 'The number of steps {n} is outside 2 to 9.', hint: 'For example: tint everything by Pset_WallCommon.ThermalTransmittance ramp heat steps 5.' },
  'look.not-numbers': { severity: 'error', message: '`{field}` has no numbers here (for example "{sample}"), so it cannot be tinted `as numbers`.', hint: 'Leave out `as numbers` to give each value its own colour.' },
  'look.from-to-text': { severity: 'error', message: '`from {from} to {to}` needs numbers, and `{field}` is text (for example "{sample}").', hint: 'Leave out `from` and `to`, or tint by a numeric field.' },
  'look.colours-few': { severity: 'warning', message: 'You gave {given} colours and `{field}` has {count} different values; the rest are grey.', hint: 'Give a colour for each value, or leave out `colours` to use the palette.' },
  'look.colour-unknown': { severity: 'error', message: 'I do not know the colour "{name}".', hint: '{dym} Write #rrggbb (like #e53935) or one of {names}.' },
  'look.nothing-matched': { severity: 'warning', message: 'No element matches these elements, so nothing is {done}.', hint: 'Check the elements after `{stmt}`.' },
};
