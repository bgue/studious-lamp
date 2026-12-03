// tools/xray-mcp.mjs as a child process: JSON-RPC over stdio, nothing else on stdout, the page URL (no token) on stderr.
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { parseCliArgs } from '../src/mcp/server/cli';
import { startBridge } from './mcp-helpers';

vi.setConfig({ testTimeout: 120000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-mcp-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));
const LAUNCHER = fileURLToPath(new URL('../tools/xray-mcp.mjs', import.meta.url));
const WEB = fileURLToPath(new URL('..', import.meta.url));

async function freePort(): Promise<number> {
  const s = await startBridge();
  const p = s.bridge.port;
  await s.bridge.close();
  return p;
}

describe('xray-mcp CLI', () => {
  it('parses its options', () => {
    expect(parseCliArgs([])).toEqual({ port: 7811, open: true, help: false });
    expect(parseCliArgs(['--port', '9000', '--viewer=a.html', '--no-open'])).toEqual({ port: 9000, viewer: 'a.html', open: false, help: false });
    expect(() => parseCliArgs(['--port', 'x'])).toThrow(/--port/);
    expect(() => parseCliArgs(['--bogus'])).toThrow(/unknown option/);
    expect(() => parseCliArgs(['--viewer'])).toThrow(/needs a value/);
  });

  it('answers initialize and tools/list on stdin/stdout, serves the page, and exits when stdin closes', async () => {
    const viewer = join(dir, 'viewer.html');
    writeFileSync(viewer, '<html><head></head><body>hi</body></html>');
    const port = await freePort();
    const child = spawn('node', [LAUNCHER, '--no-open', '--port', String(port), '--viewer', viewer], { stdio: 'pipe', cwd: WEB });
    let out = '';
    let err = '';
    child.stdout.on('data', (c) => (out += c.toString()));
    child.stderr.on('data', (c) => (err += c.toString()));
    const exited = new Promise<number | null>((r) => child.on('exit', r));
    try {
      child.stdin.write(`${JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-03-26', capabilities: {}, clientInfo: { name: 'test', version: '0' } } })}\n`);
      child.stdin.write(`${JSON.stringify({ jsonrpc: '2.0', method: 'notifications/initialized' })}\n`);
      child.stdin.write(`${JSON.stringify({ jsonrpc: '2.0', id: 2, method: 'tools/list' })}\n`);
      for (let i = 0; i < 1200 && out.split('\n').filter(Boolean).length < 2; i++) await new Promise((r) => setTimeout(r, 100));
      const lines = out.split('\n').filter(Boolean).map((l) => JSON.parse(l) as { id: number; result: Record<string, unknown> });
      expect(lines).toHaveLength(2);
      expect(lines[0]).toMatchObject({ jsonrpc: '2.0', id: 1, result: { protocolVersion: '2025-03-26', serverInfo: { name: 'xray-mcp' } } });
      expect((lines[1]?.result['tools'] as unknown[]).length).toBe(11);

      expect(err).toContain(`http://127.0.0.1:${port}/`);
      const page = await (await fetch(`http://127.0.0.1:${port}/`)).text();
      const token = /name="xray-agent" content="([0-9a-f]{32})"/.exec(page)?.[1];
      expect(token).toBeTruthy();
      expect(err).not.toContain(token as string);
      expect(out).not.toContain(token as string);
    } finally {
      child.stdin.end();
      const code = await Promise.race([exited, new Promise<string>((r) => setTimeout(() => r('hung'), 10000))]);
      if (code === 'hung') child.kill();
      expect(code).toBe(0);
    }
  });
});
