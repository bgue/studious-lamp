// Adapter: the `ifcSave` section: the defaults of the boxes in the save dialog. They apply when the model has that kind of data
// (the dialog already switches a box on only when something is there). `includeReviewers` is never a default: it stays a per-save
// choice, so it is refused with a message. The dialog keeps its own state; this section has no live binding.

import { type ConfigIssue, type ConfigSection, configRegistry, isPlainObject } from '../registry';
import { boolAt, err, join, mapAt } from './check';

export interface IfcSaveConfig { includeFacets: boolean; includeFourD: boolean; includeCleanupMarks: boolean; includeIdentity: boolean }

const KEYS = ['includeFacets', 'includeFourD', 'includeCleanupMarks', 'includeIdentity'] as const;

export const ifcSaveSection: ConfigSection<IfcSaveConfig> = {
  name: 'ifcSave',
  version: 1,
  defaults: () => ({ includeFacets: true, includeFourD: true, includeCleanupMarks: true, includeIdentity: true }),
  validate(value, path): ConfigIssue[] {
    const out: ConfigIssue[] = [];
    if (isPlainObject(value) && 'includeReviewers' in value) out.push(err(join(path, 'includeReviewers'), 'is a per-save choice and cannot be a default'));
    const rest = isPlainObject(value) ? Object.fromEntries(Object.entries(value).filter(([k]) => k !== 'includeReviewers')) : value;
    const s = mapAt(rest, path, KEYS, out);
    if (s) for (const k of KEYS) boolAt(s, k, path, out);
    return out;
  },
  schema: { type: 'object', additionalProperties: false, properties: Object.fromEntries(KEYS.map((k) => [k, { type: 'boolean', default: true }])) },
};

configRegistry.register(ifcSaveSection);
