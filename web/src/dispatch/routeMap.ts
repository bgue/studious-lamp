// The plan of the building with the walks of a plan on it, for the dispatch dialog. The building is drawn by the code of the field pages (once: it is
// the same for every plan); the walks and their stops are a second drawing with the same frame, one colour for each walk. The lines join the stops;
// they are not the way somebody will walk.

import { PALETTE } from '../issues/fieldStyle';
import { buildOverhead } from '../issues/overheadModel';
import type { OverheadSource } from '../issues/overheadModel';
import { prepareFootprints } from '../issues/overheadFootprints';
import { buildPlanPaneSvg } from '../issues/overheadSvg';
import type { Plan, Problem } from './types';

export interface Backdrop { svg: string; bounds: readonly [number, number, number, number]; width: number; height: number }

export const walkColour = (i: number): string => PALETTE[i % PALETTE.length]!;

/** The building, framed on the jobs; null when nothing can be drawn. */
export function backdropOf(src: OverheadSource, guids: ReadonlySet<string>, width: number, height: number): Backdrop | null {
  try {
    const view: OverheadSource = { ...src, issues: (f) => { const s = src.issues(f); return { ...s, topics: s.topics.filter((t) => guids.has(t.guid) && !!t.pin) }; } };
    const d = buildOverhead(view, { region: { kind: 'model' }, filter: false, grid: false, props: [], look: 'cutaway' }, prepareFootprints(src.scene.elements, src.scene.originShift ?? [0, 0, 0]));
    return d.pins.length ? { svg: buildPlanPaneSvg({ ...d, pins: [] }, width, height), bounds: [d.bounds[0], d.bounds[1], d.bounds[2], d.bounds[3]], width, height } : null;
  } catch { return null; }
}

const n = (v: number): string => String(Math.round(v * 100) / 100);

/** A stop: its issue number in a ring of the colour of the walk; the first one is filled. */
const dot = (q: { x: number; y: number }, colour: string, num: number | undefined, px: number, first: boolean): string =>
  `<circle cx="${n(q.x)}" cy="${n(-q.y)}" r="${n((first ? 10 : 8.5) * px)}" fill="${first ? colour : '#fff'}" stroke="${first ? '#10151c' : colour}" stroke-width="${n(2.4 * px)}"/>`
  + (num === undefined ? '' : `<text x="${n(q.x)}" y="${n(-q.y + 3.2 * px)}" text-anchor="middle" font-family="system-ui,sans-serif" font-weight="700" font-size="${n(9 * px)}" fill="#10151c"${first ? ` stroke="#fff" stroke-width="${n(2 * px)}" paint-order="stroke"` : ''}>${num}</text>`);

/** The walks of a plan in the frame of the backdrop. `only`: the others are faint. */
export function walksSvg(p: Problem, plan: Plan, b: Backdrop, only: string | null = null): string {
  const bw = Math.max(1e-6, b.bounds[2] - b.bounds[0]), bh = Math.max(1e-6, b.bounds[3] - b.bounds[1]);
  const px = Math.max(bw / b.width, bh / b.height);
  const places = new Map(p.locations.map((l) => [l.id, l]));
  const at = new Map(p.jobs.map((j) => [j.id, places.get(j.location)]));
  const slots = new Map(p.slots.map((s, i) => [s.id, { s, i }]));
  const numbers = new Map(p.jobs.map((j) => [j.id, j.number]));
  const lines = plan.routes.map((r) => {
    const slot = slots.get(r.slot);
    if (!slot) return '';
    // the start is on the line only when the walk comes back to it: otherwise nobody chose it
    const ends = slot.s.end ? places.get(slot.s.start) : undefined;
    const pts = [ends, ...r.stops.map((s) => at.get(s.job)), ends].filter((x) => x !== undefined);
    const c = walkColour(slot.i), o = only && only !== r.slot ? 0.12 : 0.9;
    const stops = r.stops.map((s, k) => { const q = at.get(s.job); return q ? dot(q, c, numbers.get(s.job), px, k === 0) : ''; });
    return `<g data-walk="${slot.i}" opacity="${o}"><polyline points="${pts.map((q) => `${n(q.x)},${n(-q.y)}`).join(' ')}" fill="none" stroke="${c}" stroke-width="${n(3 * px)}" stroke-linejoin="round" stroke-linecap="round"${slot.i >= PALETTE.length ? ` stroke-dasharray="${n(8 * px)} ${n(5 * px)}"` : ''}/>${stops.reverse().join('')}</g>`;
  });
  const done = new Set(plan.routes.flatMap((r) => r.stops.map((s) => s.job)));
  const left = p.jobs.filter((j) => !done.has(j.id)).map((j) => { const q = at.get(j.id); return q ? dot(q, '#8a929c', j.number, px, false) : ''; });
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${b.width}" height="${b.height}" viewBox="${n(b.bounds[0])} ${n(-b.bounds[3])} ${n(bw)} ${n(bh)}" preserveAspectRatio="xMidYMid meet"><g data-left="" opacity="${only ? 0.12 : 0.75}">${left.join('')}</g>${lines.join('')}</svg>`;
}
