// Adapter: the `issues` section: the word to show for an issue type (issues/typeWords.ts), such as { "Work order": "Task" }, or "" for plain "Issue".

import { type ConfigIssue, type ConfigSection, configRegistry } from '../registry';
import { setTypeWords, typeWords, typeWordsProblem } from '../../issues/typeWords';
import { clone, err, join, mapAt } from './check';

export interface IssuesConfig { typeWords: Record<string, string> }

export const issuesSection: ConfigSection<IssuesConfig> = {
  name: 'issues',
  version: 1,
  optional: true,
  defaults: () => ({ typeWords: {} }),
  validate(value, path): ConfigIssue[] {
    const out: ConfigIssue[] = [];
    const s = mapAt(value, path, ['typeWords'], out);
    if (s?.typeWords !== undefined) { const p = typeWordsProblem(s.typeWords); if (p) out.push(err(join(path, 'typeWords'), p)); }
    return out;
  },
  collect: () => ({ typeWords: { ...typeWords() } }),
  apply(value) { const w = value.typeWords ?? {}; setTypeWords(Object.keys(w).length ? clone(w) : null); },
  schema: { type: 'object', additionalProperties: false, properties: { typeWords: { type: 'object', additionalProperties: { type: 'string', maxLength: 40 } } } },
};

configRegistry.register(issuesSection);
