// `xray run issues.overhead --render` and `xray batch --render`: the arguments, the parameters, the file names, the missing-Playwright refusal
// and the files an operator run writes with a renderer. The renderer is a fake (a port that returns canned pictures); the real one (Chromium round
// the viewer) is exercised by bench/smoke-cli-render.mjs.
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { parseCli } from '../src/ops/cliArgs';
import { buildIndexHtml } from '../src/issues/overheadIndex';
import { RENDER_DEFAULTS, buildSplitHtml, bytesOfDataUrl, pngNames, renderJobOf, renderSettings, splitLayout, splitSubtitle } from '../src/issues/overheadRender';
import type { RenderJob, RenderPort, RenderResult } from '../src/issues/overheadRender';
import { modelIfc } from './ifcsave-helpers';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';
// @ts-expect-error plain .mjs without types
import { MISSING, loadPlaywright } from '../tools/xray/render.mjs';

vi.setConfig({ testTimeout: 300000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-render-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));

const PNG1 = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==';
const WEBP = 'data:image/webp;base64,UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA==';

/** A renderer that draws nothing: canned pictures, and a record of what it was asked for. */
function fakePort(): RenderPort & { jobs: RenderJob[]; shots: string[]; closed: boolean; started: boolean; start(): Promise<void>; close(): Promise<void> } {
  const port = {
    jobs: [] as RenderJob[], shots: [] as string[], closed: false, started: false,
    async start() { port.started = true; },
    async close() { port.closed = true; },
    async pack(job: RenderJob): Promise<RenderResult> {
      port.jobs.push(job);
      const pins = job.pins.map((p) => [p.n, 0.5, 0.5] as [number, number, number]);
      const shots: RenderResult['shots'] = {};
      if (job.area) { shots.area = { src: WEBP, w: 1280, h: 800, pins }; shots.areaNote = 'fake 3D view'; }
      const shotPngs: Record<number, string> = {};
      if (job.shots) {
        shots.shots = {};
        for (const p of job.pins.slice(0, job.shotLimit)) { shots.shots[p.n] = { src: WEBP, w: 640, h: 400, pins: [[p.n, 0.5, 0.5]] }; if (job.shotPng) shotPngs[p.n] = PNG1; }
      }
      return { shots, pictures: Object.fromEntries(job.pictures.map((x) => [x.key, { src: PNG1, w: x.w, h: x.h }])), shotPngs, report: { areaBytes: 10, shotBytes: 0, shots: Object.keys(shotPngs).length, reduced: false } };
    },
    async screenshot(html: string, o: { width: number; height: number; scale: number }): Promise<Uint8Array> { port.shots.push(`${o.width}x${o.height}@${o.scale}:${html.length}`); return bytesOfDataUrl(PNG1); },
    async thumbnail(): Promise<string> { return 'data:image/jpeg;base64,/9j/4AAQSkZJRg=='; },
  };
  return port;
}

async function cli(argv: string[], extra: Record<string, unknown> = {}): Promise<{ code: number; out: string; err: string; json: any }> {
  let out = '';
  let err = '';
  const code = (await run(argv, { out: (s: string) => (out += `${s}\n`), err: (s: string) => (err += `${s}\n`), ...extra })) as number;
  let json: unknown = null;
  try { json = JSON.parse(out); } catch { /* text */ }
  return { code, out, err, json };
}

const model = modelIfc('Process-Plant.ifc');
const list = join(__dirname, '../public/samples/process-plant-punch.json');
const HIGH = "Priority IN ('High', 'Critical')";

describe('arguments', () => {
  it('--render and --viewer are read by run and batch; --render becomes the parameter render=true, an explicit --param render=false comes after it', () => {
    const a = parseCli(['run', 'issues.overhead', '--render', '--viewer', 'v.html', '--param', 'shots=true', 'm.ifc']);
    expect(a).toMatchObject({ cmd: 'run', render: true, viewer: 'v.html' });
    if (a.cmd !== 'run') throw new Error('run');
    expect(a.params).toEqual([['render', 'true'], ['shots', 'true']]);
    const b = parseCli(['batch', 'jobs.json', '--render', 'm.ifc']);
    if (b.cmd !== 'run') throw new Error('run');
    expect(b.render).toBe(true);
    expect(b.params).toEqual([['render', 'true'], ['jobsFile', 'jobs.json']]);
    const c = parseCli(['run', 'issues.overhead', 'm.ifc']);
    if (c.cmd !== 'run') throw new Error('run');
    expect(c.render).toBe(false);
    expect(c.params).toEqual([]);
    expect(() => parseCli(['run', 'issues.overhead', '--render=yes'])).toThrow('takes no value');
  });
});

describe('render settings', () => {
  it('defaults: png, 1600 x 1000, scale 1, no shots, 60 shots at most', () => {
    expect(renderSettings({})).toEqual({ area: true, png: true, width: 1600, height: 1000, scale: 1, shots: false, shotLimit: 60 });
    expect(RENDER_DEFAULTS.width).toBe(1600);
  });
  it('checks each value and says which', () => {
    expect(renderSettings({ width: 800, height: 600, scale: 2, shots: true, shotLimit: 5, png: false })).toEqual({ area: true, png: false, width: 800, height: 600, scale: 2, shots: true, shotLimit: 5 });
    expect(() => renderSettings({ width: 100 })).toThrow('width: a whole number from 320 to 4096');
    expect(() => renderSettings({ height: 1.5 })).toThrow('height');
    expect(() => renderSettings({ scale: 3 })).toThrow('scale: 1 or 2');
    expect(() => renderSettings({ shotLimit: 0 })).toThrow('shotLimit');
    expect(() => renderSettings({ png: 'yes' })).toThrow('png: true or false');
  });
});

describe('file names and the pages', () => {
  it('the pictures are named after the file: -3d.png, -split.png, -shots/<n>.png', () => {
    expect(pngNames('Plant-Deck-glow.html')).toMatchObject({ base: 'Plant-Deck-glow', three: 'Plant-Deck-glow-3d.png', split: 'Plant-Deck-glow-split.png', shotsDir: 'Plant-Deck-glow-shots' });
    expect(pngNames('a.svg').shot(12)).toBe('a-shots/12.png');
  });
  it('the split layout fills the picture: two panes of equal size, the strip and the legend', () => {
    const l = splitLayout(1600, 1000);
    expect(l.pane.w * 2 + l.gap + 2 * l.pad).toBeLessThanOrEqual(1600);
    expect(l.pane.h + l.strip + l.legend + 2 * l.pad + l.gap).toBeLessThanOrEqual(1000);
    expect(l.pane.w).toBeGreaterThan(700);
  });
  it('the render job of a file carries the pins, the look and the pictures at the PNG size (with the scale)', () => {
    const d: any = { look: 'glow', regionLabel: 'Level Deck', bounds: [0, 0, 10, 10], zRange: [0, 5], pinZ: { 1: 1 }, pins: [{ n: 1, guid: 'g1', x: 1, y: 2, colour: '#ff0000' }, { n: 2, guid: 'g2', x: 3, y: 4, colour: '#00ff00' }] };
    const s = renderSettings({ scale: 2, shots: true });
    const j = renderJobOf(d, { settings: s, html: true, base: 1234, pinElements: new Map([['g1', 'EL1']]) });
    expect(j.pictures).toEqual([{ key: '3d', w: 3200, h: 2000 }, { key: 'split', w: splitLayout(1600, 1000).pane.w * 2, h: splitLayout(1600, 1000).pane.h * 2 }]);
    expect(j.pins[0]).toMatchObject({ n: 1, element: 'EL1' });
    expect(j.pins[1]).not.toHaveProperty('element');
    expect(j).toMatchObject({ area: true, shots: true, shotLimit: 60, shotPng: { w: 1920, h: 1200 }, base: 1234, look: 'glow' });
    const none = renderJobOf(d, { settings: renderSettings({ png: false }), html: true, base: 0, pinElements: new Map() });
    expect(none.pictures).toEqual([]);
    expect(none.shotPng).toBeUndefined();
  });
  it('the split page: title strip, plan, the 3D picture, the legend once; nothing from the network', () => {
    const d: any = {
      modelName: 'Plant.ifc', regionLabel: 'Level Deck', look: 'glow', date: new Date('2026-03-04T10:00:00Z'), subsetText: "Status = 'Open'", legend: [{ label: 'Punch', colour: '#0072b2', count: 3 }, { label: 'RFI', colour: '#d55e00', count: 1 }], legendBy: 'type',
      bounds: [0, 0, 20, 10], shapes: { groups: [] }, grid: [], outlines: [], pins: [{ n: 1, guid: 'a', x: 5, y: 5, colour: '#0072b2', group: 'Punch', type: 'Punch', status: 'Open', priority: 'High', title: 't', place: '', assignee: '', props: [] }], northDeg: 0,
      droppedProps: [], propNames: [], people: false, footNote: '', byType: [], noPin: 0,
    };
    expect(splitSubtitle(d)).toBe("Plant.ifc · Level Deck · Status = 'Open' · 2026-03-04 · Glow look · 1 issue");
    const html = buildSplitHtml(d, { width: 1600, height: 1000, threeSrc: PNG1 });
    expect(html).toContain('Plant.ifc: issues, Level Deck');
    expect(html).toContain(`src="${PNG1}"`);
    expect(html.match(/Pins by type/g)).toHaveLength(1);
    expect(html).toContain('Punch');
    expect(html.replace(/xmlns="http:\/\/www\.w3\.org\/2000\/svg"/g, '')).not.toMatch(/https?:|url\((?!#)|@import|<link|<script/i);
  });
  it('the index shows a thumbnail and the PNG links of a row, and none when no row has one', () => {
    const rows = [
      { file: 'a-glow.html', label: 'Level A', issues: 3, bytes: 5000, detail: 'Level A', thumb: 'data:image/jpeg;base64,/9j/4AAQ', images: [{ file: 'a-glow-split.png', label: 'Plan and 3D side by side (PNG)' }, { file: 'a-glow-3d.png', label: '3D view (PNG)' }] },
      { file: 'b-glow.html', label: 'Level B', issues: 1, bytes: 4000, detail: 'Level B' },
    ];
    const html = buildIndexHtml({ title: 'T', modelName: 'M', date: new Date('2026-01-02T00:00:00Z'), rows });
    expect(html).toContain('<img src="data:image/jpeg;base64,/9j/4AAQ"');
    expect(html).toContain('href="a-glow-split.png"');
    expect(html).toContain('href="a-glow.html"><img');
    expect(html.match(/<img /g)).toHaveLength(1);
    expect(html.match(/<th>/g)).toHaveLength(2);
    const plain = buildIndexHtml({ title: 'T', modelName: 'M', date: new Date('2026-01-02T00:00:00Z'), rows: rows.map(({ thumb: _t, images: _i, ...r }) => r) });
    expect(plain).not.toContain('<img');
    expect(plain.match(/<th>/g)).toHaveLength(1);
  });
});

describe('--render on the command line', () => {
  it('without Playwright: exit 2, the install line, and nothing written', async () => {
    const out = join(dir, 'nopw');
    const r = await cli(['run', 'issues.overhead', '--render', '--param', 'format=html', '--issues', list, '--out', `${out}/`, model], { playwright: () => null });
    expect(r.code).toBe(2);
    expect(r.err).toContain('--render needs Playwright with Chromium: npm i -D playwright && npx playwright install chromium');
    expect(r.err).toBe(`xray: ${MISSING}\n`);
    expect(existsSync(out)).toBe(false);
    // a batch whose job asks for render: the same
    const jobs = join(dir, 'jobs-nopw.json');
    writeFileSync(jobs, JSON.stringify([{ name: 'a', render: true }]));
    const b = await cli(['batch', jobs, '--issues', list, '--out', `${out}/`, model], { playwright: () => null });
    expect(b.code).toBe(2);
    expect(existsSync(out)).toBe(false);
  });

  it('the Playwright lookup returns a module with chromium, or null (the resolver is the only thing the refusal depends on)', () => {
    const pw = loadPlaywright();
    expect(pw === null || typeof pw.chromium?.launch === 'function').toBe(true);
  });

  it('splitBy=level: each file gets its 3D picture, the PNG files, the shots; the index its thumbnails; the browser is started and closed once', async () => {
    const port = fakePort();
    const out = join(dir, 'levels');
    const r = await cli(['run', 'issues.overhead', '--render', '--param', 'format=html', '--param', 'look=glow', '--param', 'splitBy=level', '--param', 'shots=true', '--param', 'shotLimit=2', '--param', `where=${HIGH}`, '--issues', list, '--out', `${out}/`, model], { renderer: port });
    expect(r.code).toBe(0);
    expect(port.started).toBe(true);
    expect(port.closed).toBe(true);
    const files = r.json.value.files as Array<{ file: string; issues: number; images: string[] }>;
    expect(files.length).toBeGreaterThanOrEqual(2);
    expect(port.jobs).toHaveLength(files.length);
    const names = readdirSync(out);
    for (const f of files) {
      const pn = pngNames(f.file);
      expect(names).toContain(pn.three);
      expect(names).toContain(pn.split);
      const shotFiles = readdirSync(join(out, pn.shotsDir));
      expect(shotFiles.length).toBe(Math.min(2, f.issues));
      expect(shotFiles.every((n) => /^\d+\.png$/.test(n))).toBe(true);
      const html = readFileSync(join(out, f.file), 'utf8');
      expect(html).toContain('id="xo-shots"');
      expect(html).toContain('fake 3D view');
      expect(html).not.toMatch(/https?:\/\/(?!www\.w3\.org)/);
      // the PNG is real bytes
      expect(readFileSync(join(out, pn.split)).subarray(1, 4).toString()).toBe('PNG');
    }
    expect(port.shots).toHaveLength(files.length);
    expect(port.shots[0]).toMatch(/^1600x1000@1:/);
    const index = readFileSync(join(out, 'index.html'), 'utf8');
    expect(index.match(/<img src="data:image\/jpeg/g)).toHaveLength(files.length);
    for (const f of files) expect(index).toContain(`href="${pngNames(f.file).split}"`);
    expect(r.err).toContain('[render]');
  });

  it('width, height, scale and png=false reach the renderer; png=false writes no PNG file', async () => {
    const port = fakePort();
    const out = join(dir, 'nopng');
    const r = await cli(['run', 'issues.overhead', '--render', '--param', 'format=html', '--param', 'png=false', '--param', 'width=800', '--param', 'height=500', '--param', 'scale=2', '--issues', list, '--out', `${out}/`, model], { renderer: port });
    expect(r.code).toBe(0);
    expect(readdirSync(out).filter((n) => n.endsWith('.png'))).toEqual([]);
    expect(port.jobs[0]!.pictures).toEqual([]);
    expect(port.jobs[0]!.area).toBe(true);
    const out2 = join(dir, 'size');
    const p2 = fakePort();
    const r2 = await cli(['run', 'issues.overhead', '--render', '--param', 'format=svg', '--param', 'width=800', '--param', 'height=500', '--param', 'scale=2', '--issues', list, '--out', `${out2}/`, model], { renderer: p2 });
    expect(r2.code).toBe(0);
    expect(p2.jobs[0]!.area).toBe(false);
    expect(p2.jobs[0]!.pictures[0]).toEqual({ key: '3d', w: 1600, h: 1000 });
    expect(p2.shots[0]).toMatch(/^800x500@2:/);
    expect(readdirSync(out2).filter((n) => n.endsWith('.png')).length).toBe(2);
    expect(readdirSync(out2).filter((n) => n.endsWith('.svg')).length).toBe(1);
  });

  it('one file with --out file.html: the PNG files take its name', async () => {
    const out = join(dir, 'single');
    const r = await cli(['run', 'issues.overhead', '--render', '--param', 'format=html', '--issues', list, '--out', join(dir, 'single.html'), model], { renderer: fakePort() });
    expect(r.code).toBe(0);
    expect(existsSync(join(dir, 'single.html'))).toBe(true);
    expect(existsSync(join(dir, 'single-3d.png'))).toBe(true);
    expect(existsSync(join(dir, 'single-split.png'))).toBe(true);
    void out;
  });

  it('refuses what is wrong with exit 1 and writes nothing: render parameters without --render, a bad width, a failing renderer is exit 3', async () => {
    const a = await cli(['run', 'issues.overhead', '--param', 'shots=true', '--issues', list, '--out', join(dir, 'x1.svg'), model]);
    expect(a.code).toBe(1);
    expect(a.err).toContain('shots: these are for the 3D pictures; add render = true');
    const b = await cli(['run', 'issues.overhead', '--render', '--param', 'width=10', '--issues', list, '--out', join(dir, 'x2/'), model], { renderer: fakePort() });
    expect(b.code).toBe(1);
    expect(b.err).toContain('width');
    const port = fakePort();
    port.pack = async () => { throw new Error('GL lost'); };
    const c = await cli(['run', 'issues.overhead', '--render', '--param', 'format=html', '--issues', list, '--out', join(dir, 'x3/'), model], { renderer: port });
    expect(c.code).toBe(3);
    expect(c.err).toContain('the 3D pictures could not be drawn: GL lost');
    expect(existsSync(join(dir, 'x3'))).toBe(false);
    expect(port.closed).toBe(true);
  });

  it('a batch: render in the file turns it on for a job, render: false turns it off for another, and --render is the default of the rest', async () => {
    const jobs = join(dir, 'jobs.json');
    writeFileSync(jobs, JSON.stringify({ defaults: { format: 'html', look: 'ghost' }, jobs: [
      { name: 'high', where: HIGH, render: true },
      { name: 'plain', where: HIGH, render: false },
      { name: 'wide', where: HIGH, render: true, width: 800, height: 500, shots: true, shotLimit: 1 },
    ] }));
    const port = fakePort();
    const out = join(dir, 'batch');
    const r = await cli(['batch', jobs, '--issues', list, '--out', `${out}/`, model], { renderer: port });
    expect(r.code).toBe(0);
    expect(port.jobs.map((j) => j.regionLabel).length).toBe(2);
    const names = readdirSync(out);
    expect(names).toContain('Process-Plant-high-ghost-split.png');
    expect(names).toContain('Process-Plant-wide-ghost-3d.png');
    expect(names).not.toContain('Process-Plant-plain-ghost-split.png');
    expect(readdirSync(join(out, 'Process-Plant-wide-ghost-shots'))).toHaveLength(1);
    const index = readFileSync(join(out, 'index.html'), 'utf8');
    expect(index.match(/<img /g)).toHaveLength(2);
    // --render as the default for jobs that do not say
    const jobs2 = join(dir, 'jobs2.json');
    writeFileSync(jobs2, JSON.stringify([{ name: 'a', format: 'html' }, { name: 'b', format: 'svg', render: false }]));
    const p2 = fakePort();
    const r2 = await cli(['batch', jobs2, '--render', '--issues', list, '--out', join(dir, 'batch2/'), model], { renderer: p2 });
    expect(r2.code).toBe(0);
    expect(p2.jobs).toHaveLength(1);
    // and without --render and without render in the file the renderer is never asked
    const p3 = fakePort();
    const r3 = await cli(['batch', jobs2, '--issues', list, '--out', join(dir, 'batch3/'), model], { renderer: p3 });
    expect(r3.code).toBe(0);
    expect(p3.started).toBe(false);
  });
});
