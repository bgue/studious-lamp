// The xray-mcp command line: bridge + MCP over stdio. Stdout carries JSON-RPC only; everything else goes to stderr.
import { spawn, spawnSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { platform } from 'node:os';
import { join, resolve } from 'node:path';
import { createInterface } from 'node:readline';
import type { Readable, Writable } from 'node:stream';
import { DEFAULT_BRIDGE_PORT } from '../protocol';
import { createBridge, type Bridge } from './bridge';
import { createMcpHandler, JSONRPC_PARSE_ERROR, type JsonRpcResponse } from './mcp';
import { createResources } from './resources';

export interface CliOptions { port: number; viewer?: string; open: boolean; help: boolean }

export const HELP = `xray-mcp: let an AI agent drive the xray viewer over MCP (stdio)

Usage: xray-mcp [--port ${DEFAULT_BRIDGE_PORT}] [--viewer FILE] [--no-open]

  --port N       port of the viewer page on 127.0.0.1 (default ${DEFAULT_BRIDGE_PORT}; 0 picks a free one)
  --viewer FILE  viewer HTML to serve (default web/dist-single/xray-viewer.html, built if missing, else the repo's xray-viewer.html)
  --no-open      do not open the browser
`;

export function parseCliArgs(argv: string[]): CliOptions {
  const o: CliOptions = { port: DEFAULT_BRIDGE_PORT, open: true, help: false };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i] as string;
    const eq = a.indexOf('=');
    const name = a.startsWith('--') && eq >= 0 ? a.slice(0, eq) : a;
    const value = (): string => {
      const v = a.startsWith('--') && eq >= 0 ? a.slice(eq + 1) : argv[++i];
      if (v === undefined) throw new Error(`${name} needs a value`);
      return v;
    };
    if (name === '--port') {
      const v = value();
      const n = Number(v);
      if (!/^\d+$/.test(v) || n > 65535) throw new Error(`--port must be 0..65535; got "${v}"`);
      o.port = n;
    } else if (name === '--viewer') o.viewer = value();
    else if (name === '--no-open') o.open = false;
    else if (name === '--help' || name === '-h') o.help = true;
    else throw new Error(`unknown option ${a}`);
  }
  return o;
}

/** Open a URL in the default browser; failures are ignored. */
export function openBrowser(url: string): void {
  const [cmd, args]: [string, string[]] =
    platform() === 'darwin' ? ['open', [url]] : platform() === 'win32' ? ['cmd', ['/c', 'start', '""', url]] : ['xdg-open', [url]];
  try {
    const child = spawn(cmd, args, { stdio: 'ignore', detached: true });
    child.on('error', () => {});
    child.unref();
  } catch { /* no browser: the URL is on stderr */ }
}

function resolveViewer(webRoot: string, explicit: string | undefined, err: (s: string) => void): string {
  if (explicit) {
    const p = resolve(explicit);
    if (!existsSync(p)) throw new Error(`cannot read viewer file ${explicit}`);
    return p;
  }
  const single = join(webRoot, 'dist-single', 'xray-viewer.html');
  if (!existsSync(single)) {
    err('xray-mcp: web/dist-single/xray-viewer.html is missing; running `npm run bundle` ...');
    spawnSync('npm', ['run', 'bundle'], { cwd: webRoot, stdio: ['ignore', 2, 2], shell: platform() === 'win32' });
  }
  if (existsSync(single)) return single;
  const root = resolve(webRoot, '..', 'xray-viewer.html');
  if (existsSync(root)) return root;
  throw new Error('no viewer file found; build one with `npm run bundle` or pass --viewer FILE');
}

export interface CliIo { stdin: Readable; stdout: Writable; stderr: Writable }

/** Run the server until stdin ends. Resolves with the exit code. `webRoot` is the web/ directory. */
export async function runCli(argv: string[], webRoot: string, io: CliIo): Promise<number> {
  const err = (s: string): void => { io.stderr.write(`${s}\n`); };
  let opts: CliOptions;
  try {
    opts = parseCliArgs(argv);
  } catch (e) {
    err(`xray-mcp: ${(e as Error).message}\n\n${HELP}`);
    return 1;
  }
  if (opts.help) { err(HELP); return 0; }

  let bridge: Bridge;
  try {
    const viewerHtml = readFileSync(resolveViewer(webRoot, opts.viewer, err), 'utf8');
    bridge = createBridge({ viewerHtml, port: opts.port, log: (l) => err(`xray-mcp: ${l}`) });
    await bridge.start();
  } catch (e) {
    const code = (e as { code?: string }).code;
    err(`xray-mcp: ${code === 'EADDRINUSE' ? `port ${opts.port} is in use (another xray-mcp? pick one with --port)` : (e as Error).message}`);
    return 1;
  }
  err(`xray-mcp: viewer page at ${bridge.url}`);
  if (opts.open) openBrowser(bridge.url);

  const handler = createMcpHandler({
    call: (tool, args) => bridge.call(tool, args),
    resources: createResources(bridge, join(webRoot, 'docs-features')),
    log: (l) => err(`xray-mcp: ${l}`),
  });
  const write = (r: JsonRpcResponse): void => { io.stdout.write(`${JSON.stringify(r)}\n`); };

  const rl = createInterface({ input: io.stdin, crlfDelay: Infinity });
  const inflight = new Set<Promise<void>>();
  rl.on('line', (line) => {
    if (line.trim() === '') return;
    let msg: unknown;
    try { msg = JSON.parse(line); } catch { write(JSONRPC_PARSE_ERROR); return; }
    const p = handler.handle(msg).then((r) => { if (r) write(r); }).catch((e: unknown) => err(`xray-mcp: ${String(e)}`)).finally(() => inflight.delete(p));
    inflight.add(p);
  });
  await new Promise<void>((r) => rl.once('close', r));
  await Promise.allSettled([...inflight]);
  await bridge.close();
  return 0;
}
