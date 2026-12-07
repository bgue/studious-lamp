// The frame of the zones at compile time: `inside zone` turns a `point x, y, z` of IFC metres into the viewer frame, which needs the
// origin shift of the open model. The script modules are pure and may not look at the viewer, so the host file of the extension
// (src/plugins/scriptExt/zones.ts) hands this module a reader, and the extension asks it.

export type Shift = readonly [number, number, number];

let reader: () => Shift | null = () => null;

/** The host sets where the origin shift of the open model is read from. Returns the function that puts the old reader back. */
export function setShiftReader(f: () => Shift | null): () => void {
  const was = reader;
  reader = f;
  return () => {
    reader = was;
  };
}

/** The origin shift of the open model (IFC frame), or zero when there is no model or no reader. */
export function currentShift(): Shift {
  try {
    return reader() ?? [0, 0, 0];
  } catch {
    return [0, 0, 0];
  }
}

/** IFC metres to the viewer frame: v = (x - sx, z - sz, -(y - sy)). */
export function ifcToViewer(p: readonly [number, number, number], shift: Shift): [number, number, number] {
  return [p[0] - shift[0], p[2] - shift[2], -(p[1] - shift[1])];
}
