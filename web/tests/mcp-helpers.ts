// Shared by the mcp-* tests: a fake viewer client (plain fetch) for the xray-mcp bridge.
import { request as httpRequest } from 'node:http';
import { createBridge, type Bridge, type BridgeOptions } from '../src/mcp/server/bridge';
import { BRIDGE_PATHS, BRIDGE_PROTOCOL, type StreamMessage } from '../src/mcp/protocol';

export const VIEWER_HTML = '<!doctype html><html><head lang="en"><title>viewer $& $1</title></head><body>viewer</body></html>';

export interface Started { bridge: Bridge; log: string[] }

export async function startBridge(extra: Partial<BridgeOptions> = {}): Promise<Started> {
  const log: string[] = [];
  const bridge = createBridge({ viewerHtml: VIEWER_HTML, port: 0, log: (l) => log.push(l), ...extra });
  await bridge.start();
  return { bridge, log };
}

export const origin = (b: Bridge): string => `http://127.0.0.1:${b.port}`;
export const authHeaders = (b: Bridge): Record<string, string> => ({ Authorization: `Bearer ${b.token}` });

export function post(b: Bridge, path: string, body: unknown, headers: Record<string, string> = authHeaders(b)): Promise<Response> {
  return fetch(origin(b) + path, { method: 'POST', headers: { 'Content-Type': 'application/json', ...headers }, body: typeof body === 'string' ? body : JSON.stringify(body) });
}

export const helloBody = { protocol: BRIDGE_PROTOCOL, release: 3, modelSetId: 'set-1', models: ['a.ifc'] };

/** The fake viewer: attaches a stream, collects lines, and answers calls through `answer`. */
export class FakeViewer {
  readonly lines: StreamMessage[] = [];
  private abort = new AbortController();
  private waiters: Array<() => void> = [];
  closed: Promise<void> = Promise.resolve();
  answer: ((m: Extract<StreamMessage, { type: 'call' }>) => unknown) | null = null;

  constructor(private readonly b: Bridge) {}

  async attach(): Promise<void> {
    const res = await fetch(origin(this.b) + BRIDGE_PATHS.stream, { headers: authHeaders(this.b), signal: this.abort.signal });
    if (res.status !== 200) throw new Error(`stream ${res.status}`);
    const reader = (res.body as ReadableStream<Uint8Array>).getReader();
    const dec = new TextDecoder();
    let buf = '';
    this.closed = (async () => {
      try {
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          buf += dec.decode(value, { stream: true });
          let i: number;
          while ((i = buf.indexOf('\n')) >= 0) {
            const line = buf.slice(0, i);
            buf = buf.slice(i + 1);
            const msg = JSON.parse(line) as StreamMessage;
            this.lines.push(msg);
            if (msg.type === 'call' && this.answer) void this.reply(msg);
            this.waiters.splice(0).forEach((w) => w());
          }
        }
      } catch { /* aborted */ }
    })();
    await post(this.b, BRIDGE_PATHS.hello, helloBody);
  }

  private async reply(m: Extract<StreamMessage, { type: 'call' }>): Promise<void> {
    const out = this.answer?.(m);
    if (out === undefined) return;
    await post(this.b, BRIDGE_PATHS.result, out);
  }

  async waitFor(pred: (m: StreamMessage) => boolean, ms = 3000): Promise<StreamMessage> {
    const t0 = Date.now();
    for (;;) {
      const f = this.lines.find(pred);
      if (f) return f;
      if (Date.now() - t0 > ms) throw new Error('timed out waiting for a stream line');
      await new Promise<void>((r) => { this.waiters.push(r); setTimeout(r, 50); });
    }
  }

  detach(): void { this.abort.abort(); }
}

/** A request with a Host header of our choosing (fetch ignores it). Resolves with the status code. */
export function rawStatus(port: number, path: string, headers: Record<string, string>, method = 'GET'): Promise<number> {
  return new Promise((resolve, reject) => {
    const req = httpRequest({ host: '127.0.0.1', port, path, method, headers }, (res) => {
      res.resume();
      resolve(res.statusCode ?? 0);
    });
    req.on('error', reject);
    req.end();
  });
}
