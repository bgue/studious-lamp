// `xray batch ... --watch`: the loop logic with a fake watcher and fake timers (tools/xray/watch.mjs), the argument rules, and one real run on
// the FZK-Haus model: edit an issue list (saved by rename, the way editors do) and see a second run.
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
// @ts-expect-error the test tsconfig has no node types for fs/promises
import { rename } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { CliArgError, parseCli } from '../src/ops/cliArgs';
import { modelIfc } from './ifcsave-helpers';
// @ts-expect-error plain .mjs without types
import { createWatchLoop } from '../tools/xray/watch.mjs';
// @ts-expect-error plain .mjs without types
import { run } from '../tools/xray.mjs';

type Run = { run: number; modelChanged: boolean };

/** Fake timers and a fake watcher: time moves only when the test says so. */
function fakes() {
  let t = 0;
  let seq = 0;
  const timers = new Map<number, { at: number; fn: () => void }>();
  let onChange: (p: string) => void = () => undefined;
  let closed = false;
  return {
    timers: { setTimer: (fn: () => void, ms: number) => { timers.set(++seq, { at: t + ms, fn }); return seq; }, clearTimer: (id: number) => { timers.delete(id); }, now: () => t },
    watch: (_paths: string[], cb: (p: string) => void) => { onChange = cb; return { close: () => { closed = true; } }; },
    touch: (p: string) => onChange(p),
    advance(ms: number) {
      t += ms;
      for (const [id, x] of [...timers]) if (x.at <= t) { timers.delete(id); x.fn(); }
    },
    pending: () => timers.size,
    isClosed: () => closed,
  };
}
const tick = (): Promise<void> => new Promise((r) => setTimeout(r, 0));

describe('watch loop', () => {
  const files = new Map([['/w/jobs.json', 'list'], ['/w/a.json', 'list'], ['/w/m.ifc', 'model']]);

  it('runs once at the start, then once per burst of changes (debounced), and reloads the model only for a model change', async () => {
    const f = fakes();
    const lines: string[] = [];
    const calls: Run[] = [];
    const loop = createWatchLoop({ files, watch: f.watch, log: (l: string) => lines.push(l), debounceMs: 500, ...f.timers, run: async (r: Run) => { calls.push(r); return { files: 3, issues: 12 }; } });
    const done = loop.start();
    await tick();
    expect(calls).toEqual([{ run: 1, modelChanged: true }]);
    expect(lines[0]).toMatch(/^\[\d\d:\d\d:\d\d\] run 1: 3 files written, 12 issues, 0 ms$/);
    // three events in a burst: one run, 500 ms after the last
    f.touch('/w/a.json'); f.advance(300); f.touch('/w/jobs.json'); f.advance(300); f.touch('/w/a.json');
    f.advance(499);
    await tick();
    expect(calls).toHaveLength(1);
    f.advance(1);
    await tick();
    expect(calls[1]).toEqual({ run: 2, modelChanged: false });
    // a model file: the model is read again
    f.touch('/w/m.ifc'); f.advance(500); await tick();
    expect(calls[2]).toEqual({ run: 3, modelChanged: true });
    // a file nobody asked about is ignored
    f.touch('/w/other.txt'); f.advance(2000); await tick();
    expect(calls).toHaveLength(3);
    loop.stop();
    expect(await done).toBe(0);
    expect(f.isClosed()).toBe(true);
  });

  it('prints the refusal of a failed run and keeps watching', async () => {
    const f = fakes();
    const lines: string[] = [];
    let n = 0;
    const loop = createWatchLoop({ files, watch: f.watch, log: (l: string) => lines.push(l), ...f.timers, run: async () => { if (++n === 2) throw new Error('jobs[1].radius: expected number'); return { files: 1, issues: 1 }; } });
    const done = loop.start();
    await tick();
    f.touch('/w/jobs.json'); f.advance(500); await tick();
    expect(lines[1]).toMatch(/run 2 failed \(0 ms\): jobs\[1\]\.radius: expected number$/);
    f.touch('/w/jobs.json'); f.advance(500); await tick();
    expect(lines[2]).toMatch(/run 3: 1 file written, 1 issue, 0 ms$/);
    loop.stop();
    await done;
  });

  it('a change during a run makes one more run after it, and a model change is not lost', async () => {
    const f = fakes();
    const calls: Run[] = [];
    let release: () => void = () => undefined;
    let first = true;
    const loop = createWatchLoop({ files, watch: f.watch, log: () => undefined, ...f.timers, run: async (r: Run) => { calls.push(r); if (first) { first = false; await new Promise<void>((res) => { release = res; }); } return { files: 0, issues: 0 }; } });
    const done = loop.start();
    await tick();
    f.touch('/w/a.json'); f.touch('/w/m.ifc'); f.touch('/w/a.json');
    expect(f.pending()).toBe(0); // nothing is timed while a run is going
    release(); await tick();
    expect(f.pending()).toBe(1);
    f.advance(500); await tick();
    expect(calls).toEqual([{ run: 1, modelChanged: true }, { run: 2, modelChanged: true }]);
    f.advance(5000); await tick();
    expect(calls).toHaveLength(2);
    loop.stop(); await done;
  });

  it('stop during a run waits for it, and stop cancels a waiting debounce', async () => {
    const f = fakes();
    let release: () => void = () => undefined;
    const calls: number[] = [];
    const loop = createWatchLoop({ files, watch: f.watch, log: () => undefined, ...f.timers, run: async () => { calls.push(1); await new Promise<void>((res) => { release = res; }); return { files: 0, issues: 0 }; } });
    let ended = false;
    const done = loop.start().then((c: number) => { ended = true; return c; });
    await tick();
    loop.stop(); await tick();
    expect(ended).toBe(false);
    release();
    expect(await done).toBe(0);
    const g = fakes();
    const l2 = createWatchLoop({ files, watch: g.watch, log: () => undefined, ...g.timers, run: async () => ({ files: 0, issues: 0 }) });
    const d2 = l2.start(); await tick();
    g.touch('/w/a.json');
    expect(g.pending()).toBe(1);
    l2.stop();
    expect(g.pending()).toBe(0);
    expect(await d2).toBe(0);
  });
});

describe('--watch arguments', () => {
  it('batch takes --watch; not with --json, without --out or a model, nor on run', () => {
    expect(parseCli(['batch', 'j.json', '--out', 'o', '--watch', 'm.ifc'])).toMatchObject({ watch: true, out: 'o', files: ['m.ifc'] });
    expect(parseCli(['batch', 'j.json', '--out', 'o', 'm.ifc'])).not.toHaveProperty('watch');
    expect(() => parseCli(['batch', 'j.json', '--out', 'o', '--watch', '--json', 'm.ifc'])).toThrow(/--watch cannot be combined with --json/);
    expect(() => parseCli(['batch', 'j.json', '--watch', 'm.ifc'])).toThrow(/needs --out/);
    expect(() => parseCli(['batch', 'j.json', '--out', 'o', '--watch'])).toThrow(CliArgError);
    expect(() => parseCli(['run', 'issues.overhead', '--watch', 'm.ifc'])).toThrow(/for batch/);
  });
});

vi.setConfig({ testTimeout: 300000 });
const dir = mkdtempSync(join(tmpdir(), 'xray-watch-'));
afterAll(() => rmSync(dir, { recursive: true, force: true }));

describe('xray batch --watch on FZK-Haus', () => {
  it('runs, sees an edited issue list (saved by rename) and runs again; Ctrl-C ends with 0', async () => {
    const list = join(dir, 'punch.json');
    writeFileSync(list, readFileSync(join(__dirname, '../public/samples/fzk-punch.json')));
    const jobs = join(dir, 'jobs.json');
    writeFileSync(jobs, JSON.stringify({ defaults: { format: 'html' }, jobs: [{ name: 'all' }] }));
    const out = join(dir, 'pack');
    const lines: string[] = [];
    const errs: string[] = [];
    const ac = new AbortController();
    const waitFor = async (n: number): Promise<void> => { for (let i = 0; i < 600 && lines.length < n; i++) await new Promise((r) => setTimeout(r, 100)); expect(lines.length).toBeGreaterThanOrEqual(n); };
    const p = run(['batch', jobs, '--issues', list, '--out', out, '--watch', modelIfc('AC20-FZK-Haus.ifc')], { out: (s: string) => lines.push(s), err: (s: string) => errs.push(s), signal: ac.signal }) as Promise<number>;
    await waitFor(1);
    expect(lines[0]).toMatch(/^\[\d\d:\d\d:\d\d\] run 1: 3 files written, 5 issues, \d+ ms$/);
    expect(existsSync(join(out, 'index.html'))).toBe(true);
    const index1 = readFileSync(join(out, 'index.html'), 'utf8');
    // an editor saves by writing a new file and renaming it over the old one
    const doc = JSON.parse(readFileSync(list, 'utf8'));
    doc.issues = doc.issues.slice(0, 3);
    writeFileSync(`${list}.new`, JSON.stringify(doc));
    await rename(`${list}.new`, list);
    await waitFor(2);
    expect(lines[1]).toMatch(/run 2: 3 files written, 3 issues, \d+ ms$/);
    expect(readFileSync(join(out, 'index.html'), 'utf8')).not.toBe(index1);
    // a faulty jobs file: the refusal is printed, the watch goes on, and a fixed file runs again
    writeFileSync(jobs, JSON.stringify([{ bbox: [0, 0] }]));
    await waitFor(3);
    expect(lines[2]).toMatch(/run 3 failed .*bbox/);
    writeFileSync(jobs, JSON.stringify({ defaults: { format: 'html' }, jobs: [{ name: 'all' }] }));
    await waitFor(4);
    expect(lines[3]).toMatch(/run 4: 3 files written, 3 issues/);
    ac.abort();
    expect(await p).toBe(0);
    expect(errs.join('\n')).not.toMatch(/[Pp]rivate|token/);
  });
});
