// CSV schedule reader: header names, delimiters, quoting, encodings, date formats and their ambiguity, percent, types, WBS and parent
// columns, predecessors, codes, and the errors with row numbers.
import { describe, expect, it } from 'vitest';
import { parseCsvSchedule, readCsvRows, looksLikeScheduleCsv } from '../src/schedule/csv';

describe('csv tokens', () => {
  it('detects comma, semicolon and tab, reads quotes, doubled quotes and line breaks in a field', () => {
    expect(readCsvRows('a;b;c\r\n1;"x;y";"he said ""hi"""\r\n')).toEqual({ delimiter: ';', rows: [['a', 'b', 'c'], ['1', 'x;y', 'he said "hi"']] });
    expect(readCsvRows('a,b\n"line1\nline2",2\n').rows[1]).toEqual(['line1\nline2', '2']);
    expect(readCsvRows('a\tb\n1\t2').delimiter).toBe('\t');
    expect(readCsvRows('﻿a,b\n1,2').rows[0]).toEqual(['a', 'b']);
  });
  it('knows a schedule table from another table', () => {
    expect(looksLikeScheduleCsv('Task,Start,Finish\nA,2027-01-01,2027-01-02')).toBe(true);
    expect(looksLikeScheduleCsv('a,b\n1,2')).toBe(false);
  });
});

describe('csv schedule reader', () => {
  it('reads flexible, case-insensitive column names', () => {
    const s = parseCsvSchedule('ACTIVITY ID,Activity Name,Start Date,End Date,% Complete\nA1,Dig,2027-03-01,2027-03-02,50\nA2,Pour,2027-03-03,2027-03-05,0\n');
    expect(s.tasks.map((t) => [t.code, t.name])).toEqual([['A1', 'Dig'], ['A2', 'Pour']]);
    expect(s.tasks[0]!.dates).toMatchObject({ earlyStart: '2027-03-01T08:00', earlyEnd: '2027-03-02T17:00', targetStart: '2027-03-01T08:00' });
    expect(s.tasks[0]).toMatchObject({ percentComplete: 50, status: 'active' });
    expect(s.tasks[1]).toMatchObject({ status: 'notStarted' });
  });

  it('uses the name as the code when there is no id column, and makes repeats unique', () => {
    const s = parseCsvSchedule('Task;Start;Finish\nDig;2027-03-01;2027-03-02\nDig;2027-03-03;2027-03-04\n');
    expect(s.tasks.map((t) => t.code)).toEqual(['Dig', 'Dig#3']);
    expect(s.warnings.join(' ')).toMatch(/appears twice/);
  });

  it('refuses a table without the required columns, naming what is there', () => {
    expect(() => parseCsvSchedule('id,name,start\nA,Dig,2027-03-01\n')).toThrow(/no column for a finish/);
    expect(() => parseCsvSchedule('foo,bar\n1,2\n')).toThrow(/no header row/);
    expect(() => parseCsvSchedule('start,finish\n2027-01-01,2027-01-02\n')).toThrow(/activity ID or name/);
  });

  describe('dates', () => {
    const one = (start: string, finish = start): string => `id,name,start,finish\nA,Dig,${start},${finish}\n`;
    it('reads ISO with time, with seconds, and with a T', () => {
      const s = parseCsvSchedule(one('2027-03-01 09:30', '2027-03-01T16:45:00'));
      expect(s.tasks[0]!.dates).toMatchObject({ earlyStart: '2027-03-01T09:30', earlyEnd: '2027-03-01T16:45' });
    });
    it('reads dotted dates as day.month.year, and month names', () => {
      expect(parseCsvSchedule(one('01.03.2027', '14 Mar 2027')).tasks[0]!.dates).toMatchObject({ earlyStart: '2027-03-01T08:00', earlyEnd: '2027-03-14T17:00' });
      expect(parseCsvSchedule(one('"Mar 4, 2027"', '4-Mar-27')).tasks[0]!.dates).toMatchObject({ earlyStart: '2027-03-04T08:00', earlyEnd: '2027-03-04T17:00' });
    });
    it('decides day/month by scanning the column for a day over 12', () => {
      const dmy = parseCsvSchedule('id,start,finish\nA,03/04/2027,13/04/2027\n');
      expect(dmy.tasks[0]!.dates).toMatchObject({ earlyStart: '2027-04-03T08:00', earlyEnd: '2027-04-13T17:00' });
      const mdy = parseCsvSchedule('id,start,finish\nA,03/04/2027,04/13/2027\n');
      expect(mdy.tasks[0]!.dates).toMatchObject({ earlyStart: '2027-03-04T08:00', earlyEnd: '2027-04-13T17:00' });
    });
    it('decides from another date column when this one is ambiguous', () => {
      const s = parseCsvSchedule('id,start,finish\nA,02/03/2027,05/03/2027\nB,10/03/2027,25/03/2027\n');
      expect(s.tasks[0]!.dates.earlyStart).toBe('2027-03-02T08:00');
    });
    it('refuses an ambiguous table naming the column and the row', () => {
      expect(() => parseCsvSchedule('id,start,finish\nA,02/03/2027,05/03/2027\n')).toThrow(/column "start" \(row 2: "02\/03\/2027"/);
    });
    it('refuses a column that mixes both orders', () => {
      expect(() => parseCsvSchedule('id,start,finish\nA,13/03/2027,14/03/2027\nB,03/13/2027,03/14/2027\n')).toThrow(/mixes day\/month\/year \(row 2\) and month\/day\/year \(row 3\)/);
    });
    it('reports unreadable dates with row and column, at most five of them', () => {
      expect(() => parseCsvSchedule('id,start,finish\nA,2027-03-01,tomorrow\nB,2027-02-30,2027-03-01\n')).toThrow(/row 2, column "finish": cannot read "tomorrow" as a date; row 3, column "start": cannot read "2027-02-30"/);
      const many = 'id,start,finish\n' + Array.from({ length: 8 }, (_, i) => `A${i},x,2027-01-01`).join('\n');
      expect(() => parseCsvSchedule(many)).toThrow(/and 3 more/);
    });
    it('reads Excel serial dates', () => {
      expect(parseCsvSchedule(one('46447', '46448')).tasks[0]!.dates).toMatchObject({ earlyStart: '2027-03-01T08:00', earlyEnd: '2027-03-02T17:00' });
    });
    it('a milestone finishes when it starts; a reversed pair is swapped with a warning', () => {
      const s = parseCsvSchedule('id,start,finish,milestone\nM,2027-03-01,,yes\nB,2027-03-05,2027-03-02,\n');
      expect(s.tasks[0]).toMatchObject({ type: 'milestone' });
      expect(s.tasks[0]!.dates).toMatchObject({ earlyStart: '2027-03-01T08:00', earlyEnd: '2027-03-01T08:00' });
      expect(s.tasks[1]!.dates.earlyStart).toBe('2027-03-02T08:00');
      expect(s.warnings.join(' ')).toMatch(/finish is before the start/);
    });
  });

  it('reads percent as 0-100, with a % sign, a decimal comma, or as a fraction', () => {
    const pct = (vals: string[]): Array<number | undefined> => parseCsvSchedule('id;start;finish;% complete\n' + vals.map((v, i) => `A${i};2027-03-01;2027-03-02;${v}`).join('\n')).tasks.map((t) => t.percentComplete);
    expect(pct(['45', '100', '0'])).toEqual([45, 100, 0]);
    expect(pct(['45%', '12,5%'])).toEqual([45, 12.5]);
    expect(pct(['0,25', '1', '0'])).toEqual([25, 100, 0]);
  });

  it('reads type, WBS text, actuals, baseline, critical and extra columns as codes and user fields', () => {
    const s = parseCsvSchedule([
      'ID;Name;WBS;Type;Start;Finish;Actual Start;Actual Finish;Baseline Start;Baseline Finish;Critical;Level;Crew',
      'A;Dig;Site/Earth;Task;2027-03-01;2027-03-02;2027-03-01;2027-03-02;2027-02-25;2027-02-26;yes;EG;3',
      'B;Frame;Site/Shell;Task;2027-03-03;2027-03-04;;;;;no;DG;4',
      'C;Done;;Finish milestone;2027-03-05;;;;;;;;',
    ].join('\n'));
    const [a, b, c] = s.tasks;
    expect(a).toMatchObject({ status: 'complete', driving: true, wbsPath: ['Site', 'Earth'], codes: { Level: 'EG' }, udfs: { Crew: 3 } });
    expect(a!.dates).toMatchObject({ targetStart: '2027-02-25T08:00', targetEnd: '2027-02-26T17:00', actualStart: '2027-03-01T08:00', actualEnd: '2027-03-02T17:00' });
    expect(b).toMatchObject({ driving: false, wbsPath: ['Site', 'Shell'] });
    expect(c).toMatchObject({ type: 'finishMilestone', wbsPath: [] });
    expect(s.codeTypes).toEqual({ Level: ['EG', 'DG'] });
    expect(s.udfLabels).toEqual(['Crew']);
    expect(s.wbs.map((w) => w.id)).toEqual(['Site/Earth', 'Site/Shell']);
  });

  it('turns a parent column into summaries and WBS paths', () => {
    const s = parseCsvSchedule('id,name,parent,start,finish\nS1,Shell,,2027-03-01,2027-03-10\nA,Walls,S1,2027-03-01,2027-03-05\nB,Roof,S1,2027-03-06,2027-03-10\n');
    expect(s.tasks.map((t) => [t.code, t.type])).toEqual([['S1', 'wbsSummary'], ['A', 'task'], ['B', 'task']]);
    expect(s.tasks[1]!.wbsPath).toEqual(['Shell']);
  });

  it('reads predecessors with type and lag, and drops unknown ones', () => {
    const s = parseCsvSchedule('id,start,finish,predecessors\nA,2027-03-01,2027-03-02,\nB,2027-03-03,2027-03-04,A\nC,2027-03-03,2027-03-04,A;BSS+2d\nD,2027-03-05,2027-03-06,B-4h Z9\n');
    expect(s.relations).toEqual([
      { taskId: 'B', predecessorId: 'A', type: 'FS', lagHours: 0 },
      { taskId: 'C', predecessorId: 'A', type: 'FS', lagHours: 0 },
      { taskId: 'C', predecessorId: 'B', type: 'SS', lagHours: 16 },
      { taskId: 'D', predecessorId: 'B', type: 'FS', lagHours: -4 },
    ]);
    expect(s.warnings.join(' ')).toMatch(/"Z9" is not an activity/);
  });

  it('takes project and data date from rows above the header, else the latest actual date, else none', () => {
    const withRows = parseCsvSchedule('Project;Haus\nData date;14.03.2027 08:00\nid;start;finish\nA;2027-03-01;2027-03-02\n');
    expect(withRows.project).toMatchObject({ shortName: 'Haus', dataDate: '2027-03-14T08:00' });
    const fromActuals = parseCsvSchedule('id,start,finish,actual start,actual finish\nA,2027-03-01,2027-03-02,2027-03-01,2027-03-02\n', { name: 'x' });
    expect(fromActuals.project.dataDate).toBe('2027-03-02T17:00');
    expect(fromActuals.warnings.join(' ')).toMatch(/latest actual date/);
    const none = parseCsvSchedule('id,start,finish\nA,2027-03-01,2027-03-02\n', { name: 'plan' });
    expect(none.project).toMatchObject({ shortName: 'plan' });
    expect(none.project.dataDate).toBeUndefined();
  });

  it('decodes Windows-1252 as Excel writes it', () => {
    const bytes = new Uint8Array([...new TextEncoder().encode('id;name;start;finish\nA;Fu'), 0xdf, ...new TextEncoder().encode('boden;2027-03-01;2027-03-02\n')]);
    expect(parseCsvSchedule(bytes).tasks[0]!.name).toBe('Fußboden');
  });
});
