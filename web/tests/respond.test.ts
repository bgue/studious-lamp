// Pages that send their updates back (src/respond, tools/xray/responses.mjs): off until `xray responses add` is used, one exact address in the policy of
// the page, the checks of the endpoint, the chained register, and what is handed to the import. The page itself is tested by bench/smoke-respond.mjs.
import { createHash } from 'node:crypto';
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, utimesSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { modelIfc } from './ifcsave-helpers';
import { readZip } from '../src/bcf/zip';
import { parseUpdates } from '../src/issues/updates';
import { sendAddress } from '../src/respond/enable';
import { RESPOND_HASH, RESPOND_JS, RESPOND_SOURCES } from '../src/respond/page.gen';
import { STATEMENT } from '../src/respond/format';
import { nextLine, readLines, FIRST } from '../src/respond/office';
import { contentSecurityPolicy } from '../src/issues/overheadGps';
// @ts-expect-error plain .mjs without types
import { run, ensureBundle } from '../tools/xray.mjs';
// @ts-expect-error plain .mjs without types
import { Register, createEndpoint, runResponses, serve } from '../tools/xray/responses.mjs';

vi.setConfig({ testTimeout: 120000, hookTimeout: 120000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-respond-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));
const at = (...n: string[]): string => join(dir, ...n);
const sha = (b: string | Uint8Array): string => createHash('sha256').update(b).digest('hex');
let lib: any, plain = '';
let clock = Date.parse('2027-01-11T09:00:00Z');
const now = (): number => clock;
const cli = async (...argv: string[]): Promise<{ code: number; out: string; err: string }> => {
  let out = '', err = '';
  const code = (await runResponses(argv, { out: (s: string) => (out += `${s}\n`), err: (s: string) => (err += `${s}\n`) }, () => Promise.resolve(lib), now)) as number;
  return { code, out, err };
};
beforeAll(async () => {
  lib = await import(/* @vite-ignore */ await ensureBundle());
  const code = await run(['run', 'issues.overhead', '--param', 'format=html', '--param', 'updates=true', '--param', "where=type = 'Inspection'", '--issues', join(__dirname, '../public/samples/process-plant-punch.json'), '--out', at('page.html'), modelIfc('Process-Plant.ifc')], { out: () => undefined, err: () => undefined });
  expect(code).toBe(0);
  plain = readFileSync(at('page.html'), 'utf8');
});

const b64 = (b: Uint8Array): string => btoa(String.fromCharCode(...b));
const uuid = (n: number): string => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;
const jpeg = (n: number, size = 200): Uint8Array => { const b = new Uint8Array(size).fill(n); b.set([0xff, 0xd8, 0xff]); b.set([0xff, 0xd9], size - 2); return b; };
const refOf = (id: number, b: Uint8Array): Record<string, unknown> => ({ id: uuid(id), taken: '2027-01-11T08:58:00.000Z', sha256: sha(b), bytes: b.length });

/** A register with one page, and what a page would send. */
function setup(name: string, o: Record<string, unknown> = {}, limits: Record<string, number> = {}) {
  const page = at(`${name}.html`);
  writeFileSync(page, plain);
  const reg = new Register(lib, at(name), now);
  const release = reg.addPage(page, { to: 'https://office.example.com/xray/', signoff: 'initials+selfie', days: 90, selfieDays: 30, ...o }).release as string;
  const html = readFileSync(page, 'utf8');
  const cfg = JSON.parse(/window\.XR_CONFIG=(\{[^;]*?\});/.exec(html)![1]!) as { token: string; to: string };
  const issues = reg.facts(release).issues as Array<{ key: string; guid: string; n: number }>;
  const endpoint = createEndpoint(reg, { limits });
  const update = (i: number, extra: Record<string, unknown> = {}): Record<string, unknown> => { const x = issues[i]!, [source, externalId] = x.key.split(/:(.*)/); return { key: x.key, source, externalId, guid: x.guid, n: x.n, status: 'done', at: '2027-01-11T08:59:00.000Z', ...extra }; };
  const words = (id: number, extra: Record<string, unknown> = {}): Record<string, unknown> => ({ format: 'xray-response/1', id: uuid(id), release, sent: new Date(clock).toISOString(), updates: [update(0)], signoff: { initials: 'JM', statement: STATEMENT }, token: cfg.token, ...extra });
  const post = (body: unknown, r = release): { status: number; reply: any } => endpoint({ method: 'POST', path: `/xray/r/${r}`, body: typeof body === 'string' ? body : JSON.stringify(body) });
  return { reg, release, html, cfg, update, words, post, endpoint };
}

describe('a page can send only when it was given an address', () => {
  it('the script in the page is up to date: run `npm run field` after changing a source of it', () => {
    const h = createHash('sha256');
    for (const s of RESPOND_SOURCES) { h.update(s); h.update('\0'); h.update(readFileSync(resolve(__dirname, '..', s))); h.update('\0'); }
    expect(h.digest('hex').slice(0, 16)).toBe(RESPOND_HASH);
    expect(RESPOND_JS).not.toMatch(/<\/script|<!--/i);
    expect(RESPOND_JS).not.toMatch(/XMLHttpRequest|sendBeacon|WebSocket|geolocation/);
    expect(RESPOND_JS.match(/\bfetch\(/g)).toHaveLength(1);
  });
  it('a page as it is exported has no way to send', () => {
    expect(plain).toContain("connect-src 'none'");
    expect(plain).not.toMatch(/XR_CONFIG=|id="xr-send"|\bfetch\(/);
    expect(contentSecurityPolicy()).toContain("connect-src 'none'");
  });
  it('gets that one address and nothing else; the token is outside the data of the page', async () => {
    const { html, cfg, release, reg } = setup('one');
    expect(release).toBe('R-0001');
    expect(/connect-src ([^;]*);/.exec(html)![1]).toBe('https://office.example.com/xray/r/R-0001');
    expect(html.replace(/connect-src [^;]*;/, '')).toContain(plain.replace(/connect-src [^;]*;/, '').slice(0, 5000));
    expect(cfg.token).toMatch(/^[\w-]{43}$/);
    expect(html.split(cfg.token)).toHaveLength(2);
    expect(readFileSync(at('one', 'register.jsonl'), 'utf8') + readFileSync(at('one', 'releases', 'R-0001.json'), 'utf8')).not.toContain(cfg.token);
    expect(reg.read().lines[0].sha256).toBe(sha(html));
    await run(['extract', at('one.html'), '--out', at('x')], { out: () => undefined, err: () => undefined });
    expect(readFileSync(at('x', 'issues.json'), 'utf8')).not.toMatch(new RegExp(`${cfg.token}|office\\.example`));
    // and it is not given another one
    expect(() => reg.addPage(at('one.html'), { to: 'https://b.example', signoff: 'none', days: 1, selfieDays: 1 })).toThrow(/can send already/);
  });
  it('takes only a safe address', () => {
    expect(sendAddress('http://localhost:8787', 'R-0001')).toBe('http://localhost:8787/r/R-0001');
    for (const a of ['http://office.example.com', 'https://u:p@h.com', 'https://h.com/?token=1', 'https://h.com/a;b', "https://h.com/a'b", 'ftp://h.com', 'office', 'javascript:alert(1)']) expect(() => sendAddress(a, 'R-0001')).toThrow();
  });
  it('leaves other files as they are', async () => {
    writeFileSync(at('other.html'), '<html><body>hello</body></html>');
    const r = await cli('add', at('other.html'), '--register', at('none'), '--to', 'https://h.example');
    expect(r.code).toBe(3);
    expect(r.err).toMatch(/other\.html is as it was: it is not an issue page/);
    expect(readFileSync(at('other.html'), 'utf8')).toBe('<html><body>hello</body></html>');
    writeFileSync(at('empty.html'), plain.replace(/(<script\b[^>]*id="xray-issues"[^>]*>)[\s\S]*?<\/script>/, '$1{"page":{},"issues":[]}</script>'));
    expect((await cli('add', at('empty.html'), '--register', at('none'), '--to', 'https://h.example')).err).toMatch(/it has no issues/);
  });
});

describe('the endpoint', () => {
  it('stores the words, then the pictures that were announced; a repeat is stored once', () => {
    const { words, post, update, reg, cfg } = setup('store');
    const a = jpeg(1), face = jpeg(2);
    const m = words(1, { updates: [update(0, { status: 'constrained', reason: 'material', note: '=1+1', photos: [refOf(11, a)] }), update(1)], signoff: { initials: 'JM', statement: STATEMENT, selfie: refOf(12, face) } });
    const first = post(m);
    expect(first).toMatchObject({ status: 200, reply: { ok: true, received: '2027-01-11T09:00:00.000Z', missing: [uuid(11), uuid(12)] } });
    expect(post(m)).toEqual(first);
    const pic = (id: number, b: Uint8Array): unknown => ({ format: 'xray-response-picture/1', response: uuid(1), picture: uuid(id), data: b64(b), token: cfg.token });
    expect(post(pic(13, a)).reply.message).toMatch(/nobody announced/);
    expect(post(pic(11, jpeg(3))).reply.message).toMatch(/not the picture that was announced/);
    expect(post(pic(11, a)).reply.missing).toEqual([uuid(12)]);
    expect(post(pic(12, face)).reply.missing).toEqual([]);
    expect(reg.read().lines.map((l: any) => l.kind)).toEqual(['release', 'response']);
    const csv = readFileSync(at('store', 'responses.csv'), 'utf8');
    expect(csv.trim().split('\r\n')).toHaveLength(3);
    expect(csv).toContain("'=1+1");
    expect(csv).toContain(`${uuid(11)}.jpg`);
    // who signed is in the response only, so it can be deleted
    expect(csv + readFileSync(at('store', 'register.jsonl'), 'utf8')).not.toMatch(new RegExp(`JM|${uuid(12)}`));
    // and the token is stored nowhere
    const files = (d: string): string[] => readdirSync(d).flatMap((n) => (statSync(join(d, n)).isDirectory() ? files(join(d, n)) : [join(d, n)]));
    expect(files(at('store')).length).toBeGreaterThan(5);
    for (const f of files(at('store'))) expect(readFileSync(f, 'utf8')).not.toContain(cfg.token);
  });
  it('gives the same refusal for whatever is wrong with the token', () => {
    const { words, post, reg, release } = setup('token');
    const no = post(words(1, { token: 'x' }));
    expect(no).toEqual({ status: 403, reply: { ok: false, code: 'refused', message: 'This page can not send.' } });
    expect(post(words(1), 'R-0099')).toEqual(no);
    expect(post('not json')).toEqual(no);
    expect(post({})).toEqual(no);
    clock += 91 * 86400000;
    expect(post(words(1))).toEqual(no);
    clock -= 91 * 86400000;
    expect(post(words(1)).status).toBe(200);
    reg.locked(() => reg.append({ kind: 'revoke', release }));
    expect(post(words(2))).toEqual(no);
  });
  it('says what is wrong with an answer, without the value', () => {
    const { words, post, update } = setup('wrong');
    const big = refOf(20, jpeg(1));
    for (const [extra, why] of [
      [{ updates: [] }, /no updates/], [{ updates: [update(0, { key: 'other:x', source: 'other', externalId: 'x' })] }, /not on this page/], [{ updates: [update(0, { status: 'finished' })] }, /update 1 status: must be one of/],
      [{ updates: [update(0, { status: 'constrained' })] }, /reason/], [{ updates: [update(0), update(0)] }, /twice/], [{ updates: [update(0, { assignee: 'Zoe' })] }, /unknown key/], [{ name: 'Zoe' }, /not known/],
      [{ signoff: undefined }, /initials are missing/], [{ signoff: { initials: ' ', statement: STATEMENT } }, /initials/], [{ signoff: { initials: 'JM', statement: 'yes' } }, /another sentence/],
      [{ updates: [update(0, { photos: [{ ...big, bytes: 9e6 }] })] }, /larger than 400 KB/], [{ updates: [update(0, { photos: [big, big] })] }, /proper id/], [{ updates: [update(0, { photos: Array.from({ length: 7 }, (_, i) => refOf(30 + i, jpeg(1))) })] }, /more than 6/],
      [{ id: '../../etc' }, /proper id/], [{ release: 'R-0002' }, /another page/], [{ sent: 'today' }, /proper time/],
    ] as const) {
      const r = post(words(5, extra as Record<string, unknown>));
      expect([r.status, r.reply.code], String(why)).toEqual([422, 'invalid']);
      expect(r.reply.message).toMatch(why);
      expect(r.reply.message).not.toMatch(/Zoe/);
    }
    expect(existsSync(at('wrong', 'responses'))).toBe(false);
  });
  it('takes a picture only when it is a JPEG', () => {
    const { words, post, update, cfg } = setup('jpeg');
    const svg = new TextEncoder().encode('<svg onload=alert(1)>');
    expect(post(words(1, { updates: [update(0, { photos: [refOf(11, svg)] })] })).status).toBe(200);
    expect(post({ format: 'xray-response-picture/1', response: uuid(1), picture: uuid(11), data: b64(svg), token: cfg.token }).reply.message).toMatch(/not a JPEG/);
  });
  it('sets aside what is more than usual, and slows down a flood', () => {
    const a = setup('many', {}, { aside: 2 });
    for (let i = 1; i <= 3; i++) expect(a.post(a.words(i)).status).toBe(200);
    expect([...a.reg.read().responses.values()].map((x: any) => !!x.aside)).toEqual([false, false, true]);
    const b = setup('flood', {}, { perMinute: 2 });
    expect([1, 2, 3].map((i) => b.post(b.words(i)).status)).toEqual([200, 200, 429]);
    clock += 60000;
    expect(b.post(b.words(4)).status).toBe(200);
  });
  it('over http: any origin, no reading, a size limit', async () => {
    const { words, endpoint, release } = setup('http');
    const server = serve(endpoint);
    await new Promise<void>((ok) => server.listen(0, '127.0.0.1', ok));
    const url = `http://127.0.0.1:${server.address().port}/r/${release}`;
    const r = await fetch(url, { method: 'POST', body: JSON.stringify(words(1)) });
    expect([r.status, r.headers.get('access-control-allow-origin'), ((await r.json()) as { ok: boolean }).ok]).toEqual([200, '*', true]);
    expect((await fetch(url)).status).toBe(405);
    expect((await fetch(url.replace('/r/', '/x/'), { method: 'POST', body: '' })).status).toBe(404);
    const big = await fetch(url, { method: 'POST', body: 'x'.repeat(700 * 1024) }).then((x) => x.status, () => 413);
    expect(big).toBe(413);
    server.closeAllConnections();
    await new Promise((ok) => server.close(ok));
  });
});

describe('the register', () => {
  it('finds a line that was changed, removed or cut off', () => {
    const a = nextLine({ at: 't', kind: 'x' }, 0, FIRST), b = nextLine({ at: 't', kind: 'y' }, 1, sha(a)), c = nextLine({ at: 't', kind: 'z' }, 2, sha(b));
    expect(readLines(`${a}\n${b}\n${c}\n`)).toMatchObject({ problem: null, head: sha(c) });
    expect(readLines(`${a}\n${b.replace('"y"', '"q"')}\n${c}\n`).problem).toMatch(/line 3/);
    expect(readLines(`${a}\n${c}\n`).problem).toMatch(/line 2/);
    expect(readLines(`${a}\n${b.slice(0, 20)}`).problem).toMatch(/not complete/);
  });
  it('two programs on one folder do not break the chain', () => {
    const { reg, words, post } = setup('two');
    const other = new Register(lib, at('two'), now);
    post(words(1));
    writeFileSync(at('two2.html'), plain);
    expect(other.addPage(at('two2.html'), { to: 'https://h.example', signoff: 'none', days: 1, selfieDays: 1 }).release).toBe('R-0002');
    expect(post(words(2)).status).toBe(200);
    expect(reg.read().lines).toHaveLength(4);
  });
});

describe('the office takes it in', () => {
  it('list, apply, clean, verify, revoke', async () => {
    const { words, post, update, cfg, reg, release } = setup('office');
    const a = jpeg(1), face = jpeg(2), R = ['--register', at('office')];
    post(words(1, { updates: [update(0, { status: 'notdone', at: '2027-01-11T08:00:00.000Z' }), update(1, { note: 'ok' })] }));
    post(words(3, { updates: [update(0, { photos: [refOf(11, a)], at: '2027-01-11T08:30:00.000Z' })] }));
    post(words(2, { updates: [update(0, { photos: [refOf(11, a)] })], signoff: { initials: 'KL', statement: STATEMENT, selfie: refOf(12, face) } }));
    for (const [id, b] of [[11, a], [12, face]] as const) post({ format: 'xray-response-picture/1', response: uuid(2), picture: uuid(id), data: b64(b), token: cfg.token });
    const l = await cli('list', ...R);
    expect(l.out).toMatch(/JM \(no selfie\)/);
    expect(l.out).toMatch(/3 responses waiting/);
    const j = await cli('apply', ...R, '--out', at('u.json'), '--only', uuid(1));
    expect(j.out).toMatch(/2 issues from 1 response/);
    expect(parseUpdates(readFileSync(at('u.json')))).toMatchObject({ ok: true });
    expect((await cli('list', ...R)).out).toMatch(/2 responses waiting/);
    const z = await cli('apply', ...R, '--out', at('u.bcfzip'), '--only', `${uuid(1)},${uuid(2)},${uuid(3)}`);
    expect(z.err).toMatch(/marked notdone and done; the latest is used \(done\)/);
    const names = readZip(new Uint8Array(readFileSync(at('u.bcfzip')))).map((e) => e.name);
    // one photo, though two updates carried it
    expect(names.filter((n) => n.includes(uuid(11)))).toHaveLength(1);
    expect(names.some((n) => n.includes(uuid(12)) || n.includes('selfie'))).toBe(false);
    expect((await cli('apply', ...R, '--out', at('u2.json'))).out).toMatch(/Nothing is waiting/);
    // the selfie goes after its time; the chain still holds
    const f = at('office', 'responses', release, `${uuid(2)}-selfie.jpg`);
    expect(existsSync(f)).toBe(true);
    const old = new Date(clock - 31 * 86400000);
    utimesSync(f, old, old);
    expect((await cli('clean', ...R)).out).toMatch(/1 selfie deleted/);
    expect(existsSync(f)).toBe(false);
    expect((await cli('verify', ...R)).code).toBe(0);
    writeFileSync(at('office', 'responses', release, `${uuid(1)}.json`), '{}');
    expect(await cli('verify', ...R)).toMatchObject({ code: 3, err: expect.stringMatching(/was changed/) });
    expect((await cli('revoke', release, ...R)).code).toBe(0);
    expect(reg.read().releases.get(release).revoked).toBe(true);
  });
  it('says what is missing', async () => {
    for (const [argv, why] of [[['x'], /needs add, list/], [['list'], /needs --register/], [['list', '--register', at('nope')], /no register/], [['add', at('page.html'), '--register', at('n')], /needs --to/], [['add', at('page.html'), '--register', at('n'), '--to', 'http://h.example'], /https/], [['add', 'nope.html', '--register', at('n'), '--to', 'https://h.example'], /cannot read/], [['add', at('page.html'), '--register', at('n'), '--to', 'https://h.example', '--signoff', 'blood'], /signoff is/]] as const) {
      const r = await cli(...argv);
      expect(r.code).toBe(1);
      expect(r.err).toMatch(why);
    }
    expect(existsSync(at('n'))).toBe(false);
  });
});
