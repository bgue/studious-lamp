// xray responses ... and xray serve: pages that send their updates back, and the office side that takes them in. Optional, and off until somebody uses it:
// no other command reads or writes any of this. A register is a folder:
//   register.jsonl            one line for each release, response and decision, each with the hash of the line before it (src/respond/office.ts)
//   releases/R-0001.json      the issues on the page of a release (what may be answered)
//   responses/R-0001/<id>.json, <picture>.jpg, <id>-selfie.jpg        what came in; these can be deleted without breaking the chain
//   responses.csv, responses.jsonl                                    one row for each update
// Plain Node (http, fs, crypto). The endpoint is a function of a request (`createEndpoint`), so it can run behind any server.
import { createHash, randomBytes, timingSafeEqual } from 'node:crypto';
import { appendFileSync, closeSync, existsSync, mkdirSync, openSync, readFileSync, readdirSync, renameSync, rmSync, statSync, unlinkSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { basename, dirname, join, resolve } from 'node:path';

export const RESPONSES_HELP = `Usage: xray responses <command> --register DIR ...
  add <page.html|folder ...> --to https://HOST [--signoff none|initials|initials+selfie] [--days 90] [--selfie-days 30]
        gives each page a release number, a token and the address, so that it can send its updates; the folder DIR is made when it is not there
  list [--release R-0001] [--all] [--json]     what came in and waits for you (--all: also what was taken in or set aside)
  apply --out FILE.json|FILE.bcfzip [--release R-0001] [--only ID,ID]
        writes the waiting updates to a file for Issues > Import field updates (.json), or for Issues > Open BCF with the photos (.bcfzip)
  revoke R-0001                                 the page can send no more
  clean                                         delete the selfies that are past their time (the server does it too)
  verify [--head HASH]                          nothing in the register was changed or removed
xray serve --register DIR [--port 8787] [--host 127.0.0.1]
        takes in what the pages send (POST /r/<release>). It speaks http: put https in front of it (a reverse proxy or a tunnel) for phones on site.
Exit 0 done; 1 bad input; 3 failed.`;

class Bad extends Error {}
const DAY = 86400000;
const sha = (b) => createHash('sha256').update(b).digest('hex');
const plural = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
const writeWhole = (file, data) => { mkdirSync(dirname(file), { recursive: true }); const tmp = `${file}.tmp-${process.pid}`; writeFileSync(tmp, data); renameSync(tmp, file); };
const nowIso = (now) => new Date(now()).toISOString();

/** The folder. One computer writes to it; a lock file keeps two programs on it apart. */
export class Register {
  constructor(lib, dir, now = Date.now) {
    this.lib = lib; this.dir = resolve(dir); this.now = now;
    this.file = join(this.dir, 'register.jsonl');
    this.seen = null; this.issues = new Map();
  }
  exists() { return existsSync(this.file); }
  /** The lines now; read again only when the file changed. Throws when the chain does not hold. */
  read() {
    const s = existsSync(this.file) ? statSync(this.file) : null;
    const key = s ? `${s.size}:${s.mtimeMs}` : '';
    if (this.seen?.key === key) return this.seen;
    const r = this.lib.readLines(s ? readFileSync(this.file, 'utf8') : '');
    if (r.problem) throw new Error(`${this.file}: ${r.problem}`);
    const v = { key, lines: r.lines, head: r.head, releases: new Map(), responses: new Map() };
    for (const l of r.lines) {
      if (l.kind === 'release') v.releases.set(l.release, { ...l, count: 0, revoked: false });
      else if (l.kind === 'revoke') { const x = v.releases.get(l.release); if (x) x.revoked = true; }
      else if (l.kind === 'response') { v.responses.set(l.id, { ...l, applied: null }); const x = v.releases.get(l.release); if (x) x.count++; }
      else if (l.kind === 'applied') for (const id of l.responses) { const x = v.responses.get(id); if (x) x.applied = l.at; }
    }
    return (this.seen = v);
  }
  /** Run `fn` while no other program writes. A lock older than 30 seconds was left by a crash. */
  locked(fn) {
    mkdirSync(this.dir, { recursive: true });
    const lock = join(this.dir, 'register.lock');
    let fd = null;
    for (let i = 0; fd === null; i++) {
      try { fd = openSync(lock, 'wx'); } catch (e) {
        if (e.code !== 'EEXIST') throw e;
        let age = 0;
        try { age = Date.now() - statSync(lock).mtimeMs; } catch { continue; }
        if (age > 30000) { try { unlinkSync(lock); } catch { /* somebody else did */ } continue; }
        if (i > 200) throw new Error(`${this.dir} is in use by another program`);
        Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 20);
      }
    }
    try { return fn(); } finally { closeSync(fd); try { unlinkSync(lock); } catch { /* gone */ } }
  }
  /** Only inside `locked`. */
  append(entry) {
    const v = this.read();
    appendFileSync(this.file, `${this.lib.nextLine({ at: nowIso(this.now), ...entry }, v.lines.length, v.head)}\n`);
    this.seen = null;
  }
  /** The facts of a release: { title, made, model, issues }. */
  facts(release) {
    let f = this.issues.get(release);
    if (!f) { f = JSON.parse(readFileSync(join(this.dir, 'releases', `${release}.json`), 'utf8')); this.issues.set(release, f); }
    return f;
  }
  path(release, name) { return join(this.dir, 'responses', release, name); }
  response(l) { const f = this.path(l.release, `${l.id}.json`); return existsSync(f) ? JSON.parse(readFileSync(f, 'utf8')).response : null; }
  /** The pictures of a response that have not come. */
  missing(r) { return this.lib.picturesOf(r).filter(({ ref, selfie }) => !existsSync(this.path(r.release, selfie ? `${r.id}-selfie.jpg` : `${ref.id}.jpg`))).map((x) => x.ref.id); }

  addPage(file, o) {
    const html = readFileSync(file, 'utf8');
    const facts = this.lib.pageFacts(html);
    return this.locked(() => {
      const release = this.lib.releaseId(this.read().releases.size + 1);
      const token = randomBytes(32).toString('base64url');
      const to = this.lib.sendAddress(o.to, release);
      const page = this.lib.enablePage(html, { release, to, token, signoff: o.signoff, selfieDays: o.selfieDays });
      writeWhole(join(this.dir, 'releases', `${release}.json`), `${JSON.stringify(facts, null, 1)}\n`);
      // the line first: a page whose release is not in the register could never send
      this.append({ kind: 'release', release, file: basename(file), page: { title: facts.title, made: facts.made, model: facts.model }, issues: facts.issues.length, sha256: sha(page), to, signoff: o.signoff, selfieDays: o.selfieDays, token: sha(token), expires: new Date(this.now() + o.days * DAY).toISOString() });
      writeWhole(file, page);
      return { release, issues: facts.issues.length };
    });
  }
  /** Delete the selfies that are past their time. */
  clean() {
    let n = 0;
    const root = join(this.dir, 'responses');
    if (!existsSync(root)) return 0;
    const { releases } = this.read();
    for (const r of readdirSync(root)) {
      const days = releases.get(r)?.selfieDays ?? 30;
      for (const f of readdirSync(join(root, r))) if (f.endsWith('-selfie.jpg') && this.now() - statSync(join(root, r, f)).mtimeMs > days * DAY) { rmSync(join(root, r, f)); n++; }
    }
    return n;
  }
}

// ---------------------------------------------------------------- the endpoint

export const SERVE_LIMITS = { bodyBytes: 600 * 1024, perMinute: 120, allPerMinute: 1200, aside: 500, responses: 5000, pictureBytes: 1024 ** 3, clockMinutes: 10 };

/** What the server does with a request: `({ method, path, body }) => { status, reply }`. No address of a sender is looked at or kept. */
export function createEndpoint(reg, o = {}) {
  const L = { ...SERVE_LIMITS, ...o.limits };
  const { lib } = reg;
  const log = o.log ?? (() => undefined);
  const REFUSED = { status: 403, reply: { ok: false, code: 'refused', message: 'This page can not send.' } };
  const LATER = { status: 429, reply: { ok: false, code: 'later', message: 'Too much at once. Try again later.' } };
  const invalid = (message) => ({ status: 422, reply: { ok: false, code: 'invalid', message } });
  let minute = 0, all = 0;
  const each = new Map();
  const busy = (release) => {
    const m = Math.floor(reg.now() / 60000);
    if (m !== minute) { minute = m; all = 0; each.clear(); }
    const n = (each.get(release) ?? 0) + 1;
    each.set(release, n);
    return ++all > L.allPerMinute || n > L.perMinute;
  };
  const sizes = new Map();
  const sizeOf = (release) => {
    if (!sizes.has(release)) { const d = join(reg.dir, 'responses', release); sizes.set(release, existsSync(d) ? readdirSync(d).filter((f) => f.endsWith('.jpg')).reduce((a, f) => a + statSync(join(d, f)).size, 0) : 0); }
    return sizes.get(release);
  };

  function words(rel, message) {
    if (Buffer.byteLength(JSON.stringify(message)) > lib.LIMITS.wordsBytes) return invalid('the updates are too long for one send');
    const r = lib.readResponse(message, { release: rel.release, signoff: rel.signoff, keys: new Set(reg.facts(rel.release).issues.map((i) => i.key)) });
    const text = `${JSON.stringify({ response: r }, null, 1)}\n`;
    return reg.locked(() => {
      const v = reg.read(), had = v.responses.get(r.id);
      // the same one again: the answer was lost on the way
      if (had) return had.release === r.release && had.sha256 === sha(text) ? { status: 200, reply: { ok: true, received: had.received, missing: reg.missing(r) } } : invalid('another message with this id is here already');
      const count = v.releases.get(rel.release).count;
      if (count >= L.responses) return LATER;
      const received = nowIso(reg.now), aside = count >= L.aside;
      const off = Math.round((reg.now() - Date.parse(r.sent)) / 60000), clock = off < -L.clockMinutes ? off : 0;
      // stored first, then in the register, then in the table
      writeWhole(reg.path(r.release, `${r.id}.json`), text);
      reg.append({ kind: 'response', id: r.id, release: r.release, sent: r.sent, received, updates: r.updates.length, pictures: lib.picturesOf(r).length, sha256: sha(text), trust: 'token', ...(clock ? { clock } : {}), ...(aside ? { aside: true } : {}) });
      const rows = lib.tableRows(r, { received, clock, aside });
      const csv = join(reg.dir, 'responses.csv');
      appendFileSync(csv, (existsSync(csv) ? '' : lib.TABLE_HEAD) + lib.csvRows(rows));
      appendFileSync(join(reg.dir, 'responses.jsonl'), rows.map((x) => `${JSON.stringify(x)}\n`).join(''));
      log(`${r.release}: ${plural(r.updates.length, 'update')}${aside ? ' (set aside: more than usual)' : ''}`);
      return { status: 200, reply: { ok: true, received, missing: reg.missing(r) } };
    });
  }
  function picture(rel, message) {
    const p = lib.readPicture(message);
    const line = reg.read().responses.get(p.response);
    const r = line?.release === rel.release ? reg.response(line) : null;
    const want = r && lib.picturesOf(r).find((x) => x.ref.id === p.picture);
    if (!want) return invalid('nobody announced this picture');
    lib.checkPicture(p.bytes, want.ref);
    const file = reg.path(rel.release, want.selfie ? `${r.id}-selfie.jpg` : `${want.ref.id}.jpg`);
    if (!existsSync(file)) {
      if (sizeOf(rel.release) + p.bytes.length > L.pictureBytes) return LATER;
      writeWhole(file, p.bytes);
      sizes.set(rel.release, sizeOf(rel.release) + p.bytes.length);
    }
    return { status: 200, reply: { ok: true, received: line.received, missing: reg.missing(r) } };
  }

  return ({ method, path, body }) => {
    const m = /^(?:\/[^?#]*)?\/r\/(R-\d{4,8})$/.exec(path);
    if (!m) return { status: 404, reply: { ok: false, code: 'refused', message: 'There is nothing here.' } };
    if (method !== 'POST') return { status: 405, reply: { ok: false, code: 'refused', message: 'There is nothing to see here.' } };
    if (busy(m[1])) return LATER;
    const open = lib.openMessage(body);
    const rel = reg.read().releases.get(m[1]);
    // the same work and the same answer whatever is wrong with the token
    const good = timingSafeEqual(Buffer.from(sha(open?.token ?? '')), Buffer.from(rel?.token ?? sha('no such release')));
    if (!open || !rel || !good || rel.revoked || Date.parse(rel.expires) <= reg.now()) return REFUSED;
    try { return open.message.format === lib.PICTURE_FORMAT ? picture(rel, open.message) : words(rel, open.message); } catch (e) {
      if (e instanceof lib.Invalid) return invalid(e.message);
      throw e;
    }
  };
}

/** The http server around it. A page opened from a file has no origin, so any origin is answered: the token is what counts, and there are no cookies. */
export function serve(endpoint, o = {}) {
  const log = o.log ?? (() => undefined);
  const server = createServer((req, res) => {
    const answer = (status, reply) => {
      if (res.writableEnded) return;
      res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Access-Control-Allow-Origin': '*', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', ...(status === 413 ? { Connection: 'close' } : {}) });
      res.end(JSON.stringify(reply));
    };
    const parts = [];
    let size = 0;
    req.on('data', (b) => {
      size += b.length;
      if (size > SERVE_LIMITS.bodyBytes) { answer(413, { ok: false, code: 'invalid', message: 'it is too large' }); parts.length = 0; req.pause(); setTimeout(() => req.destroy(), 200).unref(); return; }
      parts.push(b);
    });
    req.on('end', () => {
      if (res.writableEnded) return;
      try { const r = endpoint({ method: req.method, path: (req.url ?? '/').split('?')[0], body: Buffer.concat(parts).toString('utf8') }); answer(r.status, r.reply); } catch (e) {
        log(`could not take in a message: ${e?.message ?? e}`);
        answer(503, { ok: false, code: 'later', message: 'It could not be stored. Try again later.' });
      }
    });
    req.on('error', () => undefined);
  });
  server.requestTimeout = 60000;
  server.headersTimeout = 15000;
  server.maxConnections = 200;
  return server;
}

// ---------------------------------------------------------------- the commands

function parse(argv, values, flags) {
  const opt = {}, pos = [];
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (!a.startsWith('--')) { pos.push(a); continue; }
    const eq = a.indexOf('='), k = eq < 0 ? a.slice(2) : a.slice(2, eq);
    if (flags.includes(k)) { opt[k] = true; continue; }
    if (!values.includes(k)) throw new Bad(`unknown option --${k}`);
    const v = eq < 0 ? argv[++i] : a.slice(eq + 1);
    if (v === undefined || v === '') throw new Bad(`--${k} needs a value`);
    opt[k] = v;
  }
  return { opt, pos };
}
const count = (v, name, lo, hi, fallback) => { if (v === undefined) return fallback; const n = Number(v); if (!Number.isInteger(n) || n < lo || n > hi) throw new Bad(`--${name} must be a whole number from ${lo} to ${hi}`); return n; };

async function commands(lib, argv, io, now) {
  const [cmd, ...rest] = argv;
  const known = { add: [['register', 'to', 'signoff', 'days', 'selfie-days'], []], list: [['register', 'release'], ['all', 'json']], apply: [['register', 'release', 'only', 'out'], []], revoke: [['register'], []], clean: [['register'], []], verify: [['register', 'head'], []] }[cmd];
  if (!known) throw new Bad(`responses needs add, list, apply, revoke, clean or verify; got ${cmd ? `"${cmd}"` : 'nothing'}`);
  const { opt, pos } = parse(rest, ...known);
  if (!opt.register) throw new Bad(`responses ${cmd} needs --register DIR`);
  const reg = new Register(lib, opt.register, now);
  if (cmd !== 'add' && !reg.exists()) throw new Bad(`there is no register in ${opt.register}`);
  if (cmd !== 'add' && cmd !== 'revoke' && pos.length) throw new Bad(`responses ${cmd} takes no file`);
  if (opt.release && !reg.read().releases.has(opt.release)) throw new Bad(`there is no ${opt.release} in this register`);

  if (cmd === 'add') {
    if (!pos.length) throw new Bad('responses add needs a page or a folder of pages');
    if (!opt.to) throw new Bad('responses add needs --to, the https address the phones reach this register at (xray serve)');
    const signoff = opt.signoff ?? 'initials+selfie';
    if (!lib.SIGNOFFS.includes(signoff)) throw new Bad(`--signoff is ${lib.SIGNOFFS.join(', ')}; got "${signoff}"`);
    const o = { to: opt.to, signoff, days: count(opt.days, 'days', 1, 3650, 90), selfieDays: count(opt['selfie-days'], 'selfie-days', 1, 3650, 30) };
    try { lib.sendAddress(o.to, 'R-0000'); } catch (e) { throw new Bad(e.message); }
    const files = pos.flatMap((p) => {
      const f = resolve(p);
      if (!existsSync(f)) throw new Bad(`cannot read ${p}`);
      return statSync(f).isDirectory() ? readdirSync(f).filter((n) => /\.html?$/i.test(n) && n !== 'index.html').sort().map((n) => join(f, n)) : [f];
    });
    let done = 0;
    for (const f of files) {
      try { const r = reg.addPage(f, o); done++; io.err(`xray: ${r.release}  ${basename(f)}  ${plural(r.issues, 'issue')}`); } catch (e) {
        if (!(e instanceof lib.RespondError)) throw e;
        io.err(`xray: ${basename(f)} is as it was: ${e.message}`);
      }
    }
    if (!done) { io.err('xray: no page can send'); return 3; }
    io.out(`${plural(done, 'page')} can send to ${new URL(o.to).host}, for ${o.days} days. Whoever has such a file can send with it.`);
    return done === files.length ? 0 : 3;
  }
  const v = reg.read();
  if (cmd === 'revoke') {
    if (pos.length !== 1 || !v.releases.has(pos[0])) throw new Bad(`responses revoke needs a release of this register, such as ${[...v.releases.keys()][0] ?? 'R-0001'}`);
    if (!v.releases.get(pos[0]).revoked) reg.locked(() => reg.append({ kind: 'revoke', release: pos[0] }));
    io.out(`${pos[0]} can send no more.`);
    return 0;
  }
  if (cmd === 'clean') { io.out(`${plural(reg.clean(), 'selfie')} deleted.`); return 0; }
  if (cmd === 'verify') {
    if (opt.head && opt.head !== v.head) { io.err(`xray: the last line is not the one you noted: lines are missing from the end, or new ones came (${v.head})`); return 3; }
    let bad = 0;
    for (const l of v.responses.values()) { const f = reg.path(l.release, `${l.id}.json`); if (existsSync(f) && sha(readFileSync(f)) !== l.sha256) { bad++; io.err(`xray: ${f} was changed after it came in`); } }
    if (bad) return 3;
    io.out(`${plural(v.lines.length, 'line')}, nothing changed or removed. Note this to find lines missing from the end later: ${v.head}`);
    return 0;
  }
  const only = opt.only ? opt.only.split(',').map((x) => x.trim().toLowerCase()).filter(Boolean) : null;
  if (only) for (const id of only) if (!v.responses.has(id)) throw new Bad(`there is no response ${id}`);
  // what was set aside is taken in only when it is named
  const lines = [...v.responses.values()].filter((l) => (!opt.release || l.release === opt.release) && (only ? only.includes(l.id) : opt.all || (!l.applied && !l.aside)));
  if (cmd === 'list') {
    const all = lines.map((l) => ({ l, r: reg.response(l) }));
    if (opt.json) { io.out(JSON.stringify(all.map(({ l, r }) => ({ id: l.id, release: l.release, received: l.received, ...(l.clock ? { clockOffMinutes: l.clock } : {}), setAside: !!l.aside, applied: l.applied, missingPictures: r ? reg.missing(r) : [], updates: r?.updates ?? null, initials: r?.signoff?.initials ?? null, selfie: r?.signoff ? !!r.signoff.selfie : null })), null, 1)); return 0; }
    for (const { l, r } of all) {
      const m = r ? reg.missing(r).length : 0;
      io.out(`${l.id}  ${l.release}  ${l.received.slice(0, 16).replace('T', ' ')}  ${r?.signoff ? `${r.signoff.initials}${r.signoff.selfie ? '' : ' (no selfie)'}` : 'not signed'}${m ? `  ${plural(m, 'picture')} not here yet` : ''}${l.clock ? `  the clock of the phone is ${-l.clock} minutes ahead` : ''}${l.aside ? '  set aside' : ''}${l.applied ? '  taken in' : ''}`);
      if (!r) { io.out('    its file was deleted'); continue; }
      for (const u of r.updates) io.out(`    #${u.n}  ${lib.updateText(u.status, u.reason)}${u.note ? `: ${u.note.replace(/\s+/g, ' ')}` : ''}${u.photos ? `  (${plural(u.photos.length, 'photo')})` : ''}`);
    }
    const aside = [...v.responses.values()].filter((l) => l.aside && !l.applied).length;
    io.out(`${plural(all.length, 'response')}${opt.all ? '' : ' waiting'}${aside && !opt.all ? `, ${aside} set aside (--all shows them)` : ''}.`);
    return 0;
  }
  // apply
  if (!opt.out || !/\.(json|bcfzip)$/i.test(opt.out)) throw new Bad('responses apply needs --out FILE.json or FILE.bcfzip');
  const taken = lines.map((l) => ({ l, response: reg.response(l) })).filter((x) => x.response).map(({ l, response }) => { const f = reg.facts(l.release); return { response, page: { title: f.title, made: f.made, model: f.model }, issues: new Map(f.issues.map((i) => [i.key, i])) }; });
  if (!taken.length) { io.out('Nothing is waiting.'); return 0; }
  const at = nowIso(now), { doc, conflicts } = lib.updatesOf(taken, at);
  const photo = (id, p) => { const f = reg.path(v.responses.get(id).release, `${p}.jpg`); return existsSync(f) ? new Uint8Array(readFileSync(f)) : null; };
  const bcf = /\.bcfzip$/i.test(opt.out);
  writeWhole(resolve(opt.out), bcf ? await lib.bcfOf(taken, at, photo) : `${JSON.stringify(doc, null, 2)}\n`);
  reg.locked(() => reg.append({ kind: 'applied', responses: taken.map((t) => t.response.id), file: basename(opt.out) }));
  for (const c of conflicts) io.err(`xray: ${c.issue}: marked ${[...new Set(c.marks.map((m) => m.status))].join(' and ')}; the latest is used (${c.chosen})`);
  io.out(`${plural(doc.updates.length, 'issue')} from ${plural(taken.length, 'response')} written to ${opt.out}. ${bcf ? 'Open it in the viewer with Issues > Open BCF.' : 'Read it in with Issues > Import field updates.'}`);
  return 0;
}

export async function runResponses(argv, io, loadLib, now = Date.now) {
  if (!argv.length || argv.includes('--help') || argv.includes('-h')) { io.out(RESPONSES_HELP); return argv.length ? 0 : 1; }
  try { return await commands(await loadLib(), argv, io, now); } catch (e) { io.err(`xray: ${e.message}`); return e instanceof Bad ? 1 : 3; }
}

/** `xray serve`: resolves when the server stops. `io.onServer(server)` gives a test the server. */
export async function runServe(argv, io, loadLib) {
  if (argv.includes('--help') || argv.includes('-h')) { io.out(RESPONSES_HELP); return 0; }
  try {
    const { opt, pos } = parse(argv, ['register', 'port', 'host'], []);
    if (pos.length || !opt.register) throw new Bad('serve needs --register DIR: xray serve --register ./register [--port 8787] [--host 127.0.0.1]');
    const port = count(opt.port, 'port', 0, 65535, 8787), host = opt.host ?? '127.0.0.1';
    const reg = new Register(await loadLib(), opt.register);
    reg.read();
    const log = (m) => io.err(`xray: ${new Date().toISOString().slice(0, 19).replace('T', ' ')} ${m}`);
    const clean = () => { try { const n = reg.clean(); if (n) log(`${plural(n, 'selfie')} deleted`); } catch (e) { log(`could not clean: ${e.message}`); } };
    clean();
    const every = setInterval(clean, 6 * 3600000);
    every.unref();
    const server = serve(createEndpoint(reg, { log }), { log });
    await new Promise((ok, no) => { server.once('error', no); server.listen(port, host, ok); });
    io.err(`xray: takes in what pages send at http://${host.includes(':') ? `[${host}]` : host}:${server.address().port}/r/<release>, into ${reg.dir}`);
    if (reg.exists() === false) io.err('xray: no page can send yet: xray responses add');
    io.onServer?.(server);
    const stop = () => server.close();
    process.once('SIGINT', stop); process.once('SIGTERM', stop);
    await new Promise((ok) => server.once('close', ok));
    clearInterval(every); process.off('SIGINT', stop); process.off('SIGTERM', stop);
    return 0;
  } catch (e) { io.err(`xray: ${e.message}`); return e instanceof Bad ? 1 : 3; }
}
