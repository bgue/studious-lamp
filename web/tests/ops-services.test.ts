// Services: provide, get, when (a later provide resolves it), unregister, and the window aliases set in one place.
import { describe, expect, it } from 'vitest';
import { SERVICE_ALIASES, createServices } from '../src/ops/services';

const views = { list: () => [] } as never;

describe('ops services', () => {
  it('get, has and unregister', () => {
    const s = createServices();
    expect(s.get('views')).toBeUndefined();
    const off = s.provide('views', views);
    expect(s.get('views')).toBe(views);
    expect(s.has('views')).toBe(true);
    off();
    expect(s.has('views')).toBe(false);
  });
  it('when resolves now and on a later provide, whatever the install order', async () => {
    const s = createServices();
    const early = s.when('section');
    const early2 = s.when('section');
    s.provide('section', { tag: 1 } as never);
    expect(await early).toEqual({ tag: 1 });
    expect(await early2).toEqual({ tag: 1 });
    expect(await s.when('section')).toEqual({ tag: 1 });
  });
  it('a second provider replaces the first; the first one\'s unregister does not remove the second', () => {
    const s = createServices();
    const a = { n: 1 } as never;
    const b = { n: 2 } as never;
    const offA = s.provide('presets', a);
    s.provide('presets', b);
    offA();
    expect(s.get('presets')).toBe(b);
  });
  it('the window aliases follow provide and unregister', () => {
    const w: Record<string, unknown> = {};
    const s = createServices(w);
    const off = s.provide('views', views);
    expect(w['__xrayViews']).toBe(views);
    off();
    expect('__xrayViews' in w).toBe(false);
    expect(SERVICE_ALIASES['bcf']).toBe('__xrayBcf');
  });
});
