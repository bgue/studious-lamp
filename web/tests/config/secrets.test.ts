import { describe, expect, it } from 'vitest';
import { canonicalConfig, configHash, createRegistry, findSecrets, resolveConfig, stringifyConfig } from '../../src/config';

const HF = 'hf_' + 'A1b2C3d4E5f6G7h8I9j0K1l2';
const LIT = 'sup3r-s3cret-value-123';

describe('secrets never appear', () => {
  const cfg = { classify: { models: { jev: { id: 'j', endpoint: 'https://x', auth: { env: 'XRAY_JEV_KEY', token: LIT } }, hf: { apiKey: LIT } }, note: HF, hfToken: HF }, viewer: { keymap: { bindings: [{ key: 'a' }] } } };

  it('finds key-like fields and token-looking strings by path only', () => {
    expect(findSecrets(cfg, { allowPaths: ['viewer.keymap'] }).sort()).toEqual(['classify.hfToken', 'classify.models.hf.apiKey', 'classify.models.jev.auth.token', 'classify.note']);
  });
  it('refuses a file with a literal key and does not echo the value', async () => {
    for (const [name, text] of [['a.yaml', `classify:\n  hfToken: ${LIT}\n`], ['b.json', JSON.stringify({ x: { password: LIT } })], ['c.yaml', `x: ${HF}\n`]] as const) {
      const r = await resolveConfig({ registry: createRegistry(), files: [{ name, text }] });
      expect(r.ok).toBe(false);
      expect(r.hash).toBeUndefined();
      expect(JSON.stringify(r)).not.toContain(LIT);
      expect(JSON.stringify(r)).not.toContain(HF);
    }
    const o = await resolveConfig({ registry: createRegistry(), overrides: { classify: { token: LIT } } });
    expect(o.ok).toBe(false);
    expect(JSON.stringify(o)).not.toContain(LIT);
  });
  it('is refused inside a ref too', async () => {
    const r = await resolveConfig({ registry: createRegistry(), files: [{ name: 'm.json', text: '{"z":{"ref":"./s.json"}}' }], reader: async () => `{"secret":"${LIT}"}` });
    expect(r.ok).toBe(false);
    expect(JSON.stringify(r)).not.toContain(LIT);
  });
  it('is absent from canonical form, hash input and saved files', () => {
    for (const out of [canonicalConfig(cfg, { allowPaths: ['viewer.keymap'] }), stringifyConfig(cfg, { allowPaths: ['viewer.keymap'] }), stringifyConfig(cfg, { format: 'yaml', allowPaths: ['viewer.keymap'] })]) {
      expect(out).not.toContain(LIT);
      expect(out).not.toContain(HF);
    }
    expect(configHash(cfg, { allowPaths: ['viewer.keymap'] })).toBe(configHash({ classify: { models: { jev: { id: 'j', endpoint: 'https://x' }, hf: {} } }, viewer: cfg.viewer }, { allowPaths: ['viewer.keymap'] }));
    expect(stringifyConfig(cfg, { allowPaths: ['viewer.keymap'] })).toContain('XRAY_JEV_KEY');
  });
});

describe('sections declare their own exemptions', () => {
  it('resolver and writer take them from the registry', async () => {
    const reg = createRegistry();
    reg.register({ name: 'viewer', version: 1, defaults: () => ({}), validate: () => [], secretAllowPaths: ['viewer.keymap'] });
    const text = '{"viewer":{"keymap":{"b":[{"key":"a"}]}}}';
    const r = await resolveConfig({ registry: reg, files: [{ name: 'k.json', text }] });
    expect(r.ok).toBe(true);
    expect(stringifyConfig(r.config, { registry: reg })).toContain('"key": "a"');
    expect(stringifyConfig(r.config)).not.toContain('"key": "a"');
  });
});
