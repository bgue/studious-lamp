// Manifests of three operator gaps: manual classification overrides (`classify.override.set`, `.clear`) and raising issues from the clash checks
// (`clash.raiseIssues`, `penetrations.raiseIssues`). All four change stored project data (write) and have no script surface. Code in `gapOpsImpl.ts`.
// Not added: `model.open/add/remove` (the loader takes a picked file or a URL in the viewer only; a headless run is given its model on the command line)
// and standard views (`camera.named` covers them).

import type { AnyOp, OpSchema } from './types';
import { params } from './opKit';

const load = (k: string) => (): Promise<never> => import('./gapOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const base: Pick<AnyOp, 'version' | 'group' | 'effect' | 'undo' | 'ledger' | 'replay' | 'surfaces'> = { version: 1, group: 'Tools', effect: 'write', undo: 'own', ledger: 'run', replay: 'note', surfaces: ['palette', 'mcp'] };
const ELEMENTS: OpSchema = { type: 'array', items: { type: 'string', format: 'globalId' }, maxItems: 20000, description: 'The elements (GlobalIds). The selection when absent.' };
const RAISE_RESULT: OpSchema = { type: 'object', properties: { fresh: { type: 'integer' }, already: { type: 'integer' }, resolved: { type: 'integer' }, raised: { type: 'array', items: { type: 'string' } }, failed: { type: 'integer' }, skipped: { type: 'integer' }, flagged: { type: 'integer' }, backAgain: { type: 'integer' }, closable: { type: 'integer' } } };
const LIMIT: OpSchema = { type: 'integer', minimum: 1, maximum: 5000, description: 'Raise only this many of the new results, the worst first. More than 200 new results need a limit (or confirmation by giving one).' };

export const GAP_OPS: AnyOp[] = [
  {
    ...base, id: 'classify.override.set', label: 'Classify: set by hand', needs: ['viewer', 'model'], load: load('classifyOverrideSet'),
    description: 'Sets the discipline, sub-discipline and division of elements by hand. The result has source manual, wins over every run and is kept with the model. The codes are checked against the schema.',
    params: params({
      elements: ELEMENTS,
      discipline: { type: 'string', maxLength: 40, description: 'The discipline code of the schema.' },
      subDiscipline: { type: 'string', maxLength: 40, description: 'The sub-discipline code. Cleared when empty; kept when absent and the discipline is the same.' },
      division: { type: 'string', maxLength: 40, description: 'The division (MasterFormat) code. Cleared when empty; kept when absent.' },
    }, ['discipline']),
    result: { type: 'object', properties: { set: { type: 'integer' }, discipline: { type: 'string' }, failed: { type: 'array', items: { type: 'string' } } } },
  },
  {
    ...base, id: 'classify.override.clear', label: 'Classify: remove the hand-made result', needs: ['viewer', 'model'], load: load('classifyOverrideClear'),
    description: 'Removes the manual result of elements. The element has no result until it is classified again.',
    params: params({ elements: ELEMENTS }),
    result: { type: 'object', properties: { cleared: { type: 'integer' }, noOverride: { type: 'integer' } } },
  },
  {
    ...base, id: 'clash.raiseIssues', label: 'Clashes: raise issues', needs: ['viewer', 'model', 'issues', 'geometry'], load: load('clashRaiseIssues'),
    description: 'Makes an issue for each new result of a clash check (penetration or clearance) with a camera on the pair, a pin and a sketch; results already raised are skipped, and issues of results the latest run no longer reports are flagged. The check has to have run (penetrations.run).',
    params: params({
      check: { type: 'string', enum: ['penetration', 'clearance'], default: 'penetration', description: 'Which check to raise from.' },
      limit: LIMIT,
      dryRun: { type: 'boolean', default: false, description: 'Only count the new, already raised and resolved results.' },
    }),
    result: RAISE_RESULT,
  },
  {
    ...base, id: 'penetrations.raiseIssues', label: 'Penetrations: raise issues', needs: ['viewer', 'model', 'issues', 'geometry'], load: load('penetrationsRaiseIssues'),
    description: 'Makes an issue for each new penetration the latest run found (the Raise issues from results button). The same as clash.raiseIssues with check penetration.',
    params: params({ limit: LIMIT, dryRun: { type: 'boolean', default: false, description: 'Only count the new, already raised and resolved results.' } }),
    result: RAISE_RESULT,
  },
];
