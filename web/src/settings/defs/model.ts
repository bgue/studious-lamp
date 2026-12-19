// model.*: what is done to the model's data. Cleanup rules, class styles, material aliases, the element id resolution and the units.

import { S } from '../define';
import { CLEANUP_UNIT } from '../live';
import type { SettingDef } from '../types';

/** A cleanup rule: the params path is the old name; the configuration file holds the same thing under `cleanup.rules`. */
const rule = (path: string, kind: 'boolean' | 'number' | 'enum', old: string, def: unknown, label: string, help: string, o: Parameters<typeof S>[6] = {}): SettingDef =>
  S(`model.cleanup.${path}`, kind, `p:cleanup.${old}`, def, label, help, { scope: 'model', ...o, aliases: [...(o.aliases ?? []), `config:cleanup.${old}`] });

const METRICS = ['largest dimension (m)', 'bounds volume (m³)', 'mesh volume (m³)', 'triangle count'];

export const MODEL_DEFS: SettingDef[] = [
  rule('floating.enabled', 'boolean', 'rules.floating.enabled', true, 'Find floating parts', 'Looks for small parts that touch nothing.'),
  rule('floating.metric', 'enum', 'rules.floating.metric', 'largest dimension (m)', 'Size measure', 'What the size threshold measures.', { values: METRICS }),
  rule('floating.threshold', 'number', 'rules.floating.threshold', 0.5, 'Size threshold', 'Parts smaller than this count as small.', { min: 0 }),
  rule('floating.mode', 'enum', 'rules.floating.mode', 'single elements', 'Floating mode', 'Look at single elements or at small clusters of them.', { values: ['single elements', 'small clusters'] }),
  rule('floating.contactTolerance', 'number', 'rules.floating.contactTolerance', 0.01, 'Contact tolerance', 'How close two parts must be to count as touching.', { min: 0, unit: 'm' }),
  rule('floating.precise', 'boolean', 'rules.floating.precise', false, 'Precise contact', 'Checks contact on the triangles, not the boxes. Slower.'),
  rule('tiny.enabled', 'boolean', 'rules.tiny.enabled', true, 'Find tiny parts', 'Looks for parts below a size.'),
  rule('tiny.maxSize', 'number', 'rules.tiny.maxSize', 0.05, 'Tiny size', 'Parts with a largest side below this are tiny.', { min: 0, unit: 'm' }),
  rule('strays.enabled', 'boolean', 'rules.strays.enabled', true, 'Find strays', 'Looks for parts far from the rest of the model.'),
  rule('strays.factor', 'number', 'rules.strays.factor', 6, 'Stray factor', 'How many times the typical gap a part must lie away.', { min: 0.1 }),
  rule('strays.minGap', 'number', 'rules.strays.minGap', 0, 'Stray minimum gap', 'The smallest gap that counts as stray.', { min: 0, unit: 'm' }),
  rule('strays.maxSize', 'number', 'rules.strays.maxSize', 0, 'Stray size limit', 'Only parts up to this size can be strays. 0 means no limit.', { min: 0, unit: 'm' }),
  rule('duplicates.enabled', 'boolean', 'rules.duplicates.enabled', true, 'Find duplicates', 'Looks for parts that sit exactly on another.'),
  rule('degenerate.enabled', 'boolean', 'rules.degenerate.enabled', true, 'Find degenerate parts', 'Looks for parts with no usable surface.'),
  rule('classes.proxies', 'boolean', 'rules.classes.proxies', false, 'Hide proxies', 'Includes building element proxies.'),
  rule('classes.furniture', 'boolean', 'rules.classes.furniture', false, 'Hide furniture', 'Includes furniture.'),
  rule('classes.accessories', 'boolean', 'rules.classes.accessories', false, 'Hide accessories', 'Includes accessories such as fasteners.'),
  S('model.cleanup.applyOnLoad', 'boolean', 'p:cleanup.applyOnLoad', false, 'Apply on load', 'Runs the cleanup when a model opens.', { scope: 'model' }),

  S('model.classStyles', 'json', 'p:classStyles', {}, 'Class styles', 'Per class or alias: highest and lowest opacity, floor, color and visibility, as a map.', { scope: 'model', aliases: ['config:viewer.classStyles'] }),
  S('model.materialAliases', 'json', 'p:materialAliases', {}, 'Material aliases', 'Names that group IFC classes and materials, as a map of alias to a list.', { scope: 'model', aliases: ['config:viewer.materialAliases'] }),

  S('model.identity.resolution', 'integer', 'p:identity.resolution', 10, 'Element id resolution', 'The cell size of the element id, in whole millimeters.', { min: 1, max: 1000, unit: 'mm', scope: 'project', aliases: ['config:identity.resolution'] }),

  S('model.properties.full', 'boolean', { kind: 'storage' }, true, 'Read all properties', 'Reads every property of the IFC file in the background, not only the 24 the model keeps. Turn it off for very large files. It takes effect when a model opens.', { scope: 'user' }),
  S('model.sourceTree.linkField', 'text', { kind: 'storage' }, '', 'Source tree link field', 'The IFC field that holds the upstream id of a source tree node, such as Attr.Tag or Pset_X.Prop. Empty: the tree file names it, else the viewer finds it. It takes effect when a tree is linked.', { scope: 'user', maxLength: 120 }),
  S('model.units.length', 'enum', CLEANUP_UNIT, 'm', 'Length unit', 'The unit the cleanup thresholds are shown in.', { values: ['mm', 'cm', 'm'], scope: 'user', aliases: ['xray.cleanup.lengthUnit'] }),
];
