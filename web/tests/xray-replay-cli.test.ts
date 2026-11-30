// xray-replay on a recorded FZK-Haus ledger: reports against golden files in both modes, the broken-chain error and exit code, the config
// change, usage errors and privacy. Plain Node, no browser. UPDATE_GOLDEN=1 rewrites the golden files.
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { afterAll, beforeAll, describe, expect, it, vi } from 'vitest';
import { FZK_PATH, recordFzk, tamper } from './ledger-replay-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray-replay.mjs';

vi.setConfig({ testTimeout: 240000 });
const GOLD = (n: string): string => fileURLToPath(new URL(`./fixtures/${n}`, import.meta.url));
const dir = mkdtempSync(join(tmpdir(), 'xray-replay-'));
const p = (n: string): string => join(dir, n);
afterAll(() => rmSync(dir, { recursive: true, force: true }));

async function cli(argv: string[]): Promise<{ code: number; out: string; err: string }> {
  let out = '';
  let err = '';
  const code = (await run(argv, { out: (s: string) => (out += s + '\n'), err: (s: string) => (err += s + '\n') })) as number;
  return { code, out, err };
}
const text = (f: string): string => readFileSync(f, 'utf8');
/** The temporary directory is in the summary's `output`; the golden file keeps the file name only. */
const stable = (s: string): string => s.split(dir).join('<dir>');
const golden = (name: string, got: string): void => {
  if (process.env['UPDATE_GOLDEN'] === '1' || !existsSync(GOLD(name))) writeFileSync(GOLD(name), got);
  expect(got).toBe(readFileSync(GOLD(name), 'utf8'));
};

beforeAll(async () => {
  const rec = await recordFzk();
  writeFileSync(p('fzk.xray-ledger.jsonl'), rec.text);
  writeFileSync(p('bad.xray-ledger.jsonl'), tamper(rec.text, 3, '"provider":"off"', '"provider":"mock"'));
  writeFileSync(p('res20.json'), JSON.stringify({ identity: { resolution: 20 } }));
});

describe('xray-replay, re-apply', () => {
  it('writes the report that matches the golden file, all applied, digest matching', async () => {
    const r = await cli([p('fzk.xray-ledger.jsonl'), FZK_PATH, '--quiet', '-o', p('a.json')]);
    expect(r.code).toBe(0);
    golden('xray-replay-fzk-reapply.report.json', text(p('a.json')));
    golden('xray-replay-fzk-reapply.summary.json', stable(r.out));
    const rep = JSON.parse(text(p('a.json')));
    expect(rep).toMatchObject({ schema: 'xray-replay-report/1', mode: 'reapply', ok: true, commits: 1 });
    expect(rep.digest.match).toBe(true);
    expect(rep.differing).toEqual([]);
  });
});

describe('xray-replay, re-derive', () => {
  it('writes the report that matches the golden file, all same', async () => {
    const r = await cli([p('fzk.xray-ledger.jsonl'), FZK_PATH, '--mode', 'rederive', '--quiet', '-o', p('b.json')]);
    expect(r.code).toBe(0);
    golden('xray-replay-fzk-rederive.report.json', text(p('b.json')));
    golden('xray-replay-fzk-rederive.summary.json', stable(r.out));
    expect(JSON.parse(r.out)).toMatchObject({ same: 2, differs: 0, cannot: 0, configSame: true });
  });

  it('is byte-identical on a second run', async () => {
    await cli([p('fzk.xray-ledger.jsonl'), FZK_PATH, '--mode=rederive', '--quiet', '-o', p('b2.json')]);
    expect(text(p('b2.json'))).toBe(text(p('b.json')));
  });

  it('reports a changed configuration with its hash, exit 0 by default and 4 with --strict', async () => {
    const r = await cli([p('fzk.xray-ledger.jsonl'), FZK_PATH, '--mode', 'rederive', '--config', p('res20.json'), '--quiet', '-o', p('c.json')]);
    expect(r.code).toBe(0);
    golden('xray-replay-fzk-rederive-res20.report.json', text(p('c.json')));
    const rep = JSON.parse(text(p('c.json')));
    expect(rep.rederive.config.same).toBe(false);
    expect(rep.differing[0].what).toContain(rep.rederive.config.recorded.slice(0, 12));
    expect(rep.differing[0].what).toContain(rep.rederive.config.used.slice(0, 12));
    const s = await cli([p('fzk.xray-ledger.jsonl'), FZK_PATH, '--mode', 'rederive', '--config', p('res20.json'), '--strict', '--quiet', '-o', p('c2.json')]);
    expect(s.code).toBe(4);
  });
});

describe('xray-replay, errors and privacy', () => {
  it('stops on a broken chain with the line and exit code 1, writing no report', async () => {
    for (const mode of ['reapply', 'rederive']) {
      const r = await cli([p('bad.xray-ledger.jsonl'), FZK_PATH, '--mode', mode, '-o', p(`bad-${mode}.json`)]);
      expect(r.code).toBe(1);
      expect(r.err).toContain('xray-replay: the ledger does not verify: line 4:');
      expect(r.err).toContain('Nothing was replayed.');
      expect(existsSync(p(`bad-${mode}.json`))).toBe(false);
      expect(r.out).toBe('');
    }
  });

  it('refuses a model file that is not the ledger\'s, a missing file, a bad mode and a bad option, all with exit 1', async () => {
    writeFileSync(p('other.ifc'), 'ISO-10303-21;\nEND-ISO-10303-21;\n');
    const other = await cli([p('fzk.xray-ledger.jsonl'), p('other.ifc'), '--mode', 'rederive', '--quiet']);
    expect(other.code).toBe(1);
    expect(other.err).toMatch(/differs? from the file given|differ from the open file|missing/i);
    expect((await cli([p('nope.jsonl'), FZK_PATH])).err).toContain('cannot read ledger');
    expect((await cli([p('fzk.xray-ledger.jsonl'), p('nope.ifc')])).err).toContain('cannot read');
    expect((await cli([p('fzk.xray-ledger.jsonl'), FZK_PATH, '--mode', 'x'])).err).toContain('--mode is reapply or rederive');
    expect((await cli([p('fzk.xray-ledger.jsonl'), '--nope'])).err).toContain('unknown option --nope');
    expect((await cli([p('fzk.xray-ledger.jsonl'), FZK_PATH, '--config', p('res20.json')])).err).toContain('--mode rederive only');
    expect((await cli([p('fzk.xray-ledger.jsonl'), FZK_PATH, '-o', p('fzk.xray-ledger.jsonl')])).err).toContain('is an input file');
  });

  it('prints usage', async () => {
    const h = await cli(['--help']);
    expect(h.code).toBe(0);
    expect(h.out).toContain('xray-replay <ledger.xray-ledger.jsonl> <model.ifc>');
    expect((await cli([])).code).toBe(1);
  });

  it('writes no key, token, reviewer name or absolute path into the reports', () => {
    for (const f of ['a.json', 'b.json', 'c.json']) {
      const t = text(p(f));
      expect(t).not.toMatch(/apiKey|api_key|token|secret|password|reviewer|bearer/i);
      expect(t).not.toContain(dir);
      expect(t).not.toMatch(/\/home\/|\/tmp\//);
    }
  });
});
