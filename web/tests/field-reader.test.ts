import { describe, expect, it } from 'vitest';
import { metaLine, moreControl, readGroups } from '../src/field/reader';

describe('field sheet reading', () => {
  const groups = [
    { title: 'Issue', rows: [['Number', '#1'], ['Type', 'Punch'], ['Status', 'Open'], ['Priority', 'High']] as Array<[string, string]>, text: '' },
    { title: 'Description', rows: [], text: '  Crack in the wall.\nSee photo.  ' },
    { title: 'Dates', rows: [['Due', '2026-03-04'], ['Created', 'x']] as Array<[string, string]>, text: '' },
  ];
  it('reads type, status, priority, due and the description', () => {
    const r = readGroups(groups);
    expect(r).toEqual({ type: 'Punch', status: 'Open', priority: 'High', due: '2026-03-04', desc: 'Crack in the wall.\nSee photo.' });
    expect(metaLine(r)).toBe('Punch · Open · High · due 2026-03-04');
  });
  it('leaves out what is missing and falls back to the table row', () => {
    const r = readGroups([]);
    expect(r.desc).toBe('');
    expect(metaLine(r, 'Punch · Open')).toBe('Punch · Open');
    expect(metaLine({ ...r, due: '1 May' }, '')).toBe('due 1 May');
    expect(metaLine(r)).toBe('');
  });
  it('More and Less', () => {
    expect(moreControl('peek')).toEqual({ label: 'More ▲', next: 'half' });
    expect(moreControl('half').next).toBe('full');
    expect(moreControl('full')).toEqual({ label: 'Less ▼', next: 'peek' });
  });
});
