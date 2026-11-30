import { afterEach, describe, expect, it } from 'vitest';
import { configRegistry, resolveConfig, stringifyConfig } from '../../src/config';
import { identitySection } from '../../src/config/sections/identity';
import { identityResolution, setIdentityResolution } from '../../src/identity/settings';

afterEach(() => { setIdentityResolution(10); });
const resolve = (overrides?: Record<string, unknown>, text?: string) => resolveConfig({ registry: configRegistry, overrides, files: text ? [{ name: 'f.yaml', text }] : [] });

describe('identity section', () => {
  it('is registered, defaults to 10 and has a pinned hash', async () => {
    expect(configRegistry.get('identity')).toBe(identitySection);
    const r = await resolve();
    expect(r.ok).toBe(true);
    expect(r.config.identity).toEqual({ resolution: 10 });
    expect(r.canonical).toBe('{"identity":{"resolution":10}}');
    expect(r.hash).toBe('32125368f7cda13081e7e9b2d66359628be32b510132024ef3b273dc57a4c9b5');
    expect(r.origins['identity.resolution']).toBe('default');
  });
  it('validates range, whole numbers, unknown keys', async () => {
    for (const bad of ['0', '1001', '2.5', '"10"']) expect((await resolve(undefined, `identity: { resolution: ${bad} }`)).ok).toBe(false);
    const u = await resolve(undefined, 'identity: { resolutoin: 5 }');
    expect(u.issues.find((i) => i.path === 'identity.resolutoin')?.message).toMatch(/did you mean resolution/);
    expect((await resolve(undefined, 'identity: { resolution: 1000 }')).ok).toBe(true);
  });
  it('changing the resolution changes the hash', async () => {
    const a = await resolve(); const b = await resolve({ identity: { resolution: 5 } }); const c = await resolve(undefined, 'identity:\n  resolution: 5\n');
    expect(a.hash).not.toBe(b.hash);
    expect(b.hash).toBe(c.hash);
  });
  it('reads from and writes to the existing setting', async () => {
    setIdentityResolution(25);
    const collected = configRegistry.collect();
    expect(collected.identity).toEqual({ resolution: 25 });
    const r = await resolve(collected);
    expect(r.hash).not.toBe((await resolve()).hash);
    // save, load, same hash
    const saved = stringifyConfig(r.config, { format: 'yaml' });
    expect((await resolve(undefined, saved)).hash).toBe(r.hash);
    setIdentityResolution(10);
    expect(configRegistry.apply(r.config)).toEqual([]);
    expect(identityResolution()).toBe(25);
  });
});
