// Send: the marks, notes and photos of this page written as a .bcfzip in the page (src/bcf/writeField.ts), handed over by the Web Share API
// where the browser shares files (mail, chat), else a download. The page makes no network request: the CSP stays connect-src 'none'.
// The Send sheet says what is in the file. The author is "Field" unless the person typed a name on this device (off by default).

import { writeFieldReturn } from '../bcf/writeField';
import type { ReturnTopic } from '../bcf/writeField';
import { MARKS, lastMark, markText, noteOf, photosOf } from './marks';
import type { MarkKind } from './marks';
import type { Store } from './marks';
import { dayOf, safeName } from './text';

export interface PageInfo {
  id: string;
  /** When the page was exported (ISO). */
  exported: string;
  title: string;
  pins: ReadonlyArray<{ g: string; t: string; s: string }>;
}

/** The topics of the return: every issue that has an event, with its new status and its comments. */
export function topicsOf(store: Store, page: PageInfo, photoBytes: (id: string) => Uint8Array | null): ReturnTopic[] {
  const author = store.name || 'Field';
  const out: ReturnTopic[] = [];
  for (const p of page.pins) {
    if (!p.g || !store.ev.some((e) => e.g === p.g)) continue;
    const m = lastMark(store.ev, p.g);
    const comments = store.ev.filter((e) => e.g === p.g && e.k !== 'photo').map((e) => ({ guid: e.id, date: e.t, author, text: e.k === 'mark' ? `Field mark: ${markText(e)}` : e.v }));
    const photos = photosOf(store.ev, p.g).map((e) => ({ guid: e.id, date: e.t, data: photoBytes(e.id) })).filter((x): x is { guid: string; date: string; data: Uint8Array } => !!x.data);
    out.push({ guid: p.g, title: p.t, status: m ? MARKS.find((d) => d.k === m.v)!.status : p.s, created: page.exported, comments, photos, ...(m ? { update: { status: m.v as MarkKind, ...(m.r ? { reason: m.r } : {}), ...(noteOf(store.ev, p.g) ? { note: noteOf(store.ev, p.g) } : {}), at: m.t } } : {}) });
  }
  return out;
}

export const returnName = (title: string, now: Date): string => `${safeName(title)}-field-${dayOf(now.toISOString())}.bcfzip`;

export async function buildReturn(store: Store, page: PageInfo, photoBytes: (id: string) => Uint8Array | null, now = new Date()): Promise<{ file: File; bytes: Uint8Array; topics: number; photos: number }> {
  const topics = topicsOf(store, page, photoBytes);
  const bytes = await writeFieldReturn(topics, { page: page.id, exported: page.exported, sent: now.toISOString(), title: page.title }, store.name || 'Field');
  const file = new File([bytes as BlobPart], returnName(page.title, now), { type: 'application/zip' });
  return { file, bytes, topics: topics.length, photos: topics.reduce((n, t) => n + t.photos.length, 0) };
}

export function canShareFile(file: File): boolean {
  try { return typeof navigator.share === 'function' && typeof navigator.canShare === 'function' && navigator.canShare({ files: [file] }); } catch { return false; }
}

/** Hand the file to the phone's share sheet. Resolves false when the person dismissed it. */
export async function shareFile(file: File, title: string): Promise<boolean> {
  try { await navigator.share({ files: [file], title }); return true; } catch { return false; }
}

/** Save the file: a link with a download name. */
export function downloadFile(file: File): void {
  const url = URL.createObjectURL(file);
  const a = document.createElement('a');
  a.href = url;
  a.download = file.name;
  a.style.display = 'none';
  document.body.append(a);
  a.click();
  setTimeout(() => { a.remove(); URL.revokeObjectURL(url); }, 4000);
}

