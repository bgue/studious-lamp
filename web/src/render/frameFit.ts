// Fit a sphere into the part of the canvas that no panel covers. On a phone the tool rail and the sidebar rails lie over the
// left and right edges of the canvas, so a view framed on the whole canvas puts part of the model under them.
// Pure: frameAll() in renderer.ts uses it with the insets the shared overlay measures (src/ui/overlay.ts, chromeInsets).

export interface FrameInsets {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

export interface InsetFit {
  /** The full angle (radians) the sphere must fit in: the smaller of the visible vertical and horizontal angles. */
  fit: number;
  /** Where the centre of the visible area is, in normalized device coordinates (-1..1, y up). */
  cx: number;
  cy: number;
}

/** Insets that would leave less than this share of the canvas are ignored (a drawer over most of a phone). */
const MIN_VISIBLE = 0.4;

/**
 * The fit angle and the visible centre for a perspective camera of vertical field of view `fov` (radians) and `aspect`,
 * on a canvas of `w` x `h` px with `ins` px covered at each edge. With no insets this is the plain fit:
 * min(fov, horizontal fov), centred.
 */
export function insetFit(fov: number, aspect: number, w: number, h: number, ins: FrameInsets | null): InsetFit {
  let { top, right, bottom, left } = ins ?? { top: 0, right: 0, bottom: 0, left: 0 };
  const clamp = (v: number) => (Number.isFinite(v) && v > 0 ? v : 0);
  top = clamp(top);
  right = clamp(right);
  bottom = clamp(bottom);
  left = clamp(left);
  if (!(w > 0) || !(h > 0) || w - left - right < w * MIN_VISIBLE) left = right = 0;
  if (!(w > 0) || !(h > 0) || h - top - bottom < h * MIN_VISIBLE) top = bottom = 0;
  const sw = w > 0 ? (w - left - right) / w : 1;
  const sh = h > 0 ? (h - top - bottom) / h : 1;
  const t = Math.tan(fov / 2);
  const half = Math.atan(Math.min(t * sh, t * aspect * sw));
  return {
    fit: 2 * half,
    cx: w > 0 ? (left - right) / w : 0,
    cy: h > 0 ? (bottom - top) / h : 0,
  };
}
