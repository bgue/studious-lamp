// Overhead export: the "look" of the plan and of the 3D pictures, the same words as the viewer's display modes (top bar: Solid, Ghost,
// Radiograph, Glow, Cutaway). Pure: the colours of each style and the rule for the cutaway. Tested in tests/issues-overhead-look.test.ts.
//
//   solid     today's plan: every element filled, lighter the higher it is
//   ghost     pale translucent fills with thin outlines; the elements the issues are anchored to stay solid
//   xray      dark ground, outlines only, translucent strokes that build up where elements overlap; anchored elements brighter
//   glow      dark ground, everything dim; the anchored elements and the pins glow (an SVG blur filter, drawn inside the file)
//   seethrough the outer walls (or the shell) faded and grey, everything inside solid, the elements of the issues solid and highlighted (src/model/exterior.ts decides what is outside)
//   cutaway   only what starts below a cut height (the highest issue + 1.5 m, or a number you give), so roofs and decks do not hide the grade
//
// `current` is not a style: it takes the display mode the viewer is in (solid where there is no viewer, as on the command line).

import type { ShapeGroup } from './overheadShapes';

export const LOOKS = ['solid', 'ghost', 'xray', 'glow', 'cutaway', 'seethrough'] as const;
export type Look = (typeof LOOKS)[number];
export type LookChoice = Look | 'current';
export const LOOK_CHOICES: readonly LookChoice[] = ['current', ...LOOKS];

export const LOOK_LABELS: Readonly<Record<LookChoice, string>> = {
  current: 'The current view mode',
  solid: 'Solid',
  ghost: 'Ghost',
  xray: 'X-ray (radiograph)',
  glow: 'Glow',
  cutaway: 'Cutaway',
  seethrough: 'See-through',
};

/** Metres above the highest issue where the cutaway cuts. */
export const CUT_ABOVE = 1.5;

/** Metres above a level's floor where a cut at that level cuts (the height of a plan cut, as in a drawing). */
export const LEVEL_CUT = 1.5;

/**
 * The cut elevation (IFC z, metres) for an issue at `pinZ` on a level whose floor is at `levelZ` (when the level is known): `LEVEL_CUT` above
 * the floor, and never under the pin; without a level `CUT_ABOVE` above the pin. Each issue is cut by its own level, not by the highest one.
 */
export function issueCutZ(pinZ: number, levelZ?: number | null): number {
  if (levelZ === undefined || levelZ === null || !Number.isFinite(levelZ)) return pinZ + CUT_ABOVE;
  return Math.max(levelZ + LEVEL_CUT, pinZ + 0.3);
}

/** A look word as typed: `radiograph` is x-ray. Throws a sentence for anything else. */
export function parseLook(v: unknown): LookChoice {
  if (v === undefined || v === null || v === '') return 'current';
  const s = String(v).trim().toLowerCase();
  const w = s === 'radiograph' ? 'xray' : s === 'x-ray' ? 'xray' : s === 'see-through' || s === 'see through' || s === 'see_through' ? 'seethrough' : s;
  if ((LOOK_CHOICES as readonly string[]).includes(w)) return w as LookChoice;
  throw new Error(`look: ${String(v)} is not a look. Use current, solid, ghost, xray, glow, cutaway or seethrough.`);
}

/** The top-bar mode id (solid, ghost, radiograph, glow, cutaway, seethrough) as a look. */
export function lookOfMode(mode: string | null | undefined): Look {
  switch (mode) {
    case 'ghost': return 'ghost';
    case 'radiograph': return 'xray';
    case 'glow': return 'glow';
    case 'cutaway': return 'cutaway';
    case 'seethrough': return 'seethrough';
    default: return 'solid';
  }
}

/** The top-bar mode id that goes with a look. */
export function modeOfLook(look: Look): 'solid' | 'ghost' | 'radiograph' | 'glow' | 'cutaway' | 'seethrough' {
  return look === 'xray' ? 'radiograph' : look;
}

export function resolveLook(choice: LookChoice, current: Look | null | undefined): Look {
  return choice === 'current' ? current ?? 'solid' : choice;
}

export const isDark = (look: Look): boolean => look === 'xray' || look === 'glow';

/** The cut elevation (IFC z, metres) of the cutaway: `explicit`, else the highest pin + 1.5 m, else null (nothing to cut by). */
export function cutHeight(pinZ: readonly number[], explicit?: number | null): number | null {
  if (explicit !== undefined && explicit !== null && Number.isFinite(explicit)) return explicit;
  const zs = pinZ.filter((z) => Number.isFinite(z));
  return zs.length ? Math.max(...zs) + CUT_ABOVE : null;
}

/** One line for the title block, or '' for the solid look. */
export function lookNote(look: Look, cutZ: number | null): string {
  switch (look) {
    case 'ghost': return 'Ghost: translucent elements, the elements of the issues solid';
    case 'xray': return 'X-ray: outlines only, brighter where elements overlap and at the elements of the issues';
    case 'glow': return 'Glow: everything dim, the elements of the issues and the pins glow';
    case 'seethrough': return 'See-through: the outside faded and grey, the inside and the elements of the issues solid';
    case 'cutaway': return cutZ === null ? 'Cutaway: no issue to cut by, everything shown' : `Cutaway: cut just above the level of each issue (the highest at z = ${Math.round(cutZ * 100) / 100} m); roofs and upper floors off, walls dark, slabs pale`;
    default: return '';
  }
}

// ---------------------------------------------------------------- colours

const hex2 = (n: number): string => (n < 16 ? '0' : '') + Math.max(0, Math.min(255, Math.round(n))).toString(16);
const rgbOf = (hex: string): [number, number, number] => {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex);
  if (!m) return [128, 128, 128];
  const n = parseInt(m[1]!, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};
/** `hex` moved `k` (0..1) of the way to `to` (a hex colour). */
export function tone(hex: string, to: string, k: number): string {
  const a = rgbOf(hex);
  const b = rgbOf(to);
  return `#${hex2(a[0] + (b[0] - a[0]) * k)}${hex2(a[1] + (b[1] - a[1]) * k)}${hex2(a[2] + (b[2] - a[2]) * k)}`;
}

/** What the see-through look needs of the settings (the pure part of src/issues/overheadSeeThrough.ts). */
export interface SeeThroughPaint { opacity: number; desaturate: number }
export const SEE_PAINT_DEFAULT: SeeThroughPaint = { opacity: 0.2, desaturate: 0.8 };

/** `hex` with `k` (0..1) of its colour taken out, toward the cool grey the viewer's ghosts use. */
export function greyOut(hex: string, k: number): string {
  const [r, g, b] = rgbOf(hex);
  const y = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return tone(hex, `#${hex2(y * 0.96)}${hex2(y * 0.99)}${hex2(Math.min(255, y * 1.04))}`, Math.min(1, Math.max(0, k)));
}

export interface Theme {
  dark: boolean;
  bg: string;
  frame: string;
  frameStroke: string;
  title: string;
  meta: string;
  key: string;
  small: string;
  leg: string;
  scale: string;
  /** The ring round the pins and the legend dots. */
  pinStroke: string;
  /** The disc behind a pin, and its opacity. */
  halo: string;
  haloOpacity: number;
  lblStroke: string;
  gridLbl: string;
  unitLbl: string;
  cellLbl: string;
  grid: string;
  unit: string;
  cell: string;
  north: string;
  northBg: string;
}

const LIGHT: Theme = {
  dark: false, bg: '#fff', frame: '#fbfbfc', frameStroke: '#c9ced6', title: '#10151c', meta: '#2b3440', key: '#667283', small: '#667283', leg: '#1c2430', scale: '#27303b',
  pinStroke: '#10151c', halo: '#fff', haloOpacity: 0.62, lblStroke: '#fff', gridLbl: '#3d6ea8', unitLbl: '#8f5710', cellLbl: '#2c6b4d', grid: '#6f9fd6', unit: '#b8741a', cell: '#3f8c68', north: '#27303b', northBg: '#fff',
};

const DARK: Theme = {
  dark: true, bg: '#0b1118', frame: '#0e151d', frameStroke: '#2d3a4a', title: '#eef3f8', meta: '#d3dbe5', key: '#98a8ba', small: '#98a8ba', leg: '#e3e9f0', scale: '#d3dbe5',
  pinStroke: '#f4f7fb', halo: '#05080c', haloOpacity: 0.72, lblStroke: '#0b1118', gridLbl: '#8ab8ee', unitLbl: '#e8b266', cellLbl: '#82d1a8', grid: '#5f8fc6', unit: '#d89a45', cell: '#5dbb8e', north: '#e3e9f0', northBg: '#0b1118',
};

export function themeOf(look: Look): Theme {
  return isDark(look) ? DARK : LIGHT;
}

/** The paint of one group of shapes in a look (attribute values). `anchor`: the group holds the elements the issues are anchored to. */
export interface ShapePaint { fill: string; fillOpacity: number; stroke: string; strokeOpacity: number; strokeWidth: number }

export function paintOf(g: Pick<ShapeGroup, 'fill' | 'stroke' | 'alpha' | 'band'> & { anchor?: boolean; kind?: number; faded?: boolean; ctx?: boolean }, look: Look, st: Pick<SeeThroughPaint, 'opacity' | 'desaturate'> = SEE_PAINT_DEFAULT): ShapePaint {
  const anchor = g.anchor === true;
  const grade = g.band < 0;
  // context outlines (other building elements under a bare plan): thin and light in every look, never filled
  if (g.ctx === true) return { fill: 'none', fillOpacity: 1, stroke: isDark(look) ? '#9db0c4' : '#7d8794', strokeOpacity: isDark(look) ? 0.3 : 0.5, strokeWidth: 0.6 };
  switch (look) {
    case 'ghost':
      if (anchor) return { fill: g.fill, fillOpacity: 1, stroke: g.stroke || tone(g.fill, '#000000', 0.42), strokeOpacity: 1, strokeWidth: 1 };
      return { fill: g.fill, fillOpacity: grade ? 0.1 : 0.2, stroke: g.stroke || g.fill, strokeOpacity: grade ? 0 : 0.5, strokeWidth: 0.5 };
    case 'xray': {
      const c = tone(g.fill, '#ffffff', 0.35);
      if (anchor) return { fill: c, fillOpacity: 0.16, stroke: tone(g.fill, '#ffffff', 0.7), strokeOpacity: 0.95, strokeWidth: 1.3 };
      return { fill: 'none', fillOpacity: 1, stroke: c, strokeOpacity: grade ? 0.1 : 0.26, strokeWidth: 0.7 };
    }
    case 'glow': {
      const c = tone(g.fill, '#ffffff', 0.25);
      if (anchor) return { fill: tone(g.fill, '#ffffff', 0.35), fillOpacity: 0.6, stroke: '#ffffff', strokeOpacity: 0.95, strokeWidth: 1.4 };
      return { fill: c, fillOpacity: grade ? 0.03 : 0.09, stroke: c, strokeOpacity: grade ? 0.05 : 0.2, strokeWidth: 0.6 };
    }
    case 'seethrough': {
      // the outside is a grey ghost with a thin outline; the inside is as in the solid plan; the elements of the issues are solid with a dark outline
      if (anchor) return { fill: g.fill, fillOpacity: 1, stroke: g.stroke || tone(g.fill, '#000000', 0.5), strokeOpacity: 1, strokeWidth: 1.2 };
      if (g.faded === true) {
        const c = greyOut(g.fill, st.desaturate);
        return { fill: c, fillOpacity: Math.max(0.05, Math.min(1, st.opacity)) * (grade ? 0.6 : 1), stroke: tone(c, '#000000', 0.3), strokeOpacity: grade ? 0 : Math.min(1, 0.25 + st.opacity), strokeWidth: 0.5 };
      }
      return { fill: g.fill, fillOpacity: g.alpha, stroke: g.stroke, strokeOpacity: 1, strokeWidth: 0.7 };
    }
    case 'cutaway': {
      // a plan cut at the level: walls and columns dark where they are cut, slabs pale, the elements of the issues outlined in red
      const ring = anchor ? { stroke: '#d4261f', strokeOpacity: 1, strokeWidth: 1.6 } : null;
      if (g.kind === 1) return { fill: anchor ? tone(g.fill, '#10151c', 0.35) : tone(g.fill, '#10151c', 0.78), fillOpacity: 1, stroke: '#10151c', strokeOpacity: 1, strokeWidth: 0.6, ...ring };
      if (g.kind === 0) return { fill: tone(g.fill, '#ffffff', 0.82), fillOpacity: 1, stroke: '#aab3c0', strokeOpacity: 1, strokeWidth: 0.5, ...ring };
      return { fill: g.fill, fillOpacity: g.alpha, stroke: g.stroke, strokeOpacity: 1, strokeWidth: 0.7, ...ring };
    }
    default:
      return { fill: g.fill, fillOpacity: g.alpha, stroke: g.stroke, strokeOpacity: 1, strokeWidth: 0.7 };
  }
}
