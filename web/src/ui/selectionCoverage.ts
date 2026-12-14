// How much of the view a selection covers. Pure maths (no DOM, no three): the plugin projects the corners of the selection's box
// and this says what share of the picture the box's outline fills. Used for the quiet hint "Selected element is small in this view".

/** Below this share of the view the hint shows. */
export const SMALL_SHARE = 0.01;

/**
 * The share (0 to 1) of the view that the outline of `ndc` points covers. The points are normalised device coordinates (the view
 * is x and y from -1 to 1). The outline is clipped to the view, so a box that is mostly off screen counts for what is on it.
 */
export function viewShare(ndc: ReadonlyArray<readonly [number, number]>): number {
  if (!ndc.length) return 0;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const [x, y] of ndc) {
    if (x < x0) x0 = x;
    if (x > x1) x1 = x;
    if (y < y0) y0 = y;
    if (y > y1) y1 = y;
  }
  const w = Math.min(1, x1) - Math.max(-1, x0);
  const h = Math.min(1, y1) - Math.max(-1, y0);
  if (!(w > 0) || !(h > 0)) return 0;
  return (w * h) / 4;
}

/** True when a selection with this share of the view deserves the hint. */
export function isSmallInView(share: number): boolean {
  return share < SMALL_SHARE;
}

/** The hint text. `key` is the frame key as the keymap shows it. */
export function smallHint(key: string): string {
  return `Selected element is small in this view. Press ${key} to frame it.`;
}
