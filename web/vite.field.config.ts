// Vite config of the field runtime: src/field/main.ts built to ONE IIFE (no chunks, no imports left), minified. It is not run by hand:
// tools/build-field-runtime.mjs calls it with write:false and stores the script in src/field/runtime.gen.ts, which the page exporter
// (src/issues/overheadGpsPage.ts) embeds. The runtime shares the viewer's pure modules (src/bcf/zip.ts, src/bcf/xml.ts, ...) by import.
import { defineConfig } from 'vite';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
// Two entries, built one at a time by tools/build-field-runtime.mjs: the runtime inside every live page (main.ts, `XF`) and the interactive 3D model's viewer
// (field3d.ts, `XF3D`), which the page keeps as gzip + base64 and starts only when the person taps "Open 3D".
const three = process.env['XF_ENTRY'] === 'field3d';
// and the sender (src/respond/page.ts), which only `xray responses add` puts in a page
const respond = process.env['XF_ENTRY'] === 'respond';
// and the phone test page (src/phonetest/page.ts), which only `xray phone-test` writes
const phonetest = process.env['XF_ENTRY'] === 'phonetest';

export default defineConfig({
  root: here,
  logLevel: 'warn',
  publicDir: false,
  build: {
    write: false,
    emptyOutDir: false,
    minify: true,
    target: 'es2019',
    cssCodeSplit: false,
    modulePreload: false,
    lib: phonetest
      ? { entry: resolve(here, 'src/phonetest/page.ts'), formats: ['iife'], name: 'PT', fileName: () => 'phonetest.js' }
      : respond
      ? { entry: resolve(here, 'src/respond/page.ts'), formats: ['iife'], name: 'XR', fileName: () => 'respond.js' }
      : three
      ? { entry: resolve(here, 'src/field/field3d.ts'), formats: ['iife'], name: 'XF3D', fileName: () => 'field3d.js' }
      : { entry: resolve(here, 'src/field/main.ts'), formats: ['iife'], name: 'XF', fileName: () => 'field.js' },
    rollupOptions: { output: { extend: false } },
  },
});
