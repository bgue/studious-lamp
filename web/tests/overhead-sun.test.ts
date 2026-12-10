import { describe, it, expect } from 'vitest';
import { sunTags, SUN_CSS } from '../src/issues/overheadSun';

describe('Sun mode', () => {
  it('is one fixed button, local only', () => {
    const t = sunTags();
    expect(t).toContain('id="xo-sun"');
    expect(t).not.toMatch(/https?:|fetch\(|XMLHttp/);
    expect(SUN_CSS).toContain('html.xo-sun');
    expect(SUN_CSS).toContain('min-height:48px');
  });
});
