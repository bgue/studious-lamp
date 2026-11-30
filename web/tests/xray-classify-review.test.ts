// xray-classify review: the terminal walk driven with piped keys on a small package cut from the FZK-Haus golden package. Checks each key,
// the decisions file after every step, resume, the viewer link against the viewer's own share-link code, apply on the result, and privacy.
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
// @ts-expect-error node types are not installed for this module
import { PassThrough } from 'node:stream';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { modelIfc } from './ifcsave-helpers';
import { decodeViewShare, encodeViewShare, viewShareFromHash, viewShareUrl } from '../src/views/model';
import { buildQueue, reviewViewerLink, TerminalReview } from '../src/classify/reviewTerminal';
// @ts-expect-error plain .mjs without types
import { ensureBundle, run } from '../tools/xray-classify.mjs';

vi.setConfig({ testTimeout: 240000 });
const FZK = modelIfc('AC20-FZK-Haus.ifc');
const GOLDEN = fileURLToPath(new URL('./fixtures/xray-classify-fzk-rules.xrc.json', import.meta.url));
const dir = mkdtempSync(join(tmpdir(), 'xray-classify-review-'));
const p = (n: string): string => join(dir, n);
afterAll(() => rmSync(dir, { recursive: true, force: true }));

const text = (f: string): string => readFileSync(f, 'utf8');
const json = (f: string): any => JSON.parse(text(f));
const GID = (n: number): string => `GID${n}`;
const value = (code: string, confidence: number, alternatives: Array<[string, number]>): any => ({
  code, confidence, source: 'rule', needsReview: true, alternatives, rationale: `because ${code}`, fields: {},
});

let golden: any;
let pkgPath = '';
const gids = { e1: GID(1), e2: GID(2), e3: GID(3), e4: GID(4), e5: GID(5) };

/** Five elements with a Trade value each, ordered by confidence: E1 .30, E2 .35, E3 .40 (all s7, ROOF), E4 .50 (s8), E5 .60 (s11). */
function smallPackage(): any {
  const sig = (id: string): any => golden.signatures.find((s: any) => s.id === id);
  const el = (n: number, signature: string, v: any): any => ({ file: 'AC20-FZK-Haus.ifc', globalId: GID(n), signature, facets: { Trade: v } });
  return {
    ...golden,
    signatures: [{ ...sig('s7'), elements: 3 }, sig('s8'), sig('s11')],
    elements: [
      el(1, 's7', value('ROOF', 0.3, [['MASON', 0.2], ['STEEL', 0.1]])),
      el(2, 's7', value('ROOF', 0.35, [['STEEL', 0.3], ['MASON', 0.1]])),
      el(3, 's7', value('ROOF', 0.4, [['MASON', 0.3]])),
      el(4, 's8', value('STEEL', 0.5, [['CONC', 0.3]])),
      el(5, 's11', value('CONC', 0.6, [['MASON', 0.2]])),
    ],
    stats: { ...golden.stats, needsReview: 5 },
  };
}

function cli(argv: string[], keys: string, opts: { tty?: boolean } = {}): Promise<{ code: number; out: string; err: string; raw: boolean[] }> {
  return new Promise((resolve) => {
    let out = '';
    let err = '';
    const raw: boolean[] = [];
    const stdin: any = new PassThrough();
    if (opts.tty) { stdin.isTTY = true; stdin.setRawMode = (b: boolean) => { raw.push(b); }; }
    const stdout: any = { write: () => true };
    const done = run(argv, { out: (s: string) => (out += s + '\n'), err: (s: string) => (err += s + '\n') }, { ...process.env }, { stdin, stdout }) as Promise<number>;
    stdin.end(keys);
    void done.then((code) => resolve({ code, out, err, raw }));
  });
}
const review = (out: string, keys: string, extra: string[] = []): ReturnType<typeof cli> => cli(['review', pkgPath, '-o', out, '--quiet', ...extra], keys);

beforeAll(async () => {
  golden = json(GOLDEN);
  pkgPath = p('small.xrc.json');
  writeFileSync(pkgPath, JSON.stringify(smallPackage(), null, 1) + '\n');
  await ensureBundle();
});

describe('the queue and the screen', () => {
  it('puts the least certain first and shows what the design lists', async () => {
    const pkg = smallPackage();
    expect(buildQueue(pkg).map((i) => i.globalId)).toEqual([1, 2, 3, 4, 5].map(GID));
    const r = await review(p('screen.xrd.json'), 'q');
    expect(r.code).toBe(0);
    for (const s of ['Item 1 of 5', 'Sparren-25', 'IfcMember', 'Storey:', 'Signature:  s7, 3 elements', 'Facet:      Trade', 'ROOF  (30%', '1  MASON  20%', '2  STEEL  10%', 'because ROOF', 'Keys: y accept']) {
      expect(r.out).toContain(s);
    }
  });

  it('shows needs-review values only by default and every value with --filter all', async () => {
    const pkg = smallPackage();
    pkg.elements[4].facets.Trade.needsReview = false;
    expect(buildQueue(pkg)).toHaveLength(4);
    expect(buildQueue(pkg, 'all')).toHaveLength(5);
    expect((await review(p('f.xrd.json'), 'q', ['--filter', 'all'])).out).toContain('Item 1 of 5');
    expect((await review(p('f2.xrd.json'), 'q', ['--filter', 'bad'])).code).toBe(1);
  });
});

describe('keys and the decisions file', () => {
  const out = p('keys.xrd.json');
  it('y, 2, e (typed code), u, s and q write the decisions', async () => {
    const r = await review(out, 'y2eSTEEL\nusq');
    expect(r.code).toBe(0);
    const x = json(out);
    expect(x.schema).toBe('xray-classify-decisions/1');
    expect(x.session.reviewer).toBeNull();
    expect(x.package.sha256).toMatch(/^[0-9a-f]{64}$/);
    const by = (g: string): any => x.decisions.find((d: any) => d.globalId === g);
    expect(by(gids.e1)).toMatchObject({ facet: 'Trade', action: 'accept', code: 'ROOF', scope: 'element' });
    expect(by(gids.e2)).toMatchObject({ action: 'change', code: 'MASON' });
    expect(by(gids.e3)).toMatchObject({ action: 'change', code: 'STEEL' });
    expect(by(gids.e4)).toMatchObject({ action: 'unsure', code: null });
    expect(by(gids.e5)).toBeUndefined();
    expect(x.decisions).toHaveLength(4);
    expect(r.out).toContain('Saved');
  });

  it('takes the code of e from the next line; the machine own code is an accept', async () => {
    const o = p('typed.xrd.json');
    await review(o, 'e\nTIMBER\nq');
    expect(json(o).decisions[0]).toMatchObject({ globalId: gids.e1, action: 'change', code: 'TIMBER' });
    const same = p('typed2.xrd.json');
    await review(same, 'eROOF\nq');
    expect(json(same).decisions[0]).toMatchObject({ action: 'accept', code: 'ROOF' });
  });

  it('refuses a missing alternative and an unknown key without a decision', async () => {
    const o = p('missing.xrd.json');
    const r = await review(o, '3x q'.replace(' ', ''));
    expect(r.out).toContain('There is no alternative 3');
    expect(r.out).toContain('Unknown key "x"');
    expect(json(o).decisions).toHaveLength(0);
  });

  it('a accepts the choice for the whole signature, and covered items are not asked again', async () => {
    const o = p('all.xrd.json');
    const r = await review(o, 'aq');
    const x = json(o);
    expect(x.decisions).toHaveLength(1);
    expect(x.decisions[0]).toMatchObject({ globalId: gids.e1, scope: 'signature', signature: 's7', action: 'accept', code: 'ROOF' });
    expect(r.out).toContain('Accepted ROOF for all 3 elements of s7');
    expect(r.out).toContain('Item 4 of 5   (3 decided');
  });

  it('b goes back and a new decision replaces the old one', async () => {
    const o = p('back.xrd.json');
    const r = await review(o, 'ybbq');
    expect(r.out).toContain('This is the first item');
    const o2 = p('back2.xrd.json');
    const r2 = await review(o2, 'yb1q');
    const x = json(o2);
    expect(x.decisions).toHaveLength(1);
    expect(x.decisions[0]).toMatchObject({ globalId: gids.e1, action: 'change', code: 'MASON' });
    expect(r2.out).toContain('Decided:    accepted ROOF');
  });

  it('s leaves the item undecided, and the end of the list is shown', async () => {
    const o = p('skip.xrd.json');
    const r = await review(o, 'sssssyq');
    expect(r.out).toContain('End of the list');
    expect(json(o).decisions).toHaveLength(0);
    // y at the end changes nothing
    expect(r.out).toContain('No more items');
  });

  it('writes the file after every decision, not only at the end (a closed input loses nothing)', async () => {
    const o = p('cont.xrd.json');
    await review(o, 'y2');
    expect(json(o).decisions).toHaveLength(2);
    expect(readdirSync(dir).filter((f) => f.includes('.tmp-'))).toEqual([]);
  });

  it('reads raw keys from a terminal and restores the mode', async () => {
    const o = p('tty.xrd.json');
    const r = await cli(['review', pkgPath, '-o', o, '--quiet'], 'y\x03', { tty: true });
    expect(r.raw).toEqual([true, false]);
    expect(json(o).decisions).toHaveLength(1);
  });
});

describe('resume', () => {
  it('continues at the first undecided item with the earlier decisions kept', async () => {
    const o = p('resume.xrd.json');
    await review(o, 'yq');
    const first = json(o);
    const r = await review(o, 'uq');
    expect(r.out).toContain('Item 2 of 5   (1 decided');
    const x = json(o);
    expect(x.session.started).toBe(first.session.started);
    expect(x.decisions.map((d: any) => [d.globalId, d.action])).toEqual([[gids.e1, 'accept'], [gids.e2, 'unsure']]);
  });

  it('refuses a decisions file made on another package', async () => {
    const o = p('other.xrd.json');
    await review(o, 'yq');
    const x = json(o);
    x.package.sha256 = 'a'.repeat(64);
    writeFileSync(o, JSON.stringify(x));
    const r = await review(o, 'q');
    expect(r.code).toBe(1);
    expect(r.err).toContain('another package');
  });
});

describe('the viewer link', () => {
  it('is the share link the viewer builds, on the --viewer-url, with the element selected', async () => {
    const r = await review(p('link.xrd.json'), 'oq', ['--viewer-url', 'https://viewer.example/xray/']);
    const link = /Viewer link: (\S+)/.exec(r.out)![1]!;
    expect(link).toBe(reviewViewerLink({ origin: 'https://viewer.example', pathname: '/xray/', search: '' }, 'AC20-FZK-Haus.ifc', gids.e1));
    const u = new URL(link);
    expect(u.origin + u.pathname).toBe('https://viewer.example/xray/');
    expect(u.searchParams.get('model')).toBe('AC20-FZK-Haus.ifc');
    const enc = viewShareFromHash(u.hash)!;
    expect(enc).toBeTruthy();
    const dec = decodeViewShare(enc)!;
    expect(dec.model).toBe('AC20-FZK-Haus.ifc');
    expect(dec.view.selection).toEqual([gids.e1]);
    // the same code the viewer's share button uses
    expect(link).toBe(viewShareUrl({ origin: 'https://viewer.example', pathname: '/xray/' }, 'AC20-FZK-Haus.ifc', encodeViewShare('AC20-FZK-Haus.ifc', dec.view, null)));
    expect(new TerminalReview(smallPackage(), { package: { sha256: null }, tool: 't', now: () => new Date(0), viewer: { origin: 'https://viewer.example', pathname: '/xray/' } }).link()).toBe(link);
    expect(json(p('link.xrd.json')).decisions).toHaveLength(0);
  });
});

describe('privacy', () => {
  it('writes the reviewer only with --reviewer, and no key', async () => {
    const o = p('rev.xrd.json');
    await review(o, 'yq', ['--reviewer', 'Rita Reviewer']);
    expect(json(o).session.reviewer).toBe('Rita Reviewer');
    const n = p('norev.xrd.json');
    await review(n, 'yq');
    expect(text(n)).not.toContain('Rita');
    expect(json(n).session.reviewer).toBeNull();
    expect(text(n)).not.toMatch(/key|token|secret/i);
  });
});

describe('apply on the produced decisions', () => {
  it('applies them to the package it was decided on', async () => {
    const o = p('for-apply.xrd.json');
    await review(o, 'y2eSTEEL\nuaq');
    let out = '';
    const code = await run(['apply', o, '--to', pkgPath, '-o', p('applied.xrc.json'), '--quiet'], { out: (s: string) => (out += s), err: () => {} }, { ...process.env });
    expect(code).toBe(0);
    const s = JSON.parse(out);
    expect(s).toMatchObject({ decisions: 5, applied: 5, stale: 0, unknown: 0, conflicts: 0 });
    const b = json(p('applied.xrc.json'));
    const trade = (g: string): any => b.elements.find((e: any) => e.globalId === g).facets.Trade;
    expect(trade(gids.e2)).toMatchObject({ code: 'MASON', source: 'manual', needsReview: false });
    expect(trade(gids.e3)).toMatchObject({ code: 'STEEL', source: 'manual' });
    expect(trade(gids.e4)).toMatchObject({ code: 'STEEL', flag: 'unsure', needsReview: true });
  });
});

describe('with the IFC', () => {
  it('shows names and storeys and records the signature of each element, so apply can find changes', async () => {
    const o = p('model.xrd.json');
    const r = await cli(['review', GOLDEN, '-o', o, '--model', FZK, '--quiet'], 'yq');
    expect(r.code).toBe(0);
    expect(r.out).not.toContain('not known without --model');
    const d = json(o).decisions[0];
    expect(d.sig).toMatchObject({ v: expect.any(Number), a: expect.any(String) });
    let out = '';
    expect(await run(['apply', o, '--to', GOLDEN, '--model', FZK, '--quiet'], { out: (s: string) => (out += s), err: () => {} }, { ...process.env })).toBe(0);
    expect(JSON.parse(out)).toMatchObject({ decisions: 1, applied: 1, stale: 0 });
  });
});
