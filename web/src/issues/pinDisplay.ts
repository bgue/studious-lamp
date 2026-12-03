// Field issues: which representation draws the pins, and how. Pure. One at a time: below `LAYER_MIN` pinned issues the numbered SVG pins
// of the BCF view draw them (filled with the colour of the legend, the number kept); from `LAYER_MIN` up ONE THREE.Points layer does and
// the SVG pins are not drawn. Never both for the same issue. The open issue is always an SVG pin (highlighted, blue), whatever the
// rules say, and the points layer skips it.

/** Pins at or above this count are drawn by the points layer. */
export const LAYER_MIN = 200;

export type PinMode = 'svg' | 'points';

/** How the SVG pin of one issue is painted. `faint`: filtered out but shown dimmed. */
export interface PinPaint {
  fill: string;
  faint: boolean;
}

export interface PinPlan {
  mode: PinMode;
  /** SVG mode: the pins to draw, by guid. Points mode: empty. The selected issue is not listed: it is always drawn, highlighted. */
  svg: ReadonlyMap<string, PinPaint>;
}

/**
 * Decide the representation. `pinned` are the guids of the issues that have a pin, `colours` guid -> `#RRGGBB` of those that pass the
 * filter, the legend and the pin rules (everything else is hidden, or faint with `dim`).
 */
export function planPins(pinned: readonly string[], colours: ReadonlyMap<string, string>, o: { dim?: boolean; threshold?: number } = {}): PinPlan {
  if (pinned.length >= (o.threshold ?? LAYER_MIN)) return { mode: 'points', svg: new Map() };
  const svg = new Map<string, PinPaint>();
  for (const g of pinned) {
    const c = colours.get(g);
    if (c !== undefined) svg.set(g, { fill: c, faint: false });
    else if (o.dim) svg.set(g, { fill: '#7F7F7F', faint: true });
  }
  return { mode: 'svg', svg };
}

/** Whether the SVG pin of `guid` is drawn: it has a paint, or it is the open issue. */
export const svgDraws = (plan: PinPlan, guid: string, selected: string | null): boolean => plan.mode === 'svg' && (plan.svg.has(guid) || guid === selected);
/** Whether the points layer draws the pin of `guid` (never the open issue). */
export const layerDraws = (plan: PinPlan, colours: ReadonlyMap<string, string>, guid: string, selected: string | null): boolean => plan.mode === 'points' && guid !== selected && colours.has(guid);
