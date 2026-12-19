// `xray run issues.overhead --issues list.json ...`: a list imported on the fly, subsets (where, near, bbox) and one file per level, and
// `xray batch jobs.json`, on the process plant. The files are self-contained and their counts match the table rows.
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { modelIfc } from './ifcsave-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 300000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-batch-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));
const model = modelIfc('Process-Plant.ifc');
const list = join(__dirname, '../public/samples/process-plant-punch.json');

async function cli(argv: string[]): Promise<{ code: number; out: string; err: string; json: any }> {
  let out = '';
  let err = '';
  const code = (await run(argv, { out: (s: string) => (out += `${s}\n`), err: (s: string) => (err += `${s}\n`) })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, out, err, json };
}
const rows = (html: string): number => (html.match(/<tr id="xo-r/g) ?? []).length;
const selfContained = (s: string): void => {
  expect(s.replace(/xmlns="http:\/\/www\.w3\.org\/2000\/svg"/g, '')).not.toMatch(/https?:|\/\/[a-z]|src=|url\((?!#)|@import|<link|<script[^>]*src|<img|<iframe/i);
};
const HIGH = "Priority IN ('High', 'Critical')";

describe('field packs from the command line (Process-Plant, sample punch list)', () => {
  it('splitBy=level of the open high-priority items: one file per level and an index, counts matching', async () => {
    const out = join(dir, 'levels');
    const all = await cli(['run', 'issues.overhead', '--param', 'format=html', '--param', `where=${HIGH}`, '--issues', list, '--out', join(dir, 'all.html'), model]);
    expect(all.code).toBe(0);
    expect(all.err).toContain('[issues] process-plant-punch.json: Imported: 81 rows');
    const total = all.json.value.issues as number;
    expect(total).toBeGreaterThan(5);

    const r = await cli(['run', 'issues.overhead', '--param', 'format=html', '--param', 'look=glow', '--param', 'splitBy=level', '--param', `where=${HIGH}`, '--issues', list, '--out', `${out}/`, model]);
    expect(r.code).toBe(0);
    const files = r.json.value.files as Array<{ file: string; issues: number; label: string }>;
    expect(files.length).toBeGreaterThanOrEqual(2);
    expect(files.every((f) => /^Process-Plant-.+-glow\.html$/.test(f.file))).toBe(true);
    expect(files.map((f) => f.label)[0]).toMatch(/^Level /);
    expect(readdirSync(out).filter((n) => n.endsWith('.html')).sort()).toEqual([...files.map((f) => f.file), 'index.html'].sort());
    let sum = 0;
    for (const f of files) {
      const html = readFileSync(join(out, f.file), 'utf8');
      expect(html.startsWith('<!doctype html>')).toBe(true);
      selfContained(html);
      expect(rows(html)).toBe(f.issues);
      expect(html).toContain('Priority IN');
      sum += f.issues;
    }
    expect(sum).toBe(total);
    expect(r.json.value.issues).toBe(total);
    const index = readFileSync(join(out, 'index.html'), 'utf8');
    selfContained(index.replace(/href="[^"]*"/g, ''));
    for (const f of files) expect(index).toContain(`href="${encodeURI(f.file)}"`);
    expect(index).toContain(`${files.length} files, ${total} issues`);
    expect(r.err).toContain('[overhead]');
  });

  it('near an element tag within 15 m, a bbox, and where on a property, from one list', async () => {
    const probe = await cli(['run', 'issues.overhead', '--param', 'near=#1', '--param', 'radius=15', '--issues', list, '--json', '--out', join(dir, 'n1.svg'), model]);
    expect(probe.code).toBe(0);
    const n = probe.json.value.issues as number;
    expect(n).toBeGreaterThan(0);
    const wide = await cli(['run', 'issues.overhead', '--param', 'near=#1', '--param', 'radius=500', '--issues', list, '--json', '--out', join(dir, 'n2.svg'), model]);
    expect(wide.json.value.issues).toBeGreaterThan(n);
    const svg = readFileSync(join(dir, 'n1.svg'), 'utf8');
    expect(svg).toContain('within 15 m of');
  });

  it('a bbox region and a title', async () => {
    const r = await cli(['run', 'issues.overhead', '--param', 'region=bbox:0,0,30,30', '--param', 'title=Field pack', '--param', 'format=html', '--issues', list, '--json', '--out', join(dir, 'bbox.html'), model]);
    expect(r.code).toBe(0);
    expect(r.json.value.region).toBe('bbox:0,0,30,30');
    const html = readFileSync(join(dir, 'bbox.html'), 'utf8');
    expect(html).toContain('<title>Field pack</title>');
    expect(rows(html)).toBe(r.json.value.issues);
  });

  it('bbox on top of a level: part of one level; on split pages; with near; refusals', async () => {
    const lvl = await cli(['run', 'issues.overhead', '--param', 'region=level:Grade', '--param', 'format=html', '--issues', list, '--json', '--out', join(dir, 'grade.html'), model]);
    const area = await cli(['run', 'issues.overhead', '--param', 'region=bbox:0,0,30,30', '--param', 'format=html', '--issues', list, '--json', '--out', join(dir, 'area.html'), model]);
    const both = await cli(['run', 'issues.overhead', '--param', 'region=level:Grade', '--param', 'bbox=0,0,30,30', '--param', 'format=html', '--issues', list, '--json', '--out', join(dir, 'grade-area.html'), model]);
    expect([lvl.code, area.code, both.code]).toEqual([0, 0, 0]);
    expect(both.json.value.region).toBe('level:Grade+area');
    expect(both.json.value.file).toMatch(/-level-Grade.*-area\.html$/);
    expect(both.json.summary).toContain('area 0, 0 to 30, 30 m');
    expect(both.json.value.issues).toBeGreaterThan(0);
    expect(both.json.value.issues).toBeLessThan(Math.min(lvl.json.value.issues, area.json.value.issues));
    expect(both.json.value.shapes).toBeLessThan(lvl.json.value.shapes);
    expect(rows(readFileSync(join(dir, 'grade-area.html'), 'utf8'))).toBe(both.json.value.issues);
    // a job: the area as four numbers, one page per level cut to it
    const jobs = join(dir, 'area-jobs.json');
    writeFileSync(jobs, JSON.stringify([{ name: 'sw', bbox: [0, 0, 30, 30], splitBy: 'level', format: 'svg' }]));
    const split = await cli(['batch', jobs, '--issues', list, '--out', join(dir, 'area-split/'), model]);
    expect(split.code).toBe(0);
    const pages = (split.json.value.files as Array<{ file: string; issues: number }>);
    expect(pages.length).toBeGreaterThan(1);
    expect(pages.reduce((n, f) => n + f.issues, 0)).toBeLessThanOrEqual(area.json.value.issues);
    // near inside the area: the plan is where both overlap
    const near = await cli(['run', 'issues.overhead', '--param', 'bbox=0,0,30,30', '--param', 'near=15,15', '--param', 'radius=5', '--issues', list, '--json', '--out', join(dir, 'near-area.svg'), model]);
    expect(near.code).toBe(0);
    expect(near.json.summary).toContain('near 15,15');
    const outside = await cli(['run', 'issues.overhead', '--param', 'bbox=0,0,30,30', '--param', 'near=100,100', '--param', 'radius=5', '--issues', list, '--json', model]);
    expect(outside.code).toBe(1);
    expect(outside.out).toMatch(/outside the area/);
    const twice = await cli(['run', 'issues.overhead', '--param', 'region=bbox:0,0,5,5', '--param', 'bbox=0,0,1,1', '--issues', list, '--json', model]);
    expect(twice.code).toBe(1);
    expect(twice.out).toMatch(/already a bbox/);
    const three = await cli(['run', 'issues.overhead', '--param', 'bbox=0,0,1', '--issues', list, '--json', model]);
    expect(three.code).toBe(1);
    expect(three.out).toMatch(/four numbers.*such as 0,0,40,25/);
    writeFileSync(jobs, JSON.stringify([{ bbox: [0, 0] }]));
    const badJob = await cli(['batch', jobs, '--issues', list, '--out', join(dir, 'x/'), model]);
    expect(badJob.code).toBe(1);
  });

  it('xray batch jobs.json: one load, many files, an index, each job named and checked', async () => {
    const jobs = join(dir, 'jobs.json');
    writeFileSync(jobs, JSON.stringify({ defaults: { format: 'html', look: 'ghost' }, jobs: [
      { name: 'high', where: HIGH },
      { name: 'near-1', near: '#1', radius: 20, title: 'Near #1' },
      { name: 'area', region: 'bbox:0,0,30,30', fileName: '{model}-{job}-{n}' },
      { name: 'by-type', splitBy: 'type', format: 'svg' },
    ] }));
    const out = join(dir, 'batch');
    const r = await cli(['batch', jobs, '--issues', list, '--out', `${out}/`, model]);
    expect(r.code).toBe(0);
    expect(r.json.op).toBe('issues.overheadBatch');
    const names = (r.json.value.files as Array<{ file: string }>).map((f) => f.file);
    expect(names.slice(0, 3)).toEqual(['Process-Plant-high-ghost.html', 'Process-Plant-near-1-ghost.html', 'Process-Plant-area-3.html']);
    expect(names.slice(3).every((n) => /^Process-Plant-by-type-.+-ghost\.svg$/.test(n))).toBe(true);
    expect(new Set(names).size).toBe(names.length);
    expect(existsSync(join(out, 'index.html'))).toBe(true);
    for (const n of names) selfContained(readFileSync(join(out, n), 'utf8'));
    // the same through the operator
    const viaRun = await cli(['run', 'issues.overheadBatch', '--param', `jobsFile=${jobs}`, '--issues', list, '--json', '--out', join(dir, 'batch2/'), model]);
    expect(viaRun.json.value.count).toBe(names.length);
  });

  it('says plainly what is wrong, with exit code 1', async () => {
    const bad = join(dir, 'bad.json');
    writeFileSync(bad, '[{"name":"a"},{"radius":"far"}]');
    const a = await cli(['batch', bad, '--issues', list, '--out', `${dir}/x/`, model]);
    expect(a.code).toBe(1);
    expect(a.err).toContain('jobs[1].radius: expected number');
    const b = await cli(['run', 'issues.overhead', '--param', 'near=#1', '--issues', list, '--out', join(dir, 'b.svg'), model]);
    expect(b.code).toBe(1);
    expect(b.err).toContain('radius');
    const c = await cli(['run', 'issues.overhead', '--param', 'splitBy=level', '--issues', list, '--out', join(dir, 'c.html'), model]);
    expect(c.code).toBe(1);
    expect(c.err).toContain('--out as a directory');
    const d = await cli(['run', 'issues.overhead', '--param', "where=Priority = = 'x'", '--issues', list, '--out', join(dir, 'd.svg'), model]);
    expect(d.code).toBe(1);
    expect(d.err).toContain('where:');
    const e = await cli(['run', 'issues.overhead', '--param', 'splitBy=colour', '--issues', list, '--out', `${dir}/e/`, model]);
    expect(e.code).toBe(1);
    expect(e.err).toContain('splitBy: no issue column');
    const f = await cli(['batch', '--issues', list, model]);
    expect(f.code).toBe(1);
  });
});
