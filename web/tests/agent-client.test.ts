import { describe, expect, it } from 'vitest';
import { BridgeClient, defaultBackoff, hasToken, releaseFromMeta, takeToken } from '../src/agent/client';
import type { HelloMessage } from '../src/mcp/protocol';

function fakeDoc(metas: Array<{ name: string; content: string }>): { doc: Document; left: () => number } {
  const live = metas.map((m) => ({ ...m, removed: false }));
  const el = (m: (typeof live)[number]): unknown => ({ getAttribute: (n: string) => (n === 'content' ? m.content : m.name), remove: () => { m.removed = true; } });
  const doc = {
    querySelectorAll: (sel: string) => live.filter((m) => !m.removed && sel.includes(`"${m.name}"`)).map(el),
    querySelector: (sel: string) => { const m = live.find((x) => !x.removed && sel.includes(`"${x.name}"`)); return m ? el(m) : null; },
  } as unknown as Document;
  return { doc, left: () => live.filter((m) => !m.removed).length };
}

describe('agent client: token', () => {
  it('reads the token and removes the meta element', () => {
    const { doc, left } = fakeDoc([{ name: 'xray-agent', content: 'tok123' }, { name: 'xray-release', content: '36' }]);
    expect(hasToken()).toBe(false);
    expect(takeToken(doc)).toBe(true);
    expect(left()).toBe(1);
    expect(releaseFromMeta(doc)).toBe(36);
    expect(takeToken(doc)).toBe(true); // kept in the module
  });
});

const enc = new TextEncoder();
function streamOf(lines: string[], endOpen = false): Response {
  let i = 0;
  const body = new ReadableStream<Uint8Array>({
    pull(c) {
      if (i < lines.length) c.enqueue(enc.encode(lines[i++] + '\n'));
      else if (!endOpen) c.close();
    },
  });
  return new Response(body, { status: 200 });
}

describe('agent client: transport', () => {
  const hello = (): HelloMessage => ({ protocol: 'xray-agent-bridge/1', release: 1, modelSetId: null, models: ['building'] });

  it('hello, stream, call, result with the bearer header; stops on replaced', async () => {
    takeToken(fakeDoc([{ name: 'xray-agent', content: 'secret-token' }]).doc);
    const posts: Array<{ url: string; auth: string | null; body: unknown }> = [];
    const gets: string[] = [];
    let streams = 0;
    const f = (async (url: string, init?: RequestInit) => {
      const auth = (init?.headers as Record<string, string>)?.['Authorization'] ?? null;
      if (init?.method === 'POST') {
        posts.push({ url, auth, body: JSON.parse(init.body as string) });
        return new Response('{}', { status: 200 });
      }
      gets.push(url);
      streams++;
      return streams === 1 ? streamOf([JSON.stringify({ type: 'ping' }), JSON.stringify({ type: 'call', id: 7, tool: 'model_info', args: {} })]) : streamOf([JSON.stringify({ type: 'replaced' })]);
    }) as unknown as typeof fetch;
    const states: boolean[] = [];
    let replaced = false;
    const c = new BridgeClient({
      origin: 'http://127.0.0.1:7811',
      hello,
      handler: { call: async (tool) => ({ ok: true, result: { tool } }) },
      onConnected: (on) => states.push(on),
      onReplaced: () => { replaced = true; },
      fetch: f,
      sleep: async () => undefined,
    });
    await c.start();
    expect(replaced).toBe(true);
    expect(c.isReplaced).toBe(true);
    expect(streams).toBe(2); // the first stream ended: reconnected once, then replaced stops it
    expect(posts.filter((p) => p.url.endsWith('/agent/hello')).length).toBe(2);
    const res = posts.find((p) => p.url.endsWith('/agent/result'))!;
    expect(res.body).toEqual({ id: 7, ok: true, result: { tool: 'model_info' } });
    expect(posts.every((p) => p.auth === 'Bearer secret-token')).toBe(true);
    expect([...gets, ...posts.map((p) => p.url)].some((u) => u.includes('secret-token'))).toBe(false);
    expect(states).toEqual([true, false, true, false]);
  });

  it('backs off when the server is down and stops on a refused pairing', async () => {
    const waits: number[] = [];
    let n = 0;
    const f = (async () => {
      n++;
      if (n <= 3) throw new Error('down');
      return new Response('no', { status: 401 });
    }) as unknown as typeof fetch;
    const c = new BridgeClient({ origin: 'http://x', hello, handler: { call: async () => ({ ok: true, result: null }) }, onConnected: () => undefined, fetch: f, sleep: async (ms) => { waits.push(ms); } });
    await c.start();
    expect(waits).toEqual([defaultBackoff(0), defaultBackoff(1), defaultBackoff(2)]);
    expect(n).toBe(4);
  });
});
