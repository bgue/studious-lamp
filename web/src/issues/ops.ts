// Manifest of the issue import operator (docs/design/operators.md section 7). Data only: the implementation is in `opsImpl.ts`.

import type { AnyOp } from '../ops/types';
import { PIN_OPS } from './pinOps';

export const ISSUE_OPS: AnyOp[] = [
  {
    id: 'issues.import', label: 'Issues: import a CSV or JSON list', group: 'BCF', version: 1, effect: 'write', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli'], ledger: 'domain', replay: 'note',
    description: 'Import a punch or RFI list, anchored by tag or coordinates, with the location from the partitions. On the command line it writes the issues as BCF under --out; the console summary goes to standard error.',
    params: {
      type: 'object',
      properties: {
        file: { type: 'object', format: 'file', description: 'The list, .csv or .json. In the viewer the file picker opens when it is absent.' },
        source: { type: 'string', maxLength: 120, description: 'Names the list for dedupe; the file name without date or version when absent.' },
        tagProp: { type: 'string', maxLength: 400, default: 'auto', description: 'The element property that holds the tags: "auto" (only when one property is clearly the tag property), "none", or a property key; several separated by comma.' },
        mapping: { type: 'object', description: 'Column name to target: title, description, type, status, priority, dueDate, labels, level, tag, globalId, x, y, z, externalId, ignore, or Set.Prop. Detected when absent.' },
        unit: { type: 'string', enum: ['m', 'mm', 'ft'], default: 'm', description: 'Unit of x, y, z.' },
        frame: { type: 'string', enum: ['ifc', 'viewer'], default: 'ifc', description: 'Frame of x, y, z.' },
        defaultType: { type: 'string', maxLength: 80, default: 'Punch', description: 'Topic type of rows without one.' },
        updateStatus: { type: 'boolean', default: false, description: 'Let the file overwrite the status of an issue that exists already.' },
        dryRun: { type: 'boolean', default: false, description: 'Plan only: report the counts and change nothing.' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { counts: { type: 'object' }, tagProperties: { type: 'array' } } },
    load: () => import('./opsImpl').then((m) => m.issuesImport),
  },
  ...PIN_OPS,
] as AnyOp[];
