// Manifests of the pin view operators (docs/design/operators.md section 7): colour the pins of the field issues by a column, hide or
// show them by a query, filter the list. Data only: the implementation is in `pinOpsImpl.ts`, loaded on the first run.
// The queries use the language of the issue table (docs/design/field-issues.md section 6): `Type = 'RFI'`, `Field.Specialty = 'Electrical'
// AND unit = '20'`. They run from a script (`run issues.pinsHide(where = "Type = 'RFI'")`), the palette and MCP.

import type { AnyOp, OpManifest } from '../ops/types';

const WHERE = (what: string): AnyOp['params'] => ({
  type: 'object',
  properties: { where: { type: 'string', maxLength: 2000, description: `${what} Issue query, such as Type = 'RFI' or Field.Specialty = 'Electrical' AND unit = '20'.` } },
  required: ['where'],
  additionalProperties: false,
});

const base: Pick<OpManifest, 'version' | 'group' | 'effect' | 'needs' | 'undo' | 'surfaces' | 'ledger' | 'replay'> = { version: 1, group: 'Issues', effect: 'view', needs: ['viewer'], undo: 'none', surfaces: ['palette', 'script', 'mcp'], ledger: 'never', replay: 'note' };
const load = (k: string) => (): Promise<never> => import('./pinOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const poll = (ctx: Parameters<NonNullable<AnyOp['poll']>>[0]): string | null => (ctx.services.has('field') ? null : 'The field issues are not installed.');

export const PIN_OPS: AnyOp[] = [
  {
    ...base, id: 'issues.pinsColour', label: 'Issues: colour pins by', poll, load: load('pinsColour'),
    description: 'Colour the pins of the issues by Type, Status, Level, a property (Set.Prop, such as Field.Specialty) or a location role (unit, part, cell). The legend follows.',
    params: {
      type: 'object',
      properties: { by: { type: 'string', maxLength: 120, description: 'Type, Status, Level, Set.Prop, or a location role such as unit.' } },
      required: ['by'],
      additionalProperties: false,
    },
  },
  { ...base, id: 'issues.pinsHide', label: 'Issues: hide pins where', poll, load: load('pinsHide'), description: 'Hide the pins of the issues that match a query. The list is not changed.', params: WHERE('The issues to hide.') },
  { ...base, id: 'issues.pinsShow', label: 'Issues: show pins where', poll, load: load('pinsShow'), description: 'Show the pins of the issues that match a query again (also those an earlier hide took out).', params: WHERE('The issues to show.') },
  { ...base, id: 'issues.pinsOnly', label: 'Issues: show only pins where', poll, load: load('pinsOnly'), description: 'Show only the pins of the issues that match a query; every other pin is hidden. The list is not changed.', params: WHERE('The only issues whose pins show.') },
  {
    ...base, id: 'issues.pinsReset', label: 'Issues: reset pins', poll, load: load('pinsReset'),
    description: 'Show all pins again and colour them by type. The list filter stays.',
    params: { type: 'object', properties: {}, additionalProperties: false },
  },
  {
    ...base, id: 'issues.filter', label: 'Issues: filter where', poll, load: load('issuesFilter'),
    description: 'Filter the issue list and the pins by a query. An empty query clears the filter.',
    params: {
      type: 'object',
      properties: { where: { type: 'string', maxLength: 2000, default: '', description: "Issue query, such as status = 'Open' AND Field.Area = 'North'. Empty clears the filter." } },
      additionalProperties: false,
    },
  },
  {
    ...base, id: 'issues.split', label: 'Issues: overhead and 3D split screen', poll, load: load('issuesSplit'),
    description: 'Put the overhead plan of the issues beside the live 3D view (left and right on a desktop, top and bottom on a phone or a narrow window), with a draggable divider. The pins show in both panes with the same numbers and colours; selecting one in either pane or in the Issues list highlights it in both, frames it in 3D and centres it on the plan; the 3D camera shows on the plan as a glyph with its view cone. on = false restores the normal layout. The ratio (the share of the 3D view, 0.2 to 0.8) is kept in the browser.',
    params: {
      type: 'object',
      properties: {
        on: { type: 'boolean', default: true, description: 'true opens the split, false closes it.' },
        ratio: { type: 'number', minimum: 0.2, maximum: 0.8, description: 'The share of the stage the 3D view takes, 0.2 to 0.8. Kept in the browser when absent.' },
      },
      additionalProperties: false,
    },
  },
];
