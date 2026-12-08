import { describe, expect, it } from 'vitest';
import { ProgressController } from '../src/map4d/progressController';
import { MemoryProgressBackend, ProgressStore } from '../src/map4d/progressStore';
import type { FourDLinks } from '../src/schedule/types';
import { buildSchedule } from './fourd-fixtures';

const schedule = buildSchedule();
const links: FourDLinks = { id: 'l', model: { identity_key: 'k' }, links: [{ id: '1', activity: 'A310', role: 'build', elements: ['WALLA2', 'WALLB2'], status: 'accepted' }] };

function make(backend = new MemoryProgressBackend(), sel: string[] = ['WALLA2']) {
  let changed = 0;
  let clock = Date.parse('2027-01-26T09:00:00Z');
  const store = new ProgressStore(async () => backend);
  const pc = new ProgressController({
    schedule: () => schedule, links: () => links, modelKey: () => 'fixture|31', modelName: () => 'fixture.ifc',
    elementName: (g) => `Name ${g}`, selection: () => sel, changed: () => { changed++; },
  }, store, () => new Date((clock += 1000)));
  return { pc, changes: () => changed, backend };
}

describe('progress controller', () => {
  it('marks selected elements and activities, undoes, removes, and applies', async () => {
    const { pc, changes } = make();
    await pc.sync();
    expect(pc.applying).toBe(false);
    expect(pc.mark({ state: 'installed', date: '2027-01-26' })).toMatchObject({ ok: true, added: 1 });
    expect(pc.applying).toBe(true);
    expect(pc.records[0]!.target).toEqual({ kind: 'element', id: 'WALLA2' });
    expect(pc.records[0]!.label).toBe('Name WALLA2');
    expect(pc.mark({ state: 'percent', percent: 30, activity: 'A310', date: '2027-01-27' }).ok).toBe(true);
    expect(pc.active()).toHaveLength(2);
    expect(pc.overlay()!.applied[0]!.source).toBe('activity');
    expect(pc.mark({ state: 'percent', activity: 'A310' }).ok).toBe(false);
    expect(pc.mark({ state: 'started', activity: 'NOPE' }).ok).toBe(false);
    pc.setApplying(false);
    expect(pc.active()).toBeUndefined();
    pc.setApplying(true);
    expect(pc.undo()!.target.id).toBe('A310');
    expect(pc.records).toHaveLength(1);
    expect(pc.remove(pc.records[0]!.id)).toBe(true);
    expect(pc.records).toHaveLength(0);
    expect(changes()).toBeGreaterThan(4);
  });
  it('refuses an empty selection and keeps records per model and schedule in the store', async () => {
    const empty = make(new MemoryProgressBackend(), []);
    await empty.pc.sync();
    expect(empty.pc.mark({ state: 'started' }).ok).toBe(false);
    const a = make();
    await a.pc.sync();
    a.pc.mark({ state: 'started', date: '2027-01-26' });
    await new Promise((r) => setTimeout(r, 5));
    const b = make(a.backend);
    await b.pc.sync();
    expect(b.pc.records).toHaveLength(1);
  });
  it('writes and reads the file, merges a second copy once and names a file from another schedule', async () => {
    const { pc } = make();
    await pc.sync();
    pc.mark({ state: 'installed', date: '2027-01-26', note: 'done' });
    const text = pc.exportText();
    expect(text).toMatch(/"schema": "xray-progress\/1"/);
    expect(pc.fileName(new Date('2027-02-01T12:00:00Z'))).toBe('fixture-site-progress-2027-02-01.progress.json');
    const again = pc.importText(text, 'a.progress.json');
    expect(again.added).toBe(0);
    const other = make();
    await other.pc.sync();
    const r = other.pc.importText(text.replace(schedule.sourceHash, 'ffff'), 'b.progress.json');
    expect(r).toMatchObject({ ok: true, added: 1 });
    expect(r.message).toMatch(/another schedule/);
    expect(pc.importText('{}', 'x').ok).toBe(false);
  });
});
