// Vite config of the field runtime: src/field/main.ts built to ONE IIFE (no chunks, no imports left), minified. It is not run by hand:
// tools/build-field-runtime.mjs calls it with write:false and stores the script in src/field/runtime.gen.ts, which the page exporter
// (src/issues/overheadGpsPage.ts) embeds. The runtime shares the viewer's pure modules (src/bcf/zip.ts, src/bcf/xml.ts, ...) by import.
import { defineConfig } from 'vite';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));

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
    lib: { entry: resolve(here, 'src/field/main.ts'), formats: ['iife'], name: 'XF', fileName: () => 'field.js' },
    rollupOptions: { output: { extend: false } },
  },
});
