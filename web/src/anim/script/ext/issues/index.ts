// The issues extension: declared by the kernel (docs/design/script-extensions.md A.2). The issue-round statements and the loop over
// issues stay in the parser and the compiler; the collection `issues` is wired to that code (the generic loop hands `issue` loops to it).

import type { CollectionDef, ScriptExtension } from '../types';

interface IssueRow {
  guid: string;
}

const issues: CollectionDef<IssueRow> = {
  item: 'issue',
  plural: 'issues',
  filter: 'text',
  fields: [
    { name: 'title', kind: 'text', describe: 'the title', get: () => null },
    { name: 'status', kind: 'text', describe: 'the status', get: () => null },
    { name: 'number', kind: 'number', describe: 'the number on the pin', get: () => null },
    { name: 'priority', kind: 'text', describe: 'the priority', get: () => null },
    { name: 'level', kind: 'text', describe: 'the level', get: () => null },
  ],
  orders: { number: (r) => r, nearest: (r) => r, priority: (r) => r, route: (r) => r },
  defaultOrder: 'number',
  // the rows are read by the compiler's own issue code (compiler.ts forEachIssue); this collection only declares the names
  rows: () => [],
  key: (r) => `issues:${r.guid}`,
  label: (r) => r.guid,
};

export const ISSUES_EXTENSION: ScriptExtension = {
  ns: 'issues',
  implicit: true,
  title: 'Issue rounds',
  summary: 'Walk to, fly to and examine issues; the loop over issues.',
  collections: [issues as CollectionDef<unknown>],
  diagnostics: {},
  help: [],
  grammar: { ebnf: '', keywords: ['issue', 'issues', 'walk', 'examine', 'complete', 'speed', 'cut'] },
};
