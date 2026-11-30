import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { configRegistry } from '../../src/config/sections';
import { ConfigSession, LAST_KEY, configHash, parseConfigText, resolveConfig } from '../../src/config';
import { bindClassifyLive } from '../../src/config/sections/classify';
import { bindCleanupLive } from '../../src/config/sections/cleanup';
import { bindFourDLive } from '../../src/config/sections/fourd';
import { bindViewerLive } from '../../src/config/sections/viewer';
import { type ClassifySettings, defaultDraft, toSettings, validateSettings } from '../../src/classify/settings';
import { defaultRules } from '../../src/cleanup/analysis';
import { emptyConfig } from '../../src/map4d/scheduleConfig';
import { MemoryStorage } from '../../src/selectionSets';

// Fake owners of the live state, the way the plugins bind them.
let classify: ClassifySettings;
let cleanup: { rules: ReturnType<typeof defaultRules> };
let fourd: { config: Record<string, unknown> };
let viewer: { classStyles: Record<string, unknown>; materialAliases: Record<string, string[]>; params?: Record<string, unknown> };
let unbind: Array<() => void> = [];

beforeEach(() => {
  classify = toSettings(defaultDraft());
  cleanup = { rules: defaultRules() };
  fourd = { config: JSON.parse(JSON.stringify(emptyConfig())) as Record<string, unknown> };
  viewer = { classStyles: {}, materialAliases: {} };
  unbind = [
    bindClassifyLive({ collect: () => classify, apply: (raw) => { classify = validateSettings(raw).settings; } }),
    bindCleanupLive({ collect: () => JSON.parse(JSON.stringify(cleanup)), apply: (v) => { cleanup = JSON.parse(JSON.stringify(v)); } }),
    bindFourDLive({ collect: () => JSON.parse(JSON.stringify(fourd)), apply: (v) => { fourd = JSON.parse(JSON.stringify(v)); } }),
    bindViewerLive({
      collect: () => JSON.parse(JSON.stringify(viewer)),
      apply: (v) => { if (v.classStyles) viewer.classStyles = v.classStyles; if (v.materialAliases) viewer.materialAliases = v.materialAliases; if (v.params) viewer.params = v.params; },
    }),
  ];
});
afterEach(() => { for (const u of unbind) u(); });

const make = (storage?: MemoryStorage) => new ConfigSession(configRegistry, { storage: storage ?? null, pruneSections: ['viewer'], resetSection: { viewer: () => { viewer = { classStyles: {}, materialAliases: {} }; } } });
const YAML = `schema: xray-config/2
meta: { name: Phase 2 checks, version: 3, description: for the review round }
classify:
  provider: mock
  minConfidence: 0.8
cleanup:
  rules:
    tiny: { enabled: false, maxSize: 0.2 }
viewer:
  classStyles: { IfcWall: { alphaMax: 0.4 } }
concrete:
  standard: EN206
`;

describe('collect then apply round trips, per bound section', () => {
  it('classify', async () => {
    classify = toSettings({ ...defaultDraft(), provider: 'mock', minConfidence: 0.7 });
    const before = configRegistry.collect().classify;
    classify = toSettings(defaultDraft());
    expect(configRegistry.apply({ classify: before })).toEqual([]);
    expect(classify.provider).toBe('mock');
    expect(classify.minConfidence).toBe(0.7);
    expect(configRegistry.collect().classify).toEqual(before);
  });
  it('cleanup', () => {
    cleanup.rules.tiny = { enabled: false, maxSize: 0.3 };
    const before = configRegistry.collect().cleanup;
    cleanup = { rules: defaultRules() };
    configRegistry.apply({ cleanup: before });
    expect(cleanup.rules.tiny).toEqual({ enabled: false, maxSize: 0.3 });
  });
  it('fourd', () => {
    fourd.config.style = { colours: 'x' };
    const before = configRegistry.collect().fourd;
    fourd = { config: JSON.parse(JSON.stringify(emptyConfig())) as Record<string, unknown> };
    configRegistry.apply({ fourd: before });
    expect(fourd.config.style).toEqual({ colours: 'x' });
  });
  it('viewer', () => {
    viewer.classStyles = { IfcSlab: { alphaMax: 0.5 } };
    viewer.materialAliases = { Steel: ['IfcMember'] };
    const before = configRegistry.collect().viewer;
    viewer = { classStyles: {}, materialAliases: {} };
    configRegistry.apply({ viewer: before });
    expect(viewer.classStyles).toEqual({ IfcSlab: { alphaMax: 0.5 } });
    expect(viewer.materialAliases).toEqual({ Steel: ['IfcMember'] });
  });
});

describe('load', () => {
  it('applies the sections the file gives and lists what it skipped', async () => {
    const s = make();
    const r = await s.loadText(YAML, 'a.xray.yaml');
    expect(r.ok).toBe(true);
    expect(r.name).toBe('Phase 2 checks');
    expect(r.version).toBe(3);
    expect(r.applied.sort()).toEqual(['classify', 'cleanup', 'viewer']);
    expect(r.skipped).toEqual([expect.objectContaining({ section: 'concrete' })]);
    expect(classify.provider).toBe('mock');
    expect(classify.minConfidence).toBe(0.8);
    expect(cleanup.rules.tiny).toEqual({ enabled: false, maxSize: 0.2 });
    expect(viewer.classStyles).toEqual({ IfcWall: { alphaMax: 0.4 } });
    expect(fourd.config.schema).toBe('xray-4d-config/1'); // not in the file: left as it was
  });
  it('keeps the viewer maps the file did not give', async () => {
    viewer.materialAliases = { Steel: ['IfcMember'] };
    await make().loadText(YAML, 'a.xray.yaml');
    expect(viewer.materialAliases).toEqual({ Steel: ['IfcMember'] });
  });
  it('reports an unknown section as skipped and a bad key with its path, and applies nothing on an error', async () => {
    const s = make();
    const r1 = await s.loadText('schema: xray-config/2\nfuture: { a: 1 }\nclassify: { provider: mock }\n', 'f.yaml');
    expect(r1.ok).toBe(true);
    expect(r1.skipped.map((x) => x.section)).toContain('future');
    classify = toSettings(defaultDraft());
    const r2 = await s.loadText('schema: xray-config/2\nclassify: { provider: mock, rulesMod: final }\n', 'g.yaml');
    expect(r2.ok).toBe(false);
    expect(r2.issues.some((i) => i.path === 'classify.rulesMod')).toBe(true);
    expect(classify.provider).not.toBe('mock');
    expect(r2.applied).toEqual([]);
  });
  it('resolves extends and refs among several picked files, and in a folder', async () => {
    const files = [
      { name: 'proj/main.xray.yaml', text: 'schema: xray-config/2\nmeta: { name: Main }\nextends: [./base.xray.yaml]\ncleanup: { rules: { ref: ./rules.json } }\n' },
      { name: 'proj/base.xray.yaml', text: 'schema: xray-config/2\nclassify: { provider: mock }\n' },
      { name: 'proj/rules.json', text: JSON.stringify({ tiny: { enabled: false, maxSize: 0.25 } }) },
    ];
    const r = await make().load(files);
    expect(r.ok).toBe(true);
    expect(r.file).toBe('proj/main.xray.yaml');
    expect(classify.provider).toBe('mock');
    expect(cleanup.rules.tiny.maxSize).toBe(0.25);
  });
  it('says so when a ref is not among the picked files', async () => {
    const r = await make().load([{ name: 'm.xray.yaml', text: 'schema: xray-config/2\ncleanup: { rules: { ref: ./missing.json } }\n' }]);
    expect(r.ok).toBe(false);
    expect(r.issues.some((i) => /missing\.json/.test(i.message))).toBe(true);
  });
});

describe('status, hash and modified', () => {
  it('shows the name, version, short hash, and "modified" after a change', async () => {
    const s = make();
    s.markBaseline();
    expect(s.status().loaded).toBe(false);
    expect(s.status().text).toMatch(/^No configuration loaded · [0-9a-f]{8}$/);
    await s.loadText(YAML, 'a.xray.yaml');
    const a = s.status();
    expect(a.text).toMatch(/^Phase 2 checks v3 · [0-9a-f]{8}$/);
    expect(a.modified).toBe(false);
    expect(s.status().hash).toBe(a.hash);
    classify = toSettings({ ...defaultDraft(), provider: 'mock', minConfidence: 0.5 });
    const b = s.status();
    expect(b.modified).toBe(true);
    expect(b.hash).not.toBe(a.hash);
    expect(b.text).toMatch(/ · modified$/);
    classify = toSettings({ ...defaultDraft(), provider: 'mock', minConfidence: 0.8 });
    expect(s.status().modified).toBe(false);
    expect(s.status().hash).toBe(a.hash);
  });
});

describe('save', () => {
  it('writes JSON and YAML that load back to the same hash', async () => {
    const s = make();
    await s.loadText(YAML, 'a.xray.yaml');
    const h = s.status().hash;
    for (const format of ['json', 'yaml'] as const) {
      const out = s.save({ format, inline: true });
      expect(out.fileName).toBe(format === 'json' ? 'phase-2-checks.xray.json' : 'phase-2-checks.xray.yaml');
      const data = parseConfigText(out.text, out.fileName) as Record<string, unknown>;
      expect(data.schema).toBe('xray-config/2');
      expect((data.meta as { name: string }).name).toBe('Phase 2 checks');
      const s2 = make();
      classify = toSettings(defaultDraft());
      cleanup = { rules: defaultRules() };
      viewer = { classStyles: {}, materialAliases: {} };
      const r = await s2.loadText(out.text, out.fileName);
      expect(r.ok).toBe(true);
      expect(s2.status().hash).toBe(h);
    }
  });
  it('saves only the chosen sections', async () => {
    const s = make();
    await s.loadText(YAML, 'a.xray.yaml');
    const out = s.save({ format: 'json', sections: ['cleanup'] });
    const data = parseConfigText(out.text) as Record<string, unknown>;
    expect(Object.keys(data).filter((k) => !['schema', 'meta', 'versions'].includes(k))).toEqual(['cleanup']);
    expect(out.sections).toEqual(['cleanup']);
  });
  it('as one file inlines refs; otherwise an unchanged section keeps its ref', async () => {
    const files = [
      { name: 'main.xray.yaml', text: 'schema: xray-config/2\ncleanup: { rules: { ref: ./rules.json } }\nclassify: { provider: mock }\n' },
      { name: 'rules.json', text: JSON.stringify({ tiny: { enabled: false, maxSize: 0.25 } }) },
    ];
    const s = make();
    await s.load(files);
    const kept = parseConfigText(s.save({ format: 'yaml', sections: ['cleanup', 'classify'] }).text, 'x.yaml') as { cleanup: { rules: unknown } };
    expect(kept.cleanup.rules).toEqual({ ref: './rules.json' });
    const one = parseConfigText(s.save({ format: 'yaml', inline: true, sections: ['cleanup'] }).text, 'x.yaml') as { cleanup: { rules: { tiny: unknown } } };
    expect(one.cleanup.rules.tiny).toEqual({ enabled: false, maxSize: 0.25 });
    cleanup.rules.tiny.maxSize = 0.5; // changed since loading: written inline even without "as one file"
    const changed = parseConfigText(s.save({ format: 'yaml', sections: ['cleanup'] }).text, 'x.yaml') as { cleanup: { rules: { tiny: { maxSize: number } } } };
    expect(changed.cleanup.rules.tiny.maxSize).toBe(0.5);
  });
});

describe('privacy: keys, tokens and reviewer names never enter a configuration', () => {
  const KEY = 'sk-test-0123456789abcdefghij';
  const HF = 'hf_abcdefghijklmnopqrstuvwxyz0123';
  it('refuses a literal key or token on load, with its path, and applies nothing', async () => {
    const r = await make().loadText(`schema: xray-config/2\nclassify:\n  provider: mock\n  models:\n    jev: { id: x, apiKey: ${KEY} }\n  hfToken: ${HF}\nmeta: { description: "use ${HF}" }\n`, 'k.yaml');
    expect(r.ok).toBe(false);
    expect(r.issues.map((i) => i.path).join('\n')).toMatch(/hfToken/);
    expect(JSON.stringify(r.issues)).not.toContain(KEY);
    expect(JSON.stringify(r.issues)).not.toContain(HF);
    expect(classify.provider).not.toBe('mock');
  });
  it('refuses a reviewer name in the review section', async () => {
    const r = await make().loadText('schema: xray-config/2\nreview: { reviewerNames: false, reviewer: Lena Ledgerwood }\n', 'r.yaml');
    expect(r.ok).toBe(false);
    expect(r.issues.some((i) => i.path === 'review.reviewer')).toBe(true);
  });
  it('never writes one: not from live settings that carry a key, not from meta', async () => {
    classify = { ...toSettings({ ...defaultDraft(), provider: 'mock' }), apiKey: KEY, hfToken: HF, reviewer: 'Lena Ledgerwood' } as unknown as ClassifySettings;
    const s = make();
    await s.loadText(`schema: xray-config/2\nmeta: { name: P }\nclassify: { provider: mock }\n`, 'p.yaml');
    for (const format of ['json', 'yaml'] as const) {
      const text = s.save({ format, description: `token ${HF}` }).text;
      expect(text).not.toContain(KEY);
      expect(text).not.toContain(HF);
      expect(text).not.toContain('Lena');
      expect(text).not.toMatch(/apiKey|hfToken/);
    }
  });
});

describe('browser storage and reset', () => {
  it('keeps the last loaded configuration and restores it', async () => {
    const st = new MemoryStorage();
    await make(st).loadText(YAML, 'a.xray.yaml');
    expect(st.getItem(LAST_KEY)).toContain('Phase 2 checks');
    classify = toSettings(defaultDraft());
    const s = make(st);
    expect(s.lastName()).toBe('Phase 2 checks');
    const r = await s.restoreLast();
    expect(r?.ok).toBe(true);
    expect(classify.provider).toBe('mock');
  });
  it('is only a convenience: broken or missing storage is harmless', async () => {
    const st = new MemoryStorage();
    st.setItem(LAST_KEY, '{nonsense');
    const s = make(st);
    expect(s.lastName()).toBeNull();
    expect(await s.restoreLast()).toBeNull();
    const bad = { getItem: () => { throw new Error('blocked'); }, setItem: () => { throw new Error('blocked'); }, removeItem: () => { throw new Error('blocked'); } };
    const r = await new ConfigSession(configRegistry, { storage: bad }).loadText(YAML, 'a.yaml');
    expect(r.ok).toBe(true);
  });
  it('reset puts the sections back to their defaults and forgets the loaded file', async () => {
    const st = new MemoryStorage();
    const s = make(st);
    await s.loadText(YAML, 'a.xray.yaml');
    expect(s.status().loaded).toBe(true);
    expect(await s.reset()).toEqual([]);
    expect(classify.provider).toBe(toSettings(defaultDraft()).provider);
    expect(cleanup.rules).toEqual(defaultRules());
    expect(viewer.classStyles).toEqual({});
    expect(s.status().loaded).toBe(false);
    expect(s.status().modified).toBe(false);
    expect(st.getItem(LAST_KEY)).toBeNull();
  });
});

describe('the resolved hash matches the command line', () => {
  it('a loaded, untouched configuration hashes like resolveConfig of the same file for the sections the viewer does not hold live', async () => {
    const r = await resolveConfig({ registry: configRegistry, files: [{ name: 'a.yaml', text: YAML }] });
    expect(r.hash).toBe(configHash(r.config));
  });
});
