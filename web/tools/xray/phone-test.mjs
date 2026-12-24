// xray phone-test: writes the page that shows what works on a phone (src/phonetest/html.ts).
import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

/** The release this source is of, for the report. */
const release = () => { const f = join(dirname(fileURLToPath(import.meta.url)), '../../../tools/viewer-release.txt'); return (existsSync(f) && /\d+/.exec(readFileSync(f, 'utf8'))?.[0]) || 'dev'; };

export async function runPhoneTest(argv, io, loadLib) {
  const o = {};
  for (let i = 0; i < argv.length; i++) {
    const m = /^--(out|to)(?:=(.*))?$/s.exec(argv[i]);
    const v = m ? m[2] ?? argv[++i] : undefined;
    if (!m || !v || o[m[1]]) { io.err(`xray: ${m ? `--${m[1]} needs one value` : `unknown: ${argv[i]}`}. Usage: xray phone-test --out FILE.html [--to https://HOST]`); return 1; }
    o[m[1]] = v;
  }
  if (!o.out || !/\.html?$/i.test(o.out)) { io.err('xray: phone-test needs --out FILE.html'); return 1; }
  const lib = await loadLib();
  let html;
  try { html = lib.phoneTestHtml({ version: release(), made: new Date().toISOString(), ...(o.to ? { to: o.to } : {}) }); } catch (e) { if (!(e instanceof lib.RespondError)) throw e; io.err(`xray: --to: ${e.message}`); return 1; }
  writeFileSync(o.out, html);
  io.err(`xray: wrote ${resolve(o.out)}. Send it to the phone the way your crew gets its pages, and open it there.${o.to ? '' : ' Without --to it does not test sending.'}`);
  return 0;
}
