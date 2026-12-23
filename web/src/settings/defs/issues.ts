// issues.*: issues and BCF. The author and the BCF version of an export, the plan split, the tree grouping and the last field template.

import { S } from '../define';
import type { SettingDef } from '../types';

export const ISSUES_DEFS: SettingDef[] = [
  S('issues.bcf.author', 'text', 'p:bcf.author', '', 'BCF author', 'The author written into the issues you create and export.', { scope: 'user', maxLength: 200, aliases: ['xray.bcf.author'] }),
  S('issues.bcf.exportVersion', 'enum', 'p:bcf.exportVersion', '2.1', 'BCF export version', 'The BCF version of an export: 2.1 or 3.0.', { values: ['2.1', '3.0'], scope: 'user', aliases: ['xray.bcf.version'] }),
  S('issues.split.ratio', 'number', { kind: 'storage' }, 0.55, 'Plan split', 'The share of the stage the 3D view takes beside the plan.', { min: 0.2, max: 0.8, step: 0.01, aliases: ['xray.issueSplit.ratio'] }),
  S('issues.typeWords', 'json', 'c:issues:typeWords', {}, 'Words for issue types', 'The word people see for an issue type, as a map: {"Work order": "Task"}. An empty word shows it as plain Issue. The stored type does not change.'),
  S('issues.captions.on', 'boolean', 's', false, 'Issue captions', 'Shows a caption beside each issue in the 3D view and on the plan.'),
  S('issues.captions.words', 'list', 's', [], 'Caption parts', 'The parts of an issue shown in its caption, such as number or title.'),
  S('issues.fieldExport.choice', 'json', 's', {}, 'Field export choice', 'The options of the last field export, kept so the dialog opens as you left it.'),
  S('issues.field.lastTemplate', 'json', 's', {}, 'Last field template', 'The last field template used per issue type, as a map.'),
  S('issues.tree.levels', 'list', 's', ['level', 'type'], 'Tree grouping', 'The groups of the issue tree, outermost first.', {}),
  S('issues.tree.sort', 'enum', 's', 'number', 'Tree sort', 'How issues are ordered inside a group.', { values: ['number', 'title', 'newest', 'status'] }),
  S('issues.tree.assignee', 'boolean', 's', false, 'Group by assignee', 'Offers the assignee as a level. Names are people, so this is opt-in.'),
];
