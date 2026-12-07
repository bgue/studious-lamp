// Implementations of the configuration operators in `reviewOps.ts`. Loaded on the first run. `config.save` runs headless: the configuration is the
// default one there. The revision operators are in `revision/opsImpl.ts`.

import { configRegistry } from '../config/sections';
import { ConfigSession } from '../config/session';
import type { LoadReport, SaveOptions } from '../config/session';
import { getConfigApi } from './featureApis';
import type { OpFileRef, OpImpl, OpOutcome } from './types';

/** A file parameter as OpParams types it (a plain object); the registry has checked it is { $file }. */
type FileParam = { [key: string]: string };
const ref = (f: FileParam): OpFileRef => f as unknown as OpFileRef;

const failed = (message: string, code: 'failed' | 'poll_refused' | 'bad_params' = 'failed'): OpOutcome => ({ ok: false, error: { code, message } });
const missing = (what: string): OpOutcome => failed(`${what} is not available.`, 'poll_refused');
const quiet = (facts: Record<string, number | boolean | string> = {}, value: unknown = facts): OpOutcome => ({ ok: true, value, facts });
const done = (summary: string, facts: Record<string, number | boolean | string> = {}, value: unknown = facts): OpOutcome => ({ ok: true, value, summary, facts });
const msg = (e: unknown): string => (e instanceof Error ? e.message : String(e));
const MIME = { yaml: 'application/yaml;charset=utf-8', json: 'application/json;charset=utf-8' } as const;

// ---------------------------------------------------------------- configuration

type SaveParams = { format?: 'yaml' | 'json'; inline?: boolean; sections?: string[]; name?: string; description?: string };

export const configSave: OpImpl<SaveParams> = {
  async execute(ctx, p) {
    const o: SaveOptions = { ...(p.format ? { format: p.format } : {}), ...(p.inline !== undefined ? { inline: p.inline } : {}), ...(p.sections ? { sections: p.sections } : {}), ...(p.name ? { name: p.name } : {}), ...(p.description ? { description: p.description } : {}) };
    let r;
    if (ctx.viewer) {
      const cfg = getConfigApi();
      if (!cfg) return missing('The configuration');
      if (Object.keys(p).length === 0) { cfg.openSave(); return quiet({ dialog: true }); }
      r = cfg.save(o);
    } else {
      // no viewer: the sections have no live state, so this is the default configuration
      try { r = new ConfigSession(configRegistry, { storage: null }).save(o); } catch (e) { return failed(msg(e), 'bad_params'); }
    }
    await ctx.io.write(r.fileName, r.text, MIME[r.format]);
    return done(`Wrote ${r.fileName} with ${r.sections.length} section${r.sections.length === 1 ? '' : 's'}`, { sections: r.sections.length, format: r.format, bytes: r.text.length }, { file: r.fileName, format: r.format, sections: r.sections, bytes: r.text.length });
  },
};

const loadSummary = (r: LoadReport): OpOutcome => {
  const facts = { applied: r.applied.length, skipped: r.skipped.length, issues: r.issues.length };
  if (!r.ok) return failed(r.message ?? 'The configuration could not be loaded.');
  return done(`Configuration ${r.name || r.file}: ${r.applied.length} section${r.applied.length === 1 ? '' : 's'} applied${r.skipped.length ? `, ${r.skipped.length} skipped` : ''}`, facts, { applied: r.applied, skipped: r.skipped.length, issues: r.issues.length });
};

export const configLoad: OpImpl<{ file?: FileParam }> = {
  async execute(ctx, p) {
    const cfg = getConfigApi();
    if (!cfg) return missing('The configuration');
    if (!p.file) { cfg.openLoad(); return quiet({ dialog: true }); }
    try {
      const f = await ctx.io.read(ref(p.file));
      return loadSummary(await cfg.load([{ name: f.name, text: new TextDecoder().decode(f.bytes) }]));
    } catch (e) { return failed(msg(e)); }
  },
};

export const configRestore: OpImpl = {
  async execute() {
    const cfg = getConfigApi();
    if (!cfg) return missing('The configuration');
    const r = await cfg.restoreLast();
    return r ? loadSummary(r) : failed('No configuration was loaded in this browser yet.', 'poll_refused');
  },
};
