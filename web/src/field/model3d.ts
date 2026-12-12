// "Rotate 3D" (a pill at the bottom right of the picture) of a field page that carries the interactive mini-model (docs/design/field-export-review.md section 5). This is the part that
// is always in the page's runtime and costs a few hundred bytes of work at load: a button on the picture. Everything else is lazy: the tap checks that the
// phone gives a WebGL context, inflates the viewer code (`field3d`, gzip + base64 in a text block, no network) and adds it as an inline script, then
// inflates the model and starts the view (view3d.ts). The picture stays under it. No WebGL, a lost context, a failed start: the picture stays and says so.

import { $, el } from './dom';
import { loadSee, saveSee } from './store';
import { fromBase64, gunzipBytes } from './modelPack';
import type { View3d, View3dOptions } from './view3d';
import type { XoApi } from './xo';

declare global {
  interface Window {
    XF3D?: { open3d(o: View3dOptions): Promise<View3d>; view?: View3d };
  }
}

const CSS = `.xo-3d .xf3d-open{position:absolute;right:12px;bottom:12px;z-index:3;min-height:44px;padding:0 18px;border:0;border-radius:24px;background:#1558c8;color:#fff;font:600 16px/1 system-ui,sans-serif;text-shadow:0 1px 2px rgba(0,0,0,.45);cursor:pointer;box-shadow:0 0 0 2px #fff,0 2px 8px rgba(0,0,0,.45);max-width:calc(100% - 24px);touch-action:manipulation}
.xo-3d .xf3d-open:focus-visible{outline:3px solid #fff;outline-offset:2px;box-shadow:0 0 0 5px #1558c8}
.xo-3d.xf3d-host{min-height:280px}
body.xf-phone #xf-stage .xo-3d.xf3d-host{min-height:280px;flex:1 1 auto}
body.xf-phone #xf-stage .xo-shot.xf3d-fig{flex:1 1 auto;min-height:0}
.xo-3d .xf3d-open:disabled{background:#fff;color:#455163;border:1px solid #8793a2;box-shadow:none;cursor:default}`;

/** The words on the button, by what happened. */
export const OPEN_TEXT = { idle: 'Rotate 3D', busy: 'Opening 3D...', none: '3D is not available on this phone', lost: 'Tap to try again', failed: '3D did not open. Tap to try again' } as const;

/** Does the browser give a WebGL context? Asked before anything is inflated, so a phone without one never logs an error. */
export function hasWebGL(): boolean {
  try {
    const c = document.createElement('canvas');
    const g = (c.getContext('webgl2') ?? c.getContext('webgl')) as WebGLRenderingContext | null;
    if (!g) return false;
    g.getExtension('WEBGL_lose_context')?.loseContext();
    return true;
  } catch { return false; }
}

async function loadViewer(text: string): Promise<NonNullable<Window['XF3D']>> {
  if (window.XF3D) return window.XF3D;
  const code = new TextDecoder().decode(await gunzipBytes(fromBase64(text)));
  const s = document.createElement('script');
  s.id = 'xf3d-code';
  s.textContent = code;
  document.head.append(s);
  if (!window.XF3D) throw new Error('The 3D viewer code did not start.');
  return window.XF3D;
}

export function mountModel3d(xo: XoApi): void {
  const host = $('xo-3d');
  const model = $('xo-m3d');
  const code = $('xo-f3d');
  if (!host || !model || !code) return;
  if (!$('xf3d-open-css')) { const st = el('style', { id: 'xf3d-open-css', text: CSS }); document.head.append(st); }
  const open = el('button', { id: 'xf3d-open', cls: 'xf3d-open', text: OPEN_TEXT.idle, attrs: { type: 'button' } });
  host.classList.add('xf3d-host');
  host.parentElement?.classList.add('xf3d-fig');
  host.append(open);
  let view: View3d | null = null;
  let busy = false;
  const poster = (text: string, disabled = false): void => {
    open.textContent = text;
    open.disabled = disabled;
    open.hidden = false;
  };
  const back = (text: string = OPEN_TEXT.idle, disabled = false): void => {
    view?.close();
    view = null;
    busy = false;
    poster(text, disabled);
  };
  open.addEventListener('click', () => {
    if (busy || view) return;
    busy = true;
    if (!hasWebGL()) { back(OPEN_TEXT.none, true); return; }
    poster(OPEN_TEXT.busy, true);
    loadViewer(code.textContent || '')
      .then((x) => x.open3d({ host, xo, text: model.textContent || '', see: { load: () => loadSee(xo.page.id), save: (t) => { saveSee(xo.page.id, t); } }, onLost: () => back(OPEN_TEXT.lost), onClose: () => back() }))
      .then((v) => { view = v; if (window.XF3D) window.XF3D.view = v; busy = false; open.hidden = true; })
      .catch(() => back(OPEN_TEXT.failed));
  });
}
