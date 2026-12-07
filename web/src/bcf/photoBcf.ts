// Photos in a BCF archive (pure; no DOM). Writing: each photo becomes a DocumentReference to its picture (the flattened JPEG, marks burned in,
// which every BCF tool shows), and the side file `xray-markup.json` gets a `photos` entry per photo with the caption, the time, the size
// and the vector markup. When there is markup, the picture without marks is written beside it in the topic folder
// (`xray-photo-<id>-base.jpg`), so this viewer reads back the same photo and the same marks and re-editing is possible.
// Reading: our own photos come back from that entry. Pictures from other tools come in as photos too: an image DocumentReference, and the
// snapshots of the viewpoints after the first (only in a file with no side file of ours: our own views keep their snapshots as views).
// Tested in tests/photos-bcf.test.ts.

import { newGuid } from './model';
import type { BcfDocument, BcfProject, BcfTopic } from './model';
import { imageDimensions } from '../photos/exif';
import { cleanMarkup, cleanPhoto, newPhoto, photoBaseName, photoFileName, portablePhoto, sniffMime } from '../photos/model';
import type { IssuePhoto } from '../photos/model';

/** One `photos` entry of the side file. */
export interface SidecarPhoto extends Omit<IssuePhoto, 'data'> {
  /** The file name of the picture in the archive's documents (what the DocumentReference points at). */
  file: string;
  /** The picture without marks, in the topic folder; only when there is markup. */
  base?: string;
}

export interface PhotoWrite {
  project: BcfProject;
  /** Extra files per topic guid: [name inside the topic folder, bytes]. */
  folderFiles: Map<string, Array<[string, Uint8Array]>>;
  /** The side file entries per topic guid. */
  entries: Map<string, SidecarPhoto[]>;
}

/** The project as written: photo documents and references added, never stored. Photos without bytes are left out. */
export function withPhotos(project: BcfProject): PhotoWrite {
  const folderFiles = new Map<string, Array<[string, Uint8Array]>>();
  const entries = new Map<string, SidecarPhoto[]>();
  if (!project.topics.some((t) => t.photos?.some((p) => p.data))) return { project, folderFiles, entries };
  const documents: BcfDocument[] = [...project.documents];
  const topics = project.topics.map((t) => {
    const mine = (t.photos ?? []).filter((p) => p.data);
    if (!mine.length) return t;
    const refs = [...t.documentReferences];
    const list: SidecarPhoto[] = [];
    const files: Array<[string, Uint8Array]> = [];
    for (const p of mine) {
      const d = p.data!;
      const flat = d.flat ?? d.base;
      const file = photoFileName(p);
      const doc: BcfDocument = { guid: newGuid(), filename: file, data: flat, ...(p.caption ? { description: p.caption } : {}) };
      documents.push(doc);
      refs.push({ guid: newGuid(), target: doc.guid, external: false, description: p.caption || file });
      const entry: SidecarPhoto = { ...portablePhoto(p), file };
      // marks and a flattened copy: the document is the flattened one and the picture without marks goes beside it. Without a flattened
      // copy the document is the picture itself and the marks stay in the side file only.
      if (p.markup?.length && d.flat) {
        entry.base = photoBaseName(p);
        files.push([entry.base, d.base]);
      }
      list.push(entry);
    }
    entries.set(t.guid, list);
    if (files.length) folderFiles.set(t.guid, files);
    return { ...t, documentReferences: refs };
  });
  return { project: { ...project, documents, topics }, folderFiles, entries };
}

/** The `photos` array of a side file: cleaned, or empty. */
export function readSidecarPhotos(v: unknown): SidecarPhoto[] {
  if (!Array.isArray(v)) return [];
  const out: SidecarPhoto[] = [];
  for (const x of v.slice(0, 200)) {
    const p = cleanPhoto(x);
    const o = x as Record<string, unknown>;
    if (!p || typeof o['file'] !== 'string' || !o['file'] || /[\\/]/.test(o['file'])) continue;
    const e: SidecarPhoto = { ...p, file: o['file'] };
    if (typeof o['base'] === 'string' && o['base'] && !/[\\/]/.test(o['base'])) e.base = o['base'];
    const m = cleanMarkup(o['markup']);
    if (m) e.markup = m;
    out.push(e);
  }
  return out;
}

export interface PhotoReadCtx {
  /** Bytes of a file in the topic folder, or null. */
  readFolder(name: string): Promise<Uint8Array | null>;
  /** Our side file was there: this archive's own views keep their snapshots. */
  hadSidecar: boolean;
  warn(text: string): void;
  /** Documents already used by a photo, by guid (the caller drops them from the project at the end). */
  consumed: Set<string>;
}

/** Give a parsed topic its photos: from the side file entries (`entries`), then pictures of other tools. */
export async function readTopicPhotos(project: BcfProject, topic: BcfTopic, entries: readonly SidecarPhoto[], ctx: PhotoReadCtx): Promise<void> {
  const photos: IssuePhoto[] = [];
  const used = new Set<string>();
  const byName = new Map(project.documents.filter((d) => d.data).map((d) => [d.filename, d] as const));
  for (const e of entries) {
    const doc = byName.get(e.file);
    if (!doc?.data) { ctx.warn(`topic ${topic.guid}: photo ${e.file} is not in the archive`); continue; }
    const { file: _f, base: baseName, ...rec } = e;
    const p: IssuePhoto = { ...rec, mime: sniffMime(doc.data) ?? 'image/jpeg', origin: rec.origin ?? 'document' };
    let base = doc.data;
    let flat: Uint8Array | undefined;
    if (baseName) {
      const b = await ctx.readFolder(baseName);
      if (b) { base = b; flat = doc.data; } else { delete p.markup; ctx.warn(`topic ${topic.guid}: photo ${e.file} lost its marks: ${baseName} is missing`); }
    }
    p.data = { base, ...(flat ? { flat } : {}) };
    photos.push(p);
    used.add(doc.guid);
  }
  // pictures of other tools: image documents
  for (const r of topic.documentReferences) {
    const doc = project.documents.find((d) => d.guid === r.target);
    if (!doc?.data || used.has(doc.guid)) continue;
    const mime = sniffMime(doc.data);
    const dim = mime ? imageDimensions(doc.data) : null;
    if (!mime || !dim) continue;
    const p = newPhoto({ width: dim.width, height: dim.height, mime, caption: r.description && r.description !== doc.filename ? r.description : (doc.description ?? ''), takenAt: topic.creationDate, origin: 'document' });
    p.data = { base: doc.data };
    photos.push(p);
    used.add(doc.guid);
  }
  // other tools' further viewpoint snapshots
  if (!ctx.hadSidecar) {
    topic.viewpoints.forEach((v, i) => {
      if (i === 0 || !v.snapshot) return;
      const mime = v.snapshotMime ?? sniffMime(v.snapshot);
      const dim = mime ? imageDimensions(v.snapshot) : null;
      if (!mime || !dim) return;
      const p = newPhoto({ width: dim.width, height: dim.height, mime, caption: `View ${i + 1}`, takenAt: topic.creationDate, origin: 'viewpoint' });
      p.data = { base: v.snapshot };
      photos.push(p);
    });
  }
  if (photos.length) topic.photos = photos;
  else delete topic.photos;
  // the references the photos came from are not kept: a photo writes its own on export
  for (const g of used) ctx.consumed.add(g);
  if (used.size) topic.documentReferences = topic.documentReferences.filter((r) => !(r.target && used.has(r.target)));
}
