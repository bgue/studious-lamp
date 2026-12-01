#!/usr/bin/env node
// xray-mcp: an MCP server (stdio) that lets an AI agent drive the viewer in the user's browser. See docs/design/agent-mcp.md.
//   node tools/xray-mcp.mjs [--port 7811] [--viewer FILE] [--no-open]
// Stdout carries JSON-RPC only; messages and the viewer URL (never the token) go to stderr.
// The TypeScript (src/mcp) is bundled for Node on first use into tools/xray-mcp/mcp.bundle.mjs (vite ssr, the way tools/xray-replay.mjs
// does it) and rebuilt when its sources are newer.
import * as fs from 'node:fs';
import { existsSync, realpathSync, renameSync, rmSync, statSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const webRoot = resolve(here, '..');
const bundleDir = join(here, 'xray-mcp');
const bundleFile = join(bundleDir, 'mcp.bundle.mjs');

function newestMtime(path) {
  if (!existsSync(path)) return 0;
  const st = statSync(path);
  if (!st.isDirectory()) return st.mtimeMs;
  let m = 0;
  for (const name of fs.readdirSync(path)) if (!name.endsWith('.bundle.mjs') && !name.startsWith('.build-')) m = Math.max(m, newestMtime(join(path, name)));
  return m;
}

/** The bundled server: rebuilt when missing or older than its sources. Returns its path. */
export async function ensureBundle() {
  const sources = [join(webRoot, 'src', 'mcp'), join(bundleDir, 'entry.ts')];
  const built = existsSync(bundleFile) ? statSync(bundleFile).mtimeMs : 0;
  if (built > 0 && built >= Math.max(...sources.map(newestMtime))) return bundleFile;
  const { build } = await import(pathToFileURL(join(webRoot, 'node_modules', 'vite', 'dist', 'node', 'index.js')).href);
  const tmp = join(bundleDir, `.build-${process.pid}`);
  try {
    await build({
      root: webRoot,
      configFile: false,
      logLevel: 'silent',
      publicDir: false,
      build: {
        ssr: join(bundleDir, 'entry.ts'),
        outDir: tmp,
        emptyOutDir: true,
        minify: false,
        target: 'node22',
        rollupOptions: { output: { format: 'es', entryFileNames: 'mcp.bundle.mjs', codeSplitting: false } },
      },
    });
    renameSync(join(tmp, 'mcp.bundle.mjs'), bundleFile);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
  return bundleFile;
}

export const loadLib = async () => import(pathToFileURL(await ensureBundle()).href);

/** Run the CLI; resolves with the exit code when stdin ends. */
export async function run(argv, io = { stdin: process.stdin, stdout: process.stdout, stderr: process.stderr }) {
  const lib = await loadLib();
  return lib.runCli(argv, webRoot, io);
}

if (process.argv[1] && import.meta.url === pathToFileURL(realpathSync(process.argv[1])).href) {
  try {
    process.exitCode = await run(process.argv.slice(2));
  } catch (e) {
    process.stderr.write(`xray-mcp: ${e?.stack ?? e}\n`);
    process.exitCode = 70;
  }
}
