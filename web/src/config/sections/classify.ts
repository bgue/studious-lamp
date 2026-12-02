// Adapter: the `classify` section (spec 2.1). Maps the classifier's settings (src/classify/settings.ts: the draft behind the Classify
// drawer) onto the shape of the spec, and checks the part the viewer has no setting for yet (facets, batch, seed, revision pins).
//
// Not in the section, on purpose: API keys and Hugging Face tokens (key store only; a model may name `auth: { env: NAME }` for the CLI),
// the schema file address (`schemaUrl`: a configuration inlines the schema as `classify.schema`), and reviewer names.
// The review walk zoom (`reviewZoom`) is a review setting: see review.ts.
//
// Live state: the Classify service lives in the plugin. It binds itself with `bindClassifyLive`; unbound, collect answers the defaults.

import { TEMPERATURE_KEYS, T_MAX, T_MIN } from '../../classify/calibrate';
import { defaultFacetDefs } from '../../classify/facets/defs';
import { FACET_IDS } from '../../classify/facets/defs';
import { PROVIDERS, RULES_MODES, type ClassifyDraft, type ClassifySettings, defaultDraft, toDraft, validateSettings } from '../../classify/settings';
import { type ConfigIssue, type ConfigSection, configRegistry, isPlainObject } from '../registry';
import { type Obj, authAt, boolAt, clone, enumAt, err, join, mapAt, numAt, textAt, warn } from './check';
import { liveSlot } from './live';

export interface FacetConfig { on: boolean; reviewBelow: number }
export interface ClassifyConfig {
  provider: string;
  /** A classification schema (`xray-classification-schema/1`), inlined from `{ ref }`. Absent: the built-in schema. */
  schema?: Obj;
  models: {
    decision: { id: string; mode: string; device: string; dtype: string; revision?: string };
    embed: { id: string; revision?: string };
    jev: { id: string; endpoint: string; maxStateBytes: number; images: boolean; auth?: { env: string } };
    d3: { backend: string; id: string; revision: string; hfEndpoint: string; device: string; endpoint: string; model: string; maxStateBytes: number; auth?: { env: string } };
    webllm: { id: string; mode: string; embedId: string; hybridMargin: number; customModel: string; customLib: string };
  };
  hfEndpoint: string;
  embedTemperature: number;
  /** Request timeout and requests in flight of the endpoint providers (jev, d3 endpoint). */
  timeoutMs: number;
  concurrency: number;
  hypothesis: Record<string, string>;
  calibration: { mode: string; temperatures: Record<string, number> };
  rulesMode: string;
  /** How an answer is chosen where the file's own data and ours differ: `first` or `consensus`. Absent: `first`. */
  answerMode?: 'consensus';
  /** Absent: the minimum confidence of the schema. */
  minConfidence?: number;
  writePset: boolean;
  images: { mode: string; style: string; plan: boolean; size: number; margin: number };
  geometry: { text: string; context: boolean; vector: boolean };
  facets: Record<string, FacetConfig>;
  batch: { batchSize: number; workers: number; maxCalls?: number; learn: { on: boolean; agreeAbove: number } };
  seed: number;
}

/** Setting of the draft (flat) and where it sits in the section. The one table behind collect, apply and the error paths. */
const FLAT: ReadonlyArray<readonly [keyof ClassifyDraft, string]> = [
  ['provider', 'provider'],
  ['hfModel', 'models.decision.id'], ['decisionMode', 'models.decision.mode'], ['device', 'models.decision.device'], ['dtype', 'models.decision.dtype'],
  ['embedModel', 'models.embed.id'],
  ['model', 'models.jev.id'], ['endpoint', 'models.jev.endpoint'], ['maxStateBytes', 'models.jev.maxStateBytes'], ['jevImages', 'models.jev.images'],
  ['d3Backend', 'models.d3.backend'], ['d3Repo', 'models.d3.id'], ['d3Revision', 'models.d3.revision'], ['d3HfEndpoint', 'models.d3.hfEndpoint'], ['d3Device', 'models.d3.device'],
  ['d3Endpoint', 'models.d3.endpoint'], ['d3Model', 'models.d3.model'], ['d3MaxStateBytes', 'models.d3.maxStateBytes'],
  ['webllmModel', 'models.webllm.id'], ['webllmMode', 'models.webllm.mode'], ['webllmEmbedModel', 'models.webllm.embedId'], ['hybridMargin', 'models.webllm.hybridMargin'],
  ['webllmCustomModel', 'models.webllm.customModel'], ['webllmCustomLib', 'models.webllm.customLib'],
  ['hfEndpoint', 'hfEndpoint'], ['embedTemperature', 'embedTemperature'], ['timeoutMs', 'timeoutMs'], ['concurrency', 'concurrency'], ['hypothesis', 'hypothesis'],
  ['calibration', 'calibration.mode'], ['temperatures', 'calibration.temperatures'],
  ['rulesMode', 'rulesMode'], ['minConfidence', 'minConfidence'], ['writePset', 'writePset'],
  ['images', 'images.mode'], ['imageStyle', 'images.style'], ['imagePlan', 'images.plan'], ['imageSize', 'images.size'], ['imageMargin', 'images.margin'],
  ['geometryText', 'geometry.text'], ['geometryContext', 'geometry.context'], ['geometryVector', 'geometry.vector'],
];
const PATH_OF = new Map<string, string>(FLAT.map(([k, p]) => [k, p]));

const getPath = (o: unknown, path: string): unknown => {
  let cur = o;
  for (const k of path.split('.')) { if (!isPlainObject(cur)) return undefined; cur = cur[k]; }
  return cur;
};
function setPath(o: Obj, path: string, v: unknown): void {
  const parts = path.split('.');
  let cur = o;
  for (const k of parts.slice(0, -1)) cur = (cur[k] ??= {}) as Obj;
  cur[parts[parts.length - 1]!] = v;
}

const DEFAULT_BATCH = { batchSize: 32, workers: 4, learn: { on: false, agreeAbove: 0.9 } };

function facetDefaults(): Record<string, FacetConfig> {
  const d = defaultFacetDefs();
  return Object.fromEntries(FACET_IDS.map((f) => [f, { on: d[f].enabled, reviewBelow: d[f].minConfidence }]));
}

/** The section for a draft. The parts the viewer has no setting for come from `rest` (defaults, or the section being replaced). */
export function draftToSection(d: ClassifyDraft, rest?: Partial<ClassifyConfig>): ClassifyConfig {
  const s: Obj = {};
  for (const [k, p] of FLAT) { const v = d[k]; if (v !== undefined && v !== null) setPath(s, p, clone(v)); }
  const c = s as unknown as ClassifyConfig;
  if (d.answerMode === 'consensus') c.answerMode = 'consensus';
  c.facets = clone(rest?.facets ?? facetDefaults());
  c.batch = clone(rest?.batch ?? DEFAULT_BATCH) as ClassifyConfig['batch'];
  c.seed = rest?.seed ?? 1;
  if (rest?.schema) c.schema = clone(rest.schema);
  for (const k of ['decision', 'embed'] as const) { const r = rest?.models?.[k]?.revision; if (r) c.models[k].revision = r; }
  for (const k of ['jev', 'd3'] as const) { const a = rest?.models?.[k]?.auth; if (a) c.models[k].auth = clone(a); }
  return c;
}

/** The draft of a section, laid over `base` (the live draft keeps what the section does not say, for example the schema address). */
export function sectionToDraft(s: unknown, base: ClassifyDraft = defaultDraft()): ClassifyDraft {
  const d: Obj = { ...base };
  for (const [k, p] of FLAT) { const v = getPath(s, p); if (v !== undefined) d[k] = clone(v); }
  if (getPath(s, 'minConfidence') === undefined) d.minConfidence = null;
  if (getPath(s, 'answerMode') === 'consensus') d.answerMode = 'consensus'; else delete d.answerMode;
  return d as unknown as ClassifyDraft;
}

/** What the Classify service offers: `settings()` as collect, `applySettings(raw)` as apply (it checks the raw settings itself). */
export interface ClassifyLive { collect(): ClassifySettings; apply(raw: unknown): unknown }
const live = liveSlot<ClassifySettings>() as unknown as { bind(b: ClassifyLive): () => void; get(): ClassifyLive | null };
/** The classify plugin binds its service: `bindClassifyLive({ collect: () => service.settings(), apply: (r) => service.applySettings(r) })`. */
export const bindClassifyLive = (b: ClassifyLive): (() => void) => live.bind(b);
/** The live settings as a draft, or null when nothing is bound. Used by review.ts for the zoom. */
export const liveClassifyDraft = (): ClassifyDraft | null => { const b = live.get(); return b ? toDraft(b.collect()) : null; };
export const applyClassifyDraft = (d: ClassifyDraft): void => { live.get()?.apply(d); };

/** The classifier's message without its setting name (the path says it) and without the "Using ..." tail (a configuration is refused, not repaired). */
const clean = (m: string): string => m.replace(/\s*Using\b.*$/s, '').replace(/^[A-Za-z0-9]+:\s*/, '').replace(/^[A-Za-z0-9.]+(?=\s+(must|is)\b)/, '').replace(/\.$/, '').trim();

function validate(value: unknown, path: string): ConfigIssue[] {
  const out: ConfigIssue[] = [];
  const s = mapAt(value, path, ['provider', 'schema', 'models', 'hfEndpoint', 'embedTemperature', 'timeoutMs', 'concurrency', 'hypothesis', 'calibration', 'rulesMode', 'answerMode', 'minConfidence', 'writePset', 'images', 'geometry', 'facets', 'batch', 'seed'], out);
  if (!s) return out;
  if (s.schema !== undefined && !isPlainObject(s.schema)) out.push(err(join(path, 'schema'), 'must be a classification schema (a map)'));
  else if (isPlainObject(s.schema) && s.schema.schema !== 'xray-classification-schema/1' && s.schema.schema !== undefined) out.push(err(join(path, 'schema.schema'), 'must be xray-classification-schema/1'));

  // structure of the groups
  const models = mapAt(s.models, join(path, 'models'), ['decision', 'embed', 'jev', 'd3', 'webllm'], out);
  if (models) {
    const m = (k: string, keys: string[]): Obj | undefined => (models[k] === undefined ? undefined : mapAt(models[k], join(path, `models.${k}`), keys, out));
    for (const [k, keys] of [['decision', ['id', 'mode', 'device', 'dtype', 'revision']], ['embed', ['id', 'revision']]] as const) {
      const o = m(k, [...keys]);
      if (o?.revision !== undefined && !(typeof o.revision === 'string' && /^[0-9a-f]{7,40}$/.test(o.revision))) out.push(err(join(path, `models.${k}.revision`), 'must be a commit hash (7 to 40 hex digits)'));
    }
    const jev = m('jev', ['id', 'endpoint', 'maxStateBytes', 'images', 'auth']);
    if (jev) authAt(jev, join(path, 'models.jev'), out);
    const d3 = m('d3', ['backend', 'id', 'revision', 'hfEndpoint', 'device', 'endpoint', 'model', 'maxStateBytes', 'auth']);
    if (d3) authAt(d3, join(path, 'models.d3'), out);
    m('webllm', ['id', 'mode', 'embedId', 'hybridMargin', 'customModel', 'customLib']);
  }
  const cal = s.calibration === undefined ? undefined : mapAt(s.calibration, join(path, 'calibration'), ['mode', 'temperatures'], out);
  if (cal?.temperatures !== undefined) {
    const t = mapAt(cal.temperatures, join(path, 'calibration.temperatures'), TEMPERATURE_KEYS, out);
    if (t) for (const k of TEMPERATURE_KEYS) numAt(t, k, T_MIN, T_MAX, join(path, 'calibration.temperatures'), out);
  }
  if (s.images !== undefined) mapAt(s.images, join(path, 'images'), ['mode', 'style', 'plan', 'size', 'margin'], out);
  if (s.geometry !== undefined) mapAt(s.geometry, join(path, 'geometry'), ['text', 'context', 'vector'], out);
  if (s.hypothesis !== undefined && !isPlainObject(s.hypothesis)) out.push(err(join(path, 'hypothesis'), 'must be a map of one sentence per question'));
  if (s.minConfidence === null) out.push(err(join(path, 'minConfidence'), 'leave the key out to use the minimum of the schema'));

  // the settings the viewer has: the classifier's own checks, reported with section paths
  const raw: Obj = {};
  for (const [k, p] of FLAT) { const v = getPath(s, p); if (v !== undefined) raw[k] = v; }
  const seen = new Set(out.map((i) => `${i.path}|${i.severity}`));
  const mapPath = (m: string): string => { const k = /^[A-Za-z0-9]+/.exec(m)?.[0] ?? ''; const p = PATH_OF.get(k); return p ? join(path, p) : path; };
  const check = validateSettings(raw);
  for (const [list, severity] of [[check.errors, 'error'], [check.warnings, 'warning']] as const) {
    for (const m of list) {
      const p = mapPath(m);
      const msg = clean(m);
      if (seen.has(`${p}|${severity}`) && p !== path) continue;
      seen.add(`${p}|${severity}`);
      out.push(severity === 'error' ? err(p, msg) : warn(p, msg));
    }
  }
  if (typeof s.provider === 'string' && !(PROVIDERS as readonly string[]).includes(s.provider) && !out.some((i) => i.path === join(path, 'provider'))) out.push(err(join(path, 'provider'), `must be one of ${PROVIDERS.join(', ')}`));
  if (s.rulesMode !== undefined && !(RULES_MODES as readonly unknown[]).includes(s.rulesMode) && !out.some((i) => i.path === join(path, 'rulesMode'))) out.push(err(join(path, 'rulesMode'), `must be one of ${RULES_MODES.join(', ')}`));
  if (s.answerMode !== undefined && s.answerMode !== 'first' && s.answerMode !== 'consensus') out.push(err(join(path, 'answerMode'), 'must be first or consensus'));
  boolAt(s, 'writePset', path, out);
  textAt(s, 'hfEndpoint', path, out);

  // facets, batch, seed: configuration only for now
  if (s.facets !== undefined) {
    const f = mapAt(s.facets, join(path, 'facets'), FACET_IDS, out);
    if (f) for (const id of FACET_IDS) {
      if (f[id] === undefined) continue;
      const p = join(path, `facets.${id}`);
      const o = mapAt(f[id], p, ['on', 'reviewBelow'], out);
      if (o) { boolAt(o, 'on', p, out); numAt(o, 'reviewBelow', 0, 1, p, out); }
    }
  }
  if (s.batch !== undefined) {
    const p = join(path, 'batch');
    const b = mapAt(s.batch, p, ['batchSize', 'workers', 'maxCalls', 'learn'], out);
    if (b) {
      numAt(b, 'batchSize', 1, 10_000, p, out, true);
      numAt(b, 'workers', 1, 64, p, out, true);
      numAt(b, 'maxCalls', 1, 1_000_000_000, p, out, true);
      if (b.learn !== undefined) {
        const l = mapAt(b.learn, join(p, 'learn'), ['on', 'agreeAbove'], out);
        if (l) { boolAt(l, 'on', join(p, 'learn'), out); numAt(l, 'agreeAbove', 0, 1, join(p, 'learn'), out); }
      }
    }
  }
  numAt(s, 'seed', 0, 2 ** 31 - 1, path, out, true);
  return out;
}

export const classifySection: ConfigSection<ClassifyConfig> = {
  name: 'classify',
  version: 1,
  defaults: () => draftToSection(defaultDraft()),
  validate,
  collect() {
    const b = live.get();
    return b ? draftToSection(toDraft(b.collect())) : draftToSection(defaultDraft());
  },
  apply(value) {
    const b = live.get();
    if (!b) return;
    // keep what the section does not say (the schema address) and the review zoom, which review.ts owns
    b.apply(sectionToDraft(value, toDraft(b.collect())));
  },
  schema: { type: 'object', additionalProperties: false, description: 'Classifier settings; see docs/design/configuration.md section 2.1.' },
};

configRegistry.register(classifySection);
