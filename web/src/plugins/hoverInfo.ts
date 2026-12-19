// Hover info: after the pointer rests on an element for a moment, a small card near the pointer shows its name, class,
// storey, material and a few properties (the optional `props` of the sidecar, see SPEC.md "Element properties").
//
// The pick itself is app.hoverId (updated every 80 ms by app.ts); this plugin only reads it in afterFrame. It adds the
// lil-gui folder "Hover info", the action `hover.toggle` (key i), the params section `hoverInfo` and feeds the
// collapsible "Properties" list in the sidebar footer (ui/propsView.ts).
// Alt freezes the card in place so its text can be selected or copied.

import type { AppPlugin, ViewerApp } from '../app';
import { bindOp } from '../ops/actionBridge';
import { copyText } from '../ui/dom';
import { fileOrder } from '../model/modelSetApp';
import { DEFAULT_PROPERTY_FILTER, HoverCard, cardRows, parsePatterns, subtitleOf } from '../ui/hoverCard';
import type { CardContent } from '../ui/hoverCard';
import { registerParamSection } from '../ui/params';
import { fullPropsOf, progressText } from '../fullprops/host';
import { sourceIndexOf } from '../sourcetree/host';
import type { SceneModel } from '../types';
import { refreshPropsViews, setPropRowsProvider } from '../ui/propsView';
import type { PropRowsProvider } from '../ui/propsView';

export interface HoverInfoSettings {
  showOnHover: boolean;
  delayMs: number;
  maxRows: number;
  showXrayState: boolean;
  highlight: boolean;
  propertyFilter: string;
  allPropsInSidebar: boolean;
}

export const hoverInfoSettings: HoverInfoSettings = {
  showOnHover: true,
  delayMs: 350,
  maxRows: 6,
  showXrayState: true,
  highlight: true,
  propertyFilter: DEFAULT_PROPERTY_FILTER,
  allPropsInSidebar: false,
};

let toggleHover: ((on?: boolean) => boolean) | null = null;
/**
 * `hover.toggle`: show or hide the element card that appears when the pointer rests on an element (`on` absent: the other way round).
 * Returns whether it shows now, or null before the plugin is installed. The card toasts the new state itself.
 */
export function toggleHoverInfo(on?: boolean): boolean | null {
  return toggleHover ? toggleHover(on) : null;
}

type HighlightRenderer = { setHoverHighlight?: (id: number | null, color?: number | string) => void };

/** The set of a property key: `Pset_WallCommon.IsExternal` -> `Pset_WallCommon`. */
const setOfKey = (k: string): string => (k.indexOf('.') < 0 ? k : k.slice(0, k.indexOf('.')));

/**
 * Sidebar rows for an element. With the full property index (src/fullprops) every property of the file, grouped by set, with the kept
 * ones (attributes, review marks) that the file does not hold; until it is ready the record's rows, every one or the ones the filter keeps.
 */
/** The rows of the source tree node an element links to (`source.path`, `source.kind`, ...): the same names the query columns have. */
function sourceRows(m: SceneModel, id: number): Array<[string, string | number]> {
  const idx = sourceIndexOf(m);
  const ref = idx ? idx.nodeOfElement(id) : -1;
  if (!idx || ref < 0) return [];
  const out: Array<[string, string | number]> = [['source.path', idx.path(ref)], ['source.kind', idx.kind(ref)], ['source.key', idx.key(ref) ?? ''], ['source.id', idx.id(ref)]];
  const t = idx.tree(ref);
  const p = t.props[idx.nodeOf(ref)];
  if (p) for (const k of Object.keys(p)) out.push([`source.${k}`, p[k]!]);
  return out.filter(([, v]) => v !== '');
}

function sidebarRows(app: ViewerApp, globalId: string): ReturnType<PropRowsProvider> {
  const rows = sidebarRows1(app, globalId);
  const m = app.controller.model;
  const id = m.byGlobalId.get(globalId);
  const src = id === undefined ? [] : sourceRows(m, id);
  if (src.length === 0) return rows;
  if (!rows) return { rows: src, total: src.length, grouped: true };
  return { ...rows, rows: [...rows.rows, ...src], total: rows.total + src.length };
}

function sidebarRows1(app: ViewerApp, globalId: string): ReturnType<PropRowsProvider> {
  const m = app.controller.model;
  const id = m.byGlobalId.get(globalId);
  const props = id === undefined ? undefined : m.elements[id]?.props;
  const st = fullPropsOf(m);
  const note = st.status === 'building' ? progressText(m) : '';
  if (id !== undefined && st.status === 'ready' && st.index?.covers(id)) {
    const merged = new Map<string, string | number | boolean>();
    const types = new Set<string>();
    for (const e of st.index.entries(id)) {
      merged.set(e.key, e.value);
      if (e.source === 'type') types.add(e.key);
    }
    if (props) for (const [k, v] of Object.entries(props)) if (!merged.has(k)) merged.set(k, v);
    const rows = [...merged.entries()].sort((a, b) => {
      const sa = setOfKey(a[0]);
      const sb = setOfKey(b[0]);
      if (sa !== sb) return sa === 'Attr' ? -1 : sb === 'Attr' ? 1 : sa.localeCompare(sb);
      return a[0].localeCompare(b[0]);
    });
    return rows.length === 0 ? null : { rows, total: rows.length, grouped: true, fromType: types };
  }
  if (!props || Object.keys(props).length === 0) return note ? { rows: [], total: 0, note } : null;
  const total = Object.keys(props).length;
  const rows = hoverInfoSettings.allPropsInSidebar ? Object.entries(props) : cardRows(props, parsePatterns(hoverInfoSettings.propertyFilter), Infinity);
  return { rows, total, ...(note ? { note } : {}) };
}

function contentFor(app: ViewerApp, id: number): CardContent | null {
  const m = app.controller.model;
  const e = m.elements[id];
  const info = app.controller.describe(id);
  if (!e || !info) return null;
  const storey = e.storey === null ? undefined : m.storeys.find((s) => s.id === e.storey)?.name;
  return {
    title: e.name && e.name.trim() !== '' ? e.name : e.ifcClass,
    subtitle: subtitleOf(e.ifcClass, storey, e.material),
    rows: cardRows(e.props, parsePatterns(hoverInfoSettings.propertyFilter), Math.max(0, Math.floor(hoverInfoSettings.maxRows))),
    footer: footerFor(app, id),
  };
}

/** The source file, when the model is a federation of several files (a single file is the model itself). */
function fileOf(app: ViewerApp, id: number): string {
  const f = app.controller.model.elements[id]?.file;
  return f && fileOrder(app).length > 1 ? `file: ${f}` : '';
}

function footerFor(app: ViewerApp, id: number): string {
  const file = fileOf(app, id);
  if (!hoverInfoSettings.showXrayState || !app.settings.xray) return file;
  const info = app.controller.describe(id);
  if (!info) return file;
  const x = `x-ray: ${info.bucket === 'none' ? 'not classified' : info.bucket} · alpha ${info.alpha.toFixed(2)}`;
  return file ? `${file} · ${x}` : x;
}

export const hoverInfoPlugin: AppPlugin = (() => {
  let card: HoverCard | null = null;
  let appRef: ViewerApp | null = null;
  let folder: { controllersRecursive(): Array<{ updateDisplay(): unknown }> } | null = null;

  // pointer state
  let px = 0;
  let py = 0;
  let inside = false;
  let buttonDown = false;
  let suppressed = false; // key press, wheel or click hid the card: stay hidden until the pointer moves again
  let restSince = 0; // performance.now() of the last significant pointer movement
  let candidate: number | null = null;
  let shownId: number | null = null;
  let highlighted: number | null = null;
  let lastFooterAt = 0;

  const view = (): { w: number; h: number } => ({ w: window.innerWidth, h: window.innerHeight });

  function setHighlight(app: ViewerApp, id: number | null): void {
    if (highlighted === id) return;
    highlighted = id;
    const r = app.renderer as unknown as HighlightRenderer;
    if (typeof r.setHoverHighlight === 'function') r.setHoverHighlight(id);
  }

  function hide(): void {
    if (!card) return;
    if (card.visible) card.hide();
    shownId = null;
    if (appRef) setHighlight(appRef, null);
  }

  function reset(): void {
    suppressed = true;
    hide();
    candidate = null;
    restSince = performance.now();
  }

  function unfreeze(): void {
    if (card?.frozen) {
      card.setFrozen(false);
      // After Alt is released the card behaves normally again: it stays while the pointer rests on the same element.
    }
  }

  function install(app: ViewerApp): void {
    appRef = app;
    card = new HoverCard();
    card.onCopy = copyText;
    const c = card;
    const canvas = app.canvas;

    canvas.addEventListener('pointermove', (e) => {
      const moved = Math.hypot(e.clientX - px, e.clientY - py);
      px = e.clientX;
      py = e.clientY;
      inside = true;
      buttonDown = e.buttons !== 0;
      if (buttonDown) {
        reset();
        return;
      }
      if (c.frozen) return;
      if (moved >= 2) {
        restSince = performance.now();
        suppressed = false;
      }
      if (c.visible) c.moveTo({ x: px, y: py }, view());
    });
    canvas.addEventListener('pointerleave', () => {
      inside = false;
      if (!c.frozen) reset(); // a frozen card sits over the canvas: entering it fires pointerleave on the canvas
    });
    canvas.addEventListener('pointerdown', () => {
      buttonDown = true;
      reset();
    });
    window.addEventListener('pointerup', () => {
      buttonDown = false;
    });
    canvas.addEventListener('wheel', () => reset(), { passive: true });
    window.addEventListener('pointermove', (e) => {
      // Frozen: unfreeze when the pointer leaves the neighbourhood of the card.
      if (!c.frozen) return;
      const r = c.rect;
      const pad = 40;
      if (e.clientX < r.left - pad || e.clientX > r.right + pad || e.clientY < r.top - pad || e.clientY > r.bottom + pad) {
        unfreeze();
        reset();
      }
    });
    window.addEventListener('keydown', (e) => {
      if (e.key === 'Alt') {
        if (c.visible && !c.frozen) {
          c.setFrozen(true);
          e.preventDefault(); // keep a menu bar from taking focus on Alt
        }
        return;
      }
      if (e.key === 'Shift' || e.key === 'Control' || e.key === 'Meta' || e.key === 'CapsLock') return;
      if (c.frozen) {
        if (e.key === 'Escape') {
          unfreeze();
          reset();
        }
        return; // Ctrl+C and friends work on the frozen text
      }
      reset();
    });
    window.addEventListener('keyup', (e) => {
      if (e.key === 'Alt' && c.frozen) {
        unfreeze();
        e.preventDefault();
      }
    });
    window.addEventListener('blur', () => {
      unfreeze();
      reset();
    });

    buildGui(app);
    setPropRowsProvider((gid) => sidebarRows(app, gid));

    toggleHover = (on) => {
      hoverInfoSettings.showOnHover = on ?? !hoverInfoSettings.showOnHover;
      if (!hoverInfoSettings.showOnHover) reset();
      refreshGui();
      c.toast(`Hover info ${hoverInfoSettings.showOnHover ? 'on' : 'off'}`);
      return hoverInfoSettings.showOnHover;
    };
    bindOp({ op: 'hover.toggle', keys: ['i'] });

    registerParamSection('hoverInfo', {
      share: false,
      collect: () => ({ ...hoverInfoSettings }),
      apply: (value, bad, path) => {
        if (!value || typeof value !== 'object') {
          bad.push(path);
          return;
        }
        const v = value as Record<string, unknown>;
        const s = hoverInfoSettings;
        const bool = (k: 'showOnHover' | 'showXrayState' | 'highlight' | 'allPropsInSidebar'): void => {
          if (v[k] === undefined) return;
          if (typeof v[k] === 'boolean') s[k] = v[k] as boolean;
          else bad.push(`${path}.${k}`);
        };
        const num = (k: 'delayMs' | 'maxRows', lo: number, hi: number): void => {
          if (v[k] === undefined) return;
          if (typeof v[k] === 'number' && Number.isFinite(v[k])) s[k] = Math.min(hi, Math.max(lo, Math.round(v[k] as number)));
          else bad.push(`${path}.${k}`);
        };
        bool('showOnHover'); bool('showXrayState'); bool('highlight'); bool('allPropsInSidebar');
        num('delayMs', 0, 5000); num('maxRows', 0, 24);
        if (v.propertyFilter !== undefined) {
          if (typeof v.propertyFilter === 'string') s.propertyFilter = v.propertyFilter;
          else bad.push(`${path}.propertyFilter`);
        }
        refreshGui();
        refreshPropsViews();
      },
    });
  }

  function buildGui(app: ViewerApp): void {
    const gui = app.panel;
    if (!gui) return;
    const f = gui.addFolder('Hover info');
    f.close();
    const s = hoverInfoSettings;
    f.add(s, 'showOnHover').name('show on hover').onChange(() => { if (!s.showOnHover) reset(); });
    f.add(s, 'delayMs', 0, 2000, 10).name('delay (ms)');
    f.add(s, 'maxRows', 0, 24, 1).name('max rows');
    f.add(s, 'showXrayState').name('show x-ray state');
    f.add(s, 'highlight').name('highlight').onChange(() => { if (!s.highlight && appRef) setHighlight(appRef, null); });
    f.add(s, 'propertyFilter').name('property filter').onChange(() => refreshPropsViews());
    f.add(s, 'allPropsInSidebar').name('all properties in sidebar').onChange(() => refreshPropsViews());
    folder = f as unknown as typeof folder;
  }

  function refreshGui(): void {
    for (const c of folder?.controllersRecursive() ?? []) c.updateDisplay();
  }

  return {
    name: 'hoverInfo',
    install,
    onModel(app) {
      reset();
      refreshPropsViews();
      void app;
    },
    afterFrame(app, now) {
      const c = card;
      if (!c) return;
      if (c.frozen) return;
      const s = hoverInfoSettings;
      const id = app.hoverId;
      if (!s.showOnHover || suppressed || !app.loaded || !inside || buttonDown || id === null) {
        if (c.visible) hide();
        candidate = id === null ? null : candidate;
        return;
      }
      if (id !== candidate) {
        // A different element: hide and wait for the delay again.
        candidate = id;
        restSince = Math.max(restSince, now);
        if (c.visible) hide();
        return;
      }
      if (!c.visible) {
        if (now - restSince < s.delayMs) return;
        const content = contentFor(app, id);
        if (!content) return;
        c.setContent(content);
        c.show();
        c.moveTo({ x: px, y: py }, view());
        shownId = id;
        lastFooterAt = now;
        if (s.highlight) setHighlight(app, id);
      } else if (shownId === id && now - lastFooterAt > 250) {
        // the alpha in the footer follows the smoothing
        lastFooterAt = now;
        c.setFooter(footerFor(app, id));
      }
    },
  };
})();
