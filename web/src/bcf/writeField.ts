// The BCF writer of the field page's "Send": a pure subset of write.ts (BCF 2.1, only the topics touched on site). Shares the XML writer
// (xmlWriter.ts) and the zip writer (zip.ts) with the viewer, so a field return is a real .bcfzip that parse.ts reads.
//   per topic: markup.bcf with the same topic GUID and the new status, one Comment per mark or note (a stable comment GUID, so the office
//   adds a comment once however often the file is imported), and one Viewpoints entry per photo (a snapshot, no camera).
//   root: bcf.version and `xray-field.json` (the time the page was exported: the office compares its own changes against it;
//   and `updates`: per topic the mark, the reason of a constrained one, the note and the time, in the words of xray-issue-updates/2).
// Privacy: no position of the device, no name unless the person typed one (author "Field" otherwise).

import { W, XML_DECL, blank, dateTimeOr } from './xmlWriter';
import { writeZip } from './zip';
import type { ZipInput } from './zip';
import type { Reason, UpdateStatus } from '../issues/updateWords';

export const FIELD_RETURN_FILE = 'xray-field.json';
export const FIELD_RETURN_FORMAT = 'xray-field-return';

export interface ReturnComment { guid: string; date: string; author: string; text: string; viewpointGuid?: string }
export interface ReturnPhoto { guid: string; date: string; data: Uint8Array }
export interface ReturnUpdate { status: UpdateStatus; reason?: Reason; note?: string; at: string }
export interface ReturnTopic {
  guid: string;
  title: string;
  /** The status after the field marks. */
  status: string;
  created: string;
  comments: ReturnComment[];
  photos: ReturnPhoto[];
  /** The last mark, in the words of the updates file (updateWords.ts). Absent for an issue with only a note or a photo. */
  update?: ReturnUpdate;
}
export interface ReturnMeta {
  /** The id of the page the marks were made on. */
  page: string;
  /** When the page was exported (ISO). */
  exported: string;
  /** When Send made this file (ISO). */
  sent: string;
  title: string;
}

const iso = (s: string): string => dateTimeOr(s, () => new Date().toISOString());

/** The name of a photo's snapshot in its topic folder. */
export const photoFile = (g: string): string => `${g}.jpg`;

export function fieldMarkup(t: ReturnTopic, author: string): string {
  const w = new W();
  w.open('Markup');
  w.open('Topic', { Guid: t.guid, TopicStatus: t.status });
  w.leaf('Title', blank(t.title) ? 'Untitled' : t.title);
  w.leaf('CreationDate', iso(t.created));
  w.leaf('CreationAuthor', author);
  w.close();
  for (const c of t.comments) {
    w.open('Comment', { Guid: c.guid });
    w.leaf('Date', iso(c.date));
    w.leaf('Author', blank(c.author) ? author : c.author);
    w.leaf('Comment', c.text);
    if (c.viewpointGuid) w.empty('Viewpoint', { Guid: c.viewpointGuid });
    w.close();
  }
  for (const p of t.photos) {
    w.open('Viewpoints', { Guid: p.guid });
    w.leaf('Snapshot', photoFile(p.guid));
    w.close();
  }
  w.close();
  return w.toString();
}

export async function writeFieldReturn(topics: readonly ReturnTopic[], meta: ReturnMeta, author = 'Field'): Promise<Uint8Array> {
  const enc = new TextEncoder();
  const files: ZipInput[] = [];
  const add = (name: string, text: string): void => void files.push({ name, data: enc.encode(text) });
  add('bcf.version', `${XML_DECL}\n<Version VersionId="2.1">\n  <DetailedVersion>2.1</DetailedVersion>\n</Version>\n`);
  add(FIELD_RETURN_FILE, JSON.stringify({ format: FIELD_RETURN_FORMAT, v: 1, page: meta.page, exported: meta.exported, sent: meta.sent, title: meta.title, topics: topics.length,
    updates: topics.filter((t) => t.update).map((t) => ({ guid: t.guid, ...t.update! })) }));
  for (const t of topics) {
    add(`${t.guid}/markup.bcf`, fieldMarkup(t, author));
    for (const p of t.photos) files.push({ name: `${t.guid}/${photoFile(p.guid)}`, data: p.data, store: true });
  }
  return writeZip(files, { date: new Date(meta.sent) });
}
