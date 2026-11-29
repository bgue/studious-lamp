// The setting `identity.resolution` (mm): the cell size of the element id. Kept in the params document (section `identity`). Changing it
// changes every id, and the viewer says so (acceptance A11).

import { DEFAULT_RESOLUTION_MM, parseResolution } from './scheme';

export const IDENTITY_SECTION = 'identity';

let resolutionMm = DEFAULT_RESOLUTION_MM;
const listeners = new Set<(r: number, previous: number) => void>();

export const identityResolution = (): number => resolutionMm;

/** Set the resolution. Throws an Error with a plain message for a value that is not a whole number of millimetres from 1 to 1000. */
export function setIdentityResolution(v: unknown): number {
  const r = parseResolution(v);
  if (r === resolutionMm) return r;
  const previous = resolutionMm;
  resolutionMm = r;
  for (const l of listeners) l(r, previous);
  return r;
}

export const onIdentityResolution = (cb: (r: number, previous: number) => void): (() => void) => { listeners.add(cb); return () => listeners.delete(cb); };

/** The warning shown when the resolution changes. */
export const resolutionWarning = (r: number, previous: number): string =>
  `The resolution is now ${r} mm (it was ${previous} mm). Every element id changes. Ids made at ${previous} mm never match ids made at ${r} mm; an earlier export keeps its manifest, which can be re-derived at the new resolution.`;

export const paramSection = {
  collect: (): { resolution: number } => ({ resolution: resolutionMm }),
  apply(value: unknown, bad: string[], path: string): void {
    const r = (value as { resolution?: unknown } | null)?.resolution;
    if (r === undefined) return;
    try { setIdentityResolution(r); } catch { bad.push(`${path}.resolution`); }
  },
  factory: (): { resolution: number } => ({ resolution: DEFAULT_RESOLUTION_MM }),
};
