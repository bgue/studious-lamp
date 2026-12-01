// The HTTP bridge between the MCP server and the viewer page (docs/design/agent-mcp.md sections 2 and 3). node:http only, 127.0.0.1 only.
// Calls go down a single NDJSON stream; results come back as POSTs. The token never appears in a log line, a header we send or a URL.
import { Buffer } from 'node:buffer';
import { randomBytes, createHash, timingSafeEqual } from 'node:crypto';
import { createServer, type IncomingMessage, type Server, type ServerResponse } from 'node:http';
import type { AddressInfo } from 'node:net';
import {
  BRIDGE_PATHS, BRIDGE_PROTOCOL, CALL_TIMEOUT_MS, DEFAULT_BRIDGE_PORT, PING_MS, TOKEN_META_NAME,
  type BridgeError, type HelloMessage, type ResultMessage, type StreamMessage, type ToolName,
} from '../protocol';

export const MAX_RESULT_BYTES = 20 * 1024 * 1024;
export const MAX_SMALL_BYTES = 1024 * 1024;
export const BIND_HOST = '127.0.0.1';

export interface BridgeOptions {
  /** The viewer page to serve; the token meta tag is injected right after `<head>`. */
  viewerHtml: string;
  /** Default 7811; 0 picks a free port. */
  port?: number;
  pingMs?: number;
  callTimeoutMs?: number;
  /** Diagnostic lines (never the token). Default: nothing. */
  log?: (line: string) => void;
  /** Fixed token for tests; default 128 random bits as hex. */
  token?: string;
}

export type CallOutcome = { ok: true; result: unknown } | { ok: false; error: BridgeError };

export interface Bridge {
  readonly token: string;
  readonly port: number;
  /** Page URL, without the token. */
  readonly url: string;
  start(): Promise<void>;
  call(tool: ToolName, args: unknown): Promise<CallOutcome>;
  connected(): boolean;
  hello(): HelloMessage | null;
  close(): Promise<void>;
}

/** The viewer page with the pairing meta tag right after `<head>`. */
export function injectToken(html: string, token: string): string {
  const meta = `<meta name="${TOKEN_META_NAME}" content="${token}">`;
  const m = /<head(\s[^>]*)?>/i.exec(html);
  if (!m) return `<head>${meta}</head>${html}`;
  const at = m.index + m[0].length;
  return html.slice(0, at) + meta + html.slice(at);
}

const digest = (s: string): Uint8Array => createHash('sha256').update(s).digest();
const toHex = (b: Uint8Array): string => Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');

export function createBridge(opts: BridgeOptions): Bridge {
  const token = opts.token ?? toHex(randomBytes(16));
  const tokenDigest = digest(token);
  const pingMs = opts.pingMs ?? PING_MS;
  const callTimeoutMs = opts.callTimeoutMs ?? CALL_TIMEOUT_MS;
  const log = opts.log ?? ((): void => {});

  let port = opts.port ?? DEFAULT_BRIDGE_PORT;
  let nextId = 1;
  let helloMsg: HelloMessage | null = null;
  let stream: ServerResponse | null = null;
  let pinger: ReturnType<typeof setInterval> | null = null;
  const pending = new Map<number, { resolve: (o: CallOutcome) => void; timer: ReturnType<typeof setTimeout> }>();

  const settle = (id: number, o: CallOutcome): boolean => {
    const p = pending.get(id);
    if (!p) return false;
    pending.delete(id);
    clearTimeout(p.timer);
    p.resolve(o);
    return true;
  };
  const failAll = (error: BridgeError): void => {
    for (const id of [...pending.keys()]) settle(id, { ok: false, error });
  };

  const send = (res: ServerResponse, msg: StreamMessage): void => {
    res.write(`${JSON.stringify(msg)}\n`);
  };

  const reply = (res: ServerResponse, status: number, body: unknown, extra: Record<string, string> = {}): void => {
    const isStr = typeof body === 'string';
    res.writeHead(status, {
      'Content-Type': isStr ? 'text/plain; charset=utf-8' : 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
      'X-Content-Type-Options': 'nosniff',
      ...extra,
    });
    res.end(isStr ? body : JSON.stringify(body));
  };

  const authorized = (req: IncomingMessage): boolean => {
    const h = req.headers.authorization;
    const m = typeof h === 'string' ? /^Bearer (.+)$/.exec(h) : null;
    if (!m) return false;
    return timingSafeEqual(digest(m[1] as string), tokenDigest);
  };

  const readBody = (req: IncomingMessage, res: ServerResponse, limit: number): Promise<string | null> =>
    new Promise((resolve) => {
      const declared = Number(req.headers['content-length']);
      if (Number.isFinite(declared) && declared > limit) {
        reply(res, 413, 'payload too large', { Connection: 'close' });
        req.destroy();
        resolve(null);
        return;
      }
      const chunks: Buffer[] = [];
      let size = 0;
      let over = false;
      req.on('data', (c: Buffer) => {
        if (over) return;
        size += c.length;
        if (size > limit) {
          over = true;
          reply(res, 413, 'payload too large', { Connection: 'close' });
          req.destroy();
          resolve(null);
          return;
        }
        chunks.push(c);
      });
      req.on('end', () => { if (!over) resolve(Buffer.concat(chunks).toString('utf8')); });
      req.on('error', () => { if (!over) resolve(null); });
    });

  const readJson = async (req: IncomingMessage, res: ServerResponse, limit: number): Promise<unknown> => {
    const text = await readBody(req, res, limit);
    if (text === null) return undefined;
    try {
      return JSON.parse(text);
    } catch {
      reply(res, 400, { error: 'invalid JSON' });
      return undefined;
    }
  };

  function attachStream(res: ServerResponse): void {
    if (stream) {
      const old = stream;
      stream = null;
      try { send(old, { type: 'replaced' }); } catch { /* gone */ }
      old.end();
    }
    res.writeHead(200, {
      'Content-Type': 'application/x-ndjson; charset=utf-8',
      'Cache-Control': 'no-store',
      'X-Content-Type-Options': 'nosniff',
    });
    stream = res;
    send(res, { type: 'ping' });
    res.on('close', () => {
      if (stream !== res) return;
      stream = null;
      failAll({ code: 'not_connected', message: 'The viewer stream closed before the call finished. Reload the viewer page.' });
    });
  }

  async function handle(req: IncomingMessage, res: ServerResponse): Promise<void> {
    const expectedHost = `${BIND_HOST}:${port}`;
    const host = req.headers.host;
    const origin = req.headers.origin;
    const path = (req.url ?? '/').split('?')[0] ?? '/';
    const done = (status: number): void => log(`${req.method} ${path} ${status}`);
    if (host !== expectedHost || (origin !== undefined && origin !== `http://${expectedHost}`)) {
      reply(res, 403, 'forbidden');
      return done(403);
    }
    if (req.method === 'GET' && path === BRIDGE_PATHS.page) {
      res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' });
      res.end(injectToken(opts.viewerHtml, token));
      return done(200);
    }
    if (req.method === 'GET' && path !== BRIDGE_PATHS.stream) {
      reply(res, 404, 'not found');
      return done(404);
    }
    if (!authorized(req)) {
      reply(res, 401, 'unauthorized', { 'WWW-Authenticate': 'Bearer' });
      return done(401);
    }
    if (req.method === 'GET' && path === BRIDGE_PATHS.stream) {
      attachStream(res);
      return done(200);
    }
    if (req.method === 'POST' && path === BRIDGE_PATHS.hello) {
      const body = await readJson(req, res, MAX_SMALL_BYTES);
      if (body === undefined) return done(res.statusCode);
      const h = body as Partial<HelloMessage> | null;
      if (!h || typeof h !== 'object' || h.protocol !== BRIDGE_PROTOCOL) {
        reply(res, 400, { error: `protocol must be ${BRIDGE_PROTOCOL}` });
        return done(400);
      }
      helloMsg = {
        protocol: BRIDGE_PROTOCOL,
        release: typeof h.release === 'number' ? h.release : null,
        modelSetId: typeof h.modelSetId === 'string' ? h.modelSetId : null,
        models: Array.isArray(h.models) ? h.models.filter((m): m is string => typeof m === 'string') : [],
      };
      reply(res, 200, { ok: true });
      return done(200);
    }
    if (req.method === 'POST' && path === BRIDGE_PATHS.result) {
      const body = await readJson(req, res, MAX_RESULT_BYTES);
      if (body === undefined) return done(res.statusCode);
      const m = body as ResultMessage | null;
      if (!m || typeof m !== 'object' || typeof m.id !== 'number' || typeof m.ok !== 'boolean') {
        reply(res, 400, { error: 'malformed result' });
        return done(400);
      }
      const outcome: CallOutcome = m.ok ? { ok: true, result: m.result } : { ok: false, error: m.error ?? { code: 'internal', message: 'viewer sent a failure without an error' } };
      if (!settle(m.id, outcome)) {
        reply(res, 404, { error: 'unknown or expired call id' });
        return done(404);
      }
      reply(res, 200, { ok: true });
      return done(200);
    }
    const known = path === BRIDGE_PATHS.stream || path === BRIDGE_PATHS.hello || path === BRIDGE_PATHS.result;
    reply(res, known ? 405 : 404, known ? 'method not allowed' : 'not found');
    done(known ? 405 : 404);
  }

  const server: Server = createServer((req, res) => {
    handle(req, res).catch((e: unknown) => {
      log(`error ${e instanceof Error ? e.message : String(e)}`);
      if (!res.headersSent) reply(res, 500, 'internal error');
      else res.end();
    });
  });

  const bridge: Bridge = {
    token,
    get port() { return port; },
    get url() { return `http://${BIND_HOST}:${port}/`; },
    start() {
      return new Promise((resolve, reject) => {
        server.once('error', reject);
        server.listen(port, BIND_HOST, () => {
          server.off('error', reject);
          port = (server.address() as AddressInfo).port;
          pinger = setInterval(() => { if (stream) send(stream, { type: 'ping' }); }, pingMs);
          (pinger as unknown as { unref(): void }).unref();
          resolve();
        });
      });
    },
    call(tool, args) {
      if (!stream) {
        return Promise.resolve({
          ok: false,
          error: { code: 'not_connected', message: 'No viewer is attached. Open the viewer page in the browser (the xray-mcp server prints its URL on stderr) and keep it open.' },
        });
      }
      const id = nextId++;
      return new Promise<CallOutcome>((resolve) => {
        const timer = setTimeout(() => {
          settle(id, { ok: false, error: { code: 'timeout', message: `The viewer did not answer within ${Math.round(callTimeoutMs / 1000)} s.` } });
        }, callTimeoutMs);
        pending.set(id, { resolve, timer });
        send(stream as ServerResponse, { type: 'call', id, tool, args });
      });
    },
    connected: () => stream !== null,
    hello: () => helloMsg,
    close() {
      if (pinger) clearInterval(pinger);
      failAll({ code: 'not_connected', message: 'The server is shutting down.' });
      if (stream) { stream.end(); stream = null; }
      return new Promise((resolve) => {
        server.close(() => resolve());
        server.closeAllConnections();
      });
    },
  };
  return bridge;
}
