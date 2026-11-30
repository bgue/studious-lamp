// Adapter: the `fourd` section: the 4D configuration (`xray-4d-config/1`, a `.4d.json`) as `fourd.config`, inline or inlined from
// `{ ref }`. Checked with the 4D config reader (src/map4d/scheduleConfig.ts), whose problems become errors with the path `fourd.config`.
// The 4D controller owns the live config and the schedule it was made for, so it binds itself with `bindFourDLive`.

import { CONFIG_SCHEMA, emptyConfig, parseConfig } from '../../map4d/scheduleConfig';
import { type ConfigIssue, type ConfigSection, configRegistry, isPlainObject } from '../registry';
import { type Obj, clone, err, join, mapAt } from './check';
import { liveSlot } from './live';

export interface FourDConfigSection { config: Obj }

const live = liveSlot<FourDConfigSection>();
/** The 4D controller binds its config: collect returns `{ config }`, apply replaces it. */
export const bindFourDLive = live.bind;

export const fourdSection: ConfigSection<FourDConfigSection> = {
  name: 'fourd',
  version: 1,
  defaults: () => ({ config: clone(emptyConfig()) as unknown as Obj }),
  validate(value, path): ConfigIssue[] {
    const out: ConfigIssue[] = [];
    const s = mapAt(value, path, ['config'], out);
    if (!s || s.config === undefined) return out;
    const p = join(path, 'config');
    if (!isPlainObject(s.config)) return [...out, err(p, 'must be an xray-4d-config/1 map')];
    const r = parseConfig(s.config);
    if (!r.config) return [...out, ...r.problems.map((m) => err(p, m))];
    for (const m of r.problems) out.push(err(p, m));
    for (const k of Object.keys(s.config)) if (!['schema', 'schedule', 'model', 'values', 'tradeQueries', 'activities', 'split', 'temporaryWorks', 'style'].includes(k)) out.push(err(join(p, k), 'unknown key'));
    return out;
  },
  collect: () => live.get()?.collect() ?? fourdSection.defaults(),
  apply: (value) => { live.get()?.apply(value); },
  schema: { type: 'object', additionalProperties: false, properties: { config: { type: 'object', description: `${CONFIG_SCHEMA}` } } },
};

configRegistry.register(fourdSection);
