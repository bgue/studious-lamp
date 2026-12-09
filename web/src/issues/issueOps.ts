// Manifests of the issue operators: read, list, update, comment, delete, pin, viewpoint and bulk update, the things the Issues panel does
// by hand (docs-features/issues.md). Data only: the implementations are in `issueOpsImpl.ts`, loaded on the first run. Read operators have the
// `script` surface; write ones do not (a script changes no stored data) but they run from the palette, the agent and, where nothing needs the
// viewer, the command line (`xray issue.update --issues FILE.bcfzip`, which writes issues.bcfzip under --out).
// The people of an issue (assignee, authors, person properties) are left out of results unless `people` is true.

import type { AnyOp, OpSchema } from '../ops/types';
import { params } from '../ops/opKit';
import { ISSUE_FIELD_HELP, ISSUE_FIELD_NAMES } from './issueFields';

const load = (k: string) => (): Promise<never> => import('./issueOpsImpl').then((m) => (m as unknown as Record<string, never>)[k]!);
const base: Pick<AnyOp, 'version' | 'group' | 'undo' | 'ledger' | 'replay' | 'needs'> = { version: 1, group: 'Issues', undo: 'none', ledger: 'never', replay: 'note', needs: ['issues'] };
const READ = ['palette', 'cli', 'mcp', 'script'] as const;
const WRITE = ['palette', 'cli', 'mcp'] as const;
const VIEWER_WRITE = ['palette', 'mcp'] as const;

const ID: OpSchema = { type: 'string', maxLength: 64, description: 'The issue: its id (guid, or the first characters when they are unique) or its pin number such as #7.' };
const NUMBER: OpSchema = { type: 'integer', minimum: 1, description: 'The pin number of the issue (#7 in the list). Instead of id.' };
const PEOPLE: OpSchema = { type: 'boolean', default: false, description: 'Include the names of people: assignee, authors and person properties. Left out when false.' };
const WHERE: OpSchema = { type: 'string', maxLength: 2000, format: 'criteria', description: 'An issue query such as status = \'Open\' and priority = \'High\'. issues.filter lists the columns.' };
const FIELDS: OpSchema = {
  type: 'object',
  'x-private': true,
  description: `The fields to set, by name: ${ISSUE_FIELD_NAMES.map((n) => `${n} (${ISSUE_FIELD_HELP[n].replace(/\.$/, '')})`).join('; ')}. Custom properties go as Set.Prop, such as Field.Specialty, and are checked against the templates. null or an empty value clears a field that may be empty.`,
};
const ISSUE_RESULT: OpSchema = { type: 'object', properties: { id: { type: 'string' }, number: { type: 'integer' }, title: { type: 'string' }, status: { type: 'string' }, type: { type: 'string' }, priority: { type: 'string' }, dueDate: { type: 'string' }, labels: { type: 'array' }, level: { type: 'string' }, properties: { type: 'object' }, comments: { type: 'integer' }, viewpoints: { type: 'integer' }, photos: { type: 'integer' }, pinned: { type: 'boolean' } } };

export const ISSUE_EDIT_OPS: AnyOp[] = [
  {
    ...base, id: 'issue.get', label: 'Issue: read one', effect: 'read', surfaces: [...READ], load: load('issueGet'),
    description: 'Every field of one issue: title, status, type, priority, dates, labels, level, custom properties, the comments, viewpoints and photos (their data, not the pictures), and the pin. People are left out unless people is true.',
    params: params({ id: ID, number: NUMBER, people: PEOPLE }),
    result: { ...ISSUE_RESULT, properties: { ...ISSUE_RESULT.properties, description: { type: 'string' }, commentList: { type: 'array' }, viewpointList: { type: 'array' }, photoList: { type: 'array' }, pin: { type: 'object' } } },
  },
  {
    ...base, id: 'issue.list', label: 'Issue: list', effect: 'read', surfaces: [...READ], load: load('issueList'),
    description: 'The issues that match a query, with the fields you name (number, id, title, status, type, priority, dueDate, stage, labels, level, comments and Set.Prop properties). People are left out unless people is true.',
    params: params({
      where: WHERE,
      fields: { type: 'array', items: { type: 'string', maxLength: 80 }, maxItems: 40, description: 'The columns to return, such as ["number", "title", "status"]. number, id, title, status, type and priority when absent.' },
      people: PEOPLE,
      limit: { type: 'integer', minimum: 1, maximum: 2000, default: 200, description: 'The most rows to return.' },
      offset: { type: 'integer', minimum: 0, default: 0, description: 'Rows to skip, for the next page.' },
    }),
    result: { type: 'object', properties: { total: { type: 'integer' }, matched: { type: 'integer' }, count: { type: 'integer' }, issues: { type: 'array' }, hidden: { type: 'array' }, unknownColumns: { type: 'array' } } },
  },
  {
    ...base, id: 'issue.update', label: 'Issue: update fields', effect: 'write', undo: 'own', ledger: 'run', surfaces: [...WRITE], load: load('issueUpdate'),
    description: 'Changes fields of one issue: title, status, priority, type, assignee, due date, description, labels, stage, level and custom properties. Every value is checked first; one bad value changes nothing.',
    params: params({ id: ID, number: NUMBER, fields: FIELDS }, ['fields']),
    result: { type: 'object', properties: { id: { type: 'string' }, number: { type: 'integer' }, changed: { type: 'array' } } },
  },
  {
    ...base, id: 'issue.bulkUpdate', label: 'Issue: update many', effect: 'write', undo: 'own', ledger: 'run', surfaces: [...WRITE], load: load('issueBulkUpdate'),
    description: 'Sets the same fields on every issue that matches a query, or on a list of ids. Up to 2000 issues in one run. Every value is checked before any issue changes.',
    params: params({ where: WHERE, ids: { type: 'array', items: { type: 'string', maxLength: 64 }, maxItems: 2000, description: 'Issue ids or #numbers. Instead of where.' }, fields: FIELDS }, ['fields']),
    result: { type: 'object', properties: { matched: { type: 'integer' }, changed: { type: 'integer' }, unchanged: { type: 'integer' }, fields: { type: 'array' } } },
  },
  {
    ...base, id: 'issue.comment', label: 'Issue: add a comment', effect: 'write', undo: 'own', ledger: 'run', surfaces: [...WRITE], load: load('issueComment'),
    description: 'Adds a comment to an issue. In the viewer it carries the name set in the BCF settings, and with viewpoint it also keeps the current view.',
    params: params({ id: ID, number: NUMBER, text: { type: 'string', 'x-private': true, maxLength: 20000, description: 'The comment text.' }, viewpoint: { type: 'boolean', default: false, description: 'Keep the current view with the comment (viewer only).' } }, ['text']),
    result: { type: 'object', properties: { id: { type: 'string' }, number: { type: 'integer' }, comment: { type: 'string' }, comments: { type: 'integer' } } },
  },
  {
    ...base, id: 'issue.delete', label: 'Issue: delete', effect: 'destructive', ledger: 'run', surfaces: [...WRITE], load: load('issueDelete'),
    description: 'Deletes an issue with its comments, viewpoints, pin and photo records. This cannot be undone.',
    params: params({ id: ID, number: NUMBER }),
    result: { type: 'object', properties: { id: { type: 'string' }, number: { type: 'integer' }, title: { type: 'string' }, remaining: { type: 'integer' } } },
  },
  {
    ...base, id: 'issue.setPin', label: 'Issue: set the pin', effect: 'write', undo: 'own', ledger: 'run', needs: ['issues', 'viewer', 'model'], surfaces: [...VIEWER_WRITE], load: load('issueSetPin'),
    description: 'Places the pin of an issue at a point in the viewer frame (Y up, metres) or on an element, or removes it.',
    params: params({
      id: ID, number: NUMBER,
      position: { type: 'array', items: { type: 'number' }, maxItems: 3, description: 'The point as [x, y, z] in the viewer frame, metres, Y up.' },
      element: { type: 'string', format: 'globalId', description: 'Pin the centre of this element (its GlobalId).' },
      clear: { type: 'boolean', default: false, description: 'Remove the pin.' },
    }),
    result: { type: 'object', properties: { id: { type: 'string' }, number: { type: 'integer' }, pinned: { type: 'boolean' }, element: { type: 'string' } } },
  },
  {
    ...base, id: 'issue.setViewpoint', label: 'Issue: set the viewpoint', effect: 'write', undo: 'own', ledger: 'run', needs: ['issues', 'viewer', 'model'], surfaces: [...VIEWER_WRITE], load: load('issueSetViewpoint'),
    description: 'Takes the current view, or a saved shot, as a viewpoint of the issue: it replaces the first viewpoint, or adds one when there is none or when mode is add. A shot moves the camera to it first.',
    params: params({
      id: ID, number: NUMBER,
      from: { type: 'string', enum: ['current', 'shot'], default: 'current', description: 'current takes the view on screen; shot takes a saved shot.' },
      shot: { type: 'string', maxLength: 120, description: 'With from shot: the name, id or position of the shot.' },
      mode: { type: 'string', enum: ['replace', 'add'], description: 'replace changes the first viewpoint; add keeps it and adds one. replace when the issue has a viewpoint, else add.' },
    }),
    result: { type: 'object', properties: { id: { type: 'string' }, number: { type: 'integer' }, viewpoint: { type: 'string' }, viewpoints: { type: 'integer' }, from: { type: 'string' } } },
  },
];
