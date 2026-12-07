// The colour words of the zones: the same table as the `tint` colours of the language (parser.ts COLOUR_NAMES; a test pins them equal).
export const ZONE_COLOURS: Readonly<Record<string, string>> = {
  red: '#e53935', orange: '#fb8c00', yellow: '#fdd835', green: '#43a047', teal: '#00897b', cyan: '#00acc1', blue: '#1e88e5', indigo: '#3949ab',
  purple: '#8e24aa', magenta: '#d81b60', pink: '#f48fb1', brown: '#6d4c41', grey: '#9e9e9e', gray: '#9e9e9e', white: '#ffffff', black: '#212121',
};

/** `#rrggbb` of a colour word or hex text; null when it is neither. */
export function zoneColour(text: string): string | null {
  const t = text.trim().toLowerCase();
  if (/^#[0-9a-f]{6}$/.test(t)) return t;
  return ZONE_COLOURS[t] ?? null;
}
