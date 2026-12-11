import { describe, expect, it } from 'vitest';
import { factsLines, gripDrag, gripTap, metaLine, movedFar, readGroups } from '../src/field/reader';

describe('field card reading', () => {
  const groups = [
    { title: 'Issue', rows: [['Number', '#1'], ['Type', 'Punch'], ['Status', 'Open'], ['Priority', 'High']] as Array<[string, string]>, text: '' },
    { title: 'Place', rows: [['Level', 'Level 0'], ['Area', 'Hall'], ['Position', 'x 1 y 2 z 3 m']] as Array<[string, string]>, text: '' },
    { title: 'Description', rows: [], text: '  Crack in the wall.\nSee photo.  ' },
    { title: 'Dates', rows: [['Due', '2026-03-04'], ['Created', 'x']] as Array<[string, string]>, text: '' },
    { title: 'People', rows: [['Assigned to', 'Sam'], ['Created by', 'Kim']] as Array<[string, string]>, text: '' },
  ];
  it('reads type, status, priority, due, level, place, assignee and the description', () => {
    const r = readGroups(groups);
    expect(r).toEqual({ type: 'Punch', status: 'Open', priority: 'High', due: '2026-03-04', desc: 'Crack in the wall.\nSee photo.', level: 'Level 0', place: 'Hall', assignee: 'Sam' });
    expect(metaLine(r)).toBe('Punch · Open · High · due 2026-03-04');
  });
  it('the assignee is only the "Assigned to" row: without the People group there is none', () => {
    expect(readGroups(groups.slice(0, 4)).assignee).toBe('');
    expect(readGroups([{ title: 'People', rows: [['Created by', 'Kim']], text: '' }]).assignee).toBe('');
  });
  it('gives two lines of facts', () => {
    expect(factsLines(readGroups(groups))).toEqual(['Punch · Open · High · due 2026-03-04', 'Level 0 · Hall · Sam']);
  });
  it('leaves out what is missing and falls back to the table row', () => {
    const r = readGroups([]);
    expect(r.desc).toBe('');
    expect(metaLine(r, 'Punch · Open')).toBe('Punch · Open');
    expect(metaLine({ ...r, due: '1 May' }, '')).toBe('due 1 May');
    expect(metaLine(r)).toBe('');
    expect(factsLines(r, 'Punch · Open')).toEqual(['Punch · Open', '']);
    expect(factsLines({ ...r, level: 'L1' })).toEqual(['', 'L1']);
  });
});

describe('field card states', () => {
  it('a tap on the grip toggles card and strip; a full card goes back to the card', () => {
    expect(gripTap('card')).toBe('strip');
    expect(gripTap('strip')).toBe('card');
    expect(gripTap('full')).toBe('card');
  });
  it('a drag up opens, a drag down closes, a short drag does nothing', () => {
    expect(gripDrag('card', -40)).toBe('full');
    expect(gripDrag('strip', -40)).toBe('card');
    expect(gripDrag('full', 40)).toBe('card');
    expect(gripDrag('card', 40)).toBe('strip');
    expect(gripDrag('card', -10)).toBeNull();
    expect(gripDrag('card', 23)).toBeNull();
  });
  it('a pointer that moved 8 px or more is a pan', () => {
    expect(movedFar(0, 0, 3, 4)).toBe(false);
    expect(movedFar(0, 0, 6, 8)).toBe(true);
  });
});
