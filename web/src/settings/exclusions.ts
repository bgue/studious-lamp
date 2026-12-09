// What is deliberately not in the settings tree, and why. A test checks that every leaf of the params document and every setting of a
// configuration section is either a canonical path (or an alias of one) or listed here, and that no secret is a setting.

import { SECRET_NAME } from '../ledger/privacy';

export { SECRET_NAME };

export interface Exclusion { /** A path, alias, storage key or pattern (`*` ends it). */ match: string; why: string }

const SECRET = 'A secret: it never enters the tree, an export or a script.';
const COLLECTION = 'A collection of the user\'s data, not a setting.';
const MODEL_STATE = 'State of one model, not a setting.';

/** Params document leaves and keys that are not settings. */
export const PARAMS_EXCLUSIONS: Exclusion[] = [
  { match: 'overrides.userPins', why: MODEL_STATE },
  { match: 'overrides.userHides', why: MODEL_STATE },
  { match: 'overrides.projectPins', why: MODEL_STATE },
  { match: 'section.box.min', why: 'The box of this model: a place, not a setting.' },
  { match: 'section.box.max', why: 'The box of this model: a place, not a setting.' },
  { match: 'selectionSets', why: COLLECTION },
  { match: 'camera', why: MODEL_STATE },
  { match: 'views', why: COLLECTION },
  { match: 'schema', why: 'Document header.' },
  { match: 'exportedAt', why: 'Document header.' },
  { match: 'model', why: 'Document header.' },
  { match: 'viewer', why: 'Document header.' },
];

/** Configuration sections: the parts that are not settings of this tree (yet). */
export const CONFIG_EXCLUSIONS: Exclusion[] = [
  { match: 'viewer.params', why: 'A whole params document: the settings inside it have their own paths.' },
  { match: 'viewer.presets', why: COLLECTION },
  { match: 'classify.schema', why: 'A classification schema document, not a setting.' },
  { match: 'classify.models.*', why: 'Provider endpoints, model ids and key names of the Classify drawer: they can hold addresses of a private server and are set in the drawer or the file.' },
  { match: 'classify.hfEndpoint', why: 'Provider address, set in the Classify drawer.' },
  { match: 'classify.embedTemperature', why: 'Model tuning of one provider, set in the Classify drawer.' },
  { match: 'classify.timeoutMs', why: 'Model tuning of one provider, set in the Classify drawer.' },
  { match: 'classify.concurrency', why: 'Model tuning of one provider, set in the Classify drawer.' },
  { match: 'classify.hypothesis', why: 'Prompt texts of the decision model, set in the Classify drawer.' },
  { match: 'classify.calibration.temperatures', why: 'Fitted numbers per question, set by calibration.' },
  { match: 'classify.facets.*', why: 'Facet definitions of the schema; the on/off switches are classify.facets.<name>.' },
  { match: 'classify.batch.*', why: 'Batch tuning of the CLI classifier.' },
  { match: 'classify.seed', why: 'A seed of the CLI classifier.' },
  { match: 'classify.answerMode', why: 'Left out of the settings while it is first, so ledger headers do not change.' },
  { match: 'concrete.*', why: 'The concrete cover table and ratios: a configuration file section with no live binding in the viewer yet.' },
  { match: 'ifcSave.*', why: 'Defaults of the save dialog: a configuration file section with no live binding, the dialog keeps its own state.' },
  { match: 'review.order', why: 'A configuration file value with no live binding (only review.zoom has one: classify.review.zoom).' },
  { match: 'review.acceptSignature', why: 'A configuration file value with no live binding.' },
  { match: 'fourd.config.schema', why: 'Document header.' },
  { match: 'fourd.config.schedule', why: 'Mapping of schedule columns: a project mapping, not a setting.' },
  { match: 'fourd.config.model', why: 'Mapping of model attributes: a project mapping, not a setting.' },
  { match: 'fourd.config.values', why: 'Value mapping: a project mapping, not a setting.' },
  { match: 'fourd.config.tradeQueries', why: COLLECTION },
  { match: 'fourd.config.activities', why: COLLECTION },
  { match: 'fourd.config.temporaryWorks', why: COLLECTION },
];

/** localStorage keys that are not settings. */
export const STORAGE_EXCLUSIONS: Exclusion[] = [
  { match: 'xray.classify.apiKey', why: SECRET },
  { match: 'xray.classify.hfToken', why: SECRET },
  { match: 'xray.classify.d3Key', why: SECRET },
  { match: 'xray.map.apiKey', why: SECRET },
  { match: 'xray.map.customUrl', why: 'A map address that may contain a key: it is kept in the key store like a secret.' },
  { match: 'xray.map.noticeAck', why: 'A record of notices you accepted.' },
  { match: 'xray.classify.reviewer.v1', why: 'The name of a person.' },
  { match: 'xray.probe', why: 'A storage test.' },
  { match: 'xray.presets', why: COLLECTION },
  { match: 'xray.sets.*', why: COLLECTION },
  { match: 'xray.views.*', why: COLLECTION },
  { match: 'xray.viewsPacked.*', why: COLLECTION },
  { match: 'xray.flythrough.*', why: COLLECTION },
  { match: 'xray.flythroughs.*', why: COLLECTION },
  { match: 'xray.partitions.*', why: 'A cache of computed partitions.' },
  { match: 'xray.issueSets.*', why: COLLECTION },
  { match: 'xray.field.templates', why: COLLECTION },
  { match: 'xray.field.importMap.*', why: 'A memory of column mappings of past imports.' },
  { match: 'xray.issuetree.collapsed.v1', why: 'Which groups of the tree are folded: view state.' },
  { match: 'xray.classify.*', why: 'Classifier results, decisions, caches and libraries: collections and caches.' },
  { match: 'xray.identity.mapping.v1', why: COLLECTION },
  { match: 'xray.config.last', why: 'The last loaded configuration file, kept for Restore.' },
  { match: 'xray.classStyles.*', why: 'Per model copy of model.classStyles.' },
  { match: 'xray.cleanup.*', why: 'Per model copy of the cleanup rules (model.cleanup.*).' },
  { match: 'xray.palette.recent', why: 'A history.' },
  { match: 'xray.search.recent', why: 'A history.' },
  { match: 'xray.classtree.v1', why: 'View state of the class tree.' },
  { match: 'xray.uniformat2.custom', why: COLLECTION },
  { match: 'xray.bcfProject.carried', why: COLLECTION },
  { match: 'xray.xr.sites.*', why: COLLECTION },
];

const hits = (e: Exclusion, name: string): boolean => (e.match.endsWith('*') ? name.startsWith(e.match.slice(0, -1)) : name === e.match || name.startsWith(`${e.match}.`));
export const isExcluded = (list: readonly Exclusion[], name: string): Exclusion | undefined => list.find((e) => hits(e, name));
