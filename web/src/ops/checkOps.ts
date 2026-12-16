// Manifest of `report.write`: the results of the last run of a script with `check` blocks as a CSV, JSON or BCF file. The implementation is
// in `checkOpsImpl.ts`, loaded on the first run. The results are in the page (src/checks/store.ts); they leave it only through this
// operator, which is an export: it asks first, like every export.

import type { AnyOp } from './types';

export const CHECK_OPS: AnyOp[] = [
  {
    id: 'report.write', label: 'Write the results of the checks (CSV, JSON or BCF)', group: 'Export', version: 1, effect: 'export', needs: ['model', 'viewer'], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note',
    description: 'Writes every result of the last run of a script that has `check` blocks: csv has one row per element and rule (rule, severity, result, reason, globalid, name, class, line), json has {checks, results}, bcf has one issue for each failure or warning with its element selected. '
      + 'In a script: `export report.write(name = "door-checks", format = "csv")`. No person is named in the file.',
    params: {
      type: 'object',
      properties: {
        name: { type: 'string', maxLength: 80, default: 'check-report', description: 'File name without the extension: letters, digits, - and _ (other characters become -).' },
        format: { type: 'string', enum: ['csv', 'json', 'bcf'], default: 'csv', description: 'csv, json or bcf (a BCF 2.1 file with one issue for each failure or warning).' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { file: { type: 'string' }, format: { type: 'string' }, rows: { type: 'integer' }, topics: { type: 'integer' }, bytes: { type: 'integer' } } },
    load: () => import('./checkOpsImpl').then((m) => m.reportWrite),
  },
] as AnyOp[];
