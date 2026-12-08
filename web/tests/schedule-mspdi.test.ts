// Microsoft Project XML (MSPDI) reader: code rule, dates, summaries, links, calendars, custom fields, errors; and the small XML reader.
import { describe, expect, it } from 'vitest';
import { parseMspdi, looksLikeMspdi } from '../src/schedule/mspdi';
import { parseXml } from '../src/schedule/xml';

const NS = 'xmlns="http://schemas.microsoft.com/project"';
const proj = (inner: string, head = '<Name>Demo</Name><StatusDate>2027-03-10T08:00:00</StatusDate>'): string => `<?xml version="1.0" encoding="UTF-8"?><Project ${NS}>${head}${inner}</Project>`;
const task = (uid: number, name: string, extra = ''): string => `<Task><UID>${uid}</UID><ID>${uid}</ID><Name>${name}</Name>${extra}</Task>`;
const D = (s: string, f: string): string => `<Start>${s}</Start><Finish>${f}</Finish>`;

describe('xml reader', () => {
  it('reads elements, attributes, entities, CDATA and skips comments, DOCTYPE and prefixes', () => {
    const n = parseXml('<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "boom">]><!-- c --><p:a xmlns:p="u" k=\'v&amp;w\'><b>1 &lt; 2 &#65;&#x42;</b><c><![CDATA[<raw>]]></c><d/></p:a>');
    expect(n.name).toBe('a');
    expect(n.attrs.k).toBe('v&w');
    expect(n.children.map((c) => c.name)).toEqual(['b', 'c', 'd']);
    expect(n.children[0]!.text).toBe('1 < 2 AB');
    expect(n.children[1]!.text).toBe('<raw>');
  });
  it('refuses broken documents', () => {
    expect(() => parseXml('<a><b></a>')).toThrow(/does not match/);
    expect(() => parseXml('<a>')).toThrow(/not closed/);
    expect(() => parseXml('just text')).toThrow(/no root/);
  });
});

describe('MSPDI reader', () => {
  it('recognises the format by its namespace', () => {
    expect(looksLikeMspdi(proj(''))).toBe(true);
    expect(looksLikeMspdi('<Project><Name>x</Name></Project>')).toBe(false);
  });

  it('refuses what is not a Project file', () => {
    expect(() => parseMspdi('<?xml version="1.0"?><Other/>')).toThrow(/root element is not <Project>/);
    expect(() => parseMspdi(proj(''))).toThrow(/no <Tasks>/);
    expect(() => parseMspdi('<Project><Tasks>')).toThrow(/not an XML file/);
  });

  it('reads project, dates, status, percent, milestone and float of a task', () => {
    const s = parseMspdi(proj(`<Tasks>${task(0, 'Demo', '<OutlineLevel>0</OutlineLevel><Summary>1</Summary>')}
      ${task(1, 'Pour slab', `<WBS>1</WBS><OutlineLevel>1</OutlineLevel>${D('2027-03-01T08:00:00', '2027-03-05T17:00:00')}<ActualStart>2027-03-02T08:00:00</ActualStart><PercentComplete>40</PercentComplete><Critical>1</Critical><TotalSlack>4800</TotalSlack><Duration>PT32H0M0S</Duration>`)}
      ${task(2, 'Handover', `<WBS>2</WBS><OutlineLevel>1</OutlineLevel>${D('2027-03-12T08:00:00', '2027-03-12T08:00:00')}<Milestone>1</Milestone><Duration>PT0H0M0S</Duration>`)}
      ${task(3, 'Done', `<WBS>3</WBS><OutlineLevel>1</OutlineLevel>${D('2027-02-01T08:00:00', '2027-02-02T17:00:00')}<ActualStart>2027-02-01T08:00:00</ActualStart><ActualFinish>2027-02-02T16:30:00</ActualFinish><PercentComplete>100</PercentComplete>`)}
      </Tasks>`, '<Name>Demo</Name><Title>Demo project</Title><StatusDate>2027-03-10T08:00:00</StatusDate>'));
    expect(s.project).toMatchObject({ shortName: 'Demo', name: 'Demo project', dataDate: '2027-03-10T08:00' });
    expect(s.tasks.map((t) => t.code)).toEqual(['1', '2', '3']);
    const [a, b, c] = s.tasks;
    expect(a).toMatchObject({ type: 'task', status: 'active', percentComplete: 40, driving: true, totalFloatHours: 8 });
    expect(a!.dates).toMatchObject({ earlyStart: '2027-03-01T08:00', earlyEnd: '2027-03-05T17:00', targetStart: '2027-03-01T08:00', actualStart: '2027-03-02T08:00', remainingEnd: '2027-03-05T17:00' });
    expect(b).toMatchObject({ type: 'milestone', status: 'notStarted' });
    expect(c).toMatchObject({ status: 'complete' });
    expect(c!.dates.actualEnd).toBe('2027-02-02T16:30');
    expect(c!.dates.remainingEnd).toBeUndefined();
  });

  it('uses the baseline 0 dates as the target dates', () => {
    const s = parseMspdi(proj(`<Tasks>${task(1, 'A', `<WBS>1</WBS>${D('2027-03-03T08:00:00', '2027-03-05T17:00:00')}<Baseline><Number>0</Number><Start>2027-03-01T08:00:00</Start><Finish>2027-03-02T17:00:00</Finish></Baseline><Baseline><Number>1</Number><Start>2027-02-01T08:00:00</Start><Finish>2027-02-02T17:00:00</Finish></Baseline>`)}</Tasks>`));
    expect(s.tasks[0]!.dates).toMatchObject({ targetStart: '2027-03-01T08:00', targetEnd: '2027-03-02T17:00', earlyStart: '2027-03-03T08:00' });
  });

  describe('activity code rule', () => {
    const ea = (id: string, alias: string, field = 'Text1'): string => `<ExtendedAttributes><ExtendedAttribute><FieldID>${id}</FieldID><FieldName>${field}</FieldName><Alias>${alias}</Alias></ExtendedAttribute></ExtendedAttributes>`;
    const val = (id: string, v: string): string => `<ExtendedAttribute><FieldID>${id}</FieldID><Value>${v}</Value></ExtendedAttribute>`;
    it('1: a custom field called "Activity ID" wins, a task without a value falls back to its WBS', () => {
      const s = parseMspdi(proj(`${ea('7', 'Activity ID')}<Tasks>${task(1, 'A', `<WBS>1</WBS>${D('2027-03-01T08:00:00', '2027-03-02T17:00:00')}${val('7', 'A1000')}`)}${task(2, 'B', `<WBS>2</WBS>${D('2027-03-03T08:00:00', '2027-03-04T17:00:00')}`)}</Tasks>`));
      expect(s.tasks.map((t) => t.code)).toEqual(['A1000', '2']);
      expect(s.tasks.map((t) => t.id)).toEqual(['1', '2']);
    });
    it('2: else the WBS code when unique', () => {
      const s = parseMspdi(proj(`<Tasks>${task(5, 'A', `<WBS>1.1</WBS><OutlineNumber>9</OutlineNumber>`)}${task(6, 'B', `<WBS>1.2</WBS><OutlineNumber>9</OutlineNumber>`)}</Tasks>`));
      expect(s.tasks.map((t) => t.code)).toEqual(['1.1', '1.2']);
    });
    it('3: else the outline number when the WBS codes repeat', () => {
      const s = parseMspdi(proj(`<Tasks>${task(5, 'A', `<WBS>X</WBS><OutlineNumber>1</OutlineNumber>`)}${task(6, 'B', `<WBS>X</WBS><OutlineNumber>2</OutlineNumber>`)}</Tasks>`));
      expect(s.tasks.map((t) => t.code)).toEqual(['1', '2']);
    });
    it('4: else the UID, and a repeated code is made unique with a warning', () => {
      const s = parseMspdi(proj(`<Tasks>${task(5, 'A')}${task(6, 'B')}</Tasks>`));
      expect(s.tasks.map((t) => t.code)).toEqual(['5', '6']);
      const d = parseMspdi(proj(`${ea('7', 'Activity Code')}<Tasks>${task(5, 'A', val('7', 'X'))}${task(6, 'B', val('7', 'X'))}</Tasks>`));
      expect(d.tasks.map((t) => t.code)).toEqual(['X', 'X#6']);
      expect(d.warnings.join(' ')).toMatch(/appears twice/);
    });
    it('turns other text and outline code fields into activity codes, number fields into user fields', () => {
      const defs = `<ExtendedAttributes><ExtendedAttribute><FieldID>1</FieldID><FieldName>Text1</FieldName><Alias>Level</Alias></ExtendedAttribute><ExtendedAttribute><FieldID>2</FieldID><FieldName>Number1</FieldName><Alias>Crew</Alias></ExtendedAttribute></ExtendedAttributes><OutlineCodes><OutlineCode><FieldID>3</FieldID><FieldName>Outline Code1</FieldName><Alias>Trade</Alias><Values><Value><ValueID>10</ValueID><Description>CONC</Description></Value></Values></OutlineCode></OutlineCodes>`;
      const s = parseMspdi(proj(`${defs}<Tasks>${task(1, 'A', `<WBS>1</WBS>${val('1', 'EG')}${val('2', '3')}${val('3', '10')}`)}</Tasks>`));
      expect(s.tasks[0]!.codes).toEqual({ Level: 'EG', Trade: 'CONC' });
      expect(s.tasks[0]!.udfs).toEqual({ Crew: 3 });
      expect(s.codeTypes).toEqual({ Level: ['EG'], Trade: ['CONC'] });
      expect(s.udfLabels).toEqual(['Crew']);
    });
  });

  it('keeps summaries out of the geometry: wbsSummary type, WBS nodes and paths', () => {
    const s = parseMspdi(proj(`<Tasks>${task(0, 'Demo', '<OutlineLevel>0</OutlineLevel><Summary>1</Summary>')}
      ${task(1, 'Shell', '<WBS>1</WBS><OutlineLevel>1</OutlineLevel><Summary>1</Summary>' + D('2027-03-01T08:00:00', '2027-03-09T17:00:00'))}
      ${task(2, 'Ground floor', '<WBS>1.1</WBS><OutlineLevel>2</OutlineLevel><Summary>1</Summary>' + D('2027-03-01T08:00:00', '2027-03-09T17:00:00'))}
      ${task(3, 'Walls', '<WBS>1.1.1</WBS><OutlineLevel>3</OutlineLevel>' + D('2027-03-01T08:00:00', '2027-03-09T17:00:00'))}
      ${task(4, 'Roof', '<WBS>2</WBS><OutlineLevel>1</OutlineLevel>' + D('2027-03-10T08:00:00', '2027-03-12T17:00:00'))}</Tasks>`));
    expect(s.tasks.map((t) => [t.code, t.type])).toEqual([['1', 'wbsSummary'], ['1.1', 'wbsSummary'], ['1.1.1', 'task'], ['2', 'task']]);
    expect(s.tasks[2]!.wbsPath).toEqual(['Shell', 'Ground floor']);
    expect(s.tasks[3]!.wbsPath).toEqual([]);
    expect(s.wbs.map((w) => [w.shortName, w.parentId])).toEqual([['Shell', null], ['Ground floor', '1']]);
  });

  it('reads predecessor links with type and lag, and drops those pointing outside', () => {
    const s = parseMspdi(proj(`<Tasks>${task(1, 'A', '<WBS>1</WBS>')}${task(2, 'B', '<WBS>2</WBS><PredecessorLink><PredecessorUID>1</PredecessorUID><Type>3</Type><LinkLag>4800</LinkLag></PredecessorLink><PredecessorLink><PredecessorUID>99</PredecessorUID><Type>1</Type></PredecessorLink>')}</Tasks>`));
    expect(s.relations).toEqual([{ taskId: '2', predecessorId: '1', type: 'SS', lagHours: 8 }]);
    expect(s.warnings.join(' ')).toMatch(/not in the file/);
  });

  it('reads calendars: week days, exceptions and base calendars', () => {
    const wd = (t: number, w: number, times = ''): string => `<WeekDay><DayType>${t}</DayType><DayWorking>${w}</DayWorking>${times ? `<WorkingTimes><WorkingTime><FromTime>${times.split('-')[0]}:00:00</FromTime><ToTime>${times.split('-')[1]}:00:00</ToTime></WorkingTime></WorkingTimes>` : ''}</WeekDay>`;
    const cals = `<CalendarUID>2</CalendarUID><Calendars>
      <Calendar><UID>1</UID><Name>Standard</Name><IsBaseCalendar>1</IsBaseCalendar><WeekDays>${wd(1, 0)}${wd(2, 1, '08:00-16:00')}${wd(3, 1, '08:00-16:00')}${wd(4, 1, '08:00-16:00')}${wd(5, 1, '08:00-16:00')}${wd(6, 1, '08:00-16:00')}${wd(7, 0)}</WeekDays></Calendar>
      <Calendar><UID>2</UID><Name>Site</Name><BaseCalendarUID>1</BaseCalendarUID><WeekDays>${wd(7, 1, '08:00-12:00')}<WeekDay><DayType>0</DayType><DayWorking>0</DayWorking><TimePeriod><FromDate>2027-12-24T00:00:00</FromDate><ToDate>2027-12-26T23:59:00</ToDate></TimePeriod></WeekDay></WeekDays></Calendar></Calendars>`;
    const s = parseMspdi(proj(`${cals}<Tasks>${task(1, 'A')}</Tasks>`));
    expect(s.project.calendarId).toBe('2');
    const site = s.calendars.find((c) => c.id === '2')!;
    expect(site.week[1]).toEqual([[8, 16]]);
    expect(site.week[6]).toEqual([[8, 12]]);
    expect(site.week[0]).toEqual([]);
    expect(Object.keys(site.exceptions)).toEqual(['2027-12-24', '2027-12-25', '2027-12-26']);
    expect(site.exceptions['2027-12-25']).toEqual([]);
    expect(site.hoursPerDay).toBe(8);
  });

  it('ignores null and inactive tasks, and warns about a bad date and a missing status date', () => {
    const s = parseMspdi(proj(`<Tasks>${task(1, 'A', '<WBS>1</WBS><Start>soon</Start>')}${task(2, 'B', '<IsNull>1</IsNull>')}${task(3, 'C', '<Active>0</Active>')}</Tasks>`, '<Name>X</Name>'));
    expect(s.tasks.map((t) => t.name)).toEqual(['A']);
    expect(s.warnings.join(' | ')).toMatch(/unreadable date "soon"/);
    expect(s.warnings.join(' | ')).toMatch(/no StatusDate/);
    expect(s.warnings.join(' | ')).toMatch(/inactive/);
  });

  it('hashes the file content', () => {
    const a = parseMspdi(proj('<Tasks></Tasks>'));
    const b = parseMspdi(proj('<Tasks></Tasks>') + ' ');
    expect(a.sourceHash).toMatch(/^[0-9a-f]{64}$/);
    expect(a.sourceHash).not.toBe(b.sourceHash);
  });
});
