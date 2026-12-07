// Help and examples of the look extension: one entry per statement (the reference page and the Script tab's help read them).

import type { HelpEntry } from '../types';

export const LOOK_HELP: HelpEntry[] = [
  { id: 'ghost', group: 'Look', syntax: 'ghost <elements> [by N percent] [fading over N]   |   ghost <elements> off', summary: 'Make the elements see-through (85 percent by default). The ghost goes on top of show and hide: a ghosted element that is hidden and shown again comes back ghosted. Lasts the fading time.', example: 'ghost everything except class IfcWindow by 85 percent fading over 1 seconds' },
  { id: 'desaturate', group: 'Look', syntax: 'desaturate <elements> [by N percent] [fading over N]   |   desaturate <elements> off', summary: 'Pull the colour of the elements toward grey (fully by default). A tint put on afterwards keeps its colour. Lasts the fading time.', example: 'desaturate class IfcSlab by 100 percent' },
  { id: 'highlight', group: 'Look', syntax: 'highlight <elements> [<colour>] [fading over N] [for N]   |   highlight <elements> off', summary: 'Colour the elements strongly (yellow by default), above any tint. With `for N` it ends by itself and the script waits that long; without, it stays until `highlight ... off` or `clear look`.', example: 'highlight class IfcDoor orange for 3 seconds' },
  { id: 'clear look', group: 'Look', syntax: 'clear look [of <elements>] [fading over N]', summary: 'Take away every ghost, desaturate, highlight and tint of these elements (of all elements when none are named). Lasts the fading time.', example: 'clear look fading over 1 seconds' },
  { id: 'tint by', group: 'Look', syntax: 'tint <elements> by <field> [ramp <name> [reversed]] [colours c, c, ...] [from A to B] [steps N] [as categories|numbers] [fading over N]', summary: 'Colour the elements by a column or property: text gives each value its own colour (the 11 most common; the rest grey), numbers go into 2 to 9 equal steps along a ramp (viridis, heat, blues, traffic, diverging). Elements without a value are left alone. Lasts the fading time.', example: 'tint everything by class' },
  { id: 'legend', group: 'Look', syntax: 'legend ["Title"] [with <colour> "label", ...] [for N]   |   legend off', summary: 'Show a colour key on the screen: the colours of the last `tint ... by`, or the entries you list. Does not wait; it stays until `legend off`, or for the `for N` seconds. It is part of a recorded film.', example: 'legend "Status" with red "Late", green "On time"' },
];

/** The FZK-Haus progress example of the docs page and of the Examples menu. It lists its legend by hand, so it also compiles (with warnings) on a model that has no "Erdgeschoss". */
export const LOOK_EXAMPLES = [
  {
    name: 'Progress: done in colour, the rest ghosted',
    model: 'AC20-FZK-Haus',
    text: `-- The ground floor is done: it keeps its colour. The rest of the house is see-through and grey.
ghost everything except where storey = "Erdgeschoss" by 85 percent fading over 1 seconds
desaturate everything except where storey = "Erdgeschoss" fading over 1 seconds
tint where storey = "Erdgeschoss" green fading over 1 seconds
legend "Progress" with green "Done: ground floor", grey "Still to come"
fly to where storey = "Erdgeschoss" over 3 seconds
caption "Ground floor finished" "The upper floors are still to come." for 3 seconds
`,
  },
];
