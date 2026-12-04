// Overhead view, the viewer part: a panel over the 3D stage that shows the plan of the issues' pins (overheadModel.ts draws it, overheadSvg.ts
// writes the files). Pan with a drag, zoom with the wheel or a pinch; "Select area" turns a drag into a rectangle (Shift-drag does too).
// The region (whole model, a level, a partition cell, the section box), the filter checkbox and the layers are in the bar; the two export
// buttons write the SVG and the HTML of exactly what the view says. DOM only; no three.js. Docs: docs-features/issues.md.

import { downloadData } from '../tools/download';
import { cellChoices, levelBands, parseRegion } from './overheadRegion';
import { buildOverhead, overheadFileName } from './overheadModel';
import type { OverheadData, OverheadOptions, OverheadSource } from './overheadModel';
import type { Rect } from './overheadFootprints';
import { buildOverheadHtml, buildOverheadSvg, mapContent, niceScale, northArrow, xml } from './overheadSvg';
import { BASEMAPS, basemapProvider } from './overheadGps';
import type { BasemapId } from './overheadGps';

export interface OverheadHost {
  /** The element the panel covers (the 3D stage). */
  stage: HTMLElement;
  /** The data of the open model and issues, or null without a model. */
  source(): OverheadSource | null;
  /** Compute the partitions (first use); resolves when they are there. */
  ensurePartitions(): Promise<void>;
  /** Property columns the HTML table can show (non-private), `Set.Prop`. */
  propColumns(): string[];
  /** Call back after the issues, the filter or the colouring changed. Returns the unsubscribe. */
  onChange(cb: () => void): () => void;
  say(text: string): void;
}

export interface OverheadViewState {
  region: string;
  filter: boolean;
  grid: boolean;
  units: boolean;
  cells: boolean;
  props: string[];
  rect: Rect | null;
  /** HTML export: the live map page with "You are here", distance and directions (needs a location). */
  gps: boolean;
  /** HTML export: map tiles under the plan (needs a location). */
  basemap: BasemapId;
}

export interface OverheadView {
  open(o?: Partial<OverheadViewState>): void;
  close(): void;
  readonly isOpen: boolean;
  readonly state: OverheadViewState;
  /** The data the view shows now (before the dragged rectangle), or null when closed. */
  data(): OverheadData | null;
  /** The data an export would use now (with the rectangle). */
  exportData(): OverheadData | null;
  /** Set the dragged rectangle in plan coordinates (null clears it). */
  setRect(r: Rect | null): void;
  /** Build an export of the current state and, with `download`, save it. */
  exportFile(format: 'svg' | 'html', download?: boolean): { name: string; text: string; data: OverheadData } | null;
  /** The pin of an issue in client pixels, or null. */
  pinAt(n: number): { x: number; y: number } | null;
}

const CSS = `
.xo-view{position:absolute;inset:0 0 22px 0;z-index:30;display:flex;flex-direction:column;background:#141a23;color:#dfe6ee;font:13px/1.35 system-ui,-apple-system,'Segoe UI',sans-serif}
.xo-view[hidden]{display:none}
.xo-bar{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;padding:8px 10px;border-bottom:1px solid #2d3748;background:#1a202b}
.xo-bar h2{font-size:14px;margin:0 6px 0 0;font-weight:600}
.xo-bar label{display:inline-flex;gap:5px;align-items:center;white-space:nowrap}
.xo-bar select,.xo-bar button{font:inherit;color:inherit;background:#232c3b;border:1px solid #3a4558;border-radius:5px;padding:5px 9px;min-height:30px}
.xo-bar select{max-width:min(260px,60vw)}
.xo-bar button{cursor:pointer}
.xo-bar button:hover:not(:disabled){background:#2c384c}
.xo-bar button[aria-pressed=true]{background:#1f4f8f;border-color:#3a7bd5}
.xo-bar button.xo-pri{background:#245fa8;border-color:#3a7bd5}
.xo-bar .xo-sp{flex:1}
.xo-bar details{position:relative}
.xo-bar details summary{cursor:pointer;list-style:none;padding:5px 9px;border:1px solid #3a4558;border-radius:5px;background:#232c3b;min-height:30px;box-sizing:border-box;display:inline-flex;align-items:center}
.xo-bar details[open] .xo-cols,.xo-bar details[open] .xo-gpsbox{display:flex}
.xo-gpsbox{display:none;position:absolute;z-index:3;top:34px;left:0;flex-direction:column;gap:6px;padding:10px 12px;background:#1a202b;border:1px solid #3a4558;border-radius:6px;width:min(380px,86vw);font-size:12px}
.xo-gpsbox .xo-warn{color:#f0c36d}.xo-gpsbox .xo-fine{color:#aab5c3}
.xo-cols{display:none;position:absolute;z-index:3;top:34px;left:0;flex-direction:column;gap:4px;padding:8px 10px;background:#1a202b;border:1px solid #3a4558;border-radius:6px;max-height:260px;overflow:auto;min-width:200px}
.xo-status{padding:4px 10px;font-size:12px;color:#aab5c3;border-bottom:1px solid #2d3748;min-height:20px}
.xo-map{position:relative;flex:1;min-height:0;background:#fff;touch-action:none;overflow:hidden;cursor:grab}
.xo-map.area{cursor:crosshair}
.xo-map svg.xo-svg{position:absolute;inset:0;width:100%;height:100%;display:block;user-select:none}
.xo-map .xo-u{transform:scale(var(--u,1))}
.xo-map .xo-pin{cursor:pointer}
.xo-map .xo-pin circle{stroke:#10151c;stroke-width:1.3}
.xo-map .xo-pin text{font-family:system-ui,sans-serif;font-weight:700;text-anchor:middle;pointer-events:none}
.xo-map .xo-pin.sel circle{stroke:#e5322d;stroke-width:3.2}
.xo-map.has-rect .xo-pin:not(.in){opacity:.3}
.xo-map .xo-lbl{font:600 10px system-ui,sans-serif;paint-order:stroke;stroke:#fff;stroke-width:3px;stroke-linejoin:round}
.xo-map .xo-lbl-grid{fill:#3d6ea8}.xo-map .xo-lbl-unit{fill:#8f5710}.xo-map .xo-lbl-cell{fill:#2c6b4d}
.xo-ov{position:absolute;pointer-events:none;color:#27303b;font:11px system-ui,sans-serif}
.xo-ov.sb{left:12px;bottom:10px;background:rgba(255,255,255,.85);padding:4px 8px 3px;border-radius:4px}
.xo-ov.nr{right:12px;top:10px;background:rgba(255,255,255,.85);border-radius:50%;width:46px;height:46px}
.xo-legend{position:absolute;left:10px;top:10px;display:flex;flex-direction:column;gap:2px;max-width:min(240px,55%);padding:6px 8px;border-radius:6px;background:rgba(255,255,255,.92);border:1px solid #c9ced6;color:#1c2430;font-size:12px}
.xo-legend b{font-size:10px;text-transform:uppercase;letter-spacing:.04em;color:#667283}
.xo-legend span{display:flex;gap:6px;align-items:center}
.xo-legend i{width:11px;height:11px;border-radius:50%;border:1px solid #10151c;flex:none}
.xo-empty{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:#667283;pointer-events:none;text-align:center;padding:20px}
@media (max-width:700px){.xo-view{font-size:12px}.xo-bar{padding:6px;gap:5px}.xo-bar h2{display:none}.xo-bar select,.xo-bar button,.xo-bar details summary{min-height:36px}.xo-legend{font-size:11px;max-width:46%}.xo-bar .xo-sp{display:none}}
`;

const DEFAULT_STATE: OverheadViewState = { region: 'model', filter: true, grid: true, units: false, cells: false, props: [], rect: null, gps: false, basemap: 'none' };

const el = <K extends keyof HTMLElementTagNameMap>(tag: K, cls?: string, attrs: Record<string, string> = {}, text?: string): HTMLElementTagNameMap[K] => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
};

export function createOverheadView(host: OverheadHost): OverheadView {
  if (!document.getElementById('xo-style')) {
    const s = document.createElement('style');
    s.id = 'xo-style';
    s.textContent = CSS;
    document.head.appendChild(s);
  }
  const st: OverheadViewState = { ...DEFAULT_STATE, props: [] };
  let root: HTMLElement | null = null;
  let unsub: (() => void) | null = null;
  let data: OverheadData | null = null;
  let sel: OverheadData | null = null;
  let areaMode = false;
  // the viewport: centre in svg coordinates (y down) and metres per pixel
  const vp = { cx: 0, cy: 0, s: 1 };
  let fitted = false;
  let ui: {
    region: HTMLSelectElement; filter: HTMLInputElement; grid: HTMLInputElement; units: HTMLInputElement; cells: HTMLInputElement; area: HTMLButtonElement; clear: HTMLButtonElement;
    cols: HTMLElement; status: HTMLElement; map: HTMLElement; svg: SVGSVGElement; world: SVGGElement; rectEl: SVGRectElement; legend: HTMLElement; sb: HTMLElement; nr: HTMLElement; empty: HTMLElement;
    svgBtn: HTMLButtonElement; htmlBtn: HTMLButtonElement;
    gpsBox: HTMLElement; gps: HTMLInputElement; basemap: HTMLSelectElement; geoNote: HTMLElement;
  } | null = null;

  const optionsOf = (rect: Rect | null): OverheadOptions => ({ region: parseRegion(st.region), rect, filter: st.filter, grid: st.grid, units: st.units, cells: st.cells, props: st.props });

  function px(): { w: number; h: number } {
    const r = ui!.map.getBoundingClientRect();
    return { w: Math.max(1, r.width), h: Math.max(1, r.height) };
  }
  function applyView(): void {
    if (!ui) return;
    const { w, h } = px();
    ui.svg.setAttribute('viewBox', `${vp.cx - (vp.s * w) / 2} ${vp.cy - (vp.s * h) / 2} ${vp.s * w} ${vp.s * h}`);
    ui.svg.style.setProperty('--u', String(vp.s));
    const sb = niceScale(vp.s);
    ui.sb.innerHTML = `<svg width="${Math.ceil(sb.px) + 56}" height="22" style="display:block"><path d="M1 8v7h${sb.px.toFixed(1)}v-7M${(sb.px / 2).toFixed(1)} 11v4" fill="none" stroke="#27303b" stroke-width="1.4"/><text x="1" y="7" font-size="10" fill="#27303b">0</text><text x="${(sb.px + 4).toFixed(1)}" y="14" font-size="10" fill="#27303b">${xml(sb.text)}</text></svg>`;
  }
  function fit(): void {
    if (!ui || !data) return;
    const { w, h } = px();
    const bw = data.bounds[2] - data.bounds[0];
    const bh = data.bounds[3] - data.bounds[1];
    vp.s = Math.max(bw / w, bh / h) * 1.02;
    vp.cx = (data.bounds[0] + data.bounds[2]) / 2;
    vp.cy = -(data.bounds[1] + data.bounds[3]) / 2;
    fitted = true;
    applyView();
  }
  const toPlan = (clientX: number, clientY: number): { x: number; y: number } => {
    const r = ui!.map.getBoundingClientRect();
    return { x: vp.cx + (clientX - r.left - r.width / 2) * vp.s, y: -(vp.cy + (clientY - r.top - r.height / 2) * vp.s) };
  };

  function say(): void {
    if (!ui) return;
    const d = sel ?? data;
    if (!d) { ui.status.textContent = 'No model loaded.'; return; }
    const shown = `${d.pins.length} issue${d.pins.length === 1 ? '' : 's'}`;
    const noPin = d.noPin ? `, ${d.noPin} without a pin` : '';
    ui.status.textContent = `${d.regionLabel}${st.rect ? ' (area)' : ''}: ${shown}${noPin}. ${d.footStats.drawn.toLocaleString('en-US')} shapes from ${d.footStats.input.toLocaleString('en-US')} elements.${st.filter ? '' : ' Filter not applied.'}`;
  }

  function renderRegionOptions(src: OverheadSource | null): void {
    const sel = ui!.region;
    sel.textContent = '';
    const add = (parent: Element, value: string, text: string): void => { const o = el('option', undefined, { value }, text); parent.appendChild(o); };
    add(sel, 'model', 'Whole model');
    const bands = src ? levelBands(src.scene) : [];
    if (bands.length) {
      const g = el('optgroup', undefined, { label: 'Levels' });
      for (const b of bands) add(g, `level:${b.name}`, b.name);
      sel.appendChild(g);
    }
    for (const s of src?.partition?.schemes ?? []) {
      if (s.role === 'facet' || s.kind === 'storey') continue;
      const cells = cellChoices(src!.partition, s.id).slice(0, 200);
      if (!cells.length) continue;
      const g = el('optgroup', undefined, { label: `${s.label}: ${s.id}` });
      for (const c of cells) add(g, `cell:${s.id}/${c.key}`, c.name);
      sel.appendChild(g);
    }
    add(sel, 'box', 'Section box');
    if (!Array.from(sel.options).some((o) => o.value === st.region)) st.region = 'model';
    sel.value = st.region;
  }

  function render(refit: boolean): void {
    if (!ui) return;
    const src = host.source();
    ui.empty.hidden = true;
    data = null;
    sel = null;
    if (!src) {
      ui.world.innerHTML = '';
      ui.empty.hidden = false;
      ui.empty.textContent = 'Open a model to see its issues from above.';
      say();
      return;
    }
    renderRegionOptions(src);
    try {
      data = buildOverhead(src, optionsOf(null));
      sel = st.rect ? buildOverhead(src, optionsOf(st.rect)) : null;
    } catch (e) {
      data = null;
      ui.world.innerHTML = '';
      ui.empty.hidden = false;
      ui.empty.textContent = e instanceof Error ? e.message.replace(/^region: /, '') : String(e);
      if (st.region === 'box') { st.region = 'model'; }
      ui.status.textContent = ui.empty.textContent;
      return;
    }
    ui.world.innerHTML = mapContent(data, 0, true);
    ui.map.classList.toggle('has-rect', !!st.rect);
    if (st.rect && sel) {
      const inSel = new Set(sel.pins.map((p) => p.n));
      for (const p of Array.from(ui.world.querySelectorAll<SVGGElement>('.xo-pin'))) p.classList.toggle('in', inSel.has(Number(p.dataset['n'])));
    }
    updateRectEl();
    // legend of the pins on the plan
    ui.legend.textContent = '';
    ui.legend.hidden = !data.legend.length;
    if (data.legend.length) {
      ui.legend.appendChild(el('b', undefined, undefined, `Pins by ${data.legendBy}`));
      for (const e of data.legend) {
        const row = el('span');
        const i = el('i');
        i.style.background = e.colour;
        row.append(i, document.createTextNode(`${e.label} ${e.count}`));
        ui.legend.appendChild(row);
      }
    }
    // table columns
    renderCols();
    refreshGps();
    ui.nr.innerHTML = `<svg width="46" height="46" viewBox="-23 -28 46 46">${northArrow(data.northDeg)}</svg>`;
    ui.svgBtn.disabled = ui.htmlBtn.disabled = false;
    if (refit || !fitted) fit();
    else applyView();
    say();
  }

  function renderCols(): void {
    const cols = host.propColumns();
    ui!.cols.textContent = '';
    if (!cols.length) { ui!.cols.appendChild(el('span', undefined, undefined, 'No properties on the issues.')); return; }
    ui!.cols.appendChild(el('span', undefined, undefined, 'Properties in the HTML table (private ones are never written)'));
    for (const c of cols) {
      const l = el('label');
      const cb = el('input', undefined, { type: 'checkbox', 'data-prop': c }) as HTMLInputElement;
      cb.checked = st.props.includes(c);
      cb.addEventListener('change', () => { st.props = cb.checked ? [...st.props, c] : st.props.filter((x) => x !== c); });
      l.append(cb, document.createTextNode(c));
      ui!.cols.appendChild(l);
    }
  }

  function updateRectEl(): void {
    if (!ui) return;
    const r = st.rect;
    if (!r) { ui.rectEl.setAttribute('width', '0'); ui.rectEl.setAttribute('height', '0'); ui.clear.disabled = true; return; }
    ui.rectEl.setAttribute('x', String(r[0]));
    ui.rectEl.setAttribute('y', String(-r[3]));
    ui.rectEl.setAttribute('width', String(r[2] - r[0]));
    ui.rectEl.setAttribute('height', String(r[3] - r[1]));
    ui.clear.disabled = false;
  }

  function setRect(r: Rect | null): void {
    st.rect = r ? [Math.min(r[0], r[2]), Math.min(r[1], r[3]), Math.max(r[0], r[2]), Math.max(r[1], r[3])] : null;
    render(false);
  }

  /** The GPS and basemap options: usable only when the model has a location; otherwise disabled with the reason and where to set one. */
  function refreshGps(): void {
    if (!ui) return;
    const src = host.source();
    const g = src?.georef ?? null;
    ui.gps.disabled = ui.basemap.disabled = !g;
    ui.gps.checked = !!g && st.gps;
    ui.basemap.value = g ? st.basemap : 'none';
    const prov = basemapProvider(st.basemap);
    ui.geoNote.textContent = '';
    if (!g) {
      ui.geoNote.appendChild(el('div', 'xo-warn', undefined, 'Not available: this model has no location on Earth (no IfcMapConversion in a UTM system, no IfcSite latitude and longitude). Set one in Settings > Map > Align manually..., then reopen this list.'));
    } else {
      ui.geoNote.appendChild(el('div', undefined, undefined, `Location: ${src?.geoStatus ?? 'set'} (${g.lat.toFixed(5)}, ${g.lon.toFixed(5)}). The file embeds this and each issue's latitude and longitude.`));
    }
    ui.geoNote.appendChild(el('div', undefined, undefined, 'The device position stays in the page: nothing sends it, no tracking, no analytics. The one calibration offset is kept in the browser for that file.'));
    ui.geoNote.appendChild(el('div', prov ? 'xo-warn' : undefined, undefined, prov
      ? `Map tiles are fetched from ${prov.host} whenever the file is opened: this tells that provider the area of the site (the tile numbers, not your position). Offline the plan shows without tiles.`
      : 'Basemap off: the file loads nothing from the web and works offline.'));
  }

  // ---- pointer: pan, pinch, zoom, rectangle, pin tap
  function wire(map: HTMLElement): void {
    const ptrs = new Map<number, { x: number; y: number }>();
    let drag: { kind: 'pan' | 'rect'; sx: number; sy: number; cx: number; cy: number; moved: boolean; start: { x: number; y: number }; target: Element | null } | null = null;
    let pinch: { d: number; s: number } | null = null;
    map.addEventListener('pointerdown', (e) => {
      try { map.setPointerCapture(e.pointerId); } catch { /* a synthetic pointer */ }
      ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (ptrs.size === 2) {
        const [a, b] = [...ptrs.values()] as [{ x: number; y: number }, { x: number; y: number }];
        pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), s: vp.s };
        drag = null;
        return;
      }
      if (ptrs.size > 2) return;
      const rect = (areaMode || e.shiftKey) && e.button === 0;
      drag = { kind: rect ? 'rect' : 'pan', sx: e.clientX, sy: e.clientY, cx: vp.cx, cy: vp.cy, moved: false, start: toPlan(e.clientX, e.clientY), target: e.target as Element };
    });
    map.addEventListener('pointermove', (e) => {
      if (!ptrs.has(e.pointerId)) return;
      ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (pinch && ptrs.size >= 2) {
        const [a, b] = [...ptrs.values()] as [{ x: number; y: number }, { x: number; y: number }];
        const d = Math.hypot(a.x - b.x, a.y - b.y);
        const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
        const before = toPlan(mid.x, mid.y);
        vp.s = Math.min(1e5, Math.max(1e-3, pinch.s * (pinch.d / Math.max(d, 1))));
        const after = toPlan(mid.x, mid.y);
        vp.cx += before.x - after.x;
        vp.cy -= before.y - after.y;
        applyView();
        return;
      }
      if (!drag) return;
      const dx = e.clientX - drag.sx;
      const dy = e.clientY - drag.sy;
      if (!drag.moved && Math.hypot(dx, dy) < 4) return;
      drag.moved = true;
      if (drag.kind === 'pan') {
        vp.cx = drag.cx - dx * vp.s;
        vp.cy = drag.cy - dy * vp.s;
        applyView();
      } else {
        const p = toPlan(e.clientX, e.clientY);
        const r: Rect = [Math.min(drag.start.x, p.x), Math.min(drag.start.y, p.y), Math.max(drag.start.x, p.x), Math.max(drag.start.y, p.y)];
        ui!.rectEl.setAttribute('x', String(r[0]));
        ui!.rectEl.setAttribute('y', String(-r[3]));
        ui!.rectEl.setAttribute('width', String(r[2] - r[0]));
        ui!.rectEl.setAttribute('height', String(r[3] - r[1]));
      }
    });
    const end = (e: PointerEvent): void => {
      ptrs.delete(e.pointerId);
      if (ptrs.size < 2) pinch = null;
      const d = drag;
      if (!d || ptrs.size) return;
      drag = null;
      if (d.kind === 'rect' && d.moved) {
        const p = toPlan(e.clientX, e.clientY);
        if (Math.abs(p.x - d.start.x) * 1 > vp.s * 6 && Math.abs(p.y - d.start.y) > vp.s * 6) setRect([d.start.x, d.start.y, p.x, p.y]);
        else updateRectEl();
      } else if (!d.moved) {
        const pin = (d.target as Element | null)?.closest?.('.xo-pin') as SVGGElement | null | undefined;
        for (const x of Array.from(ui!.world.querySelectorAll('.xo-pin.sel'))) x.classList.remove('sel');
        if (pin) {
          pin.classList.add('sel');
          const p = data?.pins.find((q) => String(q.n) === pin.dataset['n']);
          if (p) ui!.status.textContent = `#${p.n} ${p.title}: ${p.type}, ${p.status}${p.priority ? `, ${p.priority}` : ''}${p.place ? `, ${p.place}` : ''}`;
        } else if (st.rect && !areaMode) say();
      }
    };
    map.addEventListener('pointerup', end);
    map.addEventListener('pointercancel', end);
    map.addEventListener('wheel', (e) => {
      e.preventDefault();
      const before = toPlan(e.clientX, e.clientY);
      vp.s = Math.min(1e5, Math.max(1e-3, vp.s * Math.exp(e.deltaY * 0.0015)));
      const after = toPlan(e.clientX, e.clientY);
      vp.cx += before.x - after.x;
      vp.cy -= before.y - after.y;
      applyView();
    }, { passive: false });
    map.addEventListener('dblclick', () => fit());
  }

  async function onPartitionsWanted(): Promise<void> {
    host.say('Computing the partitions...');
    try { await host.ensurePartitions(); host.say('Partitions ready.'); } catch { /* the outlines stay off */ }
  }

  function build(): void {
    root = el('div', 'xo-view', { role: 'dialog', 'aria-label': 'Overhead view of the issues', 'data-overhead': '' });
    const bar = el('div', 'xo-bar');
    bar.appendChild(el('h2', undefined, undefined, 'Overhead view'));
    const region = el('select', undefined, { 'aria-label': 'Region', 'data-field': 'overhead-region', title: 'The part of the model to show' });
    region.addEventListener('change', () => {
      st.region = region.value;
      st.rect = null;
      if (st.region.startsWith('cell:')) void onPartitionsWanted().then(() => render(true)); else render(true);
    });
    const chk = (label: string, field: 'filter' | 'grid' | 'units' | 'cells', title: string): HTMLInputElement => {
      const l = el('label', undefined, { title });
      const cb = el('input', undefined, { type: 'checkbox', 'data-field': `overhead-${field}` }) as HTMLInputElement;
      cb.checked = st[field];
      cb.addEventListener('change', () => {
        st[field] = cb.checked;
        if ((field === 'units' || field === 'cells') && cb.checked) void onPartitionsWanted().then(() => render(false)); else render(false);
      });
      l.append(cb, document.createTextNode(label));
      bar.appendChild(l);
      return cb;
    };
    bar.appendChild(region);
    const filter = chk('Apply current filter', 'filter', 'On: the Issues filter, pin rules and hidden legend entries decide which pins show. Off: every issue in the region.');
    const grid = chk('Grid', 'grid', 'Grid axes of the model');
    const units = chk('Units', 'units', 'Outline and name the units of the partitions');
    const cells = chk('Cells', 'cells', 'Outline and name the cells (bays, spaces) of the partitions');
    const area = el('button', undefined, { type: 'button', 'data-act': 'overhead-area', 'aria-pressed': 'false', title: 'Drag a rectangle on the plan (or hold Shift and drag): only its issues are exported' }, 'Select area');
    area.addEventListener('click', () => { areaMode = !areaMode; area.setAttribute('aria-pressed', String(areaMode)); ui!.map.classList.toggle('area', areaMode); });
    const clear = el('button', undefined, { type: 'button', 'data-act': 'overhead-clear', title: 'Back to the whole region' }, 'Clear area');
    clear.addEventListener('click', () => setRect(null));
    const reset = el('button', undefined, { type: 'button', 'data-act': 'overhead-fit', title: 'Fit the plan (double-click does too)' }, 'Fit');
    reset.addEventListener('click', () => fit());
    const colsBox = el('details');
    colsBox.appendChild(el('summary', undefined, undefined, 'Table columns'));
    const cols = el('div', 'xo-cols', { 'data-overhead-cols': '' });
    colsBox.appendChild(cols);
    const gpsDetails = el('details');
    gpsDetails.appendChild(el('summary', undefined, undefined, 'GPS and map (HTML)'));
    const gpsBox = el('div', 'xo-gpsbox', { 'data-overhead-gps': '' });
    const geoNote = el('div', 'xo-fine', { 'data-overhead-geonote': '' });
    const gpsL = el('label', undefined, { title: 'The HTML gets You are here (the device position on the plan, with accuracy and heading), distance and bearing to an issue, Next nearest open issue, a Directions link per issue and a calibration. The position never leaves the page.' });
    const gps = el('input', undefined, { type: 'checkbox', 'data-field': 'overhead-gps' }) as HTMLInputElement;
    gps.addEventListener('change', () => { st.gps = gps.checked; });
    gpsL.append(gps, document.createTextNode('GPS: You are here, distance and directions'));
    const baseL = el('label', undefined, { title: 'Map tiles under the plan, from the same providers as the 3D map layer' });
    const basemap = el('select', undefined, { 'data-field': 'overhead-basemap', 'aria-label': 'Basemap' }) as HTMLSelectElement;
    for (const b of BASEMAPS) basemap.appendChild(el('option', undefined, { value: b.id }, b.label));
    basemap.addEventListener('change', () => { st.basemap = basemap.value as BasemapId; refreshGps(); });
    baseL.append(document.createTextNode('Basemap '), basemap);
    gpsBox.append(gpsL, baseL, geoNote);
    gpsDetails.appendChild(gpsBox);
    gpsDetails.addEventListener('toggle', () => refreshGps());
    const svgBtn = el('button', 'xo-pri', { type: 'button', 'data-act': 'overhead-svg', title: 'A standalone SVG with the title block and legend' }, 'Export SVG');
    svgBtn.addEventListener('click', () => { api.exportFile('svg', true); });
    const htmlBtn = el('button', 'xo-pri', { type: 'button', 'data-act': 'overhead-html', title: 'One HTML file: the plan and a sortable table of the issues. Works offline.' }, 'Export HTML');
    htmlBtn.addEventListener('click', () => { api.exportFile('html', true); });
    const close = el('button', undefined, { type: 'button', 'data-act': 'overhead-close', 'aria-label': 'Close the overhead view' }, 'Close');
    close.addEventListener('click', () => api.close());
    bar.append(area, clear, reset, colsBox, gpsDetails, el('span', 'xo-sp'), svgBtn, htmlBtn, close);
    const status = el('div', 'xo-status', { 'data-overhead-status': '', 'aria-live': 'polite' });
    const map = el('div', 'xo-map', { 'data-overhead-map': '' });
    const ns = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(ns, 'svg') as SVGSVGElement;
    svg.setAttribute('class', 'xo-svg');
    svg.setAttribute('preserveAspectRatio', 'none');
    const world = document.createElementNS(ns, 'g') as SVGGElement;
    const rectEl = document.createElementNS(ns, 'rect') as SVGRectElement;
    rectEl.setAttribute('fill', 'rgba(36,95,168,.12)');
    rectEl.setAttribute('stroke', '#245fa8');
    rectEl.setAttribute('stroke-width', '1.6');
    rectEl.setAttribute('stroke-dasharray', '6 4');
    rectEl.setAttribute('vector-effect', 'non-scaling-stroke');
    rectEl.setAttribute('pointer-events', 'none');
    rectEl.setAttribute('data-overhead-rect', '');
    svg.append(world, rectEl);
    const legend = el('div', 'xo-legend', { 'data-overhead-legend': '' });
    const sb = el('div', 'xo-ov sb');
    const nr = el('div', 'xo-ov nr');
    const empty = el('div', 'xo-empty');
    empty.hidden = true;
    map.append(svg, legend, sb, nr, empty);
    root.append(bar, status, map);
    host.stage.appendChild(root);
    ui = { region, filter, grid, units, cells, area, clear, cols, status, map, svg, world, rectEl, legend, sb, nr, empty, svgBtn, htmlBtn, gpsBox, gps, basemap, geoNote };
    refreshGps();
    wire(map);
    root.addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.stopPropagation(); api.close(); } });
    const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => { if (fitted) applyView(); }) : null;
    ro?.observe(map);
  }

  const api: OverheadView = {
    open(o = {}) {
      const keepRect = o.rect !== undefined;
      Object.assign(st, o);
      if (!keepRect && o.region !== undefined) st.rect = null;
      if (!root) build();
      root!.hidden = false;
      ui!.filter.checked = st.filter;
      ui!.grid.checked = st.grid;
      ui!.units.checked = st.units;
      ui!.cells.checked = st.cells;
      ui!.area.setAttribute('aria-pressed', String(areaMode));
      unsub?.();
      let t: ReturnType<typeof setTimeout> | null = null;
      unsub = host.onChange(() => { if (t) clearTimeout(t); t = setTimeout(() => { if (root && !root.hidden) render(false); }, 60); });
      fitted = false;
      const wants = (st.units || st.cells || st.region.startsWith('cell:'));
      if (wants) void onPartitionsWanted().then(() => render(true)); else render(true);
      requestAnimationFrame(() => { if (data) fit(); });
      (ui!.region as HTMLElement).focus?.();
    },
    close() {
      if (root) root.hidden = true;
      unsub?.();
      unsub = null;
    },
    get isOpen() { return !!root && !root.hidden; },
    state: st,
    data: () => (api.isOpen ? data : null),
    exportData() {
      const src = host.source();
      if (!src) return null;
      try { return buildOverhead(src, { ...optionsOf(st.rect), date: new Date() }); } catch { return null; }
    },
    setRect,
    exportFile(format, download = true) {
      const d = api.exportData();
      if (!d) { host.say('Nothing to export: no model, or the region is empty.'); return null; }
      const live = format === 'html' && !!d.geo;
      const text = format === 'html' ? buildOverheadHtml(d, live ? { gps: st.gps, basemap: st.basemap } : {}) : buildOverheadSvg(d);
      const name = overheadFileName((host.source()?.modelName ?? 'model'), d.regionSlug, format);
      if (download) downloadData(name, text, format === 'html' ? 'text/html;charset=utf-8' : 'image/svg+xml;charset=utf-8');
      host.say(`${name}: ${d.pins.length} issue${d.pins.length === 1 ? '' : 's'}, ${(text.length / 1024).toFixed(0)} KB`);
      if (ui) ui.status.textContent = `Saved ${name}: ${d.pins.length} issue${d.pins.length === 1 ? '' : 's'}, ${(text.length / 1024).toFixed(0)} KB. ${d.footNote}`;
      return { name, text, data: d };
    },
    pinAt(n) {
      const g = ui?.world.querySelector(`#xo-p${n}`);
      if (!g) return null;
      const r = g.getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    },
  };
  return api;
}
