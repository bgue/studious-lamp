// The arithmetic of the look cues (ghost, desaturate, highlight, tint) on one element: pure, so the viewer sink and the tests share it.
// Colours are rgb triples in 0..1.

export type Rgb = readonly [number, number, number];

/** How far a `highlight` goes toward its colour (the rest is the element's own colour). Stronger than a tint (0.8). */
export const HIGHLIGHT_AMOUNT = 0.9;

/** Rec. 709 luma: the grey an element is pulled toward when it is desaturated. */
export const lumaOf = (c: Rgb): number => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];

/** The colour with its saturation scaled: level 1 is the colour itself, 0 its grey. */
export function desaturate(c: Rgb, level: number): [number, number, number] {
  const g = lumaOf(c);
  const k = Math.min(1, Math.max(0, level));
  return [g + (c[0] - g) * k, g + (c[1] - g) * k, g + (c[2] - g) * k];
}

const toward = (c: Rgb, to: Rgb, amount: number): [number, number, number] => [c[0] + (to[0] - c[0]) * amount, c[1] + (to[1] - c[1]) * amount, c[2] + (to[2] - c[2]) * amount];

/**
 * What an element shows: its own colour, desaturated, then the tint over it, then the highlight over that. The tint and the highlight
 * come after the desaturation on purpose: `desaturate everything` then `tint class IfcWindow red` leaves the windows red.
 */
export function composeColour(own: Rgb, saturation: number, tint: { rgb: Rgb; amount: number } | null, highlight: { rgb: Rgb; amount: number } | null): [number, number, number] {
  let c: [number, number, number] = saturation < 1 ? desaturate(own, saturation) : [own[0], own[1], own[2]];
  if (tint) c = toward(c, tint.rgb, tint.amount);
  if (highlight) c = toward(c, highlight.rgb, highlight.amount);
  return c;
}

/**
 * The alpha an element is drawn with when it is ghosted by `factor` (1 = not at all). `absolute`: the alpha was written this frame from
 * scratch (the 4D alpha), so the ghost multiplies it. Otherwise the alpha comes from a writer that read it back first (a visibility
 * fade starts from the alpha the element has), which already holds the ghost: a product would apply it twice, so the ghost is a ceiling.
 * Both give "back at the ghost alpha, not at 1" after a hide and a show.
 */
export function ghostAlpha(current: number, factor: number, absolute: boolean): number {
  return absolute ? current * factor : Math.min(current, factor);
}
