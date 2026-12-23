// Drag the inner edge of a sidebar of the viewer to set its width. Double-click gives it the width it had; the arrow keys work on the focused edge.
// The widths are the settings `ui.sidebar.width` and `ui.dock.width` (0: the own width of the sidebar, and of each tab on the right).
// Folding stays with the chevrons (keys [ and ]); a folded sidebar and a phone have no edge to drag.

import { readStored, writeStored } from '../settings/stored';

export const SIDEBAR_MIN = 220;
export const SIDEBAR_MAX = 720;
const STAGE_MIN = 320;
const STYLE_ID = 'xray-sidebar-resize-style';
const CSS = `
#sidebar,#dock{position:relative}
.sb-grip{position:absolute;top:0;bottom:0;width:7px;z-index:25;cursor:col-resize;touch-action:none}
#sidebar>.sb-grip{right:0}
#dock>.sb-grip{left:0}
.sb-grip:hover,.sb-grip:focus-visible,.sb-grip.drag{background:var(--sb-accent,#3b9cff);opacity:.6;outline:none}
body.sb-collapsed #sidebar>.sb-grip,body.dk-collapsed #dock>.sb-grip{display:none}
body.sb-sizing :is(#sidebar,#dock){transition:none}
body.sb-sizing{user-select:none;cursor:col-resize}
@media (max-width:700px){.sb-grip{display:none}#sidebar,#dock{position:absolute}}
`;

/** A width in range, or 0 for the own width. `other` is what the rest of the window needs. */
export function clampSidebar(want: number, windowWidth: number, other = 0): number {
  if (!Number.isFinite(want) || want <= 0) return 0;
  return Math.round(Math.max(SIDEBAR_MIN, Math.min(want, SIDEBAR_MAX, Math.max(SIDEBAR_MIN, windowWidth - other - STAGE_MIN))));
}

export type SidebarWidthPath = 'ui.sidebar.width' | 'ui.dock.width';

/** The stored width, 0 for none. */
export function storedSidebarWidth(path: SidebarWidthPath): number {
  try { const v = readStored(path); return typeof v === 'number' ? clampSidebar(v, Number.POSITIVE_INFINITY) : 0; } catch { return 0; }
}

export function mountSidebarGrip(o: { host: HTMLElement; side: 'left' | 'right'; path: SidebarWidthPath; label: string; apply(width: number): void; onResize(): void }): void {
  if (!document.getElementById(STYLE_ID)) {
    const st = document.createElement('style');
    st.id = STYLE_ID;
    st.textContent = CSS;
    document.head.appendChild(st);
  }
  const grip = document.createElement('div');
  grip.className = 'sb-grip';
  for (const [k, v] of Object.entries({ role: 'separator', tabindex: '0', 'aria-orientation': 'vertical', 'aria-label': `Resize the ${o.label} (left and right arrow keys, double-click for its own width)`, 'aria-valuemin': String(SIDEBAR_MIN), 'aria-valuemax': String(SIDEBAR_MAX) })) grip.setAttribute(k, v);
  grip.title = 'Drag to resize. Double-click for the usual width.';
  const other = (): number => (document.getElementById(o.side === 'left' ? 'dock' : 'sidebar')?.offsetWidth ?? 0);
  const set = (want: number, keep: boolean): void => {
    const w = clampSidebar(want, window.innerWidth, other());
    o.apply(w);
    grip.setAttribute('aria-valuenow', String(w || o.host.offsetWidth));
    if (keep) writeStored(o.path, w);
    o.onResize();
  };
  grip.addEventListener('pointerdown', (e) => {
    if (e.button) return;
    e.preventDefault();
    const x0 = e.clientX, w0 = o.host.offsetWidth;
    let w = 0;
    grip.classList.add('drag');
    document.body.classList.add('sb-sizing');
    grip.setPointerCapture(e.pointerId);
    const move = (v: PointerEvent): void => { if (!w && Math.abs(v.clientX - x0) < 3) return; w = w0 + (o.side === 'left' ? v.clientX - x0 : x0 - v.clientX); w = Math.max(1, w); set(w, false); };
    const up = (): void => {
      grip.classList.remove('drag');
      document.body.classList.remove('sb-sizing');
      grip.removeEventListener('pointermove', move);
      for (const t of ['pointerup', 'pointercancel'] as const) grip.removeEventListener(t, up);
      if (w) set(w, true);
    };
    grip.addEventListener('pointermove', move);
    for (const t of ['pointerup', 'pointercancel'] as const) grip.addEventListener(t, up);
  });
  grip.addEventListener('keydown', (e) => {
    const s = e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowRight' ? 1 : 0;
    if (!s) return;
    e.preventDefault();
    e.stopPropagation();
    set(o.host.offsetWidth + s * (o.side === 'left' ? 16 : -16), true);
  });
  grip.addEventListener('dblclick', () => set(0, true));
  o.host.append(grip);
}
