// Overhead view: the SVG and the HTML written from `OverheadData`. Pure strings, no DOM. Tested in tests/issues-overhead.test.ts.
//
//   buildOverheadSvg  a standalone SVG: title block (model, region, filter, date, counts per type), the plan, the legend, a scale bar,
//                     the north arrow and the footprint note. Styles are embedded; nothing is loaded from outside.
//   buildOverheadHtml one file: that SVG plus a sortable table of the pins' issues. Hovering a row marks its pin, clicking a pin scrolls to
//                     its row. A few lines of inline script, no external script, style or font.
//   mapContent        the plan alone in plan coordinates, for the viewer's own view (which pans and zooms by changing the viewBox).
//
// The plan group is flipped (`scale(1 -1)`) so that plan coordinates (y north) can be written as they are; everything with text or a fixed
// pixel size (pins, labels) sits at the flipped position inside a group that is scaled by the metres per pixel, so it keeps its size.

import { sunTags } from './overheadSun';
import { escXml } from '../util/escape';
import { THEME_CSS } from './overheadTheme';
import type { OverheadData, OverheadPin } from './overheadModel';
import { lookNote, paintOf, themeOf } from './overheadLook';
import type { Look, Theme } from './overheadLook';
import { contentSecurityPolicy } from './overheadGps';
import type { HtmlOptions } from './overheadGps';
import { buildLiveHtml } from './overheadGpsPage';
import { SHOTS_CSS, SHOTS_SCRIPT, hasShots, shotCaptionScript, shotsJson, shotsMarkup } from './overheadShotsPage';
import { DEFAULT_LAYOUT } from './overheadDetail';
import { layoutWanted, pageLayout, planPaneHtml } from './overheadPanel';
import { progressPart } from './overheadProgress';
import { updatesPart } from './overheadUpdates';
import { issueAttrs, payloadMetadata, payloadScript, readerScript } from './overheadPayload';
import { captionHeight, captionWidth, layoutCaptions } from './issueCaption';
import { markAttr, metaText, pinRing, ringKinds, ringLabel, sinceCell, sincePart } from './overheadSincePage';
import type { Mark } from './overheadSince';
import { OPP_OPACITY, ROUTE_DARK, ROUTE_LIGHT, dispatchCss, dispatchMeta, distanceColumn, pinRadius, roleClass, routeLines, walkColumns, workText } from './overheadDispatchPage';

/** XML text: the five characters, and the control characters XML 1.0 cannot hold are dropped. */
export const xml = escXml;

const f2 = (n: number): string => {
  const r = Math.round(n * 100) / 100;
  return Object.is(r, -0) ? '0' : String(r);
};
const trunc = (s: string, n: number): string => (s.length > n ? `${s.slice(0, n - 1)}…` : s);
const FONT = "system-ui,-apple-system,'Segoe UI',Roboto,sans-serif";

/** Dark text on light colours, white on dark ones. */
export function inkFor(hex: string): string {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex);
  if (!m) return '#fff';
  const n = parseInt(m[1]!, 16);
  const lin = (c: number): number => { const v = c / 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  const L = 0.2126 * lin((n >> 16) & 255) + 0.7152 * lin((n >> 8) & 255) + 0.0722 * lin(n & 255);
  return L > 0.4 ? '#10151c' : '#fff';
}

/** A length of 1, 2 or 5 times a power of ten metres that is 80 to 160 pixels long at `upx` metres per pixel, with its text. */
export function niceScale(upx: number): { metres: number; px: number; text: string } {
  const target = upx * 120;
  const p = 10 ** Math.floor(Math.log10(target));
  const metres = [1, 2, 5, 10].map((k) => k * p).reduce((best, v) => (Math.abs(v - target) < Math.abs(best - target) ? v : best));
  return { metres, px: metres / upx, text: metres >= 1000 ? `${metres / 1000} km` : metres >= 1 ? `${metres} m` : `${Math.round(metres * 100)} cm` };
}

/** The north arrow, drawn in a 40 x 40 box centred on 0,0, turned to true north. */
export function northArrow(deg: number, ink = '#27303b'): string {
  return `<g transform="rotate(${f2(-deg)})"><path d="M0 -17L7 10L0 5L-7 10z" fill="${ink}"/><text y="-21" text-anchor="middle" font-family="system-ui,sans-serif" font-size="11" font-weight="700" fill="${ink}">N</text></g>`;
}

const PIN_R = 9;

/** The group of a pin, label or other thing of fixed pixel size at plan point (x, y): placed at the flipped point, scaled by `upx` or, when `dynamic`, by the CSS variable --u. */
function fixed(x: number, y: number, upx: number, dynamic: boolean, inner: string, attrs = ''): string {
  return dynamic
    ? `<g transform="translate(${f2(x)} ${f2(-y)})"${attrs}><g class="xo-u">${inner}</g></g>`
    : `<g transform="translate(${f2(x)} ${f2(-y)}) scale(${Number(upx.toPrecision(5))})"${attrs}>${inner}</g>`;
}

function pinShape(p: OverheadPin, dx: number, dy: number, th: Theme, glow: boolean, mark?: Mark, stops = ''): string {
  const s = String(p.n);
  const r = pinRadius(p, PIN_R);
  // dispatch: a task is large and solid with a heavy ring, an opportunistic issue small and light
  const fs = (s.length <= 2 ? 9.5 : s.length === 3 ? 8 : 6.5) * (p.role === 'task' ? 1.15 : p.role === 'opportunistic' ? 0.8 : 1);
  const role = p.role === 'task' ? 'Task: ' : p.role === 'opportunistic' ? 'If time: ' : '';
  const tip = `${role}${p.n}. ${p.title} (${p.type}, ${p.status})${p.role === 'opportunistic' && p.distance !== undefined ? `, ${p.distance} m from #${p.nearTask ?? '?'}` : ''}${p.walkStep !== undefined ? `, stop ${p.walkStep}` : ''}${p.beyondBudget ? ', beyond budget' : ''}${p.estimate ? `, ${workText(p.estimate)}` : ''}`;
  // the step of the walk, under the place of the pin, so that a printed plan can be followed
  const stop = stops ? `<text class="xo-stop" x="${f2(-dx)}" y="${f2(r + 11 - dy)}" font-size="9" fill="${th.dark ? ROUTE_DARK : ROUTE_LIGHT}" stroke="${th.halo}" stroke-width="3" paint-order="stroke">Stop ${stops}</text>` : '';
  const fill = p.role === 'opportunistic' ? ` fill-opacity="${OPP_OPACITY}"` : '';
  const taskRing = p.role === 'task' ? `<circle r="${r + 4}" fill="none" stroke="${p.colour}" stroke-width="2.4"/>` : '';
  return `<g transform="translate(${f2(dx)} ${f2(dy)})"><title>${xml(tip)}</title>${glow ? `<circle r="${r + 5}" fill="${p.colour}" fill-opacity=".8" filter="url(#xo-glp)" style="stroke:none"/>` : ''}<circle r="${r + 2.4}" fill="${th.halo}" fill-opacity="${th.haloOpacity}" style="stroke:none"/>${taskRing}${pinRing(mark, r + 5.5)}<circle r="${r}" fill="${p.colour}"${fill}/><text dy=".35em" font-size="${f2(fs)}" fill="${inkFor(p.colour)}"${p.role === 'opportunistic' ? ' fill-opacity=".9"' : ''}>${s}</text>${stop}</g>`;
}

/** Pins at one place fan out in pixels (a sunflower) so that none hides another. */
function pinOffsets(pins: readonly OverheadPin[]): Array<[number, number]> {
  const at = new Map<string, number>();
  return pins.map((p) => {
    const k = `${Math.round(p.x * 10)}/${Math.round(p.y * 10)}`;
    const i = at.get(k) ?? 0;
    at.set(k, i + 1);
    if (!i) return [0, 0];
    const a = i * 2.39996;
    const r = 8 + 5 * Math.sqrt(i);
    return [Math.cos(a) * r, Math.sin(a) * r];
  });
}

/** The stop label of each place: stops at one place share one ("1, 2"), on the last pin drawn there so that no pin covers it. */
function stopLabels(pins: readonly OverheadPin[]): Map<number, string> {
  const at = new Map<string, { last: number; steps: number[] }>();
  pins.forEach((p, i) => {
    const k = `${Math.round(p.x * 10)}/${Math.round(p.y * 10)}`;
    const g = at.get(k) ?? { last: i, steps: [] };
    g.last = i;
    if (p.walkStep !== undefined) g.steps.push(p.walkStep);
    at.set(k, g);
  });
  return new Map([...at.values()].filter((g) => g.steps.length).map((g) => [g.last, g.steps.sort((a, b) => a - b).join(', ')]));
}

/** `data-lv` of a pin when the plan has a plan per level: the index of the level the pin stands on. */
function levelAttr(d: OverheadData, n: number): string {
  const i = d.levels ? d.levels.findIndex((l) => l.pins.includes(n)) : -1;
  return i >= 0 ? ` data-lv="${i}"` : '';
}

/** The shapes of the plan: one <path> per group (colour and height band), in paint order. Coordinates are rounded to what the region can show. */
export function shapePaths(d: OverheadData, o: { halo?: boolean } = {}): string[] {
  const look = d.look ?? 'solid';
  const side = Math.max(d.bounds[2] - d.bounds[0], d.bounds[3] - d.bounds[1], 1e-6);
  const dec = side >= 1500 ? 0 : side >= 150 ? 1 : 2;
  const num = (v: number): string => { const t = v.toFixed(dec); return /^-0(\.0+)?$/.test(t) ? '0' : dec ? t.replace(/\.?0+$/, '') : t; };
  const draw = (g: OverheadData['shapes']['groups'][number]): string => {
    let s = '';
    for (let i = 0; i < g.polys.length;) {
      const k = g.polys[i++]!;
      for (let j = 0; j < k; j++, i += 2) s += `${j === 0 ? 'M' : ' '}${num(g.polys[i]!)} ${num(g.polys[i + 1]!)}`;
      s += 'z';
    }
    const pt = paintOf(g, look, d.seeThrough);
    const line = pt.stroke && pt.strokeOpacity > 0 ? ` stroke="${pt.stroke}"${pt.strokeOpacity < 1 ? ` stroke-opacity="${pt.strokeOpacity}"` : ''} stroke-width="${pt.strokeWidth}" stroke-linejoin="round" vector-effect="non-scaling-stroke"` : '';
    const alpha = pt.fillOpacity < 1 ? ` fill-opacity="${pt.fillOpacity}"` : '';
    const cls = `xo-f${g.band < 0 ? ' xo-f-grade' : ''}${g.anchor ? ' xo-f-a' : ''}${g.ctx ? ' xo-f-ctx' : ''}`;
    const halo = g.anchor && o.halo && look === 'glow' ? `<path class="xo-halo" fill="none" stroke="#fff" stroke-opacity=".2" stroke-width="9" stroke-linejoin="round" vector-effect="non-scaling-stroke" d="${s}"/>` : '';
    return `${halo}<path class="${cls}" fill="${pt.fill}"${alpha}${line} d="${s}"/>`;
  };
  if (d.levels && d.levels.length > 1) {
    // a plan per level: the first one with most issues shows until an issue on another level is selected (the rule is in the page's own style, no script)
    const f = d.levelFirst ?? 0;
    const css = d.levels.map((_, i) => (i === f ? '' : `:root:has(.xo-pin.sel[data-lv="${i}"]) .xo-lv[data-lv="${i}"]{display:inline}`)).join('')
      + `:root:has(.xo-pin.sel[data-lv]:not([data-lv="${f}"])) .xo-lv[data-lv="${f}"]{display:none}`;
    return [`<style>${css}</style>`, ...d.levels.map((l, i) => `<g class="xo-lv" data-lv="${i}" data-level="${xml(l.level)}"${i !== f ? ' display="none"' : ''}>${l.shapes.groups.map(draw).join('')}</g>`)];
  }
  const gs = d.shapes.groups;
  // the elements of the issues are painted last in the looks that stress them; in a glow they sit in a group with the blur
  if (look === 'solid' || look === 'cutaway') return gs.map(draw);
  const plain = gs.filter((g) => !g.anchor).map(draw);
  const anch = gs.filter((g) => g.anchor).map(draw);
  if (look === 'glow' && anch.length && !o.halo) return [...plain, `<g class="xo-glowg" filter="url(#xo-gls)">${anch.join('')}</g>`];
  return [...plain, ...anch];
}

/** The captions of a static plan: laid out in pixels (no overlaps, the lowest ranks hidden when it is crowded), a text beside each pin that found room. */
function staticCaptions(d: OverheadData, upx: number, off: Array<[number, number]>): string {
  const withCap = d.pins.map((p, i) => ({ p, i })).filter((e) => e.p.caption);
  if (!withCap.length) return '';
  const bw = d.bounds[2] - d.bounds[0];
  const bh = d.bounds[3] - d.bounds[1];
  const px = (e: { p: OverheadPin; i: number }): { x: number; y: number } => ({ x: (e.p.x - d.bounds[0]) / upx + off[e.i]![0], y: (d.bounds[3] - e.p.y) / upx + off[e.i]![1] });
  const items = withCap.map((e) => { const c = px(e); return { id: e.i, x: c.x, y: c.y, w: captionWidth(e.p.caption!.length), h: captionHeight(), priority: e.p.capRank ?? 0 }; });
  const all = d.pins.map((p, i) => px({ p, i }));
  const res = layoutCaptions(items, { pinR: PIN_R + 2, width: bw / upx, height: bh / upx, obstacles: all });
  const out = res.placed.map((pl) => {
    const e = items.find((x) => x.id === pl.id)!;
    const p = d.pins[pl.id]!;
    return fixed(p.x, p.y, upx, false, `<text class="xo-cap" x="${f2(pl.x - e.x + 4)}" y="${f2(pl.y - e.y + e.h - 6)}">${xml(p.caption!)}</text>`, ` data-cap="${p.n}"`);
  });
  return out.length ? `<g class="xo-caps">${out.join('')}</g>` : '';
}

/** The plan alone, in plan coordinates (inside a viewBox of x0, -y1, w, h). `upx`: metres per pixel; `dynamic`: size pins by --u instead. */
export function mapContent(d: OverheadData, upx: number, dynamic: boolean): string {
  const out: string[] = [];
  const flip: string[] = [];
  const look: Look = d.look ?? 'solid';
  const th = themeOf(look);
  // the blur of the glow look: in pixels for the pins, in metres (plan units) for the shapes, which only a fixed scale can say
  if (look === 'glow') {
    const blur = (id: string, sd: number): string => `<filter id="${id}" x="-60%" y="-60%" width="220%" height="220%" color-interpolation-filters="sRGB"><feGaussianBlur in="SourceGraphic" stdDeviation="${sd}" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>`;
    out.push(`<defs>${blur('xo-glp', 4)}${!dynamic && upx > 0 ? blur('xo-gls', Number((upx * 3.5).toPrecision(3))) : ''}</defs>`);
  }
  flip.push(...shapePaths(d, { halo: dynamic || !(upx > 0) }));
  if (d.grid.length) {
    let s = '';
    for (const a of d.grid) s += `M${f2(a.a[0])} ${f2(a.a[1])}L${f2(a.b[0])} ${f2(a.b[1])}`;
    flip.push(`<path class="xo-grid" fill="none" stroke="${th.grid}" stroke-width="0.8" stroke-dasharray="7 3 1.5 3" vector-effect="non-scaling-stroke" d="${s}"/>`);
  }
  for (const k of ['unit', 'cell'] as const) {
    const list = d.outlines.filter((o) => o.kind === k);
    if (!list.length) continue;
    let s = '';
    for (const o of list) s += `M${f2(o.rect[0])} ${f2(o.rect[1])}h${f2(o.rect[2] - o.rect[0])}v${f2(o.rect[3] - o.rect[1])}h${f2(o.rect[0] - o.rect[2])}z`;
    flip.push(`<path class="xo-out xo-out-${k}" fill="none" stroke="${k === 'unit' ? th.unit : th.cell}" stroke-width="1.1" stroke-dasharray="${k === 'unit' ? '7 3' : '3 3'}" vector-effect="non-scaling-stroke" d="${s}"/>`);
  }
  flip.push(routeLines(d, th.dark, th.halo));
  out.push(`<g class="xo-plan" transform="scale(1 -1)">${flip.join('')}</g>`);
  // labels of the grid and the partitions: fixed size
  const labels: string[] = [];
  for (const a of d.grid) labels.push(fixed(a.b[0], a.b[1], upx, dynamic, `<text class="xo-lbl xo-lbl-grid" dy="-4" text-anchor="middle">${xml(trunc(a.tag, 8))}</text>`));
  for (const o of d.outlines) if (o.label) labels.push(fixed(o.rect[0], o.rect[3], upx, dynamic, `<text class="xo-lbl xo-lbl-${o.kind}" x="3" dy="11">${xml(trunc(o.label, 26))}</text>`));
  if (labels.length) out.push(`<g class="xo-labels">${labels.join('')}</g>`);
  const off = pinOffsets(d.pins);
  const caps = !dynamic && upx > 0 ? staticCaptions(d, upx, off) : '';
  const stops = stopLabels(d.pins);
  out.push(`<g class="xo-pins">${d.pins.map((p, i) => fixed(p.x, p.y, upx, dynamic, pinShape(p, off[i]![0], off[i]![1], th, look === 'glow', d.since?.marks[p.n], stops.get(i)), ` class="xo-pin${roleClass(p)}" id="xo-p${p.n}" data-n="${p.n}"${markAttr(d.since?.marks[p.n])}${levelAttr(d, p.n)} data-g="${xml(p.guid)}"${issueAttrs(d, p)}${dynamic ? ` data-c="${xml(p.colour)}"${!p.level && p.levelAt ? ` data-ls="${xml(p.levelAt)}"` : ''}` : ''}${dynamic && p.caption ? ` data-cap="${xml(p.caption)}" data-cr="${p.capRank ?? 0}" data-x="${f2(p.x)}" data-y="${f2(p.y)}"` : ''}`)).join('')}</g>${caps}`);
  return out.join('');
}

/** The embedded style of the SVG, in the colours of a look. */
export function styleFor(look: Look): string {
  const t = themeOf(look);
  return `.xo-bg{fill:${t.bg}}
.xo-title{font:700 19px ${FONT};fill:${t.title}}
.xo-cap{font:600 11px ${FONT};fill:${t.title};paint-order:stroke;stroke:${t.bg};stroke-width:3px;stroke-linejoin:round;pointer-events:none}
.xo-meta{font:13px ${FONT};fill:${t.meta}}
.xo-key{font:600 11px ${FONT};fill:${t.key};text-transform:uppercase;letter-spacing:.04em}
.xo-small{font:11px ${FONT};fill:${t.small}}
.xo-leg{font:12px ${FONT};fill:${t.leg}}
.xo-frame{fill:${t.frame};stroke:${t.frameStroke};stroke-width:1}
.xo-pin{cursor:pointer}
.xo-pin circle{stroke:${t.pinStroke};stroke-width:1.3}
.xo-pin text{font-family:${FONT};font-weight:700;text-anchor:middle;pointer-events:none}
.xo-pin.hl circle,.xo-pin.sel circle{stroke:#e5322d;stroke-width:3.2}
.xo-lbl{font:600 10px ${FONT};paint-order:stroke;stroke:${t.lblStroke};stroke-width:3px;stroke-linejoin:round}
.xo-lbl-grid{fill:${t.gridLbl}}.xo-lbl-unit{fill:${t.unitLbl}}.xo-lbl-cell{fill:${t.cellLbl}}
.xo-scale{font:11px ${FONT};fill:${t.scale}}${t.dark ? '\n.xo-f{mix-blend-mode:screen}' : ''}`;
}

const STYLE = styleFor('solid');

export { STYLE as OVERHEAD_STYLE };

/** The title block and the legend: text lines and swatches, in a box `w` wide. Returns the markup and its height. */
function header(d: OverheadData, w: number, th: Theme): { svg: string; h: number } {
  const s: string[] = [];
  let y = 30;
  s.push(`<text class="xo-title" x="0" y="${y}">${xml(trunc(d.title ?? `${d.modelName} · issues overhead view`, 90))}</text>`);
  const date = d.date.toISOString().slice(0, 10);
  const meta = (k: string, v: string): void => {
    y += 20;
    s.push(`<text x="0" y="${y}"><tspan class="xo-key">${xml(k)}</tspan><tspan class="xo-meta" dx="8">${xml(trunc(v, 150))}</tspan></text>`);
  };
  meta('Region', d.regionLabel);
  meta('Filter', d.filtered ? d.filterText : 'Not applied: every issue in the region');
  if (d.subsetText) meta('Subset', d.subsetText);
  for (const [k, v] of dispatchMeta(d)) meta(k, v);
  meta('Date', date);
  if (d.since) { y += 20; s.push(`<text class="xo-meta" x="0" y="${y}">${xml(metaText(d))}</text>`); }
  const counts = `${d.pins.length} issue${d.pins.length === 1 ? '' : 's'} on the plan${d.noPin ? `, ${d.noPin} without a pin not shown` : ''}`;
  meta('Count', counts);
  const note = lookNote(d.look ?? 'solid', d.cutZ ?? null);
  if (note) meta('Look', note);
  // counts per type, wrapped
  let line = '';
  const lines: string[] = [];
  for (const [t, n] of d.byType) {
    const part = `${t} ${n}`;
    if ((line + part).length > 120 && line) { lines.push(line); line = ''; }
    line += `${line ? '   ·   ' : ''}${part}`;
  }
  if (line) lines.push(line);
  lines.slice(0, 3).forEach((l, i) => {
    y += i === 0 ? 20 : 17;
    s.push(`<text x="0" y="${y}">${i === 0 ? '<tspan class="xo-key">By type</tspan>' : ''}<tspan class="xo-meta" dx="${i === 0 ? 8 : 0}"${i === 0 ? '' : ' x="64"'}>${xml(l)}</tspan></text>`);
  });
  // legend
  y += 44;
  s.push(`<text class="xo-key" x="0" y="${y - 26}">Pins by ${xml(d.legendBy)}</text>`);
  let lx = 0;
  for (const e of d.legend) {
    const label = `${trunc(e.label, 28)} ${e.count}`;
    const ew = 22 + label.length * 6.6 + 14;
    if (lx + ew > w && lx > 0) { lx = 0; y += 20; }
    s.push(`<g transform="translate(${f2(lx)} ${f2(y)})"><circle cx="7" cy="-4" r="6" fill="${e.colour}" stroke="${th.pinStroke}" stroke-width="1"/><text class="xo-leg" x="19">${xml(label)}</text></g>`);
    lx += ew;
  }
  if (d.dispatch) {
    for (const [r, label, big] of [[8, `Task ${d.dispatch.tasks}`, true], [5, `If time ${d.dispatch.opportunistic}`, false]] as const) {
      const ew = 22 + label.length * 6.6 + 14;
      if (lx + ew > w && lx > 0) { lx = 0; y += 20; }
      s.push(`<g transform="translate(${f2(lx)} ${f2(y)})"><circle cx="7" cy="-4" r="${r}" fill="#8893a0"${big ? '' : ` fill-opacity="${OPP_OPACITY}"`} stroke="${th.pinStroke}" stroke-width="${big ? 2.4 : 1}"/><text class="xo-leg" x="19">${xml(label)}</text></g>`);
      lx += ew;
    }
  }
  for (const m of ringKinds(d)) {
    const label = ringLabel(m);
    const ew = 22 + label.length * 6.6 + 14;
    if (lx + ew > w && lx > 0) { lx = 0; y += 20; }
    s.push(`<g transform="translate(${f2(lx)} ${f2(y)})"><circle cx="7" cy="-4" r="5" fill="none" stroke="#ff9f0a" stroke-width="2"${m === 'changed' ? ' stroke-dasharray="3 2"' : ''}/><text class="xo-leg" x="19">${xml(label)}</text></g>`);
    lx += ew;
  }
  if (!d.legend.length) s.push(`<text class="xo-small" x="0" y="${y}">No pins</text>`);
  return { svg: s.join(''), h: y + 10 };
}

/** Wrap a text at about `n` characters. */
function wrap(text: string, n: number): string[] {
  const words = text.split(/\s+/);
  const lines: string[] = [];
  let cur = '';
  for (const w of words) {
    if ((cur + ' ' + w).trim().length > n && cur) { lines.push(cur); cur = w; } else cur = `${cur} ${w}`.trim();
  }
  if (cur) lines.push(cur);
  return lines;
}

export interface SvgOptions {
  /** For a page: no XML declaration and no xmlns. */
  inline?: boolean;
  /** Width in pixels of the drawing. */
  width?: number;
}

export function buildOverheadSvg(d: OverheadData, o: SvgOptions = {}): string {
  const W = o.width ?? 1200;
  const M = 24;
  const inner = W - 2 * M;
  const th = themeOf(d.look ?? 'solid');
  const hd = header(d, inner, th);
  const bw = Math.max(1e-6, d.bounds[2] - d.bounds[0]);
  const bh = Math.max(1e-6, d.bounds[3] - d.bounds[1]);
  const mapW = inner;
  const mapH = Math.round(Math.max(220, Math.min(1100, (mapW * bh) / bw)));
  const upx = Math.max(bw / mapW, bh / mapH);
  const mapY = M + hd.h + 14;
  const sb = niceScale(upx);
  const noteLines = wrap(d.footNote, Math.floor(inner / 6.3));
  const footY = mapY + mapH + 22;
  const H = footY + 18 * noteLines.length + 20 + (d.droppedProps.length ? 18 : 0);
  const vb = `${f2(d.bounds[0])} ${f2(-d.bounds[3])} ${f2(bw)} ${f2(bh)}`;
  const frame = `<rect class="xo-frame" x="0" y="0" width="${mapW}" height="${mapH}"/>`;
  const scale = `<g transform="translate(14 ${mapH - 26})"><rect class="xo-bg" x="-6" y="-14" width="${f2(sb.px + 56)}" height="38" opacity=".85"/><path d="M0 4v6h${f2(sb.px)}v-6M${f2(sb.px / 2)} 7v3" fill="none" stroke="${th.scale}" stroke-width="1.4"/><text class="xo-scale" x="0" y="-2">0</text><text class="xo-scale" x="${f2(sb.px + 6)}" y="10">${xml(sb.text)}</text></g>`;
  const north = `<g transform="translate(${mapW - 34} 46)"><circle r="23" fill="${th.northBg}" opacity=".85"/>${northArrow(d.northDeg, th.north)}</g>`;
  const note = noteLines.map((l, i) => `<text class="xo-small" x="${M}" y="${footY + 18 * i}">${xml(l)}</text>`).join('');
  const dropped = d.droppedProps.length ? `<text class="xo-small" x="${M}" y="${footY + 18 * noteLines.length}">Properties left out (private or not on any issue): ${xml(d.droppedProps.join(', '))}</text>` : '';
  const head = o.inline ? '' : '<?xml version="1.0" encoding="UTF-8"?>\n';
  const ns = o.inline ? '' : ' xmlns="http://www.w3.org/2000/svg"';
  return `${head}<svg${ns} viewBox="0 0 ${W} ${f2(H)}" width="${W}" height="${f2(H)}" role="img" aria-label="${xml(`Overhead view of ${d.pins.length} issues, ${d.regionLabel}`)}"${o.inline ? ' style="max-width:100%;height:auto"' : ''}>`
    + `<title>${xml(d.title ?? `${d.modelName}: issues, ${d.regionLabel}`)}</title>${o.inline ? '' : payloadMetadata(d, { panel: false, gps: false })}<style>${styleFor(d.look ?? 'solid')}</style>`
    + `<rect class="xo-bg" width="${W}" height="${f2(H)}"/>`
    + `<g transform="translate(${M} ${M})">${hd.svg}</g>`
    + `<g transform="translate(${M} ${mapY})">${frame}`
    + `<svg x="0" y="0" width="${mapW}" height="${mapH}" viewBox="${vb}" preserveAspectRatio="xMidYMid meet" overflow="hidden">${mapContent(d, upx, false)}</svg>`
    + `${scale}${north}</g>${note}${dropped}</svg>\n`;
}

/**
 * The plan alone as an inline SVG of exactly `w` x `h` pixels (no title block, no legend, no note): the left half of the split picture the
 * command line renders (overheadRender.ts). The plan is fitted to the box, with the scale bar and the north arrow; the pins keep their size.
 */
export function buildPlanPaneSvg(d: OverheadData, w: number, h: number): string {
  const th = themeOf(d.look ?? 'solid');
  const bw = Math.max(1e-6, d.bounds[2] - d.bounds[0]);
  const bh = Math.max(1e-6, d.bounds[3] - d.bounds[1]);
  const upx = Math.max(bw / w, bh / h);
  const sb = niceScale(upx);
  const vb = `${f2(d.bounds[0])} ${f2(-d.bounds[3])} ${f2(bw)} ${f2(bh)}`;
  const scale = `<g transform="translate(14 ${h - 26})"><rect class="xo-bg" x="-6" y="-14" width="${f2(sb.px + 56)}" height="38" opacity=".85"/><path d="M0 4v6h${f2(sb.px)}v-6M${f2(sb.px / 2)} 7v3" fill="none" stroke="${th.scale}" stroke-width="1.4"/><text class="xo-scale" x="0" y="-2">0</text><text class="xo-scale" x="${f2(sb.px + 6)}" y="10">${xml(sb.text)}</text></g>`;
  const north = `<g transform="translate(${w - 34} 46)"><circle r="23" fill="${th.northBg}" opacity=".85"/>${northArrow(d.northDeg, th.north)}</g>`;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="${xml(`Overhead view of ${d.pins.length} issues, ${d.regionLabel}`)}"><style>${styleFor(d.look ?? 'solid')}</style>`
    + `<rect class="xo-frame" x="0" y="0" width="${w}" height="${h}"/>`
    + `<svg x="0" y="0" width="${w}" height="${h}" viewBox="${vb}" preserveAspectRatio="xMidYMid meet" overflow="hidden">${mapContent(d, upx, false)}</svg>`
    + `${scale}${north}</svg>`;
}

// ---------------------------------------------------------------- HTML

export const HTML_CSS = `${THEME_CSS}
body{margin:0;background:var(--bg);color:var(--tx);font:14px/1.45 ${FONT}}
main{max-width:1280px;margin:0 auto;padding:16px}
.plan{background:var(--sf);border:1px solid var(--bd);border-radius:6px;padding:8px;overflow:auto}
h2{font-size:16px;margin:22px 0 8px}
.tw{overflow:auto;background:var(--sf);border:1px solid var(--bd);border-radius:6px}
table{border-collapse:collapse;width:100%;min-width:640px}
th,td{padding:6px 10px;border-bottom:1px solid var(--bd);text-align:left;vertical-align:top}
th{position:sticky;top:0;background:var(--s2);font-size:12px;text-transform:uppercase;letter-spacing:.03em;color:var(--mu);white-space:nowrap}
th button{all:inherit;cursor:pointer;padding:0}
th button:focus-visible{outline:2px solid var(--ac)}
th[aria-sort=ascending] button::after{content:" \\25B2"}
th[aria-sort=descending] button::after{content:" \\25BC"}
td.n{font-variant-numeric:tabular-nums;white-space:nowrap}
td.xo-lvc::before{content:attr(data-lvt);display:inline-block;font-size:11px;font-weight:600;line-height:1.5;color:var(--mu);border:1px solid var(--bd);border-radius:4px;padding:0 4px;margin-right:6px;vertical-align:1px;white-space:nowrap}
td.n i{display:inline-block;width:11px;height:11px;border-radius:50%;border:1px solid #10151c;margin-right:6px;vertical-align:-1px}
tbody tr{cursor:pointer}
tbody tr:hover,tbody tr.hl{background:var(--rh)}
tbody tr.flash{animation:xo-flash 1.6s}
@keyframes xo-flash{0%,60%{background:var(--rh)}100%{background:transparent}}
p.note{color:var(--mu);font-size:12px;margin:10px 0}
@media (max-width:700px){main{padding:8px}th,td{padding:6px}}
@media print{body{background:var(--sf)}.plan,.tw{border:0}tbody tr{cursor:auto}}`;

export const TABLE_SCRIPT = `(function(){
var tb=document.querySelector('#xo-table tbody');if(!tb)return;
function $(id){return document.getElementById(id)}
function on(el,c,v){if(el)el.classList[v?'add':'remove'](c)}
tb.addEventListener('mouseover',function(e){var r=e.target.closest('tr');if(r)on($('xo-p'+r.getAttribute('data-n')),'hl',1)});
tb.addEventListener('mouseout',function(e){var r=e.target.closest('tr');if(r)on($('xo-p'+r.getAttribute('data-n')),'hl',0)});
tb.addEventListener('click',function(e){if(window.XO_GPS)return;var r=e.target.closest('tr');if(!r)return;var p=$('xo-p'+r.getAttribute('data-n'));var s=p&&p.classList.contains('sel');
Array.prototype.forEach.call(document.querySelectorAll('.xo-pin.sel'),function(x){x.classList.remove('sel')});on(p,'sel',!s);if(p&&!s&&p.scrollIntoView)p.scrollIntoView({block:'nearest',inline:'nearest'})});
Array.prototype.forEach.call(document.querySelectorAll('.xo-pin'),function(p){
p.addEventListener('mouseover',function(){on($('xo-r'+p.getAttribute('data-n')),'hl',1)});
p.addEventListener('mouseout',function(){on($('xo-r'+p.getAttribute('data-n')),'hl',0)});
p.addEventListener('click',function(){if(window.XO_GPS)return;var r=$('xo-r'+p.getAttribute('data-n'));if(!r)return;if(!$('xo-pp'))r.scrollIntoView({block:'center',behavior:'smooth'});r.classList.remove('flash');void r.offsetWidth;r.classList.add('flash')})});
var ths=document.querySelectorAll('#xo-table th');
Array.prototype.forEach.call(ths,function(th,i){th.querySelector('button').addEventListener('click',function(){
var dir=th.getAttribute('aria-sort')==='ascending'?-1:1;Array.prototype.forEach.call(ths,function(x){x.removeAttribute('aria-sort')});
th.setAttribute('aria-sort',dir===1?'ascending':'descending');
var num=th.getAttribute('data-num')==='1';var rows=Array.prototype.slice.call(tb.rows);
rows.sort(function(a,b){var x=a.cells[i].getAttribute('data-v'),y=b.cells[i].getAttribute('data-v');
if(num){return (parseFloat(x)-parseFloat(y))*dir}return x.localeCompare(y,undefined,{numeric:true,sensitivity:'base'})*dir});
rows.forEach(function(r){tb.appendChild(r)})})});
})();`;

/** The head and the rows of the table of the issues. `live`: two more columns, the distance from you (filled by the page) and Directions. */
export function tableParts(d: OverheadData, live = false): { head: string; rows: string } {
  // issues on several levels: the title cell starts with a small tag of the level, so that a pin on another floor is told from the others
  const levels = new Set(d.pins.map((p) => p.levelAt ?? p.level ?? '').filter((l) => l));
  const dist = distanceColumn(d, live);
  const cols: Array<{ h: string; num?: boolean; cell: (p: OverheadPin) => string; chip?: (p: OverheadPin) => string; val?: (p: OverheadPin) => string }> = [
    { h: '#', num: true, cell: (p) => String(p.n) },
    { h: 'Type', cell: (p) => p.type },
    { h: 'Status', cell: (p) => p.status },
    { h: 'Priority', cell: (p) => p.priority },
    { h: 'Title', cell: (p) => p.title, chip: (p) => (levels.size > 1 ? p.levelAt ?? p.level ?? '' : '') },
    ...(dist ? [dist] : []),
    ...walkColumns(d),
    { h: 'Level / location', cell: (p) => p.place },
    ...(d.models ? [{ h: 'Model', cell: (p: OverheadPin) => p.model ?? '' }] : []),
    ...(d.since ? [{ h: 'Since', cell: (p: OverheadPin) => sinceCell(d.since!, p.n) }] : []),
    ...(d.people ? [{ h: 'Assignee', cell: (p: OverheadPin) => p.assignee }] : []),
    ...d.propNames.map((k, i) => ({ h: k, cell: (p: OverheadPin) => p.props[i] ?? '' })),
  ];
  if (live) {
    cols.push({ h: 'Distance', num: true, cell: () => '' }, { h: 'Directions', cell: () => '' });
  }
  const head = cols.map((c) => `<th scope="col"${c.num ? ' data-num="1"' : ''}><button type="button">${xml(c.h)}</button></th>`).join('');
  const cut = d.pins.find((p) => p.beyondBudget);
  const rows = d.pins.map((p) => `<tr id="xo-r${p.n}" data-n="${p.n}"${p.role ? ` class="${roleClass(p).trim()}${p === cut ? ' xo-cut' : ''}"` : ''}${issueAttrs(d, p)}${markAttr(d.since?.marks[p.n])}>${cols.map((c, i) => {
    if (live && i === cols.length - 2) return '<td class="xg-d" data-v="1000000000"></td>';
    if (live && i === cols.length - 1) return `<td class="xg-l" data-v=""><a class="xg-dir" data-n="${p.n}" target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&amp;destination=${p.lat ?? 0},${p.lon ?? 0}&amp;travelmode=walking">Directions</a></td>`;
    const v = c.cell(p);
    const chip = c.chip?.(p);
    // the level tag is drawn by CSS from an attribute, so the text of the cell (what the panel and the sort read) stays the title
    return `<td${i === 0 ? ' class="n"' : chip ? ' class="xo-lvc"' : ''}${chip ? ` data-lvt="${xml(trunc(chip, 14))}"` : ''} data-v="${xml(c.val ? c.val(p) : v)}">${i === 0 ? `<i style="background:${p.colour}"></i>` : ''}${xml(v)}</td>`;
  }).join('')}</tr>`).join('\n');
  return { head, rows };
}

/** One file: the SVG and a sortable table of the issues on it; with `gps`, the live map page of overheadGpsPage.ts. */
/** The page styles that follow the look: the dark looks put the plan on a dark card. */
export function lookPageCss(look: Look): string {
  const t = themeOf(look);
  return t.dark ? `.plan{background:${t.bg};border-color:${t.frameStroke}}` : '';
}

export function buildOverheadHtml(d: OverheadData, o: HtmlOptions = {}): string {
  if (o.gps) return buildLiveHtml(d, o.shots, o.layout, o.nearby, o.nearPin, { ...(o.compass !== undefined ? { compass: o.compass } : {}), ...(o.headingUp ? { headingUp: true } : {}), ...(o.nearbyMode !== undefined ? { nearbyMode: o.nearbyMode } : {}), ...(o.marks === false ? { marks: false } : {}), ...(o.model3d ? { model3d: o.model3d } : {}) });
  const { head, rows } = tableParts(d);
  const title = d.title ?? `${d.modelName}: issues, ${d.regionLabel}`;
  const shots = hasShots(o.shots) ? o.shots : null;
  const layout = o.layout ?? DEFAULT_LAYOUT;
  const plan = layoutWanted(d, layout, !!shots) ? planPaneHtml(d) : `<div class="plan">${buildOverheadSvg(d, { inline: true })}</div>`;
  const lay = pageLayout(d, layout, plan, shots ? shotsMarkup(shots, d) : null);
  return `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="${contentSecurityPolicy()}"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${xml(title)}</title>
<style>${HTML_CSS}${lookPageCss(d.look ?? 'solid') ? `\n${lookPageCss(d.look ?? 'solid')}` : ''}${dispatchCss(d)}${shots ? `\n${SHOTS_CSS}` : ''}${lay ? `\n${lay.css}` : ''}${progressPart(d.progress, 'css')}${updatesPart(d.updates, 'css')}${sincePart(d, 'css')}</style></head><body><main>
${lay ? `${lay.bar}\n${lay.body}` : plan}
${updatesPart(d.updates, 'block')}${progressPart(d.progress, 'block')}${sincePart(d, 'controls')}<h2>${d.pins.length} issue${d.pins.length === 1 ? '' : 's'}</h2>
<div class="tw"><table id="xo-table"><thead><tr>${head}</tr></thead><tbody>
${rows}
</tbody></table></div>${sincePart(d, 'gone')}
<p class="note">Hover a row to mark its pin; ${lay?.hasPanel ? 'click a pin or a row to select the issue and see its properties' : 'click a pin to jump to its row'}; click a heading to sort.${shots ? ' The 3D picture shows the same pin numbers.' : ''} ${xml(d.footNote)} Made by X-ray on ${d.date.toISOString().slice(0, 10)}.</p>
</main>${payloadScript(d, { panel: !!lay?.hasPanel, gps: false, shots })}${readerScript(!!lay || !!shots)}${shots ? `<script type="application/json" id="xo-shots">${shotsJson(shots)}</script>` : ''}${lay?.data ?? ''}<script>${TABLE_SCRIPT}</script>${sincePart(d, 'script')}${shots ? `${shotCaptionScript(d)}<script>${SHOTS_SCRIPT}</script>` : ''}${updatesPart(d.updates, 'script')}${lay ? lay.script : ''}${progressPart(d.progress, 'script')}${sunTags()}</body></html>
`;
}
