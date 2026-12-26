// Inside an app or in a browser of its own (src/field/inside.ts), and the marks as text. The pages are tested in bench/smoke-field-marks.mjs.
import { describe, expect, it } from 'vitest';
import { INSIDE_JS, insideOf } from '../src/field/inside';
import { marksAsText } from '../src/field/marks';
import type { Ev } from '../src/field/marks';

const IOS = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko)';
const CASES: Array<[string, boolean]> = [
  [`${IOS} Mobile/15E148 Claude/1.2`, true],
  [`${IOS} Mobile/15E148`, true],
  [`${IOS} Version/18.7 Mobile/15E148 Safari/604.1`, false],
  [`${IOS} CriOS/130.0 Mobile/15E148 Safari/604.1`, false],
  ['Mozilla/5.0 (Linux; Android 15; Pixel 7; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/130.0 Mobile Safari/537.36', true],
  ['Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Mobile Safari/537.36', false],
  ['Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15', false],
];

describe('inside an app', () => {
  it('knows the web view of an app from a browser; a frame is always inside', () => {
    for (const [ua, want] of CASES) { expect(insideOf(false, ua)).toBe(want); expect(insideOf(true, ua)).toBe(true); }
  });
  it('is the same in the scripts of the pages', () => {
    const f = new Function('window', 'navigator', `${INSIDE_JS}return xoInside()`) as (w: unknown, n: unknown) => boolean;
    const w = { top: null as unknown }; w.top = w;
    for (const [userAgent, want] of CASES) { expect(f(w, { userAgent })).toBe(want); expect(f({ top: {} }, { userAgent })).toBe(true); }
  });
});

describe('the marks as text', () => {
  it('has a line for each issue that has something, on one line, with the photos only counted', () => {
    const ev = [
      { id: '1', g: 'a', k: 'mark', v: 'constrained', r: 'access', t: '2026-12-26T08:00:00Z' }, { id: '2', g: 'a', k: 'note', v: 'Door\nlocked ', t: '2026-12-26T08:01:00Z' },
      { id: '3', g: 'c', k: 'photo', v: 'x', t: '2026-12-26T08:02:00Z' },
    ] as unknown as Ev[];
    const t = marksAsText('House', '2026-12-26', ev, [{ g: 'a', n: 1, t: 'Crack' }, { g: 'b', n: 2, t: 'Leak' }, { g: 'c', n: 3, t: 'Valve' }]);
    const l = t.split('\n');
    expect(l).toHaveLength(4);
    expect(l[0]).toBe('House, field update 2026-12-26');
    expect(l[1]).toMatch(/^#1 Crack: Constrained.*; note: Door locked$/);
    expect(l[2]).toBe('#3 Valve: not marked; 1 photo, not in this text');
  });
});
