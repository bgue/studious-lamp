// Opening a field return in the office (docs/design/field-export-review.md, 2a "Office"; manual 15.4b and 17). A file written by the field page
// (writeField.ts, marked by `xray-field.json`) is merged into the issues that are open, never replaced over them:
//   - a comment is added once: comments are told apart by their GUID, so a second import adds nothing;
//   - a photo (a snapshot viewpoint without a camera) is added once, by the viewpoint GUID, as a photo of the issue;
//   - the status from the field wins, unless the office changed that issue after the time the page was exported (carried in the file): then the
//     office status stays, the issue gets the label "Changed on both sides", and one comment holds both values;
//   - an issue the office does not have is added as it came.
// Pure: no DOM, no storage. The controller calls it and stores the photos (photos/service.ts ingest). Tested in tests/field-return.test.ts.

import { imageDimensions } from '../photos/exif';
import { newPhoto, sniffMime } from '../photos/model';
import type { BcfComment, BcfTopic } from './model';

export const BOTH_LABEL = 'Changed on both sides';

export interface FieldMergeResult {
  /** Issues that changed (a status, a comment or a photo). */
  updated: number;
  /** Issues the office did not have. */
  added: number;
  photos: number;
  comments: number;
  /** Issues newly flagged "Changed on both sides". */
  both: number;
  /** Topics that got photos with bytes (the controller hands them to the photo store). */
  withPhotos: BcfTopic[];
}

/** A GUID made from a text, the same every time (the comment of a both-sides flag, so a second import does not add a second one). */
export function stableGuid(s: string): string {
  let h1 = 0x811c9dc5, h2 = 0x01000193;
  const parts: number[] = [];
  for (let i = 0; i < 4; i++) {
    for (let k = 0; k < s.length; k++) { h1 = Math.imul(h1 ^ (s.charCodeAt(k) + i), 16777619) >>> 0; h2 = Math.imul(h2 + h1, 2246822519) >>> 0; }
    parts.push(h1, h2);
  }
  const hex = parts.map((n) => n.toString(16).padStart(8, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-4${hex.slice(13, 16)}-8${hex.slice(17, 20)}-${hex.slice(20, 32)}`;
}

export function mergeFieldReturn(topics: BcfTopic[], incoming: readonly BcfTopic[], meta: { exported: string; sent: string }, now: () => string): FieldMergeResult {
  const r: FieldMergeResult = { updated: 0, added: 0, photos: 0, comments: 0, both: 0, withPhotos: [] };
  const exported = Date.parse(meta.exported);
  for (const t of incoming) {
    const ex = topics.find((x) => x.guid.toLowerCase() === t.guid.toLowerCase());
    if (!ex) { topics.push(t); r.added++; continue; }
    let changed = false;
    const author = t.creationAuthor || 'Field';
    for (const c of t.comments) {
      if (ex.comments.some((x) => x.guid.toLowerCase() === c.guid.toLowerCase())) continue;
      ex.comments.push({ ...c });
      r.comments++;
      changed = true;
    }
    for (const v of t.viewpoints) {
      if (!v.snapshot || v.data) continue;
      if ((ex.photos ?? []).some((p) => p.id === v.guid)) continue;
      const mime = sniffMime(v.snapshot);
      const dim = mime ? imageDimensions(v.snapshot) : null;
      if (!mime || !dim) continue;
      const p = newPhoto({ width: dim.width, height: dim.height, mime, caption: 'Field photo', takenAt: t.comments[0]?.date ?? meta.sent, origin: 'camera' });
      p.id = v.guid;
      p.data = { base: v.snapshot };
      (ex.photos ??= []).push(p);
      if (!r.withPhotos.includes(ex)) r.withPhotos.push(ex);
      r.photos++;
      changed = true;
    }
    if (t.topicStatus && t.topicStatus !== ex.topicStatus) {
      const officeChanged = !!ex.modifiedDate && Date.parse(ex.modifiedDate) > exported && ex.modifiedAuthor !== author;
      if (!officeChanged) {
        ex.topicStatus = t.topicStatus;
        ex.modifiedDate = now();
        ex.modifiedAuthor = author;
        changed = true;
      } else {
        const guid = stableGuid(`${ex.guid}|both|${t.topicStatus}`);
        if (!ex.comments.some((x) => x.guid === guid)) {
          const c: BcfComment = { guid, date: now(), author, text: `Changed on both sides: the office status is "${ex.topicStatus}", the field says "${t.topicStatus}". The office status was kept.` };
          ex.comments.push(c);
          if (!ex.labels.includes(BOTH_LABEL)) ex.labels.push(BOTH_LABEL);
          r.both++;
          changed = true;
        }
      }
    }
    if (changed) r.updated++;
  }
  return r;
}

/** "14 issues updated, 4 photos, 1 changed on both sides". */
export function fieldReturnSummary(r: FieldMergeResult): string {
  const p = (n: number, one: string): string => `${n} ${one}${n === 1 ? '' : 's'}`;
  const parts = [`${p(r.updated, 'issue')} updated`, p(r.photos, 'photo')];
  if (r.added) parts.push(`${r.added} new`);
  if (r.both) parts.push(`${r.both} changed on both sides`);
  return parts.join(', ');
}
