// The direction funnel on the you-are-here dot: it opens the way the phone faces, as wide as the compass is unsure, and turns green when the place looked
// for is inside it. In place of turn by turn, which GPS on a site is not good enough for. The live map page has the same numbers in its own script (XG in
// issues/overheadGps.ts); tests/issues-overhead-map.test.ts compares the two.

/** Pixels from the dot. */
export const FUNNEL_R = 84;
/** Degrees to each side. `accuracy` is what the phone says its compass is off by, null when it does not say. */
export const funnelHalf = (accuracy: number | null): number => (accuracy === null || !(accuracy >= 0) ? 25 : Math.max(18, Math.min(45, accuracy)));
export const inFunnel = (heading: number, bearing: number, half: number): boolean => Math.abs(((bearing - heading) % 360 + 540) % 360 - 180) <= half;
/** An outline around 0,0 that opens upwards. */
function sector(half: number, r: number): string {
  const a = half * Math.PI / 180, x = (r * Math.sin(a)).toFixed(1), y = (-r * Math.cos(a)).toFixed(1);
  return `M0 0L-${x} ${y}A${r} ${r} 0 0 1 ${x} ${y}z`;
}
/**
 * Opens upwards from 0,0; blue, and green when the place is inside. Strong at the dot and faint at the end, by three sectors over each other: the pages
 * hold no url(), not even one to a gradient of their own. The line around it can be seen in the sun.
 */
export function funnelSvg(half: number, inside: boolean): string {
  const c = inside ? '#137a35' : '#1a73e8';
  return [1, 0.7, 0.4].map((k) => `<path d="${sector(half, Math.round(FUNNEL_R * k))}" fill="${c}" fill-opacity=".22"${k === 1 ? ` stroke="${c}" stroke-width="2" stroke-opacity=".85" stroke-linejoin="round"` : ''}/>`).join('');
}
