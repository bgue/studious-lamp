// The numbered pins of the 3D view on the shared SVG overlay: pins that overlap on screen merge into a count bubble (split by colour, as on the
// plan and in the exported page: pinCluster.ts), the selected pin is never in one, and in the split screen the selected and the hovered pin
// get a ring (pulse for the selected). A click on a bubble frames its members, or lists them when they share a point on screen.
// Only the SVG pins (below ~200 issues, pinDisplay.ts); the points layer above is left alone.

import type { Overlay } from '../ui/overlay';
import { bubbleRadius, groupPins, pieSvg } from './pinCluster';

export interface Pin3d {
  guid: string;
  n: number;
  /** Viewer frame. */
  pos: readonly [number, number, number];
  colour: string;
  title: string;
}

export interface PinOverlayHost {
  overlay(): Overlay | null;
  /** The pins the SVG layer would draw now (filter, rules and colours applied). */
  pins(): Pin3d[];
  selected(): string | null;
  /** The pin to mark because the pointer is on it in the other pane. */
  hover(): string | null;
  /** Take these pins out of the markers (they are in a bubble); null for none. */
  hide(guids: ReadonlySet<string> | null): void;
  /** A bubble: frame the pins (viewer frame positions). */
  frame(pins: Pin3d[]): void;
  /** A pin of a list. */
  pick(guid: string): void;
  stage: HTMLElement;
  /** An issue round (walkSim.ts): the inspector, the trail behind it and the pins to tick, viewer frame; null when no round runs. */
  walk?(): { walker: { pos: readonly [number, number, number]; ahead: readonly [number, number, number] } | null; trail: Array<{ pos: readonly [number, number, number]; a: number }>; ticks: ReadonlySet<string> } | null;
}

/** Pixels from a pin's point up to the centre of its marker (layoutPin: radius 11 + 9). */
const HEAD = 20;
const RADIUS = 28;

const CSS = `@keyframes xo3-pulse{0%,100%{stroke-opacity:1;stroke-width:3}50%{stroke-opacity:.3;stroke-width:7}}
.xo3-ring-sel{animation:xo3-pulse 1.3s ease-in-out infinite}
@media (prefers-reduced-motion:reduce){.xo3-ring-sel{animation:none}}
#xo3-list{position:absolute;z-index:14;display:none;max-width:260px;max-height:50%;overflow:auto;padding:6px;border-radius:8px;background:rgba(20,24,32,.96);color:#dfe6ee;border:1px solid #3a4558;font:12px/1.3 system-ui,sans-serif}
#xo3-list h3{margin:2px 6px 6px;font-size:11px;font-weight:600;color:#8d99a8}
#xo3-list button{display:flex;gap:8px;align-items:center;width:100%;text-align:left;font:inherit;color:inherit;background:none;border:0;border-radius:6px;padding:6px;min-height:30px;cursor:pointer}
#xo3-list button:hover{background:#2c384c}
#xo3-list i{flex:none;width:11px;height:11px;border-radius:50%;border:1px solid #000}`;

export class PinOverlay3d {
  enabled = true;
  /** Rings for the selected and hovered pin (the split screen). */
  marks = false;
  private layer: SVGGElement | null = null;
  private off: (() => void) | null = null;
  private key = '';
  private list: HTMLElement | null = null;
  /** The groups drawn now, by number, for scripts and tests. */
  groups: Array<{ ns: number[]; same: boolean; x: number; y: number }> = [];

  constructor(private readonly h: PinOverlayHost) {}

  attach(): void {
    if (this.off) return;
    const ov = this.h.overlay();
    if (!ov) return;
    if (!document.getElementById('xo3-style')) {
      const s = document.createElement('style');
      s.id = 'xo3-style';
      s.textContent = CSS;
      document.head.appendChild(s);
    }
    this.layer = ov.layer('pin-groups');
    this.off = ov.onUpdate((o) => this.draw(o));
    this.layer.addEventListener('click', (e) => this.onClick(e as MouseEvent));
    this.layer.addEventListener('pointerdown', (e) => e.stopPropagation());
  }

  /** Redraw on the next frame (the selection, the hover or the data changed). */
  invalidate(): void {
    this.h.overlay()?.invalidate();
  }

  private draw(ov: Overlay): void {
    const layer = this.layer;
    if (!layer) return;
    const sel = this.h.selected();
    const all = this.enabled ? this.h.pins() : [];
    const pts: Array<{ n: number; x: number; y: number; c: string; p: Pin3d }> = [];
    const at = new Map<string, { x: number; y: number }>();
    for (const p of all) {
      const s = ov.project(p.pos);
      if (!s.visible) continue;
      at.set(p.guid, { x: s.x, y: s.y - HEAD });
      pts.push({ n: p.n, x: s.x, y: s.y - HEAD, c: p.colour, p });
    }
    const selPin = all.find((p) => p.guid === sel);
    const g = this.enabled ? groupPins(pts, RADIUS, selPin?.n ?? null) : { groups: [], singles: [] };
    const hide = new Set<string>();
    const byN = new Map(pts.map((q) => [q.n, q]));
    for (const grp of g.groups) for (const n of grp.ns) { const q = byN.get(n); if (q) hide.add(q.p.guid); }
    const key = [...hide].sort().join(',');
    if (key !== this.key) {
      this.key = key;
      this.h.hide(hide.size ? hide : null);
      this.invalidate();
    }
    this.groups = g.groups.map((x) => ({ ns: x.ns, same: x.same, x: x.x, y: x.y }));
    let out = '';
    for (const grp of g.groups) {
      const r = bubbleRadius(grp.ns.length);
      const cols = grp.ns.map((n) => byN.get(n)?.c ?? '#9aa3af');
      out += `<g data-role="group" data-ns="${grp.ns.join(',')}" data-same="${grp.same ? 1 : 0}" transform="translate(${grp.x.toFixed(1)} ${grp.y.toFixed(1)})" style="pointer-events:all;cursor:pointer"><circle r="${r + 2}" fill="#0b0f14" fill-opacity=".55"/>${pieSvg(cols, r)}<circle r="${r}" fill="none" stroke="#0b0f14" stroke-width="1.6"/><text dy=".35em" text-anchor="middle" font-family="system-ui,sans-serif" font-size="12" font-weight="700" fill="#10151c" stroke="#fff" stroke-width="3" paint-order="stroke">${grp.ns.length}</text></g>`;
    }
    if (this.marks) {
      const ring = (guid: string | null, cls: string, col: string, dash = ''): string => {
        const a = guid ? at.get(guid) : undefined;
        if (!a) return '';
        return `<circle class="${cls}" cx="${a.x.toFixed(1)}" cy="${a.y.toFixed(1)}" r="19" fill="none" stroke="${col}" stroke-width="3"${dash ? ` stroke-dasharray="${dash}"` : ''} pointer-events="none"/>`;
      };
      const hov = this.h.hover();
      if (hov && hov !== sel) out += ring(hov, 'xo3-ring-hover', '#f0a500', '4 3');
      // the selected pin may be an edge marker or off screen: no ring then
      let sring = ring(sel, 'xo3-ring-sel', '#e5322d');
      if (!sring && sel && selPin) {
        const s = ov.project(selPin.pos);
        if (s.visible) sring = `<circle class="xo3-ring-sel" cx="${s.x.toFixed(1)}" cy="${(s.y - HEAD).toFixed(1)}" r="19" fill="none" stroke="#e5322d" stroke-width="3" pointer-events="none"/>`;
      }
      out += sring;
    }
    const wk = this.h.walk?.() ?? null;
    if (wk) {
      // ticks on the pins whose status the round has closed
      for (const g of wk.ticks) {
        const a = at.get(g);
        if (!a || hide.has(g)) continue;
        out += `<g transform="translate(${(a.x + 13).toFixed(1)} ${(a.y - 13).toFixed(1)})" pointer-events="none"><circle r="8" fill="#1f7a45" stroke="#fff" stroke-width="1.6"/><path d="M-3.6 0.2L-1 2.8L3.8 -2.6" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></g>`;
      }
      let prev: { x: number; y: number } | null = null;
      for (let i = 0; i < wk.trail.length; i++) {
        const s = ov.project(wk.trail[i]!.pos);
        if (!s.visible) { prev = null; continue; }
        if (prev && wk.trail[i]!.a > 0.03) out += `<line x1="${prev.x.toFixed(1)}" y1="${prev.y.toFixed(1)}" x2="${s.x.toFixed(1)}" y2="${s.y.toFixed(1)}" stroke="#d9480f" stroke-width="3" stroke-linecap="round" stroke-opacity="${wk.trail[i]!.a.toFixed(2)}" pointer-events="none"/>`;
        prev = { x: s.x, y: s.y };
      }
      if (wk.walker) {
        const a = ov.project(wk.walker.pos);
        const b = ov.project(wk.walker.ahead);
        if (a.visible) {
          const ang = b.visible ? (Math.atan2(b.x - a.x, -(b.y - a.y)) * 180) / Math.PI : 0;
          out += `<g transform="translate(${a.x.toFixed(1)} ${a.y.toFixed(1)})" data-walker3d pointer-events="none"><g transform="rotate(${ang.toFixed(1)})"><path d="M0 -17L6.5 -7L-6.5 -7z" fill="#d9480f" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></g><circle r="8" fill="#d9480f" stroke="#fff" stroke-width="2.4"/><circle r="3" fill="#fff"/></g>`;
        }
      }
    }
    if (layer.dataset['sig'] !== out) {
      layer.dataset['sig'] = out;
      layer.innerHTML = out;
    }
  }

  private onClick(e: MouseEvent): void {
    const el = (e.target as Element).closest('[data-role=group]') as SVGElement | null;
    if (!el) return;
    e.stopPropagation();
    const ns = (el.getAttribute('data-ns') ?? '').split(',').map(Number);
    const all = this.h.pins().filter((p) => ns.includes(p.n));
    if (el.getAttribute('data-same') === '1') this.showList(all, e);
    else this.h.frame(all);
  }

  private showList(pins: Pin3d[], e: MouseEvent): void {
    if (!this.list) {
      this.list = document.createElement('div');
      this.list.id = 'xo3-list';
      this.h.stage.appendChild(this.list);
      document.addEventListener('pointerdown', (ev) => { if (this.list && !this.list.contains(ev.target as Node)) this.list.style.display = 'none'; }, true);
    }
    const box = this.h.stage.getBoundingClientRect();
    const l = this.list;
    l.textContent = '';
    const h = document.createElement('h3');
    h.textContent = `${pins.length} issues at this point`;
    l.appendChild(h);
    for (const p of pins) {
      const b = document.createElement('button');
      b.type = 'button';
      b.setAttribute('data-n', String(p.n));
      const i = document.createElement('i');
      i.style.background = p.colour;
      b.append(i, document.createTextNode(`#${p.n} ${p.title}`));
      b.addEventListener('click', () => { l.style.display = 'none'; this.h.pick(p.guid); });
      l.appendChild(b);
    }
    l.style.display = 'block';
    l.style.left = `${Math.max(4, Math.min(box.width - 270, e.clientX - box.left + 10))}px`;
    l.style.top = `${Math.max(4, Math.min(box.height - 200, e.clientY - box.top - 10))}px`;
  }

  dispose(): void {
    this.off?.();
    this.off = null;
    this.h.hide(null);
    if (this.layer) this.layer.innerHTML = '';
    this.key = '';
  }
}
