// Colour ramps and palettes of `tint ... by` (docs/design/script-extensions.md A.10). Pure.
//
// A ramp is for numbers: it runs through a few stops and is sampled at 0..1. A palette is for categories: its colours are used in order.

/** The named colours of the script (the same table as the parser's; a test keeps the two equal). */
export const COLOUR_NAMES: Readonly<Record<string, string>> = {
  red: '#e53935', orange: '#fb8c00', yellow: '#fdd835', green: '#43a047', teal: '#00897b', cyan: '#00acc1', blue: '#1e88e5', indigo: '#3949ab',
  purple: '#8e24aa', magenta: '#d81b60', pink: '#f48fb1', brown: '#6d4c41', grey: '#9e9e9e', gray: '#9e9e9e', white: '#ffffff', black: '#212121',
};

/** The colour of everything past the colours of a categorical tint, and of the bucket "Other". */
export const OTHER_COLOUR = '#9e9e9e';

/** Stops of each continuous ramp, from 0 to 1. */
export const RAMPS: Readonly<Record<string, readonly string[]>> = {
  viridis: ['#440154', '#3b528b', '#21918c', '#5ec962', '#fde725'],
  heat: ['#ffffb2', '#fecc5c', '#fd8d3c', '#f03b20', '#bd0026'],
  blues: ['#eff3ff', '#bdd7e7', '#6baed6', '#3182bd', '#08519c'],
  traffic: ['#2e9e4f', '#f2b705', '#d93a2f'],
  diverging: ['#2166ac', '#f7f7f7', '#b2182b'],
};

/** Palettes of categories. `safe` is Okabe and Ito (colour-blind safe; the black is a dark purple, so it shows on the dark panel of the legend); `bright` has twelve distinct colours. */
export const PALETTES: Readonly<Record<string, readonly string[]>> = {
  safe: ['#e69f00', '#56b4e9', '#009e73', '#f0e442', '#0072b2', '#d55e00', '#cc79a7', '#6a3d9a'],
  bright: ['#e6194b', '#3cb44b', '#ffe119', '#4363d8', '#f58231', '#911eb4', '#46f0f0', '#f032e6', '#bcf60c', '#fabebe', '#008080', '#e6beff'],
};

export const RAMP_NAMES: readonly string[] = [...Object.keys(RAMPS), ...Object.keys(PALETTES)];
export const isRamp = (name: string): boolean => name.toLowerCase() in RAMPS;
export const isPalette = (name: string): boolean => name.toLowerCase() in PALETTES;

const toRgb = (h: string): [number, number, number] => {
  const n = parseInt(h.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};
const toHex = (c: readonly number[]): string => `#${c.map((v) => Math.round(Math.min(255, Math.max(0, v))).toString(16).padStart(2, '0')).join('')}`;

/** Mix of two hex colours: `k` 0 is `a`, 1 is `b`. */
export function mixHex(a: string, b: string, k: number): string {
  const x = toRgb(a);
  const y = toRgb(b);
  return toHex([x[0] + (y[0] - x[0]) * k, x[1] + (y[1] - x[1]) * k, x[2] + (y[2] - x[2]) * k]);
}

/** The colour of a ramp at `k` in 0..1 (clamped), straight between its stops in sRGB. */
export function sampleRamp(name: string, k: number, reversed = false): string {
  const stops = RAMPS[name.toLowerCase()];
  if (!stops) throw new Error(`No ramp called ${name}.`);
  const p = Math.min(1, Math.max(0, reversed ? 1 - k : k)) * (stops.length - 1);
  const i = Math.min(stops.length - 2, Math.floor(p));
  return mixHex(stops[i]!, stops[i + 1]!, p - i);
}

/** `n` colours of a ramp, evenly spaced from its first stop to its last. One colour: the middle. */
export function rampColours(name: string, n: number, reversed = false): string[] {
  if (n <= 1) return [sampleRamp(name, 0.5, reversed)];
  return Array.from({ length: n }, (_, i) => sampleRamp(name, i / (n - 1), reversed));
}

/** The first `n` colours of a palette; past the end the colours come round again, lighter each time. */
export function paletteColours(name: string, n: number): string[] {
  const base = PALETTES[name.toLowerCase()] ?? PALETTES.safe!;
  return Array.from({ length: n }, (_, i) => {
    const round = Math.floor(i / base.length);
    const c = base[i % base.length]!;
    return round === 0 ? c : mixHex(c, '#ffffff', Math.min(0.7, 0.4 * round));
  });
}
