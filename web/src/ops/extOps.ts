// Manifests of the read operators that give the data of the script language's extensions as data: `clash.list`, `plant.connected`
// and `fourd.stateAt`. (`revision.diff` is the extension's read operator too; it is in ops/reviewOps.ts.) Data only: the implementations sit
// in the extension files (src/anim/script/ext/) (`clash/index.ts`, `plant/index.ts`, `fourd/index.ts`) next to the `prepare` code they share, loaded on the first run.

import { NO_PARAMS } from '../input/ops';
import type { AnyOp } from './types';

const base = { version: 1, params: NO_PARAMS, undo: 'none', effect: 'read', ledger: 'never', replay: 'note', surfaces: ['palette', 'cli', 'mcp', 'script'] } as const;

export const EXT_OPS: AnyOp[] = [
  {
    ...base, id: 'clash.list', label: 'Clashes: list the rows', group: 'Clashes', needs: ['viewer', 'model', 'geometry'], surfaces: ['palette', 'mcp', 'script'],
    load: () => import('../anim/script/ext/clash').then((m) => m.clashListImpl),
    description: 'The clash rows of the model, worst first: the penetrations (and, when asked, what the Clearance tool found) with title, severity, priority, status, gap, storey, the two GlobalIds and where they meet. '
      + 'The rows of `repeat for each clash in clashes` of the script language. It runs the Penetrations analysis, which needs the geometry of the model, so it is refused on the command line.',
    params: {
      type: 'object',
      properties: {
        checks: { type: 'array', items: { type: 'string', enum: ['penetration', 'clearance'] }, maxItems: 2, description: 'The checks to list; penetration when absent. Clearance reads what the Clearance tool found.' },
        priority: { type: 'string', enum: ['High', 'Normal', 'Low'], description: 'Only rows of this priority.' },
        status: { type: 'string', enum: ['opening', 'no opening', 'unknown'], description: 'Only penetrations with this status.' },
        limit: { type: 'integer', minimum: 1, maximum: 2000, default: 200, description: 'The most rows returned; the count says how many there are.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { checks: { type: 'array' }, count: { type: 'integer' }, byPriority: { type: 'object' }, truncated: { type: 'boolean' }, rows: { type: 'array' } } },
  },
  {
    ...base, id: 'plant.connected', label: 'Plant: connected elements', group: 'Plant', needs: ['model'],
    load: () => import('../anim/script/ext/plant').then((m) => m.plantConnectedImpl),
    description: 'The pipework, ducts and equipment next to the named elements (the script relation `connected to`), or after (`downstream`) or before (`upstream`) them when you say where the flow starts. '
      + 'Connections come from the ports of the file, or from ends that touch within the tolerance (the result says which). It uses bounding boxes, so it runs on the command line too.',
    params: {
      type: 'object',
      properties: {
        of: { type: 'string', format: 'criteria', maxLength: 2000, description: 'The elements to start from: a criteria text such as name contains \'P-101A\', or one GlobalId.' },
        direction: { type: 'string', enum: ['any', 'downstream', 'upstream'], default: 'any', description: 'any: the elements directly connected. downstream or upstream: everything along the flow from the named elements; needs flowFrom.' },
        flowFrom: { type: 'string', format: 'criteria', maxLength: 2000, description: 'Where the flow starts (a criteria text or one GlobalId); needed for downstream and upstream.' },
        tolerance: { type: 'number', minimum: 0, maximum: 1000, default: 20, 'x-unit': 'mm', description: 'How close two ends must be to count as touching, when the file has no ports.' },
        limit: { type: 'integer', minimum: 1, maximum: 5000, default: 500, description: 'The most elements returned; the count says how many there are.' },
      },
      required: ['of'],
      additionalProperties: false,
    },
    result: { type: 'object', properties: { source: { type: 'string' }, links: { type: 'integer' }, toleranceMm: { type: 'integer' }, of: { type: 'integer' }, inGraph: { type: 'integer' }, direction: { type: 'string' }, count: { type: 'integer' }, truncated: { type: 'boolean' }, elements: { type: 'array' } } },
  },
  {
    ...base, id: 'fourd.stateAt', label: '4D: state of the elements on a date', group: '4D', needs: ['model'],
    load: () => import('../anim/script/ext/fourd').then((m) => m.fourdStateAtImpl),
    description: 'The state of the elements of a 4D plan on a date: future, existing, active, complete, behind, ahead or removed, as counts and, with state, the elements in that state (the script sets `late at date`, `completed at date` and the others). '
      + 'The plan is a plan file made by `xray-4d plan`, so it runs on the command line; without a file it is the plan the 4D tab built.',
    params: {
      type: 'object',
      properties: {
        date: { type: 'string', maxLength: 40, description: 'The date, year-month-day such as 2027-03-01.' },
        plan: { type: 'object', format: 'file', description: 'A 4D plan file (.4d.json). The plan of the 4D tab when absent.' },
        planName: { type: 'string', maxLength: 120, 'x-private': true, description: 'Which loaded plan, when several are (the name of the schedule).' },
        state: { type: 'string', enum: ['existing', 'future', 'active', 'complete', 'removed', 'behind', 'ahead'], description: 'Also list the elements in this state.' },
        limit: { type: 'integer', minimum: 1, maximum: 5000, default: 500, description: 'The most elements listed.' },
      },
      required: ['date'],
      additionalProperties: false,
    },
    result: { type: 'object', properties: { date: { type: 'string' }, plan: { type: 'string' }, counts: { type: 'object' }, total: { type: 'integer' }, notInModel: { type: 'integer' }, elements: { type: 'array' } } },
  },
] as AnyOp[];
