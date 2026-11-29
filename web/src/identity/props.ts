// `XR_Identity`, the property set of the element id (concrete-v2.md section 2.5). An identity set, not a facet: no Code, Confidence or
// NeedsReview. Typed values for the facet-set writer in `src/ifcsave/additions.ts`.

import type { PropSpec } from '../ifcsave/families';
import { bboxText } from './assign';
import type { IdentityRecord } from './assign';
import { schemeText } from './scheme';

export const IDENTITY_PSET = 'XR_Identity';
export const IDENTITY_PROPERTIES = ['Uid', 'Scheme', 'Bbox', 'ShapeKey', 'PreviousUid', 'DuplicateOf', 'ExportId'] as const;

/** The properties of one id, in order. Empty values are left out. `exportId` is set by the rebar export only. */
export function identityProps(r: IdentityRecord, resolutionMm: number, exportId = ''): PropSpec[] {
  const out: PropSpec[] = [];
  const put = (name: string, type: PropSpec['type'], value: string): void => { if (value !== '') out.push({ name, type, value }); };
  put('Uid', 'IfcIdentifier', r.uid);
  put('Scheme', 'IfcLabel', schemeText(resolutionMm));
  put('Bbox', 'IfcLabel', bboxText(r.cells));
  put('ShapeKey', 'IfcIdentifier', r.shapeKey);
  put('PreviousUid', 'IfcIdentifier', r.previousUid);
  put('DuplicateOf', 'IfcIdentifier', r.duplicateOf);
  put('ExportId', 'IfcIdentifier', exportId);
  return out;
}

/** The typed sets by GlobalId for `planOf({ typedSets })`. */
export function identitySets(records: readonly IdentityRecord[], resolutionMm: number, exportId = ''): Map<string, Record<string, PropSpec[]>> {
  const m = new Map<string, Record<string, PropSpec[]>>();
  for (const r of records) m.set(r.globalId, { [IDENTITY_PSET]: identityProps(r, resolutionMm, exportId) });
  return m;
}
