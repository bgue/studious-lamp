// The phone test page (src/phonetest): the script is up to date with its sources, the page can reach nothing or one address, and the report is plain text.
// The browser side is in bench/smoke-phone-test.mjs.
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { headingOf } from '../src/field/heading';
import { phoneTestHtml } from '../src/phonetest/html';
import { PHONETEST_HASH, PHONETEST_JS, PHONETEST_SOURCES } from '../src/phonetest/page.gen';
import { reportText } from '../src/phonetest/report';

const o = { version: '68', made: '2027-01-11T06:00:00.000Z' };
const policy = (h: string): string => /Content-Security-Policy" content="([^"]*)"/.exec(h)![1]!.replace(/&#39;|&apos;/g, "'");

describe('the phone test page', () => {
  it('has the script of its sources: run `npm run field` after changing one', () => {
    const h = createHash('sha256');
    for (const s of PHONETEST_SOURCES) { h.update(s); h.update('\0'); h.update(readFileSync(resolve(__dirname, '..', s))); h.update('\0'); }
    expect(h.digest('hex').slice(0, 16)).toBe(PHONETEST_HASH);
    // the code of the real pages is what it tests
    for (const s of ['store', 'photo', 'send', 'trace', 'heading']) expect(PHONETEST_SOURCES).toContain(`src/field/${s}.ts`);
    expect(PHONETEST_JS).not.toMatch(/<\/script|<!--|XMLHttpRequest|sendBeacon|WebSocket/i);
    expect(PHONETEST_JS.match(/\bfetch\(/g)).toHaveLength(1);
  });
  it('can reach nothing, or the one address it was given', () => {
    expect(policy(phoneTestHtml(o))).toContain("connect-src 'none'");
    const h = phoneTestHtml({ ...o, to: 'https://updates.example.com/x/' });
    expect(policy(h)).toContain('connect-src https://updates.example.com/x/r/R-0000;');
    expect(policy(h)).toContain("default-src 'none'");
    for (const to of ['http://example.com', 'https://a:b@example.com', 'https://example.com/?a=1', 'https://example.com/;x', 'nothing']) expect(() => phoneTestHtml({ ...o, to })).toThrow();
  });
  it('says so when an app shows the page without running it', () => {
    expect(phoneTestHtml(o)).toMatch(/<div id="off"><b>This page does not work in this app/);
  });
  it('reports each step, tested or not', () => {
    const t = reportText({ version: '68', at: '2027-01-11', from: '', phone: 'A phone', page: 'file', canSend: false, results: { photo: { s: 'ok', text: 'image/heic.' }, compass: { s: 'bad', text: 'The compass was not allowed.' } } });
    expect(t).toContain('Opened from: not said\n');
    expect(t).toContain('Photo: Works. image/heic.\n');
    expect(t).toContain('Compass: Problem. The compass was not allowed.\n');
    expect(t).toContain('Walk: not tested\n');
    expect(t).not.toContain('Sending');
  });
});

describe('the compass of a phone', () => {
  it('reads both kinds, turned with the screen, and nothing when north is not known', () => {
    expect(headingOf({ webkitCompassHeading: 90, webkitCompassAccuracy: 10, alpha: 5 })).toBe(90);
    expect(headingOf({ alpha: 270, absolute: true })).toBe(90);
    expect(headingOf({ alpha: 0, absolute: true })).toBe(0);
    expect(headingOf({ webkitCompassHeading: 300 }, 90)).toBe(30);
    for (const e of [{ alpha: 270, absolute: false }, { alpha: null, absolute: true }, {}, { webkitCompassHeading: 90, webkitCompassAccuracy: -1 }]) expect(headingOf(e)).toBeNull();
  });
});
