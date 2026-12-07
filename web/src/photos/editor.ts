// The full-screen markup of a photo: arrow, circle, freehand, text, colour, undo, Done and Skip. Finger-friendly (48 px targets), two-finger
// pinch-zoom and pan, wheel zoom with a mouse. The marks are a vector layer (model.ts PhotoShape, fractions of the picture) drawn over the
// picture with draw.ts; the picture itself is never changed. It resolves with the new shapes on Done, null on Skip or Cancel.
// A second mode, `pan`, moves the picture with one finger or the mouse (for desktop, where there is no second finger).

import { el } from '../ui/dom';
import { attachZoom, fitInto } from './gesture';
import { drawMarkup, drawShape } from './draw';
import { DEFAULT_COLOUR, PALETTE, cloneShape } from './model';
import type { PhotoShape } from './model';

export const EDITOR_CSS = `
.ph-ed,.ph-vw { position: fixed; inset: 0; z-index: 2000; background: #0b0e13; color: #e8edf3; display: flex; flex-direction: column; font: 14px/1.35 system-ui, sans-serif; touch-action: none; user-select: none; -webkit-user-select: none; }
.ph-top,.ph-bot { flex: 0 0 auto; display: flex; gap: 8px; align-items: center; padding: 8px 10px; background: #121722; flex-wrap: wrap; }
.ph-top { justify-content: space-between; padding-top: max(8px, env(safe-area-inset-top)); }
.ph-bot { padding-bottom: max(8px, env(safe-area-inset-bottom)); justify-content: center; }
.ph-b { min-width: 48px; min-height: 48px; padding: 0 14px; border-radius: 10px; border: 1px solid #2b3446; background: #1b2332; color: inherit; font: inherit; font-weight: 600; cursor: pointer; display: inline-flex; align-items: center; justify-content: center; gap: 6px; }
.ph-b[aria-pressed=true] { background: #1f4a7a; border-color: #3b9cff; }
.ph-b.pri { background: #2f7de1; border-color: #2f7de1; color: #fff; }
.ph-b.dan { color: #ff9a9a; }
.ph-b:disabled { opacity: .4; }
.ph-sw { width: 48px; height: 48px; border-radius: 50%; border: 3px solid #2b3446; background: var(--c); cursor: pointer; padding: 0; flex: 0 0 auto; }
.ph-sw[aria-pressed=true] { border-color: #fff; box-shadow: 0 0 0 2px #3b9cff; }
.ph-stage { position: relative; flex: 1 1 auto; min-height: 0; overflow: hidden; display: flex; align-items: center; justify-content: center; }
.ph-zoom { position: relative; transform-origin: 50% 50%; line-height: 0; }
.ph-zoom img,.ph-zoom canvas { display: block; width: 100%; height: 100%; }
.ph-zoom canvas { position: absolute; inset: 0; }
.ph-hint { color: #9aa7b8; font-size: 12px; flex: 1 1 100%; text-align: center; }
.ph-textbar { position: absolute; left: 10px; right: 10px; bottom: 10px; display: flex; gap: 8px; background: #121722; border: 1px solid #2b3446; border-radius: 10px; padding: 8px; z-index: 3; }
.ph-textbar input { flex: 1 1 auto; min-width: 0; font: inherit; font-size: 16px; padding: 10px; border-radius: 8px; border: 1px solid #2b3446; background: #0b0e13; color: inherit; }
@media (max-width: 700px) { .ph-b { padding: 0 10px; } }
`;

export function ensureEditorStyles(): void {
  if (document.getElementById('photo-editor-styles')) return;
  const s = document.createElement('style');
  s.id = 'photo-editor-styles';
  s.textContent = EDITOR_CSS;
  document.head.appendChild(s);
}

type Tool = 'arrow' | 'circle' | 'pen' | 'text' | 'pan';
const TOOLS: ReadonlyArray<[Tool, string, string]> = [['arrow', 'Arrow', 'Drag from the tail to the point'], ['circle', 'Circle', 'Drag from the centre outwards'], ['pen', 'Draw', 'Draw freehand'], ['text', 'Text', 'Tap where the text goes'], ['pan', 'Move', 'Drag to move the picture; pinch or scroll to zoom']];

export interface EditorOptions {
  /** URL of the picture without marks. */
  url: string;
  shapes?: readonly PhotoShape[];
  /** Pixel size of the picture. */
  width: number;
  height: number;
  /** Heading, e.g. "Photo 1 of 3". */
  title?: string;
  /** The text of the finish button: "Done" (default) or "Save". */
  doneLabel?: string;
  skipLabel?: string;
}

/** Open the editor over the page. Resolves with the shapes (Done) or null (Skip, Escape). */
export function openMarkupEditor(o: EditorOptions): Promise<PhotoShape[] | null> {
  ensureEditorStyles();
  return new Promise((resolve) => {
    let shapes: PhotoShape[] = (o.shapes ?? []).map(cloneShape);
    const undone: PhotoShape[][] = [];
    let tool: Tool = 'arrow';
    let colour = DEFAULT_COLOUR;
    let live: PhotoShape | null = null;
    let textAt: [number, number] | null = null;

    const root = el('div', 'ph-ed', { role: 'dialog', 'aria-label': 'Mark up the photo', 'data-photo-editor': '' });
    const top = el('div', 'ph-top');
    const skip = el('button', 'ph-b', { type: 'button', 'data-act': 'photo-skip' }, o.skipLabel ?? 'Skip');
    const title = el('div', undefined, undefined, o.title ?? 'Mark up');
    title.style.fontWeight = '700';
    const done = el('button', 'ph-b pri', { type: 'button', 'data-act': 'photo-done' }, o.doneLabel ?? 'Done');
    top.append(skip, title, done);
    const stage = el('div', 'ph-stage', { 'data-photo-stage': '' });
    const zoomEl = el('div', 'ph-zoom');
    const img = el('img', undefined, { src: o.url, alt: 'Photo', draggable: 'false' });
    const canvas = el('canvas', undefined, { 'data-photo-canvas': '' });
    canvas.width = o.width;
    canvas.height = o.height;
    zoomEl.append(img, canvas);
    stage.appendChild(zoomEl);
    const bot = el('div', 'ph-bot');
    const toolRow = el('div', 'ph-bot', { role: 'toolbar', 'aria-label': 'Tools' });
    toolRow.style.padding = '0';
    const toolBtns = new Map<Tool, HTMLButtonElement>();
    for (const [t, label, tip] of TOOLS) {
      const b = el('button', 'ph-b', { type: 'button', 'data-tool': t, 'aria-pressed': String(t === tool), title: tip }, label);
      b.addEventListener('click', () => { tool = t; closeText(); sync(); });
      toolBtns.set(t, b);
      toolRow.appendChild(b);
    }
    const undo = el('button', 'ph-b', { type: 'button', 'data-act': 'photo-undo', 'aria-label': 'Undo the last mark' }, 'Undo');
    toolRow.appendChild(undo);
    const sw = el('div', 'ph-bot', { role: 'group', 'aria-label': 'Colour' });
    sw.style.padding = '0';
    const swBtns: HTMLButtonElement[] = [];
    for (const [name, c] of PALETTE) {
      const b = el('button', 'ph-sw', { type: 'button', 'data-colour': c, 'aria-label': name, 'aria-pressed': String(c === colour) });
      b.style.setProperty('--c', c);
      b.addEventListener('click', () => { colour = c; sync(); });
      swBtns.push(b);
      sw.appendChild(b);
    }
    const hint = el('div', 'ph-hint', undefined, '');
    bot.append(toolRow, sw, hint);
    root.append(top, stage, bot);

    const g = canvas.getContext('2d')!;
    const redraw = (): void => {
      g.clearRect(0, 0, canvas.width, canvas.height);
      drawMarkup(g, shapes, canvas.width, canvas.height);
      if (live) drawShape(g, live, canvas.width, canvas.height);
    };
    const sync = (): void => {
      for (const [t, b] of toolBtns) b.setAttribute('aria-pressed', String(t === tool));
      for (const b of swBtns) b.setAttribute('aria-pressed', String(b.getAttribute('data-colour') === colour));
      undo.disabled = shapes.length === 0;
      hint.textContent = TOOLS.find((x) => x[0] === tool)?.[2] ?? '';
      root.setAttribute('data-shapes', String(shapes.length));
    };

    const zoom = attachZoom(stage, zoomEl, { panWith1: () => tool === 'pan', onGesture: (on) => { if (on) { live = null; redraw(); } } });
    const frac = (e: PointerEvent): [number, number] => {
      const r = canvas.getBoundingClientRect();
      return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))];
    };
    let drawing = false;
    stage.addEventListener('pointerdown', (e) => {
      if (zoom.gesturing || (e.target as HTMLElement).closest('.ph-textbar') || tool === 'pan' || e.button > 0) return;
      const p = frac(e);
      if (tool === 'text') { openText(p); return; }
      drawing = true;
      stage.setPointerCapture(e.pointerId);
      live = tool === 'pen' ? { kind: 'pen', colour, points: [p, p] } : { kind: tool, colour, points: [p, p] };
      redraw();
    });
    stage.addEventListener('pointermove', (e) => {
      if (!drawing || !live) return;
      if (zoom.gesturing) { drawing = false; live = null; redraw(); return; }
      const p = frac(e);
      if (live.kind === 'pen') live.points.push(p); else live.points[1] = p;
      redraw();
    });
    const finish = (e: PointerEvent): void => {
      if (!drawing) return;
      drawing = false;
      if (live && !zoom.gesturing) {
        const [a, b] = [live.points[0]!, live.points[live.points.length - 1]!];
        const len = Math.hypot((a[0] - b[0]) * canvas.width, (a[1] - b[1]) * canvas.height);
        // a tap leaves no mark; a stroke keeps its points
        if (len > 6 || (live.kind === 'pen' && live.points.length > 8)) { shapes.push(live); undone.length = 0; }
      }
      live = null;
      try { stage.releasePointerCapture(e.pointerId); } catch { /* not captured */ }
      redraw();
      sync();
    };
    stage.addEventListener('pointerup', finish);
    stage.addEventListener('pointercancel', finish);
    undo.addEventListener('click', () => { shapes.pop(); redraw(); sync(); });

    let textBar: HTMLElement | null = null;
    function closeText(): void { textBar?.remove(); textBar = null; textAt = null; }
    function openText(p: [number, number]): void {
      closeText();
      textAt = p;
      const inp = el('input', undefined, { type: 'text', placeholder: 'Text on the photo', 'aria-label': 'Text on the photo', maxlength: '120', 'data-photo-text': '' });
      const add = el('button', 'ph-b pri', { type: 'button', 'data-act': 'photo-text-add' }, 'Add');
      const commit = (): void => {
        const t = inp.value.trim();
        if (t && textAt) { shapes.push({ kind: 'text', colour, points: [textAt], text: t.slice(0, 120) }); redraw(); sync(); }
        closeText();
      };
      add.addEventListener('click', commit);
      inp.addEventListener('keydown', (e) => { e.stopPropagation(); if (e.key === 'Enter') commit(); if (e.key === 'Escape') closeText(); });
      textBar = el('div', 'ph-textbar');
      textBar.append(inp, add);
      stage.appendChild(textBar);
      setTimeout(() => inp.focus(), 0);
    }

    const unfit = (): void => undefined;
    let stopFit: () => void = unfit;
    const close = (r: PhotoShape[] | null): void => {
      stopFit();
      document.removeEventListener('keydown', key, true);
      zoom.dispose();
      root.remove();
      resolve(r);
    };
    const key = (e: KeyboardEvent): void => {
      if (e.key === 'Escape' && !textBar) { e.stopPropagation(); close(null); }
    };
    document.addEventListener('keydown', key, true);
    skip.addEventListener('click', () => close(null));
    done.addEventListener('click', () => { closeText(); close(shapes.map(cloneShape)); });
    document.body.appendChild(root);
    stopFit = fitInto(stage, zoomEl, o.width, o.height);
    redraw();
    sync();
  });
}
