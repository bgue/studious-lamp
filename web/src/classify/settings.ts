// Settings of the classifier, as a discriminated union on `provider`. Validated on load with plain messages.
// The API key is NOT a setting: it never enters this object, a params document, a share link, a saved view or a preset.
// It lives in keyStore.ts.

import { CALIBRATION_MODES, TEMPERATURE_KEYS, T_MAX, T_MIN, temperatureProblem } from './calibrate';
import type { CalibrationMode, Temperatures } from './calibrate';
import { JEV_DEFAULT_ENDPOINT, JEV_DEFAULT_MODEL, isMovingAlias } from './jevAdapter';
import {
  D3_BACKENDS, D3_DEVICES, D3_ENDPOINT_DEFAULT, D3_HF_ENDPOINT_DEFAULT, D3_MODEL_DEFAULT, D3_REPO_DEFAULT, D3_REVISION_DEFAULT, D3_STATE_BYTES_DEFAULT, IMAGE_MARGIN_DEFAULT,
  GEOMETRY_TEXT_MODES, IMAGE_MARGIN_MAX, IMAGE_MARGIN_MIN, IMAGE_MODES, IMAGE_MODE_MIGRATION, IMAGE_SIZE_DEFAULT, IMAGE_SIZE_MAX, IMAGE_SIZE_MIN, IMAGE_SIZE_STEP, IMAGE_STYLES, d3RepoProblem, d3RevisionProblem,
  isBaseUrl, isCommitHash,
} from './providers/d3Config';
import type { D3Backend, D3Device, GeometryText, ImageMode, ImageStyle } from './providers/d3Config';
import {
  DECISION_DEFAULT_MODEL, DECISION_DEVICES, DECISION_DTYPES, DECISION_MODES, EMBED_DEFAULT_MODEL, embedModelInfo, DEFAULT_HYPOTHESES, HF_DEFAULT_ENDPOINT, HYPOTHESIS_KEYS, hfModelProblem, hypothesisProblem,
} from './providers/decision';
import type { DecisionDevice, DecisionDtype, DecisionMode, HypothesisTemplates } from './providers/decision';
import {
  DEFAULT_EMBED_TEMPERATURE, DEFAULT_HYBRID_MARGIN, WEBLLM_DEFAULT_EMBED_MODEL, WEBLLM_DEFAULT_MODEL, WEBLLM_EMBED_MODELS, WEBLLM_MODELS, WEBLLM_MODES, customModelCheck,
} from './providers/webllm';
import type { WebLlmMode } from './providers/webllm';
import { DEFAULT_REVIEW_ZOOM, isReviewZoom, REVIEW_ZOOMS } from './reviewZoom';
import type { AnswerMode } from './evidenceTypes';
import type { ReviewZoom } from './reviewZoom';

/** `decision` is the recommended local provider (a small NLI model, WebGPU or WASM), then `webllm` (a chat model), then `jev` (HTTP). */
export const PROVIDERS = ['off', 'decision', 'd3', 'webllm', 'jev', 'mock'] as const;
export type ProviderId = (typeof PROVIDERS)[number];

/**
 * How the rules and the decision model combine. `final`: a rule hit with confidence at or above 0.85 (RULE_FINAL) is used as it is, for
 * the discipline, the sub-discipline and the division together, and the model answers every other element (a weaker rule is kept only as
 * the fallback when the model fails). `off`: the rules are not run; the model answers every element.
 */
export const RULES_MODES = ['final', 'off'] as const;
export type RulesMode = (typeof RULES_MODES)[number];

export interface ClassifyShared {
  /** URL of a schema file (`xray-classification-schema/1`). Empty: the built-in Throughline-aligned default schema. */
  schemaUrl: string;
  /** Results below this need review. null: the value of the schema. */
  minConfidence: number | null;
  /** Write the results as properties under the pset name of the schema. */
  writePset: boolean;
  /** Rules where certain, else the model (`final`), or the model for every element (`off`). */
  rulesMode: RulesMode;
  /** Logit scaling of the confidence: shipped numbers per model (auto), numbers fitted on this model (fitted), your own (manual), or none (off). */
  calibration: CalibrationMode;
  /** Temperatures of the `manual` mode, per question. A question that is missing is not scaled. */
  temperatures: Temperatures;
  /** Pictures of the element for a provider that reads images (d3 endpoint, and Jev when `jevImages` is on). Never leaves the page except in the request. */
  images: ImageMode;
  /** `render` (shaded) or `vector` (a simplified line drawing) for the pictures. */
  imageStyle: ImageStyle;
  /** Add a plan view of the element alone to the isolated picture. */
  imagePlan: boolean;
  /** Picture size in pixels, a multiple of 32. */
  imageSize: number;
  /** Margin of the context box, in percent of the largest side of the element (at least 0.5 m). */
  imageMargin: number;
  /** Native vector geometry as SVG text in the state (jev, d3). Never leaves the page except in the request. */
  geometryText: GeometryText;
  /** With the SVG: also the element in its bounding box with the elements around it (the margin is `imageMargin`). */
  geometryContext: boolean;
  /** A one-line numeric shape descriptor in the state (src/classify/geometryVector.ts). Every provider can use it. */
  geometryVector: boolean;
  /** How far the review walk frames the element in view: `close`, `surroundings` (default), `room` or `storey`. A view setting: it is not part of what the classifier decides. */
  reviewZoom: ReviewZoom;
  /**
   * How an answer is chosen where the file's own data (its properties, material, author classification references) and our sources differ:
   * `first` (the default: the first reliable source, the chain of before) or `consensus` (all sources vote, docs/design/classification-consensus.md).
   * Left out of the settings while it is `first`, so that settings, configurations and ledger headers that never set it are unchanged.
   */
  answerMode?: AnswerMode;
}
export interface JevSettings {
  provider: 'jev';
  /** An absolute http(s) URL, or a same-origin path such as /api/jev (a proxy). */
  endpoint: string;
  model: string;
  timeoutMs: number;
  /** Requests in flight. */
  concurrency: number;
  /** Cap of the JSON state that is sent, in bytes. */
  maxStateBytes: number;
  /** Send the pictures (see `images`) to this endpoint. Untested: Jev is not known to read images. */
  jevImages: boolean;
}
export interface D3Settings {
  provider: 'd3';
  /** browser: onnxruntime-web (WebGPU) with the third-party export; endpoint: a System One server for vllm-sr/d3-edge. */
  d3Backend: D3Backend;
  /** Browser: Hugging Face repository of the ONNX export, and its pinned revision. */
  d3Repo: string;
  d3Revision: string;
  /** Browser: where the files come from (a mirror or your own proxy). */
  d3HfEndpoint: string;
  d3Device: D3Device;
  /** Endpoint: the System One URL and the model id. */
  d3Endpoint: string;
  d3Model: string;
  /** Endpoint: request timeout and requests in flight. */
  timeoutMs: number;
  concurrency: number;
  /** Cap of the JSON state in the prompt, in bytes (both backends). */
  d3MaxStateBytes: number;
}
export interface WebLlmSettings {
  provider: 'webllm';
  webllmModel: string;
  /** chat: the chat model answers; embed: an embedding model; hybrid: embed first, the chat model decides close calls. */
  webllmMode: WebLlmMode;
  webllmEmbedModel: string;
  /** Softmax temperature over the cosine similarities (embed and hybrid). */
  embedTemperature: number;
  /** Hybrid: the top-2 margin below which the chat model decides. */
  hybridMargin: number;
  /** Advanced: a custom MLC model from Hugging Face. The repository URL and the compiled library URL. Both, or both empty. */
  webllmCustomModel: string;
  webllmCustomLib: string;
}
export interface DecisionSettings {
  provider: 'decision';
  /** A Hugging Face repository id (owner/name) of a zero-shot or NLI model with ONNX weights. */
  hfModel: string;
  /** nli: zero-shot NLI pairs with `hfModel`. embed: label prototypes with `embedModel` (softmax over cosines at `embedTemperature`). */
  decisionMode: DecisionMode;
  /** The embedding model (embed mode): a Hugging Face repository id with ONNX weights for transformers.js feature extraction. */
  embedModel: string;
  /** Softmax temperature over the cosine similarities (embed mode). */
  embedTemperature: number;
  device: DecisionDevice;
  /** auto: fp16 on WebGPU when the adapter supports it, q8 on WASM. */
  dtype: DecisionDtype;
  /** Where the weights come from (a mirror or a proxy). transformers.js `env.remoteHost`. */
  hfEndpoint: string;
  /** Hypothesis sentence per question; `{}` is where the option goes. */
  hypothesis: HypothesisTemplates;
}
export type ClassifySettings = ClassifyShared & ({ provider: 'off' } | DecisionSettings | D3Settings | JevSettings | WebLlmSettings | { provider: 'mock' });

export const JEV_DEFAULTS = {
  endpoint: JEV_DEFAULT_ENDPOINT,
  model: JEV_DEFAULT_MODEL,
  timeoutMs: 30_000,
  concurrency: 4,
  maxStateBytes: 4000,
  jevImages: false,
} as const;
export const D3_DEFAULTS = {
  d3Backend: 'browser', d3Repo: D3_REPO_DEFAULT, d3Revision: D3_REVISION_DEFAULT, d3HfEndpoint: D3_HF_ENDPOINT_DEFAULT, d3Device: 'auto',
  d3Endpoint: D3_ENDPOINT_DEFAULT, d3Model: D3_MODEL_DEFAULT, d3MaxStateBytes: D3_STATE_BYTES_DEFAULT,
} as const;
export const SHARED_DEFAULTS = { rulesMode: 'final', calibration: 'auto', images: 'off', imageStyle: 'render', imagePlan: false, imageSize: IMAGE_SIZE_DEFAULT, imageMargin: IMAGE_MARGIN_DEFAULT, geometryText: 'off', geometryContext: true, geometryVector: false, reviewZoom: DEFAULT_REVIEW_ZOOM } as const;

/** Every field at once: the form behind the union. The drawer edits this; `toSettings` picks the part that the provider uses. */
export interface ClassifyDraft extends ClassifyShared {
  provider: ProviderId;
  endpoint: string;
  model: string;
  timeoutMs: number;
  concurrency: number;
  maxStateBytes: number;
  jevImages: boolean;
  d3Backend: D3Backend;
  d3Repo: string;
  d3Revision: string;
  d3HfEndpoint: string;
  d3Device: D3Device;
  d3Endpoint: string;
  d3Model: string;
  d3MaxStateBytes: number;
  webllmModel: string;
  webllmMode: WebLlmMode;
  webllmEmbedModel: string;
  embedTemperature: number;
  hybridMargin: number;
  webllmCustomModel: string;
  webllmCustomLib: string;
  hfModel: string;
  decisionMode: DecisionMode;
  embedModel: string;
  device: DecisionDevice;
  dtype: DecisionDtype;
  hfEndpoint: string;
  hypothesis: HypothesisTemplates;
}

export const DECISION_DEFAULTS = { hfModel: DECISION_DEFAULT_MODEL, decisionMode: 'nli', embedModel: EMBED_DEFAULT_MODEL, device: 'auto', dtype: 'auto', hfEndpoint: HF_DEFAULT_ENDPOINT } as const;
export const WEBLLM_DEFAULTS = {
  webllmModel: WEBLLM_DEFAULT_MODEL, webllmMode: 'chat', webllmEmbedModel: WEBLLM_DEFAULT_EMBED_MODEL, embedTemperature: DEFAULT_EMBED_TEMPERATURE,
  hybridMargin: DEFAULT_HYBRID_MARGIN, webllmCustomModel: '', webllmCustomLib: '',
} as const;

export function defaultDraft(): ClassifyDraft {
  return {
    provider: 'off', schemaUrl: '', minConfidence: null, writePset: true, ...SHARED_DEFAULTS, temperatures: {}, ...JEV_DEFAULTS, ...D3_DEFAULTS, ...WEBLLM_DEFAULTS, ...DECISION_DEFAULTS, hypothesis: { ...DEFAULT_HYPOTHESES },
  };
}

/** True when the hypothesis templates are not the defaults (they then belong to the cache identity). */
export const customHypotheses = (h: HypothesisTemplates): boolean => HYPOTHESIS_KEYS.some((k) => h[k] !== DEFAULT_HYPOTHESES[k]);

export function toSettings(d: ClassifyDraft): ClassifySettings {
  const shared: ClassifyShared = {
    schemaUrl: d.schemaUrl, minConfidence: d.minConfidence, writePset: d.writePset, rulesMode: d.rulesMode, calibration: d.calibration, temperatures: { ...d.temperatures },
    images: d.images, imageStyle: d.imageStyle, imagePlan: d.imagePlan, imageSize: d.imageSize, imageMargin: d.imageMargin, geometryText: d.geometryText, geometryContext: d.geometryContext, geometryVector: d.geometryVector, reviewZoom: d.reviewZoom,
    ...(d.answerMode === 'consensus' ? { answerMode: 'consensus' as const } : {}),
  };
  switch (d.provider) {
    case 'jev':
      return { ...shared, provider: 'jev', endpoint: d.endpoint, model: d.model, timeoutMs: d.timeoutMs, concurrency: d.concurrency, maxStateBytes: d.maxStateBytes, jevImages: d.jevImages };
    case 'd3':
      return {
        ...shared, provider: 'd3', d3Backend: d.d3Backend, d3Repo: d.d3Repo, d3Revision: d.d3Revision, d3HfEndpoint: d.d3HfEndpoint, d3Device: d.d3Device,
        d3Endpoint: d.d3Endpoint, d3Model: d.d3Model, timeoutMs: d.timeoutMs, concurrency: d.concurrency, d3MaxStateBytes: d.d3MaxStateBytes,
      };
    case 'webllm':
      return {
        ...shared, provider: 'webllm', webllmModel: d.webllmModel, webllmMode: d.webllmMode, webllmEmbedModel: d.webllmEmbedModel, embedTemperature: d.embedTemperature,
        hybridMargin: d.hybridMargin, webllmCustomModel: d.webllmCustomModel, webllmCustomLib: d.webllmCustomLib,
      };
    case 'decision':
      return { ...shared, provider: 'decision', hfModel: d.hfModel, decisionMode: d.decisionMode, embedModel: d.embedModel, embedTemperature: d.embedTemperature, device: d.device, dtype: d.dtype, hfEndpoint: d.hfEndpoint, hypothesis: { ...d.hypothesis } };
    case 'mock':
      return { ...shared, provider: 'mock' };
    default:
      return { ...shared, provider: 'off' };
  }
}

export function toDraft(s: ClassifySettings, base: ClassifyDraft = defaultDraft()): ClassifyDraft {
  const d: ClassifyDraft = {
    ...base, provider: s.provider, schemaUrl: s.schemaUrl, minConfidence: s.minConfidence, writePset: s.writePset, rulesMode: s.rulesMode, calibration: s.calibration, temperatures: { ...s.temperatures },
    images: s.images, imageStyle: s.imageStyle, imagePlan: s.imagePlan, imageSize: s.imageSize, imageMargin: s.imageMargin, geometryText: s.geometryText, geometryContext: s.geometryContext, geometryVector: s.geometryVector, reviewZoom: s.reviewZoom,
  };
  if (s.answerMode === 'consensus') d.answerMode = 'consensus';
  else delete d.answerMode;
  if (s.provider === 'jev') Object.assign(d, { endpoint: s.endpoint, model: s.model, timeoutMs: s.timeoutMs, concurrency: s.concurrency, maxStateBytes: s.maxStateBytes, jevImages: s.jevImages });
  if (s.provider === 'd3') {
    Object.assign(d, {
      d3Backend: s.d3Backend, d3Repo: s.d3Repo, d3Revision: s.d3Revision, d3HfEndpoint: s.d3HfEndpoint, d3Device: s.d3Device, d3Endpoint: s.d3Endpoint,
      d3Model: s.d3Model, timeoutMs: s.timeoutMs, concurrency: s.concurrency, d3MaxStateBytes: s.d3MaxStateBytes,
    });
  }
  if (s.provider === 'webllm') {
    Object.assign(d, {
      webllmModel: s.webllmModel, webllmMode: s.webllmMode, webllmEmbedModel: s.webllmEmbedModel, embedTemperature: s.embedTemperature, hybridMargin: s.hybridMargin,
      webllmCustomModel: s.webllmCustomModel, webllmCustomLib: s.webllmCustomLib,
    });
  }
  if (s.provider === 'decision') Object.assign(d, { hfModel: s.hfModel, decisionMode: s.decisionMode, embedModel: s.embedModel, embedTemperature: s.embedTemperature, device: s.device, dtype: s.dtype, hfEndpoint: s.hfEndpoint, hypothesis: { ...s.hypothesis } });
  return d;
}

export interface SettingsCheck {
  /** The settings with every bad value replaced by its default. */
  settings: ClassifySettings;
  /** Plain-language problems. Each names the setting and what was done. */
  errors: string[];
  /** Things that work but deserve a second look. */
  warnings: string[];
}

const isObj = (v: unknown): v is Record<string, unknown> => !!v && typeof v === 'object' && !Array.isArray(v);
const SECRET_NAME = /key|token|secret|password|authorization|bearer/i;
const KNOWN = new Set([
  'provider', 'schemaUrl', 'minConfidence', 'writePset', 'endpoint', 'model', 'timeoutMs', 'concurrency', 'maxStateBytes', 'webllmModel',
  'webllmMode', 'webllmEmbedModel', 'embedTemperature', 'hybridMargin', 'webllmCustomModel', 'webllmCustomLib',
  'hfModel', 'decisionMode', 'embedModel', 'device', 'dtype', 'hfEndpoint', 'hypothesis',
  'rulesMode', 'calibration', 'temperatures', 'images', 'imageStyle', 'imagePlan', 'imageSize', 'imageMargin', 'imageViews', 'geometryText', 'geometryContext', 'geometryVector', 'reviewZoom', 'answerMode', 'jevImages',
  'd3Backend', 'd3Repo', 'd3Revision', 'd3HfEndpoint', 'd3Device', 'd3Endpoint', 'd3Model', 'd3MaxStateBytes',
]);

/** Problem with an endpoint or schema URL, or null. Accepts an absolute http(s) URL or a path on the same origin. */
export function urlProblem(u: string, what: string): string | null {
  const t = u.trim();
  if (!t) return `${what} is empty.`;
  if (t.startsWith('//')) return `${what} must not start with "//". Use a full https:// address or a path that starts with a single "/".`;
  if (t.startsWith('/') || t.startsWith('./') || t.startsWith('../')) return null;
  let p: URL;
  try {
    p = new URL(t);
  } catch {
    return `${what} "${t}" is not a web address. Write it as https://host/path, or as a path such as /api/jev.`;
  }
  if (p.protocol !== 'https:' && p.protocol !== 'http:') return `${what} must use https:// or http://, not ${p.protocol}.`;
  if (p.username || p.password) return `${what} must not contain a user name or password. Put the API key in the key box.`;
  return null;
}

const isLocal = (u: string): boolean => {
  try {
    const h = new URL(u, 'http://localhost').hostname;
    return h === 'localhost' || h === '127.0.0.1' || h === '[::1]' || !/^https?:/i.test(u);
  } catch {
    return false;
  }
};

function int(o: Record<string, unknown>, k: string, def: number, lo: number, hi: number, errors: string[]): number {
  const v = o[k];
  if (v === undefined) return def;
  if (typeof v !== 'number' || !Number.isInteger(v) || v < lo || v > hi) {
    errors.push(`${k} must be a whole number from ${lo} to ${hi}. Using ${def}.`);
    return def;
  }
  return v;
}

/** Check untrusted settings (from a params document, a share link or storage). Never throws. */
export function validateSettings(raw: unknown): SettingsCheck {
  const errors: string[] = [];
  const warnings: string[] = [];
  const d = defaultDraft();
  if (raw === undefined || raw === null) return { settings: toSettings(d), errors, warnings };
  if (!isObj(raw)) return { settings: toSettings(d), errors: ['The classify settings must be an object. Using the defaults.'], warnings };
  for (const k of Object.keys(raw)) {
    if (SECRET_NAME.test(k)) errors.push(`"${k}" looks like a secret. Settings never hold an API key, so it was ignored. Type the key in the key box of the Classify drawer.`);
    else if (!KNOWN.has(k)) warnings.push(`Unknown setting "${k}" was ignored.`);
  }
  const prov = raw['provider'];
  if (prov !== undefined) {
    if ((PROVIDERS as readonly unknown[]).includes(prov)) d.provider = prov as ProviderId;
    else errors.push(`provider must be one of ${PROVIDERS.join(', ')}. Using "off".`);
  }
  if (raw['schemaUrl'] !== undefined) {
    if (typeof raw['schemaUrl'] !== 'string') errors.push('schemaUrl must be text. Using the built-in schema.');
    else if (raw['schemaUrl'].trim() === '') d.schemaUrl = '';
    else {
      const p = urlProblem(raw['schemaUrl'], 'schemaUrl');
      if (p) errors.push(`${p} Using the built-in schema.`);
      else d.schemaUrl = raw['schemaUrl'].trim();
    }
  }
  if (raw['minConfidence'] !== undefined && raw['minConfidence'] !== null) {
    const v = raw['minConfidence'];
    if (typeof v !== 'number' || !Number.isFinite(v) || v < 0 || v > 1) errors.push('minConfidence must be a number from 0 to 1. Using the value of the schema.');
    else d.minConfidence = v;
  }
  if (raw['writePset'] !== undefined) {
    if (typeof raw['writePset'] === 'boolean') d.writePset = raw['writePset'];
    else errors.push('writePset must be true or false. Using true.');
  }
  // Fields of the providers are checked when they are given, and always when the provider uses them.
  const usesJev = d.provider === 'jev';
  if (usesJev || raw['endpoint'] !== undefined) {
    if (raw['endpoint'] !== undefined) {
      if (typeof raw['endpoint'] !== 'string') errors.push(`endpoint must be text. Using ${JEV_DEFAULTS.endpoint}.`);
      else {
        const p = urlProblem(raw['endpoint'], 'endpoint');
        if (p) errors.push(`${p} Using ${JEV_DEFAULTS.endpoint}.`);
        else d.endpoint = raw['endpoint'].trim();
      }
    }
    if (usesJev && /^http:/i.test(d.endpoint) && !isLocal(d.endpoint)) warnings.push('The endpoint uses http://, so the API key and the element data travel without encryption. Use https://.');
  }
  if (usesJev || raw['model'] !== undefined) {
    if (raw['model'] !== undefined) {
      const m = raw['model'];
      if (typeof m !== 'string' || !m.trim() || m.length > 100) errors.push(`model must be a model id of 1 to 100 characters. Using ${JEV_DEFAULTS.model}.`);
      else d.model = m.trim();
    }
    if (usesJev && isMovingAlias(d.model)) warnings.push(`"${d.model}" is a moving alias: the answers can change when the vendor ships a new version. Use a pinned id such as ${JEV_DEFAULTS.model} when results must be repeatable.`);
  }
  d.timeoutMs = int(raw, 'timeoutMs', d.timeoutMs, 1000, 300_000, errors);
  d.concurrency = int(raw, 'concurrency', d.concurrency, 1, 16, errors);
  d.maxStateBytes = int(raw, 'maxStateBytes', d.maxStateBytes, 500, 64_000, errors);
  if (raw['webllmModel'] !== undefined) {
    const m = raw['webllmModel'];
    if (typeof m !== 'string' || !m.trim()) errors.push(`webllmModel must be a model id. Using ${WEBLLM_DEFAULT_MODEL}.`);
    else {
      d.webllmModel = m.trim();
      if (!WEBLLM_MODELS.some((x) => x.id === d.webllmModel)) warnings.push(`webllmModel "${d.webllmModel}" is not one of the tested models (${WEBLLM_MODELS.map((x) => x.id).join(', ')}).`);
    }
  }
  if (raw['webllmMode'] !== undefined) {
    if ((WEBLLM_MODES as readonly unknown[]).includes(raw['webllmMode'])) d.webllmMode = raw['webllmMode'] as WebLlmMode;
    else errors.push(`webllmMode must be one of ${WEBLLM_MODES.join(', ')}. Using "${WEBLLM_DEFAULTS.webllmMode}".`);
  }
  if (raw['webllmEmbedModel'] !== undefined) {
    const m = raw['webllmEmbedModel'];
    if (typeof m !== 'string' || !m.trim()) errors.push(`webllmEmbedModel must be a model id. Using ${WEBLLM_DEFAULT_EMBED_MODEL}.`);
    else {
      d.webllmEmbedModel = m.trim();
      if (!WEBLLM_EMBED_MODELS.some((x) => x.id === d.webllmEmbedModel)) warnings.push(`webllmEmbedModel "${d.webllmEmbedModel}" is not one of the tested embedding models (${WEBLLM_EMBED_MODELS.map((x) => x.id).join(', ')}).`);
    }
  }
  if (raw['embedTemperature'] !== undefined) {
    const v = raw['embedTemperature'];
    if (typeof v !== 'number' || !Number.isFinite(v) || v < 0.005 || v > 1) errors.push(`embedTemperature must be a number from 0.005 to 1. Using ${DEFAULT_EMBED_TEMPERATURE}.`);
    else d.embedTemperature = v;
  }
  if (raw['hybridMargin'] !== undefined) {
    const v = raw['hybridMargin'];
    if (typeof v !== 'number' || !Number.isFinite(v) || v < 0 || v > 1) errors.push(`hybridMargin must be a number from 0 to 1. Using ${DEFAULT_HYBRID_MARGIN}.`);
    else d.hybridMargin = v;
  }
  for (const k of ['webllmCustomModel', 'webllmCustomLib'] as const) {
    if (raw[k] === undefined) continue;
    if (typeof raw[k] !== 'string') errors.push(`${k} must be text. Using none.`);
    else d[k] = (raw[k] as string).trim();
  }
  if (d.webllmCustomModel || d.webllmCustomLib) {
    const c = customModelCheck(d.webllmCustomModel, d.webllmCustomLib);
    if (c.errors.length) {
      errors.push(...c.errors.map((e) => `${e} The custom model was ignored.`));
      d.webllmCustomModel = '';
      d.webllmCustomLib = '';
    } else if (d.provider === 'webllm') warnings.push(...c.warnings);
  }

  // ---- logit scaling and pictures (shared)
  if (raw['rulesMode'] !== undefined) {
    if ((RULES_MODES as readonly unknown[]).includes(raw['rulesMode'])) d.rulesMode = raw['rulesMode'] as RulesMode;
    else errors.push(`rulesMode must be one of ${RULES_MODES.join(', ')}. Using "${SHARED_DEFAULTS.rulesMode}".`);
  }
  if (d.rulesMode === 'off' && d.provider === 'off') warnings.push('rulesMode is "off" and no decision model is set, so nothing will be classified. Use "final", or choose a provider.');
  if (raw['calibration'] !== undefined) {
    if ((CALIBRATION_MODES as readonly unknown[]).includes(raw['calibration'])) d.calibration = raw['calibration'] as CalibrationMode;
    else errors.push(`calibration must be one of ${CALIBRATION_MODES.join(', ')}. Using "${SHARED_DEFAULTS.calibration}".`);
  }
  if (raw['temperatures'] !== undefined) {
    const t = raw['temperatures'];
    if (!isObj(t)) errors.push('temperatures must be an object with one number per question. Using none.');
    else {
      for (const k of Object.keys(t)) {
        if (!(TEMPERATURE_KEYS as readonly string[]).includes(k)) { warnings.push(`Unknown temperature "${k}" was ignored. The questions are ${TEMPERATURE_KEYS.join(', ')}.`); continue; }
        const p = temperatureProblem(t[k], `temperatures.${k}`);
        if (p) errors.push(`${p} It was ignored.`);
        else d.temperatures[k as keyof Temperatures] = t[k] as number;
      }
    }
  }
  if (d.calibration === 'manual' && TEMPERATURE_KEYS.every((k) => d.temperatures[k] === undefined)) warnings.push(`calibration is "manual" but no temperature is set, so the answers are not scaled. Set temperatures from ${T_MIN} to ${T_MAX}.`);
  if (raw['images'] !== undefined) {
    const v = raw['images'];
    if ((IMAGE_MODES as readonly unknown[]).includes(v)) d.images = v as ImageMode;
    else if (typeof v === 'string' && IMAGE_MODE_MIGRATION[v]) {
      // The first picture design had `element` and `element+neighbours`: the nearest new value is used.
      d.images = IMAGE_MODE_MIGRATION[v]!;
      warnings.push(`images "${v}" is from an older version. Using "${d.images}", the nearest new value.`);
    } else errors.push(`images must be one of ${IMAGE_MODES.join(', ')}. Using "off".`);
  }
  if (raw['imageViews'] !== undefined) warnings.push('imageViews is from an older version and was ignored. The pictures are now the isolated one, an optional plan (imagePlan) and the context one.');
  if (raw['imageStyle'] !== undefined) {
    if ((IMAGE_STYLES as readonly unknown[]).includes(raw['imageStyle'])) d.imageStyle = raw['imageStyle'] as ImageStyle;
    else errors.push(`imageStyle must be one of ${IMAGE_STYLES.join(', ')}. Using "${SHARED_DEFAULTS.imageStyle}".`);
  }
  if (raw['imagePlan'] !== undefined) {
    if (typeof raw['imagePlan'] === 'boolean') d.imagePlan = raw['imagePlan'];
    else errors.push('imagePlan must be true or false. Using false.');
  }
  d.imageSize = int(raw, 'imageSize', d.imageSize, IMAGE_SIZE_MIN, IMAGE_SIZE_MAX, errors);
  if (d.imageSize % IMAGE_SIZE_STEP !== 0) {
    const snapped = Math.min(IMAGE_SIZE_MAX, Math.max(IMAGE_SIZE_MIN, Math.round(d.imageSize / IMAGE_SIZE_STEP) * IMAGE_SIZE_STEP));
    warnings.push(`imageSize ${d.imageSize} is not a multiple of ${IMAGE_SIZE_STEP}, which the vision model reads without a resize. Using ${snapped}.`);
    d.imageSize = snapped;
  }
  d.imageMargin = int(raw, 'imageMargin', d.imageMargin, IMAGE_MARGIN_MIN, IMAGE_MARGIN_MAX, errors);
  if (raw['geometryText'] !== undefined) {
    if ((GEOMETRY_TEXT_MODES as readonly unknown[]).includes(raw['geometryText'])) d.geometryText = raw['geometryText'] as GeometryText;
    else errors.push(`geometryText must be one of ${GEOMETRY_TEXT_MODES.join(', ')}. Using "off".`);
  }
  if (raw['geometryContext'] !== undefined) {
    if (typeof raw['geometryContext'] === 'boolean') d.geometryContext = raw['geometryContext'];
    else errors.push('geometryContext must be true or false. Using true.');
  }
  if (raw['geometryVector'] !== undefined) {
    if (typeof raw['geometryVector'] === 'boolean') d.geometryVector = raw['geometryVector'];
    else errors.push('geometryVector must be true or false. Using false.');
  }
  if (raw['reviewZoom'] !== undefined) {
    if (isReviewZoom(raw['reviewZoom'])) d.reviewZoom = raw['reviewZoom'];
    else errors.push(`reviewZoom must be one of ${REVIEW_ZOOMS.join(', ')}. Using "${DEFAULT_REVIEW_ZOOM}".`);
  }
  if (raw['answerMode'] !== undefined) {
    if (raw['answerMode'] === 'consensus') d.answerMode = 'consensus';
    else if (raw['answerMode'] === 'first') delete d.answerMode;
    else errors.push('answerMode must be "first" or "consensus". Using "first".');
  }
  if (d.geometryText === 'svg' && (d.provider === 'decision' || d.provider === 'webllm')) warnings.push('geometryText is not used by this provider: its premise is short. Use Jev or d3-edge for the SVG.');
  if (raw['jevImages'] !== undefined) {
    if (typeof raw['jevImages'] === 'boolean') d.jevImages = raw['jevImages'];
    else errors.push('jevImages must be true or false. Using false.');
  }

  // ---- d3 (Decision 3.0 d3-edge)
  const usesD3 = d.provider === 'd3';
  if (raw['d3Backend'] !== undefined) {
    if ((D3_BACKENDS as readonly unknown[]).includes(raw['d3Backend'])) d.d3Backend = raw['d3Backend'] as D3Backend;
    else errors.push(`d3Backend must be one of ${D3_BACKENDS.join(', ')}. Using "${D3_DEFAULTS.d3Backend}".`);
  }
  if (raw['d3Repo'] !== undefined) {
    const p = d3RepoProblem(raw['d3Repo']);
    if (p) errors.push(`d3Repo: ${p} Using ${D3_DEFAULTS.d3Repo}.`);
    else d.d3Repo = (raw['d3Repo'] as string).trim();
  }
  if (raw['d3Revision'] !== undefined) {
    const p = d3RevisionProblem(raw['d3Revision']);
    if (p) errors.push(`d3Revision: ${p} Using the pinned revision of ${D3_DEFAULTS.d3Repo}.`);
    else d.d3Revision = (raw['d3Revision'] as string).trim();
  }
  if (raw['d3HfEndpoint'] !== undefined) {
    if (typeof raw['d3HfEndpoint'] !== 'string') errors.push(`d3HfEndpoint must be text. Using ${D3_HF_ENDPOINT_DEFAULT}.`);
    else {
      const p = urlProblem(raw['d3HfEndpoint'], 'd3HfEndpoint');
      if (p) errors.push(`${p} Using ${D3_HF_ENDPOINT_DEFAULT}.`);
      else d.d3HfEndpoint = raw['d3HfEndpoint'].trim().replace(/\/+$/, '') || D3_HF_ENDPOINT_DEFAULT;
    }
  }
  if (raw['d3Device'] !== undefined) {
    if ((D3_DEVICES as readonly unknown[]).includes(raw['d3Device'])) d.d3Device = raw['d3Device'] as D3Device;
    else errors.push(`d3Device must be one of ${D3_DEVICES.join(', ')}. Using "auto".`);
  }
  if (raw['d3Endpoint'] !== undefined) {
    if (typeof raw['d3Endpoint'] !== 'string') errors.push(`d3Endpoint must be text. Using ${D3_ENDPOINT_DEFAULT}.`);
    else {
      const p = urlProblem(raw['d3Endpoint'], 'd3Endpoint');
      if (p) errors.push(`${p} Using ${D3_ENDPOINT_DEFAULT}.`);
      else d.d3Endpoint = raw['d3Endpoint'].trim();
    }
  }
  if (raw['d3Model'] !== undefined) {
    const m = raw['d3Model'];
    if (typeof m !== 'string' || !m.trim() || m.length > 100) errors.push(`d3Model must be a model id of 1 to 100 characters. Using ${D3_MODEL_DEFAULT}.`);
    else d.d3Model = m.trim();
  }
  d.d3MaxStateBytes = int(raw, 'd3MaxStateBytes', d.d3MaxStateBytes, 500, 64_000, errors);
  if (usesD3) {
    if (d.d3Backend === 'endpoint' && /^http:/i.test(d.d3Endpoint) && !isLocal(d.d3Endpoint)) warnings.push('The d3 endpoint uses http://, so the element data travel without encryption. Use https://.');
    if (d.d3Backend === 'browser' && /^http:/i.test(d.d3HfEndpoint) && !isLocal(d.d3HfEndpoint)) warnings.push('The d3 file address uses http://, so the model and any token travel without encryption. Use https://.');
    if (d.d3Backend === 'browser' && isBaseUrl(d.d3Repo) && /^http:/i.test(d.d3Repo) && !isLocal(d.d3Repo)) warnings.push('The d3 export address uses http://, so the model files travel without encryption. Use https://.');
    if (d.d3Backend === 'browser' && !isBaseUrl(d.d3Repo) && !isCommitHash(d.d3Revision)) warnings.push(`The d3 revision "${d.d3Revision}" is not a commit hash, so the files can change. Pin a commit hash when results must be repeatable.`);
    if (d.d3Backend === 'browser' && d.images !== 'off' && !isBaseUrl(d.d3Repo) && d.d3Repo === D3_REPO_DEFAULT) warnings.push('The default browser export of d3-edge reads text only, so the pictures are not sent. Use the endpoint backend, or an export with a vision graph (tools/export_d3_web.py).');
  }

  // ---- decision model (transformers.js)
  const usesDecision = d.provider === 'decision';
  if (raw['hfModel'] !== undefined) {
    const p = hfModelProblem(raw['hfModel']);
    if (p) errors.push(`hfModel: ${p} Using ${DECISION_DEFAULTS.hfModel}.`);
    else d.hfModel = (raw['hfModel'] as string).trim();
  }
  if (raw['decisionMode'] !== undefined) {
    if ((DECISION_MODES as readonly unknown[]).includes(raw['decisionMode'])) d.decisionMode = raw['decisionMode'] as DecisionMode;
    else errors.push(`decisionMode must be one of ${DECISION_MODES.join(', ')}. Using "nli".`);
  }
  if (raw['embedModel'] !== undefined) {
    const p = hfModelProblem(raw['embedModel']);
    if (p) errors.push(`embedModel: ${p} Using ${DECISION_DEFAULTS.embedModel}.`);
    else {
      d.embedModel = (raw['embedModel'] as string).trim();
      if (usesDecision && d.decisionMode === 'embed' && !embedModelInfo(d.embedModel)) warnings.push(`embedModel "${d.embedModel}" is not one of the tested embedding models. It must have ONNX weights for transformers.js feature extraction.`);
    }
  }
  if (raw['device'] !== undefined) {
    if ((DECISION_DEVICES as readonly unknown[]).includes(raw['device'])) d.device = raw['device'] as DecisionDevice;
    else errors.push(`device must be one of ${DECISION_DEVICES.join(', ')}. Using "auto".`);
  }
  if (raw['dtype'] !== undefined) {
    if ((DECISION_DTYPES as readonly unknown[]).includes(raw['dtype'])) d.dtype = raw['dtype'] as DecisionDtype;
    else errors.push(`dtype must be one of ${DECISION_DTYPES.join(', ')}. Using "auto" (q8 on WASM, fp16 on WebGPU when the GPU supports it).`);
  }
  if (raw['hfEndpoint'] !== undefined) {
    if (typeof raw['hfEndpoint'] !== 'string') errors.push(`hfEndpoint must be text. Using ${HF_DEFAULT_ENDPOINT}.`);
    else {
      const p = urlProblem(raw['hfEndpoint'], 'hfEndpoint');
      if (p) errors.push(`${p} Using ${HF_DEFAULT_ENDPOINT}.`);
      else d.hfEndpoint = raw['hfEndpoint'].trim().replace(/\/+$/, '') || HF_DEFAULT_ENDPOINT;
    }
  }
  if (usesDecision && /^http:/i.test(d.hfEndpoint) && !isLocal(d.hfEndpoint)) warnings.push('The Hugging Face endpoint uses http://, so the model and any token travel without encryption. Use https://.');
  if (raw['hypothesis'] !== undefined) {
    const h = raw['hypothesis'];
    if (!isObj(h)) errors.push('hypothesis must be an object with one sentence per question. Using the defaults.');
    else {
      for (const k of Object.keys(h)) if (!(HYPOTHESIS_KEYS as readonly string[]).includes(k)) warnings.push(`Unknown hypothesis "${k}" was ignored. The questions are ${HYPOTHESIS_KEYS.join(', ')}.`);
      for (const k of HYPOTHESIS_KEYS) {
        if (h[k] === undefined) continue;
        const p = hypothesisProblem(h[k], k);
        if (p) errors.push(`${p} Using the default.`);
        else d.hypothesis[k] = (h[k] as string).trim();
      }
    }
  }
  return { settings: toSettings(d), errors, warnings };
}

/** The label that a person sees for the effective minimum confidence. */
export function effectiveMinConfidence(s: ClassifyShared, schemaMin: number): number {
  return s.minConfidence ?? schemaMin;
}
