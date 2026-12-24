// The nominal way of working a plan is held against: a few issues at a time from the site office, with a fixed time between two lots.
import { describe, expect, it } from 'vitest';
import { defaultConfig, readConfig } from '../src/dispatch/config';
import { nominal, nominalLine } from '../src/dispatch/nominal';
import type { Job, Problem, Slot } from '../src/dispatch/types';
import { parseCli } from '../src/ops/cliArgs';

const job = (n: number, more: Partial<Job> = {}): Job => ({ id: `j${n}`, number: n, kind: 'Punch', team: 'a', location: `p${n}`, work_minutes: 10, work_basis: 'standard', priority: 3, value: 10, ...more });
const slot = (n: number, to: number, more: Partial<Slot> = {}): Slot => ({ id: `s${n}`, label: `S${n}`, teams: ['a'], start: 'start', from_minute: 0, to_minute: to, ...more });
/** Jobs in a row, 60 m (one minute) apart. */
const make = (jobs: Job[], slots: Slot[]): Problem => ({
  format: 'xray-dispatch-problem/1', id: 'x', made: '2027-01-11T06:00:00Z', horizon_start: '2027-01-11T07:00:00Z', mode: 'assignees', model: { name: 'm.ifc' },
  levels: [{ id: 'l', label: 'L', index: 0 }], teams: [{ id: 'a', label: 'A' }, { id: 'b', label: 'B' }],
  locations: [{ id: 'start', x: 0, y: 0, z: 0, level: 'l' }, ...jobs.map((j) => ({ id: j.location, x: (j.number ?? 0) * 60, y: 0, z: 0, level: 'l' }))],
  jobs, slots, travel: { method: 'formula', walk_speed: 1 }, rules: { priority_order: 'first', one_zone_per_slot: false }, goals: { approach: 'tiers', terms: [{ goal: 'unserved_value', tier: 1 }] },
});
const lots = (p: Problem, at_a_time: number, trip_minutes: number): string[] => nominal(p, { at_a_time, trip_minutes }).lots.map((l) => `${l.slot}: ${l.jobs.join(' ')} ${l.start}-${l.finish}`);

describe('nominal', () => {
  it('hands out two at a time with the trip between two lots, not before the first or after the last', () => {
    const p = make([1, 2, 3, 4].map((n) => job(n)), [slot(1, 240)]);
    expect(lots(p, 2, 30)).toEqual(['s1: j1 j2 0-21', 's1: j3 j4 51-72']);
    const n = nominal(p, { at_a_time: 2, trip_minutes: 30 });
    expect([n.done, n.way, n.work]).toEqual([4, 32, 40]);
    expect(nominalLine(p, { at_a_time: 2, trip_minutes: 30 }, n)).toBe('Nominal: up to 2 at a time from the site office, 30 min there and back: 4 of 4 jobs, sent out 2 times, 32 min on the way');
    expect(lots(p, 1, 30)).toHaveLength(4);
  });
  it('gives the next lot to whoever is back first, by priority and then number', () => {
    expect(lots(make([job(1, { work_minutes: 60 }), job(2), job(3), job(4, { priority: 1 })], [slot(1, 240), slot(2, 240)]), 1, 5)).toEqual(['s1: j4 0-10', 's2: j1 0-60', 's1: j2 15-25', 's1: j3 30-40']);
  });
  it('stops at the end of the shift, with one job when two do not fit, and passes over what is too long', () => {
    expect(lots(make([1, 2, 3, 4].map((n) => job(n)), [slot(1, 65)]), 2, 30)).toEqual(['s1: j1 j2 0-21', 's1: j3 51-61']);
    expect(lots(make([job(1, { work_minutes: 500 }), job(2)], [slot(1, 60)]), 2, 30)).toEqual(['s1: j2 0-10']);
  });
  it('keeps the rules of the problem: teams, the length of a list, times and jobs that wait for others', () => {
    expect(nominal(make([job(1, { team: 'b' })], [slot(1, 60)]), { at_a_time: 2, trip_minutes: 0 }).done).toBe(0);
    expect(nominal(make([1, 2, 3].map((n) => job(n)), [slot(1, 600, { max_jobs: 1 })]), { at_a_time: 2, trip_minutes: 0 }).done).toBe(1);
    expect(nominal(make([job(1, { latest: 5 })], [slot(1, 60)]), { at_a_time: 2, trip_minutes: 0 }).done).toBe(0);
    expect(lots(make([job(1, { after: ['j2'] }), job(2, { work_minutes: 40 })], [slot(1, 240), slot(2, 240)]), 1, 0)).toEqual(['s1: j2 0-40', 's1: j1 40-50']);
    // two jobs that wait for each other are never handed out, and it ends
    expect(nominal(make([job(1, { after: ['j2'] }), job(2, { after: ['j1'] }), job(3)], [slot(1, 240)]), { at_a_time: 2, trip_minutes: 30 }).done).toBe(1);
  });
  it('is quick for a large list', () => {
    const p = make(Array.from({ length: 2000 }, (_, i) => job(i + 1)), Array.from({ length: 100 }, (_, i) => slot(i + 1, 480)));
    const t = performance.now();
    expect(nominal(p, { at_a_time: 2, trip_minutes: 30 }).done).toBeGreaterThan(1500);
    expect(performance.now() - t).toBeLessThan(2000);
  });
});

describe('its settings', () => {
  const f = { format: 'xray-dispatch-config/1' };
  it('are 2 and 30 unless given, also for settings kept by an older version', () => {
    expect(readConfig(f).nominal).toEqual({ at_a_time: 2, trip_minutes: 30 });
    expect(readConfig({ ...f, nominal: { trip_minutes: 45 } }).nominal).toEqual({ at_a_time: 2, trip_minutes: 45 });
    // the defaults are not shared between two configurations
    defaultConfig().nominal.at_a_time = 9;
    expect(defaultConfig().nominal.at_a_time).toBe(2);
    for (const nominal of [{ at_a_time: 1.5 }, { at_a_time: 0 }, { trip_minutes: -1 }, { other: 1 }, 3]) expect(() => readConfig({ ...f, nominal })).toThrow(/nominal/);
  });
  it('are options of dispatch check only', () => {
    expect(parseCli(['dispatch', 'check', 'p.json', 's.json', '--at-a-time', '1', '--trip', '20'])).toMatchObject({ op: 'dispatch.check', params: [['problem', 'p.json'], ['solution', 's.json'], ['atATime', '1'], ['trip', '20']] });
    expect(() => parseCli(['dispatch', 'solve', 'p.json', '--trip', '20'])).toThrow(/--trip is for dispatch check/);
  });
});
