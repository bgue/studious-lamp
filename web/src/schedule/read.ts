// One door for every schedule file: detect the format from the CONTENT (not the extension) and read it into a Schedule.
//   xer    Primavera P6 export                      (./xer.ts)
//   mspdi  Microsoft Project XML                    (./mspdi.ts)
//   csv    a table, Excel "Save as CSV"             (./csv.ts)
//   ifc    the work schedule inside an IFC file     (./ifcSchedule.ts)
//   json   a Schedule serialised by `serializeSchedule` (how the viewer keeps a schedule that came from the model's IFC)
// Pure: works in the browser and in node. The CLI bundle exports it (web/tools/xray-4d/entry.ts).

import { listXerProjects, parseXer } from './xer';
import { looksLikeMspdi, parseMspdi } from './mspdi';
import { looksLikeScheduleCsv, parseCsvSchedule } from './csv';
import { ifcHasSchedule, listIfcProjects, parseIfcSchedule } from './ifcSchedule';
import type { Schedule, ScheduleProject } from './types';

export type ScheduleFormat = 'xer' | 'mspdi' | 'csv' | 'ifc' | 'json';

export const FORMAT_LABEL: Record<ScheduleFormat, string> = {
  xer: 'Primavera P6 (.xer)', mspdi: 'Microsoft Project XML', csv: 'CSV table', ifc: 'IFC work schedule', json: 'saved schedule',
};

export interface ReadScheduleOptions {
  /** Short name of the project (P6) or work schedule (IFC) to read when the file holds several. */
  project?: string;
  /** The file name, used only as the project name of a CSV table that does not say (its stem). */
  name?: string;
}

const NOT_A_SCHEDULE = 'not a schedule file: expected a Primavera P6 export (.xer), Microsoft Project XML, a CSV table with id, name, start and finish columns, or an IFC with a work schedule';

const bytesOf = (input: string | Uint8Array): Uint8Array => (typeof input === 'string' ? new TextEncoder().encode(input) : input);
const headOf = (input: string | Uint8Array): string => {
  const head = typeof input === 'string' ? input.slice(0, 8192) : new TextDecoder('latin1').decode(input.subarray(0, 8192));
  return head.replace(/^(﻿|ï»¿)/, '');
};

/** The format of a schedule file by its content, or null when it is none of them. */
export function detectScheduleFormat(input: string | Uint8Array): ScheduleFormat | null {
  const head = headOf(input);
  const t = head.trimStart();
  if (t.startsWith('ERMHDR')) return 'xer';
  if (t.startsWith('ISO-10303-21')) return 'ifc';
  if (t.startsWith('{') && /"schema"\s*:\s*"xray-schedule\/1"/.test(head)) return 'json';
  if (t.startsWith('<')) return looksLikeMspdi(head) ? 'mspdi' : null;
  // UTF-16 text (Excel "Unicode text") and XML in UTF-16 are not read
  if (typeof input !== 'string' && input.length > 1 && ((input[0] === 0xff && input[1] === 0xfe) || (input[0] === 0xfe && input[1] === 0xff))) return null;
  return looksLikeScheduleCsv(typeof input === 'string' ? input : new TextDecoder('utf-8').decode(input.subarray(0, 20000))) ? 'csv' : null;
}

const ifcText = (input: string | Uint8Array): string => (typeof input === 'string' ? input : new TextDecoder('latin1').decode(input));

/** The projects of a file (P6 projects, IFC work schedules); one entry for the formats that hold a single project. */
export function listScheduleProjects(input: string | Uint8Array, opts: ReadScheduleOptions = {}): { format: ScheduleFormat; projects: ScheduleProject[] } {
  const format = detectScheduleFormat(input);
  if (!format) throw new Error(NOT_A_SCHEDULE);
  if (format === 'xer') return { format, projects: listXerProjects(input) };
  if (format === 'ifc') return { format, projects: listIfcProjects(ifcText(input)) };
  const s = format === 'json' ? readJson(input) : format === 'mspdi' ? parseMspdi(input) : parseCsvSchedule(input, opts.name ? { name: stem(opts.name) } : {});
  return { format, projects: [s.project] };
}

/** Reads any supported schedule file. Throws an Error with a message fit to show for a file that cannot be read. */
export function parseSchedule(input: string | Uint8Array, opts: ReadScheduleOptions = {}): Schedule {
  const format = detectScheduleFormat(input);
  if (!format) throw new Error(NOT_A_SCHEDULE);
  switch (format) {
    case 'xer': return parseXer(input, opts.project !== undefined ? { project: opts.project } : {});
    case 'mspdi': return parseMspdi(input);
    case 'csv': return parseCsvSchedule(input, opts.name ? { name: stem(opts.name) } : {});
    case 'ifc': return parseIfcSchedule(ifcText(input), bytesOf(input), opts.project !== undefined ? { project: opts.project } : {});
    case 'json': return readJson(input);
  }
}

const stem = (name: string): string => name.replace(/^.*[\\/]/, '').replace(/\.[^.]+$/, '');

function readJson(input: string | Uint8Array): Schedule {
  const text = typeof input === 'string' ? input : new TextDecoder('utf-8').decode(input);
  const s = JSON.parse(text) as Schedule;
  if (s.schema !== 'xray-schedule/1' || !Array.isArray(s.tasks) || !s.project) throw new Error('not a saved schedule');
  return s;
}

/** A Schedule as bytes the viewer can keep and `parseSchedule` reads back (format 'json'); the source hash is kept. */
export function serializeSchedule(s: Schedule): Uint8Array {
  return new TextEncoder().encode(JSON.stringify(s));
}
