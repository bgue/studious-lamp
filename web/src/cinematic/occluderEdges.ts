// Glow mode depth cues: thin lines on the occluders (silhouette and crease edges) and a dashed or dim glow outline where it
// passes behind an occluder (plugins/cinematic.ts applyGlow, renderer.setOccluders, shaders.ts EDGE_FRAG).

export const OCC_EDGE_LEVELS = ['off', 'faint', 'strong'] as const;
export type OccEdgeLevel = (typeof OCC_EDGE_LEVELS)[number];
export const DEFAULT_OCC_EDGES: OccEdgeLevel = 'off';

export const HIDDEN_OUTLINE_MODES = ['dashed', 'dim', 'off'] as const;
export type HiddenOutlineMode = (typeof HIDDEN_OUTLINE_MODES)[number];
export const DEFAULT_HIDDEN_OUTLINE: HiddenOutlineMode = 'off';

export function isOccEdgeLevel(v: unknown): v is OccEdgeLevel {
  return typeof v === 'string' && (OCC_EDGE_LEVELS as readonly string[]).includes(v);
}

export function isHiddenOutlineMode(v: unknown): v is HiddenOutlineMode {
  return typeof v === 'string' && (HIDDEN_OUTLINE_MODES as readonly string[]).includes(v);
}

/** Line opacity next to the focus, per level (0 = no lines). */
export const OCC_EDGE_PEAK: Readonly<Record<OccEdgeLevel, number>> = { off: 0, faint: 0.65, strong: 1.0 };
/** Cool neutral (desaturated blue-grey), linear-ish sRGB 0..1: reads on a light and on a dark background. */
export const OCC_EDGE_COLOUR: readonly [number, number, number] = [0.38, 0.48, 0.62];
/** Falloff: full strength up to FALL_NEAR focus-buffer radii from the focus, FALL_FLOOR of it from FALL_FAR on. */
export const FALL_NEAR = 0.15;
export const FALL_FAR = 1.6;
export const FALL_FLOOR = 0.06;

function smoothstep(a: number, b: number, x: number): number {
  const t = Math.min(Math.max((x - a) / (b - a), 0), 1);
  return t * t * (3 - 2 * t);
}

/**
 * Opacity of an occluder edge. `dist` is the distance of the line point from the focus bounding sphere (m, 0 inside it),
 * `buffer` the focus buffer radius (m) that normalises it. Mirrors occEdgeAlpha in shaders.ts.
 */
export function occEdgeAlpha(dist: number, buffer: number, level: OccEdgeLevel): number {
  const peak = OCC_EDGE_PEAK[level];
  if (peak <= 0) return 0;
  const t = Math.max(dist, 0) / Math.max(buffer, 1e-6);
  const fall = FALL_FLOOR + (1 - FALL_FLOOR) * (1 - smoothstep(FALL_NEAR, FALL_FAR, t));
  return peak * fall;
}

/** Length of one dash period in drawing-buffer pixels for a pixel ratio (the pattern is the same size on screen at every ratio). */
export const DASH_PERIOD_CSS_PX = 9;
export const DASH_ON_FRACTION = 0.55;
/** Hidden outline strength: dim mode keeps this share of the strength; dashed gaps keep GAP_SHARE. */
export const HIDDEN_DIM_SHARE = 0.3;
export const HIDDEN_GAP_SHARE = 0.0;
