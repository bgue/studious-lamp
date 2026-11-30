// Adapter: the `cleanup` section: the cleanup rules (the `rules` of `xray-cleanup/1`). Same limits as the Cleanup panel (the plugin's
// own sanitiser): numbers of 0 or more, strays.factor 0.1 or more. The plugin owns the live rules and binds them with `bindCleanupLive`.

import { FLOATING_MODES, SIZE_METRICS, defaultRules, type CleanupRules } from '../../cleanup/analysis';
import { type ConfigIssue, type ConfigSection, configRegistry } from '../registry';
import { type Obj, boolAt, enumAt, join, mapAt, numAt } from './check';
import { liveSlot } from './live';

export interface CleanupConfig { rules: CleanupRules }

const live = liveSlot<CleanupConfig>();
/** The cleanup plugin binds its rules: collect returns `{ rules }`, apply replaces them. */
export const bindCleanupLive = live.bind;

const BIG = 1e9;

export const cleanupSection: ConfigSection<CleanupConfig> = {
  name: 'cleanup',
  version: 1,
  defaults: () => ({ rules: defaultRules() }),
  validate(value, path): ConfigIssue[] {
    const out: ConfigIssue[] = [];
    const s = mapAt(value, path, ['rules'], out);
    if (!s || s.rules === undefined) return out;
    const p = join(path, 'rules');
    const r = mapAt(s.rules, p, ['floating', 'tiny', 'strays', 'duplicates', 'degenerate', 'classes'], out);
    if (!r) return out;
    const sub = (k: string, keys: string[]): [Obj, string] | undefined => { if (r[k] === undefined) return undefined; const q = join(p, k); const m = mapAt(r[k], q, keys, out); return m ? [m, q] : undefined; };
    const f = sub('floating', ['enabled', 'metric', 'threshold', 'mode', 'contactTolerance', 'precise']);
    if (f) { boolAt(f[0], 'enabled', f[1], out); enumAt(f[0], 'metric', SIZE_METRICS, f[1], out); numAt(f[0], 'threshold', 0, BIG, f[1], out); enumAt(f[0], 'mode', FLOATING_MODES, f[1], out); numAt(f[0], 'contactTolerance', 0, BIG, f[1], out); boolAt(f[0], 'precise', f[1], out); }
    const t = sub('tiny', ['enabled', 'maxSize']);
    if (t) { boolAt(t[0], 'enabled', t[1], out); numAt(t[0], 'maxSize', 0, BIG, t[1], out); }
    const st = sub('strays', ['enabled', 'factor', 'minGap', 'maxSize']);
    if (st) { boolAt(st[0], 'enabled', st[1], out); numAt(st[0], 'factor', 0.1, BIG, st[1], out); numAt(st[0], 'minGap', 0, BIG, st[1], out); numAt(st[0], 'maxSize', 0, BIG, st[1], out); }
    for (const k of ['duplicates', 'degenerate']) { const d = sub(k, ['enabled']); if (d) boolAt(d[0], 'enabled', d[1], out); }
    const c = sub('classes', ['proxies', 'furniture', 'accessories']);
    if (c) for (const k of ['proxies', 'furniture', 'accessories']) boolAt(c[0], k, c[1], out);
    return out;
  },
  collect: () => live.get()?.collect() ?? cleanupSection.defaults(),
  apply: (value) => { live.get()?.apply(value); },
  schema: { type: 'object', additionalProperties: false, properties: { rules: { type: 'object' } } },
};

configRegistry.register(cleanupSection);
