// "Save the IFC as well" of Export to Blender: the script and the IFC it was made for travel as one .zip (or, on the command line, as two files
// under --out) with the same base name, so the script header can name the IFC. Pure: names and the zip; the bytes of the IFC come from the
// operator (the file as opened, Save IFC with the viewer's data, or the cleaned copy).

import { writeZip } from '../bcf/zip';

/** How the IFC that travels with the script is made. */
export type IfcContent = 'asOpened' | 'withData' | 'cleaned';
export const IFC_CONTENTS: ReadonlyArray<{ id: IfcContent; label: string; title: string }> = [
  { id: 'asOpened', label: 'As opened', title: 'The IFC file exactly as it was opened' },
  { id: 'withData', label: 'With classification and element ids', title: 'Save IFC: the file with the classification facets, element ids, review state and cleanup marks of the viewer added' },
  { id: 'cleaned', label: 'Cleaned copy', title: 'Save cleaned copy: the file without the elements that model cleanup hid' },
];

/** The file names of a bundle: the script `<stem>.py`, the IFC files `<stem>.ifc`, `<stem>-2.ifc` ..., the archive `<stem>.zip`. */
export function bundleNames(stem: string, ifcCount: number): { script: string; ifc: string[]; zip: string } {
  const n = Math.max(0, Math.floor(ifcCount));
  return { script: `${stem}.py`, ifc: Array.from({ length: n }, (_, i) => (i === 0 ? `${stem}.ifc` : `${stem}-${i + 1}.ifc`)), zip: `${stem}.zip` };
}

/** What the script header says about the IFC file(s). */
export function ifcHeaderName(names: readonly string[]): string | undefined {
  if (names.length === 0) return undefined;
  return names.length === 1 ? names[0]! : `${names[0]!} and ${names.length - 1} more (${names.slice(1).join(', ')})`;
}

export interface BundleFile { name: string; data: Uint8Array }

/** One .zip with the script and the IFC files (the repo's own zip writer, as the BCF export uses). */
export function bundleZip(files: readonly BundleFile[]): Promise<Uint8Array> {
  return writeZip(files.map((f) => ({ name: f.name, data: f.data })));
}
