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
export const OCC_EDGE_PEAK: Readonly<Record<OccEdgeLevel, number>> = { off: 0, faint: 0.8, strong: 1.0 };
/** Strong lines are drawn twice, this many pixels apart each way, so they are about 2 px wide. Faint stays 1 px. */
export const OCC_EDGE_WIDE_OFFSET = 0.6;
/**
 * Cool neutral line colours. Light tint over a mid or dark ghost fill, dark slate over a light fill; `occEdgeTone` picks.
 * Both are blue-leaning greys, so the lines never compete with the warm glow.
 */
export const OCC_EDGE_LIGHT: readonly [number, number, number] = [0.8, 0.88, 1.0];
export const OCC_EDGE_DARK: readonly [number, number, number] = [0.13, 0.19, 0.3];
/** Falloff: full strength up to FALL_NEAR scales from the focus sphere, FALL_FLOOR of it from FALL_FAR on. */
export const FALL_NEAR = 0.35;
export const FALL_FAR = 2.5;
export const FALL_FLOOR = 0.12;
/** The falloff length scale is the focus buffer radius, but never less than this many metres, so edges within a few metres stay crisp. */
export const FALL_MIN_SCALE = 3;

function smoothstep(a: number, b: number, x: number): number {
  const t = Math.min(Math.max((x - a) / (b - a), 0), 1);
  return t * t * (3 - 2 * t);
}

/**
 * Opacity of an occluder edge. `dist` is the distance of the line point from the focus bounding sphere (m, 0 inside it),
 * `buffer` the focus buffer radius (m). Mirrors the falloff in EDGE_FRAG (shaders.ts).
 */
export function occEdgeAlpha(dist: number, buffer: number, level: OccEdgeLevel): number {
  const peak = OCC_EDGE_PEAK[level];
  if (peak <= 0) return 0;
  const t = Math.max(dist, 0) / Math.max(buffer, FALL_MIN_SCALE);
  const fall = FALL_FLOOR + (1 - FALL_FLOOR) * (1 - smoothstep(FALL_NEAR, FALL_FAR, t));
  return peak * fall;
}

/**
 * 0 = light tint, 1 = dark slate: the line colour that contrasts with a ghost fill of luminance `fillLum` (0..1).
 * Mirrors EDGE_FRAG: dark fills get the light tint, light fills the dark slate.
 */
export function occEdgeTone(fillLum: number): number {
  return smoothstep(0.72, 0.92, fillLum);
}

/** Length of one dash period in drawing-buffer pixels for a pixel ratio (the pattern is the same size on screen at every ratio). */
export const DASH_PERIOD_CSS_PX = 9;
export const DASH_ON_FRACTION = 0.55;
/** Hidden outline strength: dim mode keeps this share of the glow outline; the dashed mode draws full dashes with empty gaps. */
export const HIDDEN_DIM_SHARE = 0.4;
/** The halo (bloom) of the part of the focus behind an occluder keeps this share: the dimming is itself the depth cue. */
export const HIDDEN_BLOOM_SHARE = 0.25;
