// Implementation of modelOps.ts. Viewer: fetch the file (same origin, or another one after the person confirms) and hand it to the file loader.
// Command line and headless tasks: read the path through the file port and rebuild the model of the run (`ctx.setModelFiles`).

import { sourcesOf } from '../ifcsave/source';
import { fail, msg, ok, plural } from './opKit';
import type { OpContext, OpImpl, OpOutcome } from './types';

const MODEL_EXT = /\.(ifc|ifczip|glb)$/i;
const ADD_EXT = /\.(ifc|ifczip)$/i;
const MAX_BYTES = 2_000_000_000;

interface Source { name: string; url?: URL; path?: string }

/** The last segment of a path or an address, decoded. */
const nameOf = (s: string): string => {
  const last = s.split(/[?#]/)[0]!.split(/[\\/]/).filter(Boolean).pop() ?? '';
  try { return decodeURIComponent(last); } catch { return last; }
};

/** The origin question, asked in the viewer. Tests replace `globalThis.confirm`. */
function confirmOrigin(origin: string, name: string): boolean {
  const c = (globalThis as { confirm?: (m: string) => boolean }).confirm;
  return typeof c === 'function' ? c(`Open ${name} from ${origin}? This page would download a file from another site.`) : false;
}

/** Where the file is: a URL to fetch (viewer) or a path to read (command line). Or the outcome that says why not. */
function source(ctx: OpContext, p: { path?: string; url?: string }, extOk: RegExp): Source | OpOutcome {
  if ((p.path === undefined) === (p.url === undefined)) return fail('Give a path or a url, one of them.', 'bad_params');
  const given = (p.path ?? p.url)!.trim();
  const name = nameOf(given);
  if (!extOk.test(name)) return fail(`${p.path !== undefined ? 'path' : 'url'}: ${name || given} is not ${extOk === ADD_EXT ? 'an IFC file (.ifc or .ifczip)' : 'an IFC or glb file (.ifc, .ifczip or .glb)'}.`, 'bad_params');
  if (ctx.host === 'cli') {
    if (p.url !== undefined) return fail('url: the command line reads a file; give a path.', 'bad_params');
    return { name, path: given };
  }
  if (ctx.via === 'agent' && p.path !== undefined) return fail('path: over MCP give a url; a path on the computer is not read.', 'bad_params');
  const page = (globalThis as { location?: { href: string; origin: string } }).location;
  let u: URL;
  try { u = new URL(given, page?.href); } catch { return fail(`${p.path !== undefined ? 'path' : 'url'}: not an address or a path relative to the page.`, 'bad_params'); }
  if (u.protocol !== 'http:' && u.protocol !== 'https:') return fail(`${p.path !== undefined ? 'path' : 'url'}: only http and https addresses are read, not ${u.protocol}.`, 'bad_params');
  if (page && u.origin !== page.origin && !confirmOrigin(u.origin, name)) return fail(`${u.origin} is not the origin of this page and was not confirmed, so ${name} was not read.`, 'not_allowed');
  return { name, url: u };
}

const isOutcome = (x: unknown): x is OpOutcome => typeof x === 'object' && x !== null && 'ok' in x;

async function fetchFile(u: URL, name: string): Promise<File> {
  const r = await fetch(u.href);
  if (!r.ok) throw new Error(`${u.href}: the server answered ${r.status}${r.statusText ? ` ${r.statusText}` : ''}.`);
  const len = Number(r.headers.get('content-length') ?? 0);
  if (len > MAX_BYTES) throw new Error(`${name}: ${Math.round(len / 1e6)} MB is more than a page can read.`);
  return new File([await r.blob()], name);
}

/** A glb may have a sidecar `name.json` beside it, as `?model=` samples do; it is optional. */
async function sidecarOf(u: URL, name: string): Promise<File | null> {
  if (!/\.glb$/i.test(name)) return null;
  try {
    const j = new URL(u.href);
    j.pathname = j.pathname.replace(/\.glb$/i, '.json');
    const r = await fetch(j.href);
    return r.ok ? new File([await r.blob()], name.replace(/\.glb$/i, '.json')) : null;
  } catch { return null; }
}

async function viewerLoad(ctx: OpContext, mode: 'open' | 'add', src: Source): Promise<OpOutcome> {
  const loader = (await import('../plugins/fileLoader')).fileLoaderApi;
  if (!loader || !ctx.viewer) return fail('The file loader is not available.', 'poll_refused');
  if (loader.busy()) return fail('A model is still loading. Wait for it, or cancel the load.', 'busy');
  let files: File[];
  try {
    files = [await fetchFile(src.url!, src.name)];
    const side = mode === 'open' ? await sidecarOf(src.url!, src.name) : null;
    if (side) files.push(side);
  } catch (e) { return fail(msg(e)); }
  const r = mode === 'open' ? await loader.open(files) : await loader.addChecked(files);
  if (!r.ok) return fail(r.text);
  return done(ctx, mode === 'open' ? `Opened ${src.name}` : `Added ${src.name}`, src.name);
}

function done(ctx: OpContext, text: string, name: string): OpOutcome {
  // The context of the viewer was made before the load: read the app as it is now.
  const app = ctx.viewer?.app;
  const files = app ? (app.loaded ? sourcesOf.get(app.loaded) ?? [] : []).map((s) => s.fileName) : ctx.model?.files.map((f) => f.name) ?? [];
  const elements = app ? (app.controller?.model.elements.length ?? 0) : (ctx.model?.scene.elements.length ?? 0);
  return ok(`${text}: ${plural(elements, 'element')}`, { files: files.length, elements }, { name, files, elements });
}

async function cliLoad(ctx: OpContext, mode: 'open' | 'add', src: Source): Promise<OpOutcome> {
  if (!ctx.setModelFiles) return fail('This run cannot change its model.', 'poll_refused');
  let f: { name: string; bytes: Uint8Array };
  try { f = await ctx.io.read({ $file: src.path! }); } catch (e) { return fail(msg(e)); }
  if (/\.glb$/i.test(f.name)) return fail(`${f.name}: a headless run reads IFC files only; a glb opens in the viewer.`, 'bad_params');
  try {
    await ctx.setModelFiles((cur) => {
      const have = new Set(cur.map((x) => x.name));
      const name = have.has(f.name) && mode === 'add' ? `${f.name.replace(/(\.[^.]*)?$/, ' (2)$1')}` : f.name;
      return mode === 'open' ? [{ name, bytes: f.bytes }] : [...cur, { name, bytes: f.bytes }];
    });
  } catch (e) { return fail(`${f.name} could not be read: ${msg(e)}`); }
  return done(ctx, mode === 'open' ? `Opened ${f.name}` : `Added ${f.name}`, f.name);
}

const run = (mode: 'open' | 'add'): OpImpl<{ path?: string; url?: string }> => ({
  async execute(ctx, p) {
    if (mode === 'add' && !ctx.model) return fail('There is no open model to add to. Use model.open.', 'no_model');
    const src = source(ctx, p, mode === 'add' ? ADD_EXT : MODEL_EXT);
    if (isOutcome(src)) return src;
    return ctx.host === 'cli' ? cliLoad(ctx, mode, src) : viewerLoad(ctx, mode, src);
  },
});

export const modelOpen = run('open');
export const modelAdd = run('add');

export const modelRemove: OpImpl<{ name: string }> = {
  async execute(ctx, p) {
    const name = p.name.trim();
    const names = ctx.model?.files.map((f) => f.name) ?? [];
    if (!names.includes(name)) return fail(`name: ${name} is not one of the open files (${names.join(', ') || 'none'}).`, 'bad_params');
    if (names.length === 1) return fail('The last file cannot be removed; open another model instead.', 'bad_params');
    if (ctx.host === 'cli') {
      if (!ctx.setModelFiles) return fail('This run cannot change its model.', 'poll_refused');
      try { await ctx.setModelFiles((cur) => cur.filter((x) => x.name !== name)); } catch (e) { return fail(msg(e)); }
    } else {
      const loader = (await import('../plugins/fileLoader')).fileLoaderApi;
      if (!loader) return fail('The file loader is not available.', 'poll_refused');
      if (loader.busy()) return fail('A model is still loading. Wait for it, or cancel the load.', 'busy');
      const r = await loader.removeChecked(name);
      if (!r.ok) return fail(r.text);
    }
    return done(ctx, `Removed ${name}`, name);
  },
};
