// xray-classify review: the terminal walk through a review package. Design: docs/design/classification-offline.md, sections 6, 7.3 and 10.
// One item per screen, plain text. Keys are read raw from a terminal; from a pipe each character is a key and `e` takes the rest of the
// line (or the next line) as the code. The decisions file is written after every decision (a temp file, then a rename), so it is safe to
// quit at any time, and the same output file resumes. Privacy: the reviewer is written only with --reviewer; no key or token is read.
import { existsSync, readFileSync, statSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { readJson, readModel, sha256, writeOut } from './commands.mjs';

export const REVIEW_HELP = `xray-classify review: confirm or correct the machine's choices in the terminal

Usage:
  xray-classify review <results.xrc.json> [-o decisions.xrd.json] [--filter needs-review|all] [--viewer-url URL]
                       [--model model.ifc | --ifc a.ifc --ifc b.ifc] [--reviewer NAME]

  -o FILE         the decisions file (default: <package>.xrd.json beside the package). Written after every decision; if it exists
                  the review resumes where it stopped
  --filter F      needs-review (default): the values the package marks for review, least certain first | all: every value
  --viewer-url U  the viewer address that the "o" key builds a link on (default http://localhost:5173/)
  --model FILE    the IFC of the package (--ifc may repeat): shows element names and storeys, and records each element's signature so
                  that apply can find elements that changed since
  --reviewer NAME write this name into the decisions file (opt-in; without it the file carries no name)

Keys: y accept  1-3 choose an alternative  e type a code  u unsure  a accept all like this (same facet and choice)  s skip
      b back  o print a viewer link  q save and quit
From a pipe: one key per character; "e" takes the rest of the line (or the next line) as the code. The end of the input saves and quits.
Exit codes: 0 done; 1 bad input.`;

const isKeyIgnored = (c) => c === '\n' || c === '\r' || c === ' ' || c === '\t';

/** Characters from a stream, one at a time, from a raw terminal or a pipe. */
class Chars {
  constructor(stream, tty, echo) {
    this.tty = tty; this.echo = echo; this.buf = []; this.ended = false; this.wake = null;
    stream.setEncoding?.('utf8');
    stream.on('data', (d) => { for (const c of String(d)) this.buf.push(c); this.notify(); });
    const end = () => { this.ended = true; this.notify(); };
    stream.on('end', end); stream.on('close', end); stream.on('error', end);
    stream.resume?.();
  }
  notify() { const w = this.wake; this.wake = null; w?.(); }
  async next() {
    while (!this.buf.length) {
      if (this.ended) return null;
      await new Promise((r) => { this.wake = r; });
    }
    return this.buf.shift();
  }
  async key() {
    for (;;) {
      const c = await this.next();
      if (c === null) return null;
      if (c === '\x03' || c === '\x04') return 'q';
      if (!isKeyIgnored(c)) return c;
    }
  }
  /** A line of text. In a terminal an empty line cancels; from a pipe empty lines are skipped. Null at the end of the input. */
  async line() {
    let s = '';
    for (;;) {
      const c = await this.next();
      if (c === null) return s || null;
      if (c === '\x03' || c === '\x1b') { if (this.tty) this.echo('\n'); return ''; }
      if (c === '\n' || c === '\r') {
        if (this.tty) { this.echo('\n'); return s; }
        if (s) return s;
        continue;
      }
      if (c === '\x7f' || c === '\b') { if (s) { s = s.slice(0, -1); if (this.tty) this.echo('\b \b'); } continue; }
      s += c;
      if (this.tty) this.echo(c);
    }
  }
}

export async function reviewCommand(args, io, ctx) {
  if (args.help) { io.out(REVIEW_HELP); return ctx.EXIT_OK; }
  if (args._.length !== 1) throw ctx.bad('review needs one package: xray-classify review results.xrc.json');
  const filter = args.filter ?? 'needs-review';
  if (!['needs-review', 'all'].includes(filter)) throw ctx.bad(`--filter is needs-review or all; got "${filter}"`);
  let viewer;
  try {
    const u = new URL(args['viewer-url'] ?? 'http://localhost:5173/');
    if (!/^https?:$/.test(u.protocol)) throw new Error('scheme');
    viewer = { origin: u.origin, pathname: u.pathname, search: u.search };
  } catch { throw ctx.bad(`--viewer-url needs an http or https address; got "${args['viewer-url']}"`); }
  const lib = await ctx.loadLib();

  const r = readJson(args._[0], 'review package', ctx);
  const errs = lib.checkPackage(r.value);
  if (errs.length) throw ctx.bad(`${args._[0]}: ${errs.join(' ')}`);
  const pkg = r.value;
  const pkgHash = sha256(r.text);

  const base = basename(args._[0]).replace(/\.gz$/, '').replace(/\.xrc\.json$|\.json$/, '');
  const out = resolve(args.out ?? join(dirname(resolve(args._[0])), `${base}.xrd.json`));
  if (out === resolve(args._[0])) throw ctx.bad('the output file is the input package; choose another -o');

  // resume
  let resume = null;
  if (existsSync(out)) {
    if (!statSync(out).isFile()) throw ctx.bad(`${out} is not a file`);
    const parsed = lib.parseXrd(readFileSync(out, 'utf8'));
    if (!parsed.file) throw ctx.bad(`${out}: ${parsed.errors.join(' ')}`);
    if (parsed.file.package.sha256 && parsed.file.package.sha256 !== pkgHash) throw ctx.bad(`${out} was decided on another package; choose another -o`);
    resume = parsed.file;
  }

  // the models, for names, storeys and signatures (optional)
  const infoMap = new Map();
  const modelFiles = [...(args.model ? [args.model] : []), ...(args.ifc ?? [])];
  for (const f of modelFiles) {
    const m = await readModel(lib, f, ctx);
    const c = new lib.SignatureContext({ elements: m.elements, storeys: m.storeys, relations: m.relations, originShift: m.originShift });
    const storeys = new Map(m.storeys.map((s) => [s.id, s.name]));
    for (const e of m.elements) infoMap.set(lib.elementSigKey(m.name, e.globalId), { name: e.name, storey: e.storey === null ? undefined : storeys.get(e.storey), sig: c.of(e) });
  }

  const session = new lib.TerminalReview(pkg, {
    filter, resume, package: { sha256: pkgHash }, tool: ctx.tool, now: () => new Date(),
    ...(args.reviewer ? { reviewer: args.reviewer, includeReviewer: true } : {}),
    viewer, info: (file, gid) => infoMap.get(lib.elementSigKey(file, gid)),
  });
  const save = () => {
    const text = lib.serializeXrd(session.toXrd());
    writeOut(out, text, ctx, process.env.XRAY_JEV_KEY || null);
  };
  const quiet = args.quiet;
  if (!quiet) io.err(`xray-classify: ${session.items.length} items (${filter}); decisions go to ${out}`);
  if (!existsSync(out)) save();

  const { stdin, stdout } = ctx.streams;
  const tty = !!stdin.isTTY;
  if (tty) stdin.setRawMode(true);
  const input = new Chars(stdin, tty, (s) => stdout.write(s));
  try {
    io.out(session.render());
    for (;;) {
      const key = await input.key();
      if (key === null) break;
      let res = session.press(key);
      if (res.kind === 'needCode') {
        io.out('Type the code and press Enter (empty cancels):');
        const code = await input.line();
        if (code === null) break;
        res = session.submitCode(code);
      }
      if (res.kind === 'quit') break;
      if (res.kind === 'message') io.out(res.text);
      save();
      io.out(session.render());
    }
  } finally {
    if (tty) stdin.setRawMode(false);
    stdin.pause?.();
  }
  save();
  const c = session.counts();
  io.out(`Saved ${out}: ${c.decided} of ${c.total} decided, ${c.skipped + c.left} left.`);
  return ctx.EXIT_OK;
}
