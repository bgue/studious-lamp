import { describe, expect, it } from 'vitest';
import { configRegistry } from '../../src/config/sections';
import { canonicalConfig, configHash, findSecrets, parseConfigText, parseYaml, resolveConfig, stringifyConfig, stringifyYaml } from '../../src/config';
import { bindClassifyLive, draftToSection, sectionToDraft } from '../../src/config/sections/classify';
import { bindCleanupLive } from '../../src/config/sections/cleanup';
import { bindFourDLive } from '../../src/config/sections/fourd';
import { bindViewerLive } from '../../src/config/sections/viewer';
import { type ClassifySettings, defaultDraft, toDraft, toSettings, validateSettings } from '../../src/classify/settings';
import { defaultRules } from '../../src/cleanup/analysis';

const NAMES = ['identity', 'classify', 'concrete', 'review', 'ifcSave', 'fourd', 'cleanup', 'viewer', 'issues'];
const resolve = (overrides?: Record<string, unknown>, text?: string) => resolveConfig({ registry: configRegistry, overrides, files: text ? [{ name: 'f.yaml', text }] : [] });
const paths = async (text: string) => (await resolve(undefined, text)).issues.filter((i) => i.severity === 'error').map((i) => i.path);

describe('every section is registered, with defaults that validate', () => {
  it('registers the sections of the spec', () => {
    expect(configRegistry.sections().map((s) => s.name)).toEqual(NAMES);
  });
  for (const name of NAMES) {
    it(`${name}: defaults are valid and a fresh object each time`, () => {
      const s = configRegistry.get(name)!;
      expect(s.validate(s.defaults(), name)).toEqual([]);
      expect(s.defaults()).not.toBe(s.defaults());
      expect(s.defaults()).toEqual(s.defaults());
      expect(Object.isFrozen(s.defaults())).toBe(false);
    });
    it(`${name}: defaults, canonical JSON, parse, equal (and the same through JSON text and YAML text)`, () => {
      const s = configRegistry.get(name)!;
      const d = s.defaults();
      const canon = canonicalConfig({ [name]: d });
      expect(JSON.parse(canon)).toEqual({ [name]: JSON.parse(JSON.stringify(d)) });
      expect(parseConfigText(canon, 'x.json')).toEqual({ [name]: d });
      expect(parseYaml(stringifyYaml({ [name]: d }))).toEqual({ [name]: d });
      expect(parseConfigText(stringifyConfig({ [name]: d }, { registry: configRegistry, format: 'yaml' }), 'x.yaml')).toEqual({ [name]: d });
      expect(s.validate((parseConfigText(canon, 'x.json') as Record<string, unknown>)[name], name)).toEqual([]);
    });
  }
  it('resolves to the defaults of every section, with one hash for JSON and YAML forms', async () => {
    const r = await resolve();
    expect(r.ok).toBe(true);
    expect(r.issues).toEqual([]);
    // an optional section that holds only its defaults is left out, so the hash of older files stays
    for (const n of NAMES) expect(r.config[n]).toEqual(configRegistry.get(n)!.optional ? undefined : configRegistry.get(n)!.defaults());
    const asJson = stringifyConfig(r.config, { registry: configRegistry });
    const asYaml = stringifyConfig(r.config, { registry: configRegistry, format: 'yaml' });
    expect((await resolveConfig({ registry: configRegistry, files: [{ name: 'a.json', text: asJson }] })).hash).toBe(r.hash);
    expect((await resolveConfig({ registry: configRegistry, files: [{ name: 'a.yaml', text: asYaml }] })).hash).toBe(r.hash);
  });
  it('pins the default hash', async () => {
    expect((await resolve()).hash).toBe('f02f365c4cd05d391c31103eb890fcd256b9b0a19083a82240f15de35f2ef978');
  });
});

describe('validation errors carry paths', () => {
  const cases: Array<[string, string, string]> = [
    ['unknown section key', 'classify:\n  provder: off\n', 'classify.provder'],
    ['bad provider', 'classify:\n  provider: gpt\n', 'classify.provider'],
    ['bad calibration mode', 'classify:\n  calibration: { mode: sometimes }\n', 'classify.calibration.mode'],
    ['temperature range', 'classify:\n  calibration: { mode: manual, temperatures: { discipline: 99 } }\n', 'classify.calibration.temperatures.discipline'],
    ['unknown facet', 'classify:\n  facets: { Trde: { on: true } }\n', 'classify.facets.Trde'],
    ['facet threshold', 'classify:\n  facets: { Trade: { reviewBelow: 2 } }\n', 'classify.facets.Trade.reviewBelow'],
    ['batch size', 'classify:\n  batch: { batchSize: 0 }\n', 'classify.batch.batchSize'],
    ['revision pin', 'classify:\n  models: { decision: { revision: main } }\n', 'classify.models.decision.revision'],
    ['endpoint', 'classify:\n  models: { jev: { endpoint: "ftp://x" } }\n', 'classify.models.jev.endpoint'],
    ['auth form', 'classify:\n  models: { jev: { auth: { env: "not a name" } } }\n', 'classify.models.jev.auth.env'],
    ['min confidence', 'classify:\n  minConfidence: 1.5\n', 'classify.minConfidence'],
    ['concrete standard', 'concrete:\n  standard: DIN\n', 'concrete.standard'],
    ['concrete role', 'concrete:\n  ratioEstimates: { BEAMM: 100 }\n', 'concrete.ratioEstimates.BEAMM'],
    ['concrete ratio', 'concrete:\n  ratioEstimates: { BEAM: -1 }\n', 'concrete.ratioEstimates.BEAM'],
    ['cover table', 'concrete:\n  coverTable: { en: { exposure: { XC1: 999 } } }\n', 'concrete.coverTable.en.exposure.XC1'],
    ['review order', 'review:\n  order: random\n', 'review.order'],
    ['reviewer names', 'review:\n  reviewerNames: true\n', 'review.reviewerNames'],
    ['reviewers in save', 'ifcSave:\n  includeReviewers: true\n', 'ifcSave.includeReviewers'],
    ['save flag type', 'ifcSave:\n  includeFacets: yes please\n', 'ifcSave.includeFacets'],
    ['4D config', 'fourd:\n  config: { schema: nope }\n', 'fourd.config'],
    ['cleanup metric', 'cleanup:\n  rules: { floating: { metric: weight } }\n', 'cleanup.rules.floating.metric'],
    ['cleanup factor', 'cleanup:\n  rules: { strays: { factor: 0 } }\n', 'cleanup.rules.strays.factor'],
    ['cleanup unknown', 'cleanup:\n  rules: { tinny: {} }\n', 'cleanup.rules.tinny'],
    ['class style', 'viewer:\n  classStyles: { IfcWall: { alphaMax: 3 } }\n', 'viewer.classStyles.IfcWall.alphaMax'],
    ['alias', 'viewer:\n  materialAliases: { Steel: IfcMember }\n', 'viewer.materialAliases.Steel'],
    ['keymap chord', 'viewer:\n  keymap: { bindings: { view.top: ["Ctrl+"] } }\n', 'viewer.keymap.bindings.view.top[0]'],
    ['params schema', 'viewer:\n  params: { schema: other/1 }\n', 'viewer.params.schema'],
  ];
  for (const [what, text, path] of cases) {
    it(what, async () => {
      const r = await resolve(undefined, text);
      expect(r.ok).toBe(false);
      expect(r.hash).toBeUndefined();
      expect(r.issues.map((i) => i.path)).toContain(path);
    });
  }
  it('suggests the near name for a misspelt key', async () => {
    const r = await resolve(undefined, 'ifcSave: { includeFacet: true }\nviewer: { keymaps: {} }\n');
    expect(r.issues.find((i) => i.path === 'ifcSave.includeFacet')?.message).toMatch(/did you mean includeFacets/);
    expect(r.issues.find((i) => i.path === 'viewer.keymaps')?.message).toMatch(/did you mean keymap/);
  });
  it('accepts valid content in every section', async () => {
    const r = await resolve(undefined, `
identity: { resolution: 20 }
classify:
  provider: jev
  models: { jev: { id: jev-1.13.0, endpoint: "https://jev.example.org/v1", auth: { env: XRAY_JEV_KEY } }, decision: { revision: 3c1a2b0 } }
  calibration: { mode: manual, temperatures: { discipline: 1.4 } }
  minConfidence: 0.6
  facets: { Trade: { on: true, reviewBelow: 0.7 } }
  batch: { batchSize: 16, maxCalls: 5000, learn: { on: true, agreeAbove: 0.9 } }
  seed: 7
concrete: { standard: ACI318, ratioEstimates: { BEAM: 180 } }
review: { order: review, acceptSignature: false, zoom: room }
ifcSave: { includeFourD: false }
cleanup: { rules: { floating: { threshold: 1 } } }
viewer:
  classStyles: { Steel: { alphaMax: 0.8, color: [0.5, 0.5, 0.5] } }
  materialAliases: { Steel: [IfcMember, "IfcBeam:steel"] }
  keymap: { schema: xray-keymap/1, bindings: { view.top: ["Ctrl+K"] } }
`);
    expect(r.issues.filter((i) => i.severity === 'error')).toEqual([]);
    expect(r.ok).toBe(true);
    expect((r.config.concrete as { ratioEstimates: Record<string, number> }).ratioEstimates.BEAM).toBe(180);
  });
  it('turns a classifier warning into a warning with a path', async () => {
    const r = await resolve({ classify: { provider: 'jev', models: { jev: { endpoint: 'http://example.org/v1' } } } });
    expect(r.ok).toBe(true);
    expect(r.issues.some((i) => i.severity === 'warning' && i.path.startsWith('classify'))).toBe(true);
  });
});

describe('the hash changes when a setting in any section changes', () => {
  const leaves = (v: unknown, p: string, out: Array<[string, unknown]>): Array<[string, unknown]> => {
    if (v && typeof v === 'object' && !Array.isArray(v) && Object.keys(v).length) for (const [k, x] of Object.entries(v)) leaves(x, `${p}.${k}`, out);
    else out.push([p, v]);
    return out;
  };
  const bump = (v: unknown): unknown => (typeof v === 'number' ? v + 1 : typeof v === 'boolean' ? !v : typeof v === 'string' ? v + 'x' : Array.isArray(v) ? [...v, 'x'] : { z: 1 });
  const setAt = (cfg: Record<string, unknown>, path: string, v: unknown): Record<string, unknown> => {
    const out = JSON.parse(JSON.stringify(cfg)) as Record<string, unknown>;
    const parts = path.split('.');
    let cur = out;
    for (const k of parts.slice(0, -1)) cur = cur[k] as Record<string, unknown>;
    cur[parts.at(-1)!] = v;
    return out;
  };
  it('every default leaf of every section is part of the hash', async () => {
    const base = (await resolve()).config;
    const guard = { allowPaths: configRegistry.secretAllowPaths() };
    const h0 = configHash(base, guard);
    let n = 0;
    for (const name of NAMES) for (const [p, v] of leaves(base[name], name, [])) {
      n++;
      expect(configHash(setAt(base, p, bump(v)), guard), p).not.toBe(h0);
    }
    expect(n).toBeGreaterThan(100);
  });
  it('one valid change per section, resolved, gives a new hash each time', async () => {
    const h0 = (await resolve()).hash;
    const changes: Record<string, unknown> = {
      identity: { resolution: 20 }, classify: { rulesMode: 'off', provider: 'mock' }, concrete: { standard: 'ACI318' }, review: { order: 'location' },
      ifcSave: { includeFourD: false }, fourd: { config: { schema: 'xray-4d-config/1', schedule: { project: 'P' } } }, cleanup: { rules: { tiny: { maxSize: 0.1 } } },
      viewer: { classStyles: { IfcWall: { alphaMax: 0.5 } } },
    };
    const seen = new Set<string | undefined>([h0]);
    for (const [name, v] of Object.entries(changes)) {
      const r = await resolve({ [name]: v });
      expect(r.issues.filter((i) => i.severity === 'error'), name).toEqual([]);
      expect(seen.has(r.hash), name).toBe(false);
      seen.add(r.hash);
    }
  });
  it('a different keymap changes the hash (its key names are hashed, not stripped)', async () => {
    const a = await resolve({ viewer: { keymap: { bindings: { 'view.top': ['Ctrl+K'] } } } });
    const b = await resolve({ viewer: { keymap: { bindings: { 'view.top': ['Ctrl+J'] } } } });
    expect(a.ok && b.ok).toBe(true);
    expect(a.hash).not.toBe(b.hash);
  });
  it('meta, versions and auth do not change it', async () => {
    const h = (await resolve()).hash;
    expect((await resolve(undefined, 'meta: { name: x }\nversions: { classify: 1 }\n')).hash).toBe(h);
    expect((await resolve({ classify: { models: { jev: { auth: { env: 'XRAY_JEV_KEY' } } } } })).hash).toBe(h);
  });
});

describe('a configuration with every section passes the secrets test', () => {
  const full = `
identity: { resolution: 20 }
classify:
  provider: jev
  models: { jev: { endpoint: "https://jev.example.org/v1", auth: { env: XRAY_JEV_KEY } }, d3: { auth: { env: XRAY_D3_KEY } } }
  hfEndpoint: https://huggingface.co
viewer:
  keymap: { bindings: { toggle.key: ["Ctrl+K", "Shift+F2"], token: ["Alt+T"] } }
`;
  it('finds nothing, with the exemptions the sections declare', async () => {
    const r = await resolve(undefined, full);
    expect(r.ok).toBe(true);
    expect(findSecrets(r.config, { allowPaths: configRegistry.secretAllowPaths() })).toEqual([]);
    expect(configRegistry.secretAllowPaths()).toEqual(['viewer.keymap']);
    expect(stringifyConfig(r.config, { registry: configRegistry })).toContain('XRAY_JEV_KEY');
  });
  it('the default of every section has no key-like literal', async () => {
    expect(findSecrets((await resolve()).config, { allowPaths: configRegistry.secretAllowPaths() })).toEqual([]);
    expect(findSecrets(configRegistry.collect())).toEqual([]);
  });
  it('refuses a literal key in any section, without echoing it', async () => {
    const LIT = 'sup3r-s3cret-value-123';
    for (const text of [`classify:\n  models: { jev: { auth: { token: ${LIT} } } }\n`, `classify:\n  hfToken: ${LIT}\n`, `concrete:\n  apiKey: ${LIT}\n`, `viewer:\n  params: { password: ${LIT} }\n`, `fourd:\n  config: { secret: ${LIT} }\n`]) {
      const r = await resolve(undefined, text);
      expect(r.ok, text).toBe(false);
      expect(JSON.stringify(r)).not.toContain(LIT);
    }
  });
  it('collected settings never hold an API key, a token or a reviewer name', () => {
    const t = JSON.stringify(configRegistry.collect());
    expect(t).not.toMatch(/apiKey|hfToken|reviewer/i);
  });
});

describe('collect and apply through live bindings', () => {
  it('classify: settings of the viewer map onto the section and back', () => {
    const settings = toSettings({ ...defaultDraft(), provider: 'jev', endpoint: 'https://jev.example.org/v1', model: 'jev-1.13.0', rulesMode: 'off', calibration: 'manual', temperatures: { discipline: 1.4 }, minConfidence: 0.7, imageSize: 320, geometryVector: true, concurrency: 3 });
    const section = draftToSection(toDraft(settings));
    expect(configRegistry.get('classify')!.validate(section, 'classify').filter((i) => i.severity === 'error')).toEqual([]);
    expect(section.provider).toBe('jev');
    expect(section.models.jev.endpoint).toBe('https://jev.example.org/v1');
    expect(section.calibration).toEqual({ mode: 'manual', temperatures: { discipline: 1.4 } });
    expect(section.minConfidence).toBe(0.7);
    expect(section.images.size).toBe(320);
    expect(section.concurrency).toBe(3);
    const back = sectionToDraft(section);
    expect(toSettings(back)).toEqual(settings);
    expect(validateSettings(JSON.parse(JSON.stringify(toSettings(back)))).errors).toEqual([]);
  });
  it('classify: a section without minConfidence uses the schema value; the schema address and the zoom survive an apply', () => {
    const live = { ...defaultDraft(), schemaUrl: 'https://example.org/schema.json', reviewZoom: 'room' as const, minConfidence: 0.9 };
    const next = sectionToDraft(configRegistry.get('classify')!.defaults(), live);
    expect(next.minConfidence).toBeNull();
    expect(next.schemaUrl).toBe('https://example.org/schema.json');
    expect(next.reviewZoom).toBe('room');
  });
  it('classify and review: collect, then apply, through the bound service', async () => {
    let held: ClassifySettings = toSettings(defaultDraft());
    const applied: unknown[] = [];
    const unbind = bindClassifyLive({ collect: () => held, apply: (raw) => { applied.push(raw); held = validateSettings(raw).settings; } });
    try {
      held = toSettings({ ...defaultDraft(), provider: 'mock', reviewZoom: 'storey' });
      const collected = configRegistry.collect();
      expect((collected.classify as { provider: string }).provider).toBe('mock');
      expect((collected.review as { zoom: string }).zoom).toBe('storey');
      const r = await resolve({ classify: { provider: 'off', minConfidence: 0.8 }, review: { zoom: 'close' } });
      expect(r.ok).toBe(true);
      expect(configRegistry.apply(r.config).filter((i) => i.path === 'classify' || i.path === 'review')).toEqual([]);
      expect(held.provider).toBe('off');
      expect(held.minConfidence).toBe(0.8);
      expect(held.reviewZoom).toBe('close');
    } finally { unbind(); }
    // unbound: collect answers the defaults, apply does nothing
    expect(configRegistry.collect().classify).toEqual(configRegistry.get('classify')!.defaults());
    expect(applied.length).toBeGreaterThan(0);
  });
  it('cleanup, fourd and viewer: bound state is collected and applied', () => {
    const state: Record<string, unknown> = { cleanup: { rules: { ...defaultRules(), tiny: { enabled: false, maxSize: 0.2 } } } };
    const un = [
      bindCleanupLive({ collect: () => state.cleanup as never, apply: (v) => { state.cleanup = v; } }),
      bindFourDLive({ collect: () => ({ config: { schema: 'xray-4d-config/1' } }), apply: (v) => { state.fourd = v; } }),
      bindViewerLive({ collect: () => ({ classStyles: { IfcWall: { alphaMax: 0.4 } }, materialAliases: {} }), apply: (v) => { state.viewer = v; } }),
    ];
    try {
      const c = configRegistry.collect();
      expect((c.cleanup as { rules: { tiny: { maxSize: number } } }).rules.tiny.maxSize).toBe(0.2);
      expect((c.viewer as { classStyles: unknown }).classStyles).toEqual({ IfcWall: { alphaMax: 0.4 } });
      expect(configRegistry.apply({ cleanup: { rules: defaultRules() }, fourd: { config: { schema: 'xray-4d-config/1' } }, viewer: { classStyles: { A: { hidden: true } }, materialAliases: {}, keymap: { bindings: {} } } })).toEqual([]);
      expect(state.cleanup).toEqual({ rules: defaultRules() });
      expect(state.fourd).toEqual({ config: { schema: 'xray-4d-config/1' } });
      expect((state.viewer as { classStyles: unknown }).classStyles).toEqual({ A: { hidden: true } });
    } finally { for (const u of un) u(); }
  });
  it('sections without live settings have no collect or apply', () => {
    for (const n of ['concrete', 'ifcSave']) {
      expect(configRegistry.get(n)!.collect).toBeUndefined();
      expect(configRegistry.get(n)!.apply).toBeUndefined();
    }
  });
});
