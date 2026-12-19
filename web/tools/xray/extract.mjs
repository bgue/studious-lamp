// xray extract <page.html|page.svg> --out DIR: the reference reader of the public payload of the issue pages (`xray-issues-page/1`,
// docs-features/issue-pages-data.md). Plain Node, no browser, no X-ray code: it finds the `xray-issues` block in the page, writes it as
// DIR/issues.json and decodes the pictures its `ref`s point at into DIR/images/<issue number>-<image id>.<jpg|png|...>.
// Exit 0 done; 1 bad input (no such file, no block, no --out).
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { basename, join, resolve } from 'node:path';

export const EXTRACT_HELP = `Usage: xray extract <page.html|page.svg> --out DIR
  Reads the public data block (xray-issues-page/1) of an exported issue page and writes
    DIR/issues.json                          the payload: the issues with guid, key, position, typed properties, links and pictures
    DIR/images/<issue>-<id>.<jpg|png>        each picture the issues point at, decoded (page-<id> for the overview picture)
  Exit 1 with a sentence when the file has no such block (a page made by an older X-ray).`;

const EXT = { 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'image/gif': 'gif' };
const unxml = (s) => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;|&#39;/g, "'").replace(/&amp;/g, '&');
const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** The JSON text of the block, or null. */
export function findBlock(text, svg) {
  const m = svg
    ? /<metadata\b[^>]*\bid="xray-issues"[^>]*>([\s\S]*?)<\/metadata>/.exec(text)
    : /<script\b[^>]*\bid="xray-issues"[^>]*>([\s\S]*?)<\/script>/.exec(text);
  return m ? (svg ? unxml(m[1]) : m[1]) : null;
}

/** The content of the element with this id (a `<script>`), or null. */
function elementText(text, id) {
  const m = new RegExp(`<script\\b[^>]*\\bid="${esc(id)}"[^>]*>([\\s\\S]*?)</script>`).exec(text);
  return m ? m[1] : null;
}

/** The data (a data URI string) a ref points at: `#id` is the element's text; `#id/a/b/0` walks a JSON block. */
function resolveRef(text, ref, cache) {
  const m = /^#([^/]+)(\/.*)?$/.exec(ref);
  if (!m) return null;
  const raw = elementText(text, m[1]);
  if (raw === null) return null;
  if (!m[2]) return raw.trim();
  if (!cache.has(m[1])) { try { cache.set(m[1], JSON.parse(raw)); } catch { cache.set(m[1], null); } }
  let v = cache.get(m[1]);
  for (const k of m[2].slice(1).split('/')) { if (v === null || typeof v !== 'object') return null; v = v[k.replace(/~1/g, '/').replace(/~0/g, '~')]; }
  return typeof v === 'string' ? v : null;
}

/** Bytes and mime of a data URI, or of raw base64 with the mime the image entry names. */
function decode(s, mime) {
  const m = /^data:([^;,]+)?(;base64)?,([\s\S]*)$/.exec(s);
  if (m) return { mime: m[1] ?? mime, bytes: m[2] ? Buffer.from(m[3], 'base64') : Buffer.from(decodeURIComponent(m[3])) };
  return { mime, bytes: Buffer.from(s, 'base64') };
}

/** Run `xray extract`. `io`: { out, err } line writers. Returns the exit code. */
export function runExtract(argv, io) {
  if (argv.includes('--help') || argv.includes('-h')) { io.out(EXTRACT_HELP); return 0; }
  let file = null;
  let out = null;
  for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--out') out = argv[++i] ?? null;
    else if (argv[i].startsWith('--')) { io.err(`xray: extract: unknown option ${argv[i]}`); return 1; }
    else if (file === null) file = argv[i];
    else { io.err('xray: extract: give one page'); return 1; }
  }
  if (!file || !out) { io.err('xray: extract: give a page and --out DIR (xray extract page.html --out DIR)'); return 1; }
  const path = resolve(file);
  if (!existsSync(path) || !statSync(path).isFile()) { io.err(`xray: extract: cannot read ${file}`); return 1; }
  const text = readFileSync(path, 'utf8');
  const svg = /\.svg$/i.test(path);
  const json = findBlock(text, svg);
  if (json === null) { io.err(`xray: extract: ${basename(path)} has no xray-issues data block; it is not an issue page, or it was made by an X-ray version older than the public data block.`); return 1; }
  let payload;
  try { payload = JSON.parse(json); } catch { io.err(`xray: extract: the xray-issues block of ${basename(path)} is not valid JSON.`); return 1; }
  if (!payload || typeof payload.format !== 'string' || !payload.format.startsWith('xray-issues-page/') || !Array.isArray(payload.issues)) { io.err(`xray: extract: ${basename(path)} holds a data block that is not xray-issues-page.`); return 1; }
  const dir = resolve(out);
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, 'issues.json'), `${JSON.stringify(payload, null, 1)}\n`);
  let images = 0;
  const notes = [];
  const cache = new Map();
  const put = (prefix, im) => {
    const data = typeof im.ref === 'string' ? resolveRef(text, im.ref, cache) : null;
    if (data === null) { notes.push(`${prefix}-${im.id}: ${im.ref} not found`); return; }
    const d = decode(data, im.mime);
    const ext = EXT[d.mime] ?? 'bin';
    mkdirSync(join(dir, 'images'), { recursive: true });
    writeFileSync(join(dir, 'images', `${prefix}-${String(im.id).replace(/[^\w.-]+/g, '_')}.${ext}`), d.bytes);
    images++;
  };
  for (const im of payload.images ?? []) put('page', im);
  for (const i of payload.issues) for (const im of i.images ?? []) put(String(i.n), im);
  io.err(`xray: extract: ${payload.issues.length} issue${payload.issues.length === 1 ? '' : 's'}, ${images} image${images === 1 ? '' : 's'} -> ${dir}${notes.length ? ` (not found: ${notes.join('; ')})` : ''}`);
  io.out(`${payload.format}: ${payload.issues.length} issues, ${images} images, written to ${out}`);
  return 0;
}
