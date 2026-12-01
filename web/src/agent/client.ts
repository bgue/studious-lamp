// The transport of the agent bridge (docs/design/agent-mcp.md sections 3 and 4): POST hello, one long fetch stream of NDJSON
// lines down, POST results up. The pairing token lives in this module only: it is read once from <meta name="xray-agent">, the
// element is removed at once, and the token goes into an Authorization header and nowhere else (never the URL, storage, the
// ledger or an export).

import { BRIDGE_PATHS, BRIDGE_PROTOCOL, TOKEN_META_NAME } from '../mcp/protocol';
import type { BridgeError, HelloMessage, ResultMessage, StreamMessage, ToolName } from '../mcp/protocol';

let token: string | null = null;

/** Read the token from the meta element and remove the element first. Returns false when there is none (or it was taken already). */
export function takeToken(doc: Document = document): boolean {
  const metas = Array.from(doc.querySelectorAll(`meta[name="${TOKEN_META_NAME}"]`));
  let found: string | null = null;
  for (const m of metas) {
    const c = m.getAttribute('content');
    m.remove();
    if (found === null && c) found = c;
  }
  if (found !== null) token = found;
  return token !== null;
}

export function hasToken(): boolean {
  return token !== null;
}

/** The viewer release from the release meta, or null. */
export function releaseFromMeta(doc: Document = document): number | null {
  const c = doc.querySelector('meta[name="xray-release"]')?.getAttribute('content');
  const n = c ? parseInt(c, 10) : NaN;
  return Number.isFinite(n) ? n : null;
}

export interface CallHandler {
  call(tool: string, args: unknown): Promise<{ ok: true; result: unknown } | { ok: false; error: BridgeError }>;
}

export interface ClientOptions {
  origin: string;
  hello(): HelloMessage;
  handler: CallHandler;
  onConnected(on: boolean): void;
  onReplaced?(): void;
  fetch?: typeof fetch;
  sleep?(ms: number): Promise<void>;
  /** Back-off in ms for the n-th failed attempt (0-based). */
  backoff?(n: number): number;
  /** No byte on the stream for this long: reconnect. The server pings every 15 s. */
  idleMs?: number;
}

export const defaultBackoff = (n: number): number => Math.min(15_000, 500 * 2 ** n);

export class BridgeClient {
  private stopped = false;
  private replaced = false;
  private connected = false;
  private ctl: AbortController | null = null;
  private readonly f: typeof fetch;
  private readonly sleep: (ms: number) => Promise<void>;
  private loop: Promise<void> | null = null;
  private lastHello = '';

  constructor(private readonly o: ClientOptions) {
    this.f = o.fetch ?? ((...a) => fetch(...a));
    this.sleep = o.sleep ?? ((ms) => new Promise((r) => setTimeout(r, ms)));
  }

  get isConnected(): boolean {
    return this.connected;
  }

  get isReplaced(): boolean {
    return this.replaced;
  }

  start(): Promise<void> {
    if (!this.loop) this.loop = this.run();
    return this.loop;
  }

  stop(): void {
    this.stopped = true;
    this.ctl?.abort();
  }

  /** The model set changed: tell the server (best effort). */
  async sendHello(): Promise<void> {
    if (!this.connected) return; // the next connect sends the current state
    try {
      await this.sendHelloNow();
    } catch {
      /* the stream loop notices a dead server */
    }
  }

  private async sendHelloNow(): Promise<void> {
    const h = this.o.hello();
    this.lastHello = JSON.stringify(h);
    await this.post(BRIDGE_PATHS.hello, h);
  }

  private headers(): Record<string, string> {
    return { Authorization: `Bearer ${token ?? ''}`, 'Content-Type': 'application/json' };
  }

  private async post(path: string, body: unknown): Promise<Response> {
    const r = await this.f(this.o.origin + path, { method: 'POST', headers: this.headers(), body: JSON.stringify(body), cache: 'no-store' });
    if (r.status === 401 || r.status === 403) {
      this.stopped = true; // the token is not (or no longer) valid: nothing to retry
      throw new Error(`The bridge refused the pairing (${r.status}).`);
    }
    if (!r.ok) throw new Error(`The bridge answered ${r.status}.`);
    return r;
  }

  private setConnected(on: boolean): void {
    if (this.connected === on) return;
    this.connected = on;
    this.o.onConnected(on);
  }

  private async run(): Promise<void> {
    let attempt = 0;
    const backoff = this.o.backoff ?? defaultBackoff;
    while (!this.stopped && !this.replaced) {
      try {
        await this.sendHelloNow();
        await this.stream(() => {
          attempt = 0;
        });
      } catch {
        /* fall through to the back-off */
      }
      this.setConnected(false);
      if (this.stopped || this.replaced) break;
      await this.sleep(backoff(attempt++));
    }
    this.setConnected(false);
  }

  private async stream(onOpen: () => void): Promise<void> {
    const ctl = new AbortController();
    this.ctl = ctl;
    const r = await this.f(this.o.origin + BRIDGE_PATHS.stream, { headers: { Authorization: `Bearer ${token ?? ''}` }, cache: 'no-store', signal: ctl.signal });
    if (r.status === 401 || r.status === 403) {
      this.stopped = true;
      throw new Error('The bridge refused the pairing.');
    }
    if (!r.ok || !r.body) throw new Error(`The stream answered ${r.status}.`);
    onOpen();
    this.setConnected(true);
    // A model that loaded between hello and the open stream (the page is still starting): say so.
    if (JSON.stringify(this.o.hello()) !== this.lastHello) void this.sendHello();
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    const idle = this.o.idleMs ?? 45_000;
    let buf = '';
    let timer: ReturnType<typeof setTimeout> | undefined;
    const arm = (): void => {
      if (timer) clearTimeout(timer);
      timer = setTimeout(() => ctl.abort(), idle);
    };
    arm();
    try {
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        arm();
        buf += dec.decode(value, { stream: true });
        let nl: number;
        while ((nl = buf.indexOf('\n')) >= 0) {
          const line = buf.slice(0, nl).trim();
          buf = buf.slice(nl + 1);
          if (line) this.onLine(line, ctl);
          if (this.replaced) return;
        }
      }
    } finally {
      if (timer) clearTimeout(timer);
      try {
        ctl.abort();
      } catch {
        /* closed */
      }
    }
  }

  private onLine(line: string, ctl: AbortController): void {
    let m: StreamMessage;
    try {
      m = JSON.parse(line) as StreamMessage;
    } catch {
      return;
    }
    if (m.type === 'replaced') {
      this.replaced = true;
      ctl.abort();
      this.o.onReplaced?.();
    } else if (m.type === 'call') {
      void this.answer(m.id, m.tool, m.args);
    }
  }

  private async answer(id: number, tool: ToolName, args: unknown): Promise<void> {
    const r = await this.o.handler.call(tool, args);
    const msg: ResultMessage = r.ok ? { id, ok: true, result: r.result } : { id, ok: false, error: r.error };
    for (let i = 0; i < 2; i++) {
      try {
        await this.post(BRIDGE_PATHS.result, msg);
        return;
      } catch {
        if (this.stopped) return;
      }
    }
  }
}

/** Origin of the page (the bridge is same-origin). */
export const bridgeOrigin = (): string => location.origin;

export { BRIDGE_PROTOCOL };
