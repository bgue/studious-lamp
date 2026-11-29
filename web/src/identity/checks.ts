// Pre-export checks (concrete-export.md section 7, concrete-acceptance.md C2, C6, D7). Pure: ids and the class and role of each element
// in, a list of findings out. A finding with `confirm` stops the export until the person confirms it.

import type { IdentityRecord, IdentityWarning } from './assign';

export interface Finding {
  kind: 'no-geometry' | 'aggregate' | 'duplicate' | 'discriminator-clash' | 'open-mesh' | 'class-vs-geometry' | 'sliver';
  /** The export needs a confirmation. */
  confirm: boolean;
  count: number;
  message: string;
  globalIds: string[];
}

export interface CheckInput {
  records: readonly IdentityRecord[];
  warnings: readonly IdentityWarning[];
  skipped: ReadonlyArray<{ globalId: string; reason: 'no-geometry' | 'aggregate' }>;
}

const MM = 1000;
const shown = (ids: string[]): string[] => ids.slice(0, 50);

/** Extents in mm of an exact box. */
const extent = (b: readonly number[]): [number, number, number] => [(b[3]! - b[0]!) / MM, (b[4]! - b[1]!) / MM, (b[5]! - b[2]!) / MM];

export function preExportChecks(i: CheckInput): Finding[] {
  const out: Finding[] = [];
  const add = (f: Omit<Finding, 'count' | 'globalIds'> & { ids: string[] }): void => {
    if (f.ids.length) out.push({ kind: f.kind, confirm: f.confirm, message: f.message, count: f.ids.length, globalIds: shown(f.ids) });
  };
  add({ kind: 'no-geometry', confirm: false, ids: i.skipped.filter((s) => s.reason === 'no-geometry').map((s) => s.globalId), message: 'Elements with a concrete role and no geometry get no id and are left out of the coverage totals.' });
  add({ kind: 'aggregate', confirm: false, ids: i.skipped.filter((s) => s.reason === 'aggregate').map((s) => s.globalId), message: 'Decomposed parents (assemblies, stairs with flights) get no id; their parts have one. The manifest lists the parents with their parts.' });
  add({ kind: 'duplicate', confirm: true, ids: i.warnings.filter((w): w is Extract<IdentityWarning, { kind: 'duplicate' }> => w.kind === 'duplicate').map((w) => w.globalId), message: 'Identical copies of an element (same box, same shape). They get -2, -3 by GlobalId and DuplicateOf. This is a model defect.' });
  add({ kind: 'discriminator-clash', confirm: true, ids: i.warnings.filter((w): w is Extract<IdentityWarning, { kind: 'discriminator-clash' }> => w.kind === 'discriminator-clash').flatMap((w) => w.globalIds), message: 'Different shapes in one box whose shape keys start alike. They are numbered like duplicates.' });
  add({ kind: 'open-mesh', confirm: false, ids: i.warnings.filter((w): w is Extract<IdentityWarning, { kind: 'open-mesh' }> => w.kind === 'open-mesh').map((w) => w.globalId), message: 'The surface is not closed: the volume is estimated and the shape key marks it open. The id is still issued.' });
  const wrong: string[] = [], slivers: string[] = [];
  for (const r of i.records) {
    const [x, y, z] = extent(r.boxUm);
    const h = Math.max(x, y);
    const cls = r.ifcClass.replace(/StandardCase$/, '');
    if ((cls === 'IfcSlab' && z > 2 * h && h > 0) || (cls === 'IfcBeam' && z > 3 * Math.max(Math.min(x, y), 1) && z > h) || cls === 'IfcMember' || cls === 'IfcBuildingElementProxy') wrong.push(r.globalId);
    if (Math.min(x, y, z) < 2) slivers.push(r.globalId);
  }
  add({ kind: 'class-vs-geometry', confirm: true, ids: wrong, message: 'The class does not fit the shape: a vertical slab, a tall thin beam, or a member or proxy standing in for concrete. The role follows the geometry, not the class.' });
  add({ kind: 'sliver', confirm: false, ids: slivers, message: 'Slivers: an extent under 2 mm. Check that these are real parts.' });
  return out;
}

/** True when an export needs the person's confirmation first. */
export const needsConfirmation = (f: readonly Finding[]): boolean => f.some((x) => x.confirm);
