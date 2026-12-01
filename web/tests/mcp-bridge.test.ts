// The xray-mcp HTTP bridge, driven in-process by a fake viewer written with fetch (no browser).
import { afterEach, describe, expect, it } from 'vitest';
import { BRIDGE_PATHS, BRIDGE_PROTOCOL, TOKEN_META_NAME } from '../src/mcp/protocol';
import { injectToken, MAX_RESULT_BYTES } from '../src/mcp/server/bridge';
import { authHeaders, FakeViewer, helloBody, origin, post, rawStatus, startBridge, VIEWER_HTML, type Started } from './mcp-helpers';

const open: Started[] = [];
const viewers: FakeViewer[] = [];
afterEach(async () => {
  viewers.splice(0).forEach((v) => v.detach());
  for (const s of open.splice(0)) await s.bridge.close();
});
const start = async (extra = {}): Promise<Started> => {
  const s = await startBridge(extra);
  open.push(s);
  return s;
};
const viewerFor = (s: Started): FakeViewer => {
  const v = new FakeViewer(s.bridge);
  viewers.push(v);
  return v;
};

describe('host, origin and token', () => {
  it('rejects a wrong Host with 403, also on GET /', async () => {
    const { bridge } = await start();
    for (const host of ['localhost:' + bridge.port, '127.0.0.1', '127.0.0.1:1', 'evil.example']) {
      expect(await rawStatus(bridge.port, '/', { Host: host }), host).toBe(403);
      expect(await rawStatus(bridge.port, '/agent/hello', { Host: host, Authorization: `Bearer ${bridge.token}` }, 'POST'), host).toBe(403);
    }
  });

  it('rejects a wrong or foreign Origin with 403; the exact origin passes', async () => {
    const { bridge } = await start();
    for (const o of ['http://localhost:' + bridge.port, 'http://evil.example', 'null', 'https://127.0.0.1:' + bridge.port, `http://127.0.0.1:${bridge.port}/`]) {
      expect(await rawStatus(bridge.port, '/', { Host: `127.0.0.1:${bridge.port}`, Origin: o }), o).toBe(403);
    }
    expect(await rawStatus(bridge.port, '/', { Host: `127.0.0.1:${bridge.port}`, Origin: origin(bridge) })).toBe(200);
    expect(await rawStatus(bridge.port, '/', { Host: `127.0.0.1:${bridge.port}` })).toBe(200);
    expect((await post(bridge, BRIDGE_PATHS.hello, helloBody, { ...authHeaders(bridge), Origin: 'http://evil.example' })).status).toBe(403);
  });

  it('needs the bearer token on every path but GET /', async () => {
    const { bridge } = await start();
    const url = origin(bridge);
    expect((await fetch(url + BRIDGE_PATHS.stream)).status).toBe(401);
    expect((await fetch(url + BRIDGE_PATHS.stream, { headers: { Authorization: 'Bearer nope' } })).status).toBe(401);
    expect((await fetch(url + BRIDGE_PATHS.stream, { headers: { Authorization: `Basic ${bridge.token}` } })).status).toBe(401);
    expect((await post(bridge, BRIDGE_PATHS.hello, helloBody, {})).status).toBe(401);
    expect((await post(bridge, BRIDGE_PATHS.result, { id: 1, ok: true, result: 1 }, { Authorization: 'Bearer ' + 'x'.repeat(32) })).status).toBe(401);
    expect((await post(bridge, BRIDGE_PATHS.hello, helloBody)).status).toBe(200);
    expect(bridge.hello()?.modelSetId).toBe('set-1');
  });

  it('serves 404 for any other GET, sets no CORS headers, and answers an OPTIONS preflight without CORS', async () => {
    const { bridge } = await start();
    const url = origin(bridge);
    expect((await fetch(url + '/favicon.ico')).status).toBe(404);
    expect((await fetch(url + '/agent/other', { headers: authHeaders(bridge) })).status).toBe(404);
    expect((await fetch(url + BRIDGE_PATHS.hello, { headers: authHeaders(bridge) })).status).toBe(404);
    expect((await fetch(url + BRIDGE_PATHS.result, { method: 'PUT', headers: authHeaders(bridge) })).status).toBe(405);
    const pre = await fetch(url + BRIDGE_PATHS.result, { method: 'OPTIONS', headers: { Origin: url, 'Access-Control-Request-Method': 'POST' } });
    for (const r of [pre, await fetch(url + '/'), await fetch(url + '/nope')]) {
      for (const [k] of r.headers) expect(k.toLowerCase().startsWith('access-control-')).toBe(false);
    }
  });

  it('rejects malformed bodies', async () => {
    const { bridge } = await start();
    expect((await post(bridge, BRIDGE_PATHS.hello, '{nope')).status).toBe(400);
    expect((await post(bridge, BRIDGE_PATHS.hello, { protocol: 'other/9' })).status).toBe(400);
    expect((await post(bridge, BRIDGE_PATHS.result, { nothing: true })).status).toBe(400);
    expect((await post(bridge, BRIDGE_PATHS.result, { id: 99, ok: true, result: 1 })).status).toBe(404);
  });

  it('limits the result body to 20 MB', async () => {
    const { bridge } = await start();
    expect(MAX_RESULT_BYTES).toBe(20 * 1024 * 1024);
    const big = JSON.stringify({ id: 1, ok: true, result: 'x'.repeat(MAX_RESULT_BYTES + 10) });
    let status = 0;
    try { status = (await post(bridge, BRIDGE_PATHS.result, big)).status; } catch { status = 413; /* connection cut after the 413 */ }
    expect(status).toBe(413);
    // a 2 MB screenshot-sized result is fine (reaches the id lookup: 404 here as nothing is pending)
    expect((await post(bridge, BRIDGE_PATHS.result, { id: 1, ok: true, result: 'x'.repeat(2_000_000) })).status).toBe(404);
  });
});

describe('the served page', () => {
  it('injects the meta tag right after <head>, with no-store, and leaves the rest alone', async () => {
    const { bridge } = await start();
    const r = await fetch(origin(bridge) + '/');
    expect(r.status).toBe(200);
    expect(r.headers.get('cache-control')).toBe('no-store');
    expect(r.headers.get('content-type')).toContain('text/html');
    const html = await r.text();
    const meta = `<meta name="${TOKEN_META_NAME}" content="${bridge.token}">`;
    expect(html).toBe(VIEWER_HTML.replace('<head lang="en">', `<head lang="en">${meta}`));
    expect(bridge.token).toMatch(/^[0-9a-f]{32}$/);
  });

  it('injectToken copes with a page without <head> and with $ patterns', () => {
    expect(injectToken('<body>$&</body>', 'T')).toBe('<head><meta name="xray-agent" content="T"></head><body>$&</body>');
    expect(injectToken('<HEAD><title>$1</title>', 'T')).toBe('<HEAD><meta name="xray-agent" content="T"><title>$1</title>');
  });

  it('puts the token in no header and no log line', async () => {
    const { bridge, log } = await start({ pingMs: 20 });
    const v = viewerFor({ bridge, log });
    const responses = [
      await fetch(origin(bridge) + '/'),
      await fetch(origin(bridge) + BRIDGE_PATHS.stream, { headers: { Authorization: 'Bearer wrong' } }),
      await post(bridge, BRIDGE_PATHS.hello, helloBody),
      await post(bridge, BRIDGE_PATHS.result, { id: 5, ok: true, result: null }),
    ];
    await v.attach();
    v.answer = (m) => ({ id: m.id, ok: true, result: {} });
    await bridge.call('model_info', {});
    for (const r of responses) for (const [k, val] of r.headers) expect(`${k}: ${val}`).not.toContain(bridge.token);
    expect(log.length).toBeGreaterThan(3);
    for (const l of log) expect(l).not.toContain(bridge.token);
    expect(bridge.url).not.toContain(bridge.token);
  });
});

describe('stream and calls', () => {
  it('answers not_connected at once with no stream', async () => {
    const { bridge } = await start();
    const t0 = Date.now();
    const o = await bridge.call('model_info', {});
    expect(Date.now() - t0).toBeLessThan(500);
    expect(o).toMatchObject({ ok: false, error: { code: 'not_connected' } });
    if (!o.ok) expect(o.error.message).toContain('browser');
  });

  it('pings on the stream every pingMs', async () => {
    const s = await start({ pingMs: 30 });
    const v = viewerFor(s);
    await v.attach();
    await new Promise((r) => setTimeout(r, 200));
    expect(v.lines.filter((m) => m.type === 'ping').length).toBeGreaterThanOrEqual(3);
    expect(s.bridge.connected()).toBe(true);
  });

  it('replaces an older stream with {"type":"replaced"} and sends calls to the newer', async () => {
    const s = await start();
    const old = viewerFor(s);
    const fresh = viewerFor(s);
    await old.attach();
    await fresh.attach();
    await old.waitFor((m) => m.type === 'replaced');
    await old.closed;
    fresh.answer = (m) => ({ id: m.id, ok: true, result: { who: 'fresh' } });
    const o = await s.bridge.call('model_info', {});
    expect(o).toEqual({ ok: true, result: { who: 'fresh' } });
    expect(old.lines.some((m) => m.type === 'call')).toBe(false);
    expect(fresh.lines.some((m) => m.type === 'replaced')).toBe(false);
    expect(s.bridge.connected()).toBe(true);
  });

  it('round-trips a call with increasing integer ids, and maps an error result', async () => {
    const s = await start();
    const v = viewerFor(s);
    await v.attach();
    v.answer = (m) =>
      m.tool === 'query'
        ? { id: m.id, ok: true, result: { count: 1, globalIds: ['g1'], truncated: false } }
        : { id: m.id, ok: false, error: { code: 'busy', message: 'a script is playing' } };
    const a = await s.bridge.call('query', { criteria: 'class IfcWall' });
    const b = await s.bridge.call('script_stop', { say: 'x' });
    expect(a).toEqual({ ok: true, result: { count: 1, globalIds: ['g1'], truncated: false } });
    expect(b).toEqual({ ok: false, error: { code: 'busy', message: 'a script is playing' } });
    const calls = v.lines.filter((m) => m.type === 'call') as Array<{ id: number; tool: string; args: unknown }>;
    expect(calls.map((c) => c.id)).toEqual([1, 2]);
    expect(calls[0]).toMatchObject({ tool: 'query', args: { criteria: 'class IfcWall' } });
  });

  it('times out when the viewer does not answer, and ignores a late result', async () => {
    const s = await start({ callTimeoutMs: 80 });
    const v = viewerFor(s);
    await v.attach();
    const o = await s.bridge.call('model_info', {});
    expect(o).toMatchObject({ ok: false, error: { code: 'timeout' } });
    const call = v.lines.find((m) => m.type === 'call') as { id: number };
    expect((await post(s.bridge, BRIDGE_PATHS.result, { id: call.id, ok: true, result: {} })).status).toBe(404);
  });

  it('fails pending calls with not_connected when the viewer stream closes', async () => {
    const s = await start();
    const v = viewerFor(s);
    await v.attach();
    const p = s.bridge.call('model_info', {});
    await v.waitFor((m) => m.type === 'call');
    v.detach();
    expect(await p).toMatchObject({ ok: false, error: { code: 'not_connected' } });
    await new Promise((r) => setTimeout(r, 50));
    expect(s.bridge.connected()).toBe(false);
  });

  it('carries a large screenshot result', async () => {
    const s = await start();
    const v = viewerFor(s);
    await v.attach();
    const data = 'A'.repeat(3_000_000);
    v.answer = (m) => ({ id: m.id, ok: true, result: { mimeType: 'image/png', data, width: 1, height: 1 } });
    const o = await s.bridge.call('screenshot', { say: 'look' });
    expect(o.ok && (o.result as { data: string }).data.length).toBe(data.length);
  });

  it('accepts a hello with the protocol tag', async () => {
    const s = await start();
    expect(s.bridge.hello()).toBeNull();
    expect((await post(s.bridge, BRIDGE_PATHS.hello, { protocol: BRIDGE_PROTOCOL, release: null, modelSetId: null, models: [] })).status).toBe(200);
    expect(s.bridge.hello()).toEqual({ protocol: BRIDGE_PROTOCOL, release: null, modelSetId: null, models: [] });
  });
});
