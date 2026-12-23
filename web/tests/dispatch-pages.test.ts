// The dispatch planner around the solver: the problem made from issues and settings, the pages of a chosen plan, and the whole way on the command line
// (xray dispatch export, solve, check, pages) on the process plant with its sample punch list.
import { existsSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { afterAll, describe, expect, it, vi } from 'vitest';
import { modelIfc } from './ifcsave-helpers';
import { topic } from './field-helpers-a';
import { buildProblem, goalsOf, minutesTable } from '../src/dispatch/build';
import type { BuildInput } from '../src/dispatch/build';
import { defaultConfig, readConfig, suggestTeams } from '../src/dispatch/config';
import type { DispatchConfig } from '../src/dispatch/config';
import { pageJobs, splitList } from '../src/dispatch/pages';
import { issueTable } from '../src/issues/issueTable';
import type { FieldTopic } from '../src/issues/fieldTypes';
import type { SceneModel } from '../src/types';
// @ts-expect-error plain .mjs without types
import { commandWords, run } from '../tools/xray.mjs';

vi.setConfig({ testTimeout: 120000 });

const scene = { schema: 'xray-model/1', units: 'm', originShift: [0, 0, 0], storeys: [{ id: 0, name: 'Grade', elevation: 0 }, { id: 1, name: 'Deck', elevation: 4 }], elements: [], byGlobalId: new Map(), relations: { voids: [], fills: [], hosts: [], ports: [], systems: [] } } as unknown as SceneModel;
const mk = (n: number, type: string, discipline: string, x: number, y: number, extra: Partial<FieldTopic> = {}, psets: Record<string, Record<string, string>> = {}): FieldTopic => ({
  ...topic({ pinNumber: n, title: `Issue ${n}`, topicType: type, assignedTo: 'jane@example.com', description: 'secret words', pin: { position: [x, y, 0.5] } }, { level: { name: 'Grade', elevation: 0, source: 'import' }, psets: { Work: { Discipline: discipline }, ...psets } }), ...extra,
});
const topics = [mk(1, 'Inspection', 'Civil', 0, 0), mk(2, 'Inspection', 'Piping', 10, 0), mk(3, 'Work order', 'Piping', 20, 5), mk(4, 'RFI', 'Piping', 5, 5), mk(5, 'Inspection', 'Civil', 30, 0, { priority: '1' }), mk(6, 'Inspection', 'Civil', 40, 0)];
const input = (list: FieldTopic[] = topics): BuildInput => ({ topics: list, scene, numberOf: (t) => t.pinNumber ?? 0, isPrivate: (s) => s === 'Secret', modelName: 'Plant.ifc', now: Date.UTC(2027, 0, 10, 12) });
const config = (c: Partial<DispatchConfig> = {}): DispatchConfig => ({ ...defaultConfig(), teams: suggestTeams(topics, issueTable(topics, scene), () => false), starts: '2027-01-11T07:00:00Z', ...c });

describe('the problem from the issues', () => {
  it('suggests a team for each kind of issue, by discipline; other kinds are left out', () => {
    expect(config().teams).toEqual([
      { where: "type = 'Inspection'", team: 'QA', by: 'Discipline' }, { where: "type = 'RFI'", team: '' }, { where: "type = 'Work order'", team: 'Foreman', by: 'Discipline' },
    ]);
  });
  it('gives each job its team, minutes, priority and value, and says what is left out and why', () => {
    const list = [...topics, mk(7, 'Inspection', 'Civil', 0, 0, { topicStatus: 'Closed' }), mk(8, 'Inspection', 'Civil', 0, 0, { pin: undefined as never }), mk(9, 'Inspection', 'Civil', 0, 0, { topicStatus: 'Constrained' }), mk(10, 'Work order', 'Piping', 9, 9, {}, { Issue: { Estimate: 'PT90M' } })];
    const b = buildProblem(input(list), config({ people: { 'QA Civil': 2 }, minutes: { inspection: 25 } }));
    const p = b.problem;
    expect(b.teams.map((t) => [t.label, t.jobs])).toEqual([['QA Civil', 3], ['QA Piping', 1], ['Foreman Piping', 2]]);
    expect(p.slots.map((s) => s.label)).toEqual(['QA Civil 1', 'QA Civil 2', 'QA Piping', 'Foreman Piping']);
    expect(p.slots.map((s) => !!s.balance_group)).toEqual([true, true, false, false]);
    expect(p.jobs.map((j) => [j.number, j.work_minutes, j.work_basis, j.priority, j.value])).toEqual([[1, 25, 'standard', 3, 10], [2, 25, 'standard', 3, 10], [3, 45, 'standard', 3, 10], [5, 25, 'standard', 1, 1000], [6, 25, 'standard', 3, 10], [10, 90, 'issue', 3, 10]]);
    expect(p.excluded!.map((e) => [e.number, e.reason])).toEqual([[4, 'no_team'], [7, 'closed'], [8, 'no_position'], [9, 'constrained']]);
    expect(p.id).toMatch(/^XDP-[0-9a-f]{16}$/);
  });
  it('carries no description, assignee or private property', () => {
    const list = topics.map((t) => ({ ...t, field: { ...t.field!, psets: { ...t.field!.psets, Secret: { Code: 'hush' } } } }));
    const text = JSON.stringify(buildProblem(input(list), config()).problem);
    expect(text).not.toMatch(/jane|secret words|hush/);
    expect(() => buildProblem(input(list), config({ zone_by: 'Secret.Code' }))).toThrow(/private/);
  });
  it('the same work has the same id, other work another', () => {
    const id = (c: Partial<DispatchConfig>, now = 0): string => buildProblem({ ...input(), now }, config(c)).problem.id;
    expect(id({})).toBe(id({}, 5000));
    expect(id({})).not.toBe(id({ shift_hours: 5 }));
  });
  it('one walk for each zone and team; the zone factor goes on its places', () => {
    const b = buildProblem(input(), config({ divide: 'zones', zone_by: 'Discipline', walking: { ...defaultConfig().walking, zones: { piping: 1.5 } } }));
    expect(b.problem.mode).toBe('zones');
    expect(b.problem.slots.map((s) => [s.label, s.zones])).toEqual([['QA Civil, Civil', ['civil']], ['QA Piping, Piping', ['piping']], ['Foreman Piping, Piping', ['piping']]]);
    expect(b.problem.locations.filter((l) => l.access_factor === 1.5).map((l) => l.id)).toEqual(['at-2', 'at-3']);
  });
  it('starts and ends at the place given, and refuses one that is not there', () => {
    const p = buildProblem(input(), config({ start: '#3' })).problem;
    expect(p.locations[0]).toMatchObject({ id: 'start', x: 20, y: 5, level: 'level-1' });
    expect(p.slots[0]!.end).toBe('start');
    expect(buildProblem(input(), config({ start: '3, 4' })).problem.locations[0]).toMatchObject({ x: 3, y: 4, level: 'level-1' });
    expect(() => buildProblem(input(), config({ start: 'the gate' }))).toThrow(/^Start: /);
  });
  it('a team with nobody is left out; evenness counts only where a team has several people', () => {
    expect(buildProblem(input(), config({ people: { 'QA Civil': 0 } })).excluded).toEqual([{ reason: 'no_team', count: 4 }]);
    expect(goalsOf({ goal: 'best' }, false).terms.map((t) => t.goal)).toEqual(['unserved_value', 'walk_minutes']);
    expect(goalsOf({ goal: 'options' }, true)).toMatchObject({ approach: 'pareto', max_plans: 5 });
  });
  it('the settings file is checked', () => {
    expect(readConfig({ format: 'xray-dispatch-config/1', shift_hours: 6 })).toEqual({ ...defaultConfig(), shift_hours: 6 });
    for (const [v, why] of [[[], /object/], [{ format: 'x' }, /not a file/], [{ solver: 'rm -rf' }, /not a file/], [{ format: 'xray-dispatch-config/1', solver: 'x' }, /unknown field "solver"/], [{ format: 'xray-dispatch-config/1', shift_hours: 0 }, /shift_hours/], [{ format: 'xray-dispatch-config/1', people: { QA: 1.5 } }, /whole number/], [{ format: 'xray-dispatch-config/1', teams: [{ where: 1 }] }, /line 1/]] as const) expect(() => readConfig(v)).toThrow(why);
    expect(minutesTable({ punch: 30, Snag: 5 })).toMatchObject({ Punch: 30, Snag: 5, RFI: 10 });
  });
});

describe('the pages of a plan', () => {
  const p = buildProblem(input(), config()).problem;
  const key = (n: number): string => p.jobs.find((j) => j.number === n)!.id;
  const o = { listSize: 10, gps: false, updates: true };
  it('keeps the order; the leading priority 1 jobs are Do now, the rest If time', () => {
    const r = pageJobs(p, [{ slot: p.slots[0]!.id, jobs: [key(5), key(6), key(1)] }], topics, scene, o);
    const g = (n: number): string => topics[n - 1]!.guid;
    expect(r.jobs).toHaveLength(1);
    expect(r.jobs[0]).toMatchObject({ name: 'QA Civil', title: 'QA Civil: 3 jobs', ids: [g(5), g(6), g(1)], dispatch: `ids:${g(5)}`, dispatchOrder: 'given', region: 'level:Grade', updates: true });
    expect(pageJobs(p, [{ slot: p.slots[0]!.id, jobs: [key(6), key(1)] }], topics, scene, o).jobs[0]!.dispatch).toBe(`ids:${g(6)},${g(1)}`);
  });
  it('leaves off what is closed or gone since, and tells what moved', () => {
    const now = topics.map((t) => (t.pinNumber === 1 ? { ...t, topicStatus: 'Closed' } : t.pinNumber === 6 ? { ...t, pin: { ...t.pin!, position: [90, 0, 0.5] as [number, number, number] } } : t)).filter((t) => t.pinNumber !== 5);
    const r = pageJobs(p, [{ slot: p.slots[0]!.id, jobs: [key(5), key(6), key(1)] }], now, scene, o);
    expect(r.jobs[0]!.ids).toHaveLength(1);
    expect(r.notes.join(' ')).toMatch(/Closed since.*#1.*Not in the issues.*#5.*Moved.*#6/);
  });
  it('splits a long walk into lists of about ten', () => {
    const sizes = (n: number, k: number): number[] => splitList(Array.from({ length: n }, (_, i) => i), k).map((l) => l.length);
    expect(sizes(8, 10)).toEqual([8]);
    expect(sizes(14, 10)).toEqual([14]);
    expect(sizes(21, 10)).toEqual([11, 10]);
    expect(sizes(32, 10)).toEqual([11, 10, 11]);
    expect(pageJobs(p, [{ slot: p.slots[0]!.id, jobs: [key(5), key(6), key(1)] }], topics, scene, { ...o, listSize: 1 }).jobs.map((j) => j.title)).toEqual(['QA Civil, list 1 of 3: 1 job', 'QA Civil, list 2 of 3: 1 job', 'QA Civil, list 3 of 3: 1 job']);
  });
});

describe('xray dispatch', () => {
  const dir = mkdtempSync(join(tmpdir(), 'xray-dispatch-'));
  afterAll(() => rmSync(dir, { recursive: true, force: true }));
  const model = modelIfc('Process-Plant.ifc');
  const list = join(__dirname, '../public/samples/process-plant-punch.json');
  const at = (n: string): string => join(dir, n);
  const cli = async (...argv: string[]): Promise<{ code: number; err: string; json: any }> => {
    let out = '', err = '';
    const code = (await run(['dispatch', ...argv], { out: (s: string) => (out += `${s}\n`), err: (s: string) => (err += `${s}\n`) })) as number;
    let json: unknown = null;
    try { json = JSON.parse(out); } catch { /* text */ }
    return { code, err, json };
  };
  it('export, solve, check, pages', async () => {
    writeFileSync(at('settings.json'), JSON.stringify({ format: 'xray-dispatch-config/1', issues: "Status = 'Open'", teams: [{ where: "type = 'Inspection'", team: 'QA' }, { where: "type = 'Punch'", team: 'Foreman' }], people: { QA: 2, Foreman: 2 }, start: '12, 10', shift_hours: 6 }));
    const e = await cli('export', '--config', at('settings.json'), '--issues', list, '--out', at('problem.json'), model);
    expect(e.err + e.code).toMatch(/2 teams, 4 walks.*0$/s);
    const s = await cli('solve', at('problem.json'), '--effort', '2', '--out', at('solution.json'));
    expect(s.code).toBe(0);
    expect(s.json.value.plans[0]).toMatchObject({ allowed: true, broken: [], differs: [] });
    const c = await cli('check', at('problem.json'), at('solution.json'));
    expect(c.code).toBe(0);
    const g = await cli('pages', at('problem.json'), at('solution.json'), '--issues', list, '--out', at('crew'), model);
    expect(g.code).toBe(0);
    const files = readdirSync(at('crew')).filter((f) => f.endsWith('.html') && f !== 'index.html');
    expect(files.length).toBe(g.json.value.lists.length);
    expect(files.length).toBeGreaterThanOrEqual(4);
    expect(existsSync(at('crew/index.html'))).toBe(true);
    // the page has the jobs of the plan in its order, and no times
    const sol = JSON.parse(readFileSync(at('solution.json'), 'utf8')), prob = JSON.parse(readFileSync(at('problem.json'), 'utf8'));
    const numbers = new Map(prob.jobs.map((j: any) => [j.id, j.number]));
    const first = readFileSync(at(`crew/${files.sort().find((f) => /QA-1(-list-1-of-\d+)?\.html/.test(f))}`), 'utf8');
    const shown = [...first.matchAll(/<tr id="xo-r(\d+)"/g)].map((m) => Number(m[1]));
    const route = sol.plans[0].routes.find((r: any) => r.slot === 'qa-1').stops.map((x: any) => numbers.get(x.job));
    expect(shown).toEqual(route.slice(0, shown.length));
    expect(first).toContain("connect-src 'none'");
    expect(first.replace(/<script[\s\S]*?<\/script>/g, '')).not.toMatch(/\d min\b/);
  });
  it('an outside solver runs from the command line only, and its file is checked like any other', async () => {
    writeFileSync(at('copy.mjs'), "import { copyFileSync } from 'node:fs'; const [from, , to] = process.argv.slice(2); console.error('working'); copyFileSync(from, to);");
    const node = (globalThis as unknown as { process: { execPath: string } }).process.execPath;
    const ok = await cli('solve', at('problem.json'), '--solver', `"${node}" "${at('copy.mjs')}" "${at('solution.json')}"`, '--out', at('s2.json'), '--json');
    expect(ok.code).toBe(0);
    const bad = JSON.parse(readFileSync(at('solution.json'), 'utf8'));
    bad.plans[0].routes[0].stops.push(bad.plans[0].routes[1].stops[0]);
    writeFileSync(at('broken.json'), JSON.stringify(bad));
    const no = await cli('solve', at('problem.json'), '--solver', `"${node}" "${at('copy.mjs')}" "${at('broken.json')}"`, '--out', at('s3.json'), '--json');
    expect(no.code).toBe(3);
    expect(no.json.error.message).toMatch(/not allowed.*in the plan twice/s);
    expect((await cli('solve', at('problem.json'), '--solver', 'no-such-program-here', '--out', at('s4.json'))).err).toMatch(/could not be started/);
    expect((await cli('solve', at('problem.json'), '--solver', `"${node}" -e "process.exit(5)"`, '--out', at('s5.json'))).err).toMatch(/exit code 5/);
    expect((await cli('solve', at('problem.json'), '--solver', `"${node}" -e "0"`, '--out', at('s6.json'))).err).toMatch(/wrote no solution/);
  });
  it('says what is missing', async () => {
    for (const [argv, why] of [[[], /export, solve, check or pages/], [['solve'], /needs the problem file/], [['check', 'a'], /two files/], [['pages', at('problem.json'), at('solution.json'), model], /needs --out/], [['check', at('problem.json'), at('solution.json'), '--solver', 'x'], /--solver is for dispatch solve/]] as const) {
      const r = await cli(...argv);
      expect(r.code).toBe(1);
      expect(r.err).toMatch(why);
    }
    expect(commandWords(`python "my solver.py" --a='b c' d`)).toEqual(['python', 'my solver.py', '--a=b c', 'd']);
  });
});
