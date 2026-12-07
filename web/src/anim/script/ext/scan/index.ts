// The scan extension (docs/design/script-extensions.md A.7, C.9): elements by how far the point cloud deviates from them.
//
//   use scan tolerance 20 mm
//   select scan deviation > 20 mm
//   select where scan.deviation > 0.02 and class = IfcWall
//
// BUILT: the grammar, the help and the message that says a point cloud is needed (`scan.no-cloud`). NOT BUILT (cut first in the cut list
// of section E): the per element numbers. The deviation run measures a distance per point and does not say which element a point belongs
// to; attributing points to elements (src/pointcloud/surface.ts) is the missing part. With a cloud open, a script that needs the numbers
// gets `scan.not-computed`; the columns read as empty.

import { registerColumns } from '../host';
import { once } from '../clash/shared';
import type { ColumnDef, CompileCtx, ExtData, ExtHost, ExtNeed, HelpEntry, Length, ParseCtx, ScriptExtension, SetDef, Unavailable } from '../types';
import { isPending } from '../types';
import { scanPort } from './port';

export interface ScanData {
  /** `no-cloud`: no cloud is open. `not-computed`: a cloud is open, and the per element numbers are not built. */
  state: 'no-cloud' | 'not-computed';
  tolerance: number;
}

const OPS = ['>', '>=', '<', '<=', '='] as const;
type Op = (typeof OPS)[number];
interface ScanNode {
  op: Op;
  len: Length;
}

function parseScanSet(p: ParseCtx): ScanNode {
  const t = p.cursor.peek();
  if (!t || t.type !== 'punct' || !(OPS as readonly string[]).includes(t.text)) throw p.fail('syntax.expected-word', { word: 'a comparison such as `>`', after: '`scan deviation`' }, t);
  p.cursor.next();
  return { op: t.text as Op, len: p.length() };
}

function resolveScan(_node: unknown, c: CompileCtx): string[] {
  const d = c.data<ScanData>('scan');
  if (isPending(d)) return [];
  once(c, `scan:${d.state}`, () => c.err(d.state === 'no-cloud' ? 'scan.no-cloud' : 'scan.not-computed', c.site(), {}));
  return [];
}

const SETS: SetDef[] = [{ words: ['scan', 'deviation'], how: { parse: parseScanSet, resolve: resolveScan } }];

const empty = (): null => null;
const COLUMNS: ColumnDef[] = [
  { name: 'deviation', kind: 'number', short: false, describe: 'The 95th percentile of the distance of the scan points to the element, in metres (not built: empty).', get: empty },
  { name: 'max', kind: 'number', short: false, describe: 'The largest distance of a scan point to the element, in metres (not built: empty).', get: empty },
  { name: 'mean', kind: 'number', short: false, describe: 'The mean distance of the scan points to the element, in metres (not built: empty).', get: empty },
  { name: 'points', kind: 'number', short: false, describe: 'How many scan points belong to the element (not built: empty).', get: empty },
];

export function prepareScan(need: ExtNeed, host: ExtHost): ExtData | Unavailable {
  if (!host.model) return { unavailable: 'no model is open', hint: 'Open a model, then run the script again.' };
  const port = scanPort();
  const tol = typeof need.options.tolerance === 'number' ? (need.options.tolerance as number) : 0.02;
  const data: ScanData = { state: port?.hasCloud() ? 'not-computed' : 'no-cloud', tolerance: tol };
  registerColumns(host.model.scene, 'scan', COLUMNS, data);
  return data;
}

const HELP: HelpEntry[] = [
  { id: 'scan.set', group: 'Point cloud', syntax: 'scan deviation <op> <length>', summary: 'The elements the point cloud deviates from by more (or less) than a distance: the 95th percentile of the distance of the points that belong to the element. Needs an open, aligned point cloud. The per element numbers are not built yet.', example: 'select scan deviation > 20 mm' },
  { id: 'scan.use', group: 'Point cloud', syntax: 'use scan tolerance <length>', summary: 'The distance under which a point counts as on the element (default 20 mm).', example: 'use scan tolerance 10 mm' },
  { id: 'scan.columns', group: 'Point cloud', syntax: 'scan.deviation | scan.max | scan.mean | scan.points', summary: 'Columns of every element, in metres (points: a count). Not built yet: they are empty.', example: 'select where scan.deviation > 0.02' },
];

const EBNF = `ScanSet       ::= "scan" "deviation" CmpOp Length
ScanOption    ::= "tolerance" Length
ScanColumn    ::= "scan.deviation" | "scan.max" | "scan.mean" | "scan.points"`;

export const SCAN_EXTENSION: ScriptExtension = {
  ns: 'scan',
  title: 'Point cloud',
  summary: 'Elements by how far the scan deviates from the model.',
  options: [
    {
      name: 'tolerance',
      plural: 'tolerances',
      once: 'sets one tolerance',
      usage: 'use scan tolerance 20 mm',
      parse(p: ParseCtx): number {
        const len = p.length();
        if (len.v.k !== 'num') throw p.fail('syntax.expected-word', { word: 'a number of millimetres', after: '`tolerance`' }, len);
        return len.v.v * (len.unit === 'mm' ? 0.001 : len.unit === 'cm' ? 0.01 : 1);
      },
    },
  ],
  sets: SETS,
  columns: COLUMNS,
  prepare: prepareScan,
  diagnostics: {
    'scan.no-cloud': { severity: 'error', message: '`scan deviation` needs a point cloud, and none is open.', hint: 'Open a point cloud and align it, then run the script again.' },
    'scan.not-computed': { severity: 'error', message: '`scan deviation` is not built yet: the point cloud does not say which element each point belongs to.', hint: 'The deviation colours of the point cloud tool are available; per element numbers are not.' },
  },
  help: HELP,
  grammar: { ebnf: EBNF, keywords: ['scan', 'deviation', 'tolerance'] },
};
