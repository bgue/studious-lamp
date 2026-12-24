// Manifests of the operators of the dispatch planner (docs/design/dispatch-planner): export the problem, the quick plan, check a solution, make the
// pages. Data only: the code is in opsImpl.ts, loaded on the first run. `xray dispatch export|solve|check|pages` is short for them.

import type { AnyOp } from '../ops/types';

const FILE = (description: string) => ({ type: 'object', format: 'file', description }) as const;
const PROBLEM = FILE('The problem file (xray-dispatch-problem/1) that dispatch.export wrote.');
const SOLUTION = FILE('The solution file (xray-dispatch-solution/1). It is not trusted: every rule and every number is worked out again.');
const PLAN = { type: 'string', maxLength: 80, description: 'The id of the plan, such as plan-2. Default: the recommended one, else the first that is allowed.' } as const;

export const DISPATCH_OPS: AnyOp[] = [
  {
    id: 'dispatch.export', label: 'Dispatch: export the problem', group: 'Issues', version: 1, effect: 'export', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli', 'mcp', 'script'], ledger: 'never', replay: 'note',
    description: 'The dispatch problem of the issues, for a solver: who may do which job, where, how long, and what counts. config holds the settings (xray-dispatch-config/1), such as the dialog saves; without it each kind of issue goes to its usual team, one person each, 4 hours. The file has issue keys, titles, places, kinds and priorities; no descriptions, comments, assignees or names.',
    params: {
      type: 'object',
      properties: {
        config: FILE('The settings: a JSON file, xray-dispatch-config/1.'),
        updates: { type: 'array', items: { type: 'object', format: 'file' }, maxItems: 200, description: 'What the crews reported: the files of Save updates, of xray responses apply, or the .bcfzip a GPS page sends. Done leaves the plan, not done stays in it, constrained and questions wait. The issues themselves are not changed.' },
        goOn: { type: 'array', items: { type: 'string', maxLength: 120 }, maxItems: 2000, description: 'Issues that waited and can go on now: pin number (12 or #12), external id or guid.' },
        where: { type: 'string', maxLength: 1000, description: 'Only the issues that pass this query. Added to the issues filter of the settings.' },
        filter: { type: 'boolean', default: true, description: 'Viewer: only the issues the list shows. False: every issue.' },
        fileName: { type: 'string', maxLength: 120, description: 'The file name (default the model name and dispatch-problem.json).' },
      },
      additionalProperties: false,
    },
    result: { type: 'object', properties: { file: { type: 'string' }, id: { type: 'string' }, jobs: { type: 'integer' }, slots: { type: 'integer' }, teams: { type: 'array' }, excluded: { type: 'array' }, waiting: { type: 'array' }, reported: { type: 'object' }, notes: { type: 'array' } } },
    load: () => import('./opsImpl').then((m) => m.dispatchExport),
  },
  {
    id: 'dispatch.solve', label: 'Dispatch: quick plan', group: 'Issues', version: 1, effect: 'export', needs: [], undo: 'none',
    surfaces: ['palette', 'cli', 'script'], ledger: 'never', replay: 'note',
    description: 'A plan from the small planner that is built in: good, not the best there is. An outside solver takes the same file; on the command line xray dispatch solve --solver runs one.',
    params: {
      type: 'object',
      properties: { problem: PROBLEM, effort: { type: 'number', minimum: 1, maximum: 100, default: 10, description: 'How hard to try: 1 is a second or so, 100 a few minutes for a large problem.' }, fileName: { type: 'string', maxLength: 120, description: 'The file name (default dispatch-solution.json).' } },
      required: ['problem'], additionalProperties: false,
    },
    result: { type: 'object', properties: { file: { type: 'string' }, outcome: { type: 'string' }, plans: { type: 'array' }, recommended: { type: 'string' } } },
    load: () => import('./opsImpl').then((m) => m.dispatchSolve),
  },
  {
    id: 'dispatch.check', label: 'Dispatch: check a solution', group: 'Issues', version: 1, effect: 'read', needs: [], undo: 'none',
    surfaces: ['palette', 'cli', 'script'], ledger: 'never', replay: 'note',
    description: 'Whether the plans of a solution keep every rule of the problem, with the goals worked out again. The last line is the nominal way of working to hold them against: a few issues at a time, with a trip to the site office between them. Fails when no plan is allowed.',
    params: { type: 'object', properties: {
      problem: PROBLEM, solution: SOLUTION,
      atATime: { type: 'integer', minimum: 1, maximum: 20, default: 2, description: 'Nominal: how many issues are handed out at a time, at most.' },
      trip: { type: 'number', minimum: 0, maximum: 480, default: 30, description: 'Nominal: minutes to come back to the site office and be out again.' },
    }, required: ['problem', 'solution'], additionalProperties: false },
    result: { type: 'object', properties: { plans: { type: 'array' }, recommended: { type: 'string' }, nominal: { type: 'object' } } },
    load: () => import('./opsImpl').then((m) => m.dispatchCheck),
  },
  {
    id: 'dispatch.pages', label: 'Dispatch: make the pages of a plan', group: 'Issues', version: 1, effect: 'export', needs: ['model'], undo: 'none',
    surfaces: ['palette', 'cli', 'script'], ledger: 'never', replay: 'note',
    description: 'One issue page for each walk of a plan, in the order of the plan, with an index. A long walk becomes several lists. The issues are compared with today\'s: closed ones are left off. Times are not on the pages.',
    params: {
      type: 'object',
      properties: {
        problem: PROBLEM, solution: SOLUTION, plan: PLAN,
        listSize: { type: 'integer', minimum: 1, maximum: 200, default: 10, description: 'Jobs on one page, about.' },
        gps: { type: 'boolean', description: 'The live map with You are here. Default: when the model has a location.' },
        photos: { type: 'boolean', default: false, description: 'Embed the photos of the issues.' },
        look: { type: 'string', maxLength: 20, description: 'How the plan is drawn (default cutaway). See issues.overhead.' },
        filter: { type: 'boolean', default: false, description: 'Viewer: keep only the issues the list shows.' },
        zipName: { type: 'string', maxLength: 120, description: 'Viewer: the name of the zip.' },
      },
      required: ['problem', 'solution'], additionalProperties: false,
    },
    result: { type: 'object', properties: { file: { type: 'string' }, plan: { type: 'string' }, lists: { type: 'array' }, notes: { type: 'array' } } },
    load: () => import('./opsImpl').then((m) => m.dispatchPages),
  },
];
