// xray-config: every subcommand against golden output, exit codes, and a round trip through the files it writes. Plain Node.
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { afterAll, describe, expect, it, vi } from 'vitest';
// @ts-expect-error plain .mjs without types
import { run } from '../../tools/xray-config.mjs';

vi.setConfig({ testTimeout: 120000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-config-'));
const p = (n: string): string => join(dir, n);
afterAll(() => rmSync(dir, { recursive: true, force: true }));
const GOLD = (n: string): string => fileURLToPath(new URL(`../fixtures/xray-config/${n}`, import.meta.url));
const DEFAULT_HASH = 'f02f365c4cd05d391c31103eb890fcd256b9b0a19083a82240f15de35f2ef978';

async function cli(argv: string[]): Promise<{ code: number; out: string; err: string }> {
  let out = '';
  let err = '';
  const code = (await run(argv, { out: (s: string) => (out += s + '\n'), err: (s: string) => (err += s + '\n') })) as number;
  return { code, out: out.split(dir).join('<dir>'), err: err.split(dir).join('<dir>') };
}
const text = (f: string): string => readFileSync(f, 'utf8');
function golden(name: string, got: string): void {
  const f = GOLD(name);
  if (process.env['UPDATE_GOLDEN'] === '1' || !existsSync(f)) writeFileSync(f, got);
  expect(got).toBe(readFileSync(f, 'utf8'));
}

mkdirSync(p('org'));
writeFileSync(p('org/base.xray.yaml'), `schema: xray-config/2
meta: { name: Org base, version: 1 }
identity: { resolution: 20 }
review: { order: review, zoom: room }
classify:
  rulesMode: final
  minConfidence: 0.5
`);
writeFileSync(p('cover.json'), JSON.stringify({ version: 'xr-concrete-cover/1', en: { exposure: { XC1: 25, XC3: 35 } } }));
writeFileSync(p('project.xray.yaml'), `schema: xray-config/2
meta: { name: Process plant, version: 3 }
extends:
  - org/base.xray.yaml
identity: { resolution: 25 }   # overrides the parent
classify:
  provider: jev
  models:
    jev: { id: jev-1.13.0, endpoint: "https://jev.example.org/v1", auth: { env: XRAY_JEV_KEY } }
  facets: { Trade: { on: true, reviewBelow: 0.7 } }
concrete:
  coverTable: { ref: ./cover.json }
review: { zoom: null }
ifcSave: { includeFourD: false }
viewer:
  classStyles: { Steel: { alphaMax: 0.8 } }
  keymap: { bindings: { view.top: ["Ctrl+K"] } }
`);
writeFileSync(p('bad.xray.yaml'), `classify:
  provider: gpt
  facets: { Trde: { on: true } }
concrete: { standard: DIN }
ifcSave: { includeReviewers: true }
unknownSection: { a: 1 }
`);
writeFileSync(p('secret.xray.yaml'), 'classify:\n  hfToken: sup3r-s3cret-value-123\n');
writeFileSync(p('broken.yaml'), 'a: [1, 2\n');

describe('xray-config default', () => {
  it('prints the defaults of every section as JSON and as YAML (goldens)', async () => {
    const j = await cli(['default']);
    expect(j.code).toBe(0);
    golden('default.json', j.out);
    const y = await cli(['default', '--format', 'yaml']);
    golden('default.yaml', y.out);
    const s = await cli(['init', '--section', 'identity,review', '--format=yaml']);
    golden('default-sections.yaml', s.out);
  });
  it('writes a file whose hash is the default hash, in the format of its name', async () => {
    expect((await cli(['default', '-o', p('d.xray.yaml')])).code).toBe(0);
    expect(text(p('d.xray.yaml'))).toMatch(/^schema: xray-config\/2/);
    expect((await cli(['hash', p('d.xray.yaml')])).out.trim()).toBe(DEFAULT_HASH);
    await cli(['default', '-o', p('d.xray.json')]);
    expect(JSON.parse(text(p('d.xray.json'))).schema).toBe('xray-config/2');
    expect((await cli(['hash', p('d.xray.json')])).out.trim()).toBe(DEFAULT_HASH);
  });
  it('refuses an unknown section', async () => {
    const r = await cli(['default', '--section', 'nope']);
    expect(r.code).toBe(1);
    expect(r.err).toContain('unknown section "nope"');
  });
});

describe('xray-config hash', () => {
  it('hashes the defaults without a file, the same for JSON and YAML forms and any key order', async () => {
    expect((await cli(['hash'])).out.trim()).toBe(DEFAULT_HASH);
    const a = (await cli(['hash', p('project.xray.yaml')])).out.trim();
    expect(a).toMatch(/^[0-9a-f]{64}$/);
    await cli(['convert', p('project.xray.yaml'), '--to', 'json', '-o', p('project.converted.json')]);
    expect((await cli(['hash', p('project.converted.json')])).out.trim()).toBe(a);
    golden('hash-project.txt', a + '\n');
  });
  it('--canonical prints the canonical JSON first', async () => {
    const r = await cli(['hash', '--canonical', '--set', 'identity.resolution=5']);
    const [canon, hash] = r.out.trim().split('\n');
    expect(JSON.parse(canon!).identity).toEqual({ resolution: 5 });
    expect(hash).toMatch(/^[0-9a-f]{64}$/);
    expect(hash).not.toBe(DEFAULT_HASH);
  });
  it('--set layers over the files and changes the hash; meta does not', async () => {
    const base = (await cli(['hash', p('project.xray.yaml')])).out.trim();
    expect((await cli(['hash', p('project.xray.yaml'), '--set', 'classify.provider="mock"'])).out.trim()).not.toBe(base);
    expect((await cli(['hash', p('project.xray.yaml'), '--set', 'meta.name=other'])).out.trim()).toBe(base);
  });
});

describe('xray-config resolve', () => {
  it('prints the effective configuration (extends, refs, null, --set), JSON and YAML (goldens)', async () => {
    const j = await cli(['resolve', p('project.xray.yaml'), '--set', 'identity.resolution=30']);
    expect(j.code).toBe(0);
    golden('resolve-project.json', j.out);
    const doc = JSON.parse(j.out);
    expect(doc.identity.resolution).toBe(30);
    expect(doc.review).toEqual({ order: 'review', acceptSignature: true, zoom: 'surroundings' });
    expect(doc.concrete.coverTable.en.exposure.XC3).toBe(35);
    expect(doc.classify.minConfidence).toBe(0.5);
    const y = await cli(['print', p('project.xray.yaml'), '--format', 'yaml']);
    golden('resolve-project.yaml', y.out);
  });
  it('--origins says where every value came from (golden)', async () => {
    const r = await cli(['resolve', p('project.xray.yaml'), '--origins', '--set', 'identity.resolution=30']);
    expect(r.code).toBe(0);
    golden('resolve-origins.json', r.out);
    const o = JSON.parse(r.out).origins;
    expect(o['identity.resolution']).toBe('override');
    expect(o['review.order']).toBe('file:base.xray.yaml');
    expect(o['review.zoom']).toBe('default');
    expect(o['classify.models.jev.endpoint']).toBe('file:project.xray.yaml');
    expect(o['concrete.coverTable.en.exposure.XC3']).toBe('file:project.xray.yaml');
    expect(o['ifcSave.includeFacets']).toBe('default');
  });
  it('the output loads again with the same hash, and keeps key names in the keymap', async () => {
    const hash = (await cli(['hash', p('project.xray.yaml')])).out.trim();
    await cli(['resolve', p('project.xray.yaml'), '-o', p('out.xray.yaml')]);
    expect(text(p('out.xray.yaml'))).toContain('Ctrl+K');
    expect((await cli(['hash', p('out.xray.yaml')])).out.trim()).toBe(hash);
  });
  it('is refused with exit 1 when the configuration has errors', async () => {
    const r = await cli(['resolve', p('bad.xray.yaml')]);
    expect(r.code).toBe(1);
    expect(r.out).toBe('');
    expect(r.err).toContain('error classify.provider');
  });
});

describe('xray-config validate', () => {
  it('reports ok with the hash and warnings (golden)', async () => {
    const r = await cli(['validate', p('project.xray.yaml')]);
    expect(r.code).toBe(0);
    golden('validate-ok.txt', r.out);
    expect((await cli(['check', p('org/base.xray.yaml'), p('project.xray.yaml')])).code).toBe(0);
  });
  it('lists errors and warnings with paths and exits 1 (golden)', async () => {
    const r = await cli(['validate', p('bad.xray.yaml')]);
    expect(r.code).toBe(1);
    golden('validate-errors.txt', r.out);
    const j = await cli(['validate', p('bad.xray.yaml'), '--json']);
    expect(j.code).toBe(1);
    golden('validate-errors.json', j.out);
    expect(JSON.parse(j.out).issues.map((i: { path: string }) => i.path)).toEqual(expect.arrayContaining(['classify.provider', 'classify.facets.Trde', 'concrete.standard', 'ifcSave.includeReviewers', 'unknownSection']));
  });
  it('refuses a literal secret without printing it', async () => {
    const r = await cli(['validate', p('secret.xray.yaml')]);
    expect(r.code).toBe(1);
    expect(r.out).toContain('classify.hfToken');
    expect(r.out + r.err).not.toContain('sup3r-s3cret-value-123');
  });
  it('exit 1 for a missing file, an unreadable file and no file', async () => {
    for (const argv of [['validate'], ['validate', p('nope.yaml')], ['validate', p('broken.yaml')]]) {
      const r = await cli(argv);
      expect(r.code, argv.join(' ')).toBe(1);
    }
  });
});

describe('xray-config diff', () => {
  it('lists the differing keys after resolving (golden)', async () => {
    const r = await cli(['diff', p('org/base.xray.yaml'), p('project.xray.yaml')]);
    expect(r.code).toBe(0);
    golden('diff.txt', r.out);
    expect((await cli(['diff', p('org/base.xray.yaml'), p('project.xray.yaml'), '--exit-code'])).code).toBe(1);
  });
  it('says identical for the same configuration in both formats', async () => {
    const r = await cli(['diff', p('project.xray.yaml'), p('project.converted.json'), '--exit-code']);
    expect(r.code).toBe(0);
    expect(r.out).toMatch(/^identical, hash [0-9a-f]{64}/);
  });
  it('needs two files', async () => {
    expect((await cli(['diff', p('project.xray.yaml')])).code).toBe(1);
  });
});

describe('xray-config convert', () => {
  it('converts YAML to JSON and back (goldens), keeping extends and refs', async () => {
    const j = await cli(['convert', p('project.xray.yaml'), '--to', 'json']);
    expect(j.code).toBe(0);
    golden('convert.json', j.out);
    expect(JSON.parse(j.out).extends).toEqual(['org/base.xray.yaml']);
    writeFileSync(p('c.json'), j.out);
    const y = await cli(['convert', p('c.json'), '--to', 'yaml']);
    golden('convert.yaml', y.out);
    expect((await cli(['hash', p('c.json')])).out).toBe((await cli(['hash', p('project.xray.yaml')])).out);
  });
  it('picks the target from the output name, and needs one of them', async () => {
    expect((await cli(['convert', p('project.xray.yaml'), '-o', p('o.json')])).code).toBe(0);
    expect(JSON.parse(text(p('o.json'))).schema).toBe('xray-config/2');
    expect((await cli(['convert', p('project.xray.yaml')])).code).toBe(1);
    expect((await cli(['convert', p('project.xray.yaml'), '--to', 'toml'])).code).toBe(1);
  });
  it('leaves out a secret it finds', async () => {
    const r = await cli(['convert', p('secret.xray.yaml'), '--to', 'json']);
    expect(r.out).not.toContain('sup3r-s3cret-value-123');
  });
});

describe('xray-config migrate and sections', () => {
  it('wraps the old formats into one configuration (golden) that resolves', async () => {
    writeFileSync(p('old1.json'), JSON.stringify({ schema: 'xray-config/1', classStyles: { Steel: { alphaMax: 0.8 } }, materialAliases: { Steel: ['IfcMember'] } }));
    writeFileSync(p('old2.4d.json'), JSON.stringify({ schema: 'xray-4d-config/1', schedule: { project: 'Plant', location: [], trade: [] } }));
    writeFileSync(p('old3.json'), JSON.stringify({ schema: 'xray-cleanup/1', rules: { tiny: { enabled: true, maxSize: 0.1 } } }));
    writeFileSync(p('old4.json'), JSON.stringify({ schema: 'xray-keymap/1', bindings: { 'view.top': ['Ctrl+K'] } }));
    const r = await cli(['migrate', p('old1.json'), p('old2.4d.json'), p('old3.json'), p('old4.json'), '-o', p('migrated.xray.yaml')]);
    expect(r.code).toBe(0);
    golden('migrate.yaml', text(p('migrated.xray.yaml')));
    expect((await cli(['validate', p('migrated.xray.yaml')])).code).toBe(0);
    const resolved = JSON.parse((await cli(['resolve', p('migrated.xray.yaml')])).out);
    expect(resolved.viewer.classStyles).toEqual({ Steel: { alphaMax: 0.8 } });
    expect(resolved.fourd.config.schedule.project).toBe('Plant');
    expect(resolved.cleanup.rules.tiny.maxSize).toBe(0.1);
  });
  it('refuses an unknown format and a clash', async () => {
    writeFileSync(p('unk.json'), '{"schema":"other/1"}');
    expect((await cli(['migrate', p('unk.json')])).code).toBe(1);
    expect((await cli(['migrate', p('old1.json'), p('old1.json')])).code).toBe(1);
    expect((await cli(['migrate'])).code).toBe(1);
  });
  it('lists the sections (golden)', async () => {
    const r = await cli(['sections']);
    expect(r.code).toBe(0);
    golden('sections.txt', r.out);
  });
});

describe('xray-config usage', () => {
  it('prints help (exit 0 for --help, 1 for no command) and refuses unknown commands and options', async () => {
    const h = await cli(['--help']);
    expect(h.code).toBe(0);
    golden('help.txt', h.out);
    expect((await cli([])).code).toBe(1);
    expect((await cli(['frobnicate'])).code).toBe(1);
    expect((await cli(['hash', '--nope'])).code).toBe(1);
    expect((await cli(['hash', '--set', 'novalue'])).code).toBe(1);
    expect((await cli(['hash', '--format'])).code).toBe(1);
  });
  it('is registered in package.json as a bin, next to xray-classify', () => {
    const pkg = JSON.parse(readFileSync(fileURLToPath(new URL('../../package.json', import.meta.url)), 'utf8'));
    expect(pkg.bin['xray-config']).toBe('tools/xray-config.mjs');
    expect(pkg.bin['xray-classify']).toBe('tools/xray-classify.mjs');
  });
});
