// Entry of the field runtime: the small program inside every live field page (the HTML with a map and GPS). It is built by
// tools/build-field-runtime.mjs (vite.field.config.ts) to one IIFE, kept in src/field/runtime.gen.ts and embedded by
// src/issues/overheadGpsPage.ts after the page's own script, which has already built the map and exposed `window.XO` (src/field/xo.ts).
// Design: docs/design/field-export-review.md, section 4 (the field file is a BCF container with a small runtime, not the viewer).
// Privacy: no network API is used here (the page CSP is default-src none); the device position is never read here.

import { mountMarks } from './marksUi';
import { mountModel3d } from './model3d';
import { mountShell } from './shell';
import './xo';

declare global {
  interface Window {
    /** The runtime's own marker (version of the contract between the page script and the runtime). */
    XF?: { v: number };
  }
}

window.XF = { v: 1 };
const xo = window.XO;
if (xo) {
  const shell = mountShell(xo);
  if (shell && xo.page.marks) mountMarks(xo, shell);
  // the interactive 3D model (when the file has one): its blocks come after this script, so the button waits for the page to be parsed
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => mountModel3d(xo));
  else mountModel3d(xo);
}
