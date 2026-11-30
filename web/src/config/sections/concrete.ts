// Adapter: the `concrete` section: the default standard for strength parsing, the cover table (the shipped file, or a project's own,
// inlined from `{ ref }`) and the typical reinforcement ratios used for take-off before rebar exists (kg of steel per m3, by role).
// The concrete classifier reads these as constants and options today, so the section has no live state: no collect or apply.

import { RATIO_ESTIMATE } from '../../classify/concrete/rules';
import { defaultCoverTable, parseCoverTable } from '../../classify/concrete/spec';
import { type ConfigIssue, type ConfigSection, configRegistry, isPlainObject } from '../registry';
import { type Obj, clone, enumAt, err, join, mapAt } from './check';

export interface ConcreteConfig { standard: 'EN206' | 'ACI318'; coverTable: Obj; ratioEstimates: Record<string, number> }

const STANDARDS = ['EN206', 'ACI318'] as const;

export const concreteSection: ConfigSection<ConcreteConfig> = {
  name: 'concrete',
  version: 1,
  defaults: () => ({ standard: 'EN206', coverTable: clone(defaultCoverTable()) as unknown as Obj, ratioEstimates: { ...RATIO_ESTIMATE } }),
  validate(value, path): ConfigIssue[] {
    const out: ConfigIssue[] = [];
    const s = mapAt(value, path, ['standard', 'coverTable', 'ratioEstimates'], out);
    if (!s) return out;
    enumAt(s, 'standard', STANDARDS, path, out);
    if (s.coverTable !== undefined) {
      const p = join(path, 'coverTable');
      if (!isPlainObject(s.coverTable)) out.push(err(p, 'must be a cover table (a map)'));
      else {
        const problems: string[] = [];
        parseCoverTable(s.coverTable, problems);
        for (const m of problems) {
          const q = /^"([^"]+)"\s*(.*)$/.exec(m);
          out.push(err(q ? join(p, q[1]!) : p, (q ? q[2]! : m).replace(/\s*\(?mm\)?\.?$/, '').trim() || m));
        }
        for (const k of Object.keys(s.coverTable)) if (!['version', 'en', 'aci'].includes(k)) out.push(err(join(p, k), 'unknown key'));
      }
    }
    if (s.ratioEstimates !== undefined) {
      const p = join(path, 'ratioEstimates');
      const r = mapAt(s.ratioEstimates, p, Object.keys(RATIO_ESTIMATE), out);
      if (r) for (const [k, v] of Object.entries(r)) if (!(typeof v === 'number' && Number.isFinite(v) && v >= 0 && v <= 1000)) out.push(err(join(p, k), 'must be kg of steel per m3, from 0 to 1000'));
    }
    return out;
  },
  schema: {
    type: 'object',
    additionalProperties: false,
    properties: { standard: { enum: [...STANDARDS] }, coverTable: { type: 'object' }, ratioEstimates: { type: 'object', additionalProperties: { type: 'number', minimum: 0, maximum: 1000 } } },
  },
};

configRegistry.register(concreteSection);
